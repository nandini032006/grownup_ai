"""Tests for the explainable hybrid recommender and its hard filters."""
from __future__ import annotations

import numpy as np
import pytest

import config
from modules import authentication, credits, recommendations
from modules.errors import ValidationError


def test_weights_match_spec_and_sum_to_one():
    weights = config.RECOMMENDATION_WEIGHTS
    assert weights == {
        "measurement": 0.45,
        "category": 0.25,
        "condition": 0.15,
        "affordability": 0.15,
    }
    assert sum(weights.values()) == pytest.approx(1.0)


def test_scaler_is_fitted_on_documented_fixed_domains():
    scaler = recommendations._feature_scaler()
    expected_low = np.array([0.0, 0.0, 1.0, 0.0])
    expected_high = np.array([100.0, 100.0, 5.0, 100.0])
    assert np.allclose(scaler.data_min_, expected_low)
    assert np.allclose(scaler.data_max_, expected_high)
    transformed = scaler.transform(np.array([[100.0, 100.0, 5.0, 100.0], [0.0, 0.0, 1.0, 0.0]]))
    assert np.allclose(transformed, [[1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 0.0, 0.0]])


def test_category_encoder_cosine_similarity_is_one_hot_equality():
    sims = recommendations._category_similarity(["T-Shirt", "Shirt", "Footwear"], "T-Shirt")
    assert sims == pytest.approx([1.0, 0.0, 0.0])


def test_affordability_percent_edges():
    assert recommendations.affordability_percent(0, 0) == 100.0
    assert recommendations.affordability_percent(0, 100) == 100.0
    assert recommendations.affordability_percent(10, 0) == 0.0
    assert recommendations.affordability_percent(20, 10) == 0.0
    assert recommendations.affordability_percent(10, 10) == 50.0
    assert recommendations.affordability_percent(10, 20) == 75.0
    assert recommendations.affordability_percent(20, 100) == 90.0


def test_match_labels_are_ordered():
    assert recommendations.match_label(90) == "Excellent match"
    assert recommendations.match_label(70) == "Strong match"
    assert recommendations.match_label(60) == "Good match"
    assert recommendations.match_label(10) == "Possible match"


def test_recommendations_only_include_available_items_from_other_owners(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    results = recommendations.recommend_products(requester, top_n=None, db_path=db_path)
    assert results, "Seeded database should contain available items for Priya"
    for item in results:
        assert item["status"] == "Available"
        assert item["owner_id"] != requester
    # Exchanged / pending / rejected seed rows must not leak into recommendations.
    assert all(item["category"] in config.CATEGORIES for item in results)


def test_results_are_sorted_by_score_and_explainable(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    results = recommendations.recommend_products(requester, category="T-Shirt", top_n=None, db_path=db_path)
    assert results
    scores = [item["match_score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    for item in results:
        assert 0.0 <= item["match_score"] <= 100.0
        assert set(item["components"]) == {"measurement", "category", "condition", "affordability"}
        assert set(item["weighted_contributions"]) == set(item["components"])
        reconstructed = sum(
            item["weighted_contributions"][k] for k in item["weighted_contributions"]
        )
        assert reconstructed == pytest.approx(item["match_score"], abs=0.35)
        assert item["explanation"].startswith("Recommended because")
        assert item["fit_summary"]
        assert item["fit_basis"]
        assert item["balance"] == credits.get_credit_balance(requester, db_path=db_path)


def test_category_filter_exact_and_adjacent_weights(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    exact_only = recommendations.recommend_products(
        requester, category="T-Shirt", include_adjacent=False, top_n=None, db_path=db_path
    )
    with_adjacent = recommendations.recommend_products(
        requester, category="T-Shirt", include_adjacent=True, top_n=None, db_path=db_path
    )
    assert exact_only
    assert {item["category"] for item in exact_only} == {"T-Shirt"}
    assert {item["category"] for item in with_adjacent} <= {"T-Shirt", "Shirt"}
    assert {item["category"] for item in with_adjacent} == {"T-Shirt", "Shirt"}  # seeded Shirts exist
    for item in exact_only:
        assert item["components"]["category"] == 100.0
        assert item["weighted_contributions"]["category"] == pytest.approx(25.0)
        assert item["is_adjacent_category"] is False
        assert item["category_relation"] == "exact category"
        assert "close alternative" not in item["explanation"]
    adjacent = [item for item in with_adjacent if item["is_adjacent_category"]]
    assert adjacent
    for item in adjacent:
        assert item["category"] == "Shirt"
        assert item["components"]["category"] == 60.0
        assert item["weighted_contributions"]["category"] == pytest.approx(15.0)
        assert item["category_relation"] == "close alternative"
        assert "close alternative" in item["explanation"]
    assert all(item["category"] != "Footwear" for item in with_adjacent)


def test_incompatible_categories_are_never_returned(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    for category, allowed in {
        "Dress": {"Dress", "Ethnic Wear"},
        "Footwear": {"Footwear"},
        "Jacket": {"Jacket"},
        "Bottoms": {"Bottoms"},
    }.items():
        results = recommendations.recommend_products(
            requester, category=category, include_adjacent=True, top_n=None, db_path=db_path
        )
        assert results, f"Expected seeded inventory for {category}"
        assert {item["category"] for item in results} <= allowed


def test_clothing_umbrella_excludes_footwear(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    results = recommendations.recommend_products(
        requester, category="Clothing", top_n=None, db_path=db_path
    )
    assert results
    assert {item["category"] for item in results} <= set(config.CLOTHING_CATEGORIES)
    assert "Footwear" not in {item["category"] for item in results}
    assert all(item["components"]["category"] == 100.0 for item in results)
    assert all(item["category_relation"] == "broad match" for item in results)


def test_measurement_component_scores_exact_fit_and_mismatch(
    db_path, user_id, make_listing
):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    listing_id = make_listing(
        title="ZZTest Precise Fit Tee", category="T-Shirt", subcategory="Round Neck Tee",
        age_min=6, age_max=7, height_min=115, height_max=122,
        chest_min=57, chest_max=63, waist_min=54, waist_max=59,
        condition="Like New", size_label="6-7Y", credit_cost=999,  # ignored by server
    )
    fitting_child = {
        "name": "Testy", "age_years": 6.2, "height_cm": 118.0,
        "chest_cm": 59.0, "waist_cm": 56.0, "foot_length_cm": 18.5,
    }
    fit = recommendations.recommend_products(
        requester, query_text="zztest", child=fitting_child, top_n=None, db_path=db_path
    )
    assert [p["id"] for p in fit] == [listing_id]
    assert fit[0]["components"]["measurement"] == 100.0
    assert fit[0]["weighted_contributions"]["measurement"] == pytest.approx(45.0)
    assert fit[0]["fit_details"]["height"]["status"] == "fits"
    assert fit[0]["fit_details"]["chest"]["status"] == "fits"
    assert fit[0]["fit_details"]["waist"]["status"] == "fits"
    assert fit[0]["fit_basis"] == ["height", "chest", "waist"]

    much_bigger_child = {
        "name": "Biggie", "age_years": 11.0, "height_cm": 145.0,
        "chest_cm": 80.0, "waist_cm": 70.0, "foot_length_cm": 24.0,
    }
    mismatch = recommendations.recommend_products(
        requester, query_text="zztest", child=much_bigger_child, top_n=None, db_path=db_path
    )
    assert [p["id"] for p in mismatch] == [listing_id]
    assert mismatch[0]["components"]["measurement"] == 0.0
    assert mismatch[0]["fit_details"]["height"]["status"] == "small"
    assert mismatch[0]["weighted_contributions"]["measurement"] == 0.0


def test_child_without_body_measurements_falls_back_to_age(db_path, user_id, make_listing):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    make_listing(
        title="ZZTest Age Fallback Tee", category="T-Shirt", subcategory="Graphic Tee",
        age_min=6, age_max=7, height_min=116, height_max=124,
        chest_min=57, chest_max=64, waist_min=53, waist_max=60, size_label="6-7Y",
    )
    age_only_child = {"name": "Minimal", "age_years": 6.5, "height_cm": None, "chest_cm": None,
                      "waist_cm": None, "foot_length_cm": None}
    results = recommendations.recommend_products(
        requester, query_text="zztest", child=age_only_child, top_n=None, db_path=db_path
    )
    assert len(results) == 1
    assert results[0]["fit_basis"] == ["age"]
    assert results[0]["components"]["measurement"] == 100.0
    assert "age-based fallback" in results[0]["fit_summary"]


def test_footwear_uses_foot_length_primarily(db_path, user_id, make_listing):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    shoe_id = make_listing(
        title="ZZTest Runner Shoes", category="Footwear", subcategory="Sneakers",
        age_min=6, age_max=7, height_min=116, height_max=124,
        chest_min=None, chest_max=None, waist_min=None, waist_max=None,
        foot_min=17.5, foot_max=19.5, size_label="6-7Y",
    )
    child = {"name": "Testy", "age_years": 6.2, "height_cm": 118.0, "foot_length_cm": 18.5,
             "chest_cm": 59.0, "waist_cm": 56.0}
    results = recommendations.recommend_products(
        requester, query_text="zztest", category="Footwear", child=child, top_n=None, db_path=db_path
    )
    assert [p["id"] for p in results] == [shoe_id]
    assert results[0]["fit_basis"] == ["foot_length", "height"]
    assert results[0]["fit_details"]["foot_length"]["status"] == "fits"
    assert results[0]["components"]["measurement"] == 100.0


def test_affordability_and_budget_outputs(db_path, user_id, make_listing):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    balance = authentication.get_user(requester, db_path=db_path)["credit_balance"]
    make_listing(
        title="ZZTest Pricey Jacket", category="Jacket", subcategory="Denim Jacket",
        size_label="6-7Y", condition="New", preference="Exchange",
    )
    results = recommendations.recommend_products(
        requester, query_text="zztest pricey jacket", top_n=None, db_path=db_path
    )
    assert len(results) == 1
    item = results[0]
    assert item["credit_cost"] == config.CREDIT_VALUES["Jacket"]  # server price, not a client value
    assert item["balance"] == balance
    assert item["can_afford"] is (item["credit_cost"] <= balance)
    assert item["shortfall"] == max(0, item["credit_cost"] - balance)


def test_explicit_filters_are_enforced(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    results = recommendations.recommend_products(
        requester, category="Clothing", max_credits=10, location="Madhapur",
        size_label="6-7Y", min_condition="Like New", top_n=None, db_path=db_path,
    )
    for item in results:
        assert item["credit_cost"] <= 10
        assert item["location"].lower() == "madhapur"
        assert item["size_label"] == "6-7Y"
        assert item["condition"] in ("Like New", "New")


def test_limit_and_empty_text_search(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    assert len(recommendations.recommend_products(requester, top_n=3, db_path=db_path)) <= 3
    assert recommendations.recommend_products(requester, top_n=0, db_path=db_path) == []
    assert recommendations.recommend_products(
        requester, query_text="zzzz-no-such-item-9999", db_path=db_path
    ) == []


def test_query_text_requires_every_token(db_path, user_id, make_listing):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    make_listing(title="ZZAlpha Comet Hoodie", category="Jacket", subcategory="Fleece Hoodie")
    hits = recommendations.recommend_products(requester, query_text="zzalpha comet", db_path=db_path)
    assert [p["title"] for p in hits] == ["ZZAlpha Comet Hoodie"]
    assert recommendations.recommend_products(
        requester, query_text="zzalpha nonexistenttoken", db_path=db_path
    ) == []


def test_validation_errors(db_path, user_id):
    requester = user_id(config.DEMO_MAIN_EMAIL)
    with pytest.raises(ValidationError):
        recommendations.recommend_products(requester, category="Spacesuit", db_path=db_path)
    with pytest.raises(ValidationError):
        recommendations.recommend_products(requester, min_condition="Perfect", db_path=db_path)
    with pytest.raises(ValidationError):
        recommendations.recommend_products(requester, max_credits=-1, db_path=db_path)


def test_user_without_child_profile_is_rejected(db_path, user_id):
    admin = user_id(config.DEMO_ADMIN_EMAIL)
    with pytest.raises(ValidationError):
        recommendations.recommend_products(admin, db_path=db_path)
