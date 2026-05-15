# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from services.constraint_engine import build_constraint_profile
from services.agent import _merge_intents
from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile


def _hard_types(intent):
    profile = intent.get("constraintProfile") or build_constraint_profile(intent)
    return {item["type"] for item in profile["hardConstraints"]}


def test_budget_upper_bound_sets_budget_max_only():
    intent = parse_meal_intent("人均100以内，别太贵。")

    assert intent["budgetMax"] == 100
    assert intent["budgetMin"] is None
    assert intent["budgetTarget"] is None
    assert intent["budgetIntent"] == "strict_limit"
    assert intent["priceSensitivity"] == "high"
    assert "budget_strict" in _hard_types(intent)


def test_budget_upper_priority_survives_llm_value_first_merge():
    rule_intent = parse_meal_intent("人均100以内，别太贵。")
    llm_intent = {
        "budgetMax": 100,
        "budgetIntent": "value_first",
        "priceSensitivity": "high",
        "budgetFlexibility": "low",
        "priorityAspects": ["value"],
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均100以内，别太贵。")

    assert merged["budgetMax"] == 100
    assert merged["budgetIntent"] == "strict_limit"
    assert merged["priceSensitivity"] == "high"
    assert "budget_strict" in _hard_types(merged)


def test_budget_lower_bound_never_becomes_budget_max():
    intent = parse_meal_intent("人均100以上，想吃好一点。")

    assert intent["budgetMin"] == 100
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"lower_bound", "premium_preferred"}
    assert intent["priceSensitivity"] != "high"
    assert "budget_strict" not in _hard_types(intent)


def test_budget_at_least_and_not_too_plain_is_premium_preferred():
    intent = parse_meal_intent("至少100，别太寒酸。")

    assert intent["budgetMin"] == 100
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"lower_bound", "premium_preferred"}
    assert "budget_strict" not in _hard_types(intent)


def test_budget_target_around_is_not_strict_ceiling():
    intent = parse_meal_intent("人均100左右，环境别太差。")

    assert intent["budgetTarget"] == 100
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] == "target_around"
    assert intent["budgetRange"]["min"] == 80
    assert intent["budgetRange"]["max"] == 120
    assert "budget_strict" not in _hard_types(intent)


def test_budget_range_sets_min_and_max_with_range_intent():
    intent = parse_meal_intent("人均100到150都可以。")

    assert intent["budgetMin"] == 100
    assert intent["budgetMax"] == 150
    assert intent["budgetRange"] == {"min": 100, "max": 150}
    assert intent["budgetIntent"] == "range"
    assert "budget_strict" in _hard_types(intent)


def test_no_limit_price_does_not_create_fake_budget_or_value_reason():
    intent = parse_meal_intent("多贵都没关系，好吃就行。")
    weights = build_weight_profile(intent)["weights"]

    assert intent["budgetMax"] is None
    assert intent["budgetMin"] is None
    assert intent["budgetTarget"] is None
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["priceSensitivity"] == "low"
    assert intent["tastePriorityLevel"] in {"dominant", "high"}
    assert "value" not in intent["priorityAspects"]
    assert weights["taste_score"] > weights["budget_match"]
    assert "budget_strict" not in _hard_types(intent)


def test_value_first_without_number_does_not_invent_budget_max():
    intent = parse_meal_intent("一个人吃，便宜点就行。")

    assert intent["scene"] == "solo"
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] == "value_first"
    assert intent["priceSensitivity"] == "high"
    assert "value" in intent["priorityAspects"]
