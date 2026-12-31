"""Synthetic demonstration data, asset generation and database seeding.

IMPORTANT: every product, user, price and growth record produced here is
synthetic demo data created for this hackathon prototype. It is not a scraped
marketplace dataset and must not be presented as real market research.

Run ``python -m modules.seed --regenerate --reset`` to rebuild data/products.csv,
local SVG illustrations and the demo SQLite database.
"""
from __future__ import annotations

import argparse
import bcrypt
import calendar
import csv
import random
import shutil
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Optional

import config
import database
from modules.svg_art import COLOR_PALETTE, render_product_svg

CSV_COLUMNS = [
    "product_id", "product_name", "category", "subcategory", "color",
    "age_min", "age_max", "height_min_cm", "height_max_cm",
    "chest_min_cm", "chest_max_cm", "waist_min_cm", "waist_max_cm",
    "foot_min_cm", "foot_max_cm", "size_label", "condition",
    "original_price_inr", "credit_cost", "preference", "description",
    "location", "status", "image_file", "owner_email", "listed_days_ago",
    "requester_email", "history_months_ago", "history_day", "rejection_reason",
]

GROWTH_COLUMNS = ["child_name", "parent_email", "recorded_age_years", "height_cm", "recorded_date"]

COLORS = list(COLOR_PALETTE.keys())
LOCATIONS = [loc for loc in config.HYDERABAD_LOCATIONS if loc != "Other"]

DESCRIPTORS = {
    "T-Shirt": ["Sunny Days", "Little Explorer", "Dino Roar", "Rainbow Hop", "Story Time", "Weekend Club", "Playground", "Tiny Trailblazer"],
    "Shirt": ["Sunday Brunch", "Little Gentleman", "Picnic", "Storybook", "Junior Scholar", "Festive Brunch", "Garden Party"],
    "Dress": ["Twirl & Twinkle", "Berry Blossom", "Meadow Picnic", "Sunday Best", "Fairy Garden", "Sunshine Bloom", "Rainbow Waltz"],
    "Jacket": ["Cosy Cloud", "Trail Scout", "Winter Wonder", "City Explorer", "Mountain Mischief", "Snowy Pines"],
    "Bottoms": ["Adventure Ready", "Everyday Comfy", "Playground Pro", "Little Hiker", "Weekend Stretch", "Denim Days"],
    "Ethnic Wear": ["Festive Spark", "Little Nawab", "Diwali Glow", "Heritage Charm", "Mehendi Night", "Puja Special"],
    "Footwear": ["First Steps", "Recess Rockstar", "Little Runner", "School Day", "Weekend Stomper", "Garden Hop"],
}

PRICE_RANGES = {
    "T-Shirt": (349, 799), "Shirt": (499, 999), "Dress": (649, 1599),
    "Jacket": (999, 2599), "Bottoms": (549, 1399), "Ethnic Wear": (799, 2199),
    "Footwear": (699, 2499),
}

CATEGORY_COUNTS = {
    "T-Shirt": 30, "Shirt": 22, "Dress": 24, "Jacket": 22,
    "Bottoms": 24, "Ethnic Wear": 20, "Footwear": 26,
}

OWNER_WEIGHTS = {
    "rohan@growagain.demo": 34, "sneha@growagain.demo": 28,
    "arjun@growagain.demo": 26, "priya@growagain.demo": 12,
}

GROWTH_SAMPLES = [
    ("Aarav", "priya@growagain.demo", 6.0, [(3.2, 97.0), (3.8, 100.5), (4.4, 104.0), (5.0, 108.0), (5.5, 113.0), (6.0, 118.0)]),
    ("Anaya", "rohan@growagain.demo", 7.0, [(4.4, 101.0), (5.0, 105.5), (5.8, 112.0), (6.3, 116.0), (6.8, 121.0), (7.0, 124.0)]),
    ("Kabir", "sneha@growagain.demo", 5.0, [(3.4, 95.0), (3.9, 98.5), (4.4, 102.5), (4.8, 106.5), (5.0, 110.0)]),
    ("Diya", "arjun@growagain.demo", 8.0, [(5.4, 111.0), (6.2, 115.5), (6.8, 120.0), (7.4, 125.5), (8.0, 131.0)]),
]


def _round_price(low: int, high: int, rng: random.Random) -> int:
    price = rng.randrange(low, high + 1, 50)
    return price - 1 if price % 100 == 0 else price


def _band(code: str) -> dict:
    for band in config.SIZE_CHART:
        if band["code"] == code:
            return band
    raise KeyError(code)


def build_products_dataset(seed: int = 2026) -> list[dict]:
    """Create a deterministic synthetic catalogue of 168 items."""
    rng = random.Random(seed)
    items: list[dict] = []
    parent_emails = config.DEMO_PARENT_EMAILS
    location_by_email = {a["email"]: a["location"] for a in config.DEMO_ACCOUNTS if a["role"] == "parent"}

    # Item identities and attributes first; status/owner/history are assigned after shuffling.
    for category, count in CATEGORY_COUNTS.items():
        subcats = config.SUBCATEGORIES[category]
        for i in range(count):
            subcategory = subcats[(i + rng.randrange(len(subcats))) % len(subcats)]
            descriptor = DESCRIPTORS[category][(i + rng.randrange(len(DESCRIPTORS[category]))) % len(DESCRIPTORS[category])]
            color = COLORS[(i * 3 + rng.randrange(len(COLORS))) % len(COLORS)]
            code = rng.choice(config.SIZE_CODES[:8] if category != "Footwear" else config.SIZE_CODES[:8])
            band = _band(code)
            shift = rng.choice([-1.0, 0.0, 0.0, 1.0])
            condition = rng.choices(
                config.CONDITIONS, weights=[10, 24, 30, 26, 10], k=1
            )[0]
            price = _round_price(*PRICE_RANGES[category], rng)
            preference = "Donate" if rng.random() < 0.12 else "Exchange"
            credit_cost = 0 if preference == "Donate" else config.CREDIT_VALUES[category]
            item = {
                "product_name": f"{descriptor} {subcategory}",
                "category": category,
                "subcategory": subcategory,
                "color": color,
                "age_min": band["age_min"],
                "age_max": band["age_max"],
                "height_min_cm": band["height_min"] - 1,
                "height_max_cm": band["height_max"] + 1,
                "chest_min_cm": None, "chest_max_cm": None,
                "waist_min_cm": None, "waist_max_cm": None,
                "foot_min_cm": None, "foot_max_cm": None,
                "size_label": code,
                "condition": condition,
                "original_price_inr": price,
                "credit_cost": credit_cost,
                "preference": preference,
            }
            if category == "Footwear":
                item["foot_min_cm"] = round(band["foot_min"] + shift, 1)
                item["foot_max_cm"] = round(band["foot_max"] + shift, 1)
            else:
                item["chest_min_cm"] = round(band["chest_min"] + shift, 1)
                item["chest_max_cm"] = round(band["chest_max"] + shift, 1)
                item["waist_min_cm"] = round(band["waist_min"] + shift, 1)
                item["waist_max_cm"] = round(band["waist_max"] + shift, 1)
            items.append(item)

    rng.shuffle(items)
    n_history = config.DATASET_HISTORY_COUNT
    n_pending = config.DATASET_PENDING_COUNT
    n_rejected = config.DATASET_REJECTED_COUNT
    history_reasons = ["Item matched the listing photos.", "Great quality, listed immediately."]

    for idx, item in enumerate(items):
        product_id = f"GA-{idx + 1:04d}"
        item["product_id"] = product_id
        item["image_file"] = f"ga_{idx + 1:04d}.svg"
        item["requester_email"] = ""
        item["history_months_ago"] = ""
        item["history_day"] = ""
        item["rejection_reason"] = ""

        if idx < n_history:
            item["status"] = "Exchanged"
            # History entries are mostly credit exchanges; a few are donations.
            if idx % 7 == 5:
                item["preference"] = "Donate"
                item["credit_cost"] = 0
            else:
                item["preference"] = "Exchange"
                item["credit_cost"] = config.CREDIT_VALUES[item["category"]]
            owner = parent_emails[idx % len(parent_emails)]
            requester = parent_emails[(idx + 1 + (idx // len(parent_emails)) % 2) % len(parent_emails)]
            if requester == owner:
                requester = parent_emails[(parent_emails.index(owner) + 1) % len(parent_emails)]
            item["owner_email"] = owner
            item["requester_email"] = requester
            item["location"] = location_by_email[owner]
            item["listed_days_ago"] = 60 + (idx * 5) % 55
            item["history_months_ago"] = idx % 6
            item["history_day"] = 3 + (idx * 5) % 22
        else:
            weighted = []
            for email, weight in OWNER_WEIGHTS.items():
                weighted.extend([email] * weight)
            owner = rng.choice(weighted)
            item["owner_email"] = owner
            item["location"] = location_by_email[owner] if rng.random() < 0.8 else rng.choice(LOCATIONS)
            if idx < n_history + n_pending:
                item["status"] = "Pending Approval"
                item["listed_days_ago"] = rng.randint(0, 4)
            elif idx < n_history + n_pending + n_rejected:
                item["status"] = "Rejected"
                item["listed_days_ago"] = rng.randint(4, 18)
                item["rejection_reason"] = rng.choice([
                    "Measurements were incomplete or inconsistent with the size label.",
                    "Photo did not clearly show the item's condition.",
                    "Item category is outside the current demo guidelines.",
                ])
            else:
                item["status"] = "Available"
                item["listed_days_ago"] = rng.randint(1, 110)

        item["description"] = (
            f"{item['product_name']} in {item['color'].lower()} for {item['size_label']} kids. "
            f"Condition: {item['condition']}. Pickup from {item['location']}. "
            "Synthetic demonstration listing."
        )

    return items


def build_growth_dataset(today: Optional[date] = None) -> list[dict]:
    today = today or date.today()
    rows: list[dict] = []
    for child_name, parent_email, current_age, points in GROWTH_SAMPLES:
        for age, height in points:
            days_back = int(round((current_age - age) * 365.25))
            rows.append({
                "child_name": child_name,
                "parent_email": parent_email,
                "recorded_age_years": age,
                "height_cm": height,
                "recorded_date": (today - timedelta(days=max(days_back, 0))).isoformat(),
            })
    return rows


def generate_dataset_files(force: bool = False) -> None:
    """Write data/products.csv, data/sample_growth.csv and local SVG assets."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.PRODUCT_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_PRODUCT_DIR.mkdir(parents=True, exist_ok=True)

    if force or not config.PRODUCTS_CSV.exists():
        items = build_products_dataset()
        with open(config.PRODUCTS_CSV, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for item in items:
                writer.writerow({col: item.get(col, "") if item.get(col) is not None else "" for col in CSV_COLUMNS})
        for item in items:
            svg = render_product_svg(item["product_id"], item["category"], item["subcategory"], item["color"], item["size_label"])
            (config.PRODUCT_IMAGE_DIR / item["image_file"]).write_text(svg, encoding="utf-8")

    if force or not config.SAMPLE_GROWTH_CSV.exists():
        growth_rows = build_growth_dataset()
        with open(config.SAMPLE_GROWTH_CSV, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=GROWTH_COLUMNS)
            writer.writeheader()
            for row in growth_rows:
                writer.writerow(row)

    fallback = config.PRODUCT_IMAGE_DIR / "fallback.svg"
    if force or not fallback.exists():
        fallback.write_text(
            render_product_svg("GA-0000", "Clothing", "Everyday wear", "Sage Green", "GROWAGAIN"),
            encoding="utf-8",
        )
    non_svg = [p for p in config.PRODUCT_IMAGE_DIR.iterdir() if p.suffix.lower() == ".svg"]
    # Remove stale generated SVG files when regenerating (keep fallback.svg).
    if force:
        valid = {f"ga_{i:04d}.svg" for i in range(1, config.DATASET_SIZE + 1)} | {"fallback.svg"}
        for path in non_svg:
            if path.name not in valid:
                path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------
def _subtract_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) - months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _history_datetime(months_ago: int, day_hint: int, now: datetime) -> datetime:
    base = _subtract_months(now.date(), months_ago)
    last_day = calendar.monthrange(base.year, base.month)[1]
    day = max(1, min(day_hint, last_day))
    if months_ago == 0:
        day = max(1, min(day, now.day))
    return datetime.combine(date(base.year, base.month, day), time(10, 0, 0))


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _load_products_csv() -> list[dict]:
    items: list[dict] = []
    with open(config.PRODUCTS_CSV, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            for key in ("age_min", "age_max", "height_min_cm", "height_max_cm", "chest_min_cm", "chest_max_cm",
                        "waist_min_cm", "waist_max_cm", "foot_min_cm", "foot_max_cm", "original_price_inr"):
                row[key] = float(row[key]) if row.get(key) not in ("", None) else None
            row["credit_cost"] = int(float(row["credit_cost"])) if row.get("credit_cost") not in ("", None) else 0
            row["listed_days_ago"] = int(float(row.get("listed_days_ago") or 0))
            for key in ("history_months_ago", "history_day"):
                row[key] = int(float(row[key])) if row.get(key) not in ("", None) else None
            items.append(row)
    return items


def _apply_tx(conn, user_id: int, amount: int, tx_type: str, description: str, created_at: str,
              product_id: Optional[int] = None, exchange_id: Optional[int] = None) -> None:
    """Apply one ledger entry while seeding, enforcing non-negative balances."""
    row = conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
    new_balance = int(row["credit_balance"]) + amount
    if new_balance < 0:
        raise ValueError("Seed history would create a negative balance")
    conn.execute(
        "INSERT INTO credit_transactions (user_id, amount, tx_type, product_id, exchange_id, description, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, amount, tx_type, product_id, exchange_id, description, created_at),
    )
    conn.execute("UPDATE users SET credit_balance = ? WHERE id = ?", (new_balance, user_id))


def seed_database(db_path: Optional[str | Path] = None, reset: bool = False) -> None:
    """Create schema and load demo accounts, catalogue, history and growth data."""
    path = Path(db_path) if db_path else config.DB_PATH
    if reset:
        for suffix in ("", "-wal", "-shm", "-journal"):
            candidate = Path(str(path) + suffix)
            if candidate.exists():
                candidate.unlink()
    generate_dataset_files(force=False)
    database.init_db(path)
    now = datetime.now().replace(microsecond=0)

    items = _load_products_csv()
    hashes = {
        account["email"]: bcrypt.hashpw(account["password"].encode("utf-8"), bcrypt.gensalt(rounds=config.BCRYPT_ROUNDS)).decode("utf-8")
        for account in config.DEMO_ACCOUNTS
    }

    with database.connection(path) as conn:
        with database.transaction(conn):
            user_ids: dict[str, int] = {}
            child_ids: dict[str, int] = {}
            for idx, account in enumerate(config.DEMO_ACCOUNTS):
                created = _iso(now - timedelta(days=90 - idx * 6))
                cur = conn.execute(
                    "INSERT INTO users (name, email, password_hash, role, location, credit_balance, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                    (account["name"], account["email"], hashes[account["email"]], account["role"], account["location"], created),
                )
                user_ids[account["email"]] = int(cur.lastrowid)
                if account["role"] == "parent":
                    _apply_tx(conn, int(cur.lastrowid), config.DEMO_STARTER_CREDITS, "welcome_bonus",
                              "Demo starter credits", created)
                child = account.get("child")
                if child:
                    ccur = conn.execute(
                        "INSERT INTO children (user_id, name, age_years, height_cm, chest_cm, waist_cm, foot_length_cm, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (cur.lastrowid, child["name"], child["age_years"], child["height_cm"], child["chest_cm"],
                         child["waist_cm"], child["foot_length_cm"], _iso(now)),
                    )
                    child_ids[child["name"]] = int(ccur.lastrowid)

            # Growth history comes from data/sample_growth.csv and is linked by child name.
            if config.SAMPLE_GROWTH_CSV.exists():
                with open(config.SAMPLE_GROWTH_CSV, newline="", encoding="utf-8") as fh:
                    for row in csv.DictReader(fh):
                        cid = child_ids.get(row["child_name"])
                        if not cid:
                            continue
                        conn.execute(
                            "INSERT OR REPLACE INTO growth_records (child_id, age_years, height_cm, recorded_at) VALUES (?, ?, ?, ?)",
                            (cid, float(row["recorded_age_years"]), float(row["height_cm"]), row["recorded_date"]),
                        )

            parent_ids = [user_ids[e] for e in config.DEMO_PARENT_EMAILS]
            product_ids: dict[str, int] = {}
            history_seq = 0
            for row in items:
                owner_id = user_ids[row["owner_email"]]
                created = now - timedelta(days=int(row["listed_days_ago"]), hours=(int(row["listed_days_ago"]) * 3) % 9)
                cur = conn.execute(
                    """INSERT INTO products
                    (product_code, title, category, subcategory, color, age_min, age_max,
                     height_min_cm, height_max_cm, chest_min_cm, chest_max_cm, waist_min_cm, waist_max_cm,
                     foot_min_cm, foot_max_cm, size_label, condition, original_price, credit_cost, preference,
                     description, image_path, owner_id, location, status, rejection_reason, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (row["product_id"], row["product_name"], row["category"], row["subcategory"], row["color"],
                     row["age_min"], row["age_max"], row["height_min_cm"], row["height_max_cm"],
                     row["chest_min_cm"], row["chest_max_cm"], row["waist_min_cm"], row["waist_max_cm"],
                     row["foot_min_cm"], row["foot_max_cm"], row["size_label"], row["condition"],
                     row["original_price_inr"], row["credit_cost"], row["preference"], row["description"],
                     f"assets/product_images/{row['image_file']}", owner_id, row["location"], row["status"],
                     row["rejection_reason"] or None, _iso(created), _iso(created)),
                )
                product_id = int(cur.lastrowid)
                product_ids[row["product_id"]] = product_id

                if row["status"] == "Rejected":
                    conn.execute(
                        "INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, ?, ?, 'warning', 1, ?)",
                        (owner_id, "Contribution needs attention",
                         f"'{row['product_name']}' was not approved. Reason: {row['rejection_reason']}", _iso(created + timedelta(days=1))),
                    )
                    continue
                if row["status"] == "Pending Approval":
                    conn.execute(
                        "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'contribution_submitted', 'product', ?, ?, ?)",
                        (owner_id, product_id, f"Submitted '{row['product_name']}' for review", _iso(created)),
                    )
                    continue
                if row["status"] != "Exchanged":
                    continue

                # Build a consistent completed exchange: request -> accepted -> completed ledger entries.
                completed = _history_datetime(int(row["history_months_ago"]), int(row["history_day"]), now)
                requested_at = completed - timedelta(days=3, hours=2)
                accepted_at = completed - timedelta(days=1, hours=1)
                requester_id = user_ids.get(row["requester_email"]) or parent_ids[(parent_ids.index(owner_id) + 1) % len(parent_ids)]
                cost = int(row["credit_cost"])
                # Guarantee the chosen historical requester can afford the item.
                if conn.execute("SELECT credit_balance FROM users WHERE id = ?", (requester_id,)).fetchone()[0] < cost:
                    candidates = [uid for uid in parent_ids if uid != owner_id and
                                  conn.execute("SELECT credit_balance FROM users WHERE id = ?", (uid,)).fetchone()[0] >= cost]
                    if not candidates:
                        raise ValueError("Not enough starter credits to seed historical exchanges")
                    requester_id = max(candidates, key=lambda uid: conn.execute(
                        "SELECT credit_balance FROM users WHERE id = ?", (uid,)).fetchone()[0])
                if requester_id == owner_id:
                    requester_id = parent_ids[(parent_ids.index(owner_id) + 1) % len(parent_ids)]
                cur = conn.execute(
                    "INSERT INTO exchange_requests (product_id, requester_id, owner_id, status, message, credits_amount, created_at, responded_at, completed_at) "
                    "VALUES (?, ?, ?, 'Completed', ?, ?, ?, ?, ?)",
                    (product_id, requester_id, owner_id, "Synthetic demo exchange", cost,
                     _iso(requested_at), _iso(accepted_at), _iso(completed)),
                )
                exchange_id = int(cur.lastrowid)
                conn.execute("UPDATE products SET updated_at = ? WHERE id = ?", (_iso(completed), product_id))

                if cost > 0:
                    _apply_tx(conn, requester_id, -cost, "exchange_spent",
                              f"Exchange completed: {row['product_name']}", _iso(completed),
                              product_id=product_id, exchange_id=exchange_id)
                    _apply_tx(conn, owner_id, cost, "exchange_earned",
                              f"Exchange completed: {row['product_name']}", _iso(completed),
                              product_id=product_id, exchange_id=exchange_id)
                    owner_msg = f"'{row['product_name']}' found a new home. +{cost} Growth Credits added."
                    requester_msg = f"Exchange completed for '{row['product_name']}'. {cost} Growth Credits deducted."
                else:
                    owner_msg = f"Your donated '{row['product_name']}' found a new home."
                    requester_msg = f"Donation received: '{row['product_name']}'."
                conn.execute(
                    "INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, 'Exchange completed', ?, 'success', 1, ?)",
                    (owner_id, owner_msg, _iso(completed)),
                )
                conn.execute(
                    "INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, 'Exchange completed', ?, 'success', 1, ?)",
                    (requester_id, requester_msg, _iso(completed)),
                )
                conn.execute(
                    "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'exchange_completed', 'product', ?, ?, ?)",
                    (owner_id, product_id, f"Exchanged '{row['product_name']}' and earned {cost} credits", _iso(completed)),
                )
                conn.execute(
                    "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, 'exchange_completed', 'product', ?, ?, ?)",
                    (requester_id, product_id, f"Received '{row['product_name']}' for {cost} credits", _iso(completed)),
                )
                history_seq += 1

            for email, uid in user_ids.items():
                conn.execute(
                    "INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, 'Welcome to GrowAgain AI', ?, 'info', 1, ?)",
                    (uid, "Explore the marketplace, ask GrowBuddy for matches and track your impact.", _iso(now - timedelta(days=1))),
                )


def bootstrap_database(db_path: Optional[str | Path] = None) -> None:
    """Initialise schema and seed demo data only when the database is empty."""
    database.init_db(db_path)
    if database.count_users(db_path) == 0:
        seed_database(db_path, reset=False)


def reset_demo_database(db_path: Optional[str | Path] = None) -> None:
    """Reset the demo database and clear uploaded product images."""
    path = Path(db_path) if db_path else config.DB_PATH
    seed_database(path, reset=True)
    if path.resolve() == config.DB_PATH.resolve() and config.UPLOAD_PRODUCT_DIR.exists():
        for file in config.UPLOAD_PRODUCT_DIR.iterdir():
            if file.is_file() and file.name != ".gitkeep":
                file.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate GrowAgain AI synthetic data and seed the demo database.")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate products.csv, sample_growth.csv and SVG assets.")
    parser.add_argument("--reset", action="store_true", help="Recreate the SQLite database from CSV data.")
    args = parser.parse_args()
    if args.regenerate:
        generate_dataset_files(force=True)
        print(f"Generated {config.DATASET_SIZE} synthetic products, growth samples and SVG illustrations.")
    if args.reset:
        reset_demo_database()
        print(f"Demo database reset at {config.DB_PATH}")
    if not args.regenerate and not args.reset:
        bootstrap_database()
        print(f"Database ready at {config.DB_PATH}")


if __name__ == "__main__":
    main()
