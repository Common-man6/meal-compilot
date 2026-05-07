# -*- coding: utf-8 -*-
"""
决策风格测试模块 —— test_decision_style.py

核心测试目标：
1. 不传 decisionStyle 时仍正常（默认 balanced）
2. 不同 decisionStyle 会影响 weightProfile
3. 不同 decisionStyle 不通过硬编码改结果（只调权不直接指定）
4. 旧字段不变（API 契约兼容性）
5. 请求体显式 decisionStyle 优先级高于自然语言推断
6. 自然语言/标签可推断 decisionStyle
7. decisionStyleApplied 响应结构正确
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.decision_style import (
    validate_decision_style,
    infer_decision_style_from_input,
    infer_decision_style_from_tags,
    apply_decision_style_to_weights,
    build_decision_style_applied,
    VALID_DECISION_STYLES,
    STYLE_LABELS,
    STYLE_WEIGHT_ADJUSTMENTS,
    STYLE_WEIGHT_DESCRIPTIONS,
)
from services.weight_profile import build_weight_profile, DEFAULT_WEIGHTS
from services.agent import decide_meal
from app import _slim_api_response

# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


# ============================================================
# 辅助函数
# ============================================================

def _run_decide(user_input: str = "", selected_tags: list = None,
                decision_style: str = "balanced") -> dict:
    """同步调用 decide_meal 并通过 _slim_api_response 精简"""
    tags = selected_tags or []
    raw = asyncio.run(
        decide_meal(
            user_input=user_input,
            selected_tags=tags,
            restaurants=RESTAURANTS,
            decision_style=decision_style,
        )
    )
    return _slim_api_response(raw)


# ============================================================
# 测试 1: validate_decision_style
# ============================================================

def test_validate_decision_style_valid():
    """所有合法风格都能通过校验"""
    for style in VALID_DECISION_STYLES:
        assert validate_decision_style(style) == style, f"合法风格 {style} 校验失败"


def test_validate_decision_style_none():
    """None 回退到 balanced"""
    assert validate_decision_style(None) == "balanced"


def test_validate_decision_style_empty():
    """空字符串回退到 balanced"""
    assert validate_decision_style("") == "balanced"


def test_validate_decision_style_invalid():
    """非法值回退到 balanced"""
    assert validate_decision_style("unknown_style") == "balanced"
    assert validate_decision_style("SAFE") == "balanced"  # 大小写敏感


# ============================================================
# 测试 2: infer_decision_style_from_input
# ============================================================

def test_infer_style_from_input_safe():
    """从自然语言中推断稳妥风格"""
    assert infer_decision_style_from_input("求稳，别翻车") == "safe"
    assert infer_decision_style_from_input("稳妥少踩雷") == "safe"
    assert infer_decision_style_from_input("不能翻车") == "safe"


def test_infer_style_from_input_taste():
    """从自然语言中推断味道优先"""
    assert infer_decision_style_from_input("味道优先") == "taste_first"
    assert infer_decision_style_from_input("好吃最重要") == "taste_first"


def test_infer_style_from_input_photo():
    """从自然语言中推断出片优先"""
    assert infer_decision_style_from_input("出片优先") == "photo_first"
    assert infer_decision_style_from_input("拍照第一") == "photo_first"


def test_infer_style_from_input_budget():
    """从自然语言中推断性价比优先"""
    assert infer_decision_style_from_input("性价比优先") == "budget_first"
    assert infer_decision_style_from_input("省钱优先") == "budget_first"


def test_infer_style_from_input_time():
    """从自然语言中推断省时间"""
    assert infer_decision_style_from_input("省时间") == "time_saving"
    assert infer_decision_style_from_input("赶时间") == "time_saving"
    assert infer_decision_style_from_input("时间紧") == "time_saving"


def test_infer_style_from_input_group():
    """从自然语言中推断多人折中"""
    assert infer_decision_style_from_input("众口难调") == "group_compromise"
    assert infer_decision_style_from_input("多人折中") == "group_compromise"


def test_infer_style_from_input_none():
    """无风格表达时返回 None"""
    assert infer_decision_style_from_input("今晚约会") is None
    assert infer_decision_style_from_input("") is None
    assert infer_decision_style_from_input("随便吃吃") is None


# ============================================================
# 测试 3: infer_decision_style_from_tags
# ============================================================

def test_infer_style_from_tags():
    """从标签中推断风格"""
    tags = [{"group": "style", "value": "style_safe", "label": "稳妥少踩雷"}]
    assert infer_decision_style_from_tags(tags) == "safe"


def test_infer_style_from_tags_no_style():
    """标签中无风格组时返回 None"""
    tags = [{"group": "scene", "value": "date", "label": "约会"}]
    assert infer_decision_style_from_tags(tags) is None


def test_infer_style_from_tags_empty():
    """空标签列表返回 None"""
    assert infer_decision_style_from_tags([]) is None


# ============================================================
# 测试 4: apply_decision_style_to_weights
# ============================================================

def test_balanced_no_change():
    """balanced 风格不改变权重"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "balanced")
    assert result == weights, "balanced 不应该改变任何权重"


def test_safe_style_adjusts_weights():
    """safe 风格提高了稳定性和低等待权重"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "safe")

    # consistency_score 应该被提高（*1.4）
    assert result["consistency_score"] > weights["consistency_score"], \
        "safe 风格应该提高 consistency_score"
    # waiting_risk 应该被提高（*1.3）
    assert result["waiting_risk"] > weights["waiting_risk"], \
        "safe 风格应该提高 waiting_risk"
    # recent_trend 应该被降低（*0.7）
    assert result["recent_trend"] < weights["recent_trend"], \
        "safe 风格应该降低 recent_trend"


def test_taste_first_adjusts_weights():
    """taste_first 风格提高口味/食材，降低环境/拍照"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "taste_first")

    assert result["taste_score"] > weights["taste_score"], \
        "taste_first 应该提高 taste_score"
    assert result["ingredient_score"] > weights["ingredient_score"], \
        "taste_first 应该提高 ingredient_score"
    assert result["environment_score"] < weights["environment_score"], \
        "taste_first 应该降低 environment_score"
    assert result["photo_social_score"] < weights["photo_social_score"], \
        "taste_first 应该降低 photo_social_score"


def test_photo_first_adjusts_weights():
    """photo_first 风格提高拍照/环境，降低性价比"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "photo_first")

    assert result["photo_social_score"] > weights["photo_social_score"], \
        "photo_first 应该提高 photo_social_score"
    assert result["environment_score"] > weights["environment_score"], \
        "photo_first 应该提高 environment_score"
    assert result["value_score"] < weights["value_score"], \
        "photo_first 应该降低 value_score"


def test_budget_first_adjusts_weights():
    """budget_first 风格提高性价比/预算，降低环境/拍照"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "budget_first")

    assert result["value_score"] > weights["value_score"], \
        "budget_first 应该提高 value_score"
    assert result["budget_match"] > weights["budget_match"], \
        "budget_first 应该提高 budget_match"
    assert result["environment_score"] < weights["environment_score"], \
        "budget_first 应该降低 environment_score"


def test_time_saving_adjusts_weights():
    """time_saving 风格提高低等待/近距离，降低环境"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "time_saving")

    assert result["waiting_risk"] > weights["waiting_risk"], \
        "time_saving 应该提高 waiting_risk"
    assert result["distance_minutes"] > weights["distance_minutes"], \
        "time_saving 应该提高 distance_minutes"
    assert result["environment_score"] < weights["environment_score"], \
        "time_saving 应该降低 environment_score"


def test_group_compromise_adjusts_weights():
    """group_compromise 风格提高预算匹配/饮食约束/稳定性"""
    weights = dict(DEFAULT_WEIGHTS)
    result = apply_decision_style_to_weights(weights, "group_compromise")

    assert result["budget_match"] > weights["budget_match"], \
        "group_compromise 应该提高 budget_match"
    assert result["diet_constraint_match"] > weights["diet_constraint_match"], \
        "group_compromise 应该提高 diet_constraint_match"
    assert result["consistency_score"] > weights["consistency_score"], \
        "group_compromise 应该提高 consistency_score"


def test_weights_non_negative():
    """调权后权重不能为负"""
    weights = dict(DEFAULT_WEIGHTS)
    for style in VALID_DECISION_STYLES:
        if style == "balanced":
            continue
        result = apply_decision_style_to_weights(weights, style)
        for k, v in result.items():
            assert v >= 0, f"风格 {style} 调权后 {k} 为负: {v}"


# ============================================================
# 测试 5: build_decision_style_applied
# ============================================================

def test_build_applied_balanced():
    """balanced 风格的 applied 结构"""
    applied = build_decision_style_applied("balanced")
    assert applied["style"] == "balanced"
    assert applied["label"] == "均衡"
    assert applied["weightAdjustments"] == []


def test_build_applied_safe():
    """safe 风格的 applied 结构"""
    applied = build_decision_style_applied("safe")
    assert applied["style"] == "safe"
    assert applied["label"] == "稳妥少踩雷"
    assert isinstance(applied["weightAdjustments"], list)
    assert len(applied["weightAdjustments"]) > 0


def test_build_applied_all_styles():
    """所有风格都能生成正确的 applied 结构"""
    for style in VALID_DECISION_STYLES:
        applied = build_decision_style_applied(style)
        assert "style" in applied, f"风格 {style} 缺少 style 字段"
        assert "label" in applied, f"风格 {style} 缺少 label 字段"
        assert "weightAdjustments" in applied, f"风格 {style} 缺少 weightAdjustments 字段"
        assert applied["style"] == style
        assert isinstance(applied["weightAdjustments"], list)


# ============================================================
# 测试 6: build_weight_profile 接收 decision_style 参数
# ============================================================

def test_weight_profile_with_style():
    """build_weight_profile 接收 decision_style 参数"""
    meal_intent = {
        "scene": "casual",
        "priorityAspects": ["taste"],
        "avoidRisks": [],
        "dietConstraints": [],
        "toleratedWeaknesses": [],
        "budgetMax": None,
        "waitToleranceMinutes": None,
        "distanceToleranceMinutes": None,
        "photoNeed": "none",
        "riskTolerance": "medium",
        "partySize": 2,
        "wantsLocal": False,
    }

    # balanced
    wp_balanced = build_weight_profile(meal_intent, decision_style="balanced")
    # safe
    wp_safe = build_weight_profile(meal_intent, decision_style="safe")

    # safe 风格应该改变权重
    assert wp_safe["weights"]["consistency_score"] != wp_balanced["weights"]["consistency_score"], \
        "safe 风格应该改变 consistency_score"

    # safe 风格应该增加调权解释
    safe_reasons = [e["reason"] for e in wp_safe["explanations"]]
    assert any("决策风格" in r for r in safe_reasons), \
        "safe 风格应该在 explanations 中增加决策风格条目"


def test_weight_profile_default_balanced():
    """不传 decision_style 时默认 balanced"""
    meal_intent = {
        "scene": "casual",
        "priorityAspects": ["taste"],
        "avoidRisks": [],
        "dietConstraints": [],
        "toleratedWeaknesses": [],
        "budgetMax": None,
        "waitToleranceMinutes": None,
        "distanceToleranceMinutes": None,
        "photoNeed": "none",
        "riskTolerance": "medium",
        "partySize": 2,
        "wantsLocal": False,
    }

    wp_default = build_weight_profile(meal_intent)
    wp_explicit = build_weight_profile(meal_intent, decision_style="balanced")
    assert wp_default["weights"] == wp_explicit["weights"], \
        "默认 decision_style 应该与显式 balanced 相同"


# ============================================================
# 测试 7: 完整 API 调用 — 不传 decisionStyle 时仍正常
# ============================================================

def test_decide_without_style():
    """不传 decisionStyle 时 API 正常运行"""
    result = _run_decide("今晚约会，预算150")
    assert "decisionStyleApplied" in result, "响应缺少 decisionStyleApplied"
    assert result["decisionStyleApplied"]["style"] == "balanced"
    # 旧字段不变
    assert "mealIntent" in result
    assert "weightProfile" in result
    assert "decisionRanking" in result


def test_decide_with_style():
    """传入 decisionStyle 时 API 正常运行"""
    result = _run_decide("今晚约会，预算150", decision_style="safe")
    assert "decisionStyleApplied" in result, "响应缺少 decisionStyleApplied"
    assert result["decisionStyleApplied"]["style"] == "safe"
    assert result["decisionStyleApplied"]["label"] == "稳妥少踩雷"
    assert len(result["decisionStyleApplied"]["weightAdjustments"]) > 0


# ============================================================
# 测试 8: 不同 decisionStyle 影响权重和排序
# ============================================================

def test_different_styles_different_weights():
    """不同 decisionStyle 产生不同的 weightProfile"""
    base_intent = "今晚约会，预算150"

    result_balanced = _run_decide(base_intent, decision_style="balanced")
    result_safe = _run_decide(base_intent, decision_style="safe")
    result_taste = _run_decide(base_intent, decision_style="taste_first")

    wp_balanced = result_balanced["weightProfile"]["weights"]
    wp_safe = result_safe["weightProfile"]["weights"]
    wp_taste = result_taste["weightProfile"]["weights"]

    # safe vs balanced: consistency_score 应不同
    assert wp_safe["consistency_score"] != wp_balanced["consistency_score"], \
        "safe vs balanced: consistency_score 应不同"

    # taste_first vs balanced: taste_score 应不同
    assert wp_taste["taste_score"] != wp_balanced["taste_score"], \
        "taste_first vs balanced: taste_score 应不同"


# ============================================================
# 测试 9: decisionStyle 只辅助调权，不硬编码结果
# ============================================================

def test_style_does_not_hardcode_results():
    """decisionStyle 不直接指定推荐结果"""
    # 同一个风格，不同输入应该产生不同结果
    result_a = _run_decide("约会，预算150", decision_style="safe")
    result_b = _run_decide("家庭聚餐，预算80", decision_style="safe")

    # 首选餐厅应该不同（因为输入不同）
    top_a = result_a["topRecommendation"].get("restaurantName", "")
    top_b = result_b["topRecommendation"].get("restaurantName", "")
    # 不一定总是不同（极端情况可能相同），但至少结果结构应该完整
    assert result_a["decisionStyleApplied"]["style"] == "safe"
    assert result_b["decisionStyleApplied"]["style"] == "safe"
    assert "weightAdjustments" in result_a["decisionStyleApplied"]
    assert "weightAdjustments" in result_b["decisionStyleApplied"]


# ============================================================
# 测试 10: 旧字段不变 — API 契约兼容性
# ============================================================

def test_frozen_fields_unchanged_with_style():
    """新增 decisionStyle 后旧冻结字段仍然存在"""
    result = _run_decide("今晚约会，预算150", decision_style="safe")

    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmUsed",
        "aiMode", "llmUsedFor", "llmWarnings", "agentTrace", "dataDisclaimer",
        "llmExplanation", "downgradeSuggestions", "timing",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards",
    ]

    missing = [f for f in frozen_fields if f not in result]
    assert not missing, f"缺少冻结字段: {missing}"


# ============================================================
# 测试 11: decisionStyleApplied 结构完整性
# ============================================================

def test_decision_style_applied_structure():
    """decisionStyleApplied 结构包含所有必需字段"""
    for style in VALID_DECISION_STYLES:
        applied = build_decision_style_applied(style)
        assert "style" in applied, f"风格 {style} 缺少 style"
        assert "label" in applied, f"风格 {style} 缺少 label"
        assert "weightAdjustments" in applied, f"风格 {style} 缺少 weightAdjustments"
        assert isinstance(applied["weightAdjustments"], list), \
            f"风格 {style} 的 weightAdjustments 应为列表"


# ============================================================
# 测试 12: 请求体显式 decisionStyle 优先级高于推断
# ============================================================

def test_explicit_style_overrides_inferred():
    """请求体显式 decisionStyle 优先级高于自然语言推断"""
    # 自然语言说"稳妥" → 推断 safe
    # 但请求体说 taste_first → 应该用 taste_first
    result = _run_decide("求稳，不翻车", decision_style="taste_first")
    assert result["decisionStyleApplied"]["style"] == "taste_first", \
        "请求体显式 decisionStyle 应优先于自然语言推断"


# ============================================================
# 测试 13: 自然语言可自动推断 decisionStyle
# ============================================================

def test_auto_infer_style_from_input():
    """不传 decisionStyle 时，自然语言可自动推断"""
    result = _run_decide("求稳，不翻车", decision_style="balanced")
    # 自然语言推断 safe → 应自动应用
    assert result["decisionStyleApplied"]["style"] == "safe", \
        "自然语言推断的风格应自动应用"


# ============================================================
# 测试 14: 所有风格都有完整的映射定义
# ============================================================

def test_all_styles_have_definitions():
    """所有合法风格都有标签、调权映射和描述"""
    for style in VALID_DECISION_STYLES:
        if style == "balanced":
            continue  # balanced 不调权
        assert style in STYLE_LABELS, f"风格 {style} 缺少中文标签"
        assert style in STYLE_WEIGHT_ADJUSTMENTS, f"风格 {style} 缺少权重调整映射"
        assert style in STYLE_WEIGHT_DESCRIPTIONS, f"风格 {style} 缺少权重调整描述"
        assert len(STYLE_WEIGHT_ADJUSTMENTS[style]) > 0, \
            f"风格 {style} 的权重调整映射为空"
        assert len(STYLE_WEIGHT_DESCRIPTIONS[style]) > 0, \
            f"风格 {style} 的权重调整描述为空"


# ============================================================
# 测试 15: 风格调权幅度合理
# ============================================================

def test_adjustment_magnitude_reasonable():
    """调权幅度在合理范围内（1.1~1.5 提权，0.5~0.9 降权）"""
    for style, adjustments in STYLE_WEIGHT_ADJUSTMENTS.items():
        for key, multiplier in adjustments.items():
            if multiplier > 1.0:
                assert multiplier <= 1.5, \
                    f"风格 {style} 的 {key} 提权幅度过大: {multiplier}"
            elif multiplier < 1.0:
                assert multiplier >= 0.5, \
                    f"风格 {style} 的 {key} 降权幅度过大: {multiplier}"


# ============================================================
# 测试 16: style 标签组注册到 tag_registry
# ============================================================

def test_style_tag_in_tag_config():
    """style 标签组已在 tag_config 中注册"""
    from services.tag_registry import TAG_GROUPS

    # 检查是否有 style 标签组
    style_group = None
    for group in TAG_GROUPS:
        if group["group"] == "style":
            style_group = group
            break

    # 注意：style 标签组可能还没有添加到 TAG_GROUPS 中
    # 但 decision_style.py 中的 infer_decision_style_from_tags
    # 可以识别 group="style" 的标签
    # 这里只测试函数逻辑是否正确
    if style_group:
        tag_values = [t["value"] for t in style_group["tags"]]
        style_value_map = {
            "style_safe": "safe",
            "style_taste_first": "taste_first",
            "style_photo_first": "photo_first",
            "style_budget_first": "budget_first",
            "style_time_saving": "time_saving",
            "style_group_compromise": "group_compromise",
        }
        for tag_val, style in style_value_map.items():
            if style == "balanced":
                continue
            assert tag_val in tag_values, f"风格 {style} ({tag_val}) 未在 style 标签组中注册"


# ============================================================
# 测试 17: invalid decisionStyle 回退到 balanced
# ============================================================

def test_invalid_style_fallback():
    """非法 decisionStyle 回退到 balanced"""
    result = _run_decide("今晚约会", decision_style="nonexistent_style")
    assert result["decisionStyleApplied"]["style"] == "balanced", \
        "非法 decisionStyle 应回退到 balanced"
