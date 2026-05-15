# -*- coding: utf-8 -*-
"""
纠结终结器模块 —— decision_maker.py

从已有的 mealIntent、weightProfile、decisionRanking、topRecommendation、
dishAdvice、planB、decisionReview 推导出最终决策建议。

核心原则：
- 不新增评分逻辑，只从已有结果中提炼取舍
- 不按 name/id 硬编码
- 不生成空泛文案，每条 whyThisOne / tradeOff 都必须来自具体数据
- pick 默认来自 topRecommendation
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .reason_filter import filter_trade_offs, select_relevant_reasons


# ============================================================
# 维度 → 用户语言映射
# ============================================================
ASPECT_USER_LANG: dict[str, str] = {
    "taste": "口味",
    "environment": "环境",
    "service": "服务",
    "value": "性价比",
    "photo": "拍照出片",
    "ingredient": "食材",
    "consistency": "稳定性",
    "novelty": "新奇度",
    "platform_rating": "平台评分",
    "taste_score": "口味",
    "ingredient_score": "食材",
    "consistency_score": "稳定性",
    "environment_score": "环境",
    "service_score": "服务",
    "value_score": "性价比",
    "photo_social_score": "拍照社交",
    "waiting_risk": "等位",
    "distance_minutes": "距离",
    "influencer_hype_risk": "网红溢价",
    "prepared_food_risk": "预制菜",
    "recent_trend": "近期趋势",
    "budget_match": "预算匹配",
    "diet_constraint_match": "饮食约束",
}


def generate_final_decision(
    top_recommendation: dict,
    meal_intent: dict,
    weight_profile: dict,
    decision_ranking: list[dict],
    dish_advice: dict,
    plan_b: Optional[dict],
    decision_review: dict,
) -> dict:
    """
    生成"纠结终结器"——帮你拍板。

    Args:
        top_recommendation: 首选推荐（来自 explainer）
        meal_intent: 饭局画像
        weight_profile: 动态权重
        decision_ranking: 决策榜
        dish_advice: 点菜建议
        plan_b: 备选方案（可为 None）
        decision_review: 决策复核

    Returns:
        finalDecision 字典
    """
    # ---- pick: 默认来自 topRecommendation ----
    pick = {
        "restaurantId": top_recommendation.get("restaurantId", ""),
        "restaurantName": top_recommendation.get("restaurantName", ""),
    }

    # ---- decision: 一句话拍板 ----
    decision = _build_decision_sentence(pick["restaurantName"], meal_intent, decision_review)

    # ---- whyThisOne: 为什么选它 ----
    why_this_one = _build_why_this_one(
        top_recommendation, meal_intent, weight_profile, dish_advice, decision_review
    )

    # ---- tradeOffs: 这次选择牺牲了什么 ----
    trade_offs = _build_trade_offs(
        top_recommendation, meal_intent, weight_profile, decision_ranking
    )

    # ---- whenToSwitchToPlanB: 什么时候换 Plan B ----
    when_to_switch = _build_when_to_switch(plan_b)

    return {
        "pick": pick,
        "decision": decision,
        "whyThisOne": why_this_one,
        "tradeOffs": trade_offs,
        "whenToSwitchToPlanB": when_to_switch,
    }


def generate_final_decision_text(
    final_decision: dict,
    wait_worth_advice: Optional[dict] = None,
    plan_b: Optional[dict] = None,
    constraint_satisfaction: Optional[dict] = None,
) -> str:
    """
    生成面向用户的一段式拍板文案。

    只复用已有 finalDecision / waitWorthAdvice / planB / constraintSatisfaction，
    不新增评分逻辑，也不改变排名。
    """
    pick = final_decision.get("pick", {}) if isinstance(final_decision, dict) else {}
    name = pick.get("restaurantName") or ""
    if not name:
        return "暂时没有足够稳妥的首选，建议先收窄饭局需求后再判断。"

    sentence_parts: list[str] = [f"去「{name}」吧。"]

    why = _first_text(final_decision.get("whyThisOne", []))
    if why:
        sentence_parts.append(_ensure_sentence(why))

    trade_off = _first_text(final_decision.get("tradeOffs", []))
    if trade_off:
        sentence_parts.append(f"这次要接受的是：{_strip_period(trade_off)}。")

    max_wait = None
    switch_text = ""
    if isinstance(wait_worth_advice, dict):
        max_wait = wait_worth_advice.get("maxSuggestedWaitMinutes")
        switch_text = wait_worth_advice.get("switchToPlanBIf") or ""
    if isinstance(max_wait, (int, float)) and max_wait > 0:
        sentence_parts.append(f"最多建议等 {int(max_wait)} 分钟。")

    plan_b_name = ""
    if isinstance(plan_b, dict):
        plan_b_restaurant = plan_b.get("restaurant") or {}
        plan_b_name = plan_b_restaurant.get("name") or plan_b_restaurant.get("restaurantName") or ""
    if plan_b_name:
        trigger = switch_text or _first_text(final_decision.get("whenToSwitchToPlanB", [])) or "首选现场条件不合适"
        sentence_parts.append(f"如果{_strip_period(trigger)}，直接换「{plan_b_name}」。")
    else:
        warnings = []
        if isinstance(constraint_satisfaction, dict):
            warnings = constraint_satisfaction.get("warnings") or []
        if warnings:
            sentence_parts.append("如果现场条件和约束不一致，先按风险提示重新判断。")

    return "".join(sentence_parts)


def _first_text(items: Any) -> str:
    if isinstance(items, list):
        for item in items:
            if isinstance(item, str) and item.strip():
                return item.strip()
            if isinstance(item, dict):
                for key in ("text", "description", "reason", "message"):
                    value = item.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
    if isinstance(items, str):
        return items.strip()
    return ""


def _strip_period(text: str) -> str:
    return str(text).strip().rstrip("。.!！")


def _ensure_sentence(text: str) -> str:
    value = str(text).strip()
    if not value:
        return ""
    if value[-1] in "。.!！":
        return value
    return value + "。"


# ============================================================
# 内部函数
# ============================================================

def _build_decision_sentence(
    restaurant_name: str,
    meal_intent: dict,
    decision_review: dict,
) -> str:
    """生成一句话决策建议。"""
    if not restaurant_name:
        return "暂无合适推荐。"

    scene = meal_intent.get("scene", "")
    scene_label = {
        "date": "约会", "family": "家庭聚餐", "friends": "朋友聚会",
        "business": "商务宴请", "solo": "一人食", "celebration": "庆祝",
        "casual": "随便吃吃", "late_night": "深夜",
    }.get(scene, "")

    if scene == "casual":
        scene_label = "日常吃饭"
    elif scene == "solo":
        scene_label = "一人食"

    passed = decision_review.get("passed", True)

    if not passed:
        failed_names = [
            c.get("name", "") for c in decision_review.get("checks", [])
            if not c.get("passed", True)
        ]
        if failed_names:
            return (
                f"如果你不想继续纠结，建议直接选「{restaurant_name}」"
                f"——但注意 {', '.join(failed_names[:2])} 方面可能不完全满足。"
            )
        return f"「{restaurant_name}」是综合最优选，但复核发现了部分风险，建议留意。"

    if scene_label:
        return f"如果你不想继续纠结，这顿{scene_label}直接选「{restaurant_name}」就行。"

    return f"如果你不想继续纠结，直接选「{restaurant_name}」就行。"


def _build_why_this_one(
    top_recommendation: dict,
    meal_intent: dict,
    weight_profile: dict,
    dish_advice: dict,
    decision_review: dict,
) -> list[str]:
    """
    从 boostReasons / recommendationReasons / decisionReview / dishAdvice 提炼推荐理由。
    每条必须来自具体数据，不生成空泛文案。
    """
    reasons: list[str] = []

    # 1. 从 topRecommendation.recommendationReasons 提取
    for r in top_recommendation.get("recommendationReasons", []):
        if r and r not in reasons:
            reasons.append(r)

    # 2. 从 weightProfile.explanations 提取核心调权原因（boost 方向）
    for expl in weight_profile.get("explanations", []):
        if expl.get("direction") == "boost" and expl.get("reason"):
            text = expl["reason"]
            # 去重
            if text not in reasons:
                reasons.append(text)

    # 3. 从 decisionReview.passed checks 提取通过的关键检查
    for check in decision_review.get("checks", []):
        if check.get("passed") and check.get("name"):
            detail = check.get("detail", "")
            if detail:
                text = f"✅ {check['name']}：{detail}"
            else:
                text = f"✅ {check['name']}已通过"
            if text not in reasons:
                reasons.append(text)

    # 4. 从 dishAdvice 提取推荐菜摘要
    rec_dishes = dish_advice.get("recommendedDishes", [])
    if rec_dishes:
        dish_names = [d.get("name", "") for d in rec_dishes[:3] if d.get("name")]
        if dish_names:
            text = f"推荐点：{'、'.join(dish_names)}"
            if text not in reasons:
                reasons.append(text)

    # 限制条数，避免信息过载
    selected = select_relevant_reasons(
        top_recommendation,
        meal_intent,
        reasons,
        max_core=5,
    )
    core_reasons = selected["coreReasons"]
    if selected["riskNotes"]:
        core_reasons = core_reasons + [
            note for note in selected["riskNotes"] if note not in core_reasons
        ]
    return core_reasons[:5]


def _build_trade_offs(
    top_recommendation: dict,
    meal_intent: dict,
    weight_profile: dict,
    decision_ranking: list[dict],
) -> list[str]:
    """
    说明这次选择牺牲了什么。

    策略：
    - 从 topRecommendation.riskWarnings 提取
    - 从 weightProfile 中低权重维度（用户不在意的）推断
    - 从决策榜第二名与首选项的差异推断
    """
    trade_offs: list[str] = []

    # 1. 从 riskWarnings 直接提取
    for w in top_recommendation.get("riskWarnings", []):
        if w and w not in trade_offs:
            trade_offs.append(w)

    # 2. 从 weightProfile 中，用户不重视的维度推断可能的不足
    weights = weight_profile.get("weights", {})
    priority_aspects = set(meal_intent.get("priorityAspects", []))

    # 如果用户不重视某个维度，而首选在该维度可能不突出
    aspect_weight_map = {
        "taste": "taste_score", "environment": "environment_score",
        "service": "service_score", "value": "value_score",
        "photo": "photo_social_score", "ingredient": "ingredient_score",
        "consistency": "consistency_score",
    }

    for aspect, weight_key in aspect_weight_map.items():
        if aspect not in priority_aspects:
            weight_val = weights.get(weight_key, 1.0)
            # 如果该维度权重很低（< 0.5），说明用户不在意，但也意味着可能在这方面有不足
            if weight_val < 0.5:
                label = ASPECT_USER_LANG.get(aspect, aspect)
                text = f"不在意{label}，所以{label}方面可能不是最好的"
                if text not in trade_offs:
                    trade_offs.append(text)

    # 3. 从决策榜第二名推断：第二名在哪些方面更好
    if len(decision_ranking) >= 2:
        second = decision_ranking[1]
        second_boosts = second.get("boostReasons", [])
        second_restaurant = second.get("restaurant", {})
        second_name = second_restaurant.get("name", "")

        for boost in second_boosts[:2]:
            desc = boost.get("description", "")
            if desc and second_name:
                text = f"「{second_name}」在{desc}方面更好，但你选的不是它"
                if text not in trade_offs:
                    trade_offs.append(text)

    # 4. 预算/距离相关取舍
    budget_max = meal_intent.get("budgetMax")
    # 如果有第二名且更便宜
    if len(decision_ranking) >= 2 and budget_max is not None:
        second_rest = decision_ranking[1].get("restaurant", {})
        top_id = top_recommendation.get("restaurantId", "")
        # 找到 topRecommendation 对应的餐厅（从 decisionRanking 中）
        top_rest = None
        for item in decision_ranking:
            if item.get("restaurant", {}).get("id") == top_id:
                top_rest = item.get("restaurant", {})
                break

        if top_rest and second_rest:
            top_price = top_rest.get("avgPrice", 0)
            second_price = second_rest.get("avgPrice", 0)
            if second_price < top_price and second_price > 0:
                text = f"不是最便宜的（人均 {top_price} 元，「{second_rest.get('name', '')}」人均 {second_price} 元）"
                if text not in trade_offs:
                    trade_offs.append(text)

    # 去空、去重、限制条数
    trade_offs = [t for t in trade_offs if t]
    return filter_trade_offs(trade_offs, meal_intent, max_items=5)


def _build_when_to_switch(plan_b: Optional[dict]) -> list[str]:
    """复用 planB.triggerConditions。"""
    if not plan_b:
        return []
    triggers = plan_b.get("triggerConditions", [])
    return [t for t in triggers if t][:4]
