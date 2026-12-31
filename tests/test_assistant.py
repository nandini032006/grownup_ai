"""Tests for GrowBuddy's deterministic parser, grounded handlers and chat log."""
from __future__ import annotations

import pytest

import config
from conftest import fetch_one
from modules import assistant, authentication, credits, exchange, growth_prediction


# ---------------------------------------------------------------------------
# Deterministic parsing
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "message,intent",
    [
        ("My child is 6 years old and needs a T-shirt.", "recommend"),
        ("Show footwear suitable for my child.", "recommend"),
        ("Find clothes within my credits.", "recommend"),
        ("What clothes should I donate?", "donate_advice"),
        ("How many credits can I earn?", "earn_credits"),
        ("Predict my child's future size.", "growth"),
        ("What is my credit balance?", "wallet"),
        ("Show my requests", "exchange_status"),
        ("hello", "greeting"),
        ("thanks", "thanks"),
        ("Tell me a joke about spaceships", "fallback"),
    ],
)
def test_rule_based_intents(message, intent):
    assert assistant.parse_message(message)["intent"] == intent


def test_parser_extracts_category_age_and_size_slots():
    parsed = assistant.parse_message("My child is 6 years old and needs a T-shirt.")
    assert parsed["intent"] == "recommend"
    assert parsed["slots"]["category"] == "T-Shirt"
    assert parsed["slots"]["age_years"] == 6.0
    assert parsed["slots"]["within_my_credits"] is False

    sized = assistant.parse_message("Show me a 6-7Y dress under 15 credits in Madhapur")
    assert sized["slots"]["category"] == "Dress"
    assert sized["slots"]["size_label"] == "6-7Y"
    assert sized["slots"]["max_credits"] == 15
    assert sized["slots"]["location"] == "Madhapur"


def test_empty_and_overlong_messages_are_handled_without_crashing(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    empty = assistant.respond("   ", uid, db_path=db_path)
    assert empty["metadata"]["intent"] == "fallback"
    long = assistant.respond("x" * 1000, uid, db_path=db_path)
    assert long["metadata"]["intent"] == "fallback"
    assert "too long" in long["reply"].lower() or "keep it under" in long["reply"].lower()


# ---------------------------------------------------------------------------
# Grounded responses
# ---------------------------------------------------------------------------
def test_recommend_reply_is_grounded_in_available_inventory(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    result = assistant.respond("My child is 6 years old and needs a T-shirt.", uid, db_path=db_path)
    meta = result["metadata"]
    assert meta["intent"] == "recommend"
    assert meta["parser"] == "rule_based_local"
    assert meta["effective_budget"] is None
    assert 1 <= len(meta["product_ids"]) <= 3
    assert meta["product_ids"] == [s["id"] for s in meta["shortlist"]]
    assert meta["child_used"] == {"name": "Aarav", "age_years": 6.0, "height_cm": 118.0, "ad_hoc": False}
    assert meta["best_score"] == max(s["match_percentage"] for s in meta["shortlist"])
    assert len(meta["steps"]) >= 4

    for short in meta["shortlist"]:
        row = fetch_one(
            "SELECT p.id, p.status, p.owner_id, p.category, p.title, p.credit_cost FROM products p WHERE p.id = ?",
            (short["id"],), db_path=db_path,
        )
        assert row["status"] == "Available" and row["owner_id"] != uid
        assert row["category"] in ("T-Shirt", "Shirt")  # T-Shirt plus close alternative
        assert short["explanation"].startswith("Recommended because")
        assert short["fit_summary"]
        assert row["title"] in result["reply"]
    top_title = fetch_one("SELECT title FROM products WHERE id = ?", (meta["product_ids"][0],), db_path=db_path)["title"]
    assert top_title in result["reply"]
    assert "not a probability" in result["reply"]


def test_recommend_within_credits_caps_budget_to_balance(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    balance = credits.get_credit_balance(uid, db_path=db_path)
    result = assistant.respond("Find clothes within my credits.", uid, db_path=db_path)
    meta = result["metadata"]
    assert meta["intent"] == "recommend"
    assert meta["effective_budget"] == balance
    for pid in meta["product_ids"]:
        product = exchange.get_product(pid, db_path=db_path)
        assert product["credit_cost"] <= balance
        assert product["category"] in config.CLOTHING_CATEGORIES
    assert "top" in result["reply"].lower()


def test_explicit_budget_is_respected_and_capped(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    result = assistant.respond("Show me a T-shirt under 10 credits.", uid, db_path=db_path)
    meta = result["metadata"]
    assert meta["effective_budget"] == 10
    for pid in meta["product_ids"]:
        assert exchange.get_product(pid, db_path=db_path)["credit_cost"] <= 10


def test_ad_hoc_age_is_not_saved_to_child_profile(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    before = authentication.get_child_profile(uid, db_path=db_path)
    result = assistant.respond("My child is 9 years old and needs a T-shirt.", uid, db_path=db_path)
    meta = result["metadata"]
    if meta.get("product_ids"):
        assert meta["child_used"]["age_years"] == 9.0
        assert meta["child_used"]["ad_hoc"] is True
    after = authentication.get_child_profile(uid, db_path=db_path)
    assert (after["age_years"], after["height_cm"]) == (before["age_years"], before["height_cm"])
    assert "used the age you mentioned" in result["reply"]


def test_growth_handler_matches_prediction_module(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    child = authentication.get_child_profile(uid, db_path=db_path)
    result = assistant.respond("Predict my child's future size.", uid, db_path=db_path)
    meta = result["metadata"]
    assert meta["intent"] == "growth"
    prediction = meta["prediction"]
    direct = growth_prediction.predict_growth(child["id"], db_path=db_path)
    assert prediction["anchor_height_cm"] == direct["anchor_height_cm"] == 118.0
    assert prediction["slope_used_cm_per_year"] == direct["slope_used_cm_per_year"]
    assert "experimental" in result["reply"].lower()
    assert "not medical advice" in result["reply"].lower()
    assert f"{prediction['three_month']['height_cm']:g} cm" in result["reply"]
    assert f"{prediction['six_month']['height_cm']:g} cm" in result["reply"]
    assert len(meta["steps"]) >= 4


def test_wallet_handler_reads_real_wallet(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    result = assistant.respond("What is my credit balance?", uid, db_path=db_path)
    meta = result["metadata"]
    wallet = credits.get_wallet_summary(uid, db_path=db_path)
    assert meta["intent"] == "wallet"
    assert meta["wallet"] == wallet
    assert f"Spendable balance: {wallet['balance']} credits" in result["reply"]
    assert f"Pending contribution credits: {wallet['pending_credits']} credits" in result["reply"]


def test_earn_credits_handler_lists_platform_rates_and_pending(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    result = assistant.respond("How many credits can I earn?", uid, db_path=db_path)
    meta = result["metadata"]
    wallet = credits.get_wallet_summary(uid, db_path=db_path)
    assert meta["intent"] == "earn_credits"
    assert meta["wallet"] == wallet
    for category, value in config.CREDIT_VALUES.items():
        assert f"{category}: **{value} credits**" in result["reply"]
    assert "Donations earn **0 credits**" in result["reply"]
    assert f"Pending contribution credits: **{wallet['pending_credits']}**" in result["reply"]
    assert wallet["pending_credits"] > 0


def test_donate_advice_handler_uses_child_and_inventory(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    result = assistant.respond("What clothes should I donate?", uid, db_path=db_path)
    meta = result["metadata"]
    assert meta["intent"] == "donate_advice"
    assert meta["scope"] == "6-7Y"
    assert "Aarav" in result["reply"]
    assert "6-7Y" in result["reply"]
    assert "Donate" in result["reply"]
    assert isinstance(meta["inventory_gaps"], list) and len(meta["inventory_gaps"]) >= 1
    assert len(meta["steps"]) >= 4


def test_exchange_status_handler_reflects_new_request(db_path, user_id, make_listing):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    product_id = make_listing(owner_email=config.DEMO_CONTRIBUTOR_EMAIL, title="Test Status Tee")
    request_id = exchange.request_exchange(product_id, priya, "Status test", db_path=db_path)

    owner_view = assistant.respond("Show my requests", rohan, db_path=db_path)
    assert owner_view["metadata"]["intent"] == "exchange_status"
    assert "**Incoming requests:** 1 pending" in owner_view["reply"]
    assert "Priya Sharma" in owner_view["reply"]
    assert "Test Status Tee" in owner_view["reply"]
    assert owner_view["metadata"]["quick_actions"]

    requester_view = assistant.respond("Show my requests", priya, db_path=db_path)
    assert "**My requests:** 1 pending" in requester_view["reply"]
    assert "Test Status Tee" in requester_view["reply"]

    # After acceptance, the owner is prompted to confirm the handover.
    exchange.respond_to_request(request_id, rohan, True, db_path=db_path)
    accepted_view = assistant.respond("Show my requests", priya, db_path=db_path)
    assert "**My requests:** 0 pending · 1 accepted" in accepted_view["reply"]
    assert "confirm once received" in accepted_view["reply"]


def test_greeting_thanks_help_and_fallback(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    for message, intent in [("hello", "greeting"), ("thanks", "thanks"), ("what can you do?", "help"),
                            ("Tell me a joke about spaceships", "fallback")]:
        result = assistant.respond(message, uid, db_path=db_path)
        assert result["metadata"]["intent"] == intent
        assert result["metadata"]["steps"]
        assert result["reply"].strip()
    fallback = assistant.respond("Tell me a joke about spaceships", uid, db_path=db_path)
    assert "rule-based agent" in fallback["reply"].lower()
    assert "not a probability" not in fallback["reply"]


def test_admin_account_gets_admin_aware_guidance(db_path, user_id):
    admin = user_id(config.DEMO_ADMIN_EMAIL)
    result = assistant.respond("What is my credit balance?", admin, db_path=db_path)
    assert "admin" in result["reply"].lower()
    assert result["metadata"]["quick_actions"][0]["page"] == "admin"


# ---------------------------------------------------------------------------
# Chat persistence
# ---------------------------------------------------------------------------
def test_chat_history_roundtrip_limit_and_clear(db_path, user_id):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    rohan = user_id(config.DEMO_CONTRIBUTOR_EMAIL)
    assert assistant.get_chat_history(priya, db_path=db_path) == []

    assistant.save_message(priya, "user", "hello", {"source": "test"}, db_path=db_path)
    assistant.save_message(priya, "assistant", "Hi!", {"intent": "greeting", "steps": [{"label": "x"}]}, db_path=db_path)
    assistant.save_message(rohan, "user", "other parent's message", db_path=db_path)

    history = assistant.get_chat_history(priya, db_path=db_path)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "hello"
    assert history[0]["metadata"] == {"source": "test"}
    assert history[1]["metadata"]["intent"] == "greeting"
    assert all(m["user_id"] == priya for m in history)

    limited = assistant.get_chat_history(priya, limit=1, db_path=db_path)
    assert len(limited) == 1 and limited[0]["role"] == "assistant"
    assert len(assistant.get_chat_history(rohan, db_path=db_path)) == 1

    with pytest.raises(ValueError):
        assistant.save_message(priya, "system", "not allowed", db_path=db_path)

    assistant.clear_chat(priya, db_path=db_path)
    assert assistant.get_chat_history(priya, db_path=db_path) == []
    assert len(assistant.get_chat_history(rohan, db_path=db_path)) == 1  # only clears one user


def test_corrupt_metadata_does_not_break_history(db_path, user_id):
    priya = user_id(config.DEMO_MAIN_EMAIL)
    import database
    with database.connection(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_messages (user_id, role, content, metadata, created_at) VALUES (?, 'user', 'hi', 'not-json', ?)",
            (priya, database.now_iso()),
        )
    history = assistant.get_chat_history(priya, db_path=db_path)
    assert history[-1]["metadata"] == {}
