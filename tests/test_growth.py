"""Tests for growth tracking and the experimental LinearRegression forecast."""
from __future__ import annotations

from datetime import date

import pytest

import config
from conftest import fetch_one
from modules import authentication, growth_prediction
from modules.errors import NotFoundError, ValidationError


def _new_child(db_path, email="growth.parent@example.com", age=6, height=116):
    uid = authentication.register_parent(
        "Growth Parent", email, "StrongPass1", "StrongPass1", "Kondapur", "Mira",
        age, height, 57, 54, 18.0, db_path=db_path,
    )
    child = authentication.get_child_profile(uid, db_path=db_path)
    return uid, int(child["id"])


@pytest.mark.parametrize(
    "height,code",
    [
        (60, "3-4Y"), (89.9, "3-4Y"), (90, "3-4Y"), (99.9, "3-4Y"),
        (100, "4-5Y"), (108, "5-6Y"), (116, "6-7Y"), (118, "6-7Y"),
        (123.9, "6-7Y"), (124, "7-8Y"), (130, "8-9Y"), (142, "10-11Y"),
        (148, "11-12Y"), (155, "11-12Y"), (200, "11-12Y"),
    ],
)
def test_size_for_height_uses_illustrative_chart(height, code):
    result = growth_prediction.size_for_height(height)
    assert result["code"] == code
    assert "cm" in result["range"]


def test_seeded_child_gets_reasonable_first_forecast(db_path):
    priya = authentication.get_user_by_email(config.DEMO_MAIN_EMAIL, db_path=db_path)
    child = authentication.get_child_profile(priya["id"], db_path=db_path)
    prediction = growth_prediction.predict_growth(child["id"], db_path=db_path, as_of=date(2026, 12, 29))

    assert prediction["method"] == "linear_regression"
    assert prediction["records_used"] == 6
    assert prediction["slope_raw_cm_per_year"] is not None
    low, high = config.GROWTH_MIN_SLOPE_CM_PER_YEAR, config.GROWTH_MAX_SLOPE_CM_PER_YEAR
    assert low <= prediction["slope_used_cm_per_year"] <= high
    assert prediction["anchor_height_cm"] == 118.0 and prediction["anchor_age_years"] == 6.0
    assert prediction["current_size"]["code"] == "6-7Y"
    assert prediction["as_of"] == "2026-12-29"

    three, six = prediction["three_month"], prediction["six_month"]
    assert three["key"] == "three_months" and six["key"] == "six_months"
    assert three["date"] == "2027-03-29" and six["date"] == "2027-06-29"
    assert three["height_cm"] == pytest.approx(118.0 + prediction["slope_used_cm_per_year"] * 0.25, abs=0.06)
    assert six["height_cm"] == pytest.approx(118.0 + prediction["slope_used_cm_per_year"] * 0.5, abs=0.06)
    assert six["delta_cm"] == pytest.approx(2 * three["delta_cm"], abs=0.11)
    assert three["height_cm"] < six["height_cm"]
    assert three["size_code"] == growth_prediction.size_for_height(three["height_cm"])["code"]
    assert six["size_code"] == growth_prediction.size_for_height(six["height_cm"])["code"]
    assert prediction["size_range_text"].startswith("6-7Y")
    assert len(prediction["trend"]) > 10
    assert prediction["trend"][0]["age_years"] == 3.2
    assert all(rec["size_code"] for rec in prediction["records"])
    assert "not medical advice" in prediction["disclaimer"].lower()
    assert "LinearRegression" in prediction["method_note"]


def test_forecast_dates_handle_month_end(db_path):
    priya = authentication.get_user_by_email(config.DEMO_MAIN_EMAIL, db_path=db_path)
    child = authentication.get_child_profile(priya["id"], db_path=db_path)
    prediction = growth_prediction.predict_growth(child["id"], db_path=db_path, as_of=date(2026, 1, 31))
    assert prediction["three_month"]["date"] == "2026-04-30"
    assert prediction["six_month"]["date"] == "2026-07-31"
    prediction2 = growth_prediction.predict_growth(child["id"], db_path=db_path, as_of=date(2024, 2, 29))
    assert prediction2["three_month"]["date"] == "2024-05-29"
    assert prediction2["six_month"]["date"] == "2024-08-29"


def test_fewer_than_two_ages_uses_flagged_reference_fallback(db_path):
    uid, child_id = _new_child(db_path, age=5, height=110)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path, as_of=date(2026, 12, 29))

    assert prediction["method"] == "reference_fallback"
    assert prediction["records_used"] == 1
    assert prediction["slope_raw_cm_per_year"] is None
    assert prediction["slope_used_cm_per_year"] == config.GROWTH_FALLBACK_SLOPE_CM_PER_YEAR
    assert prediction["slope_was_clamped"] is False
    assert prediction["three_month"]["height_cm"] == 111.4
    assert prediction["six_month"]["height_cm"] == 112.8
    assert prediction["three_month"]["delta_cm"] == 1.4
    assert prediction["six_month"]["delta_cm"] == 2.8
    assert prediction["current_size"]["code"] == "5-6Y"
    assert "reference velocity" in prediction["method_note"]
    assert prediction["records"][0]["from_profile"] is True


def test_single_logged_record_still_uses_fallback_not_regression(db_path):
    uid, child_id = _new_child(db_path)
    growth_prediction.add_growth_record(uid, 6.0, 120.0, "2026-06-01", db_path=db_path)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path)
    assert prediction["method"] == "reference_fallback"
    assert prediction["records_used"] == 1
    assert prediction["anchor_height_cm"] == 120.0
    assert prediction["trend"]  # trend line still available


def test_high_raw_slope_is_clamped_to_upper_guardrail(db_path):
    uid, child_id = _new_child(db_path, age=5, height=100)
    growth_prediction.add_growth_record(uid, 5.0, 100.0, "2025-12-29", db_path=db_path)
    growth_prediction.add_growth_record(uid, 6.0, 130.0, "2026-12-29", db_path=db_path)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path, as_of=date(2026, 12, 29))

    assert prediction["method"] == "linear_regression"
    assert prediction["slope_raw_cm_per_year"] == 30.0
    assert prediction["slope_used_cm_per_year"] == config.GROWTH_MAX_SLOPE_CM_PER_YEAR == 8.0
    assert prediction["slope_was_clamped"] is True
    assert prediction["three_month"]["height_cm"] == 132.0   # +8 * 0.25
    assert prediction["six_month"]["height_cm"] == 134.0     # +8 * 0.5
    assert "guardrail" in prediction["method_note"]


def test_flat_or_negative_raw_slope_is_clamped_to_lower_guardrail(db_path):
    uid, child_id = _new_child(db_path, age=5, height=125)
    growth_prediction.add_growth_record(uid, 5.0, 125.0, "2025-12-29", db_path=db_path)
    growth_prediction.add_growth_record(uid, 6.0, 122.0, "2026-12-29", db_path=db_path)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path, as_of=date(2026, 12, 29))

    assert prediction["slope_raw_cm_per_year"] == -3.0
    assert prediction["slope_used_cm_per_year"] == config.GROWTH_MIN_SLOPE_CM_PER_YEAR == 3.0
    assert prediction["slope_was_clamped"] is True
    assert prediction["three_month"]["height_cm"] == pytest.approx(122.75, abs=0.1)
    assert prediction["six_month"]["height_cm"] == pytest.approx(123.5, abs=0.1)


def test_regression_anchor_is_latest_point_not_average(db_path):
    uid, child_id = _new_child(db_path, age=5, height=105)
    growth_prediction.add_growth_record(uid, 5.0, 105.0, "2025-12-29", db_path=db_path)
    growth_prediction.add_growth_record(uid, 6.0, 113.0, "2026-12-29", db_path=db_path)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path, as_of=date(2026, 12, 29))
    assert prediction["slope_raw_cm_per_year"] == 8.0
    assert prediction["slope_was_clamped"] is False
    assert prediction["anchor_age_years"] == 6.0
    assert prediction["anchor_height_cm"] == 113.0
    assert prediction["three_month"]["height_cm"] == 115.0
    assert prediction["six_month"]["height_cm"] == 117.0
    # Even though the fit line would pass through 109 cm at age 6, the forecast anchors on the latest real height.
    assert prediction["current_height_cm"] == 113.0


def test_add_upsert_syncs_profile_only_for_newest_age(db_path):
    uid, child_id = _new_child(db_path, age=6, height=116)

    first_id = growth_prediction.add_growth_record(uid, 6.0, 118.0, "2026-06-01", db_path=db_path)
    again_id = growth_prediction.add_growth_record(uid, 6.0, 119.0, "2026-07-01", db_path=db_path)
    assert again_id == first_id
    records = growth_prediction.get_growth_records(child_id, db_path=db_path)
    assert len(records) == 1 and records[0]["height_cm"] == 119.0 and records[0]["recorded_at"] == "2026-07-01"
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert (child["age_years"], child["height_cm"]) == (6.0, 119.0)

    # A historical (older) point is stored but does not overwrite the active profile.
    growth_prediction.add_growth_record(uid, 5.5, 115.0, "2026-01-01", db_path=db_path)
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert (child["age_years"], child["height_cm"]) == (6.0, 119.0)
    assert [r["age_years"] for r in growth_prediction.get_growth_records(child_id, db_path=db_path)] == [5.5, 6.0]

    # A newer measurement advances the profile and forecast anchor.
    growth_prediction.add_growth_record(uid, 6.5, 122.0, "2026-12-01", db_path=db_path)
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert (child["age_years"], child["height_cm"]) == (6.5, 122.0)
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path)
    assert prediction["records_used"] == 3 and prediction["anchor_height_cm"] == 122.0


def test_delete_record_enforces_ownership_and_resyncs_profile(db_path):
    uid, child_id = _new_child(db_path, age=6, height=118)
    earlier_id = growth_prediction.add_growth_record(uid, 6.0, 118.0, "2026-01-01", db_path=db_path)
    newer_id = growth_prediction.add_growth_record(uid, 6.5, 122.0, "2026-06-01", db_path=db_path)
    assert (authentication.get_child_profile(uid, db_path=db_path)["height_cm"]) == 122.0

    other_uid, _ = _new_child(db_path, email="other.growth@example.com")
    with pytest.raises(NotFoundError):
        growth_prediction.delete_growth_record(other_uid, newer_id, db_path=db_path)
    assert len(growth_prediction.get_growth_records(child_id, db_path=db_path)) == 2

    growth_prediction.delete_growth_record(uid, newer_id, db_path=db_path)
    remaining = growth_prediction.get_growth_records(child_id, db_path=db_path)
    assert [r["id"] for r in remaining] == [earlier_id]
    child = authentication.get_child_profile(uid, db_path=db_path)
    assert (child["age_years"], child["height_cm"]) == (6.0, 118.0)

    # Deleting the last remaining record keeps the profile but falls back to a profile-only forecast.
    growth_prediction.delete_growth_record(uid, earlier_id, db_path=db_path)
    assert growth_prediction.get_growth_records(child_id, db_path=db_path) == []
    prediction = growth_prediction.predict_growth(child_id, db_path=db_path)
    assert prediction["method"] == "reference_fallback"
    assert prediction["records"][0]["from_profile"] is True
    assert prediction["current_height_cm"] == 118.0
    with pytest.raises(NotFoundError):
        growth_prediction.delete_growth_record(uid, earlier_id, db_path=db_path)


@pytest.mark.parametrize(
    "age,height",
    [(0.5, 110), (16.5, 150), (6, 49.9), (6, 201), ("abc", 110), (6, None), (float("nan"), 110)],
)
def test_measurement_validation(db_path, age, height):
    uid, _ = _new_child(db_path)
    with pytest.raises(ValidationError):
        growth_prediction.add_growth_record(uid, age, height, db_path=db_path)


def test_measurement_date_validation_and_no_child(db_path):
    uid, _ = _new_child(db_path)
    with pytest.raises(ValidationError):
        growth_prediction.add_growth_record(uid, 6.0, 118.0, "29-12-2026", db_path=db_path)
    lonely = authentication.register_parent(
        "No Child", "nochild@example.com", "StrongPass1", "StrongPass1", "Kondapur",
        "Placeholder", 6, 116, None, None, None, db_path=db_path,
    )
    # Registration creates one child; remove it to simulate a parent without a child profile.
    with __import__("database").connection(db_path) as conn:
        conn.execute("DELETE FROM children WHERE user_id = ?", (lonely,))
    with pytest.raises(NotFoundError):
        growth_prediction.add_growth_record(lonely, 6.0, 118.0, db_path=db_path)
    with pytest.raises(NotFoundError):
        growth_prediction.predict_growth(999_999, db_path=db_path)
    assert fetch_one("SELECT COUNT(*) AS n FROM growth_records WHERE child_id = 999999", db_path=db_path)["n"] == 0
