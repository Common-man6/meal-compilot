# -*- coding: utf-8 -*-
"""
体检单店模块 —— diagnose.py

针对指定餐厅，基于用户饭局画像生成适配分析。
回答"这家店适不适合我这次饭局"。

核心原则：
- 复用 parse_meal_intent、build_weight_profile、score_restaurant、dish_advisor、reviewer
- 不新增独立评分公式
- 不按 name/id 写死任何结论
- 不声称真实体检真实商家，只基于合成数据输出当前饭局适配分析
"""
from __future__ import annotations

from typing import Any

from .weight_profile import build_weight_profile
from .scorer import score_restaurant
from .signal_extractor import extract_shop_signals
from .dish_advisor import generate_dish_advice
from .reviewer import review_decision


# ============================================================
# 维度名称映射
# ============================================================

_DIMENSION_LABELS: dict[str, str] = {
    "platform_rating": "平台评分",
    "taste_score": "口味",
    "ingredient_score": "食材",
    "consistency_score": "稳定性",
    "environment_score": "环境",
    "service_score": "服务",
    "value_score": "性价比",
    "photo_social_score": "拍照社交",
    "waiting_risk": "等位风险",
    "distance_minutes": "距离",
    "influencer_hype_risk": "网红溢价",
    "prepared_food_risk": "预制菜",
    "recent_trend": "近期趋势",
    "budget_match": "预算匹配",
    "diet_constraint_match": "饮食约束",
}

# 场景到中文名
_SCENE_LABELS: dict[str, str] = {
    "date": "约会",
    "friends": "朋友聚餐",
    "solo": "一人食",
    "business": "商务宴请",
    "family": "家庭聚餐",
    "celebration": "纪念日/庆祝",
    "casual": "随便吃吃",
    "late_night": "夜宵",
}

# 风险字段到中文
_RISK_LABELS: dict[str, str] = {
    "waitingRisk": "等位风险",
    "fakeReviewRisk": "刷评风险",
    "influencerHypeRisk": "网红溢价",
    "preparedFoodRisk": "预制菜风险",
}

_RISK_LEVEL_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3, "extreme": 4}


# ============================================================
# 核心：体检单店
# ============================================================

def diagnose_restaurant(
    restaurant: dict,
    meal_intent: dict,
) -> dict:
    """
    对指定餐厅进行"体检"，基于饭局画像生成适配分析。

    流程：
    1. build_weight_profile — 生成当前饭局的权重画像
    2. score_restaurant — 使用同一套评分算法打分
    3. 从评分结果中提取适配/不适配维度
    4. generate_dish_advice — 生成点菜建议
    5. review_decision — 检查硬约束
    6. 生成综合建议

    Args:
        restaurant: 餐厅数据
        meal_intent: 饭局画像（由 parse_meal_intent 生成）

    Returns:
        体检结果字典
    """
    # 1. 权重画像
    weight_profile = build_weight_profile(meal_intent)

    # 2. 评分（使用同一套 scorer）
    shop_signal = extract_shop_signals(restaurant)
    score_result = score_restaurant(restaurant, meal_intent, weight_profile, precomputed_signals=shop_signal)

    fit_score = round(score_result["decisionScore"], 2)
    score_breakdown = score_result.get("scoreBreakdown", {})
    boost_reasons = score_result.get("boostReasons", [])
    penalty_reasons = score_result.get("penaltyReasons", [])

    # 3. 提取适配/不适配维度
    suitable_for = _extract_suitable_for(score_breakdown, meal_intent, boost_reasons)
    not_suitable_for = _extract_not_suitable_for(score_breakdown, meal_intent, penalty_reasons, restaurant)

    # 4. 优劣势
    strengths = _extract_strengths(score_breakdown, boost_reasons)
    risks = _extract_risks(restaurant, penalty_reasons)

    # 5. 等位建议
    wait_advice = _generate_wait_advice(restaurant, meal_intent)

    # 6. 点菜建议（复用 dish_advisor）
    dish_advice = generate_dish_advice(restaurant, meal_intent)

    # 7. 套餐建议
    package_advice = dish_advice.get("recommendedPackage") or {}

    # 8. 硬约束复核（复用 reviewer）
    review_input = {
        "decisionRanking": [{"restaurant": restaurant, "rank": 1, "score": fit_score}],
        "downgradedHighScoreShops": [],
    }
    review_result = review_decision(review_input, meal_intent)

    # 9. 综合建议
    final_advice = _generate_final_advice(
        fit_score, suitable_for, not_suitable_for, risks, review_result, meal_intent, restaurant,
    )

    # 10. 数据合规声明
    data_disclaimer = (
        "⚠️ 本分析基于合成餐饮数据，不使用真实美团/大众点评评论，"
        "不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。"
        "真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、"
        "用户授权反馈和真实时间序列数据。"
    )

    return {
        "restaurant": _slim_restaurant(restaurant),
        "mealIntent": meal_intent,
        "fitScore": fit_score,
        "suitableFor": suitable_for,
        "notSuitableFor": not_suitable_for,
        "strengths": strengths,
        "risks": risks,
        "waitAdvice": wait_advice,
        "dishAdvice": _slim_dish_advice(dish_advice),
        "packageAdvice": package_advice,
        "finalAdvice": final_advice,
        "dataDisclaimer": data_disclaimer,
    }


# ============================================================
# 辅助函数
# ============================================================

def _slim_restaurant(r: dict) -> dict:
    """精简餐厅对象，只保留展示必要字段。"""
    fields = [
        "id", "name", "cuisine", "area", "avgPrice", "distanceMinutes",
        "platformRating", "reviewCount", "tags",
        "tasteScore", "ingredientScore", "consistencyScore",
        "environmentScore", "serviceScore", "valueScore", "photoSocialScore",
        "waitingRisk", "fakeReviewRisk", "influencerHypeRisk",
        "preparedFoodRisk", "recentTrend",
    ]
    return {k: r.get(k) for k in fields if k in r}


def _slim_dish_advice(advice: dict) -> dict:
    """精简点菜建议，去除菜品详情中的冗余字段。"""
    result = {}
    # 保留推荐菜和慎点菜的前5个（名字 + 理由）
    recommended = []
    for d in advice.get("recommendedDishes", [])[:5]:
        recommended.append({
            "name": d.get("name", ""),
            "reason": d.get("reason", ""),
        })
    result["recommendedDishes"] = recommended

    risky = []
    for d in advice.get("riskyDishes", [])[:3]:
        risky.append({
            "name": d.get("name", ""),
            "reason": d.get("reason", ""),
        })
    result["riskyDishes"] = risky

    # 饮食约束提醒
    result["dietWarnings"] = advice.get("dietWarnings", [])

    # 点菜策略
    result["orderingStrategy"] = advice.get("orderingStrategy", "")

    return result


def _extract_suitable_for(
    score_breakdown: dict,
    meal_intent: dict,
    boost_reasons: list[dict],
) -> list[str]:
    """提取适配维度（基于评分和 boost 原因）。"""
    suitable: list[str] = []

    # 基于用户优先维度
    priority_aspects = meal_intent.get("priorityAspects", [])
    aspect_to_dim = {
        "taste": "taste_score",
        "ingredient": "ingredient_score",
        "consistency": "consistency_score",
        "environment": "environment_score",
        "service": "service_score",
        "value": "value_score",
        "photo": "photo_social_score",
    }

    for aspect in priority_aspects:
        dim_key = aspect_to_dim.get(aspect)
        if dim_key and dim_key in score_breakdown:
            dim_score = score_breakdown[dim_key]
            dim_label = _DIMENSION_LABELS.get(dim_key, dim_key)
            if dim_score >= 0.6:
                suitable.append(f"{dim_label}评分较高（{dim_score:.1f}），符合你的{aspect}优先需求")

    # 基于 boost 原因
    for reason in boost_reasons[:3]:
        desc = reason.get("description", "")
        if desc and desc not in suitable:
            suitable.append(desc)

    return suitable[:5]


def _extract_not_suitable_for(
    score_breakdown: dict,
    meal_intent: dict,
    penalty_reasons: list[dict],
    restaurant: dict,
) -> list[str]:
    """提取不适配维度（基于评分、penalty 和硬约束）。"""
    not_suitable: list[str] = []

    # 基于用户优先维度检查低分
    priority_aspects = meal_intent.get("priorityAspects", [])
    aspect_to_dim = {
        "taste": "taste_score",
        "ingredient": "ingredient_score",
        "consistency": "consistency_score",
        "environment": "environment_score",
        "service": "service_score",
        "value": "value_score",
        "photo": "photo_social_score",
    }

    for aspect in priority_aspects:
        dim_key = aspect_to_dim.get(aspect)
        if dim_key and dim_key in score_breakdown:
            dim_score = score_breakdown[dim_key]
            dim_label = _DIMENSION_LABELS.get(dim_key, dim_key)
            if dim_score < 0.4:
                not_suitable.append(f"{dim_label}评分偏低（{dim_score:.1f}），不符合你的{aspect}优先需求")

    # 预算不匹配
    budget_max = meal_intent.get("budgetMax")
    avg_price = restaurant.get("avgPrice")
    if budget_max and avg_price and avg_price > budget_max * 1.3:
        not_suitable.append(f"人均 {avg_price} 元，超出你 {budget_max} 元预算较多")

    # 等位不匹配
    wait_risk = restaurant.get("waitingRisk", "none")
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None and wait_tolerance <= 15 and wait_risk in ("high", "extreme"):
        not_suitable.append("等位风险较高，不符合你的低等待需求")

    # 基于 penalty 原因
    for reason in penalty_reasons[:3]:
        desc = reason.get("description", "")
        if desc and desc not in not_suitable:
            not_suitable.append(desc)

    return not_suitable[:5]


def _extract_strengths(
    score_breakdown: dict,
    boost_reasons: list[dict],
) -> list[str]:
    """提取优势（全维度高分项，不限用户优先维度）。"""
    strengths: list[str] = []

    # 按分数排序取 Top 3 维度
    sorted_dims = sorted(score_breakdown.items(), key=lambda x: x[1], reverse=True)
    for dim_key, dim_val in sorted_dims[:3]:
        if dim_val >= 0.7:
            dim_label = _DIMENSION_LABELS.get(dim_key, dim_key)
            strengths.append(f"{dim_label}突出（{dim_val:.1f}）")

    # 来自 boost 原因的优势
    for reason in boost_reasons[:2]:
        desc = reason.get("description", "")
        if desc and desc not in strengths:
            strengths.append(desc)

    return strengths[:4]


def _extract_risks(
    restaurant: dict,
    penalty_reasons: list[dict],
) -> list[str]:
    """提取风险项（餐厅风险字段 + 评分 penalty）。"""
    risks: list[str] = []

    # 风险字段检查
    for field, label in _RISK_LABELS.items():
        level = restaurant.get(field, "none")
        if _RISK_LEVEL_ORDER.get(level, 0) >= 2:  # medium 及以上
            level_label = {"medium": "中等", "high": "较高", "extreme": "极高"}.get(level, level)
            risks.append(f"{label}：{level_label}")

    # penalty 原因中的风险
    for reason in penalty_reasons[:2]:
        rtype = reason.get("type", "")
        desc = reason.get("description", "")
        if "risk" in rtype and desc:
            risks.append(desc)

    return risks[:4]


def _generate_wait_advice(restaurant: dict, meal_intent: dict) -> str:
    """生成等位建议。"""
    wait_risk = restaurant.get("waitingRisk", "none")
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    scene = meal_intent.get("scene", "casual")
    scene_label = _SCENE_LABELS.get(scene, scene)

    parts: list[str] = []

    if wait_risk == "extreme":
        parts.append("该店等位风险极高，高峰期可能需要等待较长时间。")
    elif wait_risk == "high":
        parts.append("该店等位风险较高，饭点可能需要排队。")
    elif wait_risk == "medium":
        parts.append("该店有一定等位可能性，建议错峰前往。")
    elif wait_risk in ("low", "none"):
        parts.append("该店等位风险低，基本随到随吃。")

    if wait_tolerance is not None and wait_tolerance <= 15:
        if wait_risk in ("high", "extreme"):
            parts.append(f"你的{scene_label}场景等位容忍度较低，这家店可能不太适合。")
        elif wait_risk == "medium":
            parts.append(f"你的{scene_label}场景等位容忍度较低，建议提前预约或错峰。")
    elif wait_risk in ("high", "extreme"):
        parts.append("如介意等位，建议提前预约或选择非高峰时段。")

    return "".join(parts) if parts else "暂无等位信息。"


def _generate_final_advice(
    fit_score: float,
    suitable_for: list[str],
    not_suitable_for: list[str],
    risks: list[str],
    review_result: dict,
    meal_intent: dict,
    restaurant: dict,
) -> str:
    """生成综合建议（基于评分和约束检查，非固定文案）。"""
    scene = meal_intent.get("scene", "casual")
    scene_label = _SCENE_LABELS.get(scene, scene)
    restaurant_name = restaurant.get("name", "该店")

    parts: list[str] = []

    # 总体适配度
    if fit_score >= 3.5:
        parts.append(f"对于你的{scene_label}场景，「{restaurant_name}」整体适配度较高（评分 {fit_score:.1f}）。")
    elif fit_score >= 2.5:
        parts.append(f"对于你的{scene_label}场景，「{restaurant_name}」适配度中等（评分 {fit_score:.1f}），")
        if not_suitable_for:
            parts.append("有以下需要注意的方面。")
        else:
            parts.append("各方面表现均衡。")
    else:
        parts.append(f"对于你的{scene_label}场景，「{restaurant_name}」适配度偏低（评分 {fit_score:.1f}），")
        parts.append("可能不是最佳选择。")

    # 硬约束检查结果
    if not review_result.get("passed", True):
        failed_checks = [c["name"] for c in review_result.get("checks", []) if not c.get("passed", True)]
        if failed_checks:
            parts.append(f"未通过 {', '.join(failed_checks)} 检查，")

            # 检查具体失败原因
            for check in review_result.get("checks", []):
                if not check.get("passed", True) and check.get("suggestion"):
                    parts.append(check["suggestion"])
                    parts.append(" ")
                    break

    # 风险提醒
    if risks:
        parts.append(f"需注意：{'、'.join(risks[:2])}。")

    # 适配亮点
    if suitable_for and fit_score >= 2.5:
        parts.append("优势方面，" + "；".join(suitable_for[:2]) + "。")

    return "".join(parts)
