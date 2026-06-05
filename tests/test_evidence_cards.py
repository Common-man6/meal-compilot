# -*- coding: utf-8 -*-
"""
evidenceCards 测试 —— test_evidence_cards.py

验证 evidenceCards 新增可选字段。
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


# 1. evidenceCards 存在

def test_evidence_cards_exists():
    result = _run_decide("约会，预算150，不想排队")
    assert "evidenceCards" in result, "evidenceCards field missing"
    ec = result["evidenceCards"]
    assert isinstance(ec, dict), "evidenceCards should be dict"


# 2. 每个列表都是数组

def test_evidence_cards_all_lists():
    result = _run_decide("朋友聚餐，预算100")
    ec = result["evidenceCards"]
    list_keys = [
        "recommendationEvidence",
        "riskEvidence",
        "dishEvidence",
        "waitingEvidence",
        "budgetEvidence",
        "reviewEvidence",
    ]
    for key in list_keys:
        assert key in ec, f"evidenceCards missing key: {key}"
        assert isinstance(ec[key], list), f"evidenceCards.{key} should be list, got {type(ec[key])}"


# 3. 至少 recommendationEvidence 非空

def test_recommendation_evidence_not_empty():
    result = _run_decide("约会，环境优先，预算200")
    ec = result["evidenceCards"]
    assert len(ec["recommendationEvidence"]) > 0, \
        "recommendationEvidence should not be empty when there is a top recommendation"


def test_recommendation_evidence_with_dish_input():
    result = _run_decide("一个人吃，附近优先，快一点")
    ec = result["evidenceCards"]
    assert len(ec["recommendationEvidence"]) > 0, \
        "recommendationEvidence should not be empty"


# 4. 没有数据时返回空数组，不报错

def test_empty_arrays_when_no_data():
    """即使某些类别没有数据，也应返回空数组而非 null 或报错"""
    result = _run_decide("随便吃吃")
    ec = result["evidenceCards"]
    for key in ["recommendationEvidence", "riskEvidence", "dishEvidence", "waitingEvidence", "budgetEvidence"]:
        assert isinstance(ec[key], list), f"{key} should be list even when empty"


def test_review_evidence_is_explanation_only():
    result = _run_decide("只看味道，服务差一点可以接受")
    review_evidence = result["evidenceCards"].get("reviewEvidence", [])
    assert isinstance(review_evidence, list)
    if review_evidence:
        first = review_evidence[0]
        assert first.get("source") == "synthetic_review"
        assert first.get("rankingBoundary") == "explanation_only_not_used_for_score"
        assert first.get("evidenceText")


def test_dish_evidence_has_content_when_dishes_exist():
    result = _run_decide("约会，预算200，推荐菜")
    ec = result["evidenceCards"]
    # 如果 dishAdvice 有推荐菜，dishEvidence 应该有内容
    dish_advice = result.get("dishAdvice", {})
    rec_dishes = dish_advice.get("recommendedDishes", [])
    if rec_dishes:
        assert len(ec["dishEvidence"]) > 0, \
            "dishEvidence should have content when dishAdvice has recommended dishes"


# 5. 不破坏旧字段

def test_old_fields_still_present():
    result = _run_decide("家庭聚餐，预算200")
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
    prev_new_fields = [
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
    ]
    all_expected = frozen_fields + extended_fields + prev_new_fields
    missing = [f for f in all_expected if f not in result]
    assert not missing, f"Old fields missing: {missing}"


def test_evidence_cards_short_sentences():
    """每条证据应该是短句，不超过 80 字"""
    result = _run_decide("约会，预算150，不想排队")
    ec = result["evidenceCards"]
    for key in ["recommendationEvidence", "riskEvidence", "dishEvidence", "waitingEvidence", "budgetEvidence"]:
        for item in ec[key]:
            assert isinstance(item, str), f"{key} item should be string"
            assert len(item) <= 80, f"{key} item too long ({len(item)} chars): {item}"
