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


# ============================================================
# A05/A10: 预算范围保护 — LLM 合并阶段不可降级规则解析的 range
# ============================================================

def test_budget_range_survives_llm_flexible_overwrite():
    """A05: LLM 返回 flexible 不应覆盖规则解析的预算范围。"""
    rule_intent = parse_meal_intent("人均100到150都可以。")
    assert rule_intent["budgetIntent"] == "range"
    assert rule_intent["budgetMin"] == 100
    assert rule_intent["budgetMax"] == 150

    llm_intent = {
        "budgetMax": None,
        "budgetMin": None,
        "budgetIntent": "flexible",
        "priceSensitivity": "low",
        "budgetFlexibility": "high",
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均100到150都可以。")

    assert merged["budgetIntent"] == "range"
    assert merged["budgetMin"] == 100
    assert merged["budgetMax"] == 150
    assert merged["budgetRange"] == {"min": 100, "max": 150}


def test_budget_range_survives_llm_no_limit_overwrite():
    """A10: LLM 返回 no_limit 不应覆盖规则解析的预算范围。"""
    rule_intent = parse_meal_intent("人均80到120之间。")
    assert rule_intent["budgetIntent"] == "range"

    llm_intent = {
        "budgetIntent": "no_limit",
        "priceSensitivity": "low",
        "budgetFlexibility": "high",
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均80到120之间。")

    assert merged["budgetIntent"] == "range"
    assert merged["budgetMin"] == 80
    assert merged["budgetMax"] == 120


def test_budget_range_survives_llm_value_first_overwrite():
    """LLM 返回 value_first 不应覆盖规则解析的预算范围。"""
    rule_intent = parse_meal_intent("人均100到150都可以。")

    llm_intent = {
        "budgetIntent": "value_first",
        "priceSensitivity": "high",
        "budgetFlexibility": "low",
        "priorityAspects": ["value"],
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均100到150都可以。")

    assert merged["budgetIntent"] == "range"
    assert merged["budgetMin"] == 100
    assert merged["budgetMax"] == 150


def test_budget_range_survives_llm_unknown_overwrite():
    """LLM 返回 unknown 不应覆盖规则解析的预算范围。"""
    rule_intent = parse_meal_intent("预算200到300。")
    assert rule_intent["budgetIntent"] == "range"

    llm_intent = {
        "budgetIntent": "unknown",
        "priceSensitivity": "medium",
    }

    merged = _merge_intents(rule_intent, llm_intent, "预算200到300。")

    assert merged["budgetIntent"] == "range"
    assert merged["budgetMin"] == 200
    assert merged["budgetMax"] == 300


def test_budget_strict_limit_survives_llm_flexible_overwrite():
    """严格预算上限也不应被 LLM 的 flexible 覆盖。"""
    rule_intent = parse_meal_intent("人均100以内，别太贵。")
    assert rule_intent["budgetIntent"] == "strict_limit"
    assert rule_intent["budgetMax"] == 100

    llm_intent = {
        "budgetMax": None,
        "budgetIntent": "flexible",
        "priceSensitivity": "low",
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均100以内，别太贵。")

    assert merged["budgetMax"] == 100
    assert merged["budgetIntent"] == "strict_limit"


def test_budget_range_price_sensitivity_not_overwritten_by_llm():
    """预算范围的 priceSensitivity 不应被 LLM 的模糊意图降级。"""
    rule_intent = parse_meal_intent("人均100到150都可以。")

    llm_intent = {
        "budgetIntent": "no_limit",
        "priceSensitivity": "low",
        "budgetFlexibility": "high",
    }

    merged = _merge_intents(rule_intent, llm_intent, "人均100到150都可以。")

    # priceSensitivity 和 budgetFlexibility 应保持与 range 一致
    assert merged["priceSensitivity"] != "low"
    assert merged["budgetFlexibility"] != "high"
