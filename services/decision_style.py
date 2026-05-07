# -*- coding: utf-8 -*-
"""
决策风格模块 —— decision_style.py

根据用户选择的决策风格（decisionStyle）辅助调整 weightProfile 权重。

核心原则：
1. decisionStyle 只能辅助调权，不能直接指定推荐结果
2. 用户自然语言和 selectedTags 中明确表达的硬约束优先级更高
3. 不按 name/id 硬编码任何推荐结果
4. 不改变 AI 语气，只调权重
5. 如果请求体没有 decisionStyle，默认 balanced，不影响任何权重
6. 不同 decisionStyle 通过调整权重维度的 multiplier 来影响排序，
   不直接干预评分算法

决策风格定义：
- balanced:         均衡（默认，不调权）
- safe:             稳妥少踩雷（提高稳定性/低等待，降低网红溢价风险）
- taste_first:      味道优先（提高口味/食材，降低环境/拍照）
- photo_first:      出片优先（提高拍照/环境，降低性价比）
- budget_first:     性价比优先（提高性价比/预算匹配，降低环境/拍照）
- time_saving:      省时间（提高低等待/近距离，降低环境/服务）
- group_compromise: 多人折中（提高预算匹配/饮食约束/稳定性/低等待）
"""
from __future__ import annotations

from typing import Optional


# ============================================================
# 合法决策风格枚举
# ============================================================

VALID_DECISION_STYLES = {
    "balanced",
    "safe",
    "taste_first",
    "photo_first",
    "budget_first",
    "time_saving",
    "group_compromise",
}

# 风格中文标签
STYLE_LABELS: dict[str, str] = {
    "balanced": "均衡",
    "safe": "稳妥少踩雷",
    "taste_first": "味道优先",
    "photo_first": "出片优先",
    "budget_first": "性价比优先",
    "time_saving": "省时间",
    "group_compromise": "多人折中",
}

# ============================================================
# 风格 → 权重调整映射
# ============================================================
# 每种风格定义一组权重 multiplier：
#   - 格式: { weight_key: multiplier }
#   - multiplier > 1.0 表示提高该维度权重
#   - multiplier < 1.0 表示降低该维度权重
#   - balanced 不出现在此映射中（即不调权）
#
# 调权幅度控制在 1.1~1.4（提权）和 0.5~0.8（降权）之间，
# 确保只是辅助调权而非决定性干预

STYLE_WEIGHT_ADJUSTMENTS: dict[str, dict[str, float]] = {
    "safe": {
        # 提高菜品稳定性
        "consistency_score": 1.4,
        # 提高低等待权重
        "waiting_risk": 1.3,
        # 提高食材评分（避免预制菜）
        "ingredient_score": 1.2,
        # 提高预制菜风险权重
        "prepared_food_risk": 1.3,
        # 降低网红溢价风险容忍
        "influencer_hype_risk": 1.3,
        # 降低近期趋势权重（不追新）
        "recent_trend": 0.7,
    },
    "taste_first": {
        # 提高口味评分
        "taste_score": 1.4,
        # 提高食材评分
        "ingredient_score": 1.3,
        # 提高稳定性（味道稳定）
        "consistency_score": 1.2,
        # 降低环境评分权重（味道优先不在乎环境）
        "environment_score": 0.7,
        # 降低拍照权重
        "photo_social_score": 0.6,
    },
    "photo_first": {
        # 提高拍照社交评分
        "photo_social_score": 1.5,
        # 提高环境评分
        "environment_score": 1.3,
        # 降低性价比权重
        "value_score": 0.7,
        # 降低预算匹配权重
        "budget_match": 0.8,
        # 降低口味权重（出片不一定好吃）
        "taste_score": 0.9,
    },
    "budget_first": {
        # 提高性价比评分
        "value_score": 1.5,
        # 提高预算匹配
        "budget_match": 1.4,
        # 降低环境权重
        "environment_score": 0.7,
        # 降低拍照权重
        "photo_social_score": 0.6,
        # 降低服务权重
        "service_score": 0.8,
    },
    "time_saving": {
        # 提高低等待权重
        "waiting_risk": 1.5,
        # 提高近距离权重
        "distance_minutes": 1.4,
        # 提高服务评分（上菜快）
        "service_score": 1.2,
        # 降低环境权重（省时间不挑环境）
        "environment_score": 0.6,
        # 降低拍照权重
        "photo_social_score": 0.6,
        # 降低网红溢价风险关注
        "influencer_hype_risk": 0.8,
    },
    "group_compromise": {
        # 提高预算匹配（多人预算敏感）
        "budget_match": 1.3,
        # 提高饮食约束匹配（多人需求多）
        "diet_constraint_match": 1.3,
        # 提高稳定性（众口难调要稳定）
        "consistency_score": 1.3,
        # 提高低等待（等太久多人抱怨）
        "waiting_risk": 1.2,
        # 提高性价比
        "value_score": 1.2,
        # 降低拍照（不必所有人都拍照）
        "photo_social_score": 0.8,
    },
}

# ============================================================
# 风格 → 人类可读调权说明
# ============================================================

STYLE_WEIGHT_DESCRIPTIONS: dict[str, list[str]] = {
    "safe": [
        "提高菜品稳定性",
        "提高低等待权重",
        "降低网红溢价风险",
    ],
    "taste_first": [
        "提高口味评分权重",
        "提高食材评分权重",
        "降低环境/拍照权重",
    ],
    "photo_first": [
        "提高拍照社交权重",
        "提高环境评分权重",
        "降低性价比/预算权重",
    ],
    "budget_first": [
        "提高性价比权重",
        "提高预算匹配权重",
        "降低环境/拍照权重",
    ],
    "time_saving": [
        "提高低等待权重",
        "提高近距离权重",
        "降低环境/拍照权重",
    ],
    "group_compromise": [
        "提高预算匹配权重",
        "提高饮食约束匹配权重",
        "提高稳定性权重",
        "降低拍照权重",
    ],
}

# ============================================================
# 自然语言关键词 → 决策风格推断
# ============================================================

STYLE_KEYWORDS: dict[str, list[str]] = {
    "safe": [
        "稳妥", "少踩雷", "不踩雷", "别踩坑", "安全", "不翻车",
        "保险", "求稳", "不能翻车", "不能踩雷",
    ],
    "taste_first": [
        "味道优先", "味道第一", "口味优先", "口味第一",
        "好吃最重要", "好吃就行", "味道最重要",
    ],
    "photo_first": [
        "出片优先", "出片第一", "拍照优先", "拍照第一",
        "打卡重要", "拍照最重要", "出片最重要",
    ],
    "budget_first": [
        "性价比优先", "性价比第一", "省钱优先", "省钱第一",
        "便宜最重要", "性价比最重要", "省钱最重要",
    ],
    "time_saving": [
        "省时间", "赶时间", "快点", "别等", "快速",
        "时间紧", "赶紧吃", "赶路", "来不及", "马上",
    ],
    "group_compromise": [
        "多人折中", "大家都能接受", "众口难调", "大家都满意",
        "多人一起", "折中", "人多有老有小",
    ],
}


# ============================================================
# 核心函数
# ============================================================

def validate_decision_style(style: Optional[str]) -> str:
    """
    校验并规范化 decisionStyle。

    Args:
        style: 用户请求中的 decisionStyle 值

    Returns:
        合法的 decisionStyle 字符串，不合法时回退到 "balanced"
    """
    if style is None or style == "":
        return "balanced"
    if style in VALID_DECISION_STYLES:
        return style
    return "balanced"


def infer_decision_style_from_input(user_input: str) -> Optional[str]:
    """
    从自然语言中推断决策风格。

    仅当用户有明确的风格表达时才推断，否则返回 None（使用默认 balanced）。
    此推断结果可被请求体中的显式 decisionStyle 字段覆盖。

    Args:
        user_input: 用户自然语言输入

    Returns:
        推断出的决策风格，或 None
    """
    if not user_input or not user_input.strip():
        return None

    input_lower = user_input.lower()

    # 逐风格匹配，返回匹配度最高的
    best_style = None
    best_hits = 0

    for style, keywords in STYLE_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in input_lower)
        if hits > best_hits:
            best_hits = hits
            best_style = style

    # 至少匹配1个关键词才返回
    return best_style if best_hits > 0 else None


def infer_decision_style_from_tags(selected_tags: list[dict]) -> Optional[str]:
    """
    从用户选择标签中推断决策风格。

    仅当标签中有明确的风格标签时才推断。

    Args:
        selected_tags: 标准化后的标签列表

    Returns:
        推断出的决策风格，或 None
    """
    if not selected_tags:
        return None

    # 检查是否有 style 组的标签
    # style 组标签的 value 格式为 style_xxx，映射到决策风格
    STYLE_TAG_MAP = {
        "style_safe": "safe",
        "style_taste_first": "taste_first",
        "style_photo_first": "photo_first",
        "style_budget_first": "budget_first",
        "style_time_saving": "time_saving",
        "style_group_compromise": "group_compromise",
    }
    for tag in selected_tags:
        if tag.get("group") == "style":
            value = tag.get("value", "")
            if value in STYLE_TAG_MAP:
                return STYLE_TAG_MAP[value]
            # 兼容：直接使用决策风格 value
            if value in VALID_DECISION_STYLES:
                return value

    return None


def apply_decision_style_to_weights(
    weights: dict[str, float],
    decision_style: str,
) -> dict[str, float]:
    """
    将决策风格应用到已有权重上。

    调权方式：对已有权重值乘以 multiplier
    - 仅调整 STYLE_WEIGHT_ADJUSTMENTS 中定义的维度
    - balanced 风格不做任何调整
    - 确保调整后权重 >= 0

    Args:
        weights: 当前权重字典
        decision_style: 决策风格

    Returns:
        调整后的权重字典
    """
    if decision_style == "balanced":
        return weights

    adjustments = STYLE_WEIGHT_ADJUSTMENTS.get(decision_style, {})
    if not adjustments:
        return weights

    adjusted = dict(weights)
    for weight_key, multiplier in adjustments.items():
        if weight_key in adjusted:
            adjusted[weight_key] = round(adjusted[weight_key] * multiplier, 3)

    # 确保所有权重 >= 0
    for k in adjusted:
        adjusted[k] = max(0.0, adjusted[k])

    return adjusted


def build_decision_style_applied(decision_style: str) -> dict:
    """
    构建 decisionStyleApplied 响应字段。

    Args:
        decision_style: 当前生效的决策风格

    Returns:
        decisionStyleApplied 结构体
    """
    label = STYLE_LABELS.get(decision_style, "均衡")
    weight_adjustments = STYLE_WEIGHT_DESCRIPTIONS.get(decision_style, [])

    return {
        "style": decision_style,
        "label": label,
        "weightAdjustments": weight_adjustments,
    }
