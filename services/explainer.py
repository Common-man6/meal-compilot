# -*- coding: utf-8 -*-
"""
排序变化解释模块 —— explainer.py

生成推荐解释、全局决策解释和排序变化说明。
所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。

设计原则：
- 解释必须来自真实计算过程（scoreBreakdown, boostReasons, penaltyReasons 等）
- 不编造 restaurants.json 中没有的信息
- 不使用固定文案，所有文字必须基于数据生成
"""
from __future__ import annotations

from typing import List, Dict, Any, Optional

from .intent_parser import ASPECT_LABELS, SCENE_LABELS
from .reason_filter import select_relevant_reasons
from .scorer import score_restaurant
from .weight_profile import build_weight_profile


# 优先维度到 Restaurant 字段的映射
ASPECT_SCORE_MAP: dict[str, str] = {
    "taste": "tasteScore",
    "ingredient": "ingredientScore",
    "consistency": "consistencyScore",
    "environment": "environmentScore",
    "service": "serviceScore",
    "value": "valueScore",
    "photo": "photoSocialScore",
    "novelty": "tasteScore",  # 近似映射
}


def generate_restaurant_explanation(
    restaurant: dict,
    meal_intent: dict,
    score_result: Optional[dict] = None,
) -> dict:
    """
    为推荐餐厅生成详细解释。

    所有解释必须来自真实计算过程（score_result），不编造数据。

    Args:
        restaurant: 餐厅数据
        meal_intent: 饭局画像
        score_result: 已有的评分结果（如果提供则复用，避免重复计算且保证一致性）

    Returns:
        餐厅推荐解释字典
    """
    # 如果没有提供 score_result，则重新计算
    if score_result is None:
        weight_profile = build_weight_profile(meal_intent)
        score_result = score_restaurant(restaurant, meal_intent, weight_profile)

    recommendation_reasons: list[str] = []
    risk_warnings: list[str] = []

    # ---- 推荐理由：从 boostReasons 中提取（来自真实计算） ----
    for boost in score_result.get("boostReasons", []):
        desc = boost.get("description", "")
        if desc:
            recommendation_reasons.append(desc)

    # ---- 推荐理由：优先维度高分（来自 scoreBreakdown，基于真实计算） ----
    # 核心改造：不再独立判断阈值，而是基于 scoreBreakdown 中的实际贡献值
    # 只有在 scoreBreakdown 中对应维度贡献为正（确实是加分项）时，才生成推荐理由
    score_breakdown = score_result.get("scoreBreakdown", {})
    for aspect in meal_intent.get("priorityAspects", []):
        field = ASPECT_SCORE_MAP.get(aspect)
        if field:
            val = restaurant.get(field, 0)
            # 检查 scoreBreakdown 中该维度是否有正贡献（证明 scorer 确实加了分）
            # 只有在 scorer 评分中该维度贡献为正时，才生成推荐理由
            aspect_key = {
                "taste": "taste", "ingredient": "ingredient",
                "consistency": "consistency", "environment": "environment",
                "service": "service", "value": "value",
                "photo": "photo_social", "novelty": "taste",
            }.get(aspect)
            if aspect_key and score_breakdown.get(aspect_key, 0) > 0 and val >= 3.5:
                recommendation_reasons.append(
                    f"{ASPECT_LABELS.get(aspect, aspect)}评分 {val}，符合您\"{ASPECT_LABELS.get(aspect, aspect)}\"的需求"
                )

    # ---- 场景适配推荐理由（基于 scoreBreakdown 实际贡献，不独立判断阈值） ----
    # 核心改造：不再独立用 >= 4.0 等阈值判断场景匹配，
    # 而是基于 scoreBreakdown 中对应维度的实际贡献值来推导场景适配文字
    scene = meal_intent.get("scene", "casual")
    tags = restaurant.get("tags", [])

    # 场景适配文字：基于 scoreBreakdown 中的实际维度贡献
    _scene_dimension_map = {
        "date": ["environment", "service", "consistency"],
        "friends": ["taste", "value"],
        "business": ["environment", "service"],
        "family": ["value", "taste"],
        "solo": ["waiting"],
    }
    _scene_labels = {
        "date": "约会", "friends": "朋友聚餐", "business": "商务宴请",
        "family": "家庭聚餐", "solo": "一人食",
    }
    scene_dims = _scene_dimension_map.get(scene, [])
    scene_label = _scene_labels.get(scene, "")

    if scene_label and scene_dims:
        # 检查 scoreBreakdown 中这些维度是否都有正贡献
        positive_dims = [d for d in scene_dims if score_breakdown.get(d, 0) > 0]
        if len(positive_dims) >= 2:
            # 至少 2 个场景相关维度有正贡献，生成场景适配文字
            dim_labels = {
                "taste": "口味", "environment": "环境", "service": "服务",
                "value": "性价比", "consistency": "稳定性", "waiting": "等位",
                "ingredient": "食材", "photo_social": "出片",
            }
            dim_str = "、".join(dim_labels.get(d, d) for d in positive_dims[:3])
            recommendation_reasons.append(f"{dim_str}表现好，适合{scene_label}")
        elif len(positive_dims) == 1:
            dim_labels = {
                "taste": "口味", "environment": "环境", "service": "服务",
                "value": "性价比", "consistency": "稳定性", "waiting": "等位",
            }
            d = positive_dims[0]
            val = restaurant.get({
                "taste": "tasteScore", "environment": "environmentScore",
                "service": "serviceScore", "value": "valueScore",
                "consistency": "consistencyScore",
            }.get(d, ""), 0)
            if val > 0:
                recommendation_reasons.append(f"{dim_labels.get(d, d)}评分 {val}，{scene_label}有保障")

    # 特殊场景补充：基于可观察特征 tags（非答案型标签）
    if scene == "date" and "安静氛围" in tags and score_breakdown.get("environment", 0) > 0:
        recommendation_reasons.append("环境安静氛围好，适合约会聊天")
    elif scene == "solo" and "出餐快" in tags and score_breakdown.get("waiting", 0) > 0:
        recommendation_reasons.append("出餐快不用等，适合一人食")

    # 本地偏好匹配（"老字号"是可观察特征 tag）
    if meal_intent.get("wantsLocal") and "老字号" in tags:
        recommendation_reasons.append("符合您寻找本地人常去小馆的需求")

    # 预算内（来自 restaurant 的实际 avgPrice 和 meal_intent 的 budgetMax）
    budget_max = meal_intent.get("budgetMax")
    avg_price = restaurant.get("avgPrice", 0)
    if budget_max is not None:
        # 用户明确提了预算
        if avg_price <= budget_max:
            recommendation_reasons.append(f"人均 {avg_price} 元在您预算 {budget_max} 元内")
    else:
        # 用户未提预算：只陈述价格信息，不暗示预算约束
        if avg_price <= 100:
            recommendation_reasons.append(f"人均 {avg_price} 元，价格亲民")
        elif avg_price <= 200:
            recommendation_reasons.append(f"人均 {avg_price} 元，价格适中")

    # 等位信息（来自 restaurant 的实际 queueInfo 和 meal_intent 的 waitToleranceMinutes）
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    wait_min = restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    distance_concerned = meal_intent.get("distanceConcerned", False)
    if wait_tolerance is not None:
        # 用户明确提了等位容忍（硬约束）
        if wait_min <= wait_tolerance:
            recommendation_reasons.append(f"等位约 {wait_min} 分钟，在您 {wait_tolerance} 分钟容忍范围内")
    else:
        # 用户未提等位：只陈述客观信息，不暗示约束
        if wait_min <= 10:
            recommendation_reasons.append(f"基本不用等位（约 {wait_min} 分钟）")
        elif wait_min <= 20:
            recommendation_reasons.append(f"等位时间较短（约 {wait_min} 分钟）")

    # 距离信息（来自 restaurant 的实际 distanceMinutes 和 meal_intent 的距离偏好）
    dist_min = restaurant.get("distanceMinutes", 0)
    dist_tolerance = meal_intent.get("distanceToleranceMinutes")
    if dist_tolerance is not None:
        # 用户明确提了距离容忍（硬约束）
        if dist_min <= dist_tolerance:
            recommendation_reasons.append(f"距离约 {dist_min} 分钟，在您 {dist_tolerance} 分钟容忍范围内")
    elif distance_concerned and dist_min <= 20:
        # 用户关心距离但未设容忍值（软偏好）
        recommendation_reasons.append(f"距离约 {dist_min} 分钟，比较近")
    else:
        # 用户未提距离：只陈述客观信息，不暗示约束
        if dist_min <= 15:
            recommendation_reasons.append(f"距离约 {dist_min} 分钟，很近")
        elif dist_min <= 25:
            recommendation_reasons.append(f"距离约 {dist_min} 分钟")

    # ---- 风险提醒：从 penaltyReasons 中提取（来自真实计算） ----
    for penalty in score_result.get("penaltyReasons", []):
        desc = penalty.get("description", "")
        category = penalty.get("category", "")
        if not desc:
            continue
        # neutralInfo 不归入风险提醒，只作为客观信息
        if category == "neutralInfo":
            recommendation_reasons.append(desc)
        else:
            risk_warnings.append(desc)

    # ---- 额外风险提醒（来自 scoreResult 中的 penaltyReasons，避免与 scorer 重复判断） ----
    # 核心改造：scorer.py 已在 penaltyReasons 中标记了风险，这里不再独立重新判断
    # 只补充 scorer 未覆盖的极端情况（如 waitingRisk=extreme 的显式提醒）
    wait_min = restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    waiting_risk = restaurant.get("waitingRisk", "none")
    # 仅在 scorer 未生成等位相关 penalty 且风险为极端时补充
    has_wait_penalty = any(
        p.get("dimension") == "waiting" or "等位" in p.get("description", "")
        for p in score_result.get("penaltyReasons", [])
    )
    if waiting_risk == "extreme" and not has_wait_penalty:
        risk_warnings.append(f"等位风险极高，高峰等位约 {wait_min} 分钟")
    # 近期负面信号（scorer 未覆盖的来源）
    for sig in restaurant.get("recentNegativeSignals", []):
        if sig.get("severity") in ("high", "medium"):
            risk_warnings.append(sig.get("description", ""))

    # 去重
    reason_selection = select_relevant_reasons(
        restaurant,
        meal_intent,
        list(dict.fromkeys(recommendation_reasons)),
        max_core=5,
    )
    recommendation_reasons = reason_selection["coreReasons"]
    risk_warnings = list(dict.fromkeys(risk_warnings))

    # 近期趋势（来自 restaurant 原始数据）
    recent_trend = restaurant.get("recentTrend", "stable")
    trend_map = {
        "rising": "近期口碑上升，值得尝试",
        "stable": "近期口碑稳定",
        "declining": "近期口碑下滑，需谨慎",
        "volatile": "近期口碑波动较大，体验可能不稳定",
    }
    recent_trend_summary = trend_map.get(recent_trend, "近期口碑稳定")

    # 点菜建议摘要（来自 restaurant 原始数据）
    rec_dishes = restaurant.get("recommendedDishes", [])
    risk_dishes = restaurant.get("riskyDishes", [])
    dish_parts = []
    if rec_dishes:
        dish_parts.append(f"推荐：{'、'.join(d.get('name', '') for d in rec_dishes)}")
    if risk_dishes:
        dish_parts.append(f"慎点：{'、'.join(d.get('name', '') for d in risk_dishes)}")
    dish_advice_summary = "；".join(dish_parts) if dish_parts else "暂无点菜建议"

    # 匹配度（来自 score_result 的 decisionScore，非编造）
    intent_match_score = round(score_result["decisionScore"] * 20)  # 映射到百分制

    # 一句话总结（基于前面的推荐理由和风险提醒，非固定文案）
    pros = recommendation_reasons[0] if recommendation_reasons else "综合评分尚可"
    cons = risk_warnings[0] if risk_warnings else ""
    if cons:
        one_liner = f"{pros}，但{cons}"
    else:
        one_liner = f"{pros}，推荐选择"

    return {
        "restaurantId": restaurant.get("id", ""),
        "restaurantName": restaurant.get("name", ""),
        "cuisine": restaurant.get("cuisine", ""),
        "tags": restaurant.get("tags", []),
        "recommendationReasons": recommendation_reasons,
        "secondaryReasons": reason_selection["secondaryReasons"],
        "advancedReasons": reason_selection["advancedReasons"],
        "reasonFilter": {"applied": True},
        "riskWarnings": risk_warnings,
        "recentTrendSummary": recent_trend_summary,
        "dishAdviceSummary": dish_advice_summary,
        "intentMatchScore": intent_match_score,
        "oneLiner": one_liner,
    }


def generate_why_ranking_changed(
    downgraded_shops: list[dict],
    meal_intent: Optional[dict] = None,
    top_recommendation: Optional[dict] = None,
) -> str:
    """
    生成排序变化解释文本。

    所有解释来自真实计算数据，不使用固定文案。

    包含三部分：
    1. 总论：平台评分与饭局决策排序的差异
    2. 适配度差异解释：平台高分店在决策排序中的差异原因
    3. 适配度优势解释：决策榜首选为什么适配度更高

    Args:
        downgraded_shops: 被降级的高分店铺列表
        meal_intent: 饭局画像（用于生成总论和适配度优势解释）
        top_recommendation: 首选推荐（用于生成适配度优势解释）

    Returns:
        排序变化解释文本
    """
    if not downgraded_shops and not top_recommendation:
        return "平台评分榜和决策榜排序一致，未发生降级"

    parts = []

    # ---- 总论：基于 meal_intent 的真实数据 ----
    if meal_intent:
        scene = meal_intent.get("scene", "casual")
        budget_max = meal_intent.get("budgetMax")
        priorities = "、".join(ASPECT_LABELS.get(p, p) for p in meal_intent.get("priorityAspects", []))
        avoid_list = meal_intent.get("avoidRisks", [])
        avoid_str = ""
        risk_labels = {"long_queue": "不想排队", "inconsistent": "不想翻车",
                       "fake_reviews": "规避刷评", "influencer_hype": "规避网红溢价",
                       "prepared_food": "规避预制菜", "hygiene": "规避卫生风险",
                       "price_trap": "规避宰客"}
        avoid_strs = [risk_labels.get(r, r) for r in avoid_list]
        if avoid_strs:
            avoid_str = f"，规避{'、'.join(avoid_strs)}"

        tolerated = meal_intent.get("toleratedWeaknesses", [])
        tolerated_str = ""
        if tolerated:
            tolerated_str = f"，容忍{'、'.join(tolerated)}"

        # 构建需求描述：只包含用户明确提到的要素
        need_parts = [SCENE_LABELS.get(scene, scene)]
        if budget_max is not None:
            need_parts.append(f"预算 {budget_max} 元/人")
        if priorities:
            need_parts.append(f"优先{priorities}")
        # 距离偏好：仅当用户关心距离时才提及
        distance_concerned = meal_intent.get("distanceConcerned", False)
        dist_tolerance = meal_intent.get("distanceToleranceMinutes")
        if dist_tolerance is not None:
            need_parts.append(f"距离 {dist_tolerance} 分钟以内")
        elif distance_concerned:
            need_parts.append("附近优先")
        # 等位容忍：仅当用户明确提了时才提及
        wait_tolerance = meal_intent.get("waitToleranceMinutes")
        if wait_tolerance is not None:
            need_parts.append(f"等位 {wait_tolerance} 分钟以内")
        need_desc = "，".join(need_parts)

        parts.append(
            f"【平台评分与饭局决策排序的差异】\n"
            f"平台评分反映的是通用声誉，但您的饭局有特定需求"
            f"（{need_desc}{avoid_str}{tolerated_str}），"
            f"决策排序综合考虑了多维度适配度、风险提示和等位/距离因素，"
            f"回答的是\"这顿饭适不适合我\"。"
        )

    # ---- 降权解释：基于 downgradeReasons 的真实数据 ----
    # 过滤 neutralInfo 类型的原因，只保留真正的硬约束/软偏好原因
    if downgraded_shops:
        parts.append("\n【平台高分店在决策排序中的差异原因】")
        for d in downgraded_shops:
            r = d.get("restaurant", {})
            # 过滤 neutralInfo：用户未提及时的中性信息不应作为降权原因
            meaningful_reasons = [
                dr for dr in d.get("downgradeReasons", [])
                if dr.get("category") != "neutralInfo"
            ]
            reasons = ";".join(dr.get("description", "") for dr in meaningful_reasons)
            if not reasons:
                reasons = "综合决策分低于其他候选"
            rank_str = f"降至#{d['decisionRank']}" if d.get("decisionRank") else "跌出Top5"
            parts.append(
                f"• {r.get('name', '')}（平台 {r.get('platformRating', 0)} 分，平台榜#{d.get('platformRank', '')}）"
                f"在决策榜{rank_str}，原因：{reasons}"
            )

    # ---- 提权解释：基于 top_recommendation 的真实数据 ----
    if top_recommendation:
        rec_name = top_recommendation.get("restaurantName", "")
        rec_reasons = top_recommendation.get("recommendationReasons", [])
        if rec_name and rec_reasons:
            reasons_str = "；".join(rec_reasons)
            parts.append(
                f"\n【{rec_name}为什么在当前饭局需求下适配度更高？】\n"
                f"• {reasons_str}"
            )

    return "\n".join(parts)


def generate_decision_explanation(
    meal_intent: dict,
    downgraded_shops: list[dict],
    top_recommendation: dict,
    plan_b: Optional[dict] = None,
) -> dict:
    """
    生成全局决策解释。

    所有解释来自真实计算数据。

    Args:
        meal_intent: 饭局画像
        downgraded_shops: 降级店铺列表
        top_recommendation: 首选推荐解释
        plan_b: Plan B 数据

    Returns:
        决策解释字典
    """
    scene = meal_intent.get("scene", "casual")
    budget_max = meal_intent.get("budgetMax")
    priorities = "/".join(ASPECT_LABELS.get(p, p) for p in meal_intent.get("priorityAspects", []))
    tolerated = meal_intent.get("toleratedWeaknesses", [])
    tolerated_str = f"，容忍{'、'.join(tolerated)}" if tolerated else ""

    # 构建需求描述：只包含用户明确提到的要素
    need_parts = [SCENE_LABELS.get(scene, scene)]
    if budget_max is not None:
        need_parts.append(f"预算 {budget_max} 元/人")
    if priorities:
        need_parts.append(f"优先{priorities}")
    # 距离偏好：仅当用户关心距离时才提及
    distance_concerned = meal_intent.get("distanceConcerned", False)
    dist_tolerance = meal_intent.get("distanceToleranceMinutes")
    if dist_tolerance is not None:
        need_parts.append(f"距离 {dist_tolerance} 分钟以内")
    elif distance_concerned:
        need_parts.append("附近优先")
    # 等位容忍：仅当用户明确提了时才提及
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None:
        need_parts.append(f"等位 {wait_tolerance} 分钟以内")
    need_desc = "，".join(need_parts)

    ranking_logic_summary = (
        f"基于您的饭局需求（{need_desc}{tolerated_str}），决策排序综合考虑了多维度匹配度、风险扣分和等位/距离因素。"
        f"平台评分反映通用声誉，决策排序回答当前饭局适配度。"
    )

    key_differences = []
    for d in downgraded_shops:
        r = d.get("restaurant", {})
        # 过滤 neutralInfo：用户未提及时的中性信息不应作为降权原因
        meaningful_reasons = [
            dr for dr in d.get("downgradeReasons", [])
            if dr.get("category") != "neutralInfo"
        ]
        reasons = ";".join(dr.get("description", "") for dr in meaningful_reasons)
        if not reasons:
            reasons = "综合决策分低于其他候选"
        rank_str = f"第{d['decisionRank']}" if d.get("decisionRank") else "跌出Top5"
        key_differences.append(
            f"{r.get('name', '')}：平台第{d.get('platformRank', '')} → 决策{rank_str}，"
            f"原因：{reasons}"
        )

    overall_advice = top_recommendation.get("oneLiner", "")
    if plan_b:
        trigger = plan_b.get("triggerConditions", [""])[0] if plan_b.get("triggerConditions") else ""
        overall_advice += f" 备选：{plan_b.get('restaurant', {}).get('name', '')}（{trigger}时切换）"

    return {
        "rankingLogicSummary": ranking_logic_summary,
        "keyDifferencesFromPlatform": key_differences,
        "overallAdvice": overall_advice,
    }
