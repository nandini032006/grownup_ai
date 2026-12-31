"""Smart exchange workflow: contribution approval, requests, handover, ledger.

State machine implemented and enforced inside BEGIN IMMEDIATE transactions:

    Contribution:  Pending Approval -> Available  (admin approves)
                   Pending Approval -> Rejected   (admin rejects)

    Product:       Available -> Requested -> Accepted -> Exchanged
                   Requested -> Available (declined or cancelled)

    Request:       Pending -> Accepted -> Completed
                   Pending -> Rejected / Cancelled

Invariants
----------
* Only Available items can be requested.
* A product can have at most one live request (also enforced by a partial
  unique index in SQLite).
* Owners cannot request their own products.
* Requesters must afford the item when requesting, when the owner accepts and
  again when the exchange is confirmed (their balance may have changed).
* Credits move only in confirm_exchange(), atomically with the status change.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Optional

import config
import database
from modules import credits
from modules.errors import (
    InsufficientCreditsError,
    InvalidStateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)

ACTIVE_REQUEST_STATUSES = ("Pending", "Accepted")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _get_user(conn, user_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT id, name, email, role, location, credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise NotFoundError("User account not found.")
    return row


def _notify(conn, user_id: int, title: str, message: str, kind: str = "info", created_at: Optional[str] = None) -> None:
    conn.execute(
        "INSERT INTO notifications (user_id, title, message, kind, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, title, message, kind, created_at or database.now_iso()),
    )


def _log(conn, user_id: Optional[int], action: str, entity_type: str, entity_id: Optional[int], detail: str,
         created_at: Optional[str] = None) -> None:
    conn.execute(
        "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, action, entity_type, entity_id, detail, created_at or database.now_iso()),
    )


def _next_product_code(conn) -> str:
    rows = conn.execute("SELECT product_code FROM products").fetchall()
    highest = 0
    for row in rows:
        code = str(row["product_code"] or "")
        if code.startswith("GA-"):
            try:
                highest = max(highest, int(code.split("-", 1)[1]))
            except ValueError:
                continue
    return f"GA-{highest + 1:04d}"


def _range_pair(data: dict, prefix: str, label: str, low_limit: float, high_limit: float,
                required: bool) -> tuple[Optional[float], Optional[float]]:
    low, high = data.get(f"{prefix}_min"), data.get(f"{prefix}_max")
    if low in (None, "") or high in (None, ""):
        if required:
            raise ValidationError(f"{label} minimum and maximum are required.")
        return None, None
    try:
        low, high = float(low), float(high)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} values must be numbers.") from None
    if not (low_limit <= low <= high_limit and low_limit <= high <= high_limit):
        raise ValidationError(f"{label} values must be between {low_limit:g} and {high_limit:g}.")
    if low > high:
        raise ValidationError(f"{label} minimum cannot be greater than its maximum.")
    return round(low, 1), round(high, 1)


# ---------------------------------------------------------------------------
# Contributions
# ---------------------------------------------------------------------------
def create_contribution(owner_id: int, data: dict, db_path: Optional[str | Path] = None) -> int:
    """Validate and store a new product listing in 'Pending Approval' status.

    Credit cost is always computed here from the category and preference. Any
    client-supplied credit value is ignored. No credits are awarded yet.
    """
    title = str(data.get("title") or "").strip()
    if not (3 <= len(title) <= 90):
        raise ValidationError("Product name must be 3–90 characters.")
    category = str(data.get("category") or "").strip()
    if category not in config.CATEGORIES:
        raise ValidationError("Please choose a valid category.")
    subcategory = str(data.get("subcategory") or "").strip()
    if subcategory not in config.SUBCATEGORIES[category]:
        raise ValidationError("Please choose a valid subcategory for the selected category.")
    color = str(data.get("color") or "").strip()
    if len(color) > 30:
        raise ValidationError("Colour name is too long.")
    size_label = str(data.get("size_label") or "").strip()
    if size_label not in config.SIZE_CODES:
        raise ValidationError("Please choose a valid size band.")
    condition = str(data.get("condition") or "").strip()
    if condition not in config.CONDITIONS:
        raise ValidationError("Please choose a valid condition.")
    preference = str(data.get("preference") or "Exchange").strip()
    if preference not in ("Exchange", "Donate"):
        raise ValidationError("Preference must be Exchange or Donate.")
    location = str(data.get("location") or "").strip()
    if not (2 <= len(location) <= 60):
        raise ValidationError("Pickup location is required.")
    description = str(data.get("description") or "").strip()
    if len(description) > 500:
        raise ValidationError("Description must be 500 characters or fewer.")

    def _number(field: str, label: str, low: float, high: float) -> float:
        try:
            value = float(data.get(field))
        except (TypeError, ValueError):
            raise ValidationError(f"{label} must be a number.") from None
        if not (low <= value <= high):
            raise ValidationError(f"{label} must be between {low:g} and {high:g}.")
        return value

    age_min = _number("age_min", "Age group minimum", 1, 16)
    age_max = _number("age_max", "Age group maximum", 1, 16)
    if age_min > age_max:
        raise ValidationError("Age group minimum cannot be greater than maximum.")
    height_min, height_max = _range_pair(data, "height", "Height compatibility", 40, 210, True)
    if category == "Footwear":
        chest_min = chest_max = waist_min = waist_max = None
        foot_min, foot_max = _range_pair(data, "foot", "Foot length", 8, 35, True)
    else:
        foot_min = foot_max = None
        chest_min, chest_max = _range_pair(data, "chest", "Chest measurement", 20, 140, True)
        waist_min, waist_max = _range_pair(data, "waist", "Waist measurement", 20, 140, True)

    original_price = _number("original_price", "Original estimated price", 0, 100000)
    credit_cost = credits.credit_value_for(category, preference)
    image_path = str(data.get("image_path") or "assets/product_images/fallback.svg").strip()
    now = database.now_iso()

    with database.connection(db_path) as conn:
        with database.transaction(conn):
            if conn.execute("SELECT id FROM users WHERE id = ?", (owner_id,)).fetchone() is None:
                raise NotFoundError("User account not found.")
            product_code = _next_product_code(conn)
            cur = conn.execute(
                """INSERT INTO products
                (product_code, title, category, subcategory, color, age_min, age_max,
                 height_min_cm, height_max_cm, chest_min_cm, chest_max_cm, waist_min_cm, waist_max_cm,
                 foot_min_cm, foot_max_cm, size_label, condition, original_price, credit_cost, preference,
                 description, image_path, owner_id, location, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending Approval', ?, ?)""",
                (product_code, title, category, subcategory, color, age_min, age_max, height_min, height_max,
                 chest_min, chest_max, waist_min, waist_max, foot_min, foot_max, size_label, condition,
                 original_price, credit_cost, preference, description, image_path, owner_id, location, now, now),
            )
            product_id = int(cur.lastrowid)
            _log(conn, owner_id, "contribution_submitted", "product", product_id,
                 f"Submitted '{title}' for review ({product_code})", now)
            _notify(conn, owner_id, "Listing submitted for review",
                    f"'{title}' is awaiting admin approval. Credits are released only after a confirmed exchange.",
                    "info", now)
            for admin in conn.execute("SELECT id FROM users WHERE role = 'admin'").fetchall():
                _notify(conn, int(admin["id"]), "New contribution to review",
                        f"{title} ({product_code}) is waiting in the approval queue.", "info", now)
    return product_id


def review_contribution(admin_id: int, product_id: int, approve: bool, reason: str = "",
                        db_path: Optional[str | Path] = None) -> str:
    """Approve or reject a Pending Approval listing. Admin only. Returns new status."""
    reason = (reason or "").strip()
    if len(reason) > 300:
        raise ValidationError("Rejection reason must be 300 characters or fewer.")
    if not approve and not reason:
        raise ValidationError("Please provide a short reason for rejecting this contribution.")
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            admin = _get_user(conn, admin_id)
            if admin["role"] != "admin":
                raise PermissionDeniedError("Only an admin can approve or reject contributions.")
            product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                raise NotFoundError("Product not found.")
            if product["status"] != "Pending Approval":
                raise InvalidStateError(f"Only items awaiting approval can be reviewed (current status: {product['status']}).")
            new_status = "Available" if approve else "Rejected"
            conn.execute(
                "UPDATE products SET status = ?, rejection_reason = ?, updated_at = ? WHERE id = ? AND status = 'Pending Approval'",
                (new_status, None if approve else reason, now, product_id),
            )
            if product["owner_id"] is not None:
                if approve:
                    _notify(conn, int(product["owner_id"]), "Contribution approved",
                            f"'{product['title']}' is now live in the marketplace. Credits unlock when an exchange is confirmed.",
                            "success", now)
                else:
                    _notify(conn, int(product["owner_id"]), "Contribution needs changes",
                            f"'{product['title']}' was not approved. Reason: {reason}", "warning", now)
            _log(conn, admin_id, "contribution_approved" if approve else "contribution_rejected", "product",
                 product_id, f"{'Approved' if approve else 'Rejected'} '{product['title']}'" + ("" if approve else f": {reason}"), now)
            if product["owner_id"] is not None:
                _log(conn, int(product["owner_id"]), "contribution_approved" if approve else "contribution_rejected",
                     "product", product_id,
                     f"Your item '{product['title']}' was {'approved and listed' if approve else 'rejected: ' + reason}", now)
    return new_status


# ---------------------------------------------------------------------------
# Product/request reads
# ---------------------------------------------------------------------------
_PRODUCT_OWNER_SELECT = (
    "SELECT p.*, u.name AS owner_name, u.location AS owner_location, u.email AS owner_email "
    "FROM products p LEFT JOIN users u ON u.id = p.owner_id "
)

_REQUEST_SELECT = (
    "SELECT r.*, p.title, p.category, p.subcategory, p.size_label, p.condition, p.image_path, "
    "p.preference, p.location AS product_location, p.product_code, p.credit_cost AS product_credit_cost, "
    "o.name AS owner_name, o.location AS owner_location, q.name AS requester_name, "
    "q.location AS requester_location, q.email AS requester_email, o.email AS owner_email "
    "FROM exchange_requests r JOIN products p ON p.id = r.product_id "
    "JOIN users o ON o.id = r.owner_id JOIN users q ON q.id = r.requester_id "
)

_REQUEST_ORDER = (
    " ORDER BY CASE r.status WHEN 'Pending' THEN 0 WHEN 'Accepted' THEN 1 WHEN 'Completed' THEN 2 "
    "WHEN 'Rejected' THEN 3 ELSE 4 END, r.created_at DESC, r.id DESC"
)


def get_product(product_id: int, db_path: Optional[str | Path] = None) -> Optional[dict]:
    with database.connection(db_path) as conn:
        row = conn.execute(_PRODUCT_OWNER_SELECT + "WHERE p.id = ?", (product_id,)).fetchone()
    return dict(row) if row else None


def list_my_products(user_id: int, db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            _PRODUCT_OWNER_SELECT + "WHERE p.owner_id = ? ORDER BY CASE p.status "
            "WHEN 'Requested' THEN 0 WHEN 'Accepted' THEN 1 WHEN 'Available' THEN 2 "
            "WHEN 'Pending Approval' THEN 3 WHEN 'Exchanged' THEN 4 ELSE 5 END, p.id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_all_products(status: Optional[str] = None, category: Optional[str] = None,
                      limit: Optional[int] = None, db_path: Optional[str | Path] = None) -> list[dict]:
    sql = _PRODUCT_OWNER_SELECT + "WHERE 1=1"
    params: list[Any] = []
    if status and status != "All":
        sql += " AND p.status = ?"
        params.append(status)
    if category and category != "All":
        sql += " AND p.category = ?"
        params.append(category)
    sql += " ORDER BY p.id DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_request(request_id: int, db_path: Optional[str | Path] = None) -> Optional[dict]:
    with database.connection(db_path) as conn:
        row = conn.execute(_REQUEST_SELECT + "WHERE r.id = ?", (request_id,)).fetchone()
    return dict(row) if row else None


def get_requests_for_owner(owner_id: int, statuses: Optional[tuple[str, ...]] = None,
                           db_path: Optional[str | Path] = None) -> list[dict]:
    sql = _REQUEST_SELECT + "WHERE r.owner_id = ?"
    params: list[Any] = [owner_id]
    if statuses:
        sql += " AND r.status IN (%s)" % ",".join("?" for _ in statuses)
        params.extend(statuses)
    sql += _REQUEST_ORDER
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_requests_for_requester(requester_id: int, statuses: Optional[tuple[str, ...]] = None,
                               db_path: Optional[str | Path] = None) -> list[dict]:
    sql = _REQUEST_SELECT + "WHERE r.requester_id = ?"
    params: list[Any] = [requester_id]
    if statuses:
        sql += " AND r.status IN (%s)" % ",".join("?" for _ in statuses)
        params.extend(statuses)
    sql += _REQUEST_ORDER
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_all_requests(status: Optional[str] = None, db_path: Optional[str | Path] = None) -> list[dict]:
    sql = _REQUEST_SELECT + "WHERE 1=1"
    params: list[Any] = []
    if status and status != "All":
        sql += " AND r.status = ?"
        params.append(status)
    sql += _REQUEST_ORDER
    with database.connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def count_incoming_pending(owner_id: int, db_path: Optional[str | Path] = None) -> int:
    with database.connection(db_path) as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM exchange_requests WHERE owner_id = ? AND status = 'Pending'", (owner_id,)
        ).fetchone()[0])


# ---------------------------------------------------------------------------
# Workflow actions
# ---------------------------------------------------------------------------
def request_exchange(product_id: int, requester_id: int, message: str = "",
                     db_path: Optional[str | Path] = None) -> int:
    """Create a Pending request for an Available product and mark it Requested."""
    message = (message or "").strip()
    if len(message) > 280:
        raise ValidationError("Message must be 280 characters or fewer.")
    now = database.now_iso()
    with database.connection(db_path) as conn:
        try:
            with database.transaction(conn):
                requester = _get_user(conn, requester_id)
                if requester["role"] != "parent":
                    raise PermissionDeniedError("Only parent accounts can request items.")
                product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
                if product is None:
                    raise NotFoundError("Product not found.")
                if product["owner_id"] == requester_id:
                    raise ValidationError("You cannot request your own product.")
                if product["owner_id"] is None:
                    raise InvalidStateError("This item has no owner and cannot be requested.")
                if product["status"] != "Available":
                    raise InvalidStateError(
                        "This item is no longer available — another parent may have already requested it."
                    )
                cost = int(product["credit_cost"])
                balance = int(requester["credit_balance"])
                if cost > balance:
                    raise InsufficientCreditsError(
                        f"This item costs {cost} credits but your balance is {balance}. "
                        f"You need {cost - balance} more credits."
                    )
                owner = _get_user(conn, int(product["owner_id"]))
                existing = conn.execute(
                    "SELECT id FROM exchange_requests WHERE product_id = ? AND status IN ('Pending', 'Accepted')",
                    (product_id,),
                ).fetchone()
                if existing:
                    raise InvalidStateError("This item already has an active request.")
                cur = conn.execute(
                    "INSERT INTO exchange_requests (product_id, requester_id, owner_id, status, message, credits_amount, created_at) "
                    "VALUES (?, ?, ?, 'Pending', ?, ?, ?)",
                    (product_id, requester_id, owner["id"], message, cost, now),
                )
                request_id = int(cur.lastrowid)
                updated = conn.execute(
                    "UPDATE products SET status = 'Requested', updated_at = ? WHERE id = ? AND status = 'Available'",
                    (now, product_id),
                )
                if updated.rowcount != 1:
                    raise InvalidStateError("This item was just updated by someone else. Please refresh.")
                _notify(conn, int(owner["id"]), "New exchange request",
                        f"{requester['name']} requested '{product['title']}' ({cost} credits). "
                        "Review it in Exchange Hub.", "info", now)
                _log(conn, requester_id, "request_created", "exchange_request", request_id,
                     f"Requested '{product['title']}' from {owner['name']} ({cost} credits)", now)
                return request_id
        except sqlite3.IntegrityError:
            raise InvalidStateError("This item already has an active request.") from None


def cancel_request(request_id: int, requester_id: int, db_path: Optional[str | Path] = None) -> None:
    """Requester cancels a still-Pending request; item returns to Available."""
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            request = conn.execute("SELECT * FROM exchange_requests WHERE id = ?", (request_id,)).fetchone()
            if request is None:
                raise NotFoundError("Exchange request not found.")
            if int(request["requester_id"]) != requester_id:
                raise PermissionDeniedError("You can only cancel your own requests.")
            if request["status"] != "Pending":
                raise InvalidStateError("Only a pending request can be cancelled.")
            product = conn.execute("SELECT * FROM products WHERE id = ?", (request["product_id"],)).fetchone()
            conn.execute("UPDATE exchange_requests SET status = 'Cancelled', responded_at = ? WHERE id = ? AND status = 'Pending'",
                         (now, request_id))
            if product and product["status"] == "Requested":
                conn.execute("UPDATE products SET status = 'Available', updated_at = ? WHERE id = ?", (now, product["id"]))
            _notify(conn, int(request["owner_id"]), "Request withdrawn",
                    f"A pending request for '{product['title'] if product else 'your item'}' was withdrawn by the requester.",
                    "info", now)
            _log(conn, requester_id, "request_cancelled", "exchange_request", request_id,
                 f"Cancelled request for '{product['title'] if product else 'item'}'", now)


def respond_to_request(request_id: int, owner_id: int, accept: bool, rejection_reason: str = "",
                       db_path: Optional[str | Path] = None) -> str:
    """Owner accepts (Pending -> Accepted) or declines (Pending -> Rejected)."""
    rejection_reason = (rejection_reason or "").strip()
    if len(rejection_reason) > 280:
        raise ValidationError("Reason must be 280 characters or fewer.")
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            request = conn.execute("SELECT * FROM exchange_requests WHERE id = ?", (request_id,)).fetchone()
            if request is None:
                raise NotFoundError("Exchange request not found.")
            if int(request["owner_id"]) != owner_id:
                raise PermissionDeniedError("Only the item's owner can respond to this request.")
            if request["status"] != "Pending":
                raise InvalidStateError("This request has already been handled.")
            product = conn.execute("SELECT * FROM products WHERE id = ?", (request["product_id"],)).fetchone()
            if product is None:
                raise NotFoundError("Product not found.")
            if product["status"] != "Requested":
                raise InvalidStateError("The product is no longer in Requested status.")
            owner = _get_user(conn, owner_id)
            requester = _get_user(conn, int(request["requester_id"]))

            if accept:
                cost = int(request["credits_amount"])
                if int(requester["credit_balance"]) < cost:
                    raise InsufficientCreditsError(
                        f"{requester['name']} now has only {requester['credit_balance']} credits and cannot cover "
                        f"the {cost}-credit exchange. You can decline this request."
                    )
                conn.execute(
                    "UPDATE exchange_requests SET status = 'Accepted', responded_at = ?, rejection_reason = NULL WHERE id = ? AND status = 'Pending'",
                    (now, request_id),
                )
                conn.execute("UPDATE products SET status = 'Accepted', updated_at = ? WHERE id = ? AND status = 'Requested'",
                             (now, product["id"]))
                _notify(conn, int(requester["id"]), "Request accepted",
                        f"{owner['name']} accepted your request for '{product['title']}'. "
                        "Arrange handover, then confirm the exchange in Exchange Hub to release credits.",
                        "success", now)
                _log(conn, owner_id, "request_accepted", "exchange_request", request_id,
                     f"Accepted {requester['name']}'s request for '{product['title']}'", now)
                return "Accepted"

            conn.execute(
                "UPDATE exchange_requests SET status = 'Rejected', responded_at = ?, rejection_reason = ? WHERE id = ? AND status = 'Pending'",
                (now, rejection_reason or None, request_id),
            )
            conn.execute("UPDATE products SET status = 'Available', updated_at = ? WHERE id = ? AND status = 'Requested'",
                         (now, product["id"]))
            extra = f" Reason: {rejection_reason}" if rejection_reason else ""
            _notify(conn, int(requester["id"]), "Request declined",
                    f"{owner['name']} declined your request for '{product['title']}'.{extra}",
                    "warning", now)
            _log(conn, owner_id, "request_declined", "exchange_request", request_id,
                 f"Declined {requester['name']}'s request for '{product['title']}'", now)
            return "Rejected"


def confirm_exchange(request_id: int, actor_id: int, db_path: Optional[str | Path] = None) -> dict:
    """Confirm handover of an Accepted request; atomically transfer credits.

    Either the owner or the requester may confirm after acceptance. Credits are
    deducted from the requester and added to the owner in the same transaction
    that marks the request Completed and the product Exchanged.
    """
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            request = conn.execute("SELECT * FROM exchange_requests WHERE id = ?", (request_id,)).fetchone()
            if request is None:
                raise NotFoundError("Exchange request not found.")
            if actor_id not in (int(request["owner_id"]), int(request["requester_id"])):
                raise PermissionDeniedError("Only the two parents in this exchange can confirm it.")
            if request["status"] == "Completed":
                raise InvalidStateError("This exchange has already been completed.")
            if request["status"] != "Accepted":
                raise InvalidStateError("The contributor must accept the request before the exchange can be confirmed.")
            product = conn.execute("SELECT * FROM products WHERE id = ?", (request["product_id"],)).fetchone()
            if product is None:
                raise NotFoundError("Product not found.")
            if product["status"] != "Accepted":
                raise InvalidStateError("The product is not awaiting exchange confirmation.")

            owner = _get_user(conn, int(request["owner_id"]))
            requester = _get_user(conn, int(request["requester_id"]))
            cost = int(request["credits_amount"])
            if cost != int(product["credit_cost"]):
                # Defensive: price should be locked at request creation.
                cost = int(product["credit_cost"])
            if cost > int(requester["credit_balance"]):
                raise InsufficientCreditsError(
                    f"{requester['name']} has {requester['credit_balance']} credits but this exchange needs {cost}. "
                    "Ask the requester to earn more credits before confirming."
                )

            updated = conn.execute(
                "UPDATE products SET status = 'Exchanged', updated_at = ? WHERE id = ? AND status = 'Accepted'",
                (now, product["id"]),
            )
            if updated.rowcount != 1:
                raise InvalidStateError("The product status changed unexpectedly. Please refresh.")
            conn.execute(
                "UPDATE exchange_requests SET status = 'Completed', completed_at = ?, credits_amount = ? WHERE id = ? AND status = 'Accepted'",
                (now, cost, request_id),
            )

            owner_balance = int(owner["credit_balance"])
            requester_balance = int(requester["credit_balance"])
            if cost > 0:
                requester_balance = credits.apply_credit_entry(
                    conn, int(requester["id"]), -cost, "exchange_spent",
                    f"Exchange completed: {product['title']}", product_id=int(product["id"]),
                    exchange_id=request_id, created_at=now,
                )
                owner_balance = credits.apply_credit_entry(
                    conn, int(owner["id"]), cost, "exchange_earned",
                    f"Exchange completed: {product['title']}", product_id=int(product["id"]),
                    exchange_id=request_id, created_at=now,
                )
                _notify(conn, int(owner["id"]), "Exchange completed — credits added",
                        f"'{product['title']}' was handed over. +{cost} Growth Credits are now in your wallet.",
                        "success", now)
                _notify(conn, int(requester["id"]), "Exchange completed",
                        f"'{product['title']}' is yours. {cost} Growth Credits were deducted from your wallet.",
                        "success", now)
                owner_detail = f"Exchanged '{product['title']}' and earned {cost} credits"
                requester_detail = f"Received '{product['title']}' for {cost} credits"
            else:
                _notify(conn, int(owner["id"]), "Donation completed",
                        f"Your donated '{product['title']}' found a new home. Thank you for keeping it in use.",
                        "success", now)
                _notify(conn, int(requester["id"]), "Donation received",
                        f"'{product['title']}' is yours — a free donation. No credits were deducted.",
                        "success", now)
                owner_detail = f"Donated '{product['title']}'"
                requester_detail = f"Received donated '{product['title']}'"

            _log(conn, int(owner["id"]), "exchange_completed", "exchange_request", request_id, owner_detail, now)
            _log(conn, int(requester["id"]), "exchange_completed", "exchange_request", request_id, requester_detail, now)
            _log(conn, actor_id, "exchange_confirmed", "exchange_request", request_id,
                 f"Confirmed handover for '{product['title']}'", now)

            return {
                "request_id": request_id,
                "product_id": int(product["id"]),
                "product_title": product["title"],
                "category": product["category"],
                "credits": cost,
                "is_donation": cost == 0,
                "requester_id": int(requester["id"]),
                "requester_name": requester["name"],
                "owner_id": int(owner["id"]),
                "owner_name": owner["name"],
                "requester_new_balance": requester_balance,
                "owner_new_balance": owner_balance,
                "completed_at": now,
            }
