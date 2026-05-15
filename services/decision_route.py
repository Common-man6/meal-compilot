# -*- coding: utf-8 -*-
"""
决策路线模块 —— decision_route.py

基于已有决策结果，生成 A/B/C 可执行备选路线。

核心原则：
1. primary 来自 finalDecision.pick 或 topRecommendation
2. B 优先复用已有 planB
3. C 从 decisionRanking 中选择与 A/B 不同、且硬约束风险较低的候选
4. B 和 C 的 trigger 必须具体
5. tradeOff 讲取舍，不只讲分数
6. 不写新的评分公式，复用现有排序和原因字段
7. 如果没有合适 C，fallbacks 只返回 B
8. 不按餐厅 name/id 硬编码
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# 风险等级转数值
_RISK_VALUE = {"none": 0, "low": 1, "medium": 2, "high": 3, "extreme": 4}


def _reason_text(reason: Any) -> str:
    if isinstance(reason, str):
        return reason
    if isinstance(reason, dict):
        for key in ("description", "message", "reason", "label", "code"):
            value = reason.get(key)
            if value:
                return str(value)
    return str(reason)


def _first_reason_text(value: Any) -> str:
    if isinstance(value, list):
        return _reason_text(value[0]) if value else ""
    if value:
        return _reason_text(value)
    return ""


def _restaurant_display_name(rest: dict) -> str:
    return (
        rest.get("restaurantName")
        or rest.get("name")
        or rest.get("displayName")
        or "暂无第三备选"
    )


def _repair_mojibake(value: Any) -> Any:
    if isinstance(value, str):
        fixed = value
        replacements = {
            "\u00e4\u00bc\u02dc\u00e5\u0160\u00bf\u00ef\u00bc\u0161": "优势：",
            "\u00e9\u0153\u20ac\u00e8\u00a6\u0081\u00e6\u017d\u00a5\u00e5\u008f\u2014\u00ef\u00bc\u0161": "需要接受：",
            "\u00ef\u00bc\u203a": "；",
            "\u00e3\u20ac\u0081": "、",
        }
        for bad, good in replacements.items():
            fixed = fixed.replace(bad, good)
        for _ in range(2):
            if not any(mark in fixed for mark in ("\u00c3", "\u00c2", "\ufffd", "\u00e4", "\u00e5", "\u00e7", "\u00e6")):
                break
            try:
                fixed = fixed.encode("cp1252").decode("utf-8")
                continue
            except UnicodeError:
                pass
            try:
                fixed = fixed.encode("latin1").decode("utf-8")
            except UnicodeError:
                break
        return fixed
    if isinstance(value, list):
        return [_repair_mojibake(item) for item in value]
    if isinstance(value, dict):
        return {key: _repair_mojibake(item) for key, item in value.items()}
    return value


def generate_decision_route(
    final_decision: dict,
    top_recommendation: dict,
    plan_b: Optional[dict],
    decision_ranking: list[dict],
    meal_intent: dict,
    wait_worth_advice: Optional[dict] = None,
) -> dict:
    """
    生成 A/B/C 决策路线。

    Args:
        final_decision: 纠结终结器结果
        top_recommendation: 首选推荐
        plan_b: 备选方案（可为 None）
        decision_ranking: 决策榜
        meal_intent: 饭局画像
        wait_worth_advice: 等位建议（可为 None）

    Returns:
        decisionRoute 字典
    """
    try:
        route = _generate_decision_route_impl(
            final_decision, top_recommendation, plan_b,
            decision_ranking, meal_intent, wait_worth_advice,
        )
        return _repair_mojibake(route)
    except Exception as e:
        logger.warning(f"decisionRoute 生成失败: {e}")
        return _build_empty_route(top_recommendation)


def _generate_decision_route_impl(
    final_decision: dict,
    top_recommendation: dict,
    plan_b: Optional[dict],
    decision_ranking: list[dict],
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
) -> dict:
    """决策路线生成核心逻辑。"""

    # ---- Step 1: 确定 primary ----
    primary = _build_primary(final_decision, top_recommendation)

    # ---- Step 2: 确定 B（优先复用 planB）----
    fallbacks: list[dict] = []
    used_ids = {primary.get("restaurantId", "")}
    fallback_b = _build_fallback_b(plan_b, meal_intent, wait_worth_advice)
    if fallback_b:
        fallbacks.append(fallback_b)
        used_ids.add(fallback_b.get("restaurant", {}).get("id", ""))

    # ---- Step 3: 确定 C（从 decisionRanking 中选择）----
    fallback_c = _build_fallback_c(
        decision_ranking, meal_intent, used_ids, plan_b, wait_worth_advice,
    )
    if fallback_c:
        fallbacks.append(fallback_c)

    # ---- Step 4: 生成路线摘要 ----
    route_summary = _build_route_summary(primary, fallbacks, meal_intent)

    return {
        "primary": primary,
        "fallbacks": fallbacks,
        "routeSummary": route_summary,
        "dataNote": "基于 demo 合成数据生成，仅用于产品逻辑验证。",
    }


# ============================================================
# 内部函数
# ============================================================

def _build_primary(final_decision: dict, top_recommendation: dict) -> dict:
    """
    构建首选路线 A。

    优先从 finalDecision.pick 获取，其次从 topRecommendation 获取。
    """
    pick = final_decision.get("pick", {}) if final_decision else {}

    restaurant_id = pick.get("restaurantId", "") or top_recommendation.get("restaurantId", "")
    restaurant_name = pick.get("restaurantName", "") or top_recommendation.get("restaurantName", "")

    # 构建推荐原因
    reason = _first_reason_text(pick.get("whyThisOne"))
    if not reason:
        reason = _first_reason_text(final_decision.get("whyThisOne") if final_decision else "")
    if not reason:
        reason = _first_reason_text(top_recommendation.get("recommendationReasons", []))
    if not reason:
        reason = f"「{restaurant_name}」综合适配度最高"

    return {
        "restaurantId": restaurant_id,
        "restaurantName": restaurant_name,
        "reason": reason,
    }


def _build_fallback_b(
    plan_b: Optional[dict],
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
) -> Optional[dict]:
    """
    构建备选路线 B。

    优先复用已有 planB，生成具体的 trigger 和 tradeOff。
    """
    if not plan_b:
        return None

    plan_b_restaurant = plan_b.get("restaurant", {})
    if not plan_b_restaurant:
        return None

    # ---- trigger：触发切换到 B 的条件 ----
    trigger = _derive_b_trigger(meal_intent, wait_worth_advice, plan_b)

    # ---- tradeOff：B 相对 A 的取舍 ----
    trade_off = _derive_b_tradeoff(plan_b, meal_intent)

    # ---- bestFor：B 最适合的场景 ----
    best_for = _derive_b_best_for(plan_b, meal_intent)

    return {
        "level": "B",
        "restaurant": {
            "id": plan_b_restaurant.get("id", ""),
            "name": plan_b_restaurant.get("name", ""),
            "cuisine": plan_b_restaurant.get("cuisine", ""),
            "avgPrice": plan_b_restaurant.get("avgPrice"),
            "distanceMinutes": plan_b_restaurant.get("distanceMinutes"),
        },
        "trigger": trigger,
        "tradeOff": trade_off,
        "bestFor": best_for,
    }


def _derive_b_trigger(
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
    plan_b: dict,
) -> str:
    """推导 B 的触发条件。"""
    parts: list[str] = []

    # 等位触发
    if wait_worth_advice:
        max_wait = wait_worth_advice.get("maxSuggestedWaitMinutes", 0)
        if max_wait > 0:
            parts.append(f"首选等待超过 {max_wait} 分钟")

    # 用户不想排队
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None and wait_tolerance <= 15:
        parts.append("到店发现需要排队")

    # 预算触发
    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None and budget_max <= 80:
        parts.append("同行临时更在意预算")

    # 饮食约束触发
    diet_constraints = meal_intent.get("dietConstraints", [])
    if diet_constraints:
        parts.append("首选无法满足饮食约束")

    # 使用 planB 的 triggerConditions 补充
    trigger_conditions = plan_b.get("triggerConditions", [])
    if trigger_conditions and not parts:
        # 取第一条触发条件作为核心
        first_trigger = trigger_conditions[0] if isinstance(trigger_conditions[0], str) else str(trigger_conditions[0])
        parts.append(first_trigger)

    if not parts:
        parts.append("首选不可用或等位过长")

    return parts[0]


def _derive_b_tradeoff(plan_b: dict, meal_intent: dict) -> str:
    """推导 B 相对 A 的取舍。"""
    parts: list[str] = []

    # 从 planB 的 tradeOffSummary 中提取
    trade_off_summary = plan_b.get("tradeOffSummary", "")
    if trade_off_summary:
        parts.append(trade_off_summary)

    # 从 planB 的 boostReasons / penaltyReasons 补充
    boost_reasons = plan_b.get("boostReasons", [])
    penalty_reasons = plan_b.get("penaltyReasons", [])

    if boost_reasons and not parts:
        boost_text = "、".join(boost_reasons[:2])
        parts.append(f"优势：{boost_text}")

    if penalty_reasons:
        penalty_text = "、".join(penalty_reasons[:2])
        parts.append(f"需要接受：{penalty_text}")

    if not parts:
        parts.append("综合评分略低，但硬约束风险更小")

    return "；".join(parts)


def _derive_b_best_for(plan_b: dict, meal_intent: dict) -> str:
    """推导 B 最适合的场景。"""
    plan_b_restaurant = plan_b.get("restaurant", {})

    # 从 planB 的 bestForScenario 提取
    best_for_scenario = plan_b.get("bestForScenario", "")
    if best_for_scenario:
        return best_for_scenario

    # 从餐厅属性推导
    parts: list[str] = []
    waiting_risk = plan_b_restaurant.get("waitingRisk", "none")
    if _RISK_VALUE.get(waiting_risk, 0) <= 1:
        parts.append("等位时间短")

    distance = plan_b_restaurant.get("distanceMinutes")
    if distance is not None and distance <= 15:
        parts.append("距离近")

    avg_price = plan_b_restaurant.get("avgPrice")
    budget_max = meal_intent.get("budgetMax")
    if avg_price is not None and budget_max is not None and avg_price <= budget_max:
        parts.append("预算内")

    if parts:
        return f"适合「{'、'.join(parts)}」的情况"

    return "适合首选不合适时快速切换"


def _build_fallback_c(
    decision_ranking: list[dict],
    meal_intent: dict,
    used_ids: set[str],
    plan_b: Optional[dict],
    wait_worth_advice: Optional[dict],
) -> Optional[dict]:
    """
    构建备选路线 C。

    从 decisionRanking 中选择与 A/B 不同、且硬约束风险较低的候选。
    """
    if len(decision_ranking) < 3:
        return None

    # 收集候选：排除已用 ID
    candidates = []
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if not rest:
            continue
        rid = rest.get("id", "")
        if rid in used_ids:
            continue
        candidates.append(item)

    if not candidates:
        return None

    # ---- 筛选硬约束风险较低的候选 ----
    safe_candidates = _filter_safe_candidates(candidates, meal_intent)

    # 如果没有安全候选，说明没有合适的 C
    if not safe_candidates:
        return None

    # 取排名第一的安全候选
    chosen = safe_candidates[0]
    rest = chosen.get("restaurant", {})

    # ---- trigger ----
    trigger = _derive_c_trigger(meal_intent, wait_worth_advice)

    # ---- tradeOff ----
    trade_off = _derive_c_tradeoff(chosen, meal_intent)

    # ---- bestFor ----
    best_for = _derive_c_best_for(chosen, meal_intent)

    return {
        "level": "C",
        "restaurant": {
            "id": rest.get("id", ""),
            "name": _restaurant_display_name(rest),
            "cuisine": rest.get("cuisine", ""),
            "avgPrice": rest.get("avgPrice"),
            "distanceMinutes": rest.get("distanceMinutes"),
        },
        "trigger": trigger,
        "tradeOff": trade_off,
        "bestFor": best_for,
    }


def _filter_safe_candidates(
    candidates: list[dict],
    meal_intent: dict,
) -> list[dict]:
    """筛选硬约束风险较低的候选。"""
    diet_constraints = meal_intent.get("dietConstraints", [])
    budget_max = meal_intent.get("budgetMax")
    avoid_risks = meal_intent.get("avoidRisks", [])

    safe = []
    for item in candidates:
        rest = item.get("restaurant", {})
        score_result = item.get("scoreResult", {})

        # 检查硬约束警告
        hard_warnings = score_result.get("hardConstraintWarnings", [])
        severe_warnings = [w for w in hard_warnings if w.get("severity") == "severe"]
        hard_penalties = [
            p for p in item.get("penaltyReasons", [])
            if isinstance(p, dict)
            and (p.get("constraint_level") == "hard" or p.get("severity") == "severe")
        ]
        if severe_warnings or hard_penalties:
            continue

        # 检查预算严重超支
        avg_price = rest.get("avgPrice")
        if budget_max is not None and avg_price is not None:
            if avg_price > budget_max * 1.5:
                continue

        # 检查高风险规避
        high_risk_fields = {
            "fakeReviewRisk": "fake_reviews",
            "influencerHypeRisk": "influencer_hype",
            "preparedFoodRisk": "prepared_food",
        }
        has_avoided_high_risk = False
        for risk_field, risk_key in high_risk_fields.items():
            if risk_key in avoid_risks and rest.get(risk_field) in ("high", "extreme"):
                has_avoided_high_risk = True
                break
        if has_avoided_high_risk:
            continue

        safe.append(item)

    # 如果过滤后为空，返回原始候选列表（不做硬约束过滤，但至少给一个选择）
    return safe if safe else candidates[:1]


def _derive_c_trigger(
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
) -> str:
    """推导 C 的触发条件。"""
    parts: list[str] = []

    # B 也满座或距离过远
    parts.append("B 店也满座或距离过远")

    # 预算变化
    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None and budget_max <= 80:
        parts.append("预算需要更低的选项")

    # 饮食约束变化
    diet_constraints = meal_intent.get("dietConstraints", [])
    if diet_constraints:
        parts.append("需要更稳妥的饮食约束保障")

    if len(parts) == 1:
        return parts[0]

    return parts[0]  # 返回最核心的触发条件


def _derive_c_tradeoff(chosen: dict, meal_intent: dict) -> str:
    """推导 C 的取舍。"""
    rest = chosen.get("restaurant", {})
    score_result = chosen.get("scoreResult", {})
    top_level_boosts = chosen.get("boostReasons", [])
    top_level_penalties = chosen.get("penaltyReasons", [])
    top_level_parts: list[str] = []
    if top_level_boosts:
        top_level_parts.append("优势：" + "、".join(_reason_text(r) for r in top_level_boosts[:2]))
    if top_level_penalties:
        top_level_parts.append("需要接受：" + "、".join(_reason_text(r) for r in top_level_penalties[:2]))
    if top_level_parts:
        return "；".join(top_level_parts)

    parts: list[str] = []

    # 从评分结果推导取舍
    boost_reasons = score_result.get("boostReasons", [])
    penalty_reasons = score_result.get("penaltyReasons", [])

    if boost_reasons:
        boost_text = "、".join(boost_reasons[:2])
        parts.append(f"优势：{boost_text}")

    if penalty_reasons:
        penalty_text = "、".join(penalty_reasons[:2])
        parts.append(f"需要接受：{penalty_text}")

    # 从排名推导
    rank = chosen.get("rank", 0)
    if rank > 2:
        parts.append(f"排名靠后（第 {rank} 名），综合适配度不如首选")

    if not parts:
        parts.append("硬约束风险最低，但综合评分一般")

    return "；".join(parts)


def _derive_c_best_for(chosen: dict, meal_intent: dict) -> str:
    """推导 C 最适合的场景。"""
    rest = chosen.get("restaurant", {})

    parts: list[str] = []

    waiting_risk = rest.get("waitingRisk", "none")
    if _RISK_VALUE.get(waiting_risk, 0) <= 1:
        parts.append("几乎不用等")

    avg_price = rest.get("avgPrice")
    budget_max = meal_intent.get("budgetMax")
    if avg_price is not None and budget_max is not None and avg_price <= budget_max * 0.7:
        parts.append("价格更实惠")

    if not parts:
        parts.append("最稳妥的保底选择")

    return f"适合「{'、'.join(parts)}」的情况"


def _build_route_summary(
    primary: dict,
    fallbacks: list[dict],
    meal_intent: dict,
) -> str:
    """生成路线摘要。"""
    primary_name = primary.get("restaurantName", "首选")

    if not fallbacks:
        return f"首选「{primary_name}」，暂无更稳妥的第三选择"

    if len(fallbacks) == 1:
        b_name = fallbacks[0].get("restaurant", {}).get("name", "备选")
        b_trigger = fallbacks[0].get("trigger", "首选不可用时")
        return f"首选「{primary_name}」→ {b_trigger}时切换到「{b_name}」。暂无更稳妥的第三选择"

    b_name = fallbacks[0].get("restaurant", {}).get("name", "备选 B")
    c_name = fallbacks[1].get("restaurant", {}).get("name", "备选 C")
    return (
        f"首选「{primary_name}」→ "
        f"首选等位过长或不满足约束时去「{b_name}」→ "
        f"B 店也不行时去「{c_name}」"
    )


def _build_empty_route(top_recommendation: dict) -> dict:
    """构建空的决策路线（生成失败时使用）。"""
    return {
        "primary": {
            "restaurantId": top_recommendation.get("restaurantId", ""),
            "restaurantName": top_recommendation.get("restaurantName", ""),
            "reason": "路线生成失败，仅展示首选",
        },
        "fallbacks": [],
        "routeSummary": "决策路线生成失败",
        "dataNote": "基于 demo 合成数据生成，仅用于产品逻辑验证。",
    }
