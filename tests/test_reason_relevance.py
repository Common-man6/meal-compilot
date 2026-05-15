# -*- coding: utf-8 -*-
import asyncio
import json
import os
from pathlib import Path

os.environ.setdefault("LLM_MODE", "rule_only")
os.environ.setdefault("LLM_ENABLE", "false")

from app import _slim_api_response
from services import agent as agent_module
from services.reason_filter import select_relevant_reasons


REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = REPO_ROOT / "data" / "restaurants.json"

PRICE_WORDS = ["性价比", "划算", "便宜", "价格友好", "预算合适"]


def _restaurants():
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))["restaurants"]


def _run_decide(user_input: str) -> dict:
    agent_module._agent.llm_available = False
    agent_module._agent.llm_mode = "rule_only"
    return _slim_api_response(
        asyncio.run(
            agent_module.decide_meal(
                user_input=user_input,
                selected_tags=[],
                restaurants=_restaurants(),
            )
        )
    )


def _join_text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(_join_text(item) for item in value)
    if isinstance(value, dict):
        return "\n".join(_join_text(item) for item in value.values())
    return ""


def _core_reason_text(result: dict) -> str:
    return "\n".join(
        [
            _join_text(result.get("finalDecision", {}).get("whyThisOne", [])),
            _join_text(result.get("finalDecision", {}).get("tradeOffs", [])),
            _join_text(result.get("evidenceCards", {}).get("recommendationEvidence", [])),
        ]
    )


def _contains_any(text: str, words: list[str]) -> bool:
    return any(word in text for word in words)


def test_price_insensitive_taste_first_no_queue_does_not_lead_with_value():
    result = _run_decide("一个人吃，多贵都没关系，好吃就行，不排队。")

    intent = result["mealIntent"]
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["priceSensitivity"] == "low"

    core_text = _core_reason_text(result)
    assert not _contains_any(core_text, PRICE_WORDS)

    matched = 0
    for words in [
        ["一人食", "点菜负担"],
        ["口味", "味道", "好吃", "食材", "出品"],
        ["稳定", "不翻车", "踩雷"],
        ["等待", "排队", "等位"],
    ]:
        if _contains_any(core_text, words):
            matched += 1
    assert matched >= 2


def test_price_insensitive_low_friction_no_queue_does_not_lead_with_value():
    result = _run_decide("我一个人吃，吃多贵的都没事，心情不好，所以不想排队等太久。")

    assert result["mealIntent"]["decisionBurden"] == "low_friction"
    core_text = _core_reason_text(result)
    assert not _contains_any(core_text, PRICE_WORDS)

    matched = 0
    for words in [
        ["省心", "少折腾"],
        ["稳定", "不翻车", "踩雷"],
        ["等待", "排队", "等位"],
    ]:
        if _contains_any(core_text, words):
            matched += 1
    assert matched >= 2


def test_value_reason_allowed_when_user_is_price_sensitive():
    result = _run_decide("一个人吃，便宜点就行。")

    assert result["mealIntent"]["budgetIntent"] == "value_first"
    assert result["mealIntent"]["priceSensitivity"] == "high"
    assert _contains_any(_core_reason_text(result), ["性价比", "价格", "人均", "预算"])


def test_taste_only_does_not_lead_with_service_or_value():
    result = _run_decide("我只关心味道，服务差点没关系，不想去网红店。")

    core_text = _core_reason_text(result)
    assert _contains_any(core_text, ["口味", "味道", "食材", "出品", "稳定"])
    assert "服务" not in core_text
    assert not _contains_any(core_text, PRICE_WORDS)


def test_date_flexible_budget_does_not_lead_with_value():
    result = _run_decide("约会，贵点可以，环境好一点，别排队。")

    core_text = _core_reason_text(result)
    assert _contains_any(core_text, ["环境", "约会", "等待", "排队", "稳定"])
    assert not _contains_any(core_text, PRICE_WORDS)


def test_service_tolerated_is_not_core_reason():
    result = _run_decide("好吃就行，服务差点没关系。")

    core_text = _core_reason_text(result)
    assert _contains_any(core_text, ["口味", "味道", "食材", "出品", "稳定"])
    assert "服务" not in core_text


def test_photo_tolerated_is_filtered_by_relevance_selector():
    meal_intent = {
        "priorityAspects": ["taste"],
        "tastePriorityLevel": "dominant",
        "toleratedWeaknesses": ["photo"],
        "photoNeed": "none",
        "budgetIntent": "unknown",
        "priceSensitivity": "medium",
    }
    selected = select_relevant_reasons(
        {},
        meal_intent,
        [
            "拍照出片评分 4.9，适合打卡",
            "口味评分 4.8，出品稳定",
        ],
        max_core=3,
    )

    core_text = _join_text(selected["coreReasons"])
    secondary_text = _join_text(selected["secondaryReasons"])
    assert "口味" in core_text
    assert "拍照" not in core_text
    assert "拍照" in secondary_text
