# -*- coding: utf-8 -*-
"""
值不值得等模块 —— wait_advisor.py

根据用户饭局画像、首选餐厅、Plan B 推导出等位建议。

核心原则：
- 如果用户明确不想排队，建议等待上限应更低
- 如果餐厅在用户最重视维度上非常强，可以适当提高等待上限
- 如果等待风险高但核心价值不突出，不建议等
- 如果用户没有提等待，不要写"超出用户容忍"，只写"建议最多等多久"
- 如果有 Plan B，switchToPlanBIf 应连接 Plan B 触发条件
- 不按 name/id 硬编码
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


# 风险等级 → 数值
_RISK_VALUE = {"none": 0, "low": 1, "medium": 2, "high": 3, "extreme": 4}


def generate_wait_worth_advice(
    top_recommendation: dict,
    meal_intent: dict,
    plan_b: Optional[dict],
    decision_ranking: list[dict],
) -> dict:
    """
    生成"值不值得等"建议。

    Args:
        top_recommendation: 首选推荐
        meal_intent: 饭局画像
        plan_b: 备选方案（可为 None）
        decision_ranking: 决策榜

    Returns:
        waitWorthAdvice 字典
    """
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提
    priority_aspects = meal_intent.get("priorityAspects", [])
    scene = meal_intent.get("scene", "casual")
    timing = meal_intent.get("diningTimingIntent", "unknown")

    # 获取首选餐厅的等位信息
    # 从 decisionRanking 中找首选
    top_restaurant = _find_top_restaurant(top_recommendation, decision_ranking)
    waiting_risk = top_restaurant.get("waitingRisk", "none") if top_restaurant else "none"
    estimated_wait = _get_estimated_wait(top_restaurant)
    distance_minutes = top_restaurant.get("distanceMinutes") if top_restaurant else None

    # ---- 判断核心价值是否突出 ----
    core_value_strong = _is_core_value_strong(
        top_recommendation, meal_intent, top_restaurant
    )

    # ---- 判断等待风险 ----
    wait_risk_high = _RISK_VALUE.get(waiting_risk, 0) >= 3  # high or extreme

    # ---- 计算 worthWaiting ----
    worth_waiting = _determine_worth_waiting(
        wait_tolerance, estimated_wait, wait_risk_high,
        core_value_strong, scene,
    )

    # ---- 计算 maxSuggestedWaitMinutes ----
    max_suggested = _calculate_max_suggested_wait(
        wait_tolerance, estimated_wait, core_value_strong,
        waiting_risk, scene,
    )

    # ---- 生成 reason ----
    reason = _generate_reason(
        worth_waiting, wait_tolerance, estimated_wait,
        core_value_strong, waiting_risk, priority_aspects,
        distance_minutes, timing,
    )

    # ---- 生成 switchToPlanBIf ----
    switch_to_plan_b = _generate_switch_to_plan_b(plan_b, max_suggested, distance_minutes)

    # ---- 计算总行动成本 ----
    total_action_cost = None
    if distance_minutes is not None and max_suggested is not None:
        total_action_cost = distance_minutes + max_suggested

    return {
        "worthWaiting": worth_waiting,
        "maxSuggestedWaitMinutes": max_suggested,
        "reason": reason,
        "switchToPlanBIf": switch_to_plan_b,
        "distanceMinutes": distance_minutes,
        "totalActionCostMinutes": total_action_cost,
    }


# ============================================================
# 内部函数
# ============================================================

def _find_top_restaurant(
    top_recommendation: dict,
    decision_ranking: list[dict],
) -> Optional[dict]:
    """从 decisionRanking 中找到首选餐厅对象。"""
    top_id = top_recommendation.get("restaurantId", "")
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if rest.get("id") == top_id:
            return rest
    # 如果 decisionRanking 非空，取第一个
    if decision_ranking:
        return decision_ranking[0].get("restaurant")
    return None


def _get_estimated_wait(restaurant: Optional[dict]) -> int:
    """获取预估等位时间。"""
    if not restaurant:
        return 0
    # 优先从 queueInfo 取
    queue_info = restaurant.get("queueInfo", {})
    if isinstance(queue_info, dict):
        est = queue_info.get("estimatedWaitMinutes", 0)
        if est:
            return est
    # 从 waitingRisk 推断
    risk = restaurant.get("waitingRisk", "none")
    risk_estimates = {
        "none": 0, "low": 10, "medium": 25, "high": 40, "extreme": 60,
    }
    return risk_estimates.get(risk, 0)


def _is_core_value_strong(
    top_recommendation: dict,
    meal_intent: dict,
    top_restaurant: Optional[dict],
) -> bool:
    """
    判断首选在用户最重视维度上是否非常强。

    策略：如果 recommendationReasons 中包含优先维度相关的理由，
    或 restaurant 在优先维度上评分较高（>= 4.0），则认为核心价值突出。
    """
    priority_aspects = set(meal_intent.get("priorityAspects", []))

    # 从推荐理由中判断
    reasons = top_recommendation.get("recommendationReasons", [])
    aspect_keywords = {
        "taste": ["口味", "味道", "好吃"],
        "environment": ["环境", "氛围", "安静", "装修"],
        "service": ["服务", "态度"],
        "value": ["性价比", "实惠"],
        "photo": ["拍照", "出片"],
        "ingredient": ["食材", "新鲜"],
        "consistency": ["稳定", "靠谱"],
    }

    for aspect in priority_aspects:
        keywords = aspect_keywords.get(aspect, [])
        for reason in reasons:
            for kw in keywords:
                if kw in reason:
                    return True

    # 从餐厅评分判断
    aspect_score_map = {
        "taste": "tasteScore",
        "environment": "environmentScore",
        "service": "serviceScore",
        "value": "valueScore",
        "photo": "photoSocialScore",
        "ingredient": "ingredientScore",
        "consistency": "consistencyScore",
    }

    if top_restaurant:
        for aspect in priority_aspects:
            score_key = aspect_score_map.get(aspect)
            if score_key:
                score = top_restaurant.get(score_key, 0)
                if score >= 4.0:
                    return True

    return False


def _determine_worth_waiting(
    wait_tolerance: Optional[int],
    estimated_wait: int,
    wait_risk_high: bool,
    core_value_strong: bool,
    scene: str,
) -> bool:
    """判断值不值得等。"""
    # 等位风险高且核心价值不突出 → 不值得
    if wait_risk_high and not core_value_strong:
        return False

    # 用户明确不想排队（容忍 <= 15 分钟）且预估等位超过容忍 → 不值得
    if wait_tolerance is not None and wait_tolerance <= 15 and estimated_wait > wait_tolerance:
        return False

    # 核心价值突出 → 值得
    if core_value_strong:
        return True

    # 一般情况 → 如果预估等位不超过 30 分钟，值得
    return estimated_wait <= 30


def _calculate_max_suggested_wait(
    wait_tolerance: Optional[int],
    estimated_wait: int,
    core_value_strong: bool,
    waiting_risk: str,
    scene: str,
) -> int:
    """
    计算建议最多等多久。

    策略：
    - 用户明确不想排队（容忍 <= 15）：建议上限 = min(容忍, 15)
    - 用户提了容忍但较宽松：建议上限 = min(容忍, 30)
    - 用户没提等待：
      - 核心价值突出：建议最多等 30 分钟
      - 核心价值一般：建议最多等 20 分钟
      - 等位风险高：建议最多等 15 分钟
    """
    # 用户明确不想排队
    if wait_tolerance is not None and wait_tolerance <= 15:
        return min(wait_tolerance, 15)

    # 用户提了容忍
    if wait_tolerance is not None:
        if core_value_strong:
            return min(wait_tolerance, 45)
        else:
            return min(wait_tolerance, 30)

    # 用户没提等待
    risk_val = _RISK_VALUE.get(waiting_risk, 0)
    if risk_val >= 3:  # high or extreme
        return 15
    if core_value_strong:
        return 30
    return 20


def _generate_reason(
    worth_waiting: bool,
    wait_tolerance: Optional[int],
    estimated_wait: int,
    core_value_strong: bool,
    waiting_risk: str,
    priority_aspects: list[str],
    distance_minutes: Optional[int] = None,
    timing: str = "unknown",
) -> str:
    """
    生成等位建议原因。

    重要：如果用户没提等待，不出现"超出容忍"措辞。
    新增：如果 distanceMinutes 可用，合并路程+等待形成总行动成本说明。
    """
    parts: list[str] = []
    risk_val = _RISK_VALUE.get(waiting_risk, 0)
    user_specified_wait = wait_tolerance is not None
    has_distance = distance_minutes is not None and distance_minutes > 0

    if worth_waiting:
        if core_value_strong:
            aspect_labels = {
                "taste": "口味", "environment": "环境", "service": "服务",
                "value": "性价比", "photo": "拍照", "ingredient": "食材",
                "consistency": "稳定性",
            }
            aspect_names = [aspect_labels.get(a, a) for a in priority_aspects[:2]]
            if aspect_names:
                parts.append(f"这家在你最在意的{'、'.join(aspect_names)}方面表现突出")
            else:
                parts.append("这家综合适配度最高")
            if has_distance:
                parts.append(f"预计约 {distance_minutes} 分钟到店")
            if estimated_wait > 0:
                if has_distance:
                    parts.append(f"到店后可能还需等约 {estimated_wait} 分钟")
                else:
                    parts.append(f"虽然可能需要等约 {estimated_wait} 分钟")
            parts.append("值得等")
        else:
            if has_distance:
                parts.append(f"预计约 {distance_minutes} 分钟到店")
            if estimated_wait > 0:
                parts.append(f"预计等位约 {estimated_wait} 分钟")
            parts.append("在可接受范围内")
    else:
        # 不值得等
        if risk_val >= 3:
            parts.append("这家等位风险较高")
        if not core_value_strong:
            parts.append("核心优势不够突出")
        if user_specified_wait and estimated_wait > wait_tolerance:
            parts.append(f"可能超过你的 {wait_tolerance} 分钟容忍")
        elif estimated_wait > 30:
            parts.append(f"预计等位 {estimated_wait} 分钟，偏长")
        # 路程+等待总成本偏高时提示
        if has_distance:
            total_cost = distance_minutes + estimated_wait
            if total_cost > 40 or (timing == "eat_now" and total_cost > 25):
                parts.append(f"路程约 {distance_minutes} 分钟加等待 {estimated_wait} 分钟，总行动成本偏高")
                if timing == "eat_now":
                    parts.append("建议直接切 Plan B")
        parts.append("不建议等太久")

    return "，".join(parts) if parts else "建议根据现场情况判断"


def _generate_switch_to_plan_b(
    plan_b: Optional[dict],
    max_suggested_wait: int,
    distance_minutes: Optional[int] = None,
) -> str:
    """生成切换到 Plan B 的条件。"""
    if not plan_b:
        return ""

    plan_b_name = plan_b.get("restaurant", {}).get("name", "")
    plan_b_dist = plan_b.get("restaurant", {}).get("distanceMinutes")
    triggers = plan_b.get("triggerConditions", [])

    dist_hint = ""
    if plan_b_dist is not None and plan_b_dist > 0:
        dist_hint = f"，它预计约 {plan_b_dist} 分钟到店"

    if triggers and plan_b_name:
        first_trigger = triggers[0]
        return f"如果等位超过 {max_suggested_wait} 分钟，建议直接去「{plan_b_name}」——{first_trigger}{dist_hint}"
    elif plan_b_name:
        return f"如果等位超过 {max_suggested_wait} 分钟，建议直接去「{plan_b_name}」{dist_hint}"
    return ""
