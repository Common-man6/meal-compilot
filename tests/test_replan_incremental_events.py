# -*- coding: utf-8 -*-

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan_module
from services.replan import apply_operations_to_intent, replan_decide


BASE_FAMILY_INTENT = {
    "scene": "family",
    "sceneLabel": "家庭聚餐",
    "partySize": 2,
    "budgetMax": None,
    "budgetIntent": "unknown",
    "priceSensitivity": "medium",
    "cuisinePreference": [],
    "dietConstraints": [],
    "priorityAspects": ["taste"],
    "toleratedWeaknesses": [],
    "avoidRisks": [],
    "waitToleranceMinutes": None,
    "distanceToleranceMinutes": 25,
    "photoNeed": "none",
    "riskTolerance": "medium",
    "needsPlanB": True,
    "needsDishAdvice": True,
    "conflictPoints": [],
    "groupPreferences": [],
}


def _hard_types(profile):
    return {item.get("type") for item in (profile or {}).get("hardConstraints", [])}


def test_incremental_add_father_and_spicy_preference_rule_delta():
    delta = replan_module._fallback_replan_delta("他爸爸也要来，要吃辣", BASE_FAMILY_INTENT, None)

    assert "ADD_PERSON" in delta["changeTypes"]
    assert "ADD_CONSTRAINT" in delta["changeTypes"]
    assert any(op["field"] == "partySize" and op["value"] == 3 for op in delta["operations"])
    assert any(op["field"] == "tastePreference" and op["value"] == "spicy" for op in delta["operations"])

    merged = apply_operations_to_intent(BASE_FAMILY_INTENT, delta["operations"])
    assert merged["partySize"] == 3
    assert merged["scene"] == "family"
    assert merged["tastePreference"] == "spicy"
    assert "no_spicy" not in merged["dietConstraints"]
    assert merged["groupPreferences"][-1]["count"] == 1
    assert merged["groupPreferences"][-1]["preferences"]["tastePreference"] == "spicy"


def test_replan_add_father_and_spicy_preference_does_not_add_no_spicy(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    restaurants = [
        {
            "id": "r1",
            "name": "测试小馆",
            "restaurantName": "测试小馆",
            "cuisine": "家常菜",
            "avgPrice": 120,
            "platformScore": 4.5,
            "tasteScore": 4.6,
            "ingredientScore": 4.5,
            "environmentScore": 4.0,
            "serviceScore": 4.0,
            "valueScore": 4.0,
            "photoScore": 3.5,
            "consistencyScore": 4.5,
            "distanceMinutes": 10,
            "queueInfo": {"estimatedWaitMinutes": 10, "queueRisk": "low"},
            "waitProfile": {"estimatedWaitMinutes": 10, "queueRisk": "low", "waitCause": "unknown"},
            "dishes": [{"dishName": "香辣小炒肉", "spicyLevel": "hot", "recommendedFor": ["taste"], "avoidFor": []}],
        }
    ]

    result = replan_decide(
        "我带小孩来吃",
        [],
        "balanced",
        "他爸爸也要来，要吃辣",
        BASE_FAMILY_INTENT,
        restaurants,
        None,
    )

    assert result["mergedMealIntent"]["partySize"] == 3
    assert result["mergedMealIntent"]["scene"] == "family"
    assert result["mergedMealIntent"]["tastePreference"] == "spicy"
    assert "no_spicy" not in result["mergedMealIntent"]["dietConstraints"]
    assert "diet_no_spicy" not in _hard_types(result["mergedMealIntent"]["constraintProfile"])
    assert any(item.get("step") == "replan_event_understanding" for item in result["agentTrace"])


def test_unknown_replan_records_text_concat_fallback_when_base_input_exists(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)

    result = replan_decide(
        "我带小孩来吃",
        [],
        "balanced",
        "嗯再看看",
        BASE_FAMILY_INTENT,
        [],
        None,
    )

    assert result["intentDelta"].get("fallbackUsed") is True
    assert any(item.get("source") == "text_concat_fallback" for item in result["agentTrace"])
