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
