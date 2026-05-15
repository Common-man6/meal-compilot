# -*- coding: utf-8 -*-
"""Intent-aware filtering for user-facing recommendation reasons.

This module only selects and orders explanation text. It never changes scores,
rankings, restaurant candidates, or meal intent parsing.
"""
from __future__ import annotations

from typing import Any, Iterable


PRICE_KEYWORDS = (
    "性价比", "划算", "便宜", "价格友好", "价格亲民", "价格适中",
    "预算合适", "预算", "人均", "不贵", "实惠", "价格",
)
SERVICE_KEYWORDS = ("服务", "态度", "上菜")
ENVIRONMENT_KEYWORDS = ("环境", "氛围", "安静", "体面", "约会", "商务")
PHOTO_KEYWORDS = ("拍照", "出片", "打卡", "颜值", "网红")
TASTE_KEYWORDS = (
    "味道", "口味", "好吃", "食材", "出品", "稳定", "招牌",
    "菜", "不翻车", "踩雷", "靠谱", "一致",
)
WAIT_KEYWORDS = ("排队", "等位", "等待", "不用等", "低等待", "等太久")
SOLO_KEYWORDS = ("一人食", "一个人", "独自", "点菜负担", "单人")
RISK_KEYWORDS = ("风险", "踩雷", "翻车", "预制", "网红", "溢价", "不稳定", "卫生")

HARD_RISK_KEYWORDS = WAIT_KEYWORDS + ("过敏", "不吃辣", "吃素", "卫生", "没位置", "不开")


def is_price_sensitive_intent(meal_intent: dict[str, Any]) -> bool:
    """Return True when price/value should be allowed as a primary reason."""
    budget_intent = meal_intent.get("budgetIntent")
    price_sensitivity = meal_intent.get("priceSensitivity")
    priorities = set(meal_intent.get("priorityAspects") or [])
    explicit = set(meal_intent.get("explicitConstraints") or [])
    return (
        budget_intent in {"strict_limit", "value_first", "range"}
        or price_sensitivity == "high"
        or "value" in priorities
        or "budget" in explicit
    )


def is_price_insensitive_intent(meal_intent: dict[str, Any]) -> bool:
    """Return True when price should not be promoted as a core selling point."""
    return (
        meal_intent.get("budgetIntent") in {"no_limit", "flexible", "lower_bound", "premium_preferred"}
        or meal_intent.get("priceSensitivity") == "low"
        or meal_intent.get("budgetFlexibility") == "high"
    )


def classify_reason(text: str) -> set[str]:
    categories: set[str] = set()
    if _has_any(text, PRICE_KEYWORDS):
        categories.add("price")
    if _has_any(text, SERVICE_KEYWORDS):
        categories.add("service")
    if _has_any(text, ENVIRONMENT_KEYWORDS):
        categories.add("environment")
    if _has_any(text, PHOTO_KEYWORDS):
        categories.add("photo")
    if _has_any(text, TASTE_KEYWORDS):
        categories.add("taste")
    if _has_any(text, WAIT_KEYWORDS):
        categories.add("wait")
    if _has_any(text, SOLO_KEYWORDS):
        categories.add("solo")
    if _has_any(text, RISK_KEYWORDS):
        categories.add("risk")
    return categories


def select_relevant_reasons(
    candidate: dict[str, Any] | None,
    meal_intent: dict[str, Any],
    raw_reasons: Iterable[str],
    max_core: int = 5,
) -> dict[str, list[str]]:
    """Split explanation text into core, secondary, risk, and advanced buckets."""
    unique_reasons = _dedupe([r for r in raw_reasons if isinstance(r, str) and r.strip()])

    scored: list[tuple[int, str]] = []
    secondary: list[str] = []
    risk_notes: list[str] = []
    advanced: list[str] = []

    for reason in unique_reasons:
        text = reason.strip()
        if _is_hard_risk(text):
            risk_notes.append(text)
            continue

        if not _allowed_as_core(text, meal_intent):
            secondary.append(text)
            continue

        score = _reason_score(text, meal_intent)
        if score > 0:
            scored.append((score, text))
        else:
            advanced.append(text)

    scored.sort(key=lambda item: item[0], reverse=True)
    core = [text for _, text in scored[:max_core]]

    for generated in _synthesized_core_reasons(candidate or {}, meal_intent):
        if len(core) >= max_core:
            break
        if generated not in core and generated not in secondary and generated not in risk_notes:
            core.append(generated)

    return {
        "coreReasons": core[:max_core],
        "secondaryReasons": _dedupe(secondary),
        "riskNotes": _dedupe(risk_notes),
        "advancedReasons": _dedupe(advanced),
    }


def filter_trade_offs(
    trade_offs: Iterable[str],
    meal_intent: dict[str, Any],
    max_items: int = 5,
) -> list[str]:
    """Keep trade-off text relevant to the current intent."""
    kept: list[str] = []
    for text in _dedupe([t for t in trade_offs if isinstance(t, str) and t.strip()]):
        categories = classify_reason(text)
        if "price" in categories and is_price_insensitive_intent(meal_intent):
            # Price can appear as a sacrifice ("not the cheapest"), but not as a gain.
            if any(marker in text for marker in ("不是最便宜", "不强调性价比", "价格不是主要")):
                kept.append(text)
            continue
        if "service" in categories and _tolerates(meal_intent, "service"):
            continue
        if "environment" in categories and _tolerates(meal_intent, "environment"):
            continue
        if "photo" in categories and (_tolerates(meal_intent, "photo") or _photo_is_irrelevant(meal_intent)):
            continue
        kept.append(text)
    return kept[:max_items]


def _reason_score(text: str, meal_intent: dict[str, Any]) -> int:
    categories = classify_reason(text)
    priorities = set(meal_intent.get("priorityAspects") or [])
    avoid_risks = set(meal_intent.get("avoidRisks") or [])
    score = 0

    if categories & {"taste"} and (
        meal_intent.get("tastePriorityLevel") in {"dominant", "high"}
        or priorities & {"taste", "ingredient", "consistency"}
    ):
        score += 7
    if "wait" in categories and (
        "long_queue" in avoid_risks
        or _safe_number(meal_intent.get("waitToleranceMinutes"), 999) <= 20
    ):
        score += 7
    if categories & {"risk", "taste"} and meal_intent.get("decisionBurden") == "low_friction":
        score += 5
    if "solo" in categories and meal_intent.get("scene") == "solo":
        score += 4
    if "environment" in categories and (
        "environment" in priorities or meal_intent.get("scene") in {"date", "business"}
    ):
        score += 4
    if "service" in categories and (
        "service" in priorities or meal_intent.get("scene") == "business"
    ):
        score += 3
    if "photo" in categories and (
        "photo" in priorities or meal_intent.get("photoNeed") in {"medium", "high"}
    ):
        score += 3
    if "price" in categories and is_price_sensitive_intent(meal_intent):
        score += 5

    if "price" in categories and is_price_insensitive_intent(meal_intent):
        score -= 8
    if "service" in categories and _tolerates(meal_intent, "service"):
        score -= 6
    if "environment" in categories and _tolerates(meal_intent, "environment"):
        score -= 6
    if "photo" in categories and (_tolerates(meal_intent, "photo") or _photo_is_irrelevant(meal_intent)):
        score -= 6
    return score


def _allowed_as_core(text: str, meal_intent: dict[str, Any]) -> bool:
    categories = classify_reason(text)
    if "price" in categories and not is_price_sensitive_intent(meal_intent):
        return False
    if "price" in categories and is_price_insensitive_intent(meal_intent):
        return False
    if "service" in categories and _tolerates(meal_intent, "service"):
        return False
    if "environment" in categories and _tolerates(meal_intent, "environment"):
        return False
    if "photo" in categories and (_tolerates(meal_intent, "photo") or _photo_is_irrelevant(meal_intent)):
        return False
    return True


def _synthesized_core_reasons(candidate: dict[str, Any], meal_intent: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    priorities = set(meal_intent.get("priorityAspects") or [])
    avoid_risks = set(meal_intent.get("avoidRisks") or [])

    if meal_intent.get("scene") == "solo":
        reasons.append("这次是一人食，优先选择点菜负担低、吃起来更省心的方案。")
    if meal_intent.get("tastePriorityLevel") in {"dominant", "high"} or priorities & {"taste", "ingredient", "consistency"}:
        reasons.append("你这次更重视好吃和稳定，核心理由会优先看口味、食材和出品稳定性。")
    if "long_queue" in avoid_risks or _safe_number(meal_intent.get("waitToleranceMinutes"), 999) <= 20:
        reasons.append("你不想排队，所以等待更可控是这次拍板的重要理由。")
    if meal_intent.get("decisionBurden") == "low_friction":
        reasons.append("你这次更需要省心、少折腾，系统会优先避开容易踩雷的选择。")
    if is_price_insensitive_intent(meal_intent):
        reasons.append("价格不是主要限制，因此核心理由会优先看体验、口味和稳定性。")
    return reasons


def _photo_is_irrelevant(meal_intent: dict[str, Any]) -> bool:
    priorities = set(meal_intent.get("priorityAspects") or [])
    return meal_intent.get("photoNeed") == "none" and "photo" not in priorities


def _tolerates(meal_intent: dict[str, Any], aspect: str) -> bool:
    return aspect in set(meal_intent.get("toleratedWeaknesses") or [])


def _is_hard_risk(text: str) -> bool:
    return _has_any(text, HARD_RISK_KEYWORDS)


def _has_any(text: str, keywords: Iterable[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def _dedupe(items: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item and item not in seen:
            result.append(item)
            seen.add(item)
    return result


def _safe_number(value: Any, default: float) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default
