# -*- coding: utf-8 -*-
import os

os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.intent_parser import parse_meal_intent


client = TestClient(app)


def _hard_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}


def _strong_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["strongPreferences"]}


def test_walking_ten_minutes_sets_distance_constraint():
    intent = parse_meal_intent("想吃湘菜，走路10分钟以内。", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 10
    assert "distance_limit" in _hard_types(intent)


def test_walking_chinese_number_sets_distance_constraint():
    intent = parse_meal_intent("走路十分钟以内。", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 10
    assert "distance_limit" in _hard_types(intent)


def test_far_is_ok_does_not_create_distance_limit():
    intent = parse_meal_intent("远点也行，只要好吃。", [])

    assert intent["distanceConcerned"] is False
    assert intent["distanceToleranceMinutes"] is None
    assert "distance_limit" not in _hard_types(intent)


def test_decide_with_walking_limit_returns_or_explains_distance_scope():
    response = client.post(
        "/api/decide",
        json={"userInput": "想吃湘菜，走路10分钟以内。", "selectedTags": []},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["mealIntent"]["distanceConcerned"] is True
    assert data["mealIntent"]["distanceToleranceMinutes"] == 10

    top_distance = data["topRecommendation"].get("distanceMinutes")
    if isinstance(top_distance, (int, float)) and top_distance > 10:
        satisfaction = data.get("constraintSatisfaction", {})
        assert satisfaction.get("warnings") or satisfaction.get("violated")


def test_worth_waiting_does_not_create_distance_limit():
    """'值得等'不应触发距离约束——它是等待相关语义，不是距离相关。"""
    intent = parse_meal_intent("值得等的好吃的店。", [])

    assert "distance_limit" not in _hard_types(intent)
    assert intent.get("distanceConcerned") is not True
    assert intent.get("distanceToleranceMinutes") is None


def test_worth_going_far_does_create_distance_tolerance():
    """'值得跑远'应设置较高的距离容忍但不设为 distanceConcerned。"""
    intent = parse_meal_intent("值得跑远去吃的好店。", [])

    assert intent.get("distanceToleranceMinutes") is not None
    assert intent.get("distanceToleranceMinutes", 0) >= 30
    assert intent.get("distanceConcerned") is False
    assert "distance_limit" not in _hard_types(intent)


def test_farther_is_acceptable_does_not_create_hard_distance_limit():
    intent = parse_meal_intent("可以远一点，值得跑远去吃的", [])

    assert intent["distanceConcerned"] is False
    assert intent["distanceToleranceMinutes"] >= 30
    assert "distance_limit" not in _hard_types(intent)
    assert intent["tastePriorityLevel"] in {"high", "dominant"}


def test_twenty_minutes_before_walking_sets_distance_limit():
    intent = parse_meal_intent("不远不近，大概20分钟走路能到就行", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 20
    assert intent["locationPreference"] == "walking"
    assert intent["waitToleranceMinutes"] is None
    assert "distance_limit" in _hard_types(intent)


def test_walking_limit_keeps_cuisine_constraint():
    intent = parse_meal_intent("走路10分钟以内，想吃湘菜", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 10
    assert "中餐-湘菜" in intent["cuisinePreference"]
    assert "cuisine_required" in _hard_types(intent)
    assert "distance_limit" in _hard_types(intent)


def test_farther_is_ok_keeps_taste_first_without_distance_hard_constraint():
    intent = parse_meal_intent("远点也行，只要真的好吃", [])

    assert intent["distanceConcerned"] is False
    assert "distance_limit" not in _hard_types(intent)
    assert intent["tastePriorityLevel"] in {"medium", "high", "dominant"}
    assert "taste" in intent["priorityAspects"]


def test_arrival_time_limit_coexists_with_no_queue():
    intent = parse_meal_intent("现在就吃，好吃点，但不想排队，最好20分钟内到店", [])

    assert intent["distanceConcerned"] is True
    assert intent["distanceToleranceMinutes"] == 20
    assert "long_queue" in intent["avoidRisks"]
    assert intent["waitToleranceMinutes"] is not None
    assert "distance_limit" in _hard_types(intent)
    assert "no_queue" in _hard_types(intent)
