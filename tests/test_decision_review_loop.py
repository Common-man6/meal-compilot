# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.constraint_engine import build_constraint_profile
from services.replan import review_decision_consistency


def test_decision_review_catches_unavailable_current_pick():
    restaurant = {
        "id": "r-current",
        "name": "当前首选",
        "cuisine": "湘菜",
        "avgPrice": 120,
        "waitProfile": {"estimatedWaitMinutes": 10, "queueRisk": "low"},
        "dishes": [{"dishName": "小炒黄牛肉", "spicyLevel": "medium"}],
    }
    meal_intent = {
        "cuisinePreference": ["湘菜"],
        "dietConstraints": [],
        "avoidRisks": ["long_queue"],
        "waitToleranceMinutes": 15,
        "needsPlanB": True,
    }
    meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)
    decision = {
        "finalDecision": {"pick": {"restaurantId": "r-current", "restaurantName": "当前首选"}},
        "topRecommendation": {"restaurantId": "r-current", "restaurantName": "当前首选"},
        "decisionRanking": [{"restaurant": restaurant, "rank": 1}],
    }
    adjustments = {"currentPick": {"restaurantId": "r-current", "unavailable": True}}

    review = review_decision_consistency(
        decision,
        meal_intent,
        meal_intent["constraintProfile"],
        adjustments,
        [restaurant],
    )

    assert review["passed"] is False
    assert any(v.get("type") == "restaurant_unavailable" for v in review["violations"])
    assert any(a.get("action") == "exclude_restaurant_once" for a in review["repairActions"])


def test_decision_review_catches_wait_override_violation():
    restaurant = {
        "id": "r-current",
        "name": "当前首选",
        "cuisine": "粤菜",
        "avgPrice": 100,
        "waitProfile": {"estimatedWaitMinutes": 5, "queueRisk": "low"},
        "dishes": [{"dishName": "白灼菜心", "spicyLevel": "none"}],
    }
    meal_intent = {
        "dietConstraints": [],
        "avoidRisks": ["long_queue"],
        "waitToleranceMinutes": 15,
        "needsPlanB": True,
    }
    meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)
    decision = {
        "finalDecision": {"pick": {"restaurantId": "r-current", "restaurantName": "当前首选"}},
        "topRecommendation": {"restaurantId": "r-current", "restaurantName": "当前首选"},
        "decisionRanking": [{"restaurant": restaurant, "rank": 1}],
    }
    adjustments = {
        "currentPick": {
            "restaurantId": "r-current",
            "estimatedWaitMinutesOverride": 60,
            "queueRiskOverride": "high",
        }
    }

    review = review_decision_consistency(
        decision,
        meal_intent,
        meal_intent["constraintProfile"],
        adjustments,
        [restaurant],
    )

    assert review["passed"] is False
    assert any(v.get("type") in {"wait_limit", "no_queue"} for v in review["violations"])
    assert review["repairActions"]
