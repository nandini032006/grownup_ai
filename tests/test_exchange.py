"""Tests for the contribution review and exchange workflow, including invariants."""
from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import config
import database
from conftest import fetch_all, fetch_one
from modules import authentication, credits, exchange
from modules.errors import (
    InsufficientCreditsError,
    InvalidStateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)


def _requested(db_path, make_listing, owner_email=config.DEMO_CONTRIBUTOR_EMAIL,
               requester_id=1, **overrides):
    product_id = make_listing(owner_email=owner_email, **overrides)
    request_id = exchange.request_exchange(product_id, requester_id, "Synthetic test request", db_path=db_path)
    return product_id, request_id


def _new_parent(db_path, email="new.parent@example.com", **overrides):
    kwargs = dict(
        name="New Parent", email=email, password="StrongPass1", confirm_password="StrongPass1",
        location="Kondapur", child_name="Kiddo", child_age=6, child_height=116,
        child_chest=57, child_waist=54, child_foot=18.0, db_path=db_path,
    )
    kwargs.update(overrides)
    return authentication.register_parent(**kwargs)


def _drain_balance(db_path, uid, keep=0):
    balance = credits.get_credit_balance(uid, db_path=db_path)
    if balance - keep > 0:
        with database.connection(db_path) as conn:
            with database.transaction(conn):
                credits.apply_credit_entry(conn, uid, -(balance - keep), "admin_adjustment", "Test balance adjustment")
    return keep


# ---------------------------------------------------------------------------
# Contributions and moderation
# ---------------------------------------------------------------------------
def test_contribution_is_pending_and_credits_are_server_side(db_path, user_id, make_listing):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    before_balance = credits.get_credit_balance(owner, db_path=db_path)
    before_pending = credits.get_wallet_summary(owner, db_path=db_path)["pending_credits"]

    product_id = make_listing(
        owner_email=config.DEMO_CONTRIBUTOR_EMAIL, approve=False,
        category="Jacket", subcategory="Denim Jacket", title="Test Server Priced Jacket",
        age_min=6, age_max=8, height_min=116, height_max=130,
        chest_min=57, chest_max=67, waist_min=53, waist_max=62,
        size_label="7-8Y", credit_cost=9999,  # must be ignored
    )
    product = exchange.get_product(product_id, db_path=db_path)
    assert product["status"] == "Pending Approval"
    assert product["credit_cost"] == config.CREDIT_VALUES["Jacket"] == 20
    assert product["preference"] == "Exchange"
    assert product["owner_id"] == owner
    assert product["product_code"].startswith("GA-")
    assert product["image_path"] == "assets/product_images/fallback.svg"

    # Listing creates pending potential value, never spendable balance.
    assert credits.get_credit_balance(owner, db_path=db_path) == before_balance
    assert credits.get_wallet_summary(owner, db_path=db_path)["pending_credits"] == before_pending + 20

    # Pending listings cannot be requested.
    requester = user_id(config.DEMO_MAIN_EMAIL)
    with pytest.raises(InvalidStateError):
        exchange.request_exchange(product_id, requester, db_path=db_path)


def test_donation_contribution_has_zero_credit_value(db_path, user_id):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    before_pending = credits.get_wallet_summary(owner, db_path=db_path)["pending_credits"]
    payload = {
        "title": "Test Free Donation Tee", "category": "T-Shirt", "subcategory": "Graphic Tee",
        "color": "Sky Blue", "size_label": "6-7Y", "condition": "Good", "preference": "Donate",
        "location": "Madhapur", "description": "", "age_min": 6, "age_max": 7,
        "height_min": 116, "height_max": 124, "chest_min": 57, "chest_max": 64,
        "waist_min": 53, "waist_max": 60, "original_price": 400,
        "image_path": "assets/product_images/fallback.svg",
    }
    product_id = exchange.create_contribution(owner, payload, db_path=db_path)
    product = exchange.get_product(product_id, db_path=db_path)
    assert product["preference"] == "Donate" and product["credit_cost"] == 0
    assert credits.get_wallet_summary(owner, db_path=db_path)["pending_credits"] == before_pending


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "ab"},
        {"title": "x" * 91},
        {"category": "Spacesuit"},
        {"subcategory": "Denim Jeans"},  # invalid for T-Shirt
        {"size_label": "99-100Y"},
        {"condition": "Mint"},
        {"preference": "Sell"},
        {"location": "A"},
        {"description": "x" * 501},
        {"age_min": 8, "age_max": 7},
        {"height_min": 130, "height_max": 120},
        {"height_min": 30},
        {"age_min": 0},
        {"original_price": -1},
        {"color": "x" * 31},
    ],
)
def test_contribution_validation_rejects_bad_payloads(db_path, user_id, overrides):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    payload = {
        "title": "Test Validation Tee", "category": "T-Shirt", "subcategory": "Graphic Tee",
        "color": "Sky Blue", "size_label": "6-7Y", "condition": "Good", "preference": "Exchange",
        "location": "Madhapur", "description": "Valid description", "age_min": 6, "age_max": 7,
        "height_min": 116, "height_max": 124, "chest_min": 57, "chest_max": 64,
        "waist_min": 53, "waist_max": 60, "original_price": 400,
        "image_path": "assets/product_images/fallback.svg",
    }
    payload.update(overrides)
    before = fetch_one("SELECT COUNT(*) AS n FROM products", db_path=db_path)["n"]
    with pytest.raises(ValidationError):
        exchange.create_contribution(owner, payload, db_path=db_path)
    assert fetch_one("SELECT COUNT(*) AS n FROM products", db_path=db_path)["n"] == before


def test_clothing_requires_chest_and_waist_footwear_requires_foot(db_path, user_id):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    base = {
        "title": "Test Measurements Item", "category": "T-Shirt", "subcategory": "Graphic Tee",
        "color": "Sky Blue", "size_label": "6-7Y", "condition": "Good", "preference": "Exchange",
        "location": "Madhapur", "description": "", "age_min": 6, "age_max": 7,
        "height_min": 116, "height_max": 124, "chest_min": 57, "chest_max": 64,
        "waist_min": 53, "waist_max": 60, "original_price": 400,
        "image_path": "assets/product_images/fallback.svg",
    }
    missing_chest = dict(base, chest_min=None, chest_max=None)
    with pytest.raises(ValidationError):
        exchange.create_contribution(owner, missing_chest, db_path=db_path)
    footwear = dict(base, category="Footwear", subcategory="Sneakers", foot_min=None, foot_max=None)
    with pytest.raises(ValidationError):
        exchange.create_contribution(owner, footwear, db_path=db_path)
    # Footwear stores no clothing measurements even if supplied.
    footwear_valid = dict(
        base, category="Footwear", subcategory="Sneakers", age_min=6, age_max=8,
        height_min=116, height_max=130, foot_min=17.5, foot_max=19.5,
        chest_min=1, chest_max=2, waist_min=1, waist_max=2, size_label="6-7Y",
    )
    product_id = exchange.create_contribution(owner, footwear_valid, db_path=db_path)
    product = exchange.get_product(product_id, db_path=db_path)
    assert product["credit_cost"] == 20
    assert product["foot_min_cm"] == 17.5 and product["foot_max_cm"] == 19.5
    assert product["chest_min_cm"] is None and product["waist_min_cm"] is None


def test_contribution_unknown_owner_raises_not_found(db_path):
    payload = {
        "title": "Test Ghost Owner Tee", "category": "T-Shirt", "subcategory": "Graphic Tee",
        "color": "Sky Blue", "size_label": "6-7Y", "condition": "Good", "preference": "Exchange",
        "location": "Madhapur", "description": "", "age_min": 6, "age_max": 7,
        "height_min": 116, "height_max": 124, "chest_min": 57, "chest_max": 64,
        "waist_min": 53, "waist_max": 60, "original_price": 400,
        "image_path": "assets/product_images/fallback.svg",
    }
    with pytest.raises(NotFoundError):
        exchange.create_contribution(999_999, payload, db_path=db_path)


def test_only_admin_can_review_and_state_machine_is_enforced(db_path, user_id, make_listing):
    admin = user_id(config.DEMO_ADMIN_EMAIL)
    parent = user_id(config.DEMO_MAIN_EMAIL)
    pending_id = make_listing(approve=False, title="Test Review Queue Tee")

    with pytest.raises(PermissionDeniedError):
        exchange.review_contribution(parent, pending_id, True, db_path=db_path)
    assert exchange.get_product(pending_id, db_path=db_path)["status"] == "Pending Approval"

    assert exchange.review_contribution(admin, pending_id, True, db_path=db_path) == "Available"
    assert exchange.get_product(pending_id, db_path=db_path)["status"] == "Available"
    # Reviewing a non-pending item must fail and leave it unchanged.
    with pytest.raises(InvalidStateError):
        exchange.review_contribution(admin, pending_id, False, "Should not apply", db_path=db_path)
    assert exchange.get_product(pending_id, db_path=db_path)["status"] == "Available"

    reject_id = make_listing(approve=False, title="Test Rejection Queue Tee")
    with pytest.raises(ValidationError):
        exchange.review_contribution(admin, reject_id, False, reason="   ", db_path=db_path)
    assert exchange.review_contribution(admin, reject_id, False, reason="Measurements look off", db_path=db_path) == "Rejected"
    rejected = exchange.get_product(reject_id, db_path=db_path)
    assert rejected["status"] == "Rejected"
    assert rejected["rejection_reason"] == "Measurements look off"
    with pytest.raises(NotFoundError):
        exchange.review_contribution(admin, 999_999, True, db_path=db_path)


# ---------------------------------------------------------------------------
# Request lifecycle and credit movement
# ---------------------------------------------------------------------------
def test_full_exchange_moves_credits_only_on_confirmation(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    sneha = user_id("sneha@growagain.demo")
    product_id = make_listing(owner_email=config.DEMO_CONTRIBUTOR_EMAIL, title="Test Full Flow Tee", preference="Exchange")
    cost = exchange.get_product(product_id, db_path=db_path)["credit_cost"]
    assert cost == 10
    p0, r0 = credits.get_credit_balance(priya, db_path=db_path), credits.get_credit_balance(rohan, db_path=db_path)
    requester_tx0 = len(credits.get_transactions(priya, db_path=db_path))
    owner_tx0 = len(credits.get_transactions(rohan, db_path=db_path))
    incoming_before = exchange.count_incoming_pending(rohan, db_path=db_path)

    # Request: no credits move yet.
    request_id = exchange.request_exchange(product_id, priya, "Aarav would love this.", db_path=db_path)
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Requested"
    req = exchange.get_request(request_id, db_path=db_path)
    assert req["status"] == "Pending" and req["credits_amount"] == cost and req["message"] == "Aarav would love this."
    assert exchange.count_incoming_pending(rohan, db_path=db_path) == incoming_before + 1
    assert (credits.get_credit_balance(priya, db_path=db_path), credits.get_credit_balance(rohan, db_path=db_path)) == (p0, r0)
    assert len(credits.get_transactions(priya, db_path=db_path)) == requester_tx0
    assert len(credits.get_transactions(rohan, db_path=db_path)) == owner_tx0

    # A second requester (and a duplicate) cannot create another live request.
    with pytest.raises(InvalidStateError):
        exchange.request_exchange(product_id, sneha, db_path=db_path)
    with pytest.raises(InvalidStateError):
        exchange.request_exchange(product_id, priya, db_path=db_path)
    active = fetch_all(
        "SELECT id, status FROM exchange_requests WHERE product_id = ? AND status IN ('Pending', 'Accepted')",
        (product_id,), db_path=db_path,
    )
    assert active == [{"id": request_id, "status": "Pending"}]

    # The partial unique index is a second line of defence inside SQLite.
    with pytest.raises(sqlite3.IntegrityError):
        with database.connection(db_path) as conn:
            conn.execute(
                "INSERT INTO exchange_requests (product_id, requester_id, owner_id, status, credits_amount, created_at) "
                "VALUES (?, ?, ?, 'Pending', 0, ?)",
                (product_id, sneha, rohan, database.now_iso()),
            )

    # Only the owner may accept; no credits move on acceptance.
    with pytest.raises(PermissionDeniedError):
        exchange.respond_to_request(request_id, priya, True, db_path=db_path)
    with pytest.raises(PermissionDeniedError):
        exchange.respond_to_request(request_id, sneha, True, db_path=db_path)
    assert exchange.respond_to_request(request_id, rohan, True, db_path=db_path) == "Accepted"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Accepted"
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Accepted"
    assert (credits.get_credit_balance(priya, db_path=db_path), credits.get_credit_balance(rohan, db_path=db_path)) == (p0, r0)
    with pytest.raises(InvalidStateError):
        exchange.respond_to_request(request_id, rohan, True, db_path=db_path)
    with pytest.raises(InvalidStateError):
        exchange.respond_to_request(request_id, rohan, False, db_path=db_path)

    # A third party can neither confirm nor trigger a credit movement.
    with pytest.raises(PermissionDeniedError):
        exchange.confirm_exchange(request_id, sneha, db_path=db_path)
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Accepted"

    # Confirmation transfers credits atomically and completes request + product.
    result = exchange.confirm_exchange(request_id, priya, db_path=db_path)
    assert result["credits"] == cost
    assert result["is_donation"] is False
    assert result["requester_id"] == priya and result["owner_id"] == rohan
    assert result["requester_new_balance"] == p0 - cost
    assert result["owner_new_balance"] == r0 + cost
    assert credits.get_credit_balance(priya, db_path=db_path) == p0 - cost
    assert credits.get_credit_balance(rohan, db_path=db_path) == r0 + cost
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Exchanged"
    completed = exchange.get_request(request_id, db_path=db_path)
    assert completed["status"] == "Completed" and completed["completed_at"]

    # Exactly one debit and one credit ledger entry reference this exchange.
    entries = fetch_all(
        "SELECT user_id, amount, tx_type FROM credit_transactions WHERE exchange_id = ? ORDER BY amount",
        (request_id,), db_path=db_path,
    )
    assert entries == [
        {"user_id": priya, "amount": -cost, "tx_type": "exchange_spent"},
        {"user_id": rohan, "amount": cost, "tx_type": "exchange_earned"},
    ]
    assert len(credits.get_transactions(priya, db_path=db_path)) == requester_tx0 + 1
    assert len(credits.get_transactions(rohan, db_path=db_path)) == owner_tx0 + 1
    assert exchange.count_incoming_pending(rohan, db_path=db_path) == incoming_before

    # Completed exchanges are final.
    with pytest.raises(InvalidStateError):
        exchange.confirm_exchange(request_id, rohan, db_path=db_path)
    with pytest.raises(InvalidStateError):
        exchange.request_exchange(product_id, sneha, db_path=db_path)
    assert fetch_all("SELECT user_id, amount, tx_type FROM credit_transactions WHERE exchange_id = ? ORDER BY amount", (request_id,), db_path=db_path) == entries
    # System-wide credits are conserved (welcome bonuses + transfers only).
    assert fetch_one("SELECT SUM(credit_balance) AS s FROM users", db_path=db_path)["s"] == p0 + r0 + credits.get_credit_balance(
        sneha, db_path=db_path
    ) + credits.get_credit_balance(user_id("arjun@growagain.demo"), db_path=db_path)


def test_owner_can_also_confirm_handover(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya)
    exchange.respond_to_request(request_id, rohan, True, db_path=db_path)
    result = exchange.confirm_exchange(request_id, rohan, db_path=db_path)
    assert result["requester_new_balance"] >= 0
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Completed"


def test_confirm_before_acceptance_is_blocked(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya)
    with pytest.raises(InvalidStateError):
        exchange.confirm_exchange(request_id, priya, db_path=db_path)
    with pytest.raises(InvalidStateError):
        exchange.confirm_exchange(request_id, user_id(config.DEMO_CONTRIBUTOR_EMAIL), db_path=db_path)
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Pending"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Requested"


def test_cancel_pending_request_returns_item_to_available(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    sneha = user_id("sneha@growagain.demo")
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya)
    before = credits.get_credit_balance(priya, db_path=db_path)

    with pytest.raises(PermissionDeniedError):
        exchange.cancel_request(request_id, sneha, db_path=db_path)
    exchange.cancel_request(request_id, priya, db_path=db_path)
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Cancelled"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Available"
    assert credits.get_credit_balance(priya, db_path=db_path) == before
    with pytest.raises(InvalidStateError):
        exchange.cancel_request(request_id, priya, db_path=db_path)

    # A cancelled request releases the item for someone else.
    new_request = exchange.request_exchange(product_id, sneha, db_path=db_path)
    assert new_request != request_id
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Requested"
    assert exchange.get_request(new_request, db_path=db_path)["status"] == "Pending"


def test_decline_rejects_request_and_keeps_credits_in_place(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya)
    p0, r0 = credits.get_credit_balance(priya, db_path=db_path), credits.get_credit_balance(rohan, db_path=db_path)
    tx_count = fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"]

    assert exchange.respond_to_request(request_id, rohan, False, "Pickup is too far", db_path=db_path) == "Rejected"
    req = exchange.get_request(request_id, db_path=db_path)
    assert req["status"] == "Rejected" and req["rejection_reason"] == "Pickup is too far"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Available"
    assert (credits.get_credit_balance(priya, db_path=db_path), credits.get_credit_balance(rohan, db_path=db_path)) == (p0, r0)
    assert fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"] == tx_count
    with pytest.raises(InvalidStateError):
        exchange.confirm_exchange(request_id, priya, db_path=db_path)
    with pytest.raises(InvalidStateError):
        exchange.respond_to_request(request_id, rohan, True, db_path=db_path)


def test_owner_accept_is_blocked_if_requester_balance_fell(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya, preference="Exchange")
    _drain_balance(db_path, priya, keep=5)
    owner_before = credits.get_credit_balance(rohan, db_path=db_path)
    with pytest.raises(InsufficientCreditsError):
        exchange.respond_to_request(request_id, rohan, True, db_path=db_path)
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Pending"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Requested"
    assert credits.get_credit_balance(rohan, db_path=db_path) == owner_before
    # Declining remains possible and returns the item to the market.
    exchange.respond_to_request(request_id, rohan, False, "Requester cannot cover it now", db_path=db_path)
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Available"


def test_confirmation_rolls_back_entire_transaction_if_balance_fell(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya, preference="Exchange")
    exchange.respond_to_request(request_id, rohan, True, db_path=db_path)
    _drain_balance(db_path, priya, keep=3)
    p_before = credits.get_credit_balance(priya, db_path=db_path)
    r_before = credits.get_credit_balance(rohan, db_path=db_path)
    tx_before = fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"]

    with pytest.raises(InsufficientCreditsError):
        exchange.confirm_exchange(request_id, priya, db_path=db_path)

    # Statuses and balances must be exactly as before the failed transaction.
    assert exchange.get_request(request_id, db_path=db_path)["status"] == "Accepted"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Accepted"
    assert credits.get_credit_balance(priya, db_path=db_path) == p_before
    assert credits.get_credit_balance(rohan, db_path=db_path) == r_before
    assert fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"] == tx_before
    assert fetch_one(
        "SELECT COUNT(*) AS n FROM credit_transactions WHERE exchange_id = ?", (request_id,), db_path=db_path
    )["n"] == 0


def test_donation_exchange_moves_no_credits_and_accepts_zero_balance(db_path, user_id, make_listing):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    new_parent = _new_parent(db_path)
    _drain_balance(db_path, new_parent, keep=0)  # zero spendable credits
    owner_tx_before = len(credits.get_transactions(owner, db_path=db_path))
    owner_wallet_before = credits.get_wallet_summary(owner, db_path=db_path)
    new_wallet_before = credits.get_wallet_summary(new_parent, db_path=db_path)

    product_id = make_listing(
        owner_email=config.DEMO_CONTRIBUTOR_EMAIL, title="Test Free Donation Hoodie",
        category="Jacket", subcategory="Fleece Hoodie", preference="Donate",
        age_min=6, age_max=8, height_min=116, height_max=130,
        chest_min=57, chest_max=67, waist_min=53, waist_max=62, size_label="7-8Y",
    )
    product = exchange.get_product(product_id, db_path=db_path)
    assert product["credit_cost"] == 0
    request_id = exchange.request_exchange(product_id, new_parent, "Thank you!", db_path=db_path)
    assert exchange.get_request(request_id, db_path=db_path)["credits_amount"] == 0
    exchange.respond_to_request(request_id, owner, True, db_path=db_path)
    result = exchange.confirm_exchange(request_id, owner, db_path=db_path)

    assert result["is_donation"] is True and result["credits"] == 0
    assert result["requester_new_balance"] == 0 and result["owner_new_balance"] == owner_wallet_before["balance"]
    assert len(credits.get_transactions(owner, db_path=db_path)) == owner_tx_before
    assert fetch_all("SELECT id FROM credit_transactions WHERE exchange_id = ?", (request_id,), db_path=db_path) == []
    owner_wallet_after = credits.get_wallet_summary(owner, db_path=db_path)
    new_wallet_after = credits.get_wallet_summary(new_parent, db_path=db_path)
    assert owner_wallet_after["donations_given"] == owner_wallet_before["donations_given"] + 1
    assert owner_wallet_after["completed_exchanges"] == owner_wallet_before["completed_exchanges"] + 1
    assert new_wallet_after["completed_exchanges"] == new_wallet_before["completed_exchanges"] + 1
    assert new_wallet_after["redeemed_credits"] == new_wallet_before["redeemed_credits"]
    assert fetch_one(
        "SELECT COUNT(*) AS n FROM credit_transactions WHERE user_id = ? AND tx_type = 'exchange_spent'",
        (new_parent,), db_path=db_path,
    )["n"] == 0


def test_request_guards_owner_self_role_balance_and_existence(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    admin = user_id(config.DEMO_ADMIN_EMAIL)
    product_id = make_listing(owner_email=config.DEMO_CONTRIBUTOR_EMAIL, title="Test Guards Tee")

    with pytest.raises(NotFoundError):
        exchange.request_exchange(999_999, priya, db_path=db_path)
    with pytest.raises(NotFoundError):
        exchange.request_exchange(product_id, 999_999, db_path=db_path)
    with pytest.raises(PermissionDeniedError):
        exchange.request_exchange(product_id, admin, db_path=db_path)
    # Owner cannot request their own item.
    with pytest.raises(ValidationError):
        exchange.request_exchange(product_id, rohan, db_path=db_path)

    # Insufficient balance at request time.
    new_parent = _new_parent(db_path, email="low.balance@example.com")
    _drain_balance(db_path, new_parent, keep=5)
    with pytest.raises(InsufficientCreditsError):
        exchange.request_exchange(product_id, new_parent, db_path=db_path)
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Available"
    assert fetch_all("SELECT id FROM exchange_requests WHERE product_id = ?", (product_id,), db_path=db_path) == []

    with pytest.raises(NotFoundError):
        exchange.cancel_request(999_999, priya, db_path=db_path)
    with pytest.raises(NotFoundError):
        exchange.respond_to_request(999_999, rohan, True, db_path=db_path)
    with pytest.raises(NotFoundError):
        exchange.confirm_exchange(999_999, priya, db_path=db_path)


def test_concurrent_requests_allow_exactly_one_winner(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    sneha = user_id("sneha@growagain.demo")
    product_id = make_listing(owner_email=config.DEMO_CONTRIBUTOR_EMAIL, title="Test Concurrent Tee")
    barrier = threading.Barrier(2)

    def attempt(uid):
        barrier.wait(timeout=5)
        try:
            rid = exchange.request_exchange(product_id, uid, db_path=db_path)
            return ("ok", rid)
        except InvalidStateError:
            return ("InvalidStateError", None)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, [priya, sneha]))

    assert sorted(o[0] for o in outcomes) == ["InvalidStateError", "ok"]
    winner_request_ids = [o[1] for o in outcomes if o[0] == "ok"]
    assert len(winner_request_ids) == 1
    rows = fetch_all(
        "SELECT id, requester_id, status FROM exchange_requests WHERE product_id = ?", (product_id,), db_path=db_path
    )
    assert len(rows) == 1 and rows[0]["id"] == winner_request_ids[0] and rows[0]["status"] == "Pending"
    assert exchange.get_product(product_id, db_path=db_path)["status"] == "Requested"


def test_listing_and_read_helpers_are_consistent(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id, request_id = _requested(db_path, make_listing, requester_id=priya)

    owner_requests = exchange.get_requests_for_owner(rohan, db_path=db_path)
    assert any(r["id"] == request_id and r["requester_name"] == "Priya Sharma" for r in owner_requests)
    requester_requests = exchange.get_requests_for_requester(priya, statuses=("Pending",), db_path=db_path)
    assert any(r["id"] == request_id and r["owner_name"] == "Rohan Mehta" for r in requester_requests)
    assert all(r["status"] == "Pending" for r in requester_requests)
    all_pending = exchange.get_all_requests(status="Pending", db_path=db_path)
    assert any(r["id"] == request_id for r in all_pending)
    assert all(r["status"] == "Pending" for r in all_pending)
    assert any(p["id"] == product_id for p in exchange.list_my_products(rohan, db_path=db_path))
    assert any(p["id"] == product_id for p in exchange.list_all_products(status="Requested", db_path=db_path))
    own_available = exchange.list_my_products(priya, db_path=db_path)
    assert all(p["owner_id"] == priya for p in own_available)
    assert exchange.get_product(999_999, db_path=db_path) is None
    assert exchange.get_request(999_999, db_path=db_path) is None
