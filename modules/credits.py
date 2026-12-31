"""Growth Credit wallet and ledger helpers.

Policy implemented here
-----------------------
* Contribution credits are **pending** (potential) while an item is awaiting
  approval or still listed. They are not spendable.
* Credits are only added to a contributor's balance when an exchange is
  confirmed (see modules.exchange.confirm_exchange).
* A receiver's credits are only deducted when that exchange is confirmed.
* Every balance change is written together with a ledger row inside one
  SQLite transaction, and balances can never become negative.
* New parents receive a one-time welcome bonus, recorded separately as
  ``welcome_bonus`` so it is not confused with contribution earnings.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import config
import database
from modules.errors import InsufficientCreditsError, NotFoundError, ValidationError

TX_TYPE_LABELS = {
    "welcome_bonus": "Welcome bonus",
    "exchange_earned": "Exchange earned",
    "exchange_spent": "Exchange redeemed",
    "admin_adjustment": "Admin adjustment",
}
PENDING_STATUSES = ("Pending Approval", "Available", "Requested", "Accepted")


def credit_value_for(category: str, preference: str = "Exchange") -> int:
    """Server-side credit value. Donations cost/earn zero credits."""
    if category not in config.CREDIT_VALUES:
        raise ValidationError(f"Unknown category '{category}'.")
    if preference not in ("Exchange", "Donate"):
        raise ValidationError("Preference must be 'Exchange' or 'Donate'.")
    if preference == "Donate":
        return 0
    return int(config.CREDIT_VALUES[category])


def apply_credit_entry(
    conn,
    user_id: int,
    amount: int,
    tx_type: str,
    description: str,
    product_id: Optional[int] = None,
    exchange_id: Optional[int] = None,
    created_at: Optional[str] = None,
) -> int:
    """Insert a ledger row and update the balance atomically.

    MUST be called inside an open transaction owned by the caller. Raises
    InsufficientCreditsError before changing anything if a debit would make
    the balance negative. Returns the new balance.
    """
    if not isinstance(amount, int) or amount == 0:
        raise ValidationError("Credit amount must be a non-zero integer.")
    user = conn.execute("SELECT id, credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise NotFoundError("User account not found.")

    if amount < 0:
        debit = abs(amount)
        cur = conn.execute(
            "UPDATE users SET credit_balance = credit_balance - ? WHERE id = ? AND credit_balance >= ?",
            (debit, user_id, debit),
        )
        if cur.rowcount != 1:
            balance = int(user["credit_balance"])
            raise InsufficientCreditsError(
                f"This exchange needs {debit} credits but the wallet only has {balance}."
            )
    else:
        conn.execute(
            "UPDATE users SET credit_balance = credit_balance + ? WHERE id = ?",
            (amount, user_id),
        )

    conn.execute(
        "INSERT INTO credit_transactions (user_id, amount, tx_type, product_id, exchange_id, description, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, amount, tx_type, product_id, exchange_id, description, created_at or database.now_iso()),
    )
    return int(conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()[0])


def get_credit_balance(user_id: int, db_path: Optional[str | Path] = None) -> int:
    with database.connection(db_path) as conn:
        row = conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise NotFoundError("User account not found.")
        return int(row["credit_balance"])


def get_wallet_summary(user_id: int, db_path: Optional[str | Path] = None) -> dict[str, Any]:
    """Return actual balance, pending contribution value and earned/redeemed totals."""
    with database.connection(db_path) as conn:
        user = conn.execute("SELECT id, credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            raise NotFoundError("User account not found.")

        pending = conn.execute(
            "SELECT COALESCE(SUM(credit_cost), 0) AS total, COUNT(*) AS items FROM products "
            "WHERE owner_id = ? AND credit_cost > 0 AND status IN (?, ?, ?, ?)",
            (user_id, *PENDING_STATUSES),
        ).fetchone()
        earned = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM credit_transactions WHERE user_id = ? AND amount > 0 AND tx_type = 'exchange_earned'",
            (user_id,),
        ).fetchone()["total"]
        redeemed = conn.execute(
            "SELECT COALESCE(ABS(SUM(amount)), 0) AS total FROM credit_transactions WHERE user_id = ? AND amount < 0",
            (user_id,),
        ).fetchone()["total"]
        bonus = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM credit_transactions WHERE user_id = ? AND amount > 0 AND tx_type = 'welcome_bonus'",
            (user_id,),
        ).fetchone()["total"]
        other_positive = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM credit_transactions WHERE user_id = ? AND amount > 0 AND tx_type NOT IN ('exchange_earned', 'welcome_bonus')",
            (user_id,),
        ).fetchone()["total"]
        fulfilled = conn.execute(
            "SELECT COUNT(*) AS c FROM exchange_requests WHERE (owner_id = ? OR requester_id = ?) AND status = 'Completed'",
            (user_id, user_id),
        ).fetchone()["c"]
        donated = conn.execute(
            "SELECT COUNT(*) AS c FROM exchange_requests WHERE owner_id = ? AND status = 'Completed' AND credits_amount = 0",
            (user_id,),
        ).fetchone()["c"]

    return {
        "balance": int(user["credit_balance"]),
        "pending_credits": int(pending["total"]),
        "pending_item_count": int(pending["items"]),
        "earned_credits": int(earned),
        "redeemed_credits": int(redeemed),
        "welcome_credits": int(bonus),
        "other_credits": int(other_positive),
        "completed_exchanges": int(fulfilled),
        "donations_given": int(donated),
    }


def get_transactions(user_id: int, limit: Optional[int] = None, db_path: Optional[str | Path] = None) -> list[dict]:
    sql = (
        "SELECT t.id, t.user_id, t.amount, t.tx_type, t.product_id, t.exchange_id, t.description, t.created_at, "
        "p.title AS product_title, p.category AS product_category "
        "FROM credit_transactions t LEFT JOIN products p ON p.id = t.product_id "
        "WHERE t.user_id = ? ORDER BY t.created_at DESC, t.id DESC"
    )
    params: list[Any] = [user_id]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["type_label"] = TX_TYPE_LABELS.get(item["tx_type"], item["tx_type"].replace("_", " ").title())
        out.append(item)
    return out
