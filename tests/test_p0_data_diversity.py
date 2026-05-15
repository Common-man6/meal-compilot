# -*- coding: utf-8 -*-
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from scripts.check_data_quality import analyze, is_bad_dish_name


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "restaurants.json")
VALID_WAIT_CAUSES = {
    "taste_demand",
    "influencer_hype",
    "limited_seats",
    "peak_hour",
    "service_slow",
    "unknown",
}


with open(DATA_PATH, "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def test_p0_restaurant_count_and_ids_stay_demo_sized():
    assert 200 <= len(RESTAURANTS) <= 260
    ids = [r["id"] for r in RESTAURANTS]
    assert len(ids) == len(set(ids))


def test_every_restaurant_has_valid_wait_profile():
    for restaurant in RESTAURANTS:
        wait_profile = restaurant.get("waitProfile")
        assert isinstance(wait_profile, dict), restaurant.get("id")
        assert wait_profile.get("waitCause") in VALID_WAIT_CAUSES
        assert wait_profile.get("queueRisk") in {"low", "medium", "high"}
        assert 0 <= wait_profile.get("estimatedWaitMinutes", -1) <= 180
        assert 0 <= wait_profile.get("offPeakWaitMinutes", -1) <= wait_profile.get("estimatedWaitMinutes", 0)
        assert isinstance(wait_profile.get("onlineQueueSupported"), bool)
        assert isinstance(wait_profile.get("reservationSupported"), bool)
        assert wait_profile.get("suggestedQueueLeadMinutes", 0) >= 0


def test_p0_archetype_targets_are_covered():
    metrics = analyze(RESTAURANTS)
    assert metrics["premium_tasty_count"] >= 12
    assert metrics["long_wait_taste_count"] >= 12
    assert metrics["high_price_low_wait_stable_count"] >= 15

    high_taste_demand = sum(
        1
        for r in RESTAURANTS
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") == "taste_demand"
    )
    high_hype = sum(
        1
        for r in RESTAURANTS
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") == "influencer_hype"
    )
    assert high_taste_demand >= 12
    assert high_hype >= 1


def test_multiple_cuisines_have_price_tier_gradient():
    cuisine_price_tier = analyze(RESTAURANTS)["cuisine_price_tier"]
    cuisines_with_budget_mid_premium = [
        cuisine
        for cuisine, tiers in cuisine_price_tier.items()
        if tiers.get("budget", 0) > 0 and tiers.get("mid", 0) > 0 and tiers.get("premium", 0) > 0
    ]
    assert len(cuisines_with_budget_mid_premium) >= 7


def test_p0_data_has_no_leakage_mojibake_or_bad_dish_names():
    metrics = analyze(RESTAURANTS)
    assert metrics["answer_fields"] == []
    assert metrics["bad_paths"] == []
    assert metrics["range_issues"] == []
    assert metrics["hardcoded_refs"] == []
    for restaurant in RESTAURANTS:
        dish_names = []
        for dish in restaurant.get("dishes", []):
            name = dish.get("dishName") or dish.get("name") or ""
            dish_names.append(name)
            assert not is_bad_dish_name(name), f"{restaurant.get('id')} bad dishName: {name}"
        assert len(dish_names) == len(set(dish_names))


def test_p0_api_regression_inputs_do_not_crash(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rule_only")
    from fastapi.testclient import TestClient
    from app import app

    inputs = [
        "一个人吃，多贵都没关系，好吃就行，不排队。",
        "周末想找一家特别好吃的店，贵点没关系，可以提前安排。",
        "现在就吃，好吃点，但不想排队。",
        "我只关心味道，不想去网红店。",
        "想吃川菜，多贵都行，好吃就行。",
    ]
    client = TestClient(app)
    top_ids = []
    top_prices = []
    for text in inputs:
        response = client.post("/api/decide", json={"userInput": text, "selectedTags": []})
        assert response.status_code == 200
        data = response.json()
        assert data.get("finalDecision")
        assert data.get("decisionRanking")
        assert data.get("dishAdvice")
        assert data.get("topRecommendation")
        top_ids.append(data["topRecommendation"].get("restaurantId"))
        top_restaurant = data["decisionRanking"][0].get("restaurant", {})
        top_prices.append(top_restaurant.get("avgPrice", 0))
        for group in ["recommendedDishes", "riskyDishes"]:
            for dish in data["dishAdvice"].get(group, []) or []:
                assert not is_bad_dish_name(dish.get("dishName") or dish.get("name") or "")

    assert len(set(top_ids)) >= 3
    assert max(Counter(top_ids).values()) <= 3
    assert max(top_prices) >= 120
