# -*- coding: utf-8 -*-
"""
Plan B 备选方案模块 —— plan_b.py

根据首选餐厅和候选列表，生成差异化备选方案。
所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。

核心改造：复用主评分体系
- Plan B 候选应复用 scorer.py 的 score_restaurant 或主评分结果
- 不维护独立 15 分制
- Plan B 在主评分基础上额外考虑：等位更短、距离更近、风险更低、
  不严重超预算、不违反饮食限制、不违反用户明确硬约束
- Plan B 不得违反 mealIntent.explicitConstraints
- tradeOffSummary 基于主评分结果、boostReasons、penaltyReasons、
  hardConstraintWarnings、首选与备选差异生成
- 不按餐厅 name/id 指定 Plan B
"""
from __future__ import annotations

from typing import List, Dict, Any, Optional

from .intent_parser import VALID_DIET_CONSTRAINTS
from .constraint_engine import evaluate_candidate_feasibility, normalize_cuisine_name, normalize_cuisine_preferences


# 风险等级转数值
RISK_LEVEL_VALUE: dict[str, int] = {"none": 0, "low": 1, "medium": 2, "high": 3}


def risk_level_value(level: str) -> int:
    """风险等级转数值（用于比较）"""
    return RISK_LEVEL_VALUE.get(level, 0)


def generate_plan_b(
    top_restaurant: dict,
    candidates: list[dict],
    meal_intent: dict,
    all_scored: Optional[list[dict]] = None,
) -> Optional[dict]:
    """
    生成 Plan B 备选方案 —— 复用主评分体系，尊重预算和硬约束。

    流程：
    1. 硬约束过滤：淘汰严重违反预算/饮食/等位的候选
    2. 复用主评分排序：优先选择主评分最高的候选
    3. 差异化增强：在主评分基础上，额外考虑等位/距离/风险优势
    4. 生成个性化触发条件和权衡说明

    Args:
        top_restaurant: 首选餐厅
        candidates: 候选餐厅列表
        meal_intent: 饭局画像
        all_scored: 主评分结果列表（来自 rank_restaurants 的 allScored），
                    每项含 restaurant 和 scoreResult

    Returns:
        Plan B 字典，若无合适备选返回 None
    """
    if not candidates:
        return None

    # 构建 restaurant_id → scoreResult 的索引
    score_map: dict[str, dict] = {}
    if all_scored:
        for sr in all_scored:
            rid = sr.get("restaurant", {}).get("id", "")
            if rid:
                score_map[rid] = sr.get("scoreResult", {})

    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    party_size = meal_intent.get("partySize", 2)
    diet_constraints = meal_intent.get("dietConstraints", [])
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提等位
    scene = meal_intent.get("scene", "casual")
    risk_tolerance = meal_intent.get("riskTolerance", "medium")

    # ---- 1. 硬约束过滤 ----
    eligible = []
    for r in candidates:
        feasibility = evaluate_candidate_feasibility(r, meal_intent)
        if feasibility.get("status") == "feasible":
            eligible.append(r)

    # 如果所有候选都被硬约束淘汰，则降级到宽松筛选（允许轻微超预算）
    if not eligible:
        for r in candidates:
            feasibility = evaluate_candidate_feasibility(r, meal_intent)
            if feasibility.get("status") == "risky":
                eligible.append(r)

    # 如果仍然没有候选，返回 None
    if not eligible:
        return None

    # ---- 2. 复用主评分 + 差异化增强评分 ----
    scored = []
    for r in eligible:
        score = _compute_plan_b_score(r, top_restaurant, meal_intent, score_map)
        scored.append({"restaurant": r, "score": score})

    scored.sort(key=lambda x: x["score"], reverse=True)

    # 取得分最高的
    plan_b_restaurant = scored[0]["restaurant"] if scored else None
    if not plan_b_restaurant:
        return None

    # ---- 3. 生成触发条件（个性化） ----
    trigger_conditions = _generate_trigger_conditions(
        top_restaurant, plan_b_restaurant, meal_intent
    )

    # ---- 4. 生成权衡说明（基于主评分结果） ----
    plan_b_score_result = score_map.get(plan_b_restaurant.get("id", ""), {})
    top_score_result = score_map.get(top_restaurant.get("id", ""), {})
    trade_off_summary = _generate_trade_off(
        top_restaurant, plan_b_restaurant, meal_intent,
        top_score_result, plan_b_score_result,
    )

    # ---- 5. 硬约束保障说明 ----
    constraint_guarantees = _generate_constraint_guarantees(
        plan_b_restaurant, meal_intent
    )

    return {
        "restaurant": plan_b_restaurant,
        "triggerConditions": trigger_conditions,
        "tradeOffSummary": trade_off_summary,
        "constraintGuarantees": constraint_guarantees,
    }


# ============================================================
# 内部函数
# ============================================================

def _check_hard_constraints(
    restaurant: dict,
    meal_intent: dict,
    relaxed: bool = False,
) -> list[str]:
    """
    检查候选餐厅是否违反硬约束。

    硬约束：
    1. 预算：人均不应超过预算 * 1.5（宽松模式：* 2.0）
    2. 饮食约束：菜系不应与饮食约束严重冲突
    3. 等位容忍：等位不应超过容忍 * 2（宽松模式：* 3）

    Args:
        restaurant: 候选餐厅
        meal_intent: 饭局画像
        relaxed: 是否使用宽松模式

    Returns:
        违反的约束列表，空列表表示无违反
    """
    violations = []
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    diet_constraints = meal_intent.get("dietConstraints", [])
    cuisine_preferences = normalize_cuisine_preferences(meal_intent.get("cuisinePreference") or [])
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提等位
    scene = meal_intent.get("scene", "casual")
    risk_tolerance = meal_intent.get("riskTolerance", "medium")

    avg_price = restaurant.get("avgPrice", 0)
    budget_multiplier = 2.0 if relaxed else 1.5
    # 预算硬检查：仅当用户明确提了预算时才执行
    if budget_max is not None and avg_price > budget_max * budget_multiplier:
        violations.append(
            f"人均 {avg_price} 元严重超出预算 {budget_max} 元"
        )

    # 饮食约束硬检查
    cuisine = restaurant.get("cuisine", "")
    diet_violations = _check_diet_cuisine_conflict(diet_constraints, cuisine)
    if diet_violations:
        # 宽松模式下，饮食约束仍是硬约束，不放松
        violations.extend(diet_violations)

    # 等位容忍硬检查：仅当用户明确提了等位容忍时才执行
    if wait_tolerance is not None:
        wait_min = restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        wait_multiplier = 3.0 if relaxed else 2.0
        if wait_tolerance <= 15 and wait_min > wait_tolerance * wait_multiplier:
            violations.append(
                f"等位 {wait_min} 分钟严重超出您的 {wait_tolerance} 分钟容忍"
            )

    # 高风险场景的额外约束
    if scene in ("date", "business", "celebration") and risk_tolerance in ("very_low", "low"):
        if restaurant.get("influencerHypeRisk") == "high":
            violations.append("高风险网红店不适合低风险容忍的正式场景")

    return violations


def _check_diet_cuisine_conflict(
    diet_constraints: list[str],
    cuisine: str,
) -> list[str]:
    """
    检查菜系与饮食约束的严重冲突。

    这是硬约束级别的冲突检查（如：不吃辣去川菜馆 = 严重冲突）。
    """
    violations = []
    for constraint in diet_constraints:
        if constraint == "no_spicy":
            spicy_cuisines = ["中餐-川菜", "中餐-湘菜"]
            if cuisine in spicy_cuisines:
                violations.append(f"川/湘菜系与不吃辣约束严重冲突")
        elif constraint == "allergy_seafood":
            # 海鲜过敏是严重约束，但日料/粤菜不一定所有菜都含海鲜
            # 这里不作为硬约束淘汰，因为可以点非海鲜菜品
            pass
        elif constraint == "halal":
            non_halal_cuisines = ["火锅", "中餐-川菜", "日料", "韩餐", "西餐", "烧烤"]
            if cuisine in non_halal_cuisines:
                violations.append(f"{cuisine}菜系可能不适合清真饮食")
    return violations


def _compute_plan_b_score(
    candidate: dict,
    top_restaurant: dict,
    meal_intent: dict,
    score_map: dict[str, dict],
) -> float:
    """
    计算 Plan B 候选的综合评分 —— 复用主评分体系。

    评分策略：
    1. 基础分 = 主评分 decisionScore * 10（0-5 映射到 0-50，作为最重要的基础分）
    2. 差异化增强加分：
       - 等位更短加分
       - 距离更近加分
       - 风险更低加分
       - 不违反硬约束（预算、饮食等）加分
    3. 不维护独立 15 分制，所有评分逻辑与主评分体系一致
    """
    score = 0.0
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    diet_constraints = meal_intent.get("dietConstraints", [])
    candidate_id = candidate.get("id", "")

    # ---- 1. 主评分基础分（核心，复用 score_restaurant 结果） ----
    candidate_score_result = score_map.get(candidate_id, {})
    decision_score = candidate_score_result.get("decisionScore", 0)
    score += decision_score * 10  # 0-5 映射到 0-50

    # ---- 2. 预算匹配增强 ----
    avg_price = candidate.get("avgPrice", 0)
    if budget_max is not None:
        # 用户明确提了预算
        if avg_price <= budget_max:
            score += 5  # 在预算内
        elif avg_price <= budget_max * 1.2:
            score += 2  # 略超预算
    else:
        # 用户未提预算：只按价格区间给基础分
        if avg_price <= 100:
            score += 3  # 价格亲民
        elif avg_price <= 200:
            score += 1  # 价格适中

    # ---- 3. 饮食约束符合度 ----
    cuisine = candidate.get("cuisine", "")
    if diet_constraints:
        has_conflict = _check_diet_cuisine_conflict(diet_constraints, cuisine)
        if not has_conflict:
            score += 3  # 符合饮食约束
        # 有冲突的已在硬约束阶段被淘汰

    # ---- 4. 等位优势 ----
    top_wait = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    candidate_wait = candidate.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提等位

    if candidate_wait < top_wait:
        score += 3  # 比首选等位更短
    if wait_tolerance is not None and candidate_wait <= wait_tolerance:
        score += 2  # 在用户明确容忍范围内
    elif wait_tolerance is None and candidate_wait <= 20:
        score += 1  # 用户未提等位，但等位较短是加分项

    # ---- 5. 风险优势 ----
    if risk_level_value(candidate.get("fakeReviewRisk", "none")) < risk_level_value(top_restaurant.get("fakeReviewRisk", "none")):
        score += 2
    if risk_level_value(candidate.get("influencerHypeRisk", "none")) < risk_level_value(top_restaurant.get("influencerHypeRisk", "none")):
        score += 2
    if risk_level_value(candidate.get("preparedFoodRisk", "none")) < risk_level_value(top_restaurant.get("preparedFoodRisk", "none")):
        score += 1

    # ---- 6. 差异化优势 ----
    if candidate.get("cuisine") != top_restaurant.get("cuisine"):
        score += 1  # 菜系不同，提供更多选择

    # ---- 7. 主评分 penaltyReasons 中无 hard 级别惩罚的加分 ----
    hard_penalties = [
        p for p in candidate_score_result.get("penaltyReasons", [])
        if p.get("constraint_level") == "hard"
    ]
    if not hard_penalties:
        score += 3  # 无硬约束违反

    return score


def _generate_trigger_conditions(
    top_restaurant: dict,
    plan_b_restaurant: dict,
    meal_intent: dict,
) -> list[str]:
    """
    生成个性化触发条件。

    基于首选餐厅的风险和用户画像，生成具体的触发场景。
    区分用户明确约束和未提及要素：
    - 用户明确提了等位容忍：用"您的"容忍度措辞
    - 用户未提等位：只用客观时间描述
    """
    conditions = []
    top_wait = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提等位
    scene = meal_intent.get("scene", "casual")
    top_name = top_restaurant.get("name", "")

    # 等位触发：区分用户是否明确提了等位容忍
    if wait_tolerance is not None and top_wait > wait_tolerance:
        # 用户明确提了等位容忍，用"您的"措辞
        conditions.append(
            f"如果 {top_name} 现场等待超过您的 {wait_tolerance} 分钟容忍"
        )
    elif top_wait > 15:
        # 用户未提等位容忍，只用客观时间描述
        conditions.append(
            f"如果 {top_name} 现场等待超过 {min(top_wait, 45)} 分钟"
        )

    # 风险触发
    if top_restaurant.get("influencerHypeRisk") in ("high", "medium"):
        conditions.append("如果到店发现实际品质不如预期")
    if top_restaurant.get("preparedFoodRisk") in ("high", "medium"):
        conditions.append("如果发现预制菜比例过高")

    # 场景特定触发
    if scene == "date":
        conditions.append("如果到店发现氛围不适合约会")
    elif scene == "business":
        conditions.append("如果到店发现环境不适合商务宴请")
    elif scene == "family":
        conditions.append("如果到店发现不适合带小孩/老人")

    # 通用触发（作为兜底）
    if not conditions or len(conditions) < 2:
        conditions.append("如果到店发现满座或环境不符合预期")

    # 去重并限制数量
    seen = set()
    unique_conditions = []
    for c in conditions:
        if c not in seen:
            seen.add(c)
            unique_conditions.append(c)

    return unique_conditions[:4]


def _generate_trade_off(
    top_restaurant: dict,
    plan_b_restaurant: dict,
    meal_intent: dict,
    top_score_result: Optional[dict] = None,
    plan_b_score_result: Optional[dict] = None,
) -> str:
    """
    生成权衡说明 —— 基于主评分结果。

    明确标注 Plan B 相对首选的优劣。
    区分用户明确约束和未提及要素：
    - 用户明确提了预算：用"在您预算内"措辞
    - 用户未提预算：只做价格客观对比
    - 用户关心距离/等位：相关对比信息更突出

    增强逻辑：
    - 基于 scoreResult 中的 boostReasons / penaltyReasons 说明差异
    - 基于 decisionScore 差异说明适配度差异
    """
    parts = []
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    distance_concerned = meal_intent.get("distanceConcerned", False)

    # ---- 主评分差异 ----
    if top_score_result and plan_b_score_result:
        top_ds = top_score_result.get("decisionScore", 0)
        pb_ds = plan_b_score_result.get("decisionScore", 0)
        diff = round(top_ds - pb_ds, 2)
        if diff > 0.3:
            parts.append(f"适配度略低（{pb_ds} vs {top_ds}）")
        elif diff > 0:
            parts.append(f"适配度接近（{pb_ds} vs {top_ds}）")
        elif diff < -0.1:
            parts.append(f"适配度更高（{pb_ds} vs {top_ds}）")

    # ---- 等位对比 ----
    top_wait = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    plan_b_wait = plan_b_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    if plan_b_wait < top_wait:
        parts.append(f"等位更短（{plan_b_wait} 分钟 vs {top_wait} 分钟）")
    elif plan_b_wait > top_wait:
        parts.append(f"但等位稍长（{plan_b_wait} 分钟 vs {top_wait} 分钟）")

    # ---- 距离对比 ----
    top_dist = top_restaurant.get("distanceMinutes", 0)
    plan_b_dist = plan_b_restaurant.get("distanceMinutes", 0)
    if plan_b_dist < top_dist and top_dist > 0:
        parts.append(f"距离更近（{plan_b_dist} 分钟 vs {top_dist} 分钟）")
    elif plan_b_dist > top_dist and top_dist > 0:
        if distance_concerned:
            parts.append(f"但距离稍远（{plan_b_dist} 分钟 vs {top_dist} 分钟）")
        else:
            parts.append(f"距离稍远（{plan_b_dist} 分钟 vs {top_dist} 分钟）")

    # ---- 价格对比 ----
    top_price = top_restaurant.get("avgPrice", 0)
    plan_b_price = plan_b_restaurant.get("avgPrice", 0)
    if plan_b_price < top_price:
        parts.append(f"价格更低（人均 {plan_b_price} vs {top_price}）")
    elif plan_b_price > top_price:
        if budget_max is not None and plan_b_price <= budget_max:
            parts.append(f"人均稍高（{plan_b_price} vs {top_price}），仍在您预算内")
        else:
            parts.append(f"人均稍高（{plan_b_price} vs {top_price}）")

    # ---- 风险对比 ----
    if risk_level_value(plan_b_restaurant.get("influencerHypeRisk", "none")) < risk_level_value(top_restaurant.get("influencerHypeRisk", "none")):
        parts.append("网红溢价风险更低")
    if risk_level_value(plan_b_restaurant.get("preparedFoodRisk", "none")) < risk_level_value(top_restaurant.get("preparedFoodRisk", "none")):
        parts.append("预制菜风险更低")

    # ---- 菜系差异 ----
    if plan_b_restaurant.get("cuisine") != top_restaurant.get("cuisine"):
        parts.append(f"菜系不同（{plan_b_restaurant.get('cuisine', '')} vs {top_restaurant.get('cuisine', '')}）")

    # ---- 基于 penaltyReasons 的关键风险提示 ----
    if plan_b_score_result:
        hard_penalties = [
            p for p in plan_b_score_result.get("penaltyReasons", [])
            if p.get("constraint_level") == "hard"
        ]
        for p in hard_penalties[:2]:
            desc = p.get("description", "")
            if desc and desc not in "，".join(parts):
                parts.append(f"注意：{desc}")

    # ---- 评分对比 ----
    top_rating = top_restaurant.get("platformRating", 0)
    plan_b_rating = plan_b_restaurant.get("platformRating", 0)
    if plan_b_rating < top_rating - 0.3:
        parts.append(f"但平台评分较低（{plan_b_rating} vs {top_rating}）")

    if not parts:
        return "口味风格不同，可作为备选"

    return "，".join(parts)


def _generate_constraint_guarantees(
    plan_b_restaurant: dict,
    meal_intent: dict,
) -> list[str]:
    """
    生成 Plan B 的硬约束保障说明。

    让用户知道 Plan B 满足了哪些约束。
    区分用户明确约束和未提及要素：
    - 用户明确提了的要素：用"在您的XX内"措辞
    - 用户未提的要素：只陈述客观信息，不暗示约束
    """
    guarantees = []
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    diet_constraints = meal_intent.get("dietConstraints", [])
    cuisine_preferences = normalize_cuisine_preferences(meal_intent.get("cuisinePreference") or [])
    wait_tolerance = meal_intent.get("waitToleranceMinutes")  # None = 用户未提等位
    distance_concerned = meal_intent.get("distanceConcerned", False)
    dist_tolerance = meal_intent.get("distanceToleranceMinutes")  # None = 用户未提距离

    avg_price = plan_b_restaurant.get("avgPrice", 0)
    if budget_max is not None:
        # 用户明确提了预算（硬约束）
        if avg_price <= budget_max:
            guarantees.append(f"人均 {avg_price} 元在您预算 {budget_max} 元内")
        elif avg_price <= budget_max * 1.2:
            guarantees.append(f"人均 {avg_price} 元略超您预算但在可接受范围")
    else:
        # 用户未提预算：只陈述价格信息
        if avg_price <= 100:
            guarantees.append(f"人均 {avg_price} 元，价格亲民")
        elif avg_price <= 200:
            guarantees.append(f"人均 {avg_price} 元，价格适中")

    if wait_tolerance is not None:
        # 用户明确提了等位容忍（硬约束）
        wait_min = plan_b_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        if wait_min <= wait_tolerance:
            guarantees.append(f"等位约 {wait_min} 分钟在您 {wait_tolerance} 分钟容忍范围内")
    else:
        # 用户未提等位容忍：只陈述客观信息
        wait_min = plan_b_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        if wait_min <= 20:
            guarantees.append(f"等位约 {wait_min} 分钟，较短")

    if dist_tolerance is not None:
        # 用户明确提了距离容忍（硬约束）
        dist_min = plan_b_restaurant.get("distanceMinutes", 0)
        if dist_min <= dist_tolerance:
            guarantees.append(f"距离约 {dist_min} 分钟在您 {dist_tolerance} 分钟容忍范围内")
    elif distance_concerned:
        # 用户关心距离但未设容忍值（软偏好）
        dist_min = plan_b_restaurant.get("distanceMinutes", 0)
        if dist_min <= 20:
            guarantees.append(f"距离约 {dist_min} 分钟，比较近")

    if diet_constraints:
        cuisine = plan_b_restaurant.get("cuisine", "")
        conflicts = _check_diet_cuisine_conflict(diet_constraints, cuisine)
        if not conflicts:
            constraint_names = []
            for c in diet_constraints:
                label = {
                    "no_spicy": "不吃辣",
                    "allergy_seafood": "海鲜过敏",
                    "vegetarian": "素食",
                    "halal": "清真",
                    "no_raw": "不吃生食",
                    "light": "清淡",
                }.get(c, c)
                constraint_names.append(label)
            guarantees.append(f"菜系不与{'、'.join(constraint_names)}约束冲突")

    if cuisine_preferences:
        actual_cuisine = normalize_cuisine_name(plan_b_restaurant.get("cuisine")) or plan_b_restaurant.get("cuisine", "")
        if actual_cuisine in cuisine_preferences:
            guarantees.append(f"同样满足指定菜系：{actual_cuisine}")
        else:
            guarantees.append(f"当前没有更稳妥的同菜系备选，Plan B 属于 {actual_cuisine or '其他菜系'}，需要作为兜底方案确认。")

    return guarantees
