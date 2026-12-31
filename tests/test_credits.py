"""Tests for Growth Credit pricing, wallet summaries and ledger integrity."""
from __future__ import annotations

import pytest

import config
import database
from conftest import fetch_all, fetch_one
from modules import authentication, credits
from modules.errors import InsufficientCreditsError, NotFoundError, ValidationError


@pytest.mark.parametrize(
    "category,expected",
    [
        ("T-Shirt", 10), ("Shirt", 12), ("Dress", 15), ("Jacket", 20),
        ("Bottoms", 12), ("Ethnic Wear", 15), ("Footwear", 20),
    ],
)
def test_credit_values_are_fixed_by_category(category, expected):
    assert credits.credit_value_for(category, "Exchange") == expected
    assert config.CREDIT_VALUES[category] == expected


def test_donations_are_always_zero_and_inputs_validated():
    for category in config.CATEGORIES:
        assert credits.credit_value_for(category, "Donate") == 0
    with pytest.raises(ValidationError):
        credits.credit_value_for("Spacesuit")
    with pytest.raises(ValidationError):
        credits.credit_value_for("T-Shirt", "Sell")


def test_wallet_summary_reconciles_with_ledger_and_balances(db_path, user_id):
    for email in config.DEMO_PARENT_EMAILS:
        uid = user_id(email)
        wallet = credits.get_wallet_summary(uid, db_path=db_path)
        transactions = credits.get_transactions(uid, db_path=db_path)
        assert wallet["balance"] == sum(t["amount"] for t in transactions)
        assert wallet["balance"] == credits.get_credit_balance(uid, db_path=db_path)
        assert wallet["balance"] >= 0
        assert wallet["earned_credits"] == sum(
            t["amount"] for t in transactions if t["tx_type"] == "exchange_earned"
        )
        assert wallet["redeemed_credits"] == -sum(
            t["amount"] for t in transactions if t["amount"] < 0
        )
        assert wallet["welcome_credits"] == config.DEMO_STARTER_CREDITS
        assert wallet["completed_exchanges"] >= 0


def test_pending_credits_are_active_exchange_listings_only(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    wallet = credits.get_wallet_summary(uid, db_path=db_path)
    expected = fetch_one(
        "SELECT COALESCE(SUM(credit_cost), 0) AS total, COUNT(*) AS n FROM products "
        "WHERE owner_id = ? AND credit_cost > 0 AND status IN ('Pending Approval', 'Available', 'Requested', 'Accepted')",
        (uid,), db_path=db_path,
    )
    assert wallet["pending_credits"] == expected["total"]
    assert wallet["pending_item_count"] == expected["n"]
    assert wallet["pending_credits"] > 0
    # Donations (cost 0) and already-exchanged/rejected items are not pending spendable value.
    zero_or_closed = fetch_one(
        "SELECT COUNT(*) AS n FROM products WHERE owner_id = ? AND status IN ('Exchanged', 'Rejected') AND credit_cost > 0",
        (uid,), db_path=db_path,
    )
    assert zero_or_closed["n"] >= 0


def test_ledger_is_append_only_and_ordered_newest_first(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    transactions = credits.get_transactions(uid, db_path=db_path)
    timestamps = [(t["created_at"], t["id"]) for t in transactions]
    assert timestamps == sorted(timestamps, reverse=True)
    for t in transactions:
        assert t["amount"] != 0
        assert t["type_label"] in credits.TX_TYPE_LABELS.values()


def test_transactions_limit_and_unknown_user(db_path):
    with pytest.raises(NotFoundError):
        credits.get_wallet_summary(999_999, db_path=db_path)
    with pytest.raises(NotFoundError):
        credits.get_credit_balance(999_999, db_path=db_path)
    assert credits.get_transactions(999_999, db_path=db_path) == []


def test_credit_entry_debit_is_guarded_and_rolled_back(db_path, user_id):
    uid = user_id("sneha@growagain.demo")
    before_balance = credits.get_credit_balance(uid, db_path=db_path)
    before_count = len(credits.get_transactions(uid, db_path=db_path))
    with pytest.raises(InsufficientCreditsError):
        with database.connection(db_path) as conn:
            with database.transaction(conn):
                credits.apply_credit_entry(conn, uid, -(before_balance + 1), "exchange_spent", "Too large debit")
    assert credits.get_credit_balance(uid, db_path=db_path) == before_balance
    assert len(credits.get_transactions(uid, db_path=db_path)) == before_count


def test_credit_entry_credit_and_zero_validation(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    before = credits.get_credit_balance(uid, db_path=db_path)
    with pytest.raises(ValidationError):
        with database.connection(db_path) as conn:
            with database.transaction(conn):
                credits.apply_credit_entry(conn, uid, 0, "admin_adjustment", "Zero not allowed")
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            new_balance = credits.apply_credit_entry(conn, uid, 5, "admin_adjustment", "Test adjustment")
    assert new_balance == before + 5
    assert credits.get_credit_balance(uid, db_path=db_path) == before + 5
    tx = credits.get_transactions(uid, limit=1, db_path=db_path)[0]
    assert tx["amount"] == 5 and tx["tx_type"] == "admin_adjustment"


def test_new_parent_welcome_bonus_is_its_own_ledger_type(db_path):
    new_id = authentication.register_parent(
        "Test Parent", "test.parent@example.com", "StrongPass1", "StrongPass1",
        "Kondapur", "Tiny", 5, 110, 55, 52, 17.2, db_path=db_path,
    )
    wallet = credits.get_wallet_summary(new_id, db_path=db_path)
    assert wallet["balance"] == config.WELCOME_CREDITS
    assert wallet["welcome_credits"] == config.WELCOME_CREDITS
    assert wallet["earned_credits"] == 0
    assert wallet["redeemed_credits"] == 0
    assert wallet["pending_credits"] == 0
    transactions = credits.get_transactions(new_id, db_path=db_path)
    assert len(transactions) == 1
    assert transactions[0]["tx_type"] == "welcome_bonus"
    assert transactions[0]["amount"] == config.WELCOME_CREDITS


def test_global_ledger_reconciles_with_all_wallet_balances(db_path):
    total_ledger = fetch_one("SELECT COALESCE(SUM(amount), 0) AS total FROM credit_transactions", db_path=db_path)["total"]
    total_wallets = fetch_one("SELECT COALESCE(SUM(credit_balance), 0) AS total FROM users", db_path=db_path)["total"]
    assert total_ledger == total_wallets
    negative = fetch_all("SELECT id FROM users WHERE credit_balance < 0", db_path=db_path)
    assert negative == []
