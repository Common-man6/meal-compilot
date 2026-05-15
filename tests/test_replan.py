# -*- coding: utf-8 -*-
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import _slim_api_response
from services.agent import decide_meal
from services.replan import (
    build_temporary_adjustments,
    decide_from_meal_intent,
    identify_affected_target,
    identify_replan_event,
    merge_intent_delta,
    parse_duration_minutes,
    parse_intent_delta,
    replan_decide,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])

BASE_INTENT = {
    "scene": "date",
    "budgetMax": 150,
    "partySize": 2,
    "cuisinePreference": [],
    "dietConstraints": [],
    "priorityAspects": ["taste", "environment", "photo"],
    "toleratedWeaknesses": ["service"],
    "avoidRisks": ["long_queue"],
    "waitToleranceMinutes": 15,
    "distanceToleranceMinutes": 25,
    "photoNeed": "nice_to_have",
    "riskTolerance": "low",
    "needsPlanB": True,
    "needsDishAdvice": True,
    "needsPackageAdvice": False,
    "wantsLocal": False,
    "locationPreference": None,
    "conflictPoints": [],
    "distanceConcerned": False,
}


def _base_result():
    return decide_from_meal_intent(BASE_INTENT, RESTAURANTS, "balanced")


def _pick_id(result):
    return (result.get("finalDecision") or {}).get("pick", {}).get("restaurantId") or result.get("topRecommendation", {}).get("restaurantId")


def _mock_result_with_named_candidate():
    result = _base_result()
    result["decisionRoute"] = {
        "primary": {"restaurantId": "r01", "restaurantName": "首选店", "reason": "适合当前饭局"},
        "fallbacks": [
            {"level": "B", "restaurant": {"id": "r02", "name": "Plan B 店"}, "trigger": "首选等待过久", "tradeOff": "少等一点", "bestFor": "赶时间"},
            {"level": "C", "restaurant": {"id": "r03", "name": "星河酒馆"}, "trigger": "B 也不可用", "tradeOff": "牺牲距离", "bestFor": "继续备选"},
        ],
        "routeSummary": "A/B/C",
        "dataNote": "demo",
    }
    result["decisionRanking"] = [
        {"restaurant": {"id": "r01", "name": "首选店"}, "rank": 1},
        {"restaurant": {"id": "r02", "name": "Plan B 店"}, "rank": 2},
        {"restaurant": {"id": "r03", "name": "星河酒馆"}, "rank": 3},
    ]
    return result


def _assert_no_mojibake(value):
    bad = ("\u00e4", "\u00e5", "\u00e7", "\u00e6", "\u00c3", "\ufffd")
    if isinstance(value, str):
        assert not any(ch in value for ch in bad), value
    elif isinstance(value, dict):
        for item in value.values():
            _assert_no_mojibake(item)
    elif isinstance(value, list):
        for item in value:
            _assert_no_mojibake(item)


def test_current_primary_wait_too_long():
    base = _base_result()
    before_id = _pick_id(base)
    result = replan_decide("", [], "balanced", "排队要五十分钟", BASE_INTENT, RESTAURANTS, base)

    assert result["event"]["eventSubType"] == "wait_too_long"
    assert result["affectedTarget"]["targetType"] == "current_primary"
    assert result["event"]["observedWaitMinutes"] == 50
    assert before_id in result["temporaryAdjustments"]["excludeRestaurantIds"]
    assert _pick_id(result["decisionResult"]) != before_id
    assert "切换" in result["replanSummary"]["actionAdvice"]


def test_live_wait_explicit():
    base = _base_result()
    result = replan_decide("", [], "balanced", "到了发现要排 50 分钟", BASE_INTENT, RESTAURANTS, base)

    assert result["event"]["eventType"] == "live_replan"
    assert result["event"]["eventSubType"] == "wait_too_long"
    assert result["event"]["observedWaitMinutes"] == 50
    assert result["affectedTarget"]["targetType"] == "current_primary"


def test_what_if_wait_relax():
    base = _base_result()
    before_id = _pick_id(base)
    result = replan_decide("", [], "balanced", "如果我愿意多等20分钟呢？", BASE_INTENT, RESTAURANTS, base)

    assert result["event"]["eventType"] == "what_if"
    assert result["affectedTarget"]["targetType"] == "user_preferences"
    assert before_id not in result["temporaryAdjustments"]["excludeRestaurantIds"]
    assert result["mergedMealIntent"]["waitToleranceMinutes"] >= 20


def test_budget_increase():
    result = replan_decide("", [], "balanced", "如果预算提高到200呢？", BASE_INTENT, RESTAURANTS, _base_result())

    assert result["event"]["eventSubType"] == "budget_change"
    assert result["affectedTarget"]["targetType"] == "user_preferences"
    assert result["mergedMealIntent"]["budgetMax"] == 200


def test_budget_decrease():
    result = replan_decide("", [], "balanced", "预算降到100", BASE_INTENT, RESTAURANTS, _base_result())

    assert result["mergedMealIntent"]["budgetMax"] == 100
    assert {"type": "budgetMax", "value": 100} in result["temporaryAdjustments"]["extraHardConstraints"]


def test_taste_only():
    result = replan_decide("", [], "balanced", "如果不考虑拍照，只看味道呢？", BASE_INTENT, RESTAURANTS, _base_result())

    aspects = result["mergedMealIntent"]["priorityAspects"]
    assert "taste" in aspects
    assert "photo" not in aspects
    assert result["mergedMealIntent"]["photoNeed"] == "none"


def test_no_spicy_added():
    result = replan_decide("", [], "balanced", "多了一个不吃辣的人", BASE_INTENT, RESTAURANTS, _base_result())

    assert "no_spicy" in result["mergedMealIntent"]["dietConstraints"]
    assert result["mergedMealIntent"]["conflictPoints"]
    assert result["decisionResult"]["groupCompromise"]


def test_rain_distance():
    result = replan_decide("", [], "balanced", "下雨了，不想走远", BASE_INTENT, RESTAURANTS, _base_result())

    assert result["mergedMealIntent"]["distanceConcerned"] is True
    assert result["mergedMealIntent"]["distanceToleranceMinutes"] <= 15


def test_plan_b_failed():
    base = _base_result()
    plan_b_id = ((base.get("planB") or {}).get("restaurant") or {}).get("id")
    result = replan_decide("", [], "balanced", "Plan B 也满了", BASE_INTENT, RESTAURANTS, base)

    assert result["affectedTarget"]["targetType"] == "plan_b"
    if plan_b_id:
        assert plan_b_id in result["temporaryAdjustments"]["excludeRestaurantIds"]


def test_specific_restaurant_failed():
    base = _mock_result_with_named_candidate()
    event = identify_replan_event("星河酒馆也满了")
    target = identify_affected_target("星河酒馆也满了", base, None, event)
    adjustments = build_temporary_adjustments(event, target, {}, base)

    assert target["targetType"] == "specific_restaurant"
    assert target["restaurantId"] == "r03"
    assert "r03" in adjustments["excludeRestaurantIds"]


def test_unknown_input():
    result = replan_decide("", [], "balanced", "嗯再看看", BASE_INTENT, RESTAURANTS, _base_result())

    assert result["event"]["eventType"] == "unknown"
    assert result["replanSummary"]["actionAdvice"]
    assert result["decisionResult"]


def test_chinese_duration():
    assert parse_duration_minutes("五十分钟") == 50
    assert parse_duration_minutes("半小时") == 30
    assert parse_duration_minutes("一个小时") == 60
    assert parse_duration_minutes("一小时") == 60
    assert parse_duration_minutes("一個小时") == 60
    assert parse_duration_minutes("1小时") == 60
    assert parse_duration_minutes("1 个小时") == 60
    assert parse_duration_minutes("两小时") == 120
    assert parse_duration_minutes("50 分钟") == 50
    assert parse_duration_minutes("十五分钟") == 15


def test_decision_route_no_mojibake():
    result = asyncio.run(decide_meal("约会，不想排队，环境安静点，味道不能翻车", [], RESTAURANTS))
    slim = _slim_api_response(result)
    route = slim["decisionRoute"]

    assert route["primary"]
    _assert_no_mojibake(route)
    if not route.get("fallbacks"):
        assert route.get("routeSummary") or route.get("dataNote")


def test_decide_regression_fields():
    result = asyncio.run(decide_meal("约会，预算150，不想排队", [], RESTAURANTS))
    slim = _slim_api_response(result)
    frozen = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmExplanation",
        "llmUsed", "aiMode", "llmUsedFor", "llmWarnings", "timing", "agentTrace",
        "downgradeSuggestions", "dataDisclaimer",
    ]
    missing = [field for field in frozen if field not in slim]
    assert not missing


def test_parse_and_merge_helpers_are_stable():
    event = identify_replan_event("不考虑拍照，只看味道")
    delta = parse_intent_delta("不考虑拍照，只看味道", BASE_INTENT, event)
    merged = merge_intent_delta(BASE_INTENT, delta)

    assert delta["changedFields"]
    assert "photo" not in merged["priorityAspects"]
