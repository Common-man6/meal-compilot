# -*- coding: utf-8 -*-
"""
备选路线测试模块 —— test_decision_route.py

核心测试目标：
1. 能根据已有决策结果生成 A/B/C 路线
2. primary 来自 finalDecision 或 topRecommendation
3. B 优先复用 planB
4. C 从 decisionRanking 中选择且不与 A/B 重复
5. 无 planB 时 fallbacks 可能只有 C 或为空
6. 不按餐厅 name/id 硬编码
7. 异常输入不崩溃，返回空路线
8. 完整 API 调用不破坏旧字段
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.decision_route import generate_decision_route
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
        "avoidRisks": ["long_queue"],
        "waitToleranceMinutes": 15,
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


def _make_final_decision(**overrides) -> dict:
    """构建测试用 finalDecision"""
    base = {
        "pick": {
            "restaurantId": "r01",
            "restaurantName": "测试首选",
        },
        "decision": "直接选这家",
        "whyThisOne": ["环境好", "味道不错"],
        "tradeOffs": ["价格稍贵"],
        "whenToSwitchToPlanB": ["等待超过15分钟"],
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
            "waitingRisk": "low",
        },
        "triggerConditions": ["等待超过15分钟"],
        "tradeOffSummary": "环境略逊但等位时间短",
        "constraintGuarantees": ["预算内"],
    }
    base.update(overrides)
    return base


def _make_decision_ranking(count: int = 5, start_id: int = 1) -> list:
    """构建测试用 decisionRanking"""
    ranking = []
    for i in range(count):
        rid = f"r{start_id + i:02d}"
        ranking.append({
            "restaurant": {
                "id": rid,
                "name": f"餐厅{rid}",
                "cuisine": "中餐",
                "avgPrice": 80 + i * 10,
                "distanceMinutes": 10 + i * 5,
                "waitingRisk": "low" if i % 2 == 0 else "medium",
                "fakeReviewRisk": "none",
                "influencerHypeRisk": "none",
                "preparedFoodRisk": "none",
            },
            "rank": i + 1,
            "score": 4.5 - i * 0.2,
            "scoreBreakdown": {},
            "scoreResult": {
                "hardConstraintWarnings": [],
            },
            "boostReasons": [],
            "penaltyReasons": [],
        })
    return ranking


# ============================================================
# 测试 1: 基本结构
# ============================================================

def test_basic_structure():
    """生成的 decisionRoute 包含必要字段"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    assert "primary" in result, "缺少 primary"
    assert "fallbacks" in result, "缺少 fallbacks"
    assert "routeSummary" in result, "缺少 routeSummary"
    assert "dataNote" in result, "缺少 dataNote"


def test_primary_has_required_fields():
    """primary 包含必要字段"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    primary = result["primary"]
    assert "restaurantId" in primary
    assert "restaurantName" in primary
    assert "reason" in primary


def test_fallback_has_required_fields():
    """fallback 包含必要字段"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    if result["fallbacks"]:
        fallback = result["fallbacks"][0]
        assert "level" in fallback
        assert "restaurant" in fallback
        assert "trigger" in fallback
        assert "tradeOff" in fallback
        assert "bestFor" in fallback


# ============================================================
# 测试 2: primary 来自 finalDecision
# ============================================================

def test_primary_from_final_decision():
    """primary 优先来自 finalDecision.pick"""
    fd = _make_final_decision()
    result = generate_decision_route(
        fd, _make_top_recommendation(), _make_plan_b(),
        _make_decision_ranking(), _make_meal_intent(),
    )
    assert result["primary"]["restaurantId"] == "r01"
    assert result["primary"]["restaurantName"] == "测试首选"


def test_primary_fallback_to_top_recommendation():
    """finalDecision 为空时从 topRecommendation 获取"""
    result = generate_decision_route(
        {}, _make_top_recommendation(), _make_plan_b(),
        _make_decision_ranking(), _make_meal_intent(),
    )
    assert result["primary"]["restaurantId"] == "r01"


def test_primary_reason_from_whyThisOne():
    """primary.reason 优先来自 finalDecision.pick.whyThisOne"""
    fd = _make_final_decision()
    fd["pick"]["whyThisOne"] = ["环境特别适合约会"]
    result = generate_decision_route(
        fd, _make_top_recommendation(), _make_plan_b(),
        _make_decision_ranking(), _make_meal_intent(),
    )
    assert "环境特别适合约会" in result["primary"]["reason"]


def test_primary_reason_from_recommendation_reasons():
    """无 whyThisOne 时从 recommendationReasons 获取"""
    fd = _make_final_decision()
    fd["pick"]["whyThisOne"] = []
    result = generate_decision_route(
        fd, _make_top_recommendation(), _make_plan_b(),
        _make_decision_ranking(), _make_meal_intent(),
    )
    # 应该从 recommendationReasons 中获取
    assert result["primary"]["reason"], "reason 不应为空"


# ============================================================
# 测试 3: B 优先复用 planB
# ============================================================

def test_fallback_b_uses_plan_b():
    """B 优先复用已有 planB"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    b_fallbacks = [f for f in result["fallbacks"] if f["level"] == "B"]
    assert len(b_fallbacks) > 0, "应有 B 路线"
    assert b_fallbacks[0]["restaurant"]["id"] == "r02"


def test_fallback_b_trigger_not_empty():
    """B 的 trigger 不为空"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    b_fallbacks = [f for f in result["fallbacks"] if f["level"] == "B"]
    if b_fallbacks:
        assert b_fallbacks[0]["trigger"], "B 的 trigger 不应为空"


def test_fallback_b_tradeoff_not_empty():
    """B 的 tradeOff 不为空"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    b_fallbacks = [f for f in result["fallbacks"] if f["level"] == "B"]
    if b_fallbacks:
        assert b_fallbacks[0]["tradeOff"], "B 的 tradeOff 不应为空"


def test_no_plan_b_means_no_b_fallback():
    """无 planB 时不生成 B 路线"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        None,  # 无 planB
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    b_fallbacks = [f for f in result["fallbacks"] if f["level"] == "B"]
    assert len(b_fallbacks) == 0, "无 planB 时不应有 B 路线"


# ============================================================
# 测试 4: C 从 decisionRanking 中选择
# ============================================================

def test_fallback_c_from_ranking():
    """C 从 decisionRanking 中选择"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(),
    )
    c_fallbacks = [f for f in result["fallbacks"] if f["level"] == "C"]
    # decisionRanking 有5个候选时，应该能选出C（排除了r01和r02）
    if c_fallbacks:
        assert c_fallbacks[0]["restaurant"]["id"] not in ("r01", "r02"), \
            "C 不应与 A 或 B 重复"


def test_c_not_duplicate_with_a_or_b():
    """C 的 restaurant 不与 A 或 B 重复"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(),
    )
    used_ids = {result["primary"]["restaurantId"]}
    for f in result["fallbacks"]:
        if f["level"] == "B":
            used_ids.add(f["restaurant"]["id"])
    c_fallbacks = [f for f in result["fallbacks"] if f["level"] == "C"]
    if c_fallbacks:
        assert c_fallbacks[0]["restaurant"]["id"] not in used_ids


def test_no_c_when_insufficient_ranking():
    """decisionRanking 不足时可能没有 C"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(2),  # 只有2个候选
        _make_meal_intent(),
    )
    c_fallbacks = [f for f in result["fallbacks"] if f["level"] == "C"]
    # 只有2个候选且已被A和B使用时，C不应存在
    # r01=A, r02=B，没有多余的给C
    assert len(c_fallbacks) == 0, "候选不足时不应有 C 路线"


# ============================================================
# 测试 5: routeSummary
# ============================================================

def test_route_summary_not_empty():
    """routeSummary 不为空"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(),
    )
    assert result["routeSummary"], "routeSummary 不应为空"


def test_route_summary_contains_primary_name():
    """routeSummary 包含首选名称"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(),
    )
    assert "测试首选" in result["routeSummary"]


# ============================================================
# 测试 6: 异常输入不崩溃
# ============================================================

def test_empty_final_decision():
    """finalDecision 为空不崩溃"""
    result = generate_decision_route(
        {},
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(),
        _make_meal_intent(),
    )
    assert "primary" in result


def test_empty_ranking():
    """decisionRanking 为空不崩溃"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        [],
        _make_meal_intent(),
    )
    assert "primary" in result
    assert "fallbacks" in result


def test_all_empty():
    """所有输入为空不崩溃"""
    result = generate_decision_route(
        {}, {}, None, [], {},
    )
    assert "primary" in result
    assert "fallbacks" in result
    assert "routeSummary" in result


# ============================================================
# 测试 7: 完整 API 调用
# ============================================================

def test_decide_with_decision_route():
    """完整 API 调用生成 decisionRoute"""
    result = _run_decide("约会，不想排队，环境安静点，味道不能翻车")
    assert "decisionRoute" in result, "响应缺少 decisionRoute"
    dr = result["decisionRoute"]
    assert "primary" in dr
    assert "fallbacks" in dr
    assert "routeSummary" in dr


def test_decide_frozen_fields_unchanged():
    """新增 decisionRoute 后旧冻结字段仍然存在"""
    result = _run_decide("约会，不想排队，环境安静点")

    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmUsed",
        "aiMode", "llmUsedFor", "llmWarnings", "agentTrace", "dataDisclaimer",
        "llmExplanation", "downgradeSuggestions", "timing",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards", "decisionStyleApplied", "groupCompromise",
    ]

    missing = [f for f in frozen_fields if f not in result]
    assert not missing, f"缺少冻结字段: {missing}"


# ============================================================
# 测试 8: 触发条件具体性
# ============================================================

def test_trigger_is_specific():
    """触发条件应具体（包含数字或具体场景描述）"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(waitToleranceMinutes=15),
        {"maxSuggestedWaitMinutes": 15, "worthWaiting": True},
    )
    for fallback in result["fallbacks"]:
        trigger = fallback.get("trigger", "")
        # 触发条件不应为空
        assert trigger, "触发条件不应为空"
        # 触发条件应有一定长度（不是简单的"切换"）
        assert len(trigger) > 2, f"触发条件应更具体：{trigger}"


# ============================================================
# 测试 9: 等位建议影响触发条件
# ============================================================

def test_wait_advice_affects_trigger():
    """等位建议影响 B 的触发条件"""
    result_with_wait = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(waitToleranceMinutes=15),
        {"maxSuggestedWaitMinutes": 15, "worthWaiting": True},
    )
    b_fallbacks = [f for f in result_with_wait["fallbacks"] if f["level"] == "B"]
    if b_fallbacks:
        # 有等待建议时，触发条件应包含等待相关信息
        trigger = b_fallbacks[0]["trigger"]
        assert "15" in trigger or "等" in trigger, \
            f"有等待建议时触发条件应包含等待信息：{trigger}"


# ============================================================
# 测试 10: 文案不含硬编码
# ============================================================

def test_no_hardcoded_names():
    """结果中不包含硬编码的餐厅名称"""
    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        _make_decision_ranking(5),
        _make_meal_intent(),
    )
    # 餐厅名应来自输入数据，不应出现不在输入中的名称
    all_input_names = {"测试首选", "测试备选", "餐厅r03", "餐厅r04", "餐厅r05"}
    all_result_names = set()
    all_result_names.add(result["primary"].get("restaurantName", ""))
    for f in result["fallbacks"]:
        all_result_names.add(f.get("restaurant", {}).get("name", ""))
    # 所有结果名称应来自输入或为空
    for name in all_result_names:
        if name:
            assert name in all_input_names or name.startswith("餐厅"), \
                f"结果中出现了不在输入中的名称：{name}"


def test_primary_reason_uses_final_decision_top_level_why_this_one():
    fd = _make_final_decision()
    fd["whyThisOne"] = ["top level reason wins"]
    fd["pick"].pop("whyThisOne", None)
    top = _make_top_recommendation(recommendationReasons=["fallback reason"])

    result = generate_decision_route(
        fd, top, _make_plan_b(), _make_decision_ranking(), _make_meal_intent(),
    )

    assert result["primary"]["reason"] == "top level reason wins"


def test_c_tradeoff_reads_top_level_ranking_reasons():
    ranking = _make_decision_ranking(5)
    ranking[2]["boostReasons"] = [{"description": "shorter wait"}]
    ranking[2]["penaltyReasons"] = [{"description": "less photogenic"}]

    result = generate_decision_route(
        _make_final_decision(),
        _make_top_recommendation(),
        _make_plan_b(),
        ranking,
        _make_meal_intent(),
    )

    c_fallbacks = [f for f in result["fallbacks"] if f["level"] == "C"]
    assert c_fallbacks
    assert "shorter wait" in c_fallbacks[0]["tradeOff"]
    assert "less photogenic" in c_fallbacks[0]["tradeOff"]
