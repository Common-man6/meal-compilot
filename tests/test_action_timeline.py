# -*- coding: utf-8 -*-
"""
行动时间线测试模块 —— test_action_timeline.py

核心测试目标：
1. 能根据决策结果生成行动步骤
2. summary 不为空
3. steps 包含基本步骤
4. cta 不为空
5. 不输出具体时钟时间，只输出相对时间
6. 不声称真实排队预测
7. 不编造真实等待时间
8. 有 planB/decisionRoute 时包含切换备选步骤
9. 异常输入不崩溃
10. 完整 API 调用不破坏旧字段
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.action_timeline import generate_action_timeline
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


def _make_meal_intent(**overrides) -> dict:
    """构建测试用 mealIntent"""
    base = {
        "scene": "date",
        "budgetMax": 150,
        "partySize": 2,
        "cuisinePreference": [],
        "dietConstraints": [],
        "priorityAspects": ["environment", "taste"],
        "toleratedWeaknesses": [],
        "avoidRisks": [],
        "waitToleranceMinutes": None,
        "distanceToleranceMinutes": None,
        "photoNeed": "none",
        "riskTolerance": "medium",
        "needsPlanB": True,
        "needsDishAdvice": True,
        "wantsLocal": False,
        "conflictPoints": [],
        "distanceConcerned": False,
    }
    base.update(overrides)
    return base


def _make_top_recommendation(**overrides) -> dict:
    """构建测试用 topRecommendation"""
    base = {
        "restaurantId": "r01",
        "restaurantName": "测试首选",
        "recommendationReasons": ["环境好", "味道不错"],
        "riskWarnings": [],
        "recentTrendSummary": "稳定",
        "dishAdviceSummary": "推荐招牌菜",
        "intentMatchScore": 85,
        "oneLiner": "综合最优选",
        "restaurant": {
            "id": "r01",
            "name": "测试首选",
            "distanceMinutes": 15,
        },
    }
    base.update(overrides)
    return base


def _make_wait_advice(**overrides) -> dict:
    """构建测试用 waitWorthAdvice"""
    base = {
        "worthWaiting": True,
        "maxSuggestedWaitMinutes": 15,
        "reason": "值得等",
        "switchToPlanBIf": "超过15分钟",
    }
    base.update(overrides)
    return base


def _make_plan_b(**overrides) -> dict:
    """构建测试用 planB"""
    base = {
        "restaurant": {
            "id": "r02",
            "name": "测试备选",
            "cuisine": "创意菜",
            "avgPrice": 98,
            "distanceMinutes": 12,
        },
        "triggerConditions": ["等待超过15分钟"],
        "tradeOffSummary": "环境略逊但等位时间短",
        "constraintGuarantees": ["预算内"],
    }
    base.update(overrides)
    return base


def _make_decision_route() -> dict:
    """构建测试用 decisionRoute"""
    return {
        "primary": {
            "restaurantId": "r01",
            "restaurantName": "测试首选",
            "reason": "综合适配度最高",
        },
        "fallbacks": [
            {
                "level": "B",
                "restaurant": {"id": "r02", "name": "测试备选B", "cuisine": "创意菜",
                               "avgPrice": 98, "distanceMinutes": 12},
                "trigger": "等待超过15分钟",
                "tradeOff": "环境略逊",
                "bestFor": "适合等位短的情况",
            }
        ],
        "routeSummary": "首选→等位过长时切换B",
    }


def _make_decision_ranking(count: int = 5) -> list:
    """构建测试用 decisionRanking"""
    ranking = []
    for i in range(count):
        ranking.append({
            "restaurant": {
                "id": f"r{i+1:02d}",
                "name": f"餐厅r{i+1:02d}",
                "distanceMinutes": 10 + i * 5,
            },
            "rank": i + 1,
        })
    return ranking


# ============================================================
# 测试 1: 基本结构
# ============================================================

def test_basic_structure():
    """生成的 actionTimeline 包含必要字段"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    assert "summary" in result, "缺少 summary"
    assert "steps" in result, "缺少 steps"
    assert "cta" in result, "缺少 cta"
    assert "dataNote" in result, "缺少 dataNote"


def test_steps_not_empty():
    """steps 不为空"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    assert len(result["steps"]) > 0, "steps 不应为空"


def test_summary_not_empty():
    """summary 不为空"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    assert result["summary"], "summary 不应为空"


def test_cta_not_empty():
    """cta 不为空"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    assert result["cta"], "cta 不应为空"


# ============================================================
# 测试 2: 步骤字段完整
# ============================================================

def test_step_has_required_fields():
    """每个 step 包含必要字段"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    for step in result["steps"]:
        assert "label" in step, f"step 缺少 label: {step}"
        assert "timeOffsetMinutes" in step, f"step 缺少 timeOffsetMinutes: {step}"
        assert "action" in step, f"step 缺少 action: {step}"
        assert "target" in step, f"step 缺少 target: {step}"


def test_step_labels():
    """步骤包含基本标签"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    labels = [s["label"] for s in result["steps"]]
    assert "现在出发" in labels, "应有'现在出发'步骤"
    assert "预计到店" in labels, "应有'预计到店'步骤"


# ============================================================
# 测试 3: 只输出相对时间
# ============================================================

def test_time_offset_is_relative():
    """timeOffsetMinutes 是相对时间（非时钟时间）"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    for step in result["steps"]:
        # timeOffsetMinutes 应为整数
        assert isinstance(step["timeOffsetMinutes"], int), \
            f"timeOffsetMinutes 应为整数: {step['timeOffsetMinutes']}"
        # 不应出现 HH:MM 格式的时钟时间
        assert ":" not in str(step["timeOffsetMinutes"]) or step["timeOffsetMinutes"] < 24, \
            "不应出现时钟时间格式"


def test_action_text_no_clock_time():
    """action 文本中不出现具体时钟时间"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    import re
    clock_pattern = re.compile(r'\d{1,2}[:：]\d{2}')
    for step in result["steps"]:
        assert not clock_pattern.search(step["action"]), \
            f"action 中不应出现时钟时间：{step['action']}"


# ============================================================
# 测试 4: 不声称真实排队预测
# ============================================================

def test_no_real_queue_claim():
    """不声称真实排队预测"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    # dataNote 应说明不代表真实排队时间
    assert "不代表真实排队时间" in result["dataNote"] or "不代表" in result["dataNote"], \
        "dataNote 应说明不代表真实排队时间"


def test_no_specific_wait_time_claim():
    """不声称确切的排队时间"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    for step in result["steps"]:
        # 不应出现"预计排队XX分钟"之类的确定性描述
        assert "预计排队" not in step["action"], \
            f"不应声称确切排队时间：{step['action']}"


# ============================================================
# 测试 5: 等位建议影响步骤
# ============================================================

def test_wait_advice_adds_wait_limit_step():
    """有等位建议时包含等待上限步骤"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
        _make_wait_advice(maxSuggestedWaitMinutes=15),
    )
    labels = [s["label"] for s in result["steps"]]
    assert "等待上限" in labels, "有等位建议时应有等待上限步骤"


def test_no_wait_advice_no_wait_limit():
    """无等位建议时可能没有等待上限步骤"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(avoidRisks=[]),
    )
    # 无等位建议时，等待上限步骤可能不存在或内容不同
    # 至少不应崩溃
    assert "steps" in result


# ============================================================
# 测试 6: 不想排队时步骤更果断
# ============================================================

def test_no_queue_more_decisive():
    """不想排队时到店确认步骤更果断"""
    result_no_queue = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(avoidRisks=["long_queue"], waitToleranceMinutes=10),
        _make_wait_advice(maxSuggestedWaitMinutes=10),
        _make_plan_b(),
    )
    # 找到"到店确认"步骤
    queue_check_steps = [s for s in result_no_queue["steps"] if s["label"] == "到店确认"]
    if queue_check_steps:
        action = queue_check_steps[0]["action"]
        # 不想排队时，action 应更果断
        assert "超限" in action or "直接" in action or "切换" in action, \
            f"不想排队时到店确认应更果断：{action}"


# ============================================================
# 测试 7: 有备选时包含切换步骤
# ============================================================

def test_plan_b_adds_switch_step():
    """有 planB 时包含切换备选步骤"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(avoidRisks=["long_queue"]),
        _make_wait_advice(maxSuggestedWaitMinutes=15),
        _make_plan_b(),
    )
    labels = [s["label"] for s in result["steps"]]
    assert "切换备选" in labels, "有 planB 时应有切换备选步骤"


def test_decision_route_adds_switch_step():
    """有 decisionRoute 时包含切换备选步骤"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(avoidRisks=["long_queue"]),
        _make_wait_advice(maxSuggestedWaitMinutes=15),
        _make_plan_b(),
        _make_decision_route(),
    )
    labels = [s["label"] for s in result["steps"]]
    assert "切换备选" in labels, "有 decisionRoute 时应有切换备选步骤"


def test_switch_step_target_is_fallback():
    """切换备选步骤的 target 是备选餐厅名称"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(avoidRisks=["long_queue"]),
        _make_wait_advice(maxSuggestedWaitMinutes=15),
        _make_plan_b(),
    )
    switch_steps = [s for s in result["steps"] if s["label"] == "切换备选"]
    if switch_steps:
        assert switch_steps[0]["target"], "切换备选步骤应有 target"


# ============================================================
# 测试 8: 出发步骤包含首选名称
# ============================================================

def test_departure_step_contains_primary_name():
    """出发步骤包含首选餐厅名称"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    departure_steps = [s for s in result["steps"] if s["label"] == "现在出发"]
    assert len(departure_steps) > 0, "应有出发步骤"
    assert "测试首选" in departure_steps[0]["action"], \
        f"出发步骤应包含首选名称：{departure_steps[0]['action']}"


# ============================================================
# 测试 9: 到店步骤包含距离信息
# ============================================================

def test_arrival_step_contains_distance():
    """到店步骤包含距离信息"""
    result = generate_action_timeline(
        _make_top_recommendation(restaurant={"id": "r01", "name": "测试首选", "distanceMinutes": 15}),
        _make_meal_intent(),
    )
    arrival_steps = [s for s in result["steps"] if s["label"] == "预计到店"]
    if arrival_steps:
        assert "15" in arrival_steps[0]["action"], \
            f"到店步骤应包含距离信息：{arrival_steps[0]['action']}"


# ============================================================
# 测试 10: 异常输入不崩溃
# ============================================================

def test_empty_top_recommendation():
    """空 topRecommendation 不崩溃"""
    result = generate_action_timeline(
        {},
        _make_meal_intent(),
    )
    assert "summary" in result
    assert "steps" in result


def test_empty_meal_intent():
    """空 mealIntent 不崩溃"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        {},
    )
    assert "summary" in result


def test_all_none():
    """所有可选参数为 None 不崩溃"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
        None, None, None, None,
    )
    assert "summary" in result
    assert "steps" in result


def test_all_empty():
    """所有输入为空不崩溃"""
    result = generate_action_timeline({}, {})
    assert "summary" in result


# ============================================================
# 测试 11: 完整 API 调用
# ============================================================

def test_decide_with_action_timeline():
    """完整 API 调用生成 actionTimeline"""
    result = _run_decide("约会，不想排队，环境安静点，味道不能翻车")
    assert "actionTimeline" in result, "响应缺少 actionTimeline"
    at = result["actionTimeline"]
    assert "summary" in at
    assert "steps" in at
    assert "cta" in at


def test_decide_frozen_fields_unchanged():
    """新增 actionTimeline 后旧冻结字段仍然存在"""
    result = _run_decide("约会，不想排队，环境安静点")

    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmUsed",
        "aiMode", "llmUsedFor", "llmWarnings", "agentTrace", "dataDisclaimer",
        "llmExplanation", "downgradeSuggestions", "timing",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards", "decisionStyleApplied", "groupCompromise",
        "decisionRoute", "groupFairnessLedger",
    ]

    missing = [f for f in frozen_fields if f not in result]
    assert not missing, f"缺少冻结字段: {missing}"


# ============================================================
# 测试 12: summary 格式
# ============================================================

def test_summary_contains_arrow():
    """summary 使用箭头连接步骤"""
    result = generate_action_timeline(
        _make_top_recommendation(restaurant={"id": "r01", "name": "测试首选", "distanceMinutes": 15}),
        _make_meal_intent(),
        _make_wait_advice(maxSuggestedWaitMinutes=10),
        _make_plan_b(),
    )
    # summary 应使用 → 连接
    assert "→" in result["summary"] or "去" in result["summary"], \
        f"summary 应使用箭头或动作连接：{result['summary']}"


# ============================================================
# 测试 13: CTA 包含行动号召
# ============================================================

def test_cta_is_actionable():
    """cta 包含可操作的建议"""
    result = generate_action_timeline(
        _make_top_recommendation(),
        _make_meal_intent(),
    )
    # cta 应包含具体行动建议
    assert len(result["cta"]) > 5, "cta 应有具体内容"
    # cta 不应为纯空泛文案
    assert result["cta"] != "建议您自行决定", "cta 不应为纯空泛文案"


# ============================================================
# 测试 14: 从 decisionRanking 获取距离
# ============================================================

def test_distance_from_decision_ranking():
    """topRecommendation 无 restaurant 对象时从 decisionRanking 获取距离"""
    top_rec = _make_top_recommendation()
    # 移除 restaurant 对象
    top_rec.pop("restaurant", None)
    result = generate_action_timeline(
        top_rec,
        _make_meal_intent(),
        None, None, None,
        _make_decision_ranking(),
    )
    # 应正常生成，不崩溃
    assert "steps" in result
    # 应有到店步骤
    arrival_steps = [s for s in result["steps"] if s["label"] == "预计到店"]
    assert len(arrival_steps) > 0, "应有到店步骤"


def test_default_distance_when_no_info():
    """无距离信息时使用默认值"""
    result = generate_action_timeline(
        {"restaurantId": "unknown", "restaurantName": "未知餐厅"},
        _make_meal_intent(),
    )
    # 应正常生成
    assert "steps" in result
    # 应有到店步骤
    arrival_steps = [s for s in result["steps"] if s["label"] == "预计到店"]
    assert len(arrival_steps) > 0


def test_wait_and_switch_offsets_include_distance():
    result = generate_action_timeline(
        _make_top_recommendation(restaurant={"id": "r01", "name": "primary", "distanceMinutes": 20}),
        _make_meal_intent(avoidRisks=["long_queue"], waitToleranceMinutes=10),
        _make_wait_advice(maxSuggestedWaitMinutes=15),
        _make_plan_b(),
    )

    wait_steps = [s for s in result["steps"] if s["label"] == "等待上限"]
    switch_steps = [s for s in result["steps"] if s["label"] == "切换备选"]

    assert wait_steps
    assert switch_steps
    assert wait_steps[0]["timeOffsetMinutes"] == 35
    assert switch_steps[0]["timeOffsetMinutes"] == 40
