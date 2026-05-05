# -*- coding: utf-8 -*-
"""
反事实解释模块 —— counterfactual.py

回答"如果用户偏好变化，推荐结果会不会变化"。

核心原则：
- 反事实结果必须通过重新构造 mealIntent → 重新 build_weight_profile → 重新 score_restaurant 得出
- 不允许按店名/ID硬编码结果
- 不允许使用独立评分公式
- 不允许调用 LLM 直接生成反事实排名
- 解释文案基于 score/weight 变化，不是固定文案
"""
from __future__ import annotations

import copy
from typing import Any

from .weight_profile import build_weight_profile
from .scorer import rank_restaurants


# ============================================================
# 反事实场景定义
# ============================================================

def _make_taste_priority(base: dict) -> dict:
    """场景：如果你更重视味道"""
    cf = copy.deepcopy(base)
    aspects = set(cf.get("priorityAspects", []))
    aspects.update(["taste", "ingredient", "consistency"])
    cf["priorityAspects"] = list(aspects)
    return cf, "如果你更重视味道"


def _make_photo_priority(base: dict) -> dict:
    """场景：如果你更重视拍照出片"""
    cf = copy.deepcopy(base)
    aspects = set(cf.get("priorityAspects", []))
    aspects.update(["photo", "environment"])
    cf["priorityAspects"] = list(aspects)
    cf["photoNeed"] = "important"
    return cf, "如果你更重视拍照出片"


def _make_no_queue(base: dict) -> dict:
    """场景：如果你完全不想排队"""
    cf = copy.deepcopy(base)
    avoid = set(cf.get("avoidRisks", []))
    avoid.add("long_queue")
    cf["avoidRisks"] = list(avoid)
    cf["waitToleranceMinutes"] = 15
    return cf, "如果你完全不想排队"


def _make_budget_change(base: dict) -> tuple[dict, str]:
    """场景：如果预算变化"""
    cf = copy.deepcopy(base)
    current_budget = cf.get("budgetMax")

    if current_budget is not None and isinstance(current_budget, (int, float)):
        new_budget = current_budget + 50
        cf["budgetMax"] = new_budget
        label = f"如果预算放宽到 {new_budget} 元"
    else:
        cf["budgetMax"] = 100
        label = "如果加入人均100以内限制"

    return cf, label


# 场景生成器列表
_COUNTERFACTUAL_GENERATORS = [
    _make_taste_priority,
    _make_photo_priority,
    _make_no_queue,
    _make_budget_change,
]


# ============================================================
# 核心：生成反事实解释
# ============================================================

def generate_counterfactuals(
    base_meal_intent: dict,
    restaurants: list[dict],
    current_decision_ranking: list[dict],
    precomputed_signals: list[dict] | None = None,
) -> list[dict]:
    """
    生成反事实解释。

    对每个预定义场景：
    1. 修改 mealIntent
    2. 重新 build_weight_profile
    3. 重新 rank_restaurants
    4. 与当前 decisionRanking 对比
    5. 生成基于 score/weight 的解释

    Args:
        base_meal_intent: 当前饭局画像
        restaurants: 餐厅数据列表
        current_decision_ranking: 当前决策排序结果
        precomputed_signals: 预计算的餐厅信号

    Returns:
        反事实解释列表
    """
    results: list[dict] = []

    # 当前 Top 3 信息
    current_top3 = _extract_top3(current_decision_ranking)
    current_top = current_top3[0] if current_top3 else None

    for generator in _COUNTERFACTUAL_GENERATORS:
        cf_intent, scenario_label = generator(base_meal_intent)

        # 跳过与当前意图完全相同的场景
        if _intent_essentially_same(cf_intent, base_meal_intent):
            continue

        # 重新计算权重和排序（使用同一套 scorer + weight_profile）
        cf_weight_profile = build_weight_profile(cf_intent)
        cf_rank_result = rank_restaurants(
            restaurants, cf_intent, cf_weight_profile,
            precomputed_signals=precomputed_signals,
        )

        cf_decision_ranking = cf_rank_result["decisionRanking"]
        cf_top3 = _extract_top3(cf_decision_ranking)
        cf_top = cf_top3[0] if cf_top3 else None

        # 判断排序是否变化
        ranking_changed = _ranking_changed(current_top3, cf_top3)

        # 生成解释
        summary = _generate_summary(
            scenario_label, cf_intent, cf_weight_profile,
            current_top, cf_top, ranking_changed,
        )
        key_reason = _generate_key_reason(
            scenario_label, cf_intent, cf_weight_profile,
            current_top, cf_top, ranking_changed,
        )

        results.append({
            "scenario": scenario_label,
            "changedIntent": _summarize_changed_intent(base_meal_intent, cf_intent),
            "topRestaurantBefore": current_top or {"id": "", "name": "", "score": 0},
            "topRestaurantAfter": cf_top or {"id": "", "name": "", "score": 0},
            "rankingChanged": ranking_changed,
            "summary": summary,
            "keyReason": key_reason,
            "top3After": cf_top3,
        })

    return results


# ============================================================
# 辅助函数
# ============================================================

def _extract_top3(decision_ranking: list[dict]) -> list[dict]:
    """从 decisionRanking 中提取 Top 3 精简信息。"""
    result = []
    for item in decision_ranking[:3]:
        r = item.get("restaurant", {})
        result.append({
            "id": r.get("id", ""),
            "name": r.get("name", ""),
            "score": round(item.get("score", 0), 4),
        })
    return result


def _ranking_changed(before: list[dict], after: list[dict]) -> bool:
    """判断 Top 3 是否发生变化。"""
    if len(before) != len(after):
        return True
    for b, a in zip(before, after):
        if b.get("id") != a.get("id"):
            return True
    return False


def _intent_essentially_same(cf_intent: dict, base_intent: dict) -> bool:
    """判断反事实意图是否与原始意图实质相同（避免无意义场景）。"""
    # 比较 priorityAspects
    cf_aspects = set(cf_intent.get("priorityAspects", []))
    base_aspects = set(base_intent.get("priorityAspects", []))
    cf_avoid = set(cf_intent.get("avoidRisks", []))
    base_avoid = set(base_intent.get("avoidRisks", []))

    aspects_same = cf_aspects == base_aspects
    avoid_same = cf_avoid == base_avoid
    budget_same = cf_intent.get("budgetMax") == base_intent.get("budgetMax")
    wait_same = cf_intent.get("waitToleranceMinutes") == base_intent.get("waitToleranceMinutes")
    photo_same = cf_intent.get("photoNeed") == base_intent.get("photoNeed")

    return aspects_same and avoid_same and budget_same and wait_same and photo_same


def _summarize_changed_intent(base: dict, cf: dict) -> dict:
    """总结意图变化。"""
    changes: dict = {}

    # priorityAspects 变化
    base_aspects = set(base.get("priorityAspects", []))
    cf_aspects = set(cf.get("priorityAspects", []))
    added_aspects = cf_aspects - base_aspects
    if added_aspects:
        changes["priorityAspectsAdded"] = sorted(added_aspects)

    # avoidRisks 变化
    base_avoid = set(base.get("avoidRisks", []))
    cf_avoid = set(cf.get("avoidRisks", []))
    added_avoid = cf_avoid - base_avoid
    if added_avoid:
        changes["avoidRisksAdded"] = sorted(added_avoid)

    # budgetMax 变化
    if cf.get("budgetMax") != base.get("budgetMax"):
        changes["budgetMax"] = cf.get("budgetMax")

    # waitToleranceMinutes 变化
    if cf.get("waitToleranceMinutes") != base.get("waitToleranceMinutes"):
        changes["waitToleranceMinutes"] = cf.get("waitToleranceMinutes")

    # photoNeed 变化
    if cf.get("photoNeed") != base.get("photoNeed"):
        changes["photoNeed"] = cf.get("photoNeed")

    return changes


def _generate_summary(
    scenario_label: str,
    cf_intent: dict,
    cf_weight_profile: dict,
    current_top: dict | None,
    cf_top: dict | None,
    ranking_changed: bool,
) -> str:
    """
    生成反事实总结文案（基于 score/weight 变化，非固定文案）。
    """
    parts: list[str] = [scenario_label + "，"]

    # 权重变化描述
    weights = cf_weight_profile.get("weights", {})
    top_dims = sorted(weights.items(), key=lambda x: x[1], reverse=True)[:3]
    if top_dims:
        dim_names = [_dimension_label(d) for d, _ in top_dims]
        parts.append(f"权重最高的维度变为{'、'.join(dim_names)}，")

    if ranking_changed and current_top and cf_top:
        if current_top.get("id") == cf_top.get("id"):
            # 首选不变但后续排名变化
            parts.append(f"首选仍为「{cf_top.get('name', '')}」(评分 {cf_top.get('score', 0):.2f})，")
            parts.append("但后续排名发生了变化。")
        else:
            # 首选变化
            before_name = current_top.get("name", "")
            after_name = cf_top.get("name", "")
            before_score = current_top.get("score", 0)
            after_score = cf_top.get("score", 0)
            parts.append(
                f"首选从「{before_name}」(评分 {before_score:.2f}) "
                f"变为「{after_name}」(评分 {after_score:.2f})。"
            )
    elif not ranking_changed:
        parts.append("前三排名没有变化，")
        parts.append("说明当前首选对这种偏好变化比较稳定。")

    return "".join(parts)


def _generate_key_reason(
    scenario_label: str,
    cf_intent: dict,
    cf_weight_profile: dict,
    current_top: dict | None,
    cf_top: dict | None,
    ranking_changed: bool,
) -> str:
    """
    生成关键原因（基于权重变化和评分差异）。
    """
    weights = cf_weight_profile.get("weights", {})
    explanations = cf_weight_profile.get("explanations", [])

    # 找到权重调整中与场景相关的解释
    relevant_explanations = []
    for exp in explanations:
        reason = exp.get("reason", "")
        direction = exp.get("direction", "")
        if direction == "boost" and ("优先" in reason or "规避" in reason or "拍照" in reason or "预算" in reason):
            relevant_explanations.append(reason)

    if ranking_changed and cf_top and current_top:
        if cf_top.get("id") != current_top.get("id"):
            # 用权重维度解释
            top_dims = sorted(weights.items(), key=lambda x: x[1], reverse=True)[:2]
            dim_labels = "和".join([_dimension_label(d) for d, _ in top_dims])
            return f"因为{dim_labels}权重上升，评分体系重新计算后排名发生了变化"
        else:
            return f"首选稳定，但后续排名因权重调整而变化"
    elif not ranking_changed:
        top_dims = sorted(weights.items(), key=lambda x: x[1], reverse=True)[:2]
        dim_labels = "和".join([_dimension_label(d) for d, _ in top_dims])
        return f"虽然{dim_labels}权重上升，但当前首选在这些维度表现已经较好，排名未变"

    return "权重调整后评分重新计算"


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


def _dimension_label(dim_key: str) -> str:
    """将维度 key 转为中文标签。"""
    return _DIMENSION_LABELS.get(dim_key, dim_key)
