"""Explainable hybrid content-based recommendation engine.

Score formula (weights are fixed and documented in config.py):

    match = 0.45 * Measurement compatibility
          + 0.25 * Category compatibility
          + 0.15 * Condition
          + 0.15 * Credit affordability

Scikit-learn usage
------------------
* ``OneHotEncoder`` + ``cosine_similarity`` encode category identity and measure
  content similarity between the requested category and each product.
* ``MinMaxScaler`` normalizes the four raw numeric features using fixed domain
  bounds (not candidate-relative bounds, which would inflate weak matches).
* The weighted sum is a transparent ranking score. It is NOT a probability of
  satisfaction and not a trained machine-learning accuracy metric.

Hard filters applied before ranking: status must be Available, products must
not belong to the requesting parent, categories must be compatible, and any
explicit size/credit/location/condition/text constraints must pass.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder

import config
import database
from modules import authentication
from modules.errors import ValidationError

WEIGHT_VECTOR = np.array([
    config.RECOMMENDATION_WEIGHTS["measurement"],
    config.RECOMMENDATION_WEIGHTS["category"],
    config.RECOMMENDATION_WEIGHTS["condition"],
    config.RECOMMENDATION_WEIGHTS["affordability"],
], dtype=float)

CONDITION_ORDER = ["Fair", "Good", "Excellent", "Like New", "New"]


# ---------------------------------------------------------------------------
# Scikit-learn preprocessors
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _category_encoder() -> OneHotEncoder:
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    encoder.fit(np.array(config.CATEGORIES, dtype=object).reshape(-1, 1))
    return encoder


@lru_cache(maxsize=1)
def _feature_scaler() -> MinMaxScaler:
    """MinMaxScaler fitted to documented raw feature domains."""
    keys = ["measurement", "category", "condition", "affordability"]
    lows = np.array([config.FEATURE_DOMAINS[k][0] for k in keys], dtype=float)
    highs = np.array([config.FEATURE_DOMAINS[k][1] for k in keys], dtype=float)
    scaler = MinMaxScaler(feature_range=(0, 1), clip=True)
    scaler.fit(np.vstack([lows, highs]))
    return scaler


def _category_similarity(product_categories: list[str], requested: str) -> np.ndarray:
    """Return cosine similarity of one-hot category vectors (1.0 same, 0 otherwise)."""
    encoder = _category_encoder()
    product_vectors = encoder.transform(np.array(product_categories, dtype=object).reshape(-1, 1))
    request_vector = encoder.transform(np.array([[requested]], dtype=object))
    sims = cosine_similarity(product_vectors, request_vector).reshape(-1)
    return np.clip(sims, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Measurement fit
# ---------------------------------------------------------------------------
def _range_fit(value: float, low: Optional[float], high: Optional[float], tolerance: float) -> tuple[float, str]:
    """Score how well a child's measurement fits a product's accepted range.

    Inside the range -> 1.0. Below the range (item is roomier) or above the
    range (item is smaller) the score drops linearly to 0 at ``tolerance``.
    """
    if low is None or high is None:
        return 1.0, "unknown"
    if low <= value <= high:
        return 1.0, "fits"
    if value < low:
        gap = low - value
        score = max(0.0, 1.0 - gap / tolerance)
        return score, "roomy"
    gap = value - high
    score = max(0.0, 1.0 - gap / tolerance)
    return score, "small"


def _age_fit(age: float, age_min: Optional[float], age_max: Optional[float]) -> tuple[float, str]:
    if age_min is None or age_max is None:
        return 1.0, "unknown"
    if age_min - 0.25 <= age <= age_max + 0.25:
        return 1.0, "fits"
    gap = (age_min - 0.25 - age) if age < age_min else (age - age_max - 0.25)
    return max(0.0, 1.0 - gap / 1.5), "roomy" if age < age_min else "small"


def _measurement_fit(product: dict, child: dict) -> dict:
    """Compute measurement fit percent, per-dimension notes and the basis used."""
    is_footwear = product.get("category") == "Footwear"
    age = _as_float(child.get("age_years"))
    height = _as_float(child.get("height_cm"))
    chest = _as_float(child.get("chest_cm"))
    waist = _as_float(child.get("waist_cm"))
    foot = _as_float(child.get("foot_length_cm"))

    dims: list[tuple[str, float, float, str, float]] = []  # key, score, weight, status, value

    if is_footwear:
        if foot is not None and product.get("foot_min_cm") is not None:
            score, status = _range_fit(foot, _as_float(product.get("foot_min_cm")), _as_float(product.get("foot_max_cm")), 1.5)
            dims.append(("foot_length", score, 0.75, status, foot))
        if height is not None and product.get("height_min_cm") is not None:
            weight = 0.25 if any(d[0] == "foot_length" for d in dims) else 0.55
            score, status = _range_fit(height, _as_float(product.get("height_min_cm")), _as_float(product.get("height_max_cm")), 8.0)
            dims.append(("height", score, weight, status, height))
        if age is not None and (not dims or not any(d[0] == "foot_length" for d in dims)):
            weight = 0.45 if any(d[0] == "height" for d in dims) else 1.0
            score, status = _age_fit(age, _as_float(product.get("age_min")), _as_float(product.get("age_max")))
            dims.append(("age", score, weight, status, age))
    else:
        if height is not None and product.get("height_min_cm") is not None:
            score, status = _range_fit(height, _as_float(product.get("height_min_cm")), _as_float(product.get("height_max_cm")), 8.0)
            dims.append(("height", score, 0.45, status, height))
        if chest is not None and product.get("chest_min_cm") is not None:
            score, status = _range_fit(chest, _as_float(product.get("chest_min_cm")), _as_float(product.get("chest_max_cm")), 6.0)
            dims.append(("chest", score, 0.35, status, chest))
        if waist is not None and product.get("waist_min_cm") is not None:
            score, status = _range_fit(waist, _as_float(product.get("waist_min_cm")), _as_float(product.get("waist_max_cm")), 6.0)
            dims.append(("waist", score, 0.20, status, waist))
        if not dims and age is not None:
            score, status = _age_fit(age, _as_float(product.get("age_min")), _as_float(product.get("age_max")))
            dims.append(("age", score, 1.0, status, age))

    if not dims:
        # Extremely defensive fallback: no usable measurements or age.
        return {
            "percent": 50.0, "basis": ["no data"], "details": {}, "notes": ["Not enough profile data to assess fit."],
            "summary": "Fit could not be assessed — add your child's measurements.",
        }

    total_weight = sum(d[2] for d in dims)
    percent = sum(d[1] * d[2] for d in dims) / total_weight * 100.0
    details: dict[str, dict] = {}
    notes: list[str] = []
    labels = {"height": "Height", "chest": "Chest", "waist": "Waist", "foot_length": "Foot length", "age": "Age"}
    for key, score, _weight, status, _value in dims:
        details[key] = {"score": round(score * 100, 1), "status": status, "label": labels[key]}
        if status == "fits":
            notes.append(f"{labels[key]} fits")
        elif status == "roomy":
            notes.append(f"{labels[key]} is roomy (can grow into it)")
        elif status == "small":
            notes.append(f"{labels[key]} may be too small/snug")
    basis = [d[0] for d in dims]
    summary = " · ".join(notes) if notes else "Fit could not be assessed."
    if basis == ["age"]:
        summary = notes[0] + " (age-based fallback — add measurements for a better fit check)"
    return {"percent": float(percent), "basis": basis, "details": details, "notes": notes, "summary": summary}


def _as_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Affordability / explanation
# ---------------------------------------------------------------------------
def affordability_percent(cost: int, balance: int) -> float:
    """100 = very comfortable, 50 = costs the entire balance, 0 = >= 2x balance."""
    if cost <= 0:
        return 100.0
    if balance <= 0:
        return 0.0
    ratio = cost / float(balance)
    return float(np.clip((2.0 - ratio) / 2.0, 0.0, 1.0) * 100.0)


def match_label(score: float) -> str:
    if score >= 85:
        return "Excellent match"
    if score >= 70:
        return "Strong match"
    if score >= 55:
        return "Good match"
    return "Possible match"


def _join_clauses(clauses: list[str]) -> str:
    if not clauses:
        return ""
    if len(clauses) == 1:
        return clauses[0]
    return ", ".join(clauses[:-1]) + " and " + clauses[-1]


def _explain(product: dict, child_name: str, component_percent: dict, balance: int,
             requested_category: Optional[str], adjacency_used: bool) -> str:
    m = component_percent["measurement"]
    c = component_percent["category"]
    cost = int(product.get("credit_cost") or 0)
    clauses = []

    if m >= 85:
        clauses.append(f"the measurements fit {child_name}'s profile well")
    elif m >= 65:
        clauses.append(f"the measurements are a close fit for {child_name} (see fit notes)")
    else:
        clauses.append(f"the measurement fit is limited — check the fit notes before requesting")

    if adjacency_used:
        clauses.append(f"it is a close alternative ({product['category'].lower()}) to the {requested_category.lower()} requested")
    elif requested_category and requested_category in config.CATEGORIES:
        clauses.append(f"it is the {product['category'].lower()} you asked for")
    elif requested_category == "Clothing":
        clauses.append(f"it is a {product['category'].lower()} for {product.get('size_label', '')} kids")
    else:
        clauses.append(f"it is a {product['category'].lower()} in size {product.get('size_label', '')}")

    clauses.append(f"it is in {str(product['condition']).lower()} condition")

    if cost == 0:
        clauses.append("it is a free donation")
    elif cost <= balance:
        clauses.append(f"it fits your {balance}-credit balance")
    else:
        clauses.append(f"it costs {cost} credits — {cost - balance} more than your balance")
    return "Recommended because " + _join_clauses(clauses) + "."


# ---------------------------------------------------------------------------
# Main API
# ---------------------------------------------------------------------------
def recommend_products(
    user_id: int,
    category: Optional[str] = None,
    size_label: Optional[str] = None,
    max_credits: Optional[int] = None,
    location: Optional[str] = None,
    query_text: Optional[str] = None,
    min_condition: Optional[str] = None,
    include_adjacent: bool = True,
    top_n: Optional[int] = 12,
    child: Optional[dict] = None,
    db_path: Optional[str | Path] = None,
) -> list[dict]:
    """Return available products ranked by the explainable hybrid match score.

    ``child`` can be supplied by GrowBuddy to evaluate a hypothetical/updated
    profile from the conversation without changing the saved child profile.
    """
    with database.connection(db_path) as conn:
        if child is None:
            row = conn.execute("SELECT * FROM children WHERE user_id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValidationError("Add your child's profile before requesting recommendations.")
            child = dict(row)
        child = dict(child)
        balance = int(conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()["credit_balance"])

        if min_condition is not None and min_condition not in CONDITION_ORDER:
            raise ValidationError("Unknown condition filter.")
        if max_credits is not None:
            max_credits = int(max_credits)
            if max_credits < 0:
                raise ValidationError("Credit limit cannot be negative.")
        if category and category not in ("All", "Clothing") and category not in config.CATEGORIES:
            raise ValidationError(f"Unknown category '{category}'.")

        sql = (
            "SELECT p.*, u.name AS owner_name, u.location AS owner_location "
            "FROM products p JOIN users u ON u.id = p.owner_id "
            "WHERE p.status = 'Available' AND p.owner_id IS NOT NULL AND p.owner_id <> ?"
        )
        params: list[Any] = [user_id]
        if max_credits is not None:
            sql += " AND p.credit_cost <= ?"
            params.append(max_credits)
        if size_label:
            sql += " AND p.size_label = ?"
            params.append(size_label)
        if location:
            sql += " AND LOWER(p.location) = LOWER(?)"
            params.append(location)
        if min_condition:
            allowed_conditions = CONDITION_ORDER[CONDITION_ORDER.index(min_condition):]
            placeholders = ",".join("?" for _ in allowed_conditions)
            sql += f" AND p.condition IN ({placeholders})"
            params.extend(allowed_conditions)
        sql += " ORDER BY p.id"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    # ---- Category compatibility filter + score -----------------------------
    requested = category if category not in (None, "", "All") else None
    cat_mode = "all"
    allowed_categories = set(config.CATEGORIES)
    if requested == "Clothing":
        cat_mode = "broad"
        allowed_categories = set(config.CLOTHING_CATEGORIES)
    elif requested in config.CATEGORIES:
        cat_mode = "exact"
        allowed_categories = {requested}
        if include_adjacent:
            allowed_categories |= {b for (a, b) in config.CATEGORY_NEIGHBOURS if a == requested}

    candidates: list[dict] = []
    for row in rows:
        if row["category"] not in allowed_categories:
            continue
        if query_text and query_text.strip():
            haystack = " ".join(str(row.get(k) or "") for k in ("title", "category", "subcategory", "color", "description", "location")).lower()
            tokens = [t for t in query_text.lower().split() if t]
            if tokens and not all(tok in haystack for tok in tokens):
                continue
        candidates.append(row)

    if not candidates:
        return []

    # ---- OneHotEncoder + cosine similarity for category compatibility ------
    product_categories = [c["category"] for c in candidates]
    if cat_mode == "exact":
        base_sims = _category_similarity(product_categories, requested)
        category_fractions = []
        adjacency_flags = []
        for idx, row in enumerate(candidates):
            cat = row["category"]
            adjacent = cat != requested and (requested, cat) in config.CATEGORY_NEIGHBOURS
            adjacency_flags.append(adjacent)
            adjacency_score = config.ADJACENT_CATEGORY_SCORE if adjacent else 0.0
            category_fractions.append(float(max(base_sims[idx], adjacency_score)))
        category_fractions = np.array(category_fractions, dtype=float)
    else:
        # Broad "Clothing"/"All" requests: every eligible candidate satisfies the
        # category intent equally. Encode/decode once so the pipeline is identical.
        base_sims = _category_similarity(product_categories, product_categories[0])
        category_fractions = np.ones(len(candidates), dtype=float)
        adjacency_flags = [False] * len(candidates)

    # ---- Raw numeric features ------------------------------------------------
    measurement_details = []
    raw_rows = []
    for idx, row in enumerate(candidates):
        m = _measurement_fit(row, child)
        measurement_details.append(m)
        cond_raw = float(config.CONDITION_SCORE.get(row["condition"], 1.0))
        aff_raw = affordability_percent(int(row.get("credit_cost") or 0), balance)
        raw_rows.append([
            m["percent"],
            category_fractions[idx] * 100.0,
            cond_raw,
            aff_raw,
        ])
    raw_matrix = np.array(raw_rows, dtype=float)

    # ---- MinMaxScaler normalization + weighted hybrid score -----------------
    normalized = _feature_scaler().transform(raw_matrix)
    hybrid = normalized @ WEIGHT_VECTOR
    scores = hybrid * 100.0

    child_name = (child.get("name") or "your child").strip() or "your child"
    results: list[dict] = []
    for idx, row in enumerate(candidates):
        norm = normalized[idx]
        component_percent = {
            "measurement": round(float(norm[0] * 100.0), 1),
            "category": round(float(norm[1] * 100.0), 1),
            "condition": round(float(norm[2] * 100.0), 1),
            "affordability": round(float(norm[3] * 100.0), 1),
        }
        contributions = {
            "measurement": round(float(norm[0] * WEIGHT_VECTOR[0] * 100.0), 1),
            "category": round(float(norm[1] * WEIGHT_VECTOR[1] * 100.0), 1),
            "condition": round(float(norm[2] * WEIGHT_VECTOR[2] * 100.0), 1),
            "affordability": round(float(norm[3] * WEIGHT_VECTOR[3] * 100.0), 1),
        }
        score = float(scores[idx])
        cost = int(row.get("credit_cost") or 0)
        item = dict(row)
        item.update({
            "match_score": round(score, 2),
            "match_percentage": int(round(score)),
            "match_label": match_label(score),
            "explanation": _explain(row, child_name, component_percent, balance,
                                    requested, bool(adjacency_flags[idx])),
            "fit_summary": measurement_details[idx]["summary"],
            "fit_details": measurement_details[idx]["details"],
            "fit_basis": measurement_details[idx]["basis"],
            "components": component_percent,
            "weighted_contributions": contributions,
            "weights": dict(config.RECOMMENDATION_WEIGHTS),
            "can_afford": cost <= balance,
            "shortfall": max(0, cost - balance),
            "balance": balance,
            "is_adjacent_category": bool(adjacency_flags[idx]),
            "category_relation": (
                "close alternative" if adjacency_flags[idx] else
                "exact category" if cat_mode == "exact" else
                "broad match" if cat_mode == "broad" else "any category"
            ),
        })
        results.append(item)

    # Stable sort: highest score, then better condition, then lower cost, then id.
    results.sort(key=lambda r: (-r["match_score"], -r["components"]["condition"], r["credit_cost"], r["id"]))
    if top_n is not None:
        return results[: max(0, int(top_n))]
    return results
