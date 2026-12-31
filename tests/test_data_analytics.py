"""Tests for the synthetic dataset, seed invariants and impact analytics."""
from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

import pytest

import config
from conftest import fetch_all, fetch_one
from modules import analytics, authentication, seed

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Synthetic dataset files
# ---------------------------------------------------------------------------
def test_products_csv_has_required_synthetic_catalogue():
    with open(config.PRODUCTS_CSV, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == config.DATASET_SIZE == 168 >= 150
    assert len({r["product_id"] for r in rows}) == len(rows)
    assert len({r["image_file"] for r in rows}) == len(rows)
    assert {r["category"] for r in rows} == set(config.CATEGORIES)
    assert {r["status"] for r in rows} <= set(config.PRODUCT_STATUSES)
    assert {r["status"] for r in rows} == {"Available", "Pending Approval", "Rejected", "Exchanged"}
    assert {r["condition"] for r in rows} <= set(config.CONDITIONS)
    assert {r["location"] for r in rows} <= set(config.HYDERABAD_LOCATIONS)
    assert {r["owner_email"] for r in rows} <= set(config.DEMO_PARENT_EMAILS)
    for row in rows:
        assert len(row["product_name"]) >= 3
        assert "synthetic" in row["description"].lower()
        assert row["image_file"].endswith(".svg")
        assert row["size_label"] in config.SIZE_CODES
        if row["category"] == "Footwear":
            assert row["foot_min_cm"] and row["foot_max_cm"]
            assert row["credit_cost"] == ("0" if row["preference"] == "Donate" else str(config.CREDIT_VALUES["Footwear"]))
        else:
            assert row["chest_min_cm"] and row["waist_min_cm"]
            assert row["credit_cost"] == ("0" if row["preference"] == "Donate" else str(config.CREDIT_VALUES[row["category"]]))

    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    assert counts["Exchanged"] == config.DATASET_HISTORY_COUNT == 22
    assert counts["Pending Approval"] == config.DATASET_PENDING_COUNT == 9
    assert counts["Rejected"] == config.DATASET_REJECTED_COUNT == 3
    assert counts["Available"] == 134
    assert counts.get("Requested", 0) == 0 and counts.get("Accepted", 0) == 0


def test_growth_csv_covers_all_four_demo_children():
    with open(config.SAMPLE_GROWTH_CSV, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 22
    assert {r["child_name"] for r in rows} == {"Aarav", "Anaya", "Kabir", "Diya"}
    assert {r["parent_email"] for r in rows} == set(config.DEMO_PARENT_EMAILS)
    for row in rows:
        assert 1 <= float(row["recorded_age_years"]) <= 16
        assert 50 <= float(row["height_cm"]) <= 200
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["recorded_date"])


def test_every_product_image_is_a_local_svg_without_external_urls():
    with open(config.PRODUCTS_CSV, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        path = config.PRODUCT_IMAGE_DIR / row["image_file"]
        assert path.exists(), f"Missing image: {path}"
        text = path.read_text(encoding="utf-8")
        assert "<svg" in text and "</svg>" in text
        # The only http:// string permitted is the SVG XML namespace itself.
        stripped = text.replace('xmlns="http://www.w3.org/2000/svg"', "")
        assert "http://" not in stripped and "https://" not in stripped
        assert "<image" not in stripped.lower()
    assert config.LOGO_SVG.exists()


def test_seeded_database_matches_dataset(db_path):
    assert fetch_one("SELECT COUNT(*) AS n FROM products", db_path=db_path)["n"] == 168
    assert fetch_one("SELECT COUNT(*) AS n FROM users", db_path=db_path)["n"] == len(config.DEMO_ACCOUNTS) == 5
    assert fetch_one("SELECT COUNT(*) AS n FROM users WHERE role = 'parent'", db_path=db_path)["n"] == 4
    assert fetch_one("SELECT COUNT(*) AS n FROM children", db_path=db_path)["n"] == 4
    assert fetch_one("SELECT COUNT(*) AS n FROM growth_records", db_path=db_path)["n"] == 22
    assert fetch_one("SELECT COUNT(*) AS n FROM exchange_requests", db_path=db_path)["n"] == 22
    for account in config.DEMO_ACCOUNTS:
        user = authentication.get_user_by_email(account["email"], db_path=db_path)
        assert user is not None and user["name"] == account["name"] and user["role"] == account["role"]
        assert user["location"] == account["location"]
        raw = fetch_one("SELECT password_hash FROM users WHERE id = ?", (user["id"],), db_path=db_path)
        assert raw["password_hash"] != account["password"]
        if account["role"] == "parent":
            child = authentication.get_child_profile(user["id"], db_path=db_path)
            assert child["name"] == account["child"]["name"]
            assert child["height_cm"] == account["child"]["height_cm"]
    # Every Exchanged product has exactly one Completed request pointing at it.
    mismatches = fetch_one(
        "SELECT COUNT(*) AS n FROM products p WHERE p.status = 'Exchanged' AND "
        "(SELECT COUNT(*) FROM exchange_requests r WHERE r.product_id = p.id AND r.status = 'Completed') <> 1",
        db_path=db_path,
    )["n"]
    assert mismatches == 0
    # No non-Exchanged product has a Completed request.
    orphans = fetch_one(
        "SELECT COUNT(*) AS n FROM exchange_requests r JOIN products p ON p.id = r.product_id "
        "WHERE r.status = 'Completed' AND p.status <> 'Exchanged'", db_path=db_path,
    )["n"]
    assert orphans == 0


def test_bootstrap_is_idempotent(db_path):
    before = {
        "users": fetch_one("SELECT COUNT(*) AS n FROM users", db_path=db_path)["n"],
        "products": fetch_one("SELECT COUNT(*) AS n FROM products", db_path=db_path)["n"],
        "tx": fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"],
    }
    seed.bootstrap_database(db_path=db_path)
    after = {
        "users": fetch_one("SELECT COUNT(*) AS n FROM users", db_path=db_path)["n"],
        "products": fetch_one("SELECT COUNT(*) AS n FROM products", db_path=db_path)["n"],
        "tx": fetch_one("SELECT COUNT(*) AS n FROM credit_transactions", db_path=db_path)["n"],
    }
    assert after == before


# ---------------------------------------------------------------------------
# Impact analytics
# ---------------------------------------------------------------------------
def test_impact_summary_actuals_and_estimates_are_separate_and_consistent(db_path):
    summary = analytics.get_impact_summary(db_path=db_path, today=date(2026, 12, 29))
    assert summary["as_of"] == "2026-12-29"
    assert summary["total_users"] == 5
    assert summary["total_parents"] == 4
    assert summary["total_contributed_items"] == 165
    assert summary["pending_review_items"] == 9
    assert summary["available_items"] == 134
    assert summary["successful_exchanges"] == 22
    assert summary["credit_exchanges"] + summary["donations_completed"] == 22
    exchanged = fetch_all(
        "SELECT p.category, p.original_price, p.credit_cost FROM exchange_requests r "
        "JOIN products p ON p.id = r.product_id WHERE r.status = 'Completed'", db_path=db_path
    )
    assert summary["donations_completed"] == sum(1 for row in exchanged if row["credit_cost"] == 0)
    expected_money = round(sum(float(r["original_price"] or 0) for r in exchanged), 0)
    expected_waste = round(sum(config.Waste_KG_BY_CATEGORY[r["category"]] for r in exchanged), 1)
    assert summary["estimated_money_saved_inr"] == expected_money
    assert summary["estimated_waste_avoided_kg"] == expected_waste
    expected_flow = fetch_one(
        "SELECT COALESCE(SUM(amount), 0) AS s FROM credit_transactions WHERE tx_type = 'exchange_earned'", db_path=db_path
    )["s"]
    assert summary["credits_circulated"] == expected_flow
    assert summary["credits_in_wallets"] == fetch_one("SELECT SUM(credit_balance) AS s FROM users", db_path=db_path)["s"]
    assert summary["waste_factors_kg"] == config.Waste_KG_BY_CATEGORY
    assert summary["assumptions"] == config.IMPACT_ASSUMPTIONS
    assert "counted directly" in summary["actuals_note"]
    assert "estimates" in summary["estimates_note"].lower()


def test_category_exchange_counts_cover_every_category(db_path):
    rows = analytics.get_category_exchange_counts(db_path=db_path)
    assert [r["category"] for r in rows] == config.CATEGORIES
    assert all(isinstance(r["exchanges"], int) and r["exchanges"] >= 0 for r in rows)
    assert sum(r["exchanges"] for r in rows) == 22
    db_counts = {r["category"]: r["n"] for r in fetch_all(
        "SELECT p.category, COUNT(*) AS n FROM exchange_requests r JOIN products p ON p.id = r.product_id "
        "WHERE r.status = 'Completed' GROUP BY p.category", db_path=db_path
    )}
    for row in rows:
        assert row["exchanges"] == db_counts.get(row["category"], 0)


def test_monthly_exchange_trend_calendar_buckets(db_path):
    rows = analytics.get_monthly_exchange_trend(months=6, db_path=db_path, today=date(2026, 12, 29))
    assert [r["month"] for r in rows] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert [r["short_label"] for r in rows] == ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert rows[0]["label"] == "Jul 2026" and rows[-1]["label"] == "Dec 2026"
    assert all(r["exchanges"] >= 0 for r in rows)
    # Seeded completed exchanges live within the trailing six months of seeding time.
    assert sum(r["exchanges"] for r in rows) == 22

    # Year boundary: three months ending February 2026.
    boundary = analytics.get_monthly_exchange_trend(months=3, db_path=db_path, today=date(2026, 2, 15))
    assert [r["month"] for r in boundary] == ["2025-12", "2026-01", "2026-02"]
    assert [r["short_label"] for r in boundary] == ["Dec", "Jan", "Feb"]
    assert [r["label"] for r in boundary] == ["Dec 2025", "Jan 2026", "Feb 2026"]
    # The seed data is generated relative to "now" (Dec 2026), so these old months have no rows.
    assert sum(r["exchanges"] for r in boundary) == 0

    # Defensive minimum of one month.
    one = analytics.get_monthly_exchange_trend(months=0, db_path=db_path, today=date(2026, 12, 29))
    assert len(one) == 1 and one[0]["month"] == "2026-12"


def test_admin_metrics_match_database(db_path):
    metrics = analytics.get_admin_metrics(db_path=db_path)
    assert metrics["total_users"] == 5
    assert metrics["parents"] == 4
    assert metrics["total_items"] == 168
    assert metrics["pending_approvals"] == 9
    assert metrics["available_items"] == 134
    assert metrics["active_requests"] == 0
    assert metrics["completed_exchanges"] == 22
    assert metrics["credits_in_wallets"] == fetch_one("SELECT SUM(credit_balance) AS s FROM users", db_path=db_path)["s"]


def test_user_listing_and_ledger_admin_views(db_path, user_id):
    users = analytics.list_users_with_details(db_path=db_path)
    assert len(users) == 5
    for user in users:
        assert "password_hash" not in user
        assert user["listings"] >= 0 and user["completed_exchanges"] >= 0
    priya = next(u for u in users if u["email"] == config.DEMO_MAIN_EMAIL)
    assert priya["child_name"] == "Aarav"
    admin = next(u for u in users if u["email"] == config.DEMO_ADMIN_EMAIL)
    assert admin["child_name"] is None and admin["role"] == "admin"

    ledger = analytics.list_all_transactions(db_path=db_path)
    assert ledger
    assert "user_name" in ledger[0] and "product_title" in ledger[0]
    ordered = [(t["created_at"], t["id"]) for t in ledger]
    assert ordered == sorted(ordered, reverse=True)
    assert sum(t["amount"] for t in ledger) == fetch_one(
        "SELECT SUM(credit_balance) AS s FROM users", db_path=db_path
    )["s"]
    limited = analytics.list_all_transactions(limit=5, db_path=db_path)
    assert len(limited) == 5 and [t["id"] for t in limited] == [t["id"] for t in ledger[:5]]


def test_notifications_and_activity_feed(db_path, user_id):
    owner = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    before_unread = analytics.unread_notification_count(owner, db_path=db_path)
    # Give the account a known unread notification so the test does not depend on seed read flags.
    import database
    with database.connection(db_path) as conn:
        conn.execute(
            "INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, 'Test unread', 'Body', 'info', 0, ?)",
            (owner, database.now_iso()),
        )
    assert analytics.unread_notification_count(owner, db_path=db_path) == before_unread + 1
    notes = analytics.get_notifications(owner, limit=50, db_path=db_path)
    unread = [n for n in notes if not n["is_read"]]
    assert len(unread) == before_unread + 1
    target = next(n for n in notes if n["title"] == "Test unread")
    analytics.mark_notifications_read(owner, notification_id=target["id"], db_path=db_path)
    assert analytics.unread_notification_count(owner, db_path=db_path) == before_unread
    analytics.mark_notifications_read(owner, db_path=db_path)
    assert analytics.unread_notification_count(owner, db_path=db_path) == 0

    activities = analytics.get_recent_activities(owner, limit=5, db_path=db_path)
    assert len(activities) <= 5
    assert all(a["detail"] for a in activities)
    # Seeded users have activity history.
    assert analytics.get_recent_activities(owner, db_path=db_path)
