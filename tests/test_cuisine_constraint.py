from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import (
    build_constraint_profile,
    evaluate_candidate_feasibility,
    normalize_cuisine_name,
)
from services.intent_parser import parse_meal_intent


client = TestClient(app)


def _is_cuisine(rest: dict, expected: str) -> bool:
    cuisine = normalize_cuisine_name(rest.get("cuisine")) or rest.get("cuisine")
    tags = [normalize_cuisine_name(tag) or tag for tag in rest.get("tags", [])]
    return cuisine == expected or expected in tags


def test_explicit_hunan_cuisine_becomes_hard_constraint():
    intent = parse_meal_intent("想吃湘菜，多贵都行，好吃就行。", [])

    hard_types = {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}
    assert intent["cuisinePreference"] == ["中餐-湘菜"]
    assert "cuisine_required" in hard_types
    assert "budget_strict" not in hard_types

    response = client.post(
        "/api/decide",
        json={"userInput": "想吃湘菜，多贵都行，好吃就行。", "selectedTags": []},
    )
    assert response.status_code == 200
    data = response.json()
    assert _is_cuisine(data["topRecommendation"], "中餐-湘菜")
    assert not data["constraintSatisfaction"]["violated"]
    assert any(item["type"] == "cuisine_required" for item in data["constraintSatisfaction"]["satisfied"])


def test_hunan_cuisine_with_no_queue_still_stays_in_target_cuisine():
    response = client.post(
        "/api/decide",
        json={"userInput": "想吃湘菜，不想排队。", "selectedTags": []},
    )
    assert response.status_code == 200
    data = response.json()
    assert _is_cuisine(data["topRecommendation"], "中餐-湘菜")
    assert data["mealIntent"]["cuisinePreference"] == ["中餐-湘菜"]


def test_spicy_style_is_not_forced_to_hunan_cuisine():
    intent = parse_meal_intent("想吃辣，越辣越好。", [])
    hard_types = {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}

    assert intent["cuisinePreference"] == []
    assert "cuisine_required" not in hard_types


def test_hunan_synonym_normalizes_to_xiang_cuisine():
    intent = parse_meal_intent("今天想吃湖南菜。", [])
    hard_types = {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}

    assert intent["cuisinePreference"] == ["中餐-湘菜"]
    assert "cuisine_required" in hard_types


def test_non_target_cuisine_is_infeasible_when_cuisine_required():
    intent = {"cuisinePreference": ["湖南菜"]}
    intent["constraintProfile"] = build_constraint_profile(intent)
    restaurant = {"id": "x1", "name": "测试江浙店", "cuisine": "中餐-江浙菜", "tags": []}

    feasibility = evaluate_candidate_feasibility(restaurant, intent)

    assert feasibility["status"] == "infeasible"
    assert any(v["type"] == "cuisine_required" for v in feasibility["hardViolations"])


def test_plan_b_prefers_same_cuisine_when_required():
    response = client.post(
        "/api/decide",
        json={"userInput": "想吃湘菜，不想排队。", "selectedTags": []},
    )
    data = response.json()
    plan_b = data.get("planB")
    if plan_b:
        restaurant = plan_b["restaurant"]
        assert _is_cuisine(restaurant, "中餐-湘菜") or any(
            "同菜系" in text or "兜底" in text
            for text in plan_b.get("constraintGuarantees", [])
        )

