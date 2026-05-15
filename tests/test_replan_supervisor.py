# -*- coding: utf-8 -*-
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan_module
from services.replan import decide_from_meal_intent, replan_decide


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


BASE_CHILD_INTENT = {
    "scene": "family",
    "sceneLabel": "家庭聚餐",
    "budgetMax": None,
    "budgetIntent": "unknown",
    "priceSensitivity": "medium",
    "partySize": 2,
    "cuisinePreference": [],
    "dietConstraints": ["no_spicy", "kid_friendly"],
    "priorityAspects": ["taste", "consistency"],
    "toleratedWeaknesses": [],
    "avoidRisks": ["inconsistent"],
    "waitToleranceMinutes": None,
    "distanceToleranceMinutes": 25,
    "photoNeed": "none",
    "riskTolerance": "low",
    "needsPlanB": True,
    "needsDishAdvice": True,
    "needsPackageAdvice": False,
    "wantsLocal": False,
    "locationPreference": None,
    "conflictPoints": ["带孩子", "不吃辣"],
    "distanceConcerned": False,
    "tastePriorityLevel": "high",
}


def _base_result(intent=None):
    return decide_from_meal_intent(intent or BASE_CHILD_INTENT, RESTAURANTS, "balanced")


def _pick_id(result):
    return (
        (result.get("finalDecision") or {}).get("pick", {}).get("restaurantId")
        or (result.get("topRecommendation") or {}).get("restaurantId")
    )


def test_current_pick_sixty_minute_wait_switches_plan_b(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    base = _base_result()
    before_id = _pick_id(base)

    result = replan_decide(
        "我带了孩子，想吃点不辣的，味道比较重要。",
        [],
        "balanced",
        "到店发现要排队一小时，不想排。",
        BASE_CHILD_INTENT,
        RESTAURANTS,
        base,
    )

    assert result["replanEvent"]["eventType"] == "current_restaurant_status"
    current_pick = result["temporaryAdjustments"]["currentPick"]
    assert current_pick["restaurantId"] == before_id
    assert current_pick["estimatedWaitMinutesOverride"] == 60
    assert current_pick["queueRiskOverride"] == "high"
    assert "long_queue" in result["mergedMealIntent"]["avoidRisks"]
    assert result["mergedMealIntent"]["needsPlanB"] is True
    assert _pick_id(result["decisionResult"]) != before_id
    assert result["replanSummary"]["rankingChanged"] is True
    assert "60" in result["replanSummary"]["whyOriginalPickChanged"]
    assert result["replanSummary"]["actionAdvice"]


def test_current_pick_unavailable_cannot_remain_top(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    base = _base_result()
    before_id = _pick_id(base)

    result = replan_decide(
        "",
        [],
        "balanced",
        "这家满了，换一家。",
        BASE_CHILD_INTENT,
        RESTAURANTS,
        base,
    )

    assert result["replanEvent"]["eventType"] == "current_restaurant_status"
    assert result["temporaryAdjustments"]["currentPick"]["unavailable"] is True
    assert before_id in result["temporaryAdjustments"]["excludeRestaurantIds"]
    assert _pick_id(result["decisionResult"]) != before_id
    assert result["replanSummary"]["whyOriginalPickChanged"]


def test_max_wait_fifteen_minutes_updates_wait_constraint(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    result = replan_decide(
        "",
        [],
        "balanced",
        "最多等15分钟，超过就换。",
        BASE_CHILD_INTENT,
        RESTAURANTS,
        _base_result(),
    )

    assert result["mergedMealIntent"]["waitToleranceMinutes"] == 15
    assert result["mergedMealIntent"]["needsPlanB"] is True
    assert "long_queue" in result["mergedMealIntent"]["avoidRisks"]


def test_signature_dish_sold_out_marks_current_pick_risk(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    result = replan_decide(
        "",
        [],
        "balanced",
        "招牌菜卖完了。",
        BASE_CHILD_INTENT,
        RESTAURANTS,
        _base_result(),
    )

    assert result["replanEvent"]["eventType"] == "current_restaurant_status"
    assert result["temporaryAdjustments"]["currentPick"]["soldOutSignatureDish"] is True
    assert result["decisionResult"]["finalDecision"]


def test_scene_replan_does_not_trigger_current_status(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)
    result = replan_decide(
        "随便吃点。",
        [],
        "balanced",
        "改成约会场景。",
        {"scene": "casual", "partySize": 2, "priorityAspects": [], "dietConstraints": [], "avoidRisks": []},
        RESTAURANTS,
        None,
    )

    assert result["replanEvent"]["eventType"] == "scene_update"
    assert result["mergedMealIntent"]["scene"] == "date"
