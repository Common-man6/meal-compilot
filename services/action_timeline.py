# -*- coding: utf-8 -*-
"""
行动时间线模块 —— action_timeline.py

把"选哪家、最多等多久、什么时候换 Plan B"转成行动步骤。

核心原则：
1. 预计到店时间用 topRecommendation.restaurant.distanceMinutes 推导
2. 等待上限来自 waitWorthAdvice.maxSuggestedWaitMinutes
3. 如果有 planB 或 decisionRoute.fallbacks，等待上限步骤中说明超过后切换到 B
4. 如果用户明确不想排队，更果断，强调到店先确认等位
5. 不输出具体时钟时间，只输出相对时间
6. 不声称真实排队预测
7. 不编造真实等待时间
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def generate_action_timeline(
    top_recommendation: dict,
    meal_intent: dict,
    wait_worth_advice: Optional[dict] = None,
    plan_b: Optional[dict] = None,
    decision_route: Optional[dict] = None,
    decision_ranking: Optional[list[dict]] = None,
) -> dict:
    """
    生成行动时间线。

    Args:
        top_recommendation: 首选推荐
        meal_intent: 饭局画像
        wait_worth_advice: 等位建议（可为 None）
        plan_b: 备选方案（可为 None）
        decision_route: 决策路线（可为 None）
        decision_ranking: 决策榜（可为 None）

    Returns:
        actionTimeline 字典
    """
    try:
        return _generate_timeline_impl(
            top_recommendation, meal_intent, wait_worth_advice,
            plan_b, decision_route, decision_ranking,
        )
    except Exception as e:
        logger.warning(f"actionTimeline 生成失败: {e}")
        return _build_empty_timeline()


def _generate_timeline_impl(
    top_recommendation: dict,
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
    plan_b: Optional[dict],
    decision_route: Optional[dict],
    decision_ranking: Optional[list[dict]],
) -> dict:
    """核心生成逻辑。"""

    # ---- 获取关键数据 ----
    distance_minutes = _get_distance_minutes(top_recommendation, decision_ranking)
    max_wait = _get_max_wait(wait_worth_advice)
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    avoid_risks = meal_intent.get("avoidRisks", [])
    no_queue = "long_queue" in avoid_risks or (wait_tolerance is not None and wait_tolerance <= 15)

    # ---- 确定备选切换目标 ----
    fallback_target = _get_fallback_target(plan_b, decision_route)

    # ---- 构建步骤 ----
    steps: list[dict] = []

    # Step 1: 现在出发
    steps.append(_build_departure_step(meal_intent, top_recommendation, no_queue))

    # Step 2: 预计到店
    steps.append(_build_arrival_step(distance_minutes, top_recommendation))

    # Step 3: 确认等位 / 直接入座
    steps.append(_build_queue_check_step(no_queue, distance_minutes))

    # Step 4: 等待上限（如果需要等位）
    if max_wait > 0 or not no_queue:
        steps.append(_build_wait_limit_step(max_wait, fallback_target, no_queue, wait_tolerance, distance_minutes))

    # Step 5: 如果等位超限，切换备选
    if fallback_target and (max_wait > 0 or no_queue):
        steps.append(_build_switch_step(fallback_target, max_wait, wait_tolerance, distance_minutes))

    # ---- 生成摘要 ----
    summary = _build_summary(steps, top_recommendation, distance_minutes, max_wait, fallback_target)

    # ---- CTA ----
    cta = _build_cta(no_queue, fallback_target, meal_intent)

    return {
        "summary": summary,
        "steps": steps,
        "cta": cta,
        "dataNote": "基于 demo 合成距离和等待风险估算，不代表真实排队时间。",
    }


# ============================================================
# 内部函数
# ============================================================

def _get_distance_minutes(
    top_recommendation: dict,
    decision_ranking: Optional[list[dict]],
) -> int:
    """获取预计到店时间（分钟）。"""
    # 从 topRecommendation 中的 restaurant 对象获取
    restaurant = top_recommendation.get("restaurant", {})
    if isinstance(restaurant, dict):
        dm = restaurant.get("distanceMinutes")
        if dm is not None:
            return dm

    # 从 decisionRanking 中查找
    if decision_ranking:
        top_id = top_recommendation.get("restaurantId", "")
        for item in decision_ranking:
            rest = item.get("restaurant", {})
            if rest.get("id") == top_id:
                dm = rest.get("distanceMinutes")
                if dm is not None:
                    return dm

    return 20  # 默认 20 分钟


def _get_max_wait(wait_worth_advice: Optional[dict]) -> int:
    """获取建议最多等多久。"""
    if wait_worth_advice:
        return wait_worth_advice.get("maxSuggestedWaitMinutes", 0)
    return 0


def _get_fallback_target(
    plan_b: Optional[dict],
    decision_route: Optional[dict],
) -> Optional[str]:
    """获取备选切换目标名称。"""
    # 优先从 decisionRoute 获取 B
    if decision_route:
        fallbacks = decision_route.get("fallbacks", [])
        if fallbacks:
            b_restaurant = fallbacks[0].get("restaurant", {})
            b_name = b_restaurant.get("name", "")
            if b_name:
                return b_name

    # 从 planB 获取
    if plan_b:
        plan_b_restaurant = plan_b.get("restaurant", {})
        if isinstance(plan_b_restaurant, dict):
            name = plan_b_restaurant.get("name", "")
            if name:
                return name

    return None


def _build_departure_step(
    meal_intent: dict,
    top_recommendation: dict,
    no_queue: bool,
) -> dict:
    """构建"现在出发"步骤。"""
    top_name = top_recommendation.get("restaurantName", "首选餐厅")

    action = f"出发去「{top_name}」"
    if no_queue:
        action += "，到店先确认等位情况"

    return {
        "label": "现在出发",
        "timeOffsetMinutes": 0,
        "action": action,
        "target": top_name,
    }


def _build_arrival_step(
    distance_minutes: int,
    top_recommendation: dict,
) -> dict:
    """构建"预计到店"步骤。"""
    top_name = top_recommendation.get("restaurantName", "首选餐厅")

    if distance_minutes <= 0:
        action = "到店确认等位"
    elif distance_minutes <= 10:
        action = f"约 {distance_minutes} 分钟后到店，确认等位"
    else:
        action = f"约 {distance_minutes} 分钟后到店"

    return {
        "label": "预计到店",
        "timeOffsetMinutes": distance_minutes,
        "action": action,
        "target": top_name,
    }


def _build_queue_check_step(
    no_queue: bool,
    distance_minutes: int,
) -> dict:
    """构建"确认等位"步骤。"""
    if no_queue:
        action = "到店先问等位时间，超限直接切换备选"
    else:
        action = "到店后确认是否需要等位"

    return {
        "label": "到店确认",
        "timeOffsetMinutes": distance_minutes,
        "action": action,
        "target": "",
    }


def _build_wait_limit_step(
    max_wait: int,
    fallback_target: Optional[str],
    no_queue: bool,
    wait_tolerance: Optional[int],
    distance_minutes: int,
) -> dict:
    effective_wait = max_wait if max_wait > 0 else (wait_tolerance or 15)
    """构建"等待上限"步骤。"""
    if no_queue:
        # 不想排队的人
        if fallback_target:
            action = f"等位超限（建议最多 {effective_wait} 分钟），直接去「{fallback_target}」"
        else:
            action = f"等位超限（建议最多 {effective_wait} 分钟），考虑换店"
    else:
        if max_wait > 0:
            if fallback_target:
                action = f"最多等 {max_wait} 分钟，超过则切换到「{fallback_target}」"
            else:
                action = f"建议最多等 {max_wait} 分钟"
        else:
            action = "根据现场情况决定是否等位"

    # 等待上限的相对时间 = 到店时间 + 等待时间
    effective_wait = max_wait if max_wait > 0 else (wait_tolerance or 15)

    return {
        "label": "等待上限",
        "timeOffsetMinutes": distance_minutes + effective_wait,
        "action": action,
        "target": fallback_target or "",
    }


def _build_switch_step(
    fallback_target: str,
    max_wait: int,
    wait_tolerance: Optional[int],
    distance_minutes: int,
) -> dict:
    """构建"切换备选"步骤。"""
    action = f"切换到「{fallback_target}」"
    if max_wait > 0:
        action += f"（已超过 {max_wait} 分钟等待上限）"

    return {
        "label": "切换备选",
        "timeOffsetMinutes": distance_minutes + (max_wait if max_wait > 0 else (wait_tolerance or 15)) + 5,  # 切换需要一点缓冲
        "action": action,
        "target": fallback_target,
    }


def _build_summary(
    steps: list[dict],
    top_recommendation: dict,
    distance_minutes: int,
    max_wait: int,
    fallback_target: Optional[str],
) -> str:
    """生成摘要。"""
    top_name = top_recommendation.get("restaurantName", "首选餐厅")

    parts: list[str] = []

    if distance_minutes > 0:
        parts.append(f"约 {distance_minutes} 分钟到「{top_name}」")

    if max_wait > 0:
        parts.append(f"最多等 {max_wait} 分钟")

    if fallback_target:
        parts.append(f"超限则切换「{fallback_target}」")

    if not parts:
        parts.append(f"出发去「{top_name}」")

    return " → ".join(parts)


def _build_cta(
    no_queue: bool,
    fallback_target: Optional[str],
    meal_intent: dict,
) -> str:
    """生成 CTA（行动号召）。"""
    parts: list[str] = []

    parts.append("建议出发前先查看排队/取号状态")

    if fallback_target:
        parts.append("到店后如果等待超过上限，直接切换备选路线")

    if no_queue:
        parts.append("不想排队的话，优先选择等位风险低的备选")

    return "；".join(parts)


def _build_empty_timeline() -> dict:
    """构建空的时间线（生成失败时使用）。"""
    return {
        "summary": "行动时间线生成失败",
        "steps": [],
        "cta": "建议出发前确认排队情况",
        "dataNote": "基于 demo 合成距离和等待风险估算，不代表真实排队时间。",
    }
