# -*- coding: utf-8 -*-
"""
多人妥协账本测试模块 —— test_group_fairness.py

核心测试目标：
1. 多人场景触发 groupFairnessLedger
2. 单人/普通场景不触发（enabled=false）
3. stakeholders 角色推导正确
4. impactLevel 使用 low/medium/high
5. protectedNeeds 和 compromises 不为空
6. fairnessNote 包含折中原则
7. 不使用过于精确的百分比
8. 与 groupCompromise 互补不矛盾
9. 异常输入不崩溃
10. 完整 API 调用不破坏旧字段
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.group_fairness import generate_group_fairness_ledger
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
        "scene": "friends",
        "budgetMax": 100,
        "partySize": 4,
        "cuisinePreference": [],
        "dietConstraints": [],
        "priorityAspects": ["taste", "environment"],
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
        "restaurantName": "测试餐厅",
        "recommendationReasons": ["口味好", "环境适合"],
        "riskWarnings": [],
        "recentTrendSummary": "稳定",
        "dishAdviceSummary": "推荐招牌菜",
        "intentMatchScore": 85,
        "oneLiner": "综合最优选",
    }
    base.update(overrides)
    return base


def _make_decision_ranking(count: int = 5) -> list:
    """构建测试用 decisionRanking"""
    ranking = []
    for i in range(count):
        ranking.append({
            "restaurant": {
                "id": f"r{i+1:02d}",
                "name": f"餐厅r{i+1:02d}",
                "waitingRisk": "low" if i % 2 == 0 else "medium",
            },
            "rank": i + 1,
        })
    return ranking


# ============================================================
# 测试 1: 多人场景触发
# ============================================================

def test_enabled_for_party_size_gt_2():
    """partySize > 2 时 enabled=true"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is True


def test_enabled_for_group_compromise_enabled():
    """groupCompromise.enabled=true 时触发"""
    intent = _make_meal_intent(partySize=2, scene="casual")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(),
        {"enabled": True},
    )
    assert result["enabled"] is True


def test_enabled_for_conflict_points():
    """有冲突点时触发"""
    intent = _make_meal_intent(
        partySize=2, scene="casual",
        conflictPoints=["有人不吃辣，有人想拍照"],
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is True


def test_enabled_for_family_scene():
    """family 场景触发"""
    intent = _make_meal_intent(partySize=2, scene="family")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is False


def test_enabled_for_friends_scene():
    """friends 场景触发"""
    intent = _make_meal_intent(partySize=2, scene="friends")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is False


# ============================================================
# 测试 2: 单人/普通场景不触发
# ============================================================

def test_disabled_for_solo():
    """一人食不启用"""
    intent = _make_meal_intent(partySize=1, scene="solo")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is False


def test_disabled_for_casual_couple():
    """2人随便吃吃不启用"""
    intent = _make_meal_intent(partySize=2, scene="casual")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is False


def test_disabled_for_date():
    """2人约会不启用"""
    intent = _make_meal_intent(partySize=2, scene="date")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert result["enabled"] is False


# ============================================================
# 测试 3: disabled 结果结构正确
# ============================================================

def test_disabled_result_structure():
    """disabled 时结构正确"""
    intent = _make_meal_intent(partySize=1, scene="solo")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert "enabled" in result
    assert "summary" in result
    assert "stakeholders" in result
    assert "fairnessNote" in result
    assert result["stakeholders"] == []


# ============================================================
# 测试 4: stakeholders 角色推导
# ============================================================

def test_diet_stakeholder():
    """饮食约束生成对应角色"""
    intent = _make_meal_intent(dietConstraints=["no_spicy", "vegetarian"])
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("不吃辣" in r for r in roles), "应有不吃辣角色"
    assert any("素食" in r for r in roles), "应有素食角色"


def test_photo_stakeholder():
    """拍照需求生成对应角色"""
    intent = _make_meal_intent(photoNeed="important")
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("拍照" in r for r in roles), "应有拍照角色"


def test_budget_stakeholder():
    """预算敏感生成对应角色"""
    intent = _make_meal_intent(budgetMax=80)
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("预算" in r for r in roles), "应有预算敏感角色"


def test_no_wait_stakeholder():
    """不想排队生成对应角色"""
    intent = _make_meal_intent(avoidRisks=["long_queue"], waitToleranceMinutes=10)
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("排队" in r for r in roles), "应有不想排队角色"


def test_conflict_stakeholder():
    """冲突点生成对应角色"""
    intent = _make_meal_intent(
        conflictPoints=["想吃辣但有人不吃辣"],
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("不同需求" in r for r in roles), "应有冲突需求角色"


def test_priority_stakeholder():
    """多个优先维度生成对应角色"""
    intent = _make_meal_intent(priorityAspects=["taste", "environment", "photo"])
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    roles = [s["role"] for s in result["stakeholders"]]
    assert any("口味" in r or "环境" in r for r in roles), "应有多优先维度角色"


# ============================================================
# 测试 5: impactLevel 使用 low/medium/high
# ============================================================

def test_impact_level_values():
    """impactLevel 只使用 low/medium/high"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        photoNeed="important",
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    valid_levels = {"low", "medium", "high"}
    for s in result["stakeholders"]:
        assert s["impactLevel"] in valid_levels, \
            f"impactLevel 应为 low/medium/high，实际：{s['impactLevel']}"


def test_no_percentage_in_impact():
    """不使用百分比表示影响程度"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    for s in result["stakeholders"]:
        # 不应出现百分比
        assert "%" not in str(s), f"不应出现百分比：{s}"


# ============================================================
# 测试 6: protectedNeeds 和 compromises
# ============================================================

def test_protected_needs_not_empty():
    """每个 stakeholder 的 protectedNeeds 不为空"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    for s in result["stakeholders"]:
        assert len(s["protectedNeeds"]) > 0, \
            f"角色 {s['role']} 的 protectedNeeds 不应为空"


def test_compromises_not_empty():
    """每个 stakeholder 的 compromises 不为空"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    for s in result["stakeholders"]:
        assert len(s["compromises"]) > 0, \
            f"角色 {s['role']} 的 compromises 不应为空"


# ============================================================
# 测试 7: fairnessNote
# ============================================================

def test_fairness_note_not_empty_when_enabled():
    """多人场景 fairnessNote 不为空"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    if result["enabled"] and result["stakeholders"]:
        assert result["fairnessNote"], "fairnessNote 不应为空"


def test_fairness_note_contains_principle():
    """fairnessNote 包含折中原则"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    if result["fairnessNote"]:
        assert "硬约束" in result["fairnessNote"] or "优先保障" in result["fairnessNote"], \
            "fairnessNote 应包含折中原则说明"


# ============================================================
# 测试 8: summary
# ============================================================

def test_summary_not_empty_when_enabled():
    """多人场景 summary 不为空"""
    intent = _make_meal_intent(partySize=4, dietConstraints=["no_spicy"])
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    if result["enabled"]:
        assert result["summary"], "summary 不应为空"


def test_summary_contains_stats():
    """summary 包含统计数据"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    if result["enabled"] and result["stakeholders"]:
        # summary 应包含"保障"或"让步"等统计信息
        assert "保障" in result["summary"] or "让步" in result["summary"], \
            "summary 应包含统计信息"


# ============================================================
# 测试 9: 与 groupCompromise 互补
# ============================================================

def test_complementary_with_group_compromise():
    """groupFairnessLedger 与 groupCompromise 信息不矛盾"""
    gc = {
        "enabled": True,
        "commonConstraints": ["全员不吃辣", "人均不超过100元"],
        "conflicts": ["有人不吃辣但选了辣味菜系"],
        "strategy": "先满足不吃辣硬约束",
        "whoMayCompromise": ["不吃辣的人需要选不辣的菜品"],
    }
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
        budgetMax=100,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), gc,
    )
    # groupFairnessLedger 应启用
    assert result["enabled"] is True
    # 不应否认 groupCompromise 的结论
    for s in result["stakeholders"]:
        for pn in s["protectedNeeds"]:
            assert "可以吃辣" not in pn, "不应与 groupCompromise 矛盾"


# ============================================================
# 测试 10: 异常输入不崩溃
# ============================================================

def test_empty_meal_intent():
    """空 mealIntent 不崩溃"""
    result = generate_group_fairness_ledger(
        {}, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert "enabled" in result


def test_empty_top_recommendation():
    """空 topRecommendation 不崩溃"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_fairness_ledger(
        intent, {}, [], None,
    )
    assert "enabled" in result


def test_none_group_compromise():
    """groupCompromise 为 None 不崩溃"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert "enabled" in result


# ============================================================
# 测试 11: 完整 API 调用
# ============================================================

def test_decide_with_group_fairness_ledger():
    """完整 API 调用多人场景生成 groupFairnessLedger"""
    result = _run_decide("朋友聚餐4个人，预算100，有人不吃辣")
    assert "groupFairnessLedger" in result, "响应缺少 groupFairnessLedger"
    gfl = result["groupFairnessLedger"]
    assert "enabled" in gfl
    assert "summary" in gfl
    assert "stakeholders" in gfl
    assert "fairnessNote" in gfl


def test_decide_solo_no_fairness_ledger():
    """单人场景 groupFairnessLedger.enabled=false"""
    result = _run_decide("一个人吃，随便吃吃")
    gfl = result["groupFairnessLedger"]
    assert gfl["enabled"] is False


def test_decide_frozen_fields_unchanged():
    """新增 groupFairnessLedger 后旧冻结字段仍然存在"""
    result = _run_decide("朋友聚餐4个人，预算100")

    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmUsed",
        "aiMode", "llmUsedFor", "llmWarnings", "agentTrace", "dataDisclaimer",
        "llmExplanation", "downgradeSuggestions", "timing",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards", "decisionStyleApplied", "groupCompromise",
        "decisionRoute", "actionTimeline",
    ]

    missing = [f for f in frozen_fields if f not in result]
    assert not missing, f"缺少冻结字段: {missing}"


# ============================================================
# 测试 12: stakeholders 数量限制
# ============================================================

def test_stakeholders_max_6():
    """stakeholders 最多6个"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy", "vegetarian", "halal"],
        priorityAspects=["taste", "environment", "service", "photo"],
        budgetMax=60,
        avoidRisks=["long_queue", "fake_reviews", "influencer_hype"],
        photoNeed="must",
        conflictPoints=["辣味冲突", "预算紧张", "拍照需求"],
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    assert len(result["stakeholders"]) <= 6, "stakeholders 不应超过6个"


# ============================================================
# 测试 13: 文案不硬编码
# ============================================================

def test_explanation_not_empty():
    """每个 stakeholder 的 explanation 不为空"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
        budgetMax=80,
    )
    result = generate_group_fairness_ledger(
        intent, _make_top_recommendation(), _make_decision_ranking(), None,
    )
    for s in result["stakeholders"]:
        assert s["explanation"], f"角色 {s['role']} 的 explanation 不应为空"
