"""Shared pytest fixtures.

Every test runs against its own copy of a seeded SQLite database in a temporary
directory. The real demo database ``data/growagain.db`` is never modified.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import database  # noqa: E402
from modules import authentication, seed  # noqa: E402


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory):
    """Seed one disposable template database for the whole test session."""
    path = tmp_path_factory.mktemp("growagain_template") / "template.db"
    seed.seed_database(db_path=path, reset=True)
    return path


@pytest.fixture
def db_path(tmp_path, seeded_template):
    """Return a fresh, writable copy of the seeded database for one test."""
    target = tmp_path / "test.db"
    shutil.copy2(seeded_template, target)
    return target


@pytest.fixture
def user_id(db_path):
    """Resolve a seeded demo account's numeric id by email."""
    def _lookup(email: str) -> int:
        user = authentication.get_user_by_email(email, db_path=db_path)
        assert user is not None, f"Seeded user missing: {email}"
        return int(user["id"])

    return _lookup


def base_listing(**overrides) -> dict:
    """A valid Exchange-mode T-shirt payload; override fields per test."""
    payload = {
        "title": "Test Star Graphic Tee",
        "category": "T-Shirt",
        "subcategory": "Graphic Tee",
        "color": "Fern Green",
        "size_label": "6-7Y",
        "condition": "Like New",
        "preference": "Exchange",
        "location": "Madhapur",
        "description": "Soft cotton tee used for the automated test suite.",
        "age_min": 6,
        "age_max": 7,
        "height_min": 116,
        "height_max": 124,
        "chest_min": 57,
        "chest_max": 64,
        "waist_min": 53,
        "waist_max": 60,
        "foot_min": None,
        "foot_max": None,
        "original_price": 599,
        "image_path": "assets/product_images/fallback.svg",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def make_listing(db_path, user_id):
    """Create a contribution as a parent and return its product id."""
    from modules import exchange

    counter = {"n": 0}

    def _make(owner_email: str = config.DEMO_CONTRIBUTOR_EMAIL, approve: bool = True, **overrides) -> int:
        counter["n"] += 1
        owner = user_id(owner_email)
        data = base_listing(title=f"Test Item {counter['n']} Tee")
        data.update(overrides)
        product_id = exchange.create_contribution(owner, data, db_path=db_path)
        if approve:
            exchange.review_contribution(user_id(config.DEMO_ADMIN_EMAIL), product_id, True, db_path=db_path)
        return product_id

    return _make


def fetch_one(sql: str, params: tuple = (), db_path=None) -> dict | None:
    with database.connection(db_path) as conn:
        row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_all(sql: str, params: tuple = (), db_path=None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]
