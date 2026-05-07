# -*- coding: utf-8 -*-
"""
多人折中推荐测试模块 —— test_group_compromise.py

核心测试目标：
1. 多人输入能生成 groupCompromise
2. 单人/普通输入不会误触发
3. 不破坏旧字段
4. 不出现与 mealIntent 矛盾的结论
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.group_compromise import generate_group_compromise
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
        "budgetMax": 150,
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


# ============================================================
# 测试 1: 多人场景触发 groupCompromise
# ============================================================

def test_enabled_for_party_size_gt_2():
    """partySize > 2 时 enabled=true"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True, "4人聚餐应启用 groupCompromise"


def test_enabled_for_family_scene():
    """family 场景即使 partySize=2 也启用"""
    intent = _make_meal_intent(partySize=2, scene="family")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True, "family 场景应启用 groupCompromise"


def test_enabled_for_friends_scene():
    """friends 场景即使 partySize=2 也启用"""
    intent = _make_meal_intent(partySize=2, scene="friends")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True, "friends 场景应启用 groupCompromise"


def test_enabled_for_group_conflict():
    """冲突点中有多人关键词时启用"""
    intent = _make_meal_intent(
        partySize=2,
        scene="casual",
        conflictPoints=["多人不同需求：有人不吃辣，有人想拍照"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True, "多人冲突点应启用 groupCompromise"


# ============================================================
# 测试 2: 单人/普通场景不触发
# ============================================================

def test_disabled_for_solo():
    """一人食不启用"""
    intent = _make_meal_intent(partySize=1, scene="solo")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is False


def test_disabled_for_casual_couple():
    """2人随便吃吃不启用"""
    intent = _make_meal_intent(partySize=2, scene="casual")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is False


def test_disabled_for_date():
    """2人约会不启用（一般不视为多人场景）"""
    intent = _make_meal_intent(partySize=2, scene="date")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is False


# ============================================================
# 测试 3: 共同约束推导
# ============================================================

def test_common_constraints_with_diet():
    """饮食约束作为共同约束"""
    intent = _make_meal_intent(dietConstraints=["no_spicy", "vegetarian"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    constraints = result["commonConstraints"]
    assert any("不吃辣" in c for c in constraints), "应包含不吃辣约束"
    assert any("素食" in c for c in constraints), "应包含素食约束"


def test_common_constraints_with_budget():
    """预算上限作为共同约束"""
    intent = _make_meal_intent(budgetMax=100)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    constraints = result["commonConstraints"]
    assert any("100" in c for c in constraints), "应包含预算约束"


def test_common_constraints_with_avoid_risks():
    """规避风险作为共同约束"""
    intent = _make_meal_intent(avoidRisks=["long_queue", "influencer_hype"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    constraints = result["commonConstraints"]
    assert any("排队" in c for c in constraints), "应包含避免排队约束"
    assert any("网红溢价" in c for c in constraints), "应包含避免网红溢价约束"


def test_common_constraints_with_priority_aspects():
    """优先维度作为共同约束"""
    intent = _make_meal_intent(priorityAspects=["taste", "environment", "service"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    constraints = result["commonConstraints"]
    assert any("口味" in c for c in constraints), "应包含口味偏好"


def test_common_constraints_with_photo_need():
    """拍照需求作为共同约束"""
    intent = _make_meal_intent(photoNeed="important")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    constraints = result["commonConstraints"]
    assert any("拍照" in c for c in constraints), "应包含拍照需求"


# ============================================================
# 测试 4: 冲突点推导
# ============================================================

def test_conflicts_from_meal_intent():
    """从 mealIntent.conflictPoints 直接提取"""
    intent = _make_meal_intent(
        conflictPoints=["想吃川菜但有人不吃辣，建议选不辣的菜品或换菜系"]
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert len(result["conflicts"]) > 0
    assert any("不吃辣" in c for c in result["conflicts"])


def test_conflicts_diet_vs_cuisine():
    """饮食约束 + 菜系偏好冲突"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        cuisinePreference=["中餐-川菜"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    conflicts = result["conflicts"]
    assert any("不吃辣" in c and "辣味" in c for c in conflicts), \
        "应检测到不吃辣+辣味菜系冲突"


def test_conflicts_photo_vs_low_budget():
    """拍照需求 vs 低预算冲突"""
    intent = _make_meal_intent(photoNeed="important", budgetMax=80)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    conflicts = result["conflicts"]
    assert any("拍照" in c and "预算" in c for c in conflicts), \
        "应检测到拍照+低预算冲突"


def test_conflicts_multi_priority():
    """多个优先维度冲突"""
    intent = _make_meal_intent(
        priorityAspects=["taste", "environment", "service", "value"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    conflicts = result["conflicts"]
    assert any("取舍" in c for c in conflicts), \
        "应检测到多维优先取舍"


def test_conflicts_taste_vs_photo():
    """口味 vs 拍照冲突"""
    intent = _make_meal_intent(
        priorityAspects=["taste", "photo"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    conflicts = result["conflicts"]
    assert any("口味" in c and "拍照" in c for c in conflicts), \
        "应检测到口味+拍照冲突"


# ============================================================
# 测试 5: 折中策略推导
# ============================================================

def test_strategy_with_diet_constraints():
    """有饮食约束时策略优先满足硬约束"""
    intent = _make_meal_intent(dietConstraints=["no_spicy"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    strategy = result["strategy"]
    assert "不吃辣" in strategy, "策略应包含饮食硬约束"


def test_strategy_for_large_party():
    """6人以上策略包含上菜快等建议"""
    intent = _make_meal_intent(partySize=6)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    strategy = result["strategy"]
    assert "人数较多" in strategy or "上菜快" in strategy, \
        "6人以上策略应包含上菜快建议"


def test_strategy_for_4_person():
    """4人策略包含菜品覆盖面"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    strategy = result["strategy"]
    assert "菜品" in strategy, "4人策略应包含菜品相关建议"


def test_strategy_not_empty_when_enabled():
    """enabled=true 时 strategy 不为空"""
    intent = _make_meal_intent(partySize=4)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["strategy"], "多人场景 strategy 不应为空"


# ============================================================
# 测试 6: 谁可能需要妥协
# ============================================================

def test_who_may_compromise_with_spicy_conflict():
    """辣味冲突时指出谁需要妥协"""
    intent = _make_meal_intent(
        dietConstraints=["no_spicy"],
        cuisinePreference=["中餐-川菜"],
        conflictPoints=["想吃川菜但有人不吃辣"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    compromise = result["whoMayCompromise"]
    assert any("不吃辣" in c for c in compromise), \
        "应指出不吃辣的人需要妥协"


def test_who_may_compromise_with_photo_budget_conflict():
    """拍照+低预算冲突时指出拍照需求需妥协"""
    intent = _make_meal_intent(photoNeed="important", budgetMax=80)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    compromise = result["whoMayCompromise"]
    assert any("拍照" in c and "预算" in c for c in compromise), \
        "应指出拍照需求在低预算下需妥协"


def test_who_may_compromise_taste_vs_photo():
    """口味 vs 拍照冲突时两方都可能妥协"""
    intent = _make_meal_intent(priorityAspects=["taste", "photo"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    compromise = result["whoMayCompromise"]
    assert any("口味" in c for c in compromise), "应指出追求口味的人可能妥协"
    assert any("拍照" in c for c in compromise), "应指出想拍照的人可能妥协"


# ============================================================
# 测试 7: 完整 API 调用
# ============================================================

def test_decide_with_group_compromise():
    """完整 API 调用多人场景生成 groupCompromise"""
    result = _run_decide("朋友聚餐4个人，预算100，有人不吃辣")
    assert "groupCompromise" in result, "响应缺少 groupCompromise"
    gc = result["groupCompromise"]
    assert "enabled" in gc
    assert "commonConstraints" in gc
    assert "conflicts" in gc
    assert "strategy" in gc
    assert "whoMayCompromise" in gc


def test_decide_solo_no_group_compromise():
    """单人场景不启用 groupCompromise"""
    result = _run_decide("一个人吃，随便吃吃")
    gc = result["groupCompromise"]
    assert gc["enabled"] is False, "单人场景不应启用 groupCompromise"


# ============================================================
# 测试 8: 不破坏旧字段
# ============================================================

def test_frozen_fields_unchanged_with_group_compromise():
    """新增 groupCompromise 后旧冻结字段仍然存在"""
    result = _run_decide("朋友聚餐4个人，预算100")

    frozen_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation", "llmUsed",
        "aiMode", "llmUsedFor", "llmWarnings", "agentTrace", "dataDisclaimer",
        "llmExplanation", "downgradeSuggestions", "timing",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards", "decisionStyleApplied",
    ]

    missing = [f for f in frozen_fields if f not in result]
    assert not missing, f"缺少冻结字段: {missing}"


# ============================================================
# 测试 9: 不出现与 mealIntent 矛盾的结论
# ============================================================

def test_no_contradiction_with_diet_constraints():
    """groupCompromise 不否认饮食约束"""
    intent = _make_meal_intent(dietConstraints=["no_spicy"])
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    # 不应出现"可以吃辣"之类的矛盾结论
    for constraint in result["commonConstraints"]:
        assert "可以吃辣" not in constraint, "不应出现与饮食约束矛盾的结论"
    for conflict in result["conflicts"]:
        assert "可以吃辣" not in conflict, "冲突点不应与饮食约束矛盾"


def test_no_contradiction_with_budget():
    """groupCompromise 不否认预算约束"""
    intent = _make_meal_intent(budgetMax=80)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    # 共同约束中应承认预算限制
    budget_constraints = [c for c in result["commonConstraints"] if "80" in c or "预算" in c]
    assert len(budget_constraints) > 0, "应承认预算限制"


def test_disabled_result_has_correct_structure():
    """disabled 时结构正确"""
    intent = _make_meal_intent(partySize=1, scene="solo")
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is False
    assert isinstance(result["commonConstraints"], list)
    assert isinstance(result["conflicts"], list)
    assert isinstance(result["strategy"], str)
    assert isinstance(result["whoMayCompromise"], list)


# ============================================================
# 测试 10: 文案具体性
# ============================================================

def test_strategy_is_specific():
    """策略文案不是空泛的"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
        cuisinePreference=["中餐-川菜"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    strategy = result["strategy"]
    # 策略应包含具体建议，不应只是"建议选综合评分高的餐厅"
    assert len(strategy) > 10, "策略文案应具体"
    # 不应出现纯空泛文案
    assert strategy != "多人聚餐，选综合评分高的餐厅即可", \
        "有冲突时策略不应空泛"


def test_who_may_compromise_is_specific():
    """妥协文案具体而非空泛"""
    intent = _make_meal_intent(
        partySize=4,
        dietConstraints=["no_spicy"],
        cuisinePreference=["中餐-川菜"],
        conflictPoints=["想吃川菜但有人不吃辣"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    for compromise in result["whoMayCompromise"]:
        assert len(compromise) > 5, f"妥协文案应具体：{compromise}"
        # 不应出现纯空泛文案如"部分人"
        assert compromise != "部分人", "妥协文案不应空泛"


# ============================================================
# 测试 11: 边界场景
# ============================================================

def test_large_party_size():
    """8人以上大聚餐"""
    intent = _make_meal_intent(partySize=8)
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True
    assert "人数较多" in result["strategy"] or "上菜快" in result["strategy"]


def test_no_constraints_at_all():
    """多人场景但无任何约束"""
    intent = _make_meal_intent(
        partySize=4,
        budgetMax=None,
        dietConstraints=[],
        avoidRisks=[],
        priorityAspects=[],
        photoNeed="none",
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    assert result["enabled"] is True
    # 即使无约束，策略也不应为空
    assert result["strategy"], "即使无约束，多人场景应有策略建议"


def test_seafood_allergy_with_japanese():
    """海鲜过敏 + 日料冲突"""
    intent = _make_meal_intent(
        dietConstraints=["allergy_seafood"],
        cuisinePreference=["日料"],
    )
    result = generate_group_compromise(intent, _make_top_recommendation(), [], {})
    conflicts = result["conflicts"]
    assert any("海鲜过敏" in c and "日料" in c for c in conflicts), \
        "应检测到海鲜过敏+日料冲突"
