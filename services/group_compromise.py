# -*- coding: utf-8 -*-
"""
多人折中推荐模块 —— group_compromise.py

当 mealIntent 中存在多人冲突或 partySize > 2 时，
输出多人饭局的共同约束、冲突点和折中策略。

核心原则：
1. 基于 mealIntent 的 partySize、dietConstraints、budgetMax、
   avoidRisks、conflictPoints、priorityAspects、photoNeed 推导
2. 不新增复杂投票系统
3. 不改变排名主逻辑
4. 不按固定输入硬编码
5. 如果不是多人场景，enabled=false，其他字段为空数组或简短说明
6. 文案要具体，例如"拍照需求可能无法完全满足"，不要空泛
7. 不出现与 mealIntent 矛盾的结论
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


# ============================================================
# 饮食约束中文标签
# ============================================================
DIET_LABELS: dict[str, str] = {
    "no_spicy": "不吃辣",
    "light": "清淡",
    "halal": "清真",
    "vegetarian": "素食",
    "allergy_seafood": "海鲜过敏",
    "no_raw": "不吃生食",
}

# 规避风险中文标签
RISK_LABELS: dict[str, str] = {
    "fake_reviews": "刷评",
    "influencer_hype": "网红溢价",
    "prepared_food": "预制菜",
    "long_queue": "排队",
    "inconsistent": "不稳定",
    "hygiene": "卫生",
    "price_trap": "宰客",
}

# 优先维度中文标签
ASPECT_LABELS: dict[str, str] = {
    "taste": "口味",
    "environment": "环境",
    "service": "服务",
    "value": "性价比",
    "photo": "拍照出片",
    "ingredient": "食材",
    "consistency": "稳定性",
    "novelty": "新奇度",
}


def generate_group_compromise(
    meal_intent: dict,
    top_recommendation: dict,
    decision_ranking: list[dict],
    dish_advice: dict,
) -> dict:
    """
    生成多人折中推荐。

    Args:
        meal_intent: 饭局画像
        top_recommendation: 首选推荐
        decision_ranking: 决策榜
        dish_advice: 点菜建议

    Returns:
        groupCompromise 字典
    """
    party_size = meal_intent.get("partySize", 2)
    diet_constraints = meal_intent.get("dietConstraints", [])
    budget_max = meal_intent.get("budgetMax")
    avoid_risks = meal_intent.get("avoidRisks", [])
    conflict_points = meal_intent.get("conflictPoints", [])
    priority_aspects = meal_intent.get("priorityAspects", [])
    photo_need = meal_intent.get("photoNeed", "none")
    scene = meal_intent.get("scene", "casual")
    cuisine_preference = meal_intent.get("cuisinePreference", [])
    tolerated_weaknesses = meal_intent.get("toleratedWeaknesses", [])

    # ---- 判断是否为多人场景 ----
    is_group = _is_group_scene(party_size, scene, conflict_points)

    if not is_group:
        return _build_disabled_result(party_size)

    # ---- 共同约束 ----
    common_constraints = _derive_common_constraints(
        diet_constraints, budget_max, avoid_risks, priority_aspects,
        photo_need, tolerated_weaknesses,
    )

    # ---- 冲突点 ----
    conflicts = _derive_conflicts(
        conflict_points, diet_constraints, priority_aspects,
        photo_need, budget_max, cuisine_preference,
    )

    # ---- 折中策略 ----
    strategy = _derive_strategy(
        conflicts, common_constraints, party_size, budget_max,
        diet_constraints, top_recommendation, decision_ranking, dish_advice,
    )

    # ---- 谁可能需要妥协 ----
    who_may_compromise = _derive_who_may_compromise(
        conflicts, diet_constraints, priority_aspects,
        photo_need, budget_max,
    )

    return {
        "enabled": True,
        "commonConstraints": common_constraints,
        "conflicts": conflicts,
        "strategy": strategy,
        "whoMayCompromise": who_may_compromise,
    }


# ============================================================
# 内部函数
# ============================================================

def _is_group_scene(
    party_size: int,
    scene: str,
    conflict_points: list[str],
) -> bool:
    """
    判断是否为多人场景。

    多人场景条件（满足任一）：
    - partySize > 2
    - scene 为 family / friends
    - conflict_points 中有多人相关冲突
    """
    if party_size > 2:
        return True

    if scene in ("family", "friends"):
        return True

    # 从冲突点中检测多人相关关键词
    group_keywords = ["多人", "有人", "大家", "不同需求", "众口难调"]
    for cp in conflict_points:
        for kw in group_keywords:
            if kw in cp:
                return True

    return False


def _build_disabled_result(party_size: int) -> dict:
    """构建 disabled 的结果。"""
    return {
        "enabled": False,
        "commonConstraints": [],
        "conflicts": [],
        "strategy": "当前为非多人场景，无需多人折中" if party_size <= 2 else "",
        "whoMayCompromise": [],
    }


def _derive_common_constraints(
    diet_constraints: list[str],
    budget_max: Optional[int],
    avoid_risks: list[str],
    priority_aspects: list[str],
    photo_need: str,
    tolerated_weaknesses: list[str],
) -> list[str]:
    """
    推导多人饭局的共同约束。

    共同约束 = 所有人都必须满足的硬约束和强偏好。
    """
    constraints: list[str] = []

    # 1. 饮食约束是硬约束（所有人都要遵守）
    for dc in diet_constraints:
        label = DIET_LABELS.get(dc, dc)
        constraints.append(f"全员{label}")

    # 2. 预算上限是共同约束
    if budget_max is not None:
        constraints.append(f"人均不超过{budget_max}元")

    # 3. 规避风险是共同约束
    for risk in avoid_risks:
        label = RISK_LABELS.get(risk, risk)
        constraints.append(f"避免{label}")

    # 4. 共同优先维度
    if priority_aspects:
        aspect_names = [ASPECT_LABELS.get(a, a) for a in priority_aspects[:3]]
        constraints.append(f"大家都在意{'、'.join(aspect_names)}")

    # 5. 拍照需求是共同偏好
    if photo_need in ("important", "must"):
        constraints.append("需要适合拍照")

    # 6. 容忍短板代表可以放宽的维度
    if tolerated_weaknesses:
        tw_labels = {
            "environment": "环境", "service": "服务", "distance": "距离",
            "wait": "等位", "price": "价格", "consistency": "稳定性",
        }
        tw_names = [tw_labels.get(tw, tw) for tw in tolerated_weaknesses[:3]]
        constraints.append(f"可以放宽{'、'.join(tw_names)}")

    return constraints[:8]


def _derive_conflicts(
    conflict_points: list[str],
    diet_constraints: list[str],
    priority_aspects: list[str],
    photo_need: str,
    budget_max: Optional[int],
    cuisine_preference: list[str],
) -> list[str]:
    """
    推导多人饭局的冲突点。

    冲突 = 不同人可能存在分歧的维度。
    """
    conflicts: list[str] = []

    # 1. 直接从 mealIntent.conflictPoints 提取（已由 intent_parser 检测）
    for cp in conflict_points:
        if cp and cp not in conflicts:
            conflicts.append(cp)

    # 2. 饮食约束 + 菜系偏好的冲突
    if diet_constraints and cuisine_preference:
        if "no_spicy" in diet_constraints and any(
            c in cuisine_preference for c in ["中餐-川菜", "中餐-湘菜", "火锅"]
        ):
            conflict_text = "有人不吃辣但选了辣味菜系，需要兼顾"
            if conflict_text not in conflicts:
                conflicts.append(conflict_text)

        if "allergy_seafood" in diet_constraints and "日料" in cuisine_preference:
            conflict_text = "有人海鲜过敏但选了日料，点菜需避开海鲜类"
            if conflict_text not in conflicts:
                conflicts.append(conflict_text)

        if "no_raw" in diet_constraints and "日料" in cuisine_preference:
            conflict_text = "有人不吃生食但选了日料，建议避开刺身"
            if conflict_text not in conflicts:
                conflicts.append(conflict_text)

    # 3. 拍照需求 vs 预算约束
    if photo_need in ("important", "must") and budget_max is not None and budget_max <= 100:
        conflict_text = "拍照出片需求和较低预算可能难以同时满足"
        if conflict_text not in conflicts:
            conflicts.append(conflict_text)

    # 4. 多个优先维度之间的冲突
    if len(priority_aspects) >= 3:
        aspect_names = [ASPECT_LABELS.get(a, a) for a in priority_aspects[:4]]
        conflict_text = f"多个优先维度（{'、'.join(aspect_names)}）很难同时最优，需要取舍"
        if conflict_text not in conflicts:
            conflicts.append(conflict_text)

    # 5. 口味 vs 环境/拍照的常见冲突
    if "taste" in priority_aspects and "photo" in priority_aspects:
        conflict_text = "口味和拍照出片很难同时最优，网红店味道不一定好"
        if conflict_text not in conflicts:
            conflicts.append(conflict_text)

    # 6. 预算 vs 优先维度的冲突
    if budget_max is not None and budget_max <= 80 and len(priority_aspects) >= 2:
        aspect_names = [ASPECT_LABELS.get(a, a) for a in priority_aspects[:2]]
        conflict_text = f"预算有限，{'和'.join(aspect_names)}可能需要取舍"
        if conflict_text not in conflicts:
            conflicts.append(conflict_text)

    return conflicts[:6]


def _derive_strategy(
    conflicts: list[str],
    common_constraints: list[str],
    party_size: int,
    budget_max: Optional[int],
    diet_constraints: list[str],
    top_recommendation: dict,
    decision_ranking: list[dict],
    dish_advice: dict,
) -> str:
    """
    推导折中策略。

    策略 = 在冲突存在时，如何找到"最大公约数"。
    """
    if not conflicts:
        # 无冲突时，策略聚焦于满足共同约束
        if common_constraints:
            return _build_no_conflict_strategy(
                party_size, budget_max, diet_constraints, top_recommendation
            )
        return f"多人聚餐，建议选综合评分高的餐厅，兼顾大家的基本需求"

    parts: list[str] = []

    # 1. 核心原则：先满足硬约束
    if diet_constraints:
        diet_labels = [DIET_LABELS.get(d, d) for d in diet_constraints]
        parts.append(f"先确保{'、'.join(diet_labels)}的硬约束满足")

    # 2. 预算策略
    if budget_max is not None:
        if budget_max <= 80:
            parts.append("预算较紧，优先选性价比高的")
        elif budget_max <= 150:
            parts.append("预算适中，可以在核心维度上挑好的")
        else:
            parts.append("预算充裕，可以在多个维度上兼顾")

    # 3. 多人场景特定策略
    if party_size >= 6:
        parts.append("人数较多，建议选菜品丰富、上菜快的，避免等太久")
    elif party_size >= 4:
        parts.append("建议选菜品覆盖面广的餐厅")

    # 4. 冲突相关的具体策略
    has_diet_conflict = any("不吃辣" in c or "海鲜过敏" in c or "不吃生食" in c for c in conflicts)
    if has_diet_conflict:
        parts.append("点菜时分开点辣和不辣的菜，照顾不同口味")

    has_photo_budget_conflict = any("拍照" in c and "预算" in c for c in conflicts)
    if has_photo_budget_conflict:
        parts.append("拍照需求可能无法完全满足，建议选环境有亮点的平价餐厅")

    has_multi_aspect_conflict = any("多个优先维度" in c or "取舍" in c for c in conflicts)
    if has_multi_aspect_conflict:
        parts.append("核心维度优先，次要维度可以妥协")

    # 5. 如果没有特定策略，给出通用建议
    if not parts:
        top_name = top_recommendation.get("restaurantName", "")
        if top_name:
            parts.append(f"「{top_name}」是当前综合最优选，满足大部分需求")
        else:
            parts.append("建议选综合评分最高的餐厅，满足大家的基本需求")

    return "；".join(parts)


def _build_no_conflict_strategy(
    party_size: int,
    budget_max: Optional[int],
    diet_constraints: list[str],
    top_recommendation: dict,
) -> str:
    """构建无冲突时的策略。"""
    parts: list[str] = []

    top_name = top_recommendation.get("restaurantName", "")

    if diet_constraints:
        diet_labels = [DIET_LABELS.get(d, d) for d in diet_constraints]
        parts.append(f"确保{'、'.join(diet_labels)}需求满足")

    if budget_max is not None and budget_max <= 100:
        parts.append("预算范围内选综合评分最高的")

    if party_size >= 6:
        parts.append("人数较多，建议选菜品丰富、上菜快的")
    elif party_size >= 4:
        parts.append("建议选菜品丰富的")

    if top_name and not parts:
        parts.append(f"「{top_name}」满足所有共同约束，是较优选择")
    elif top_name:
        parts.append(f"「{top_name}」满足以上条件")

    if not parts:
        return "多人聚餐，选综合评分高的餐厅即可"

    return "；".join(parts)


def _derive_who_may_compromise(
    conflicts: list[str],
    diet_constraints: list[str],
    priority_aspects: list[str],
    photo_need: str,
    budget_max: Optional[int],
) -> list[str]:
    """
    推导谁可能需要妥协。

    策略：基于冲突点，推断哪些需求可能需要让步。
    """
    compromise: list[str] = []

    # 1. 饮食约束是硬约束，不能妥协
    # 但如果没有饮食约束相关冲突，说明这方面不需要妥协
    # 如果有辣味冲突，不吃辣的人的口味偏好可能受限
    has_spicy_conflict = any("不吃辣" in c and ("川菜" in c or "湘菜" in c or "辣味" in c) for c in conflicts)
    if has_spicy_conflict:
        compromise.append("不吃辣的人：需要在辣味菜系中选不辣的菜品")

    has_seafood_conflict = any("海鲜过敏" in c for c in conflicts)
    if has_seafood_conflict:
        compromise.append("海鲜过敏的人：可选非海鲜菜品，选择范围受限")

    has_raw_conflict = any("不吃生食" in c for c in conflicts)
    if has_raw_conflict:
        compromise.append("不吃生食的人：需要避开刺身类菜品")

    # 2. 拍照需求 vs 预算
    if photo_need in ("important", "must") and budget_max is not None and budget_max <= 100:
        compromise.append("想拍照的人：在低预算下可能需要降低对出片效果的期待")

    # 3. 多维度优先时，次要维度的人需要妥协
    if len(priority_aspects) >= 3:
        # 最后一个优先维度可能需要让步
        least_aspect = priority_aspects[-1]
        label = ASPECT_LABELS.get(least_aspect, least_aspect)
        compromise.append(f"优先{label}的人：多维兼顾时该维度可能被弱化")

    # 4. 口味 vs 拍照冲突
    if "taste" in priority_aspects and "photo" in priority_aspects:
        compromise.append("追求口味的人：网红店味道可能不如传统店")
        compromise.append("想拍照的人：老店环境可能不够出片")

    # 5. 通用多人场景
    if not compromise and len(priority_aspects) >= 2:
        first_label = ASPECT_LABELS.get(priority_aspects[0], priority_aspects[0])
        compromise.append(f"优先{first_label}的人：多人聚餐可能无法完全满足单一偏好")

    return compromise[:5]
