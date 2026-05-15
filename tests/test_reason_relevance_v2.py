# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from services.reason_filter import select_relevant_reasons


def _join_text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(_join_text(item) for item in value)
    if isinstance(value, dict):
        return "\n".join(_join_text(item) for item in value.values())
    return ""


def test_lower_bound_budget_does_not_allow_value_as_core_reason():
    meal_intent = {
        "budgetIntent": "lower_bound",
        "budgetMin": 100,
        "budgetMax": None,
        "priceSensitivity": "medium",
        "priorityAspects": ["taste"],
        "tastePriorityLevel": "high",
        "toleratedWeaknesses": [],
        "photoNeed": "none",
    }
    selected = select_relevant_reasons(
        {},
        meal_intent,
        [
            "人均更划算，性价比不错。",
            "味道更稳，食材和出品更可靠。",
        ],
        max_core=3,
    )

    core_text = _join_text(selected["coreReasons"])
    secondary_text = _join_text(selected["secondaryReasons"])
    assert "味道" in core_text or "食材" in core_text
    assert "性价比" not in core_text
    assert "性价比" in secondary_text


def test_no_limit_taste_first_filters_price_reason():
    meal_intent = {
        "budgetIntent": "no_limit",
        "priceSensitivity": "low",
        "budgetFlexibility": "high",
        "priorityAspects": ["taste", "ingredient", "consistency"],
        "tastePriorityLevel": "dominant",
        "toleratedWeaknesses": ["price"],
        "photoNeed": "none",
        "avoidRisks": ["long_queue"],
    }
    selected = select_relevant_reasons(
        {},
        meal_intent,
        [
            "价格友好，性价比不错。",
            "味道稳定，招牌菜不容易踩雷。",
            "等待更可控。",
        ],
        max_core=3,
    )

    core_text = _join_text(selected["coreReasons"])
    assert "性价比" not in core_text
    assert "味道" in core_text
    assert "等待" in core_text
