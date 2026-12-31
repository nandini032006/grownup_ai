"""Experimental growth forecasting with scikit-learn LinearRegression.

How the estimate is produced (transparent by design)
-----------------------------------------------------
1. Measurements (age in years -> height in cm) are loaded for the child.
2. With 2+ distinct ages, ``LinearRegression`` estimates the child's recent
   growth velocity (cm/year) from those points.
3. The velocity is clamped to a broad, documented guardrail of 3–8 cm/year to
   avoid unrealistic extrapolation from very few noisy points. With fewer than
   two points, a 5.5 cm/year reference velocity is used and clearly flagged.
4. The forecast anchors on the latest recorded height and adds
   velocity × 0.25 year (3 months) and velocity × 0.5 year (6 months).

These are experimental, illustrative estimates — not medical advice, not a
diagnosis, and not a claim of clinical accuracy.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

import numpy as np
from sklearn.linear_model import LinearRegression

import config
import database
from modules.errors import NotFoundError, ValidationError

DISCLAIMER = (
    "Experimental estimate only — not medical advice. Children grow at different "
    "rates; real growth depends on nutrition, sleep, genetics and health. Consult "
    "a paediatrician for health or growth concerns."
)


def size_for_height(height_cm: float) -> dict:
    """Map a height to an illustrative clothing size band from config.SIZE_CHART."""
    height = float(height_cm)
    for band in config.SIZE_CHART:
        if band["height_min"] <= height < band["height_max"]:
            return {"code": band["code"], "range": f"{band['height_min']}–{band['height_max']} cm"}
    if height < config.SIZE_CHART[0]["height_min"]:
        band = config.SIZE_CHART[0]
        return {"code": band["code"], "range": f"{band['height_min']}–{band['height_max']} cm"}
    band = config.SIZE_CHART[-1]
    return {"code": band["code"], "range": f"{band['height_min']}–{band['height_max']} cm"}


def _add_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _validate_measurement(age_years: Any, height_cm: Any, recorded_at: Any) -> tuple[float, float, str]:
    try:
        age = float(age_years)
        height = float(height_cm)
    except (TypeError, ValueError):
        raise ValidationError("Age and height must be numbers.") from None
    if not np.isfinite(age) or not (1.0 <= age <= 16.0):
        raise ValidationError("Age must be between 1 and 16 years for this demo tracker.")
    if not np.isfinite(height) or not (50.0 <= height <= 200.0):
        raise ValidationError("Height must be between 50 and 200 cm.")
    if recorded_at is None or recorded_at == "":
        date_str = date.today().isoformat()
    elif isinstance(recorded_at, (date, datetime)):
        date_str = recorded_at.date().isoformat() if isinstance(recorded_at, datetime) else recorded_at.isoformat()
    else:
        try:
            date_str = datetime.strptime(str(recorded_at)[:10], "%Y-%m-%d").date().isoformat()
        except ValueError:
            raise ValidationError("Recorded date must be in YYYY-MM-DD format.") from None
    return round(age, 2), round(height, 1), date_str


def get_growth_records(child_id: int, db_path: Optional[str | Path] = None) -> list[dict]:
    with database.connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, child_id, age_years, height_cm, recorded_at FROM growth_records WHERE child_id = ? ORDER BY age_years ASC",
            (child_id,),
        ).fetchall()
    records = []
    for row in rows:
        item = dict(row)
        item["size_label"] = size_for_height(item["height_cm"])["code"]
        records.append(item)
    return records


def add_growth_record(
    user_id: int,
    age_years: Any,
    height_cm: Any,
    recorded_at: Any = None,
    db_path: Optional[str | Path] = None,
) -> int:
    """Add (or update same-age) measurement and keep the child profile in sync."""
    age, height, date_str = _validate_measurement(age_years, height_cm, recorded_at)
    now = database.now_iso()
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            child = conn.execute("SELECT * FROM children WHERE user_id = ?", (user_id,)).fetchone()
            if child is None:
                raise NotFoundError("No child profile found for this account.")
            child_id = int(child["id"])
            existing = conn.execute(
                "SELECT id FROM growth_records WHERE child_id = ? AND age_years = ?", (child_id, age)
            ).fetchone()
            if existing:
                record_id = int(existing["id"])
                conn.execute(
                    "UPDATE growth_records SET height_cm = ?, recorded_at = ? WHERE id = ?",
                    (height, date_str, record_id),
                )
                action = "growth_measurement_updated"
            else:
                cur = conn.execute(
                    "INSERT INTO growth_records (child_id, age_years, height_cm, recorded_at) VALUES (?, ?, ?, ?)",
                    (child_id, age, height, date_str),
                )
                record_id = int(cur.lastrowid)
                action = "growth_measurement_added"

            latest = conn.execute(
                "SELECT age_years, height_cm FROM growth_records WHERE child_id = ? ORDER BY age_years DESC LIMIT 1",
                (child_id,),
            ).fetchone()
            # Only the newest measurement updates the active fit profile.
            if latest and float(latest["age_years"]) >= float(child["age_years"]) - 0.01:
                conn.execute(
                    "UPDATE children SET age_years = ?, height_cm = ?, updated_at = ? WHERE id = ?",
                    (float(latest["age_years"]), float(latest["height_cm"]), now, child_id),
                )
            conn.execute(
                "INSERT INTO activities (user_id, action, entity_type, entity_id, detail, created_at) VALUES (?, ?, 'growth_record', ?, ?, ?)",
                (user_id, action, record_id, f"Recorded {height:g} cm at age {age:g}", now),
            )
    return record_id


def delete_growth_record(user_id: int, record_id: int, db_path: Optional[str | Path] = None) -> None:
    with database.connection(db_path) as conn:
        with database.transaction(conn):
            row = conn.execute(
                "SELECT g.id, g.child_id, c.user_id FROM growth_records g JOIN children c ON c.id = g.child_id "
                "WHERE g.id = ? AND c.user_id = ?",
                (record_id, user_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("Growth record not found for this account.")
            conn.execute("DELETE FROM growth_records WHERE id = ?", (record_id,))
            # Keep the active fit profile in sync with the newest remaining
            # measurement so the Growth Tracker chart and Child Profile agree.
            latest = conn.execute(
                "SELECT age_years, height_cm FROM growth_records WHERE child_id = ? ORDER BY age_years DESC LIMIT 1",
                (row["child_id"],),
            ).fetchone()
            if latest:
                conn.execute(
                    "UPDATE children SET age_years = ?, height_cm = ?, updated_at = ? WHERE id = ?",
                    (float(latest["age_years"]), float(latest["height_cm"]), database.now_iso(), row["child_id"]),
                )


def predict_growth(child_id: int, db_path: Optional[str | Path] = None, as_of: Optional[date] = None) -> dict:
    """Fit LinearRegression on recorded measurements and forecast 3 / 6 months ahead."""
    as_of = as_of or date.today()
    with database.connection(db_path) as conn:
        child_row = conn.execute("SELECT * FROM children WHERE id = ?", (child_id,)).fetchone()
        if child_row is None:
            raise NotFoundError("Child profile not found.")
        child = dict(child_row)
        rows = conn.execute(
            "SELECT age_years, height_cm, recorded_at FROM growth_records WHERE child_id = ? ORDER BY age_years ASC",
            (child_id,),
        ).fetchall()

    records = [dict(r) for r in rows]

    # Fall back to the profile's current measurement when no log exists yet.
    if not records:
        points = [(float(child["age_years"]), float(child["height_cm"]))]
        records = [{"age_years": float(child["age_years"]), "height_cm": float(child["height_cm"]),
                    "recorded_at": (as_of.isoformat()), "from_profile": True}]
    else:
        points = [(float(r["age_years"]), float(r["height_cm"])) for r in records]

    method = "reference_fallback"
    slope_raw: Optional[float] = None
    slope_used = float(config.GROWTH_FALLBACK_SLOPE_CM_PER_YEAR)
    slope_clamped = False
    records_used = len({p[0] for p in points})

    if records_used >= 2:
        x = np.array([p[0] for p in points], dtype=float).reshape(-1, 1)
        y = np.array([p[1] for p in points], dtype=float)
        model = LinearRegression()
        model.fit(x, y)
        slope_raw = float(model.coef_[0])
        bounded = float(np.clip(slope_raw, config.GROWTH_MIN_SLOPE_CM_PER_YEAR, config.GROWTH_MAX_SLOPE_CM_PER_YEAR))
        slope_clamped = not np.isclose(bounded, slope_raw)
        slope_used = bounded
        method = "linear_regression"

    # Anchor on the latest recorded age (not the profile) for a stable forecast.
    anchor_age, anchor_height = max(points, key=lambda p: p[0])

    predictions = []
    for label, months, key in (("In 3 months", 3, "three_months"), ("In 6 months", 6, "six_months")):
        years = months / 12.0
        pred_height = anchor_height + slope_used * years
        size = size_for_height(pred_height)
        predictions.append({
            "key": key,
            "label": label,
            "months": months,
            "age_years": round(anchor_age + years, 2),
            "height_cm": round(pred_height, 1),
            "delta_cm": round(pred_height - anchor_height, 1),
            "date": _add_months(as_of, months).isoformat(),
            "size_code": size["code"],
            "size_range": size["range"],
        })

    current_size = size_for_height(anchor_height)
    three_size = predictions[0]["size_code"]
    six_size = predictions[1]["size_code"]
    if current_size["code"] == six_size:
        size_range_text = f"{current_size['code']} (likely to stay in this band for ~6 months)"
    else:
        size_range_text = f"{current_size['code']} → {six_size}"

    # Trend line for the chart: guardrailed velocity anchored to the latest point.
    min_age = min(p[0] for p in points)
    max_age = max(anchor_age + 0.6, max(p[0] for p in points) + 0.15)
    trend = []
    age = min_age
    while age <= max_age + 1e-9:
        trend.append({"age_years": round(age, 2), "height_cm": round(anchor_height + slope_used * (age - anchor_age), 1)})
        age += 0.1

    enriched_records = []
    for r in records:
        item = dict(r)
        item["size_code"] = size_for_height(item["height_cm"])["code"]
        enriched_records.append(item)

    return {
        "child_id": int(child["id"]),
        "child_name": child["name"],
        "current_age_years": float(child["age_years"]),
        "current_height_cm": float(anchor_height),
        "current_size": current_size,
        "records": enriched_records,
        "records_used": records_used,
        "method": method,
        "slope_raw_cm_per_year": None if slope_raw is None else round(slope_raw, 2),
        "slope_used_cm_per_year": round(slope_used, 2),
        "slope_was_clamped": slope_clamped,
        "guardrails_cm_per_year": [config.GROWTH_MIN_SLOPE_CM_PER_YEAR, config.GROWTH_MAX_SLOPE_CM_PER_YEAR],
        "anchor_age_years": anchor_age,
        "anchor_height_cm": anchor_height,
        "predictions": predictions,
        "three_month": predictions[0],
        "six_month": predictions[1],
        "size_range_text": size_range_text,
        "trend": trend,
        "as_of": as_of.isoformat(),
        "disclaimer": DISCLAIMER,
        "method_note": (
            "LinearRegression estimated a growth velocity of "
            f"{slope_raw:.1f} cm/year from {records_used} logged ages; the forecast uses "
            f"{slope_used:.1f} cm/year after applying the 3–8 cm/year guardrail."
            if method == "linear_regression" and slope_raw is not None else
            f"Fewer than two distinct ages were logged, so the forecast uses the documented "
            f"{config.GROWTH_FALLBACK_SLOPE_CM_PER_YEAR:g} cm/year reference velocity instead of regression."
        ),
    }
