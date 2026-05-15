# -*- coding: utf-8 -*-
"""
决策评分引擎模块 —— scorer.py

基于权重画像和餐厅信号的统一评分算法。
所有餐厅使用同一套评分函数，不硬编码店名/ID/固定答案。
同一家店在不同饭局画像下得分应不同。

阈值和系数统一在 constants.py 中定义，方便调参和审查。
"""
from __future__ import annotations

from typing import List, Dict, Any, Optional

from .constants import (
    SCORE_MIN, SCORE_MAX, SCORE_RANGE,
    PRIORITY_BOOST,
    BUDGET_OVER_RATIO, BUDGET_SEVERE_OVER_RATIO, BUDGET_HARD_LOW_MAX,
    BUDGET_UNMENTIONED_CONTRIBUTION,
    BUDGET_MATCH_WITHIN, BUDGET_MATCH_SLIGHT_OVER, BUDGET_MATCH_MODERATE_OVER, BUDGET_MATCH_FAR_OVER,
    WAIT_SHORT_BOOST_MIN, WAIT_LONG_INFO_MIN, WAIT_HARD_TOLERANCE_LOW, WAIT_HARD_WAIT_MIN,
    WAIT_MATCH_WITHIN, WAIT_MATCH_SLIGHT_OVER, WAIT_MATCH_FAR_OVER,
    DIST_FAR_INFO_MIN, DIST_FAR_SOFT_MIN, DIST_UNMENTIONED_MAX_REF, DIST_UNMENTIONED_WEIGHT_FACTOR,
    DIST_MATCH_WITHIN, DIST_MATCH_SLIGHT_OVER, DIST_MATCH_FAR_OVER, DIST_OVER_TOLERANCE_RATIO,
    REVIEW_RELIABILITY_THRESHOLD, REVIEW_RISK_PENALTY_FACTOR,
    INFLUENCER_RISK_THRESHOLD, INFLUENCER_RISK_PENALTY_FACTOR,
    PREPARED_FOOD_RISK_THRESHOLD, PREPARED_FOOD_RISK_PENALTY_FACTOR, PREPARED_FOOD_SEVERE_THRESHOLD,
    TREND_IMPACT_FACTOR, TREND_PENALTY_THRESHOLD, TREND_BOOST_THRESHOLD,
    NEGATIVE_SEVERITY_THRESHOLD, NEGATIVE_SEVERITY_FACTOR,
    DIET_VIOLATION_PENALTY, DIET_COMPLIANCE_BOOST,
    PRIORITY_WEAK_THRESHOLD, PRIORITY_SEVERE_THRESHOLD,
    PHOTO_TASTE_FLOOR,
    DEFAULT_SCORE_WHEN_NO_WEIGHT,
)
from .intent_parser import ASPECT_LABELS
from .signal_extractor import extract_shop_signals
from .weight_profile import WEIGHT_LABELS
from .constraint_engine import (
    apply_feasibility_to_score,
    build_candidate_set,
    build_constraint_profile,
    evaluate_candidate_feasibility,
    feasibility_rank_key,
)


def score_restaurant(
    restaurant: dict,
    meal_intent: dict,
    weight_profile: dict,
    precomputed_signals: Optional[dict] = None,
) -> dict:
    """
    对单个餐厅进行多维度加权评分。

    统一算法：所有餐厅使用同一套函数，权重由 weight_profile 决定。
    不允许写死店名、id 或固定答案。

    Args:
        restaurant: 餐厅数据字典
        meal_intent: 饭局画像
        weight_profile: 权重画像（由 build_weight_profile 生成）
        precomputed_signals: 预计算的餐厅信号（可选，避免重复计算）

    Returns:
        评分结果，包含：
        - decisionScore: 0-5 决策分
        - scoreBreakdown: 各维度得分明细
        - boostReasons: 加分原因
        - penaltyReasons: 扣分原因
        - hardConstraintWarnings: 硬约束警告
    """
    weights = weight_profile.get("weights", {})
    signals = precomputed_signals if precomputed_signals else extract_shop_signals(restaurant)

    boost_reasons: list[dict] = []
    penalty_reasons: list[dict] = []
    hard_constraint_warnings: list[dict] = []

    # ============================================================
    # 1. 多维信号加权得分（核心）
    # ============================================================
    score_breakdown: dict[str, float] = {}

    # 确定优先维度对应的权重key，用于放大优先维度差异
    priority_weight_keys = set()
    for aspect in meal_intent.get("priorityAspects", []):
        aspect_to_weight_key = {
            "taste": "taste_score", "ingredient": "ingredient_score",
            "consistency": "consistency_score", "environment": "environment_score",
            "service": "service_score", "value": "value_score",
            "photo": "photo_social_score", "novelty": "taste_score",
        }
        wk = aspect_to_weight_key.get(aspect)
        if wk:
            priority_weight_keys.add(wk)

    # 口味维度
    tw = weights.get("taste_score", 1.0)
    taste_contribution = signals["taste_signal"] * tw * (PRIORITY_BOOST if "taste_score" in priority_weight_keys else 1.0)
    score_breakdown["taste"] = round(taste_contribution, 4)

    # 食材维度
    iw = weights.get("ingredient_score", 0.7)
    ingredient_contribution = signals["ingredient_signal"] * iw * (PRIORITY_BOOST if "ingredient_score" in priority_weight_keys else 1.0)
    score_breakdown["ingredient"] = round(ingredient_contribution, 4)

    # 稳定性维度
    cw = weights.get("consistency_score", 0.8)
    consistency_contribution = signals["consistency_signal"] * cw * (PRIORITY_BOOST if "consistency_score" in priority_weight_keys else 1.0)
    score_breakdown["consistency"] = round(consistency_contribution, 4)

    # 环境维度
    ew = weights.get("environment_score", 0.6)
    environment_contribution = signals["environment_signal"] * ew * (PRIORITY_BOOST if "environment_score" in priority_weight_keys else 1.0)
    score_breakdown["environment"] = round(environment_contribution, 4)

    # 服务维度
    sw = weights.get("service_score", 0.5)
    service_contribution = signals["service_signal"] * sw * (PRIORITY_BOOST if "service_score" in priority_weight_keys else 1.0)
    score_breakdown["service"] = round(service_contribution, 4)

    # 性价比维度
    vw = weights.get("value_score", 0.6)
    value_contribution = signals["value_signal"] * vw * (PRIORITY_BOOST if "value_score" in priority_weight_keys else 1.0)
    score_breakdown["value"] = round(value_contribution, 4)

    # 拍照社交维度
    pw = weights.get("photo_social_score", 0.3)
    photo_contribution = signals["photo_signal"] * pw * (PRIORITY_BOOST if "photo_social_score" in priority_weight_keys else 1.0)
    score_breakdown["photo_social"] = round(photo_contribution, 4)

    # ============================================================
    # 2. 预算匹配
    # 核心变更：budgetMax 为 None 时不做硬约束检查，预算只作轻量参考
    # ============================================================
    budget_max = meal_intent.get("budgetMax")
    avg_price = restaurant.get("avgPrice", 0)
    if budget_max is not None:
        budget_match_score = _compute_budget_match(avg_price, budget_max)
        budget_contribution = budget_match_score * weights.get("budget_match", 0.6)
        score_breakdown["budget_match"] = round(budget_contribution, 4)

        if avg_price > budget_max * BUDGET_OVER_RATIO:
            penalty_reasons.append({
                "type": "over_budget",
                "description": f"人均 {avg_price} 元超出预算 {budget_max} 元 20% 以上",
                "dimension": "budget_match",
                "constraint_level": "hard",
            })
            if budget_max <= BUDGET_HARD_LOW_MAX:
                hard_constraint_warnings.append({
                    "type": "budget_hard_constraint",
                    "description": f"人均 {avg_price} 元严重超出预算 {budget_max} 元",
                })
        elif avg_price <= budget_max:
            boost_reasons.append({
                "type": "within_budget",
                "description": f"人均 {avg_price} 元在预算 {budget_max} 元内",
                "dimension": "budget_match",
            })
    else:
        # 用户未提预算：预算仅作轻量参考，不作为硬约束
        budget_contribution = BUDGET_UNMENTIONED_CONTRIBUTION * weights.get("budget_match", 0.6)
        score_breakdown["budget_match"] = round(budget_contribution, 4)

    # ============================================================
    # 3. 等位匹配
    # 核心变更：waitToleranceMinutes 为 None 时不做硬约束检查，等位只作软提醒
    # ============================================================
    wait_min = restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    waiting_weight = weights.get("waiting_risk", 0.5)
    # waiting_signal 越高越差，取反
    wait_contribution = (1.0 - signals["waiting_signal"]) * waiting_weight
    score_breakdown["waiting"] = round(wait_contribution, 4)

    if wait_tolerance is not None:
        # 用户明确提到等位容忍
        wait_match_score = _compute_wait_match(wait_min, wait_tolerance)
        if wait_min > wait_tolerance:
            penalty_reasons.append({
                "type": "queue_exceeds_tolerance",
                "description": f"等位约 {wait_min} 分钟，超出您 {wait_tolerance} 分钟的容忍",
                "dimension": "waiting",
                "constraint_level": "hard",
            })
            if wait_tolerance <= WAIT_HARD_TOLERANCE_LOW and wait_min > WAIT_HARD_WAIT_MIN:
                hard_constraint_warnings.append({
                    "type": "wait_hard_constraint",
                    "description": f"等位 {wait_min} 分钟严重超出您容忍 {wait_tolerance} 分钟",
                })
        elif wait_min <= WAIT_SHORT_BOOST_MIN:
            boost_reasons.append({
                "type": "no_queue",
                "description": f"基本不用等位（约 {wait_min} 分钟）",
                "dimension": "waiting",
            })
    else:
        # 用户未提等位：不做硬约束，仅作 neutralInfo 提醒
        if wait_min > WAIT_LONG_INFO_MIN:
            penalty_reasons.append({
                "type": "long_wait_info",
                "description": f"等位约 {wait_min} 分钟，等待时间较长",
                "dimension": "waiting",
                "constraint_level": "info",
                "category": "neutralInfo",
            })

    # ============================================================
    # 4. 距离匹配
    # 核心变更：distanceToleranceMinutes 为 None 时不做硬约束检查，距离只作轻量参考
    # ============================================================
    dist_min = restaurant.get("distanceMinutes", 0)
    dist_tolerance = meal_intent.get("distanceToleranceMinutes")
    distance_concerned = meal_intent.get("distanceConcerned", False)
    if dist_tolerance is not None:
        distance_contribution = _compute_distance_match(dist_min, dist_tolerance) * weights.get("distance_minutes", 0.3)
        score_breakdown["distance"] = round(distance_contribution, 4)

        if dist_min > dist_tolerance * DIST_OVER_TOLERANCE_RATIO:
            # 用户明确提了距离容忍，违反则作为 penalty
            penalty_reasons.append({
                "type": "too_far",
                "description": f"距离约 {dist_min} 分钟，超出您 {dist_tolerance} 分钟的容忍",
                "dimension": "distance",
                "constraint_level": "hard",
            })
    else:
        # 用户未提距离：不作主要降权因素，仅作轻量参考
        distance_contribution = max(0, 1.0 - dist_min / DIST_UNMENTIONED_MAX_REF) * weights.get("distance_minutes", 0.3) * DIST_UNMENTIONED_WEIGHT_FACTOR
        score_breakdown["distance"] = round(distance_contribution, 4)
        if dist_min > DIST_FAR_INFO_MIN:
            # 用户未提距离，远距离仅为 neutralInfo，不能说"超出您容忍"
            penalty_reasons.append({
                "type": "far_distance_info",
                "description": f"距离约 {dist_min} 分钟",
                "dimension": "distance",
                "constraint_level": "info",
                "category": "neutralInfo",
            })
        elif distance_concerned and dist_min > DIST_FAR_SOFT_MIN:
            # 用户关心距离但未设容忍值，远距离作为 penaltyReasons（不是硬约束）
            penalty_reasons.append({
                "type": "far_distance_soft",
                "description": f"距离约 {dist_min} 分钟，不太符合附近优先",
                "dimension": "distance",
                "constraint_level": "soft",
                "category": "penaltyReasons",
            })

    # ============================================================
    # 5. 风险扣分
    # ============================================================
    # 刷评风险
    review_reliability = signals["review_reliability_signal"]
    if review_reliability < REVIEW_RELIABILITY_THRESHOLD:
        risk_penalty = (1.0 - review_reliability) * weights.get("platform_rating", 0.5) * REVIEW_RISK_PENALTY_FACTOR
        score_breakdown["review_reliability"] = round(-risk_penalty, 4)
        penalty_reasons.append({
            "type": "fake_review_suspect",
            "description": "刷评风险高，实际体验可能低于平台评分",
            "dimension": "review_reliability",
        })
    else:
        score_breakdown["review_reliability"] = 0.0

    # 网红溢价风险
    influencer_risk_signal = signals["influencer_hype_risk_signal"]
    if influencer_risk_signal >= INFLUENCER_RISK_THRESHOLD:
        influencer_penalty = influencer_risk_signal * weights.get("influencer_hype_risk", 0.4) * INFLUENCER_RISK_PENALTY_FACTOR
        score_breakdown["influencer_risk"] = round(-influencer_penalty, 4)
        penalty_reasons.append({
            "type": "influencer_hype",
            "description": "网红溢价风险高，流量高峰期品质可能下降",
            "dimension": "influencer_risk",
        })
    else:
        score_breakdown["influencer_risk"] = 0.0

    # 预制菜风险
    prepared_risk_signal = signals["prepared_food_risk_signal"]
    if prepared_risk_signal >= PREPARED_FOOD_RISK_THRESHOLD:
        prepared_penalty = prepared_risk_signal * weights.get("prepared_food_risk", 0.3) * PREPARED_FOOD_RISK_PENALTY_FACTOR
        score_breakdown["prepared_food_risk"] = round(-prepared_penalty, 4)
        # 仅在相关场景下记录原因
        priority_aspects = meal_intent.get("priorityAspects", [])
        risk_tolerance = meal_intent.get("riskTolerance", "medium")
        if "taste" in priority_aspects or "ingredient" in priority_aspects or \
           "prepared_food" in meal_intent.get("avoidRisks", []) or risk_tolerance in ("low", "very_low"):
            penalty_reasons.append({
                "type": "prepared_food",
                "description": "预制菜风险较高，介意食材新鲜度需注意",
                "dimension": "prepared_food_risk",
            })
            if "taste" in priority_aspects and prepared_risk_signal >= PREPARED_FOOD_SEVERE_THRESHOLD:
                hard_constraint_warnings.append({
                    "type": "prepared_food_vs_taste",
                    "description": "您优先口味但该店预制菜风险高，口味可能不可靠",
                })
    else:
        score_breakdown["prepared_food_risk"] = 0.0

    # ============================================================
    # 6. 近期趋势
    # ============================================================
    trend_signal = signals["recent_trend_signal"]
    trend_weight = weights.get("recent_trend", 0.4)
    trend_contribution = trend_signal * trend_weight * TREND_IMPACT_FACTOR
    score_breakdown["recent_trend"] = round(trend_contribution, 4)

    if trend_signal < TREND_PENALTY_THRESHOLD:
        penalty_reasons.append({
            "type": "declining_trend",
            "description": "近期口碑下滑趋势，品质可能不稳定",
            "dimension": "recent_trend",
        })
    elif trend_signal > TREND_BOOST_THRESHOLD:
        boost_reasons.append({
            "type": "rising_trend",
            "description": "近期口碑上升趋势，值得尝试",
            "dimension": "recent_trend",
        })

    # 近期负面信号额外惩罚
    negative_severity = signals["negative_signal_severity"]
    if negative_severity > NEGATIVE_SEVERITY_THRESHOLD:
        extra_penalty = negative_severity * trend_weight * NEGATIVE_SEVERITY_FACTOR
        score_breakdown["negative_signals"] = round(-extra_penalty, 4)
        penalty_reasons.append({
            "type": "recent_negative_signals",
            "description": "近期有多条负面反馈",
            "dimension": "negative_signals",
        })
    else:
        score_breakdown["negative_signals"] = 0.0

    # ============================================================
    # 7. 饮食约束检查
    # ============================================================
    diet_constraints = meal_intent.get("dietConstraints", [])
    cuisine = restaurant.get("cuisine", "")
    diet_contribution = 0.0
    if diet_constraints:
        diet_violations = _check_diet_constraints(diet_constraints, restaurant)
        if diet_violations:
            diet_contribution = DIET_VIOLATION_PENALTY * weights.get("diet_constraint_match", 0.5)
            for v in diet_violations:
                hard_constraint_warnings.append({
                    "type": "diet_constraint_violation",
                    "description": v,
                })
                penalty_reasons.append({
                    "type": "diet_constraint_violation",
                    "description": v,
                    "dimension": "diet_constraint_match",
                })
        else:
            diet_contribution = DIET_COMPLIANCE_BOOST * weights.get("diet_constraint_match", 0.5)
            boost_reasons.append({
                "type": "diet_constraint_ok",
                "description": "符合饮食约束",
                "dimension": "diet_constraint_match",
            })
    score_breakdown["diet_constraint"] = round(diet_contribution, 4)

    # ============================================================
    # 8. 优先维度弱项检查
    # ============================================================
    for aspect in meal_intent.get("priorityAspects", []):
        aspect_field_map = {
            "taste": "tasteScore", "ingredient": "ingredientScore",
            "consistency": "consistencyScore", "environment": "environmentScore",
            "service": "serviceScore", "value": "valueScore",
            "photo": "photoSocialScore", "novelty": "tasteScore",
        }
        field = aspect_field_map.get(aspect)
        if field:
            val = restaurant.get(field, 0)
            if val < PRIORITY_WEAK_THRESHOLD:
                penalty_reasons.append({
                    "type": "weak_on_priority",
                    "description": f"您优先的{ASPECT_LABELS.get(aspect, aspect)}评分仅 {val}，低于及格线",
                    "dimension": aspect,
                })
                if val < PRIORITY_SEVERE_THRESHOLD:
                    hard_constraint_warnings.append({
                        "type": "priority_below_threshold",
                        "description": f"优先维度{ASPECT_LABELS.get(aspect, aspect)}仅 {val}，严重不达标",
                    })

    # ============================================================
    # 9. 拍照需求 + 口味底线
    # ============================================================
    photo_need = meal_intent.get("photoNeed", "none")
    taste_score_val = restaurant.get("tasteScore", 0)
    if photo_need in ("important", "must") and taste_score_val < PHOTO_TASTE_FLOOR:
        penalty_reasons.append({
            "type": "photo_but_bad_taste",
            "description": f"出片但口味仅 {taste_score_val}，「拍照出片但不能难吃」底线不通过",
            "dimension": "taste",
        })
        hard_constraint_warnings.append({
            "type": "taste_floor_violation",
            "description": f"口味评分 {taste_score_val} 低于拍照场景底线 {PHOTO_TASTE_FLOOR}",
        })

    # ============================================================
    # 10. 容忍短板奖励
    # ============================================================
    for tw in meal_intent.get("toleratedWeaknesses", []):
        weakness_field_map = {
            "environment": "environmentScore",
            "service": "serviceScore",
            "consistency": "consistencyScore",
        }
        field = weakness_field_map.get(tw)
        if field:
            val = restaurant.get(field, 0)
            if val < PRIORITY_WEAK_THRESHOLD:
                boost_reasons.append({
                    "type": "tolerated_weakness",
                    "description": f"您容忍了{ASPECT_LABELS.get(tw, tw)}短板，该店此维度虽弱但不影响推荐",
                    "dimension": tw,
                })

    # ============================================================
    # 11. 汇总得分
    # ============================================================
    total_positive = sum(v for v in score_breakdown.values() if v > 0)
    total_negative = sum(v for v in score_breakdown.values() if v < 0)

    # 总权重（用于归一化），需包含优先维度放大系数
    effective_weight = sum(weights.values())
    for pwk in priority_weight_keys:
        if pwk in weights:
            effective_weight += weights[pwk] * (PRIORITY_BOOST - 1.0)

    # 归一化到 0-5 范围
    if effective_weight > 0:
        raw_score = (total_positive + total_negative) / effective_weight * SCORE_RANGE
    else:
        raw_score = DEFAULT_SCORE_WHEN_NO_WEIGHT

    decision_score = max(SCORE_MIN, min(SCORE_MAX, raw_score))

    return {
        "restaurantId": restaurant.get("id", ""),
        "decisionScore": round(decision_score, 2),
        "scoreBreakdown": score_breakdown,
        "boostReasons": boost_reasons,
        "penaltyReasons": penalty_reasons,
        "hardConstraintWarnings": hard_constraint_warnings,
    }


def rank_restaurants(
    restaurants: list[dict],
    meal_intent: dict,
    weight_profile: dict,
    precomputed_signals: Optional[list[dict]] = None,
    temporary_adjustments: Optional[dict] = None,
) -> dict:
    """
    双榜排序：平台评分排序 + 饭局决策排序。

    Args:
        restaurants: 餐厅列表
        meal_intent: 饭局画像
        weight_profile: 权重画像
        precomputed_signals: 预计算的餐厅信号列表（可选，与 restaurants 一一对应）

    Returns:
        包含平台排序、决策排序和降级信息的结果字典
    """
    # ---- 平台评分排序 ----
    sorted_by_platform = sorted(restaurants, key=lambda r: r.get("platformRating", 0), reverse=True)
    platform_ranking = [
        {
            "restaurant": r,
            "rank": i + 1,
            "score": r.get("platformRating", 0),
        }
        for i, r in enumerate(sorted_by_platform[:5])
    ]

    # ---- 饭局决策排序 ----
    if "constraintProfile" not in meal_intent:
        meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)

    scored = []
    for idx, r in enumerate(restaurants):
        sig = precomputed_signals[idx] if precomputed_signals and idx < len(precomputed_signals) else None
        score_result = score_restaurant(r, meal_intent, weight_profile, precomputed_signals=sig)
        feasibility = evaluate_candidate_feasibility(r, meal_intent, temporary_adjustments)
        score_result = apply_feasibility_to_score(score_result, feasibility)
        scored.append({
            "restaurant": r,
            "scoreResult": score_result,
        })
    scored.sort(key=feasibility_rank_key, reverse=True)

    decision_ranking = [
        {
            "restaurant": sr["restaurant"],
            "rank": i + 1,
            "score": sr["scoreResult"]["decisionScore"],
            "scoreBreakdown": sr["scoreResult"]["scoreBreakdown"],
            "boostReasons": sr["scoreResult"]["boostReasons"],
            "penaltyReasons": sr["scoreResult"]["penaltyReasons"],
            "constraintFeasibility": sr["scoreResult"].get("constraintFeasibility", {}),
        }
        for i, sr in enumerate(scored[:5])
    ]

    # ---- 降级检测：平台 Top 5 中在决策排序里排名下降的 ----
    downgraded_high_score_shops: list[dict] = []
    for p_rank in platform_ranking:
        d_idx = next(
            (i for i, sr in enumerate(scored) if sr["restaurant"].get("id") == p_rank["restaurant"].get("id")),
            -1
        )
        decision_rank = d_idx + 1 if d_idx >= 0 else None
        d_score_result = scored[d_idx]["scoreResult"] if d_idx >= 0 else None

        if decision_rank is not None and decision_rank > p_rank["rank"]:
            downgrade_reasons = []
            if d_score_result:
                downgrade_reasons = d_score_result.get("penaltyReasons", [])
                # 如果没有 penalty_reasons，至少说明为什么降权
                if not downgrade_reasons:
                    downgrade_reasons = [{"type": "composite_score_lower", "description": "综合决策分低于其他候选"}]
            downgraded_high_score_shops.append({
                "restaurant": p_rank["restaurant"],
                "platformRank": p_rank["rank"],
                "decisionRank": decision_rank if decision_rank <= 5 else None,
                "downgradeReasons": downgrade_reasons,
            })

    return {
        "platformRanking": platform_ranking,
        "decisionRanking": decision_ranking,
        "downgradedHighScoreShops": downgraded_high_score_shops,
        "allScored": scored,
    }


# ============================================================
# 辅助函数
# ============================================================

def _compute_budget_match(avg_price: float, budget_max: float) -> float:
    """计算预算匹配得分 (0-1)"""
    if avg_price <= budget_max:
        return BUDGET_MATCH_WITHIN
    elif avg_price <= budget_max * BUDGET_OVER_RATIO:
        return BUDGET_MATCH_SLIGHT_OVER
    elif avg_price <= budget_max * BUDGET_SEVERE_OVER_RATIO:
        return BUDGET_MATCH_MODERATE_OVER
    else:
        return BUDGET_MATCH_FAR_OVER


def _compute_wait_match(wait_min: float, wait_tolerance: float) -> float:
    """计算等位匹配得分 (0-1)"""
    if wait_min <= wait_tolerance:
        return WAIT_MATCH_WITHIN
    elif wait_min <= wait_tolerance * 2:
        return WAIT_MATCH_SLIGHT_OVER
    else:
        return WAIT_MATCH_FAR_OVER


def _compute_distance_match(dist_min: float, dist_tolerance: float) -> float:
    """计算距离匹配得分 (0-1)"""
    if dist_min <= dist_tolerance:
        return DIST_MATCH_WITHIN
    elif dist_min <= dist_tolerance * DIST_OVER_TOLERANCE_RATIO:
        return DIST_MATCH_SLIGHT_OVER
    else:
        return DIST_MATCH_FAR_OVER


def _check_diet_constraints(constraints: list[str], restaurant: dict) -> list[str]:
    """检查饮食约束违反情况"""
    violations = []
    cuisine = restaurant.get("cuisine", "")
    name = restaurant.get("name", "")

    for constraint in constraints:
        if constraint == "no_spicy":
            spicy_cuisines = ["中餐-川菜", "中餐-湘菜", "火锅", "韩餐"]
            if cuisine in spicy_cuisines:
                violations.append(f"该店菜系为{cuisine}，可能偏辣")
        elif constraint == "allergy_seafood":
            seafood_cuisines = ["日料", "中餐-粤菜"]
            if cuisine in seafood_cuisines:
                violations.append(f"该店菜系为{cuisine}，含海鲜菜品较多")
        elif constraint == "halal":
            non_halal = ["火锅", "中餐-川菜", "日料", "韩餐", "西餐", "烧烤"]
            if cuisine in non_halal:
                violations.append(f"该店菜系为{cuisine}，可能不适合清真饮食")

    return violations

def rank_restaurants(
    restaurants: list[dict],
    meal_intent: dict,
    weight_profile: dict,
    precomputed_signals: Optional[list[dict]] = None,
    temporary_adjustments: Optional[dict] = None,
) -> dict:
    """Rank restaurants from one scoped candidate set.

    allScored intentionally remains full-size for diagnostics and existing
    tests, while platformRanking/decisionRanking/Plan B use candidateScored.
    """
    if "constraintProfile" not in meal_intent:
        meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)

    candidate_set = build_candidate_set(restaurants, meal_intent, temporary_adjustments)
    candidate_ids = {
        r.get("id")
        for r in candidate_set.get("rankingCandidates", [])
        if r.get("id")
    }

    scored: list[dict] = []
    for idx, restaurant in enumerate(restaurants):
        signal = precomputed_signals[idx] if precomputed_signals and idx < len(precomputed_signals) else None
        score_result = score_restaurant(
            restaurant,
            meal_intent,
            weight_profile,
            precomputed_signals=signal,
        )
        feasibility = evaluate_candidate_feasibility(restaurant, meal_intent, temporary_adjustments)
        score_result = apply_feasibility_to_score(score_result, feasibility)
        scored.append({"restaurant": restaurant, "scoreResult": score_result})

    scored.sort(key=feasibility_rank_key, reverse=True)
    candidate_scored = [
        item for item in scored
        if item.get("restaurant", {}).get("id") in candidate_ids
    ]
    if not candidate_scored:
        candidate_scored = scored[:]

    platform_scored = sorted(
        candidate_scored,
        key=lambda item: item.get("restaurant", {}).get("platformRating", 0),
        reverse=True,
    )
    platform_ranking = [
        {
            "restaurant": item["restaurant"],
            "rank": idx + 1,
            "score": item["restaurant"].get("platformRating", 0),
            "constraintFeasibility": item["scoreResult"].get("constraintFeasibility", {}),
        }
        for idx, item in enumerate(platform_scored[:5])
    ]

    decision_ranking = [
        {
            "restaurant": item["restaurant"],
            "rank": idx + 1,
            "score": item["scoreResult"]["decisionScore"],
            "scoreBreakdown": item["scoreResult"].get("scoreBreakdown", {}),
            "boostReasons": item["scoreResult"].get("boostReasons", []),
            "penaltyReasons": item["scoreResult"].get("penaltyReasons", []),
            "constraintFeasibility": item["scoreResult"].get("constraintFeasibility", {}),
        }
        for idx, item in enumerate(candidate_scored[:5])
    ]

    downgraded_high_score_shops: list[dict] = []
    for platform_item in platform_ranking:
        platform_id = platform_item["restaurant"].get("id")
        decision_idx = next(
            (idx for idx, item in enumerate(candidate_scored) if item["restaurant"].get("id") == platform_id),
            -1,
        )
        decision_rank = decision_idx + 1 if decision_idx >= 0 else None
        score_result = candidate_scored[decision_idx]["scoreResult"] if decision_idx >= 0 else None
        if decision_rank is not None and decision_rank > platform_item["rank"]:
            downgrade_reasons = score_result.get("penaltyReasons", []) if score_result else []
            if not downgrade_reasons:
                downgrade_reasons = [{"type": "composite_score_lower", "description": "饭局适配度低于其他同候选池餐厅"}]
            downgraded_high_score_shops.append(
                {
                    "restaurant": platform_item["restaurant"],
                    "platformRank": platform_item["rank"],
                    "decisionRank": decision_rank if decision_rank <= 5 else None,
                    "downgradeReasons": downgrade_reasons,
                }
            )

    hard_types = {
        item.get("type")
        for item in (meal_intent.get("constraintProfile") or {}).get("hardConstraints", [])
    }
    if "cuisine_required" not in hard_types:
        scoped_platform_ids = {item["restaurant"].get("id") for item in platform_ranking}
        downgraded_ids = {item["restaurant"].get("id") for item in downgraded_high_score_shops}
        for item in sorted(
            scored,
            key=lambda sr: sr.get("restaurant", {}).get("platformRating", 0),
            reverse=True,
        )[:8]:
            restaurant = item["restaurant"]
            rid = restaurant.get("id")
            if rid in scoped_platform_ids or rid in downgraded_ids:
                continue
            feasibility = item["scoreResult"].get("constraintFeasibility", {})
            if feasibility.get("status") == "feasible":
                continue
            reasons = item["scoreResult"].get("penaltyReasons", [])
            downgraded_high_score_shops.append(
                {
                    "restaurant": restaurant,
                    "platformRank": None,
                    "decisionRank": None,
                    "downgradeReasons": reasons or [
                        {"type": "constraint_filtered", "description": "不符合本次硬约束，因此未进入本轮平台榜。"}
                    ],
                }
            )

    return {
        "platformRanking": platform_ranking,
        "decisionRanking": decision_ranking,
        "downgradedHighScoreShops": downgraded_high_score_shops,
        "candidateSetScope": candidate_set.get("scope", {}),
        "candidateScored": candidate_scored,
        "allScored": scored,
    }
