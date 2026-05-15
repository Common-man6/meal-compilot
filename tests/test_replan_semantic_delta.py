# -*- coding: utf-8 -*-
import json
import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan_module
from app import app
from services.replan import decide_from_meal_intent, replan_decide


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


BASE_INTENT = {
    "scene": "friends",
    "budgetMax": 100,
    "partySize": 3,
    "cuisinePreference": [],
    "dietConstraints": ["no_spicy"],
    "priorityAspects": ["photo", "environment"],
    "toleratedWeaknesses": [],
    "avoidRisks": ["long_queue"],
    "waitToleranceMinutes": 15,
    "distanceToleranceMinutes": 25,
    "photoNeed": "important",
    "riskTolerance": "medium",
    "needsDishAdvice": True,
    "needsPlanB": True,
    "needsPackageAdvice": False,
    "wantsLocal": False,
    "locationPreference": None,
    "distanceConcerned": False,
    "conflictPoints": ["同行有人不吃辣"],
}


def _base_result(intent=None):
    return decide_from_meal_intent(intent or BASE_INTENT, RESTAURANTS, "balanced")


def _pick_id(result):
    return (
        (result.get("finalDecision") or {}).get("pick", {}).get("restaurantId")
        or (result.get("topRecommendation") or {}).get("restaurantId")
    )


def _op_exists(result, op, field, value=None):
    for item in result.get("operations", []):
        if item.get("op") == op and item.get("field") == field:
            if value is None or item.get("value") == value:
                return True
    return False


def test_llm_first_relaxes_no_spicy(monkeypatch):
    async def fake_llm(base_meal_intent, base_decision_result, change_input):
        return {
            "replanType": "constraint_update",
            "confidence": 0.91,
            "operations": [
                {
                    "op": "remove_constraint",
                    "field": "dietConstraints",
                    "value": "no_spicy",
                    "oldValue": "no_spicy",
                    "reason": "用户表示现在可以吃辣，放宽上一轮不吃辣约束",
                }
            ],
            "affectedTarget": {
                "targetType": "user_preferences",
                "restaurantId": None,
                "restaurantName": None,
                "reason": "影响饮食约束",
            },
            "explanation": "用户放宽了不吃辣约束，应重新评估可选餐厅和菜品。",
        }

    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: True)
    monkeypatch.setattr(replan_module, "parse_replan_delta_with_llm", fake_llm)

    result = replan_decide("", [], "balanced", "可以吃辣了", BASE_INTENT, RESTAURANTS, _base_result())

    assert result["llmUsed"] is True
    assert "replan_delta_parsing" in result["llmUsedFor"]
    assert _op_exists(result, "remove_constraint", "dietConstraints", "no_spicy")
    assert "no_spicy" not in result["mergedMealIntent"]["dietConstraints"]
    assert "spicy" not in result["mergedMealIntent"]["priorityAspects"]
    assert result["decisionResult"]["finalDecision"]


def test_rule_fallback_relaxes_no_spicy_can_eat_spicy_now():
    result = replan_decide("", [], "balanced", "可以吃辣了", BASE_INTENT, RESTAURANTS, _base_result())

    assert _op_exists(result, "remove_constraint", "dietConstraints", "no_spicy")
    assert "no_spicy" not in result["mergedMealIntent"]["dietConstraints"]
    assert not any("不吃辣" in str(x) for x in result["mergedMealIntent"]["conflictPoints"])
    assert "spicy" not in result["mergedMealIntent"]["priorityAspects"]
    assert result["decisionResult"]["topRecommendation"]


def test_rule_fallback_relaxes_no_spicy_person_left():
    result = replan_decide("", [], "balanced", "那个不吃辣的人不来了", BASE_INTENT, RESTAURANTS, _base_result())

    assert _op_exists(result, "remove_constraint", "dietConstraints", "no_spicy")
    assert "no_spicy" not in result["mergedMealIntent"]["dietConstraints"]
    assert "spicy" not in result["mergedMealIntent"]["priorityAspects"]


def test_photo_removed_taste_added():
    result = replan_decide("", [], "balanced", "不考虑拍照了，只看味道", BASE_INTENT, RESTAURANTS, _base_result())

    assert _op_exists(result, "remove_preference", "priorityAspects", "photo")
    assert _op_exists(result, "add_preference", "priorityAspects", "taste")
    assert "photo" not in result["mergedMealIntent"]["priorityAspects"]
    assert "taste" in result["mergedMealIntent"]["priorityAspects"]
    assert result["mergedMealIntent"]["photoNeed"] == "none"


def test_budget_increase_replaces_value():
    result = replan_decide("", [], "balanced", "预算可以提高到200", BASE_INTENT, RESTAURANTS, _base_result())

    assert _op_exists(result, "replace_value", "budgetMax", 200)
    assert result["mergedMealIntent"]["budgetMax"] == 200
    assert result["affectedTarget"]["targetType"] == "user_preferences"


def test_wait_tolerance_increases():
    result = replan_decide("", [], "balanced", "可以多等一会儿", BASE_INTENT, RESTAURANTS, _base_result())

    assert _op_exists(result, "increase_tolerance", "waitToleranceMinutes")
    assert result["mergedMealIntent"]["waitToleranceMinutes"] > BASE_INTENT["waitToleranceMinutes"]
    assert result["affectedTarget"]["targetType"] == "user_preferences"


def test_current_primary_wait_too_long_excludes_primary():
    base = _base_result()
    before_id = _pick_id(base)
    result = replan_decide("", [], "balanced", "排队要五十分钟", BASE_INTENT, RESTAURANTS, base)

    assert result["affectedTarget"]["targetType"] == "current_primary"
    assert any(op["op"] in {"penalize_restaurant", "exclude_restaurant"} for op in result["operations"])
    assert before_id in result["temporaryAdjustments"]["excludeRestaurantIds"]
    assert _pick_id(result["decisionResult"]) != before_id


def test_plan_b_failed_excludes_plan_b():
    base = _base_result()
    plan_b_id = ((base.get("planB") or {}).get("restaurant") or {}).get("id")
    result = replan_decide("", [], "balanced", "Plan B也满了", BASE_INTENT, RESTAURANTS, base)

    assert result["affectedTarget"]["targetType"] == "plan_b"
    assert any(op["op"] in {"mark_unavailable", "exclude_restaurant", "penalize_restaurant"} for op in result["operations"])
    if plan_b_id:
        assert plan_b_id in result["temporaryAdjustments"]["excludeRestaurantIds"]
        assert _pick_id(result["decisionResult"]) != plan_b_id


def test_specific_restaurant_failed_by_name():
    base = _base_result()
    base["decisionRoute"] = {
        "primary": {"restaurantId": "r01", "restaurantName": "当前首选", "reason": "demo"},
        "fallbacks": [
            {"level": "B", "restaurant": {"id": "r02", "name": "Plan B店"}},
            {"level": "C", "restaurant": {"id": "r03", "name": "星河酒馆"}},
        ],
    }
    base["decisionRanking"] = [
        {"restaurant": {"id": "r01", "name": "当前首选"}, "rank": 1},
        {"restaurant": {"id": "r02", "name": "Plan B店"}, "rank": 2},
        {"restaurant": {"id": "r03", "name": "星河酒馆"}, "rank": 3},
    ]

    result = replan_decide("", [], "balanced", "星河酒馆也满了", BASE_INTENT, RESTAURANTS, base)

    assert result["affectedTarget"]["targetType"] == "specific_restaurant"
    assert result["affectedTarget"]["restaurantName"] == "星河酒馆"
    assert "r03" in result["temporaryAdjustments"]["excludeRestaurantIds"]
    assert _pick_id(result["decisionResult"]) != "r03"


def test_unknown_keeps_original_decision():
    base = _base_result()
    result = replan_decide("", [], "balanced", "嗯再看看", BASE_INTENT, RESTAURANTS, base)

    assert result["replanType"] == "unknown"
    assert result["operations"] == []
    assert result["decisionResult"]
    assert _pick_id(result["decisionResult"]) == _pick_id(base)


def test_decide_contract_unchanged():
    client = TestClient(app)
    response = client.post("/api/decide", json={"userInput": "约会，不想排队", "selectedTags": []})
    assert response.status_code == 200
    payload = response.json()
    required = [
        "mealIntent",
        "weightProfile",
        "platformRanking",
        "decisionRanking",
        "topRecommendation",
        "downgradedHighScoreShops",
        "whyRankingChanged",
        "dishAdvice",
        "planB",
        "decisionReview",
        "explanation",
        "llmExplanation",
        "llmUsed",
        "aiMode",
        "llmUsedFor",
        "llmWarnings",
        "timing",
        "agentTrace",
        "downgradeSuggestions",
        "dataDisclaimer",
    ]
    assert not [field for field in required if field not in payload]
