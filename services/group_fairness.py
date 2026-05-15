# -*- coding: utf-8 -*-
"""
多人妥协账本模块 —— group_fairness.py

在多人饭局中，不只输出"折中策略"，还要说明每类人的需求被满足了什么、
妥协了什么，让折中更透明，避免用户觉得系统不公平。

核心原则：
1. 不编造真实用户身份，只根据 mealIntent 中的 dietConstraints、
   priorityAspects、budgetMax、avoidRisks、conflictPoints 推导角色
2. 不使用过于精确的百分比，优先使用 low / medium / high impactLevel
3. protectedNeeds 表示被保障的需求
4. compromises 表示需要让步的地方
5. fairnessNote 说明原则：硬约束优先保障，软偏好之间做折中
6. 非多人场景返回 enabled=false
7. 不按固定输入硬编码
8. 与 group_compromise 模块互补，不替代
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# 饮食约束中文标签
_DIET_LABELS: dict[str, str] = {
    "no_spicy": "不吃辣",
    "light": "清淡",
    "halal": "清真",
    "vegetarian": "素食",
    "allergy_seafood": "海鲜过敏",
    "no_raw": "不吃生食",
}

# 优先维度中文标签
_ASPECT_LABELS: dict[str, str] = {
    "taste": "口味",
    "environment": "环境",
    "service": "服务",
    "value": "性价比",
    "photo": "拍照出片",
    "ingredient": "食材",
    "consistency": "稳定性",
    "novelty": "新奇度",
}

# 规避风险中文标签
_RISK_LABELS: dict[str, str] = {
    "fake_reviews": "刷评",
    "influencer_hype": "网红溢价",
    "prepared_food": "预制菜",
    "long_queue": "排队",
    "inconsistent": "不稳定",
    "hygiene": "卫生",
    "price_trap": "宰客",
}

# impactLevel 映射
_IMPACT_LEVELS = ["low", "medium", "high"]


def generate_group_fairness_ledger(
    meal_intent: dict,
    top_recommendation: dict,
    decision_ranking: list[dict],
    group_compromise: Optional[dict] = None,
) -> dict:
    """
    生成多人妥协账本。

    仅在多人场景触发：
    - partySize > 2
    - 或 groupCompromise.enabled = true
    - 或 conflictPoints 非空

    Args:
        meal_intent: 饭局画像
        top_recommendation: 首选推荐
        decision_ranking: 决策榜
        group_compromise: 多人折中结果（可为 None）

    Returns:
        groupFairnessLedger 字典
    """
    try:
        return _generate_fairness_impl(
            meal_intent, top_recommendation, decision_ranking, group_compromise,
        )
    except Exception as e:
        logger.warning(f"groupFairnessLedger 生成失败: {e}")
        return _build_disabled_result("生成失败")


def _generate_fairness_impl(
    meal_intent: dict,
    top_recommendation: dict,
    decision_ranking: list[dict],
    group_compromise: Optional[dict],
) -> dict:
    """核心生成逻辑。"""

    # ---- 判断是否为多人场景 ----
    party_size = meal_intent.get("partySize", 2)
    conflict_points = meal_intent.get("conflictPoints", [])
    gc_enabled = group_compromise.get("enabled", False) if group_compromise else False

    is_group = _is_group_scene(party_size, conflict_points, gc_enabled, meal_intent)

    if not is_group:
        return _build_disabled_result(
            "当前为非多人场景，无需多人妥协账本" if party_size <= 2 else ""
        )

    # ---- 推导利益相关方 ----
    stakeholders = _derive_stakeholders(
        meal_intent, top_recommendation, decision_ranking, group_compromise,
    )

    # ---- 生成摘要 ----
    summary = _build_summary(stakeholders, meal_intent)

    # ---- 生成公平说明 ----
    fairness_note = _build_fairness_note(stakeholders)

    return {
        "enabled": True,
        "summary": summary,
        "stakeholders": stakeholders,
        "fairnessNote": fairness_note,
    }


# ============================================================
# 判断是否多人场景
# ============================================================

def _is_group_scene(
    party_size: int,
    conflict_points: list[str],
    gc_enabled: bool,
    meal_intent: dict,
) -> bool:
    """判断是否为多人场景。"""
    if party_size > 2:
        return True
    if gc_enabled:
        return True
    if conflict_points:
        return True
    # 从场景判断
    return False


def _build_disabled_result(reason: str = "") -> dict:
    """构建 disabled 的结果。"""
    return {
        "enabled": False,
        "summary": reason or "当前场景无需多人妥协账本",
        "stakeholders": [],
        "fairnessNote": "",
    }


# ============================================================
# 推导利益相关方
# ============================================================

def _derive_stakeholders(
    meal_intent: dict,
    top_recommendation: dict,
    decision_ranking: list[dict],
    group_compromise: Optional[dict],
) -> list[dict]:
    """
    根据 mealIntent 推导利益相关方（角色）。

    角色来源：
    - dietConstraints → 饮食受限的人
    - priorityAspects → 不同优先维度的人
    - budgetMax → 预算敏感的人
    - avoidRisks → 风险规避的人
    - photoNeed → 想拍照的人
    - conflictPoints → 从冲突点推导的角色
    """
    stakeholders: list[dict] = []

    # 1. 饮食约束角色
    diet_constraints = meal_intent.get("dietConstraints", [])
    if diet_constraints:
        stakeholder = _build_diet_stakeholder(diet_constraints, meal_intent, top_recommendation)
        stakeholders.append(stakeholder)

    # 2. 拍照需求角色
    photo_need = meal_intent.get("photoNeed", "none")
    if photo_need in ("important", "must"):
        stakeholder = _build_photo_stakeholder(meal_intent, top_recommendation)
        stakeholders.append(stakeholder)

    # 3. 预算敏感角色
    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None and budget_max <= 100:
        stakeholder = _build_budget_stakeholder(budget_max, meal_intent, top_recommendation)
        stakeholders.append(stakeholder)

    # 4. 不想排队角色
    avoid_risks = meal_intent.get("avoidRisks", [])
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if "long_queue" in avoid_risks or (wait_tolerance is not None and wait_tolerance <= 15):
        stakeholder = _build_no_wait_stakeholder(meal_intent, top_recommendation, decision_ranking)
        stakeholders.append(stakeholder)

    # 5. 从冲突点推导角色
    conflict_points = meal_intent.get("conflictPoints", [])
    if conflict_points:
        stakeholder = _build_conflict_stakeholder(conflict_points, meal_intent, top_recommendation)
        if stakeholder:
            stakeholders.append(stakeholder)

    # 6. 从优先维度推导角色（如有多个不同优先维度）
    priority_aspects = meal_intent.get("priorityAspects", [])
    if len(priority_aspects) >= 2:
        stakeholder = _build_priority_stakeholder(priority_aspects, meal_intent, top_recommendation)
        stakeholders.append(stakeholder)

    return stakeholders[:6]  # 最多6个利益相关方


def _build_diet_stakeholder(
    diet_constraints: list[str],
    meal_intent: dict,
    top_recommendation: dict,
) -> dict:
    """构建饮食约束角色。"""
    labels = [_DIET_LABELS.get(dc, dc) for dc in diet_constraints]
    role = "、".join(labels) + "的人"

    # protectedNeeds：饮食硬约束通常会被保障
    protected: list[str] = []
    for label in labels:
        protected.append(f"{label}的菜品选择")

    # compromises：可能需要在菜系丰富度上让步
    compromises: list[str] = []
    cuisine_pref = meal_intent.get("cuisinePreference", [])
    if cuisine_pref:
        compromises.append("菜系选择范围受限，可能无法去最想吃的店")
    if len(diet_constraints) >= 2:
        compromises.append("多重饮食约束下，可选项较少")

    # 检查首选是否有饮食约束相关风险
    risk_warnings = top_recommendation.get("riskWarnings", [])
    diet_risk = any("饮食" in str(w) or "过敏" in str(w) or "辣" in str(w) for w in risk_warnings)
    if diet_risk:
        compromises.append("首选餐厅的饮食适配度存在风险，需确认菜单")

    if not compromises:
        compromises.append("选择范围可能略窄")

    impact = "low"
    if len(diet_constraints) >= 2:
        impact = "medium"
    if diet_risk:
        impact = "high"

    return {
        "role": role,
        "protectedNeeds": protected[:3],
        "compromises": compromises[:3],
        "impactLevel": impact,
        "explanation": f"硬约束已被优先保障，但在菜系选择上可能需要让步",
    }


def _build_photo_stakeholder(
    meal_intent: dict,
    top_recommendation: dict,
) -> dict:
    """构建拍照需求角色。"""
    role = "想拍照的人"

    protected: list[str] = ["出片效果基本满足"]
    compromises: list[str] = []

    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None and budget_max <= 100:
        compromises.append("低预算下拍照体验可能打折扣")
        protected = ["至少有一处可拍照的角落"]

    priority_aspects = meal_intent.get("priorityAspects", [])
    if "photo" in priority_aspects and len(priority_aspects) >= 3:
        compromises.append("多个优先维度难兼顾，拍照可能不是最优先")

    if not compromises:
        compromises.append("环境可能不是最出片的，但够用")

    impact = "medium"
    if budget_max is not None and budget_max <= 80:
        impact = "high"

    return {
        "role": role,
        "protectedNeeds": protected,
        "compromises": compromises[:3],
        "impactLevel": impact,
        "explanation": "拍照需求作为软偏好，在硬约束和核心维度之后考虑",
    }


def _build_budget_stakeholder(
    budget_max: int,
    meal_intent: dict,
    top_recommendation: dict,
) -> dict:
    """构建预算敏感角色。"""
    role = "在意预算的人"

    protected: list[str] = [f"人均不超过{budget_max}元"]
    compromises: list[str] = []

    priority_aspects = meal_intent.get("priorityAspects", [])
    if len(priority_aspects) >= 2:
        aspect_names = [_ASPECT_LABELS.get(a, a) for a in priority_aspects[:2]]
        compromises.append(f"{'和'.join(aspect_names)}可能无法同时满足最高标准")

    if budget_max <= 60:
        compromises.append("预算较紧，选择范围受限")
    elif budget_max <= 80:
        compromises.append("需要在核心维度上做取舍")

    if not compromises:
        compromises.append("可能需要放弃部分加分体验")

    impact = "low" if budget_max > 80 else "medium"

    return {
        "role": role,
        "protectedNeeds": protected,
        "compromises": compromises[:3],
        "impactLevel": impact,
        "explanation": "预算作为硬约束会被保障，但在体验丰富度上可能让步",
    }


def _build_no_wait_stakeholder(
    meal_intent: dict,
    top_recommendation: dict,
    decision_ranking: list[dict],
) -> dict:
    """构建不想排队角色。"""
    role = "不想排队的人"

    protected: list[str] = ["等位时间有上限"]
    compromises: list[str] = []

    # 检查首选等位风险
    top_id = top_recommendation.get("restaurantId", "")
    top_rest = None
    for item in decision_ranking:
        rest = item.get("restaurant", {})
        if rest.get("id") == top_id:
            top_rest = rest
            break

    if top_rest:
        waiting_risk = top_rest.get("waitingRisk", "none")
        if waiting_risk in ("high", "extreme"):
            compromises.append("首选餐厅等位风险高，可能需要切换备选")
            protected = ["如果等位过长，可以切换到备选"]
        elif waiting_risk == "medium":
            compromises.append("首选可能需要短暂等位")

    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None and wait_tolerance <= 10:
        compromises.append("几乎无法容忍等位，选择面较窄")

    if not compromises:
        compromises.append("可能需要接受短暂等位或切换备选")

    impact = "low"
    if wait_tolerance is not None and wait_tolerance <= 10:
        impact = "high"
    elif wait_tolerance is not None and wait_tolerance <= 15:
        impact = "medium"

    return {
        "role": role,
        "protectedNeeds": protected,
        "compromises": compromises[:3],
        "impactLevel": impact,
        "explanation": "等位上限会被保障，但可能需要切换餐厅来实现",
    }


def _build_conflict_stakeholder(
    conflict_points: list[str],
    meal_intent: dict,
    top_recommendation: dict,
) -> Optional[dict]:
    """从冲突点推导角色。"""
    if not conflict_points:
        return None

    role = "有不同需求的人"

    protected: list[str] = []
    compromises: list[str] = []

    for cp in conflict_points[:3]:
        if "辣" in cp:
            protected.append("不吃辣的菜品保障")
            compromises.append("辣味菜品选择受限")
        elif "拍照" in cp:
            protected.append("基本拍照需求")
            compromises.append("最出片的店可能不在预算内")
        elif "预算" in cp:
            protected.append("预算不被突破")
            compromises.append("体验丰富度可能打折")
        elif "排队" in cp:
            protected.append("等位上限")
            compromises.append("可能需要换店")
        else:
            protected.append("基本需求满足")
            compromises.append(cp)

    # 去重
    protected = list(dict.fromkeys(protected))[:3]
    compromises = list(dict.fromkeys(compromises))[:3]

    if not protected:
        protected.append("基本需求满足")
    if not compromises:
        compromises.append("部分偏好需要让步")

    return {
        "role": role,
        "protectedNeeds": protected,
        "compromises": compromises,
        "impactLevel": "medium",
        "explanation": "冲突存在时，硬约束优先，软偏好之间做折中",
    }


def _build_priority_stakeholder(
    priority_aspects: list[str],
    meal_intent: dict,
    top_recommendation: dict,
) -> dict:
    """构建多优先维度角色。"""
    aspect_names = [_ASPECT_LABELS.get(a, a) for a in priority_aspects[:3]]
    role = f"在意{'、'.join(aspect_names)}的人"

    protected: list[str] = [f"第一优先「{aspect_names[0]}」基本满足"]
    compromises: list[str] = []

    if len(aspect_names) >= 2:
        compromises.append(f"「{aspect_names[1]}」可能无法完全满足")
    if len(aspect_names) >= 3:
        compromises.append(f"「{aspect_names[2]}」最可能被弱化")

    if not compromises:
        compromises.append("次要维度可能需要妥协")

    return {
        "role": role,
        "protectedNeeds": protected,
        "compromises": compromises[:3],
        "impactLevel": "medium" if len(priority_aspects) >= 3 else "low",
        "explanation": "多维度优先时，排名靠前的维度优先保障，靠后的维度可能让步",
    }


# ============================================================
# 摘要和公平说明
# ============================================================

def _build_summary(stakeholders: list[dict], meal_intent: dict) -> str:
    """生成摘要。"""
    if not stakeholders:
        return "多人场景下暂无明确冲突"

    party_size = meal_intent.get("partySize", 2)
    parts: list[str] = []

    # 统计 impactLevel
    high_count = sum(1 for s in stakeholders if s.get("impactLevel") == "high")
    medium_count = sum(1 for s in stakeholders if s.get("impactLevel") == "medium")

    if high_count > 0:
        parts.append(f"{high_count} 类需求存在明显妥协")
    if medium_count > 0:
        parts.append(f"{medium_count} 类需求有中等程度让步")

    protected_total = sum(len(s.get("protectedNeeds", [])) for s in stakeholders)
    compromise_total = sum(len(s.get("compromises", [])) for s in stakeholders)

    parts.append(f"共保障 {protected_total} 项核心需求，{compromise_total} 项偏好需要让步")

    return "；".join(parts)


def _build_fairness_note(stakeholders: list[dict]) -> str:
    """生成公平说明。"""
    if not stakeholders:
        return ""

    has_high = any(s.get("impactLevel") == "high" for s in stakeholders)

    note = "折中原则：硬约束（饮食安全、预算上限）优先保障，软偏好（口味、拍照、环境）之间做折中。"
    if has_high:
        note += " 存在明显妥协的需求方，建议到店后特别注意。"

    return note
