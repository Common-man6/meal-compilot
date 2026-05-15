# -*- coding: utf-8 -*-
import os

import pytest
from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import normalize_cuisine_name
from services.intent_parser import parse_meal_intent


os.environ.setdefault("LLM_MODE", "rule_only")
client = TestClient(app)


def _hard_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}


def _strong_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["strongPreferences"]}


def test_low_friction_direct_decision_language():
    intent = parse_meal_intent("帮我直接定，不想翻评论了，别踩雷。", [])

    assert intent["decisionBurden"] == "low_friction"
    assert intent["riskTolerance"] == "low"
    assert "consistency" in intent["priorityAspects"]
    assert "inconsistent" in intent["avoidRisks"]
    assert intent["needsPlanB"] is True
    assert "stable_output" in _strong_types(intent)


def test_fuzzy_budget_is_price_sensitive_without_fake_budget_max():
    intent = parse_meal_intent("预算有限，别太贵，但别太差。", [])

    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"value_first", "flexible"}
    assert intent["priceSensitivity"] in {"high", "medium"}
    assert "value" in intent["priorityAspects"]
    assert "budget_strict" not in _hard_types(intent)
    assert "price_sensitive" in intent["explicitConstraints"]


def test_subway_convenient_is_transport_preference_not_distance_minutes():
    intent = parse_meal_intent("想吃湘菜，地铁方便一点。", [])
    transport = intent.get("transportPreference") or {}

    assert normalize_cuisine_name("湘菜") in intent["cuisinePreference"]
    assert transport.get("transportConvenient") is True
    assert transport.get("nearSubway") is True
    assert intent["distanceToleranceMinutes"] is None
    assert any("交通便利" in warning or "交通" in warning for warning in intent["semanticWarnings"])
    assert "transport_convenient" in _strong_types(intent)


def test_walking_distance_regression_still_sets_minutes():
    intent = parse_meal_intent("想吃湘菜，走路10分钟以内。", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 10
    assert "distance_limit" in _hard_types(intent)


def test_no_beef_lamb_light_diet_constraint():
    response = client.post(
        "/api/decide",
        json={"userInput": "朋友不吃牛羊肉，想吃点清淡的。", "selectedTags": []},
    )

    assert response.status_code == 200
    data = response.json()
    intent = data["mealIntent"]
    assert "no_beef_lamb" in intent["dietConstraints"]
    assert "diet_no_beef_lamb" in _hard_types(intent)

    recommended = data["dishAdvice"].get("recommendedDishes", [])
    names = [dish.get("dishName") or dish.get("name", "") for dish in recommended]
    has_obvious_conflict = any("牛" in name or "羊" in name for name in names)
    assert not has_obvious_conflict or data["dishAdvice"].get("dietWarnings")


def test_no_raw_cold_prefers_warm_safe_food():
    intent = parse_meal_intent("不能吃生冷，想吃热乎一点的。", [])

    assert "no_raw_cold" in intent["dietConstraints"]
    assert "diet_no_raw_cold" in _hard_types(intent)


@pytest.mark.parametrize(
    "change_input, expected_scene",
    [
        ("改成约会场景。", "date"),
        ("这次是商务请客。", "business"),
        ("带父母吃。", "family"),
        ("变成朋友聚餐。", "friends"),
        ("我一个人吃。", "solo"),
    ],
)
def test_replan_scene_replacement_variants(change_input, expected_scene):
    base_input = "随便吃点。"
    base = client.post("/api/decide", json={"userInput": base_input, "selectedTags": []}).json()

    response = client.post(
        "/api/replan",
        json={
            "baseUserInput": base_input,
            "selectedTags": [],
            "decisionStyle": "balanced",
            "changeInput": change_input,
            "baseMealIntent": base["mealIntent"],
            "baseDecisionResult": base,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert any(
        op.get("op") == "replace_value"
        and op.get("field") == "scene"
        and op.get("value") == expected_scene
        for op in data["intentDelta"]["operations"]
    )
    assert data["mergedMealIntent"]["scene"] == expected_scene
    assert any("场景" in item for item in data["replanSummary"].get("whyChanged", []))


def test_budget_limited_but_high_end_generates_warning_without_fake_budget():
    intent = parse_meal_intent("预算有限，但要特别高端。", [])

    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] == "value_first"
    assert intent["semanticWarnings"]
    assert any("预算" in warning and "高端" in warning for warning in intent["semanticWarnings"])
