"""Sustainability impact analytics, notifications and admin reporting queries.

Actual recorded facts (users, listings, completed exchanges, credit ledger
flows) are kept separate from estimates (money saved, textile waste avoided).
Estimates are computed only from documented, illustrative assumptions in
config.py and the synthetic listing prices.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Optional

import config
import database

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    new_year, month0 = divmod(total, 12)
    return new_year, month0 + 1


def get_impact_summary(db_path: Optional[str | Path] = None, today: Optional[date] = None) -> dict[str, Any]:
    """Return actual counts plus clearly separated estimates."""
    with database.connection(db_path) as conn:
        total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        total_parents = int(conn.execute("SELECT COUNT(*) FROM users WHERE role = 'parent'").fetchone()[0])
        contributed = int(conn.execute("SELECT COUNT(*) FROM products WHERE status <> 'Rejected'").fetchone()[0])
        pending_review = int(conn.execute("SELECT COUNT(*) FROM products WHERE status = 'Pending Approval'").fetchone()[0])
        available = int(conn.execute("SELECT COUNT(*) FROM products WHERE status = 'Available'").fetchone()[0])
        exchanged = conn.execute(
            "SELECT p.category, p.original_price FROM exchange_requests r JOIN products p ON p.id = r.product_id "
            "WHERE r.status = 'Completed'"
        ).fetchall()
        credit_flow = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM credit_transactions WHERE tx_type = 'exchange_earned'"
        ).fetchone()[0]
        donations = int(conn.execute(
            "SELECT COUNT(*) FROM exchange_requests WHERE status = 'Completed' AND credits_amount = 0"
        ).fetchone()[0])
        credits_in_wallets = int(conn.execute("SELECT COALESCE(SUM(credit_balance), 0) FROM users").fetchone()[0])

    successful = len(exchanged)
    money_saved = 0.0
    waste_kg = 0.0
    for row in exchanged:
        money_saved += float(row["original_price"] or 0)
        waste_kg += float(config.Waste_KG_BY_CATEGORY.get(row["category"], 0.0))

    return {
        # ---- Actual recorded data in this demo database ----
        "total_users": total_users,
        "total_parents": total_parents,
        "total_contributed_items": contributed,
        "pending_review_items": pending_review,
        "available_items": available,
        "successful_exchanges": successful,
        "credit_exchanges": int(successful - donations),
        "donations_completed": donations,
        "credits_circulated": int(credit_flow),
        "credits_in_wallets": credits_in_wallets,
        # ---- Estimates derived using documented assumptions ----
        "estimated_money_saved_inr": float(round(money_saved, 0)),
        "estimated_waste_avoided_kg": float(round(waste_kg, 1)),
        "assumptions": config.IMPACT_ASSUMPTIONS,
        "waste_factors_kg": dict(config.Waste_KG_BY_CATEGORY),
        "actuals_note": "Users, contributions, available items, completed exchanges and credits circulated are counted directly from recorded database rows.",
        "estimates_note": "Money saved and textile waste avoided are estimates from synthetic listing prices and illustrative category weights.",
        "as_of": (today or date.today()).isoformat(),
    }


def get_category_exchange_counts(db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT p.category, COUNT(*) AS exchanges FROM exchange_requests r "
            "JOIN products p ON p.id = r.product_id WHERE r.status = 'Completed' GROUP BY p.category"
        ).fetchall()
    counts = {r["category"]: int(r["exchanges"]) for r in rows}
    return [{"category": c, "exchanges": counts.get(c, 0)} for c in config.CATEGORIES]


def get_monthly_exchange_trend(months: int = 6, db_path: Optional[str | Path] = None,
                               today: Optional[date] = None) -> list[dict]:
    """Completed exchanges per calendar month for the last ``months`` months."""
    months = max(1, int(months))
    today = today or date.today()
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT completed_at FROM exchange_requests WHERE status = 'Completed' AND completed_at IS NOT NULL"
        ).fetchall()
    counts: dict[str, int] = {}
    for row in rows:
        completed = str(row["completed_at"])
        if len(completed) >= 7:
            key = completed[:7]
            counts[key] = counts.get(key, 0) + 1

    trend = []
    for offset in range(months - 1, -1, -1):
        year, month = _shift_month(today.year, today.month, -offset)
        key = f"{year:04d}-{month:02d}"
        trend.append({
            "month": key,
            "label": f"{MONTH_LABELS[month - 1]} {year}",
            "short_label": MONTH_LABELS[month - 1],
            "exchanges": counts.get(key, 0),
        })
    return trend


# ---------------------------------------------------------------------------
# Admin reporting
# ---------------------------------------------------------------------------
def get_admin_metrics(db_path: Optional[str | Path] = None) -> dict[str, int]:
    with database.connection(db_path) as conn:
        return {
            "total_users": int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]),
            "parents": int(conn.execute("SELECT COUNT(*) FROM users WHERE role = 'parent'").fetchone()[0]),
            "total_items": int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]),
            "pending_approvals": int(conn.execute("SELECT COUNT(*) FROM products WHERE status = 'Pending Approval'").fetchone()[0]),
            "available_items": int(conn.execute("SELECT COUNT(*) FROM products WHERE status = 'Available'").fetchone()[0]),
            "active_requests": int(conn.execute("SELECT COUNT(*) FROM exchange_requests WHERE status IN ('Pending', 'Accepted')").fetchone()[0]),
            "completed_exchanges": int(conn.execute("SELECT COUNT(*) FROM exchange_requests WHERE status = 'Completed'").fetchone()[0]),
            "credits_in_wallets": int(conn.execute("SELECT COALESCE(SUM(credit_balance), 0) FROM users").fetchone()[0]),
        }


def list_users_with_details(db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT u.id, u.name, u.email, u.role, u.location, u.credit_balance, u.created_at, "
            "c.name AS child_name, c.age_years AS child_age, c.height_cm AS child_height, "
            "(SELECT COUNT(*) FROM products p WHERE p.owner_id = u.id) AS listings, "
            "(SELECT COUNT(*) FROM exchange_requests r WHERE r.status = 'Completed' AND (r.owner_id = u.id OR r.requester_id = u.id)) AS completed_exchanges "
            "FROM users u LEFT JOIN children c ON c.user_id = u.id ORDER BY u.id"
        ).fetchall()
    return [dict(r) for r in rows]


def list_all_transactions(limit: Optional[int] = None, db_path: Optional[str | Path] = None) -> list[dict]:
    sql = (
        "SELECT t.id, t.user_id, u.name AS user_name, t.amount, t.tx_type, t.product_id, t.exchange_id, "
        "t.description, t.created_at, p.title AS product_title "
        "FROM credit_transactions t JOIN users u ON u.id = t.user_id "
        "LEFT JOIN products p ON p.id = t.product_id ORDER BY t.created_at DESC, t.id DESC"
    )
    params: list[Any] = []
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Notifications and activity feed
# ---------------------------------------------------------------------------
def get_notifications(user_id: int, limit: int = 8, db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY is_read ASC, created_at DESC, id DESC LIMIT ?",
            (user_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


def unread_notification_count(user_id: int, db_path: Optional[str | Path] = None) -> int:
    with database.connection(db_path) as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0", (user_id,)
        ).fetchone()[0])


def mark_notifications_read(user_id: int, notification_id: Optional[int] = None,
                            db_path: Optional[str | Path] = None) -> None:
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            if notification_id is None:
                conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
            else:
                conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND id = ?", (user_id, notification_id))


def get_recent_activities(user_id: int, limit: int = 6, db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, action, entity_type, entity_id, detail, created_at FROM activities "
            "WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (user_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]
