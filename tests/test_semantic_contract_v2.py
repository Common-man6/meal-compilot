# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.intent_parser import parse_meal_intent
from services.replan import _fallback_replan_delta


def _hard_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["hardConstraints"]}


def _strong_types(intent):
    return {item["type"] for item in intent["constraintProfile"]["strongPreferences"]}


def test_solo_no_limit_taste_first_no_queue_contract():
    intent = parse_meal_intent("一个人吃，多贵都没关系，好吃就行，不排队。")

    assert intent["scene"] == "solo"
    assert intent["sceneLabel"] == "一人食"
    assert intent["partySize"] == 1
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["priceSensitivity"] == "low"
    assert intent["tastePriorityLevel"] == "dominant"
    assert intent["needsPlanB"] is True
    assert {"no_queue", "wait_limit"} <= _hard_types(intent)
    assert "budget_strict" not in _hard_types(intent)
    assert "随便吃吃" not in intent["mealIntentDisplay"]["summary"]


def test_planned_taste_first_flexible_budget_contract():
    intent = parse_meal_intent("周末想找一家特别好吃的店，贵点没关系，可以提前安排。")

    assert intent["diningTimingIntent"] == "planned"
    assert intent["timeFlexibility"] == "high"
    assert intent["queueMitigationAccepted"] is True
    assert intent["budgetIntent"] in {"flexible", "no_limit"}
    assert intent["priceSensitivity"] == "low"
    assert intent["tastePriorityLevel"] in {"high", "dominant"}
    assert "taste_first" in _strong_types(intent)
    assert "budget_strict" not in _hard_types(intent)


def test_eat_now_no_queue_contract():
    intent = parse_meal_intent("现在就吃，好吃点，但不想排队。")

    assert intent["diningTimingIntent"] == "eat_now"
    assert intent["timeFlexibility"] == "low"
    assert intent["queueMitigationAccepted"] is False
    assert intent["needsPlanB"] is True
    assert {"no_queue", "wait_limit"} <= _hard_types(intent)


def test_taste_only_service_tolerated_and_no_hype_contract():
    intent = parse_meal_intent("我只关心味道，服务差点没关系，不想去网红店。")

    assert intent["tastePriorityLevel"] == "dominant"
    assert "service" in intent["toleratedWeaknesses"]
    assert "influencer_hype" in intent["avoidRisks"]
    assert "not_influencer_hype" in _strong_types(intent)


def test_photo_removed_when_user_says_taste_only():
    intent = parse_meal_intent("不考虑拍照，只看味道。")

    assert intent["photoNeed"] == "none"
    assert "photo" in intent["toleratedWeaknesses"]
    assert intent["tastePriorityLevel"] == "dominant"
    assert "photo_friendly" not in {item["type"] for item in intent["constraintProfile"]["softPreferences"]}


def test_flexible_browse_for_later_contract():
    intent = parse_meal_intent("先看看有没有值得周末去吃的店，不急。")

    assert intent["diningTimingIntent"] in {"flexible", "planned"}
    assert intent["timeFlexibility"] == "high"
    assert intent["queueMitigationAccepted"] is True


def test_replan_no_spicy_delta_adds_constraint_operation():
    delta = _fallback_replan_delta("多了一个不吃辣的人。", {}, None)

    assert delta["replanType"] == "constraint_update"
    assert any(
        op.get("op") == "add_constraint"
        and op.get("field") == "dietConstraints"
        and op.get("value") == "no_spicy"
        for op in delta["operations"]
    )


def test_seafood_allergy_becomes_hard_constraint():
    intent = parse_meal_intent("有人海鲜过敏。")

    assert "allergy_seafood" in intent["dietConstraints"]
    assert "seafood_allergy" in _hard_types(intent)


def test_decide_keeps_old_contract_and_exposes_v2_fields():
    client = TestClient(app)
    response = client.post(
        "/api/decide",
        json={"userInput": "人均100以上，想吃好一点。", "selectedTags": []},
    )
    assert response.status_code == 200
    data = response.json()
    for field in [
        "mealIntent",
        "weightProfile",
        "platformRanking",
        "decisionRanking",
        "topRecommendation",
        "dishAdvice",
        "planB",
        "finalDecision",
        "waitWorthAdvice",
        "dataDisclaimer",
    ]:
        assert field in data
    assert data["mealIntent"]["budgetMin"] == 100
    assert data["mealIntent"]["budgetMax"] is None
    assert data["mealIntent"]["budgetIntent"] in {"lower_bound", "premium_preferred"}
