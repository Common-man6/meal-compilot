# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan


def _dish(name, spicy_level="none", avoid_for=None, price=38):
    return {
        "name": name,
        "dishName": name,
        "spicyLevel": spicy_level,
        "avoidFor": avoid_for or [],
        "recommendedFor": [],
        "referencePrice": price,
    }


def _restaurant(
    rid,
    name,
    *,
    taste=4.5,
    price=120,
    no_spicy_options="high",
    spicy_risk="low",
    dishes=None,
):
    return {
        "id": rid,
        "name": name,
        "cuisine": "川湘菜",
        "avgPrice": price,
        "priceTier": "premium" if price >= 150 else "mid",
        "platformRating": 4.6,
        "reviewCount": 800,
        "distanceMinutes": 10,
        "tasteScore": taste,
        "ingredientScore": taste,
        "consistencyScore": taste,
        "environmentScore": 4.1,
        "serviceScore": 4.0,
        "valueScore": 3.6,
        "photoSocialScore": 3.5,
        "waitingRisk": "low",
        "fakeReviewRisk": "low",
        "influencerHypeRisk": "low",
        "preparedFoodRisk": "low",
        "recentTrend": "stable",
        "noSpicyOptions": no_spicy_options,
        "vegetarianOptions": "medium",
        "kidFriendly": "medium",
        "spicyRisk": spicy_risk,
        "noiseRisk": "medium",
        "waitProfile": {
            "estimatedWaitMinutes": 8,
            "queueRisk": "low",
            "waitCause": "unknown",
            "onlineQueueSupported": False,
            "reservationSupported": False,
            "offPeakWaitMinutes": 5,
            "suggestedQueueLeadMinutes": 0,
        },
        "queueInfo": {"estimatedWaitMinutes": 8, "queueRisk": "low"},
        "recommendedDishes": dishes
        if dishes is not None
        else [_dish("清炒河虾仁"), _dish("白灼菜心", "mild"), _dish("葱油拌面")],
        "riskyDishes": [],
        "tags": [],
    }


def _base_intent(**overrides):
    intent = {
        "scene": "group",
        "budgetMax": None,
        "budgetIntent": "flexible",
        "priceSensitivity": "low",
        "budgetFlexibility": "high",
        "partySize": 2,
        "dietConstraints": [],
        "avoidRisks": [],
        "priorityAspects": ["taste", "ingredient", "consistency"],
        "toleratedWeaknesses": [],
        "needsPlanB": True,
    }
    intent.update(overrides)
    return intent


def _run_replan(monkeypatch, restaurants, base_intent, delta, change_input="补充变化"):
    before = replan.decide_from_meal_intent(base_intent, restaurants)

    async def fake_delta(*args, **kwargs):
        return delta

    monkeypatch.setattr(replan, "is_llm_enabled", lambda: True)
    monkeypatch.setattr(replan, "parse_replan_delta_with_llm", fake_delta)
    result = replan.replan_decide(
        base_user_input="周末想找一家特别好吃的店，贵点没关系，可以提前安排。",
        selected_tags=[],
        decision_style="balanced",
        change_input=change_input,
        base_meal_intent=base_intent,
        restaurants=restaurants,
        base_decision_result=before,
        current_restaurant_id=before["topRecommendation"]["restaurantId"],
    )
    return before, result


def test_no_spicy_replan_explains_original_downgrade_and_new_pick(monkeypatch):
    spicy_dishes = [
        _dish("水煮牛肉", "hot", ["no_spicy"]),
        _dish("辣子鸡", "hot", ["no_spicy"]),
        _dish("剁椒鱼头", "hot", ["no_spicy"]),
    ]
    restaurants = [
        _restaurant("r_spicy", "椒香小馆", taste=4.9, no_spicy_options="low", spicy_risk="high", dishes=spicy_dishes),
        _restaurant("r_safe", "南园小厨", taste=4.45, no_spicy_options="high", spicy_risk="low"),
    ]
    delta = {
        "replanType": "constraint_update",
        "confidence": 0.9,
        "operations": [
            {"op": "add_constraint", "field": "dietConstraints", "value": "no_spicy", "reason": "新增不吃辣同行者"}
        ],
        "affectedTarget": {"targetType": "user_preferences", "restaurantId": None, "restaurantName": None, "reason": ""},
        "explanation": "用户新增了不吃辣约束。",
    }

    before, result = _run_replan(monkeypatch, restaurants, _base_intent(), delta, "多了一个不吃辣的人。")
    summary = result["replanSummary"]

    assert before["topRecommendation"]["restaurantId"] == "r_spicy"
    assert summary["afterPick"]["restaurantId"] == "r_safe"
    assert any(item["type"] == "diet_no_spicy" for item in summary["addedHardConstraints"])
    assert summary["whyOriginalPickChanged"]
    assert "不吃辣" in summary["whyOriginalPickChanged"] or "非辣" in summary["whyOriginalPickChanged"]
    assert "不吃辣" in summary["whyNewPickWins"] or "硬约束" in summary["whyNewPickWins"]
    assert summary["tradeOff"]
    assert result["constraintSatisfaction"]["originalPickAssessment"]["status"] in {"risky", "infeasible"}
    assert result["constraintSatisfaction"]["newPickAssessment"]["status"] in {"feasible", "risky"}


def test_current_restaurant_full_explains_unavailable(monkeypatch):
    restaurants = [
        _restaurant("r_a", "青禾小馆", taste=4.8),
        _restaurant("r_b", "南枝小馆", taste=4.4),
    ]
    base_intent = _base_intent()
    before = replan.decide_from_meal_intent(base_intent, restaurants)
    before_pick = before["topRecommendation"]["restaurantId"]
    delta = {
        "replanType": "availability_issue",
        "confidence": 0.9,
        "operations": [
            {
                "op": "mark_unavailable",
                "field": "restaurantAvailability",
                "value": {"restaurantId": before_pick},
                "reason": "当前店已满",
            }
        ],
        "affectedTarget": {
            "targetType": "current_primary",
            "restaurantId": before_pick,
            "restaurantName": before["topRecommendation"]["restaurantName"],
            "reason": "当前首选不可用",
        },
        "explanation": "当前首选已满，需要切换。",
    }

    async def fake_delta(*args, **kwargs):
        return delta

    monkeypatch.setattr(replan, "is_llm_enabled", lambda: True)
    monkeypatch.setattr(replan, "parse_replan_delta_with_llm", fake_delta)
    result = replan.replan_decide(
        base_user_input="好吃就行",
        selected_tags=[],
        decision_style="balanced",
        change_input="这家满了。",
        base_meal_intent=base_intent,
        restaurants=restaurants,
        base_decision_result=before,
        current_restaurant_id=before_pick,
    )

    summary = result["replanSummary"]
    assert summary["afterPick"]["restaurantId"] != before_pick
    assert summary["originalPickAssessment"]["status"] == "infeasible"
    assert result["constraintSatisfaction"]["originalPickAssessment"]["status"] == "infeasible"
    assert "不可用" in summary["whyOriginalPickChanged"] or "不能继续作为首选" in summary["whyOriginalPickChanged"]


def test_budget_redline_explanation_mentions_over_budget_and_budget_kept(monkeypatch):
    restaurants = [
        _restaurant("r_expensive", "松月私房菜", taste=4.9, price=190),
        _restaurant("r_budget", "锦里家常菜", taste=4.4, price=90),
    ]
    base_intent = _base_intent(budgetIntent="strict_limit", priceSensitivity="high")
    delta = {
        "replanType": "constraint_update",
        "confidence": 0.9,
        "operations": [
            {"op": "replace_value", "field": "budgetMax", "value": 100, "reason": "预算改成100以内"}
        ],
        "affectedTarget": {"targetType": "user_preferences", "restaurantId": None, "restaurantName": None, "reason": ""},
        "explanation": "用户新增了预算上限。",
    }

    before, result = _run_replan(monkeypatch, restaurants, base_intent, delta, "预算改成100以内。")
    summary = result["replanSummary"]

    assert before["topRecommendation"]["restaurantId"] == "r_expensive"
    assert summary["afterPick"]["restaurantId"] == "r_budget"
    assert any(item["type"] == "budget_strict" for item in summary["addedHardConstraints"])
    assert "预算" in summary["whyOriginalPickChanged"] or "超出" in summary["whyOriginalPickChanged"]
    assert "预算" in summary["whyNewPickWins"] or "硬约束" in summary["whyNewPickWins"]
    assert summary["tradeOff"]


def test_replan_old_fields_remain_compatible(monkeypatch):
    restaurants = [
        _restaurant("r_a", "青禾小馆", taste=4.8),
        _restaurant("r_b", "南枝小馆", taste=4.4),
    ]
    delta = {
        "replanType": "unknown",
        "confidence": 0.2,
        "operations": [],
        "affectedTarget": {"targetType": "user_preferences", "restaurantId": None, "restaurantName": None, "reason": ""},
        "explanation": "未识别到明确变化。",
    }

    _, result = _run_replan(monkeypatch, restaurants, _base_intent(), delta, "嗯再看看")
    for field in [
        "replanType",
        "event",
        "affectedTarget",
        "intentDelta",
        "temporaryAdjustments",
        "baseMealIntent",
        "mergedMealIntent",
        "replanSummary",
        "decisionResult",
        "constraintSatisfaction",
    ]:
        assert field in result
    for field in ["rankingChanged", "beforePick", "afterPick", "whyChanged", "actionAdvice", "userFacingSummary"]:
        assert field in result["replanSummary"]
