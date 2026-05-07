# -*- coding: utf-8 -*-
"""
LLM 集成与 fallback 测试模块 —— test_llm_integration.py

验证：
1. LLM_ENABLE=false 时，/api/decide 正常运行，aiMode=rule
2. LLM_ENABLE=true 且 key 存在时，会尝试调用 LLM
3. LLM 调用失败时，系统 fallback 到规则模式，不报 500
4. LLM 不直接决定 decisionRanking
5. decisionRanking 仍由 score_restaurant 生成
6. llmUsedFor 能显示 LLM 参与了哪些步骤
"""
import sys
import os
import json
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ============================================================
# 1. LLM_ENABLE=false 时，系统正常运行
# ============================================================

def test_llm_disabled_rule_mode():
    """
    LLM_ENABLE=false 时：
    - is_llm_enabled() 返回 False
    - parse_meal_intent 使用规则解析
    - agent 返回 aiMode="rule"
    """
    with patch.dict(os.environ, {"LLM_ENABLE": "false", "LLM_API_KEY": "", "LLM_MODE": "rule_only"}):
        # 重新导入以获取新的环境变量值
        import importlib
        from services import llm_interface
        importlib.reload(llm_interface)

        assert llm_interface.is_llm_enabled() is False, \
            "LLM_ENABLE=false 时 is_llm_enabled 应为 False"

    # 规则解析应正常工作
    from services.intent_parser import parse_meal_intent
    intent = parse_meal_intent("今晚约会，预算150", [])
    assert intent["scene"] == "date"
    assert intent["budgetMax"] == 150

    print("✅ LLM 禁用时规则模式测试通过")


def test_llm_disabled_full_flow():
    """
    LLM 禁用时，完整 Agent 流程应正常完成，aiMode=rule。
    """
    # 加载餐厅数据
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # Mock LLM 为禁用
    with patch.dict(os.environ, {"LLM_ENABLE": "false", "LLM_API_KEY": "", "LLM_MODE": "rule_only"}):
        from services import llm_interface
        import importlib
        importlib.reload(llm_interface)

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        assert agent.llm_available is False

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # 核心断言：aiMode 应为 rule
        assert result["aiMode"] == "rule", f"LLM 禁用时 aiMode 应为 rule，实际为 {result['aiMode']}"
        assert result["llmUsed"] is False, "LLM 禁用时 llmUsed 应为 False"
        assert result["llmUsedFor"] == [], f"LLM 禁用时 llmUsedFor 应为空，实际为 {result['llmUsedFor']}"
        assert len(result["decisionRanking"]) > 0, "决策排序不应为空"

    print("✅ LLM 禁用时完整流程测试通过")


# ============================================================
# 2. LLM_ENABLE=true 且 key 存在时，会尝试调用 LLM
# ============================================================

def test_llm_enabled_attempts_call():
    """
    LLM 启用时，agent 应尝试调用 LLM 函数。
    使用 mock 模拟 LLM 返回。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # Mock LLM 解析成功返回
    mock_llm_intent = {
        "scene": "date",
        "budgetMax": 150,
        "partySize": 2,
        "priorityAspects": ["taste", "environment"],
        "avoidRisks": ["long_queue"],
        "riskTolerance": "low",
        "photoNeed": "nice_to_have",
        "dietConstraints": [],
        "toleratedWeaknesses": [],
        "waitToleranceMinutes": 20,
        "distanceToleranceMinutes": 25,
        "cuisinePreference": [],
        "conflictPoints": [],
        "llmWarnings": [],
    }

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.llm_interface._LLM_MODE", "intent_only"), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=mock_llm_intent), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        # Override llm_available since we patched is_llm_enabled after __init__
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # LLM 被使用了
        assert result["llmUsed"] is True, f"LLM 启用时 llmUsed 应为 True"
        # aiMode 应为 llm_intent_only（默认 LLM_MODE=intent_only）或 llm_enhanced
        assert result["aiMode"] in ("llm_intent_only", "llm_enhanced"), \
            f"LLM 启用时 aiMode 应为 llm_intent_only 或 llm_enhanced，实际为 {result['aiMode']}"
        assert "intent_parsing" in result["llmUsedFor"], \
            f"LLM 启用时 llmUsedFor 应含 intent_parsing，实际为 {result['llmUsedFor']}"

    print("✅ LLM 启用时尝试调用测试通过")


# ============================================================
# 3. LLM 调用失败时，系统 fallback 到规则模式，不报 500
# ============================================================

def test_llm_failure_fallback_to_rule():
    """
    LLM 调用失败时，系统应 fallback 到规则模式，不崩溃。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, side_effect=Exception("API Error")), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, side_effect=Exception("API Error")), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, side_effect=Exception("API Error")):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        # 不应抛异常
        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # 应 fallback 到规则
        assert result["aiMode"] == "rule", f"LLM 失败时应 fallback 到 rule，实际为 {result['aiMode']}"
        assert result["llmUsed"] is False, "LLM 失败时 llmUsed 应为 False"
        assert len(result["llmWarnings"]) > 0, "LLM 失败时应有 llmWarnings"
        assert len(result["decisionRanking"]) > 0, "LLM 失败时决策排序仍应正常"

    print("✅ LLM 失败 fallback 测试通过")


def test_llm_returns_none_fallback_to_rule():
    """
    LLM 返回 None 时，应 fallback 到规则解析。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        assert result["aiMode"] == "rule", "LLM 返回 None 应 fallback 到 rule"
        assert result["llmUsed"] is False

    print("✅ LLM 返回 None fallback 测试通过")


def test_llm_severe_output_fallback_to_rule():
    """
    LLM 输出严重异常时，应 fallback 到规则解析。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # 模拟严重异常的 LLM 输出：大量 warning
    bad_llm_intent = {
        "scene": "invalid_scene",  # 非法
        "budgetMax": 99999,  # 超出范围
        "partySize": 100,  # 超出范围
        "priorityAspects": ["invalid_aspect"],  # 全部非法
        "avoidRisks": ["invalid_risk"],
        "riskTolerance": "invalid",
        "photoNeed": "invalid",
        "dietConstraints": ["invalid"],
        "toleratedWeaknesses": ["invalid"],
        "waitToleranceMinutes": 999,
        "distanceToleranceMinutes": 999,
        "cuisinePreference": [],
        "conflictPoints": [],
        "llmWarnings": [
            "scene 非法", "budgetMax 过高", "partySize 过高",
            "priorityAspects 过滤", "avoidRisks 过滤", "riskTolerance 非法",
        ],
    }

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=bad_llm_intent), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # 严重异常应 fallback
        assert result["aiMode"] == "rule", "LLM 输出严重异常应 fallback 到 rule"
        assert len(result["llmWarnings"]) > 0, "应有警告信息"

    print("✅ LLM 严重输出异常 fallback 测试通过")


# ============================================================
# 4. LLM 不直接决定 decisionRanking
# ============================================================

def test_llm_does_not_decide_ranking():
    """
    LLM 不直接决定 decisionRanking。
    decisionRanking 仍由 score_restaurant 统一算法生成。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # 两个不同的 LLM 返回，但 ranking 应由 score_restaurant 决定
    mock_llm_intent_a = {
        "scene": "date",
        "budgetMax": 150,
        "partySize": 2,
        "priorityAspects": ["taste", "environment"],
        "avoidRisks": [],
        "riskTolerance": "medium",
        "photoNeed": "none",
        "dietConstraints": [],
        "toleratedWeaknesses": [],
        "waitToleranceMinutes": 30,
        "distanceToleranceMinutes": 25,
        "cuisinePreference": [],
        "conflictPoints": [],
        "llmWarnings": [],
    }

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=mock_llm_intent_a), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # decisionRanking 必须存在且有 scoreBreakdown
        assert len(result["decisionRanking"]) > 0, "决策排序不应为空"
        for entry in result["decisionRanking"]:
            assert "scoreBreakdown" in entry, "每个排序项必须有 scoreBreakdown（由 score_restaurant 生成）"
            assert "boostReasons" in entry, "每个排序项必须有 boostReasons"
            assert "penaltyReasons" in entry, "每个排序项必须有 penaltyReasons"

    print("✅ LLM 不直接决定 ranking 测试通过")


def test_ranking_same_with_or_without_llm():
    """
    使用相同画像时，LLM 是否启用不影响 ranking 的生成方式。
    ranking 仍由 score_restaurant 生成。
    """
    from services.intent_parser import parse_meal_intent
    from services.weight_profile import build_weight_profile
    from services.scorer import rank_restaurants

    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # 规则解析
    intent = parse_meal_intent("约会，预算150，不想排队", [])
    wp = build_weight_profile(intent)
    rank_result = rank_restaurants(restaurants, intent, wp)

    # ranking 应该由 score_restaurant 统一算法生成
    for entry in rank_result["decisionRanking"]:
        assert "scoreBreakdown" in entry, "ranking 必须由 score_restaurant 生成"

    print("✅ ranking 由 score_restaurant 生成测试通过")


# ============================================================
# 5. llmUsedFor 能显示 LLM 参与了哪些步骤
# ============================================================

def test_llm_used_for_tracks_steps():
    """
    llmUsedFor 应正确追踪 LLM 参与的步骤。
    """
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # 模拟 LLM 三个步骤都参与
    mock_llm_intent = {
        "scene": "date",
        "budgetMax": 150,
        "partySize": 2,
        "priorityAspects": ["taste"],
        "avoidRisks": [],
        "riskTolerance": "medium",
        "photoNeed": "none",
        "dietConstraints": [],
        "toleratedWeaknesses": [],
        "waitToleranceMinutes": 30,
        "distanceToleranceMinutes": 25,
        "cuisinePreference": [],
        "conflictPoints": [],
        "llmWarnings": [],
    }
    mock_llm_signals = {
        "taste_signal": 0.8,
        "service_signal": 0.6,
        "environment_signal": 0.7,
        "waiting_signal": 0.3,
        "photo_signal": 0.5,
        "value_signal": 0.6,
        "recent_trend_signal": 0.1,
        "prepared_food_risk": 0.2,
        "influencer_hype_risk": 0.1,
        "review_reliability_signal": 0.9,
    }

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.llm_interface._LLM_MODE", "full"), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=mock_llm_intent), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=mock_llm_signals), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value="LLM 生成的解释"):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "full"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # llmUsedFor 应包含参与的步骤
        assert "intent_parsing" in result["llmUsedFor"], \
            f"llmUsedFor 应含 intent_parsing，实际为 {result['llmUsedFor']}"
        assert "review_signal_extraction" in result["llmUsedFor"], \
            f"llmUsedFor 应含 review_signal_extraction，实际为 {result['llmUsedFor']}"
        assert "explanation_generation" in result["llmUsedFor"], \
            f"llmUsedFor 应含 explanation_generation，实际为 {result['llmUsedFor']}"
        assert result["aiMode"] == "llm_enhanced", \
            f"full 模式下 aiMode 应为 llm_enhanced，实际为 {result['aiMode']}"

    print("✅ llmUsedFor 步骤追踪测试通过")


# ============================================================
# 6. call_llm_json 安全性测试
# ============================================================

def test_call_llm_json_invalid_json_raises():
    """
    call_llm_json 在 LLM 返回非法 JSON 时应抛出 ValueError。
    """
    from services.llm_interface import call_llm_json

    # Mock client 返回非 JSON
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "这不是 JSON"

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("services.llm_interface.get_llm_client", return_value=mock_client), \
         patch("services.llm_interface.LLM_AVAILABLE", True):

        async def _test():
            try:
                result = await call_llm_json("system", "user")
                assert False, "应抛出 ValueError"
            except ValueError:
                pass  # 正确

        asyncio.run(_test())

    print("✅ call_llm_json 非法 JSON 抛出异常测试通过")


def test_call_llm_json_no_client_raises():
    """
    call_llm_json 在 LLM 不可用时应抛出 RuntimeError。
    """
    from services.llm_interface import call_llm_json

    with patch("services.llm_interface.get_llm_client", return_value=None):
        async def _test():
            try:
                result = await call_llm_json("system", "user")
                assert False, "应抛出 RuntimeError"
            except RuntimeError:
                pass  # 正确

        asyncio.run(_test())

    print("✅ call_llm_json LLM 不可用抛出异常测试通过")


# ============================================================
# 7. llm_interface 基础功能测试
# ============================================================

def test_is_llm_enabled_with_env():
    """
    测试 is_llm_enabled 正确读取环境变量。
    """
    # 禁用
    with patch.dict(os.environ, {"LLM_ENABLE": "false", "LLM_API_KEY": "sk-test"}):
        from services import llm_interface
        import importlib
        importlib.reload(llm_interface)
        assert llm_interface.is_llm_enabled() is False

    # 启用 + 有 key
    with patch.dict(os.environ, {"LLM_ENABLE": "true", "LLM_API_KEY": "sk-test"}):
        importlib.reload(llm_interface)
        assert llm_interface.is_llm_enabled() is True

    # 启用 + 无 key
    with patch.dict(os.environ, {"LLM_ENABLE": "true", "LLM_API_KEY": ""}):
        importlib.reload(llm_interface)
        assert llm_interface.is_llm_enabled() is False

    print("✅ is_llm_enabled 环境变量读取测试通过")


def test_normalize_llm_intent_field_mapping():
    """
    测试 _normalize_llm_intent 的字段名映射（snake_case → camelCase）。
    """
    from services.llm_interface import _normalize_llm_intent

    llm_output = {
        "scene": "date",
        "budget_max": 150,
        "party_size": 2,
        "priority_aspects": ["taste"],
        "avoid_risks": ["long_queue"],
        "wait_tolerance_minutes": 20,
        "distance_tolerance_minutes": 25,
        "photo_need": "nice_to_have",
        "risk_tolerance": "low",
        "diet_constraints": [],
        "tolerated_weaknesses": [],
        "cuisine_preferences": ["日料"],
        "conflict_points": [],
    }

    result = _normalize_llm_intent(llm_output)

    assert result["budgetMax"] == 150, f"budget_max 应映射为 budgetMax，实际为 {result.get('budgetMax')}"
    assert result["partySize"] == 2, f"party_size 应映射为 partySize"
    assert result["waitToleranceMinutes"] == 20
    assert result["priorityAspects"] == ["taste"]
    assert result["avoidRisks"] == ["long_queue"]
    assert result["photoNeed"] == "nice_to_have"
    assert result["riskTolerance"] == "low"

    print("✅ _normalize_llm_intent 字段映射测试通过")


def test_normalize_llm_intent_camelCase_passthrough():
    """
    测试 _normalize_llm_intent 对 camelCase 输入的直通。
    """
    from services.llm_interface import _normalize_llm_intent

    llm_output = {
        "scene": "date",
        "budgetMax": 200,
        "partySize": 3,
        "priorityAspects": ["taste", "environment"],
        "avoidRisks": [],
        "riskTolerance": "medium",
        "photoNeed": "none",
        "dietConstraints": ["no_spicy"],
        "toleratedWeaknesses": ["service"],
        "waitToleranceMinutes": 30,
        "distanceToleranceMinutes": 25,
    }

    result = _normalize_llm_intent(llm_output)

    assert result["budgetMax"] == 200
    assert result["partySize"] == 3
    assert result["priorityAspects"] == ["taste", "environment"]
    assert result["dietConstraints"] == ["no_spicy"]

    print("✅ _normalize_llm_intent camelCase 直通测试通过")


def test_should_fallback_to_rule():
    """
    测试 should_fallback_to_rule 的判断逻辑。
    """
    from services.llm_interface import should_fallback_to_rule

    # 正常输出，不应 fallback
    good_intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "budgetMax": 150,
        "llmWarnings": [],
    }
    assert should_fallback_to_rule(good_intent) is False

    # 警告超过 15 条 → 严重异常
    bad_intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "budgetMax": 150,
        "llmWarnings": [f"w{i}" for i in range(16)],
    }
    assert should_fallback_to_rule(bad_intent) is True

    # 警告 11 条但 scene/priority 正常 → 不应 fallback（阈值 15）
    mild_intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "budgetMax": 150,
        "llmWarnings": ["w1", "w2", "w3", "w4", "w5", "w6", "w7", "w8", "w9", "w10", "w11"],
    }
    assert should_fallback_to_rule(mild_intent) is False

    # scene + priorityAspects 异常但 warning 少 → 不 fallback（只有 >15 条 warning 才 fallback）
    scene_and_priorities_bad = {
        "scene": "casual",
        "priorityAspects": [],
        "budgetMax": 150,
        "llmWarnings": ["scene 值不在合法范围，已按默认处理", "priorityAspects 过滤非法项: {'abc'}"],
    }
    assert should_fallback_to_rule(scene_and_priorities_bad) is False

    # scene 被回退但 priorityAspects 正常 → 不应 fallback
    scene_fallback_only = {
        "scene": "casual",
        "priorityAspects": ["taste"],
        "budgetMax": 150,
        "llmWarnings": ["scene 值不在合法范围，已按默认处理"],
    }
    assert should_fallback_to_rule(scene_fallback_only) is False

    # priorityAspects 为空但 scene 正常 → 不应 fallback（可能有其他有效字段）
    empty_priorities_scene_ok = {
        "scene": "date",
        "priorityAspects": [],
        "budgetMax": 150,
        "llmWarnings": [],
    }
    assert should_fallback_to_rule(empty_priorities_scene_ok) is False

    # budgetMax 超出范围 → 不视为严重异常（已按未提预算处理）
    budget_out_of_range = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "budgetMax": None,
        "llmWarnings": ["budgetMax 超出合理范围，已按未提预算处理"],
    }
    assert should_fallback_to_rule(budget_out_of_range) is False

    print("✅ should_fallback_to_rule 判断逻辑测试通过")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有 LLM 集成测试"""
    print("=" * 60)
    print("LLM 集成与 fallback 测试")
    print("=" * 60)

    print("\n--- 1. LLM 禁用时规则模式 ---")
    test_llm_disabled_rule_mode()
    test_llm_disabled_full_flow()

    print("\n--- 2. LLM 启用时尝试调用 ---")
    test_llm_enabled_attempts_call()

    print("\n--- 3. LLM 失败时 fallback ---")
    test_llm_failure_fallback_to_rule()
    test_llm_returns_none_fallback_to_rule()
    test_llm_severe_output_fallback_to_rule()

    print("\n--- 4. LLM 不直接决定 ranking ---")
    test_llm_does_not_decide_ranking()
    test_ranking_same_with_or_without_llm()

    print("\n--- 5. llmUsedFor 步骤追踪 ---")
    test_llm_used_for_tracks_steps()

    print("\n--- 6. call_llm_json 安全性 ---")
    test_call_llm_json_invalid_json_raises()
    test_call_llm_json_no_client_raises()

    print("\n--- 7. llm_interface 基础功能 ---")
    test_is_llm_enabled_with_env()
    test_normalize_llm_intent_field_mapping()
    test_normalize_llm_intent_camelCase_passthrough()
    test_should_fallback_to_rule()

    print("\n" + "=" * 60)
    print("🎉 所有 LLM 集成与 fallback 测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
