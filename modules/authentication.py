"""Parent registration, secure login and profile management.

Passwords are hashed with bcrypt and never stored in plain text. All queries
are parameterized.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

import bcrypt

import config
import database
from modules import credits
from modules.errors import NotFoundError, ValidationError

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Used to equalise timing for unknown emails during login.
_DUMMY_HASH = bcrypt.hashpw(b"growagain-dummy-password", bcrypt.gensalt(rounds=config.BCRYPT_ROUNDS))


# ---------------------------------------------------------------------------
# Password helpers
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    if not isinstance(password, str) or not password:
        raise ValidationError("Password is required.")
    encoded = password.encode("utf-8")
    if len(encoded) > 72:
        raise ValidationError("Password must be at most 72 bytes long.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=config.BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def validate_password(password: str, confirm: Optional[str] = None) -> None:
    if not isinstance(password, str) or len(password) < config.MIN_PASSWORD_LENGTH:
        raise ValidationError(f"Password must be at least {config.MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValidationError("Password must be at most 72 bytes long.")
    if confirm is not None and password != confirm:
        raise ValidationError("Passwords do not match.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("Password must include at least one letter and one number.")


def validate_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 120:
        raise ValidationError("Please enter a valid email address.")
    return email


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def _num_range(value: Any, label: str, low: float, high: float, required: bool = True) -> Optional[float]:
    if value is None or value == "":
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number.") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValidationError(f"{label} must be a finite number.")
    if not (low <= number <= high):
        raise ValidationError(f"{label} must be between {low:g} and {high:g}.")
    return number


def validate_child_data(name: str, age_years: Any, height_cm: Any, chest_cm: Any = None,
                        waist_cm: Any = None, foot_length_cm: Any = None) -> dict:
    name = (name or "").strip()
    if not (2 <= len(name) <= 60):
        raise ValidationError("Child's name must be 2–60 characters.")
    return {
        "name": name,
        "age_years": _num_range(age_years, "Age", 1, 16),
        "height_cm": _num_range(height_cm, "Height", 50, 200),
        "chest_cm": _num_range(chest_cm, "Chest measurement", 25, 140, required=False),
        "waist_cm": _num_range(waist_cm, "Waist measurement", 25, 140, required=False),
        "foot_length_cm": _num_range(foot_length_cm, "Foot length", 8, 32, required=False),
    }


# ---------------------------------------------------------------------------
# Registration and login
# ---------------------------------------------------------------------------
def register_parent(
    name: str,
    email: str,
    password: str,
    confirm_password: str,
    location: str,
    child_name: str,
    child_age: Any,
    child_height: Any,
    child_chest: Any = None,
    child_waist: Any = None,
    child_foot: Any = None,
    db_path: Optional[str | Path] = None,
) -> int:
    """Create a parent account, child profile and welcome bonus atomically."""
    name = (name or "").strip()
    if not (2 <= len(name) <= 80):
        raise ValidationError("Please enter your full name (2–80 characters).")
    email = validate_email(email)
    validate_password(password, confirm_password)
    location = (location or "").strip()
    if not location or len(location) > 80:
        raise ValidationError("Please select or enter a location.")
    child = validate_child_data(child_name, child_age, child_height, child_chest, child_waist, child_foot)
    password_hash = hash_password(password)
    now = database.now_iso()

    with database.connection(db_path) as conn:
        with database.transaction(conn):
            exists = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if exists:
                raise ValidationError("An account with this email already exists. Please sign in instead.")
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, role, location, credit_balance, created_at) VALUES (?, ?, ?, 'parent', ?, 0, ?)",
                (name, email, password_hash, location, now),
            )
            user_id = int(cur.lastrowid)
            credits.apply_credit_entry(
                conn, user_id, config.WELCOME_CREDITS, "welcome_bonus",
                f"Welcome to GrowAgain AI — {config.WELCOME_CREDITS} starter Growth Credits", created_at=now,
            )
            conn.execute(
                "INSERT INTO children (user_id, name, age_years, height_cm, chest_cm, waist_cm, foot_length_cm, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, child["name"], child["age_years"], child["height_cm"], child["chest_cm"],
                 child["waist_cm"], child["foot_length_cm"], now),
            )
            conn.execute(
                "INSERT INTO notifications (user_id, title, message, kind, created_at) VALUES (?, ?, ?, 'success', ?)",
                (user_id, "Welcome to GrowAgain AI", f"Your account is ready with {config.WELCOME_CREDITS} starter Growth Credits.", now),
            )
            conn.execute(
                "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'account_created', 'user', ?, ?, ?)",
                (user_id, user_id, f"{name} joined GrowAgain AI", now),
            )
    return user_id


def authenticate_user(email: str, password: str, db_path: Optional[str | Path] = None) -> Optional[dict]:
    """Return the user record for valid credentials, otherwise None."""
    email = (email or "").strip().lower()
    if not email or not password:
        return None
    with database.connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        verify_password(password, _DUMMY_HASH.decode("utf-8"))  # timing equalisation
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    user = dict(row)
    user.pop("password_hash", None)
    return user


def get_user(user_id: int, db_path: Optional[str | Path] = None) -> Optional[dict]:
    with database.connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, email, role, location, credit_balance, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_email(email: str, db_path: Optional[str | Path] = None) -> Optional[dict]:
    email = (email or "").strip().lower()
    with database.connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, email, role, location, credit_balance, created_at FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------
def update_parent_profile(user_id: int, name: str, location: str,
                          db_path: Optional[str | Path] = None) -> None:
    name = (name or "").strip()
    location = (location or "").strip()
    if not (2 <= len(name) <= 80):
        raise ValidationError("Name must be 2–80 characters.")
    if not location or len(location) > 80:
        raise ValidationError("Location is required.")
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            cur = conn.execute("UPDATE users SET name = ?, location = ? WHERE id = ?", (name, location, user_id))
            if cur.rowcount != 1:
                raise NotFoundError("User account not found.")
            conn.execute(
                "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'profile_updated', 'user', ?, ?, ?)",
                (user_id, user_id, "Updated parent profile", database.now_iso()),
            )


def save_child_profile(
    user_id: int,
    child_name: str,
    age_years: Any,
    height_cm: Any,
    chest_cm: Any = None,
    waist_cm: Any = None,
    foot_length_cm: Any = None,
    db_path: Optional[str | Path] = None,
) -> int:
    """Create or update the parent's child profile (one child per parent in this demo)."""
    child = validate_child_data(child_name, age_years, height_cm, chest_cm, waist_cm, foot_length_cm)
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            user = conn.execute("SELECT id, role FROM users WHERE id = ?", (user_id,)).fetchone()
            if user is None:
                raise NotFoundError("User account not found.")
            if user["role"] != "parent":
                raise ValidationError("Only parent accounts have child profiles.")
            existing = conn.execute("SELECT id FROM children WHERE user_id = ?", (user_id,)).fetchone()
            if existing:
                child_id = int(existing["id"])
                conn.execute(
                    "UPDATE children SET name = ?, age_years = ?, height_cm = ?, chest_cm = ?, waist_cm = ?, foot_length_cm = ?, updated_at = ? WHERE id = ?",
                    (child["name"], child["age_years"], child["height_cm"], child["chest_cm"], child["waist_cm"],
                     child["foot_length_cm"], now, child_id),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO children (user_id, name, age_years, height_cm, chest_cm, waist_cm, foot_length_cm, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, child["name"], child["age_years"], child["height_cm"], child["chest_cm"],
                     child["waist_cm"], child["foot_length_cm"], now),
                )
                child_id = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'child_profile_updated', 'child', ?, ?, ?)",
                (user_id, child_id, f"Updated {child['name']}'s profile", now),
            )
    return child_id


def get_child_profile(user_id: int, db_path: Optional[str | Path] = None) -> Optional[dict]:
    with database.connection(db_path) as conn:
        row = conn.execute("SELECT * FROM children WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_parents(db_path: Optional[str | Path] = None) -> list[dict]:
    """Directory used by the assistant when suggesting what to donate."""
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT u.id, u.name, u.location, c.name AS child_name, c.age_years, c.height_cm "
            "FROM users u LEFT JOIN children c ON c.user_id = u.id WHERE u.role = 'parent' ORDER BY u.id"
        ).fetchall()
    return [dict(r) for r in rows]
