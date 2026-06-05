# -*- coding: utf-8 -*-
"""
证据卡片模块 —— evidence_cards.py

从已有数据和评分结果中提炼结构化证据，回答"为什么系统建议这家"。

核心原则：
- 所有证据必须来自已有数据，不编造
- 每条证据尽量短句
- 没有数据时返回空数组，不报错
- 不按 name/id 硬编码
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .evidence_retriever import retrieve_evidence_reviews
from .reason_filter import is_price_insensitive_intent, select_relevant_reasons


def generate_evidence_cards(
    top_recommendation: dict,
    meal_intent: dict,
    decision_ranking: list[dict],
    dish_advice: dict,
    plan_b: Optional[dict],
    decision_review: dict,
    wait_worth_advice: dict,
    wait_strategy_advice: Optional[dict] = None,
    query: str = "",
) -> dict:
    """
    生成证据卡片。

    Args:
        top_recommendation: 首选推荐
        meal_intent: 饭局画像
        decision_ranking: 决策榜
        dish_advice: 点菜建议
        plan_b: 备选方案（可为 None）
        decision_review: 决策复核
        wait_worth_advice: 等位建议

    Returns:
        evidenceCards 字典
    """
    return {
        "recommendationEvidence": _build_recommendation_evidence(
            top_recommendation, decision_ranking, meal_intent
        ),
        "riskEvidence": _build_risk_evidence(
            top_recommendation, decision_review
        ),
        "dishEvidence": _build_dish_evidence(dish_advice),
        "waitingEvidence": _build_waiting_evidence(
            meal_intent, wait_worth_advice, plan_b, wait_strategy_advice
        ),
        "budgetEvidence": _build_budget_evidence(
            meal_intent, top_recommendation, dish_advice, decision_ranking
        ),
        "reviewEvidence": _build_review_evidence(
            top_recommendation, meal_intent, decision_ranking, query=query
        ),
    }


def _build_review_evidence(
    top_recommendation: dict,
    meal_intent: dict,
    decision_ranking: list[dict],
    query: str = "",
) -> list[dict]:
    """Retrieve synthetic review snippets for explanation grounding only."""
    top_id = top_recommendation.get("restaurantId", "")
    top_restaurant: Optional[dict] = None
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if rest.get("id") == top_id:
            top_restaurant = rest
            break

    if top_restaurant is None and decision_ranking:
        top_restaurant = decision_ranking[0].get("restaurant", {})

    if not top_restaurant:
        return []

    evidence = retrieve_evidence_reviews(
        top_restaurant,
        meal_intent,
        query=query,
        limit=5,
        method="bm25",
    )
    return _filter_review_evidence_by_intent(evidence, meal_intent)


def _filter_review_evidence_by_intent(evidence: list[dict], meal_intent: dict) -> list[dict]:
    """Keep retrieved reviews aligned with the user's stated priorities."""
    if not evidence:
        return []

    filtered = list(evidence)
    if is_price_insensitive_intent(meal_intent):
        price_terms = ("性价比", "价格", "贵", "便宜", "划算", "预算", "price", "value")

        def not_price_focused(item: dict) -> bool:
            text = str(item.get("evidenceText", ""))
            aspects = {str(x) for x in item.get("aspects", [])}
            if "price" in aspects or "value" in aspects:
                return False
            return not any(term in text for term in price_terms)

        filtered = [item for item in filtered if not_price_focused(item)]

    if meal_intent.get("photoNeed") in (None, "", "none", "not_needed"):
        photo_terms = ("拍照", "出片", "打卡", "好看", "photo")

        def not_photo_focused(item: dict) -> bool:
            text = str(item.get("evidenceText", ""))
            aspects = {str(x) for x in item.get("aspects", [])}
            if "photo" in aspects:
                return False
            return not any(term in text for term in photo_terms)

        filtered = [item for item in filtered if not_photo_focused(item)]

    return filtered[:5]


# ============================================================
# recommendationEvidence: 推荐理由
# ============================================================

def _build_recommendation_evidence(
    top_recommendation: dict,
    decision_ranking: list[dict],
    meal_intent: dict,
) -> list[str]:
    """
    来自 topRecommendation.recommendationReasons、boostReasons。
    提炼为短句。
    """
    evidence: list[str] = []
    seen = set()

    # 1. 从 recommendationReasons 提取
    for r in top_recommendation.get("recommendationReasons", []):
        short = _shorten(r)
        if short and short not in seen:
            evidence.append(short)
            seen.add(short)

    # 2. 从 decisionRanking 首选项的 boostReasons 提取
    top_id = top_recommendation.get("restaurantId", "")
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if rest.get("id") == top_id:
            for boost in item.get("boostReasons", []):
                desc = boost.get("description", "")
                short = _shorten(desc)
                if short and short not in seen:
                    evidence.append(short)
                    seen.add(short)
            break

    # 3. 如果 still empty，从 decisionRanking 首选项的 scoreBreakdown 提取正贡献
    if not evidence and decision_ranking:
        first = decision_ranking[0]
        breakdown = first.get("scoreBreakdown", {})
        for key, val in breakdown.items():
            if isinstance(val, (int, float)) and val > 0 and key != "base":
                label = _breakdown_key_to_label(key)
                if label and label not in seen:
                    evidence.append(f"{label}有加分")
                    seen.add(label)

    selected = select_relevant_reasons(
        top_recommendation,
        meal_intent,
        evidence,
        max_core=5,
    )
    merged = selected["coreReasons"] + selected["riskNotes"]
    return merged[:6]


# ============================================================
# riskEvidence: 风险证据
# ============================================================

def _build_risk_evidence(
    top_recommendation: dict,
    decision_review: dict,
) -> list[str]:
    """
    来自 penaltyReasons、riskWarnings、decisionReview。
    """
    evidence: list[str] = []
    seen = set()

    # 1. 从 riskWarnings 提取
    for w in top_recommendation.get("riskWarnings", []):
        short = _shorten(w)
        if short and short not in seen:
            evidence.append(short)
            seen.add(short)

    # 2. 从 decisionReview 未通过的检查项提取
    for check in decision_review.get("checks", []):
        if not check.get("passed", True):
            name = check.get("name", "")
            detail = check.get("detail", "")
            if detail:
                short = _shorten(f"{name}：{detail}")
            else:
                short = _shorten(name)
            if short and short not in seen:
                evidence.append(short)
                seen.add(short)

    return evidence[:6]


# ============================================================
# dishEvidence: 点菜证据
# ============================================================

def _build_dish_evidence(dish_advice: dict) -> list[str]:
    """来自 dishAdvice。"""
    evidence: list[str] = []
    seen = set()

    # 1. 推荐菜
    for d in dish_advice.get("recommendedDishes", []):
        name = d.get("name", "")
        reason = d.get("reason", "")
        if name:
            if reason:
                short = _shorten(f"推荐「{name}」：{reason}")
            else:
                short = f"推荐「{name}」"
            if short not in seen:
                evidence.append(short)
                seen.add(short)

    # 2. 慎点菜
    for d in dish_advice.get("riskyDishes", []):
        name = d.get("name", "")
        reason = d.get("reason", "")
        if name:
            if reason:
                short = _shorten(f"慎点「{name}」：{reason}")
            else:
                short = f"慎点「{name}」"
            if short not in seen:
                evidence.append(short)
                seen.add(short)

    # 3. 饮食提醒
    for w in dish_advice.get("dietWarnings", []):
        short = _shorten(w)
        if short and short not in seen:
            evidence.append(short)
            seen.add(short)

    return evidence[:8]


# ============================================================
# waitingEvidence: 等位证据
# ============================================================

def _build_waiting_evidence(
    meal_intent: dict,
    wait_worth_advice: dict,
    plan_b: Optional[dict],
    wait_strategy_advice: Optional[dict] = None,
) -> list[str]:
    """来自 waitWorthAdvice、planB。"""
    evidence: list[str] = []
    seen = set()

    if wait_strategy_advice:
        reason = wait_strategy_advice.get("reason", "")
        action = wait_strategy_advice.get("action", "")
        fallback = wait_strategy_advice.get("fallbackTrigger", "")
        for text in [reason, action, fallback]:
            short = _shorten(text)
            if short and short not in seen:
                evidence.append(short)
                seen.add(short)

    # 1. 值不值得等
    worth = wait_worth_advice.get("worthWaiting")
    reason = wait_worth_advice.get("reason", "")
    max_wait = wait_worth_advice.get("maxSuggestedWaitMinutes", 0)

    if worth is True:
        if reason:
            evidence.append(_shorten(reason))
        else:
            evidence.append(f"建议最多等 {max_wait} 分钟")
    elif worth is False:
        if reason:
            evidence.append(_shorten(reason))
        else:
            evidence.append("不建议等太久")

    # 2. 建议等待上限
    if max_wait > 0:
        text = f"建议等待上限 {max_wait} 分钟"
        if text not in seen:
            evidence.append(text)
            seen.add(text)

    # 3. 用户容忍度
    wait_tol = meal_intent.get("waitToleranceMinutes")
    if wait_tol is not None:
        text = f"你的等待容忍 {wait_tol} 分钟"
        if text not in seen:
            evidence.append(text)
            seen.add(text)

    # 4. Plan B 触发条件
    if plan_b:
        for trigger in plan_b.get("triggerConditions", [])[:2]:
            short = _shorten(trigger)
            if short and short not in seen:
                evidence.append(short)
                seen.add(short)

    return evidence[:6]


# ============================================================
# budgetEvidence: 预算证据
# ============================================================

def _build_budget_evidence(
    meal_intent: dict,
    top_recommendation: dict,
    dish_advice: dict,
    decision_ranking: list[dict],
) -> list[str]:
    """来自 budgetMax、avgPrice、budgetCombo。"""
    evidence: list[str] = []
    seen = set()

    budget_max = meal_intent.get("budgetMax")
    top_id = top_recommendation.get("restaurantId", "")

    if is_price_insensitive_intent(meal_intent):
        return ["用户本次价格不敏感，因此价格不是主要筛选依据。"]

    # 找首选餐厅的价格
    top_price = None
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if rest.get("id") == top_id:
            top_price = rest.get("avgPrice")
            break

    # 1. 预算与价格对比
    if budget_max is not None and top_price is not None:
        if top_price <= budget_max:
            text = f"人均 {top_price} 元，在你的 {budget_max} 元预算内"
        elif top_price <= budget_max * 1.2:
            text = f"人均 {top_price} 元，略超 {budget_max} 元预算"
        else:
            text = f"人均 {top_price} 元，超出 {budget_max} 元预算较多"
        evidence.append(text)
        seen.add(text)
    elif top_price is not None:
        evidence.append(f"人均 {top_price} 元")

    # 2. 预算组合
    combo = dish_advice.get("budgetCombo")
    if combo:
        total = combo.get("totalPrice", "?")
        dishes = combo.get("dishes", [])
        if dishes:
            text = f"预算组合：{' + '.join(dishes[:4])} = {total} 元"
        else:
            text = f"组合总价 {total} 元"
        if text not in seen:
            evidence.append(text)
            seen.add(text)

    # 3. 套餐
    pkg = dish_advice.get("recommendedPackage")
    if pkg:
        name = pkg.get("name", "")
        price = pkg.get("price", "?")
        if name:
            text = f"套餐「{name}」{price} 元"
            if text not in seen:
                evidence.append(text)
                seen.add(text)

    return evidence[:6]


# ============================================================
# 内部工具
# ============================================================

def _shorten(text: str, max_len: int = 60) -> str:
    """截断长文本为短句。"""
    if not text:
        return ""
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[:max_len - 1] + "…"


def _breakdown_key_to_label(key: str) -> str:
    """scoreBreakdown key 转用户语言。"""
    mapping = {
        "taste": "口味",
        "environment": "环境",
        "service": "服务",
        "value": "性价比",
        "budget_match": "预算匹配",
        "waiting": "等位",
        "risk": "风险控制",
        "ingredient": "食材",
        "consistency": "稳定性",
        "photo": "拍照",
        "diet_constraint_match": "饮食约束",
    }
    return mapping.get(key, "")
