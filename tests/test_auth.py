"""Tests for registration, bcrypt login, profile validation and child profiles."""
from __future__ import annotations

import bcrypt
import pytest

import config
import database
from conftest import fetch_all, fetch_one
from modules import authentication, credits
from modules.errors import NotFoundError, ValidationError


def _count(table: str, db_path) -> int:
    return fetch_one(f"SELECT COUNT(*) AS n FROM {table}", db_path=db_path)["n"]


def test_demo_accounts_authenticate_with_hashed_passwords(db_path):
    for account in config.DEMO_ACCOUNTS:
        user = authentication.authenticate_user(account["email"], account["password"], db_path=db_path)
        assert user is not None
        assert user["email"] == account["email"]
        assert user["role"] == account["role"]
        assert "password_hash" not in user
        row = fetch_one("SELECT password_hash FROM users WHERE id = ?", (user["id"],), db_path=db_path)
        assert row["password_hash"] != account["password"]
        assert row["password_hash"].startswith(("$2b$", "$2a$"))
        assert bcrypt.checkpw(account["password"].encode(), row["password_hash"].encode())


def test_login_is_email_case_insensitive_and_rejects_bad_credentials(db_path):
    user = authentication.authenticate_user("  PRIYA@GrowAgain.Demo ", config.DEMO_PASSWORD, db_path=db_path)
    assert user is not None and user["email"] == config.DEMO_MAIN_EMAIL
    assert authentication.authenticate_user(config.DEMO_MAIN_EMAIL, "WrongPass1", db_path=db_path) is None
    assert authentication.authenticate_user("nobody@growagain.demo", config.DEMO_PASSWORD, db_path=db_path) is None
    assert authentication.authenticate_user("", config.DEMO_PASSWORD, db_path=db_path) is None
    assert authentication.authenticate_user(config.DEMO_MAIN_EMAIL, "", db_path=db_path) is None
    # Demo passwords are role-specific.
    assert authentication.authenticate_user(config.DEMO_ADMIN_EMAIL, config.DEMO_PASSWORD, db_path=db_path) is None
    assert authentication.authenticate_user(config.DEMO_MAIN_EMAIL, config.DEMO_ADMIN_PASSWORD, db_path=db_path) is None


def test_get_user_and_email_lookups_never_expose_password_hash(db_path):
    priya = authentication.get_user_by_email("PRIYA@growagain.demo", db_path=db_path)
    assert priya and "password_hash" not in priya
    fetched = authentication.get_user(priya["id"], db_path=db_path)
    assert fetched and "password_hash" not in fetched and fetched["email"] == config.DEMO_MAIN_EMAIL
    assert authentication.get_user(999_999, db_path=db_path) is None
    assert authentication.get_user_by_email("missing@example.com", db_path=db_path) is None


def test_password_hashing_and_verification():
    hashed = authentication.hash_password("StrongPass1")
    assert hashed != "StrongPass1"
    assert hashed.startswith(("$2b$", "$2a$"))
    assert authentication.verify_password("StrongPass1", hashed) is True
    assert authentication.verify_password("WrongPass1", hashed) is False
    second = authentication.hash_password("StrongPass1")
    assert second != hashed  # random salt
    assert authentication.verify_password("StrongPass1", second) is True
    assert authentication.verify_password("StrongPass1", "not-a-bcrypt-hash") is False
    assert authentication.verify_password("", hashed) is False
    assert authentication.verify_password("anything", "") is False
    with pytest.raises(ValidationError):
        authentication.hash_password("")
    with pytest.raises(ValidationError):
        authentication.hash_password("a" * 73)


@pytest.mark.parametrize(
    "password,confirm,message",
    [
        ("Short1", None, "at least"),
        ("allletters", None, "letter and one number"),
        ("12345678", None, "letter and one number"),
        ("a" * 70 + "123", None, "72 bytes"),
        ("ValidPass1", "Different1", "do not match"),
        (None, None, "at least"),
    ],
)
def test_validate_password_rules(password, confirm, message):
    with pytest.raises(ValidationError) as exc:
        authentication.validate_password(password, confirm)
    assert message in str(exc.value)


def test_validate_password_accepts_strong_matching_pair():
    authentication.validate_password("StrongPass1", "StrongPass1")
    authentication.validate_password("abc12345", "abc12345")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Parent@Example.com", "parent@example.com"),
        ("  MIXED.Case+tag@Sub.Example.CO.IN  ", "mixed.case+tag@sub.example.co.in"),
    ],
)
def test_validate_email_normalizes(raw, expected):
    assert authentication.validate_email(raw) == expected


@pytest.mark.parametrize("raw", ["", "no-at-sign", "a@b", "@example.com", "a b@example.com", "a@.com", None])
def test_validate_email_rejects_invalid(raw):
    with pytest.raises(ValidationError):
        authentication.validate_email(raw)


def test_register_parent_creates_consistent_account(db_path):
    before_users = _count("users", db_path)
    before_children = _count("children", db_path)
    uid = authentication.register_parent(
        "  Kavya Rao  ", "Kavya@Example.com", "StrongPass1", "StrongPass1", "Kondapur",
        "  Myra ", 5.5, 112.0, 56.0, 53.0, 17.8, db_path=db_path,
    )
    assert _count("users", db_path) == before_users + 1
    assert _count("children", db_path) == before_children + 1

    user = authentication.get_user(uid, db_path=db_path)
    assert user["name"] == "Kavya Rao"
    assert user["email"] == "kavya@example.com"
    assert user["role"] == "parent" and user["location"] == "Kondapur"
    assert user["credit_balance"] == config.WELCOME_CREDITS
    assert "password_hash" not in user

    child = authentication.get_child_profile(uid, db_path=db_path)
    assert child["name"] == "Myra"
    assert (child["age_years"], child["height_cm"], child["chest_cm"], child["waist_cm"], child["foot_length_cm"]) == (
        5.5, 112.0, 56.0, 53.0, 17.8
    )

    wallet = credits.get_wallet_summary(uid, db_path=db_path)
    assert wallet["balance"] == config.WELCOME_CREDITS
    assert wallet["welcome_credits"] == config.WELCOME_CREDITS
    transactions = credits.get_transactions(uid, db_path=db_path)
    assert len(transactions) == 1 and transactions[0]["tx_type"] == "welcome_bonus"
    notifications = fetch_all("SELECT title FROM notifications WHERE user_id = ?", (uid,), db_path=db_path)
    assert any("Welcome" in n["title"] for n in notifications)
    activities = fetch_all("SELECT action FROM activities WHERE user_id = ?", (uid,), db_path=db_path)
    assert [a["action"] for a in activities] == ["account_created"]

    # The new account can sign in immediately with the normalized email.
    logged_in = authentication.authenticate_user("KAVYA@example.com", "StrongPass1", db_path=db_path)
    assert logged_in is not None and logged_in["id"] == uid


def test_register_parent_rejects_duplicate_email_case_insensitively(db_path):
    users_before = _count("users", db_path)
    with pytest.raises(ValidationError, match="already exists"):
        authentication.register_parent(
            "Another Priya", "PRIYA@growagain.demo", "StrongPass1", "StrongPass1", "Madhapur",
            "Child", 6, 116, 57, 54, 18, db_path=db_path,
        )
    assert _count("users", db_path) == users_before


def test_register_parent_is_atomic_on_validation_failure(db_path):
    before = {t: _count(t, db_path) for t in ("users", "children", "credit_transactions", "notifications", "activities")}
    with pytest.raises(ValidationError):
        authentication.register_parent(
            "Atomic Test", "atomic@example.com", "StrongPass1", "StrongPass1", "Madhapur",
            "Child", 6, 10, 57, 54, 18, db_path=db_path,  # height below valid range
        )
    after = {t: _count(t, db_path) for t in before}
    assert after == before
    assert authentication.get_user_by_email("atomic@example.com", db_path=db_path) is None


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"name": "A"}, "full name"),
        ({"email": "bad-email"}, "valid email"),
        ({"password": "weak", "confirm_password": "weak"}, "at least"),
        ({"confirm_password": "OtherPass1"}, "do not match"),
        ({"location": ""}, "location"),
        ({"child_name": "X"}, "Child's name"),
        ({"child_age": 17}, "Age"),
        ({"child_height": 40}, "Height"),
        ({"child_chest": 10}, "Chest"),
        ({"child_waist": 200}, "Waist"),
        ({"child_foot": 50}, "Foot length"),
    ],
)
def test_register_parent_field_validation(db_path, kwargs, message):
    base = dict(
        name="Valid Parent", email="valid.parent@example.com", password="StrongPass1",
        confirm_password="StrongPass1", location="Madhapur", child_name="Valid Child",
        child_age=6, child_height=116, child_chest=57, child_waist=54, child_foot=18,
        db_path=db_path,
    )
    base.update(kwargs)
    before = _count("users", db_path)
    with pytest.raises(ValidationError) as exc:
        authentication.register_parent(**base)
    assert message.lower() in str(exc.value).lower()
    assert _count("users", db_path) == before


def test_register_optional_measurements_can_be_omitted(db_path):
    uid = authentication.register_parent(
        "Minimal Parent", "minimal@example.com", "StrongPass1", "StrongPass1", "Miyapur",
        "Minimal Child", 6, 116, db_path=db_path,
    )
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert child["chest_cm"] is None and child["waist_cm"] is None and child["foot_length_cm"] is None


def test_update_parent_profile(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    authentication.update_parent_profile(uid, "  Priya S. Rao  ", "Kondapur", db_path=db_path)
    user = authentication.get_user(uid, db_path=db_path)
    assert user["name"] == "Priya S. Rao" and user["location"] == "Kondapur"
    with pytest.raises(ValidationError):
        authentication.update_parent_profile(uid, "P", "Madhapur", db_path=db_path)
    with pytest.raises(ValidationError):
        authentication.update_parent_profile(uid, "Priya", "", db_path=db_path)
    with pytest.raises(NotFoundError):
        authentication.update_parent_profile(999_999, "Ghost User", "Madhapur", db_path=db_path)


def test_save_child_profile_updates_and_validates(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    child_id = authentication.get_child_profile(uid, db_path=db_path)["id"]
    new_id = authentication.save_child_profile(
        uid, "Aarav S.", 6.3, 120.5, 60.0, 57.0, 19.0, db_path=db_path,
    )
    assert new_id == child_id
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert child["name"] == "Aarav S." and child["age_years"] == 6.3 and child["height_cm"] == 120.5
    assert (child["chest_cm"], child["waist_cm"], child["foot_length_cm"]) == (60.0, 57.0, 19.0)

    # Passing None clears optional measurements.
    authentication.save_child_profile(uid, "Aarav S.", 6.3, 120.5, None, None, None, db_path=db_path)
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert child["chest_cm"] is None and child["waist_cm"] is None and child["foot_length_cm"] is None

    admin = user_id(config.DEMO_ADMIN_EMAIL)
    with pytest.raises(ValidationError):
        authentication.save_child_profile(admin, "Not Allowed", 6, 116, db_path=db_path)
    with pytest.raises(NotFoundError):
        authentication.save_child_profile(999_999, "Ghost Child", 6, 116, db_path=db_path)
    with pytest.raises(ValidationError):
        authentication.save_child_profile(uid, "A", 6, 116, db_path=db_path)
    with pytest.raises(ValidationError):
        authentication.save_child_profile(uid, "Aarav", 6, 300, db_path=db_path)


def test_save_child_profile_creates_one_when_missing(db_path, user_id):
    uid = user_id(config.DEMO_MAIN_EMAIL)
    with database.connection(db_path) as conn:
        conn.execute("DELETE FROM children WHERE user_id = ?", (uid,))
    assert authentication.get_child_profile(uid, db_path=db_path) is None
    new_id = authentication.save_child_profile(uid, "Aarav Again", 6.2, 119, 59, 56, 18.5, db_path=db_path)
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert child["id"] == new_id and child["name"] == "Aarav Again"
    assert _count("children", db_path) == len(config.DEMO_PARENT_EMAILS)


def test_list_parents_is_directory_with_child_metadata(db_path):
    parents = authentication.list_parents(db_path=db_path)
    assert len(parents) == len(config.DEMO_PARENT_EMAILS)
    assert all(p["child_name"] and p["height_cm"] for p in parents)
    emails = [p["id"] for p in parents]
    admin = authentication.get_user_by_email(config.DEMO_ADMIN_EMAIL, db_path=db_path)
    assert admin["id"] not in emails
