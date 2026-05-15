# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from services.constraint_engine import build_constraint_profile
from services.intent_parser import parse_meal_intent


def _types(profile, bucket):
    return {item["type"] for item in profile[bucket]}


def test_budget_upper_bound_is_hard_but_lower_bound_is_not():
    upper = parse_meal_intent("人均100以内，别太贵。")
    lower = parse_meal_intent("人均100以上，想吃好一点。")

    assert "budget_strict" in _types(build_constraint_profile(upper), "hardConstraints")
    assert "budget_strict" not in _types(build_constraint_profile(lower), "hardConstraints")
    assert "premium_preferred" in _types(build_constraint_profile(lower), "strongPreferences")


def test_no_limit_budget_is_not_hard_constraint():
    intent = parse_meal_intent("多贵都没关系，好吃就行。")

    profile = build_constraint_profile(intent)
    assert "budget_strict" not in _types(profile, "hardConstraints")
    assert "taste_first" in _types(profile, "strongPreferences")


def test_diet_and_wait_constraints_are_hard():
    intent = parse_meal_intent("四个人聚餐，一个不吃辣，大家都不想排队。")

    profile = build_constraint_profile(intent)
    hard = _types(profile, "hardConstraints")
    assert "diet_no_spicy" in hard
    assert "no_queue" in hard
    assert "wait_limit" in hard


def test_photo_is_soft_preference_when_requested():
    intent = parse_meal_intent("想找适合拍照的店，环境要好。")

    profile = build_constraint_profile(intent)
    assert "environment_good" in _types(profile, "strongPreferences")
    assert "photo_friendly" in _types(profile, "softPreferences")
