# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.constraint_engine import (
    build_constraint_profile,
    evaluate_candidate_feasibility,
)
from services.dish_advisor import generate_dish_advice


def _restaurant(**overrides):
    base = {
        "id": "r_test",
        "name": "测试小馆",
        "cuisine": "中餐-川菜",
        "avgPrice": 90,
        "priceTier": "mid",
        "platformRating": 4.5,
        "distanceMinutes": 12,
        "tasteScore": 4.4,
        "ingredientScore": 4.2,
        "consistencyScore": 4.2,
        "environmentScore": 3.8,
        "serviceScore": 3.8,
        "valueScore": 4.0,
        "photoSocialScore": 3.5,
        "noSpicyOptions": "low",
        "vegetarianOptions": "low",
        "kidFriendly": "medium",
        "spicyRisk": "high",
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
        "recommendedDishes": [
            {"name": "辣子鸡", "dishName": "辣子鸡", "spicyLevel": "hot", "avoidFor": ["no_spicy"], "referencePrice": 58},
            {"name": "小炒黄牛肉", "dishName": "小炒黄牛肉", "spicyLevel": "medium", "avoidFor": ["no_spicy"], "referencePrice": 48},
        ],
        "riskyDishes": [],
    }
    base.update(overrides)
    return base


def test_build_constraint_profile_no_spicy_and_budget_layers():
    intent = {
        "dietConstraints": ["no_spicy"],
        "budgetMax": 100,
        "budgetIntent": "strict_limit",
        "priceSensitivity": "high",
        "priorityAspects": ["taste", "photo"],
        "avoidRisks": ["long_queue"],
        "waitToleranceMinutes": 15,
    }

    profile = build_constraint_profile(intent)
    hard_types = {item["type"] for item in profile["hardConstraints"]}
    strong_types = {item["type"] for item in profile["strongPreferences"]}
    soft_types = {item["type"] for item in profile["softPreferences"]}

    assert "diet_no_spicy" in hard_types
    assert "budget_strict" in hard_types
    assert "no_queue" in hard_types
    assert "taste_first" in strong_types
    assert "photo_friendly" in soft_types


def test_price_insensitive_does_not_create_budget_hard_constraint():
    profile = build_constraint_profile(
        {
            "budgetMax": None,
            "budgetIntent": "no_limit",
            "priceSensitivity": "low",
            "budgetFlexibility": "high",
            "priorityAspects": ["taste"],
        }
    )
    hard_types = {item["type"] for item in profile["hardConstraints"]}
    assert "budget_strict" not in hard_types


def test_no_spicy_does_not_exclude_cuisine_when_safe_dishes_exist():
    restaurant = _restaurant(
        noSpicyOptions="high",
        recommendedDishes=[
            {"name": "清炒时蔬", "dishName": "清炒时蔬", "spicyLevel": "none", "avoidFor": []},
            {"name": "番茄牛腩", "dishName": "番茄牛腩", "spicyLevel": "mild", "avoidFor": []},
            {"name": "辣子鸡", "dishName": "辣子鸡", "spicyLevel": "hot", "avoidFor": ["no_spicy"]},
        ],
    )
    intent = {"dietConstraints": ["no_spicy"], "constraintProfile": build_constraint_profile({"dietConstraints": ["no_spicy"]})}

    feasibility = evaluate_candidate_feasibility(restaurant, intent)

    assert feasibility["status"] in {"feasible", "risky"}
    assert not any(v["type"] == "diet_no_spicy" for v in feasibility["hardViolations"])


def test_no_spicy_high_risk_without_safe_dishes_is_infeasible():
    intent = {"dietConstraints": ["no_spicy"], "constraintProfile": build_constraint_profile({"dietConstraints": ["no_spicy"]})}
    feasibility = evaluate_candidate_feasibility(_restaurant(), intent)

    assert feasibility["status"] == "infeasible"
    assert any(v["type"] == "diet_no_spicy" for v in feasibility["hardViolations"])


def test_budget_strict_over_budget_is_infeasible_but_no_limit_is_not():
    restaurant = _restaurant(avgPrice=180)
    strict_intent = {
        "budgetMax": 80,
        "budgetIntent": "strict_limit",
        "priceSensitivity": "high",
    }
    strict_intent["constraintProfile"] = build_constraint_profile(strict_intent)
    no_limit_intent = {
        "budgetMax": None,
        "budgetIntent": "no_limit",
        "priceSensitivity": "low",
    }
    no_limit_intent["constraintProfile"] = build_constraint_profile(no_limit_intent)

    assert evaluate_candidate_feasibility(restaurant, strict_intent)["status"] == "infeasible"
    assert evaluate_candidate_feasibility(restaurant, no_limit_intent)["status"] != "infeasible"


def test_restaurant_unavailable_is_infeasible():
    restaurant = _restaurant(id="r_closed")
    feasibility = evaluate_candidate_feasibility(
        restaurant,
        {},
        {"excludeRestaurantIds": ["r_closed"]},
    )
    assert feasibility["status"] == "infeasible"
    assert any(v["type"] == "restaurant_unavailable" for v in feasibility["hardViolations"])


def test_dish_advice_does_not_recommend_hot_dish_for_no_spicy():
    restaurant = _restaurant(
        recommendedDishes=[
            {"name": "清炒时蔬", "dishName": "清炒时蔬", "spicyLevel": "none", "avoidFor": [], "referencePrice": 28},
            {"name": "番茄牛腩", "dishName": "番茄牛腩", "spicyLevel": "mild", "avoidFor": [], "referencePrice": 48},
            {"name": "辣子鸡", "dishName": "辣子鸡", "spicyLevel": "hot", "avoidFor": ["no_spicy"], "referencePrice": 58},
        ]
    )

    advice = generate_dish_advice(restaurant, {"dietConstraints": ["no_spicy"], "priorityAspects": ["taste"], "scene": "casual"})

    assert all(dish.get("spicyLevel") != "hot" for dish in advice["recommendedDishes"])
    assert any(dish.get("spicyLevel") in {"medium", "hot"} or "辣" in dish.get("name", "") for dish in advice["riskyDishes"])


# ============================================================
# P0: 海鲜语义 — diet_no_seafood 严重度为 must
# ============================================================

def test_no_seafood_constraint_has_must_severity():
    """不吃海鲜 (no_seafood) 应作为 must 级硬约束，与海鲜过敏同级严格。"""
    intent = {"dietConstraints": ["no_seafood"]}
    profile = build_constraint_profile(intent)
    hard_types = {item["type"] for item in profile["hardConstraints"]}
    assert "diet_no_seafood" in hard_types

    no_seafood_item = next(item for item in profile["hardConstraints"] if item["type"] == "diet_no_seafood")
    assert no_seafood_item["severity"] == "must"


def test_allergy_seafood_is_separate_from_no_seafood():
    """海鲜过敏 (allergy_seafood) 与不吃海鲜 (no_seafood) 是两个不同约束类型。"""
    intent = {"dietConstraints": ["allergy_seafood", "no_seafood"]}
    profile = build_constraint_profile(intent)
    hard_types = {item["type"] for item in profile["hardConstraints"]}

    assert "seafood_allergy" in hard_types
    assert "diet_no_seafood" in hard_types

    allergy_item = next(item for item in profile["hardConstraints"] if item["type"] == "seafood_allergy")
    no_seafood_item = next(item for item in profile["hardConstraints"] if item["type"] == "diet_no_seafood")
    assert allergy_item["severity"] == "must"
    assert no_seafood_item["severity"] == "must"


def test_no_seafood_seafood_heavy_restaurant_is_infeasible():
    """海鲜菜品占比高的餐厅对不吃海鲜约束应判定为 infeasible。"""
    restaurant = _restaurant(
        cuisine="海鲜",
        recommendedDishes=[
            {"name": "清蒸鲈鱼", "dishName": "清蒸鲈鱼", "spicyLevel": "none", "avoidFor": []},
            {"name": "蒜蓉虾", "dishName": "蒜蓉虾", "spicyLevel": "none", "avoidFor": ["no_seafood", "seafood_allergy"]},
            {"name": "椒盐蟹", "dishName": "椒盐蟹", "spicyLevel": "mild", "avoidFor": ["no_seafood", "seafood_allergy"]},
            {"name": "白灼虾", "dishName": "白灼虾", "spicyLevel": "none", "avoidFor": ["no_seafood", "seafood_allergy"]},
        ],
    )
    intent = {"dietConstraints": ["no_seafood"], "constraintProfile": build_constraint_profile({"dietConstraints": ["no_seafood"]})}

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    assert feasibility["status"] == "infeasible"
    assert any(v["type"] == "diet_no_seafood" for v in feasibility["hardViolations"])


def test_no_seafood_restaurant_without_seafood_is_feasible():
    """无海鲜菜品的餐厅对不吃海鲜约束应判定为 feasible。"""
    restaurant = _restaurant(
        recommendedDishes=[
            {"name": "回锅肉", "dishName": "回锅肉", "spicyLevel": "medium", "avoidFor": []},
            {"name": "麻婆豆腐", "dishName": "麻婆豆腐", "spicyLevel": "medium", "avoidFor": []},
        ],
    )
    intent = {"dietConstraints": ["no_seafood"], "constraintProfile": build_constraint_profile({"dietConstraints": ["no_seafood"]})}

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    assert feasibility["status"] == "feasible"


def test_allergy_seafood_adds_cross_contamination_warning():
    """海鲜过敏应触发交叉接触风险提醒，不吃海鲜只触发菜品级规避。"""
    restaurant = _restaurant(
        cuisine="日料",
        recommendedDishes=[
            {"name": "寿司拼盘", "dishName": "寿司拼盘", "spicyLevel": "none", "avoidFor": ["seafood_allergy"]},
            {"name": "天妇罗", "dishName": "天妇罗", "spicyLevel": "none", "avoidFor": []},
        ],
    )
    # 海鲜过敏
    allergy_intent = {"dietConstraints": ["allergy_seafood"], "constraintProfile": build_constraint_profile({"dietConstraints": ["allergy_seafood"]})}
    allergy_feasibility = evaluate_candidate_feasibility(restaurant, allergy_intent)
    allergy_actions = [a for a in allergy_feasibility.get("requiredActions", [])]
    has_cross_contamination = any("交叉接触" in a for a in allergy_actions)
    has_warning = any("交叉接触" in w.get("message", "") for w in allergy_feasibility.get("softWarnings", []))
    assert has_cross_contamination or has_warning

    # 不吃海鲜
    no_seafood_intent = {"dietConstraints": ["no_seafood"], "constraintProfile": build_constraint_profile({"dietConstraints": ["no_seafood"]})}
    no_seafood_feasibility = evaluate_candidate_feasibility(restaurant, no_seafood_intent)
    no_seafood_actions = [a for a in no_seafood_feasibility.get("requiredActions", [])]
    # 不吃海鲜应触发"避开海鲜菜品"而非"交叉接触"
    assert any("海鲜菜品" in a or "避开" in a for a in no_seafood_actions)


def test_no_seafood_from_intent_parser():
    """意图解析器应将'不吃海鲜'正确映射为 no_seafood 约束。"""
    from services.intent_parser import parse_meal_intent
    intent = parse_meal_intent("不吃海鲜，想吃点家常菜。", [])
    assert "no_seafood" in intent.get("dietConstraints", [])

    profile = build_constraint_profile(intent)
    hard_types = {item["type"] for item in profile["hardConstraints"]}
    assert "diet_no_seafood" in hard_types
