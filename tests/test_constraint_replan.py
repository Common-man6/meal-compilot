# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import services.replan as replan
from services.intent_parser import parse_meal_intent


def _restaurant(rid, name, *, no_spicy_options, spicy_risk, taste, price=120):
    safe_dishes = [
        {"name": "清炒时蔬", "dishName": "清炒时蔬", "spicyLevel": "none", "avoidFor": [], "referencePrice": 28},
        {"name": "番茄牛腩", "dishName": "番茄牛腩", "spicyLevel": "mild", "avoidFor": [], "referencePrice": 48},
    ]
    spicy_dishes = [
        {"name": "辣子鸡", "dishName": "辣子鸡", "spicyLevel": "hot", "avoidFor": ["no_spicy"], "referencePrice": 58},
        {"name": "小炒黄牛肉", "dishName": "小炒黄牛肉", "spicyLevel": "medium", "avoidFor": ["no_spicy"], "referencePrice": 48},
    ]
    return {
        "id": rid,
        "name": name,
        "cuisine": "中餐-川菜",
        "avgPrice": price,
        "priceTier": "premium" if price >= 150 else "mid",
        "platformRating": 4.6,
        "reviewCount": 1200,
        "distanceMinutes": 12,
        "tasteScore": taste,
        "ingredientScore": taste,
        "consistencyScore": taste,
        "environmentScore": 4.0,
        "serviceScore": 4.0,
        "valueScore": 3.8,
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
            "estimatedWaitMinutes": 10,
            "queueRisk": "low",
            "waitCause": "unknown",
            "onlineQueueSupported": False,
            "reservationSupported": False,
            "offPeakWaitMinutes": 5,
            "suggestedQueueLeadMinutes": 0,
        },
        "queueInfo": {"estimatedWaitMinutes": 10, "queueRisk": "low"},
        "recommendedDishes": safe_dishes if no_spicy_options == "high" else spicy_dishes,
        "riskyDishes": spicy_dishes if no_spicy_options == "high" else [],
        "tags": [],
    }


def test_replan_add_no_spicy_rebuilds_constraints_and_changes_pick(monkeypatch):
    restaurants = [
        _restaurant("r_spicy", "椒香小馆", no_spicy_options="low", spicy_risk="high", taste=4.9, price=150),
        _restaurant("r_safe", "南园小厨", no_spicy_options="high", spicy_risk="low", taste=4.4, price=120),
    ]
    base_intent = parse_meal_intent("周末想找一家特别好吃的店，贵点没关系，可以提前安排。", [])
    base_intent.update(
        {
            "dietConstraints": [],
            "priorityAspects": ["taste", "ingredient", "consistency"],
            "budgetIntent": "flexible",
            "priceSensitivity": "low",
            "needsPlanB": True,
        }
    )
    before = replan.decide_from_meal_intent(base_intent, restaurants)
    before_pick = before["topRecommendation"]["restaurantId"]
    assert before_pick == "r_spicy"

    async def fake_delta(*args, **kwargs):
        return {
            "replanType": "constraint_update",
            "confidence": 0.9,
            "operations": [
                {
                    "op": "add_constraint",
                    "field": "dietConstraints",
                    "value": "no_spicy",
                    "oldValue": None,
                    "reason": "新增不吃辣同行者",
                }
            ],
            "affectedTarget": {
                "targetType": "user_preferences",
                "restaurantId": None,
                "restaurantName": None,
                "reason": "影响整体饮食约束",
            },
            "explanation": "新增不吃辣同行者，需要优先选择非辣适配更稳的餐厅。",
        }

    monkeypatch.setattr(replan, "is_llm_enabled", lambda: True)
    monkeypatch.setattr(replan, "parse_replan_delta_with_llm", fake_delta)

    result = replan.replan_decide(
        base_user_input="周末想找一家特别好吃的店，贵点没关系，可以提前安排。",
        selected_tags=[],
        decision_style="balanced",
        change_input="多了一个不吃辣的人。",
        base_meal_intent=base_intent,
        restaurants=restaurants,
        base_decision_result=before,
    )

    merged = result["mergedMealIntent"]
    hard_types = {item["type"] for item in merged["constraintProfile"]["hardConstraints"]}
    after_pick = result["replanSummary"]["afterPick"]["restaurantId"]

    assert "no_spicy" in merged["dietConstraints"]
    assert "diet_no_spicy" in hard_types
    assert after_pick != before_pick
    assert after_pick == "r_safe"
    assert result["constraintSatisfaction"]["violated"] == []


def test_replan_current_restaurant_unavailable_excludes_before_pick():
    restaurants = [
        _restaurant("r_a", "青禾食堂", no_spicy_options="high", spicy_risk="low", taste=4.8),
        _restaurant("r_b", "港湾小厨", no_spicy_options="high", spicy_risk="low", taste=4.4),
    ]
    base_intent = parse_meal_intent("好吃就行", [])
    before = replan.decide_from_meal_intent(base_intent, restaurants)
    before_pick = before["topRecommendation"]["restaurantId"]

    result = replan.replan_decide(
        base_user_input="好吃就行",
        selected_tags=[],
        decision_style="balanced",
        change_input="这家满了",
        base_meal_intent=base_intent,
        restaurants=restaurants,
        base_decision_result=before,
        current_restaurant_id=before_pick,
    )

    assert result["replanSummary"]["afterPick"]["restaurantId"] != before_pick
