# -*- coding: utf-8 -*-
"""
动态权重生成模块 —— weight_profile.py

根据饭局画像动态生成评分权重。
不同用户输入产生不同权重，不硬编码任何店名/ID/场景结果。

核心原则：
1. 权重主要由 priorityAspects、avoidRisks、dietConstraints 等标签驱动
2. 场景 scene 仅辅助调权，不能成为唯一驱动
3. 不同输入产生不同权重
4. 权重解释可返回给前端
5. 不硬编码任何店铺的得分
"""
from __future__ import annotations

from typing import Dict, Any

from .intent_parser import ASPECT_LABELS
from .decision_style import apply_decision_style_to_weights, validate_decision_style


# ============================================================
# 默认权重基线
# ============================================================
DEFAULT_WEIGHTS: dict[str, float] = {
    "platform_rating": 0.5,
    "taste_score": 1.0,
    "ingredient_score": 0.7,
    "consistency_score": 0.8,
    "environment_score": 0.6,
    "service_score": 0.5,
    "value_score": 0.6,
    "photo_social_score": 0.3,
    "waiting_risk": 0.5,
    "distance_minutes": 0.3,
    "influencer_hype_risk": 0.4,
    "prepared_food_risk": 0.3,
    "recent_trend": 0.4,
    "budget_match": 0.6,
    "diet_constraint_match": 0.5,
}

# 权重中文标签
WEIGHT_LABELS: dict[str, str] = {
    "platform_rating": "平台评分",
    "taste_score": "口味评分",
    "ingredient_score": "食材评分",
    "consistency_score": "稳定性评分",
    "environment_score": "环境评分",
    "service_score": "服务评分",
    "value_score": "性价比评分",
    "photo_social_score": "拍照社交评分",
    "waiting_risk": "等位风险",
    "distance_minutes": "距离远近",
    "influencer_hype_risk": "网红溢价风险",
    "prepared_food_risk": "预制菜风险",
    "recent_trend": "近期趋势",
    "budget_match": "预算匹配",
    "diet_constraint_match": "饮食约束匹配",
}

# ============================================================
# 优先维度 → 权重维度映射（核心驱动）
# ============================================================
PRIORITY_TO_WEIGHT_BOOST: dict[str, dict[str, float]] = {
    "taste": {
        "taste_score": 2.0,
        "ingredient_score": 1.5,
        "consistency_score": 1.3,
        "prepared_food_risk": 0.8,
    },
    "environment": {
        "environment_score": 2.0,
        "service_score": 1.2,
        "photo_social_score": 1.0,
    },
    "service": {
        "service_score": 2.0,
        "consistency_score": 1.0,
    },
    "value": {
        "value_score": 2.0,
        "budget_match": 1.5,
    },
    "photo": {
        "photo_social_score": 2.0,
        "environment_score": 1.3,
    },
    "ingredient": {
        "ingredient_score": 2.0,
        "taste_score": 1.3,
        "prepared_food_risk": 1.0,
    },
    "consistency": {
        "consistency_score": 2.0,
        "recent_trend": 1.0,
    },
    "novelty": {
        "recent_trend": 1.0,
        "platform_rating": 0.3,
    },
}

# ============================================================
# 场景辅助权重调整（仅辅助，不作为唯一驱动）
# ============================================================
SCENE_WEIGHT_ADJUST: dict[str, dict[str, float]] = {
    "date": {
        "environment_score": 1.3,
        "service_score": 1.1,
        "consistency_score": 1.2,
    },
    "business": {
        "environment_score": 1.3,
        "service_score": 1.3,
        "consistency_score": 1.1,
    },
    "family": {
        "value_score": 1.2,
        "taste_score": 1.1,
        "distance_minutes": 1.15,  # 带孩子出行，距离更敏感
    },
    "friends": {
        "value_score": 1.1,
        "taste_score": 1.1,
    },
    "solo": {
        "taste_score": 1.1,
        "consistency_score": 1.05,
    },
    "celebration": {
        "environment_score": 1.2,
        "taste_score": 1.1,
        "service_score": 1.1,
    },
    "casual": {
        "value_score": 1.2,
    },
    "late_night": {
        "taste_score": 1.2,
        "distance_minutes": 1.15,  # 深夜出行，距离更敏感
    },
}

# 容忍短板对应的降权
TOLERATED_WEAKNESS_WEIGHT_REDUCE: dict[str, list[str]] = {
    "environment": ["environment_score"],
    "service": ["service_score"],
    "distance": ["distance_minutes"],
    "wait": ["waiting_risk"],
    "price": ["value_score", "budget_match"],
    "consistency": ["consistency_score"],
    "photo": ["photo_social_score"],
}

# 规避风险对应的提权
AVOID_RISK_WEIGHT_BOOST: dict[str, dict[str, float]] = {
    "fake_reviews": {"platform_rating": 0.2},
    "influencer_hype": {"influencer_hype_risk": 1.5},
    "prepared_food": {"prepared_food_risk": 1.5},
    "long_queue": {"waiting_risk": 1.8},
    "inconsistent": {"consistency_score": 1.5, "recent_trend": 1.0},
    "hygiene": {"environment_score": 1.0},
    "price_trap": {"value_score": 1.5, "budget_match": 1.5},
}


def build_weight_profile(meal_intent: dict, decision_style: str = "balanced") -> dict:
    """
    根据饭局画像动态生成权重。

    驱动优先级：
    1. priorityAspects — 标签驱动的优先维度（最核心）
    2. avoidRisks — 标签驱动的风险规避
    3. dietConstraints — 饮食约束
    4. budgetMax / waitToleranceMinutes / distanceToleranceMinutes — 数值约束
    5. photoNeed — 拍照需求
    6. toleratedWeaknesses — 容忍短板
    7. riskTolerance — 风险容忍度
    8. scene — 场景辅助（仅微调）
    9. decisionStyle — 决策风格辅助调权（最末，仅微调）

    Args:
        meal_intent: 饭局画像
        decision_style: 决策风格，默认 "balanced"（不调权）

    Returns:
        权重字典 + 权重解释
    """
    weights = dict(DEFAULT_WEIGHTS)
    explanations: list[dict] = []

    # ---- 1. 优先维度 boost（核心驱动） ----
    for aspect in meal_intent.get("priorityAspects", []):
        boosts = PRIORITY_TO_WEIGHT_BOOST.get(aspect, {})
        for weight_key, multiplier in boosts.items():
            old_val = weights.get(weight_key, 0)
            new_val = old_val + (multiplier - 1.0) * old_val
            weights[weight_key] = round(new_val, 3)
        if boosts:
            label = ASPECT_LABELS.get(aspect, aspect)
            affected = [WEIGHT_LABELS.get(k, k) for k in boosts.keys()]
            explanations.append({
                "reason": f"您优先「{label}」",
                "affected_weights": affected,
                "direction": "boost",
            })

    # ---- 2. 规避风险提权 ----
    for risk in meal_intent.get("avoidRisks", []):
        boosts = AVOID_RISK_WEIGHT_BOOST.get(risk, {})
        for weight_key, boost in boosts.items():
            weights[weight_key] = round(weights.get(weight_key, 0) + boost, 3)
        if boosts:
            affected = [WEIGHT_LABELS.get(k, k) for k in boosts.keys()]
            risk_labels = {
                "fake_reviews": "刷评", "influencer_hype": "网红溢价",
                "prepared_food": "预制菜", "long_queue": "排队",
                "inconsistent": "不稳定", "hygiene": "卫生", "price_trap": "宰客",
            }
            label = risk_labels.get(risk, risk)
            explanations.append({
                "reason": f"您规避「{label}」风险",
                "affected_weights": affected,
                "direction": "boost",
            })

    # ---- 2.5. 轻量时间意图联动等待成本 ----
    timing = meal_intent.get("diningTimingIntent", "unknown")
    time_flexibility = meal_intent.get("timeFlexibility", "unknown")
    mitigation = meal_intent.get("queueMitigationAccepted")
    if timing == "eat_now" or (time_flexibility == "low" and mitigation is not True):
        weights["waiting_risk"] = round(weights.get("waiting_risk", 0.5) + 0.8, 3)
        # eat_now 场景下距离也是行动成本的一部分
        weights["distance_minutes"] = round(weights.get("distance_minutes", 0.3) + 0.3, 3)
        explanations.append({
            "reason": "当前更像马上吃，等待成本和到店成本更高",
            "affected_weights": ["等待风险", "距离远近"],
            "direction": "boost",
        })
    elif timing in {"planned", "flexible"} and mitigation is True:
        weights["waiting_risk"] = round(max(0.2, weights.get("waiting_risk", 0.5) * 0.75), 3)
        # planned 场景下距离敏感度降低
        weights["distance_minutes"] = round(max(0.1, weights.get("distance_minutes", 0.3) * 0.7), 3)
        explanations.append({
            "reason": "本次可提前安排，等待惩罚和距离成本适度缓解",
            "affected_weights": ["等待风险", "距离远近"],
            "direction": "reduce",
        })
    elif timing == "later_today" and mitigation is True:
        weights["waiting_risk"] = round(max(0.3, weights.get("waiting_risk", 0.5) * 0.85), 3)
        explanations.append({
            "reason": "稍后用餐且可先安排，等待惩罚小幅缓解",
            "affected_weights": ["等待风险"],
            "direction": "reduce",
        })

    # ---- 3. 饮食约束权重 ----
    diet_constraints = meal_intent.get("dietConstraints", [])
    if diet_constraints:
        weights["diet_constraint_match"] = 2.0
        diet_labels_map = {
            "no_spicy": "不吃辣", "light": "清淡", "halal": "清真",
            "vegetarian": "素食", "allergy_seafood": "海鲜过敏", "no_raw": "不吃生食",
        }
        diet_labels = [diet_labels_map.get(d, d) for d in diet_constraints]
        explanations.append({
            "reason": f"有饮食约束（{'、'.join(diet_labels)}）",
            "affected_weights": ["饮食约束匹配"],
            "direction": "boost",
        })

    # ---- 4. 预算敏感度 ----
    # 核心变更：budgetMax 为 None 时（用户未提预算），不做预算敏感度调整
    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None:
        if budget_max <= 80:
            weights["budget_match"] = round(weights.get("budget_match", 0) + 1.0, 3)
            weights["value_score"] = round(weights.get("value_score", 0) + 0.5, 3)
            explanations.append({
                "reason": f"预算较低（{budget_max}元/人）",
                "affected_weights": ["预算匹配", "性价比评分"],
                "direction": "boost",
            })
        elif budget_max <= 150:
            weights["budget_match"] = round(weights.get("budget_match", 0) + 0.3, 3)
            explanations.append({
                "reason": f"预算适中（{budget_max}元/人）",
                "affected_weights": ["预算匹配"],
                "direction": "boost",
            })

    # ---- 5. 等位容忍度 ----
    # 核心变更：waitToleranceMinutes 为 None 时（用户未提等位），不做等位权重调整
    # Budget semantics: distinguish no budget mention from price-insensitive intent.
    budget_intent = meal_intent.get("budgetIntent", "unknown")
    price_sensitivity = meal_intent.get("priceSensitivity", "medium")
    budget_flexibility = meal_intent.get("budgetFlexibility", "unknown")
    if budget_intent in ("lower_bound", "premium_preferred"):
        weights["budget_match"] = round(weights.get("budget_match", 0) * 0.4, 3)
        weights["value_score"] = round(weights.get("value_score", 0) * 0.6, 3)
        weights["ingredient_score"] = round(weights.get("ingredient_score", 0) + 0.25, 3)
        explanations.append({
            "reason": "用户不追求低价，更适合把价格理解为品质/体验下限，而不是预算上限",
            "affected_weights": ["budget_match", "value_score", "ingredient_score"],
            "direction": "adjust",
        })
    elif budget_intent == "target_around":
        weights["budget_match"] = round(weights.get("budget_match", 0) + 0.2, 3)
        explanations.append({
            "reason": "用户给出目标价位，接近该价位即可，不按严格预算上限处理",
            "affected_weights": ["budget_match"],
            "direction": "boost",
        })
    elif budget_intent == "range":
        weights["budget_match"] = round(weights.get("budget_match", 0) + 0.35, 3)
        explanations.append({
            "reason": "用户给出预算区间，区间内匹配度更重要",
            "affected_weights": ["budget_match"],
            "direction": "boost",
        })
    elif budget_intent in ("no_limit", "flexible") or price_sensitivity == "low":
        weights["budget_match"] = round(weights.get("budget_match", 0) * 0.25, 3)
        weights["value_score"] = round(weights.get("value_score", 0) * 0.55, 3)
        explanations.append({
            "reason": "用户明确表示价格不是主要限制，降低预算/性价比对排序的影响",
            "affected_weights": ["budget_match", "value_score"],
            "direction": "reduce",
        })
    elif budget_intent in ("strict_limit", "value_first") or price_sensitivity == "high" or budget_flexibility == "low":
        weights["budget_match"] = round(weights.get("budget_match", 0) + 0.5, 3)
        weights["value_score"] = round(weights.get("value_score", 0) + 0.3, 3)
        explanations.append({
            "reason": "用户对价格更敏感，预算和性价比需要更靠前",
            "affected_weights": ["budget_match", "value_score"],
            "direction": "boost",
        })

    # Taste priority strength.
    taste_priority_level = meal_intent.get("tastePriorityLevel", "unknown")
    if taste_priority_level == "dominant":
        weights["taste_score"] = round(weights.get("taste_score", 0) + 1.4, 3)
        weights["ingredient_score"] = round(weights.get("ingredient_score", 0) + 0.9, 3)
        weights["consistency_score"] = round(weights.get("consistency_score", 0) + 0.8, 3)
        explanations.append({
            "reason": "用户表达的是味道绝对优先，不只是普通口味偏好",
            "affected_weights": ["taste_score", "ingredient_score", "consistency_score"],
            "direction": "boost",
        })
    elif taste_priority_level == "high":
        weights["taste_score"] = round(weights.get("taste_score", 0) + 0.7, 3)
        weights["ingredient_score"] = round(weights.get("ingredient_score", 0) + 0.4, 3)
        weights["consistency_score"] = round(weights.get("consistency_score", 0) + 0.4, 3)
        explanations.append({
            "reason": "用户把味道放在较高优先级",
            "affected_weights": ["taste_score", "ingredient_score", "consistency_score"],
            "direction": "boost",
        })

    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None:
        if wait_tolerance <= 10:
            weights["waiting_risk"] = round(weights.get("waiting_risk", 0) + 1.5, 3)
            explanations.append({
                "reason": "赶时间/等位容忍极低",
                "affected_weights": ["等位风险"],
                "direction": "boost",
            })
        elif wait_tolerance <= 15:
            weights["waiting_risk"] = round(weights.get("waiting_risk", 0) + 0.8, 3)
            explanations.append({
                "reason": "不想排队",
                "affected_weights": ["等位风险"],
                "direction": "boost",
            })
        elif wait_tolerance >= 60:
            weights["waiting_risk"] = round(weights.get("waiting_risk", 0) * 0.3, 3)
            explanations.append({
                "reason": "可以等位",
                "affected_weights": ["等位风险"],
                "direction": "reduce",
            })

    decision_burden = meal_intent.get("decisionBurden", "normal")
    if decision_burden == "low_friction":
        weights["consistency_score"] = round(weights.get("consistency_score", 0) + 0.7, 3)
        weights["waiting_risk"] = round(weights.get("waiting_risk", 0) + 0.6, 3)
        weights["prepared_food_risk"] = round(weights.get("prepared_food_risk", 0) + 0.4, 3)
        weights["influencer_hype_risk"] = round(weights.get("influencer_hype_risk", 0) + 0.3, 3)
        weights["recent_trend"] = round(weights.get("recent_trend", 0) * 0.75, 3)
        explanations.append({
            "reason": "用户更需要省心、少纠结、少踩雷",
            "affected_weights": ["稳定性评分", "等位风险", "预制菜风险", "网红溢价风险"],
            "direction": "boost",
        })
    elif decision_burden == "exploratory":
        weights["recent_trend"] = round(weights.get("recent_trend", 0) + 0.4, 3)
        explanations.append({
            "reason": "用户更愿意探索新鲜选择",
            "affected_weights": ["近期趋势"],
            "direction": "boost",
        })

    # ---- 6. 距离容忍度 ----
    # 核心变更：distanceToleranceMinutes 为 None 时（用户未提距离），不做距离权重调整
    distance_tolerance = meal_intent.get("distanceToleranceMinutes")
    if distance_tolerance is not None:
        if distance_tolerance <= 15:
            weights["distance_minutes"] = round(weights.get("distance_minutes", 0) + 0.8, 3)
            explanations.append({
                "reason": "对距离敏感",
                "affected_weights": ["距离远近"],
                "direction": "boost",
            })
        elif distance_tolerance >= 40:
            weights["distance_minutes"] = round(weights.get("distance_minutes", 0) * 0.3, 3)
            explanations.append({
                "reason": "距离不敏感",
                "affected_weights": ["距离远近"],
                "direction": "reduce",
            })

    # ---- 7. 拍照需求权重 ----
    photo_need = meal_intent.get("photoNeed", "none")
    if photo_need in ("important", "must"):
        weights["photo_social_score"] = round(weights.get("photo_social_score", 0) + 1.5, 3)
        weights["environment_score"] = round(weights.get("environment_score", 0) + 0.8, 3)
        explanations.append({
            "reason": "拍照出片是重要需求",
            "affected_weights": ["拍照社交评分", "环境评分"],
            "direction": "boost",
        })
    elif photo_need == "nice_to_have":
        weights["photo_social_score"] = round(weights.get("photo_social_score", 0) + 0.5, 3)
        explanations.append({
            "reason": "拍照有一定需求",
            "affected_weights": ["拍照社交评分"],
            "direction": "boost",
        })

    # ---- 8. 容忍短板降权 ----
    for tw in meal_intent.get("toleratedWeaknesses", []):
        reduce_keys = TOLERATED_WEAKNESS_WEIGHT_REDUCE.get(tw, [])
        for weight_key in reduce_keys:
            weights[weight_key] = round(weights.get(weight_key, 0) * 0.4, 3)
        if reduce_keys:
            tw_labels = {
                "environment": "环境", "service": "服务", "distance": "距离",
                "wait": "等位", "price": "价格", "consistency": "稳定性",
            }
            label = tw_labels.get(tw, tw)
            affected = [WEIGHT_LABELS.get(k, k) for k in reduce_keys]
            explanations.append({
                "reason": f"您容忍「{label}」的短板",
                "affected_weights": affected,
                "direction": "reduce",
            })

    # ---- 9. 风险容忍度调整 ----
    risk_tolerance = meal_intent.get("riskTolerance", "medium")
    risk_weight_map = {"very_low": 2.0, "low": 1.5, "medium": 1.0, "high": 0.5}
    risk_factor = risk_weight_map.get(risk_tolerance, 1.0)
    for risk_key in ["influencer_hype_risk", "prepared_food_risk", "waiting_risk", "recent_trend"]:
        weights[risk_key] = round(weights.get(risk_key, 0) * risk_factor, 3)
    if risk_factor != 1.0:
        explanations.append({
            "reason": f"风险容忍度「{risk_tolerance}」",
            "affected_weights": ["网红溢价风险", "预制菜风险", "等位风险", "近期趋势"],
            "direction": "boost" if risk_factor > 1.0 else "reduce",
        })

    # ---- 10. 本地人偏好 ----
    if meal_intent.get("wantsLocal"):
        weights["influencer_hype_risk"] = round(weights.get("influencer_hype_risk", 0) + 0.5, 3)
        weights["value_score"] = round(weights.get("value_score", 0) + 0.3, 3)
        explanations.append({
            "reason": "偏好本地人常去的小馆",
            "affected_weights": ["网红溢价风险", "性价比评分"],
            "direction": "boost",
        })

    # ---- 11. 多人折中场景增强 ----
    party_size = meal_intent.get("partySize", 2)
    if party_size >= 4:
        weights["budget_match"] = round(weights.get("budget_match", 0) + 0.5, 3)
        weights["diet_constraint_match"] = round(weights.get("diet_constraint_match", 0) + 0.5, 3)
        weights["consistency_score"] = round(weights.get("consistency_score", 0) + 0.3, 3)
        weights["waiting_risk"] = round(weights.get("waiting_risk", 0) + 0.3, 3)
        explanations.append({
            "reason": f"{party_size}人聚餐，预算匹配和饮食约束更重要",
            "affected_weights": ["预算匹配", "饮食约束匹配", "稳定性评分", "等位风险"],
            "direction": "boost",
        })

    # ---- 12. 容忍短板对应的反向权重增强 ----
    for tw in meal_intent.get("toleratedWeaknesses", []):
        if tw == "service":
            weights["taste_score"] = round(weights.get("taste_score", 0) + 0.3, 3)
        elif tw == "environment":
            weights["taste_score"] = round(weights.get("taste_score", 0) + 0.2, 3)
            weights["value_score"] = round(weights.get("value_score", 0) + 0.2, 3)

    # ---- 13. 场景辅助调整（最末，仅微调） ----
    scene = meal_intent.get("scene", "casual")
    scene_adjusts = SCENE_WEIGHT_ADJUST.get(scene, {})
    for weight_key, adjust in scene_adjusts.items():
        old_val = weights.get(weight_key, 0)
        new_val = old_val + (adjust - 1.0) * old_val
        weights[weight_key] = round(new_val, 3)
    if scene_adjusts:
        from .intent_parser import SCENE_LABELS
        scene_label = SCENE_LABELS.get(scene, scene)
        affected = [WEIGHT_LABELS.get(k, k) for k in scene_adjusts.keys()]
        explanations.append({
            "reason": f"场景为「{scene_label}」（辅助调权）",
            "affected_weights": affected,
            "direction": "adjust",
        })

    # 确保所有权重 >= 0
    for k in weights:
        weights[k] = max(0.0, weights[k])

    # ---- 14. 决策风格辅助调权（最末，仅微调） ----
    # decisionStyle 仅辅助调权，用户明确表达的硬约束优先级更高
    validated_style = validate_decision_style(decision_style)
    if validated_style != "balanced":
        from .decision_style import STYLE_LABELS as _STYLE_LABELS
        from .decision_style import STYLE_WEIGHT_ADJUSTMENTS as _STYLE_WA

        weights = apply_decision_style_to_weights(weights, validated_style)
        style_label = _STYLE_LABELS.get(validated_style, validated_style)
        affected_keys = list(_STYLE_WA.get(validated_style, {}).keys())
        affected = [WEIGHT_LABELS.get(k, k) for k in affected_keys]
        explanations.append({
            "reason": f"决策风格「{style_label}」",
            "affected_weights": affected,
            "direction": "adjust",
        })

    return {
        "weights": weights,
        "explanations": explanations,
    }
