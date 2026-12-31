"""SQLite persistence layer for GrowAgain AI.

Design notes
------------
* One short-lived connection per operation (no global connection shared across
  Streamlit sessions).
* Connections run in autocommit mode; every multi-statement write uses an
  explicit ``BEGIN IMMEDIATE`` transaction so balance and status updates are
  atomic and serialized across concurrent sessions.
* All application SQL uses parameter placeholders (``) - never string-built
  values.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

import config


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL DEFAULT 'parent' CHECK (role IN ('parent', 'admin')),
    location        TEXT NOT NULL DEFAULT '',
    credit_balance  INTEGER NOT NULL DEFAULT 0 CHECK (credit_balance >= 0),
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS children (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    age_years       REAL NOT NULL CHECK (age_years >= 1 AND age_years <= 18),
    height_cm       REAL NOT NULL CHECK (height_cm > 40 AND height_cm < 220),
    chest_cm        REAL CHECK (chest_cm IS NULL OR (chest_cm > 20 AND chest_cm < 150)),
    waist_cm        REAL CHECK (waist_cm IS NULL OR (waist_cm > 20 AND waist_cm < 150)),
    foot_length_cm  REAL CHECK (foot_length_cm IS NULL OR (foot_length_cm > 8 AND foot_length_cm < 35)),
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS growth_records (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id        INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    age_years       REAL NOT NULL CHECK (age_years >= 1 AND age_years <= 18),
    height_cm       REAL NOT NULL CHECK (height_cm > 40 AND height_cm < 220),
    recorded_at     TEXT NOT NULL,
    UNIQUE (child_id, age_years)
);

CREATE TABLE IF NOT EXISTS products (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code       TEXT NOT NULL UNIQUE,
    title              TEXT NOT NULL,
    category           TEXT NOT NULL,
    subcategory        TEXT NOT NULL,
    color              TEXT NOT NULL DEFAULT '',
    age_min            REAL NOT NULL,
    age_max            REAL NOT NULL,
    height_min_cm      REAL,
    height_max_cm      REAL,
    chest_min_cm       REAL,
    chest_max_cm       REAL,
    waist_min_cm       REAL,
    waist_max_cm       REAL,
    foot_min_cm        REAL,
    foot_max_cm        REAL,
    size_label         TEXT NOT NULL,
    condition          TEXT NOT NULL CHECK (condition IN ('New', 'Like New', 'Excellent', 'Good', 'Fair')),
    original_price     REAL NOT NULL CHECK (original_price >= 0),
    credit_cost        INTEGER NOT NULL DEFAULT 0 CHECK (credit_cost >= 0),
    preference         TEXT NOT NULL DEFAULT 'Exchange' CHECK (preference IN ('Exchange', 'Donate')),
    description        TEXT NOT NULL DEFAULT '',
    image_path         TEXT NOT NULL,
    owner_id           INTEGER REFERENCES users(id) ON DELETE SET NULL,
    location           TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'Pending Approval'
                       CHECK (status IN ('Pending Approval', 'Available', 'Requested', 'Accepted', 'Exchanged', 'Rejected')),
    rejection_reason   TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exchange_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id      INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    requester_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    owner_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Pending', 'Accepted', 'Completed', 'Rejected', 'Cancelled')),
    message         TEXT NOT NULL DEFAULT '',
    credits_amount  INTEGER NOT NULL DEFAULT 0 CHECK (credits_amount >= 0),
    rejection_reason TEXT,
    created_at      TEXT NOT NULL,
    responded_at    TEXT,
    completed_at    TEXT,
    CHECK (requester_id <> owner_id)
);

-- A product can have at most one live (Pending/Accepted) request at a time.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_request_per_product
    ON exchange_requests(product_id) WHERE status IN ('Pending', 'Accepted');

CREATE INDEX IF NOT EXISTS idx_requests_requester ON exchange_requests(requester_id);
CREATE INDEX IF NOT EXISTS idx_requests_owner ON exchange_requests(owner_id);
CREATE INDEX IF NOT EXISTS idx_products_status ON products(status);
CREATE INDEX IF NOT EXISTS idx_products_owner ON products(owner_id);

CREATE TABLE IF NOT EXISTS credit_transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount       INTEGER NOT NULL CHECK (amount <> 0),
    tx_type      TEXT NOT NULL,
    product_id   INTEGER REFERENCES products(id) ON DELETE SET NULL,
    exchange_id  INTEGER REFERENCES exchange_requests(id) ON DELETE SET NULL,
    description  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tx_user ON credit_transactions(user_id);

CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    message     TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'info',
    is_read     INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activities (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action       TEXT NOT NULL,
    entity_type  TEXT NOT NULL DEFAULT '',
    entity_id    INTEGER,
    detail       TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT NOT NULL,
    metadata    TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_user ON chat_messages(user_id);
"""


def now_iso() -> str:
    """Local timestamp used for display and monthly grouping."""
    return datetime.now().isoformat(timespec="seconds")


def _configure(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def get_connection(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Return a configured autocommit connection. Caller must close it."""
    path = Path(db_path) if db_path else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10, isolation_level=None, check_same_thread=False)
    return _configure(conn)


@contextmanager
def connection(db_path: Optional[str | Path] = None) -> Iterator[sqlite3.Connection]:
    """Context manager that always closes the connection."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Explicit write transaction (BEGIN IMMEDIATE) with rollback on error."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db(db_path: Optional[str | Path] = None) -> None:
    """Create all tables and indexes if they do not exist."""
    with connection(db_path) as conn:
        conn.executescript(SCHEMA)


def table_exists(table: str, db_path: Optional[str | Path] = None) -> bool:
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return row is not None


def count_users(db_path: Optional[str | Path] = None) -> int:
    with connection(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
