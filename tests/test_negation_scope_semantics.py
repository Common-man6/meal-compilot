# -*- coding: utf-8 -*-
import os

os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import normalize_cuisine_name
from services.agent import _merge_intents
from services.intent_parser import parse_meal_intent


client = TestClient(app)
XIANG = normalize_cuisine_name("湘菜")


def _hard_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}


def _strong_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["strongPreferences"]}


def _is_cuisine(rest: dict, expected: str) -> bool:
    cuisine = normalize_cuisine_name(rest.get("cuisine")) or rest.get("cuisine")
    tags = [normalize_cuisine_name(tag) or tag for tag in rest.get("tags", [])]
    return cuisine == expected or expected in tags


def test_optional_hunan_does_not_become_required_cuisine():
    intent = parse_meal_intent("不是非要湘菜，别太贵就行。", [])

    assert "cuisine_required" not in _hard_types(intent)
    assert XIANG not in intent.get("cuisinePreference", [])
    assert intent.get("semanticWarnings") or XIANG in intent.get("cuisineOptional", [])
    assert "budget" not in intent.get("explicitConstraints", [])
    assert "price_sensitive" in intent.get("explicitConstraints", [])
    assert intent.get("clarificationHint") == "湘菜不是硬性要求，系统本次主要按价格友好和性价比拍板。"
    assert "value_first" in _strong_types(intent)


def test_explicit_hunan_still_becomes_required_cuisine():
    response = client.post(
        "/api/decide",
        json={"userInput": "我明确想吃湘菜，多贵都行。", "selectedTags": []},
    )

    assert response.status_code == 200
    data = response.json()
    assert XIANG in data["mealIntent"]["cuisinePreference"]
    assert "cuisine_required" in _hard_types(data["mealIntent"])
    assert _is_cuisine(data["topRecommendation"], XIANG)


def test_not_unable_to_eat_spicy_is_mild_spicy_preference():
    intent = parse_meal_intent("不是不能吃辣，只是不想太辣。", [])

    assert "no_spicy" not in intent.get("dietConstraints", [])
    assert "diet_no_spicy" not in _hard_types(intent)
    assert intent.get("spicyTolerance") == "mild"
    assert "mild_spicy" in _strong_types(intent)


def test_not_unable_to_eat_spicy_survives_llm_no_spicy_merge():
    rule_intent = parse_meal_intent("不是不能吃辣，只是不想太辣。", [])
    llm_intent = {
        "dietConstraints": ["no_spicy"],
        "spicyTolerance": "mild",
        "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"],
    }

    merged = _merge_intents(rule_intent, llm_intent, "不是不能吃辣，只是不想太辣。")

    assert "no_spicy" not in merged.get("dietConstraints", [])
    assert "diet_no_spicy" not in _hard_types(merged)
    assert merged.get("spicyTolerance") == "mild"
    assert "mild_spicy" in _strong_types(merged)


def test_true_no_spicy_still_becomes_hard_constraint():
    intent = parse_meal_intent("多了一个不吃辣的人。", [])

    assert "no_spicy" in intent.get("dietConstraints", [])
    assert "diet_no_spicy" in _hard_types(intent)


def test_spicy_conflict_produces_semantic_warning_without_crashing():
    response = client.post(
        "/api/decide",
        json={"userInput": "不想吃辣，但想吃重辣湘菜。", "selectedTags": []},
    )

    assert response.status_code == 200
    intent = response.json()["mealIntent"]
    assert intent.get("semanticWarnings")
    assert "spicy_conflict" in intent.get("conflictPoints", [])
    assert intent.get("spicyTolerance") == "mild"


def test_spicy_preference_is_not_no_spicy():
    intent = parse_meal_intent("想吃辣，越辣越好。", [])

    assert "no_spicy" not in intent.get("dietConstraints", [])
    assert "diet_no_spicy" not in _hard_types(intent)


# ============================================================
# P1: 微辣校准 — "不要太辣" → mild (不是 no_spicy)
# ============================================================

def test_dont_be_too_spicy_is_mild_not_no_spicy():
    """'不要太辣'应解析为 spicyTolerance=mild，而非 no_spicy 硬约束。"""
    intent = parse_meal_intent("不要太辣，能吃一点辣。", [])

    assert "no_spicy" not in intent.get("dietConstraints", [])
    assert intent.get("spicyTolerance") == "mild"
    assert "mild_spicy" in _strong_types(intent)
    assert "diet_no_spicy" not in _hard_types(intent)


def test_bie_tai_la_is_mild_not_no_spicy():
    """'别太辣'应解析为 mild，而非 no_spicy。"""
    intent = parse_meal_intent("别太辣就行。", [])

    assert "no_spicy" not in intent.get("dietConstraints", [])
    assert intent.get("spicyTolerance") == "mild"
    assert "mild_spicy" in _strong_types(intent)


def test_wei_la_jiu_xing_is_mild():
    """'微辣就行'应解析为 mild。"""
    intent = parse_meal_intent("微辣就行，不要太辣。", [])

    assert "no_spicy" not in intent.get("dietConstraints", [])
    assert intent.get("spicyTolerance") == "mild"


def test_mild_spicy_triggers_mild_spicy_constraint():
    """spicyTolerance=mild 应在 constraint_profile 中产生 mild_spicy 强偏好。"""
    intent = parse_meal_intent("不是不能吃辣，只是不想太辣。", [])
    profile = intent.get("constraintProfile") or build_constraint_profile(intent)

    strong_types = {item["type"] for item in profile.get("strongPreferences", [])}
    assert "mild_spicy" in strong_types

    # 不应在硬约束中出现 diet_no_spicy
    hard_types = {item["type"] for item in profile.get("hardConstraints", [])}
    assert "diet_no_spicy" not in hard_types


def test_mild_spicy_restaurant_evaluation_is_feasible_or_risky():
    """mild偏好下，有微辣/中辣选择的餐厅不应被判定为 infeasible。"""
    from services.constraint_engine import evaluate_candidate_feasibility

    restaurant = {
        "id": "r_mild_test",
        "name": "微辣测试店",
        "cuisine": "中餐-川菜",
        "avgPrice": 80,
        "noSpicyOptions": "medium",
        "spicyRisk": "medium",
        "recommendedDishes": [
            {"name": "宫保鸡丁", "dishName": "宫保鸡丁", "spicyLevel": "mild", "avoidFor": []},
            {"name": "回锅肉", "dishName": "回锅肉", "spicyLevel": "medium", "avoidFor": []},
            {"name": "水煮鱼", "dishName": "水煮鱼", "spicyLevel": "hot", "avoidFor": ["no_spicy"]},
        ],
        "riskyDishes": [],
    }

    intent = parse_meal_intent("不要太辣，能吃一点。", [])
    feasibility = evaluate_candidate_feasibility(restaurant, intent)

    assert feasibility["status"] in {"feasible", "risky"}
    assert feasibility["status"] != "infeasible"


def test_true_no_spicy_still_infeasible_at_spicy_restaurant():
    """真正的'不能吃辣'仍应对高辣餐厅判定为 infeasible。"""
    from services.constraint_engine import evaluate_candidate_feasibility

    restaurant = {
        "id": "r_hot_test",
        "name": "重辣测试店",
        "cuisine": "中餐-川菜",
        "avgPrice": 80,
        "noSpicyOptions": "low",
        "spicyRisk": "high",
        "recommendedDishes": [
            {"name": "辣子鸡", "dishName": "辣子鸡", "spicyLevel": "hot", "avoidFor": ["no_spicy"]},
            {"name": "水煮鱼", "dishName": "水煮鱼", "spicyLevel": "hot", "avoidFor": ["no_spicy"]},
            {"name": "麻婆豆腐", "dishName": "麻婆豆腐", "spicyLevel": "medium", "avoidFor": ["no_spicy"]},
        ],
        "riskyDishes": [],
    }

    intent = parse_meal_intent("有不吃辣的人。", [])
    feasibility = evaluate_candidate_feasibility(restaurant, intent)

    assert feasibility["status"] == "infeasible"


def test_mild_spicy_semantic_warning_present():
    """'不要太辣'应产生语义警告，说明是降低辣度而非完全不吃辣。"""
    intent = parse_meal_intent("别太辣就行。", [])
    warnings = intent.get("semanticWarnings", [])
    assert any("降低辣度" in w or "不是完全不能吃辣" in w for w in warnings)
