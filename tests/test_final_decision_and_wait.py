# -*- coding: utf-8 -*-
"""
新增字段测试 —— test_final_decision_and_wait.py

验证 finalDecision 和 waitWorthAdvice 两个新增可选字段。
"""
import sys
import os
import json
import asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.agent import decide_meal
from app import _slim_api_response

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def _run_decide(user_input: str = "", selected_tags: list = None) -> dict:
    tags = selected_tags or []
    raw = asyncio.run(
        decide_meal(user_input=user_input, selected_tags=tags, restaurants=RESTAURANTS)
    )
    return _slim_api_response(raw)


# 1. /api/decide 返回 finalDecision 和 waitWorthAdvice

def test_decide_returns_final_decision():
    result = _run_decide("今晚约会，预算150，不想排队，味道不能翻车")
    assert "finalDecision" in result, "finalDecision missing"
    fd = result["finalDecision"]
    assert "pick" in fd, "finalDecision.pick missing"
    assert "decision" in fd, "finalDecision.decision missing"
    assert "whyThisOne" in fd, "finalDecision.whyThisOne missing"
    assert "tradeOffs" in fd, "finalDecision.tradeOffs missing"
    assert "whenToSwitchToPlanB" in fd, "finalDecision.whenToSwitchToPlanB missing"
    assert isinstance(fd["pick"], dict), "pick type error"
    assert isinstance(fd["decision"], str), "decision type error"
    assert isinstance(fd["whyThisOne"], list), "whyThisOne type error"
    assert isinstance(fd["tradeOffs"], list), "tradeOffs type error"
    assert isinstance(fd["whenToSwitchToPlanB"], list), "whenToSwitchToPlanB type error"


def test_decide_returns_wait_worth_advice():
    result = _run_decide("今晚约会，预算150，不想排队，味道不能翻车")
    assert "waitWorthAdvice" in result, "waitWorthAdvice missing"
    wwa = result["waitWorthAdvice"]
    assert "worthWaiting" in wwa, "worthWaiting missing"
    assert "maxSuggestedWaitMinutes" in wwa, "maxSuggestedWaitMinutes missing"
    assert "reason" in wwa, "reason missing"
    assert "switchToPlanBIf" in wwa, "switchToPlanBIf missing"
    assert isinstance(wwa["worthWaiting"], bool), "worthWaiting type error"
    assert isinstance(wwa["maxSuggestedWaitMinutes"], int), "maxSuggestedWaitMinutes type error"
    assert isinstance(wwa["reason"], str), "reason type error"
    assert isinstance(wwa["switchToPlanBIf"], str), "switchToPlanBIf type error"


# 2. finalDecision.pick 与 topRecommendation 一致

def test_final_decision_pick_matches_top_recommendation():
    result = _run_decide("朋友聚餐，预算100，性价比高")
    fd = result["finalDecision"]
    top_rec = result["topRecommendation"]
    assert fd["pick"]["restaurantId"] == top_rec.get("restaurantId", ""), \
        f"pick.restaurantId mismatch: {fd['pick']['restaurantId']} vs {top_rec.get('restaurantId', '')}"
    assert fd["pick"]["restaurantName"] == top_rec.get("restaurantName", ""), \
        f"pick.restaurantName mismatch: {fd['pick']['restaurantName']} vs {top_rec.get('restaurantName', '')}"


def test_final_decision_has_non_empty_decision():
    result = _run_decide("约会，预算200，环境安静")
    fd = result["finalDecision"]
    assert fd["decision"], "decision should not be empty"
    top_name = result["topRecommendation"].get("restaurantName", "")
    if top_name:
        assert top_name in fd["decision"], \
            f"decision should contain restaurant name '{top_name}'"


def test_final_decision_why_this_one_not_empty():
    result = _run_decide("约会，环境优先，不想排队")
    fd = result["finalDecision"]
    assert len(fd["whyThisOne"]) > 0, "whyThisOne should not be empty"


# 3. waitWorthAdvice 在用户未提等待时，不出现"超出容忍"

def test_no_tolerance_phrase_when_user_didnt_specify_wait():
    result = _run_decide("约会，环境安静，预算200")
    wwa = result["waitWorthAdvice"]
    reason = wwa["reason"]
    assert "超出" not in reason and "容忍" not in reason, \
        f"User didn't mention wait, but reason contains tolerance phrase: {reason}"


def test_no_tolerance_phrase_with_generic_input():
    result = _run_decide("随便吃吃")
    wwa = result["waitWorthAdvice"]
    reason = wwa["reason"]
    assert "超出" not in reason and "容忍" not in reason, \
        f"User didn't mention wait, but reason contains tolerance phrase: {reason}"


# 4. 用户明确"不想排队"时，maxSuggestedWaitMinutes 应较低

def test_low_max_wait_when_user_hates_queueing():
    result = _run_decide("约会，不想排队，环境安静")
    wwa = result["waitWorthAdvice"]
    assert wwa["maxSuggestedWaitMinutes"] <= 15, \
        f"User doesn't want to queue, but maxSuggestedWaitMinutes={wwa['maxSuggestedWaitMinutes']}"


def test_low_max_wait_with_no_queue_tag():
    result = _run_decide("约会", selected_tags=[
        {"group": "convenience", "value": "no_queue", "label": "不想排队"}
    ])
    wwa = result["waitWorthAdvice"]
    assert wwa["maxSuggestedWaitMinutes"] <= 15, \
        f"User selected no_queue tag, but maxSuggestedWaitMinutes={wwa['maxSuggestedWaitMinutes']}"


def test_higher_max_wait_when_user_is_patient():
    result = _run_decide("朋友聚餐，等位可以等30分钟")
    wwa = result["waitWorthAdvice"]
    assert wwa["maxSuggestedWaitMinutes"] > 15, \
        f"User is patient (30min), but maxSuggestedWaitMinutes={wwa['maxSuggestedWaitMinutes']}"


# 5. 不按 name/id 硬编码

def test_no_hardcoded_restaurant_names():
    result1 = _run_decide("约会，预算200，环境安静")
    result2 = _run_decide("一人食，预算50，赶时间")
    fd1 = result1["finalDecision"]
    fd2 = result2["finalDecision"]
    top1_name = result1["topRecommendation"].get("restaurantName", "")
    top2_name = result2["topRecommendation"].get("restaurantName", "")
    if top1_name:
        assert top1_name in fd1["decision"], \
            f"decision should contain '{top1_name}'"
    if top2_name:
        assert top2_name in fd2["decision"], \
            f"decision should contain '{top2_name}'"


def test_wait_advice_based_on_data():
    result = _run_decide("约会，预算150，不想排队")
    wwa = result["waitWorthAdvice"]
    assert 0 <= wwa["maxSuggestedWaitMinutes"] <= 60, \
        f"maxSuggestedWaitMinutes={wwa['maxSuggestedWaitMinutes']} out of range"


# 6. 旧字段仍全部存在

def test_all_old_fields_still_present():
    result = _run_decide("家庭聚餐，预算200，需要包间")
    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking",
        "decisionRanking", "topRecommendation",
        "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview",
        "explanation", "llmUsed", "aiMode",
        "llmUsedFor", "llmWarnings", "agentTrace",
        "dataDisclaimer",
    ]
    extended_fields = [
        "llmExplanation", "downgradeSuggestions", "timing",
    ]
    all_old = frozen_fields + extended_fields + ["counterfactualExplanations"]
    missing = [f for f in all_old if f not in result]
    assert not missing, f"Old fields missing after adding new fields: {missing}"
