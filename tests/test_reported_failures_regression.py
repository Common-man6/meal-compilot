# -*- coding: utf-8 -*-
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan_module
from services.intent_parser import parse_meal_intent
from services.replan import decide_from_meal_intent, replan_decide


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def _pick_id(result):
    return (
        ((result.get("finalDecision") or {}).get("pick") or {}).get("restaurantId")
        or (result.get("topRecommendation") or {}).get("restaurantId")
    )


def _flatten_group_values(groups):
    text = json.dumps(groups or [], ensure_ascii=False)
    return text


def test_reported_group_photo_taste_wait_semantics():
    text = "三个人吃，一个人想出片，其他人要求味道好，能接受排队半小时以内。"

    intent = parse_meal_intent(text, [])
    group_text = _flatten_group_values(intent.get("groupPreferences"))

    assert intent["partySize"] == 3
    assert intent["scene"] != "solo"
    assert intent.get("groupPreferences")
    assert "photo" in group_text
    assert "taste" in group_text
    assert intent.get("photoNeed") not in {"none", "unknown", None}
    assert intent.get("tastePriorityLevel") in {"high", "dominant"}
    assert intent.get("waitToleranceMinutes") == 30


def test_reported_replan_sixty_minute_wait_switches_current_pick(monkeypatch):
    monkeypatch.setattr(replan_module, "is_llm_enabled", lambda: False)

    base_user_input = "我带了孩子，想吃点不辣的，味道比较重要。"
    change_input = "到店发现要排队一小时，不想排。"
    base_intent = parse_meal_intent(base_user_input, [])
    base_result = decide_from_meal_intent(base_intent, RESTAURANTS, "balanced")
    before_pick = _pick_id(base_result)

    result = replan_decide(
        base_user_input,
        [],
        "balanced",
        change_input,
        base_intent,
        RESTAURANTS,
        base_result,
    )
    after_pick = _pick_id(result["decisionResult"])
    warnings = result.get("constraintSatisfaction", {}).get("warnings", [])

    assert result["replanEvent"]["eventType"] == "current_restaurant_status"
    assert result["temporaryAdjustments"]["currentPick"]["estimatedWaitMinutesOverride"] == 60
    assert "long_queue" in result["mergedMealIntent"]["avoidRisks"]
    assert result["mergedMealIntent"]["needsPlanB"] is True
    assert after_pick != before_pick or warnings
    assert result["replanSummary"]["whyOriginalPickChanged"]
    assert "60" in result["replanSummary"]["whyOriginalPickChanged"] or "等待" in result["replanSummary"]["whyOriginalPickChanged"]
    assert "不建议" in result["replanSummary"]["actionAdvice"] or "切换" in result["replanSummary"]["actionAdvice"]
