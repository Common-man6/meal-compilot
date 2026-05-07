# -*- coding: utf-8 -*-
"""
LLM Intent Parsing 可用性修复测试 —— test_llm_intent_parsing.py

验证：
1. LLM 返回纯 JSON，解析成功
2. LLM 返回 markdown code fence 包裹 JSON，解析成功
3. LLM 返回前后带解释文字，解析成功
4. LLM 返回中文枚举，能映射成英文内部枚举
5. LLM 少字段，normalize 补默认值，不 fallback
6. LLM 返回完全非 JSON，才 fallback
7. LLM 返回 budgetMax 极端值，不崩溃
8. response_format 不兼容时，可以降级调用
9. /api/decide 旧字段不变
10. LLM 成功时 agentTrace 不应显示"LLM 输出严重异常"
11. extract_json_object 各种边界情况
12. llmParsed / llmRawPreview 字段
13. should_fallback_to_rule 宽容判断
"""
import sys
import os
import json
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ============================================================
# 1. extract_json_object 测试
# ============================================================

def test_extract_json_pure():
    """纯 JSON 提取"""
    from services.llm_interface import extract_json_object
    text = '{"scene":"date","budgetMax":150,"partySize":2}'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "date"
    assert result["budgetMax"] == 150
    assert err is None
    print("✅ 纯 JSON 提取成功")


def test_extract_json_markdown_fence():
    """Markdown 代码块包裹的 JSON 提取"""
    from services.llm_interface import extract_json_object
    text = '```json\n{"scene":"date","budgetMax":200}\n```'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "date"
    assert result["budgetMax"] == 200
    print("✅ Markdown 代码块 JSON 提取成功")


def test_extract_json_with_surrounding_text():
    """前后有解释文字的 JSON 提取"""
    from services.llm_interface import extract_json_object
    text = '好的，以下是解析结果：\n{"scene":"friends","budgetMax":100}\n请参考。'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "friends"
    assert result["budgetMax"] == 100
    print("✅ 前后有解释文字的 JSON 提取成功")


def test_extract_json_array_returns_first_object():
    """返回数组时只提取第一个 JSON object"""
    from services.llm_interface import extract_json_object
    text = '[{"scene":"date"},{"scene":"friends"}]'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "date"
    print("✅ 数组中提取第一个 JSON object 成功")


def test_extract_json_code_block_no_language():
    """无语言标记的代码块"""
    from services.llm_interface import extract_json_object
    text = '```\n{"scene":"casual"}\n```'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "casual"
    print("✅ 无语言标记代码块 JSON 提取成功")


def test_extract_json_trailing_comma():
    """尾部逗号自动修复"""
    from services.llm_interface import extract_json_object
    text = '{"scene":"date","budgetMax":150,}'
    # 直接 json.loads 会失败，但 extract_json_object 应能处理
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "date"
    print("✅ 尾部逗号自动修复成功")


def test_extract_json_empty_input():
    """空输入"""
    from services.llm_interface import extract_json_object
    result, err = extract_json_object("")
    assert result is None
    assert err is not None
    print("✅ 空输入返回 None")


def test_extract_json_non_json_text():
    """完全非 JSON 文本"""
    from services.llm_interface import extract_json_object
    result, err = extract_json_object("这是一段普通文字，没有 JSON")
    assert result is None
    assert err is not None
    print("✅ 非 JSON 文本返回 None")


def test_extract_json_line_comments():
    """行尾注释自动修复"""
    from services.llm_interface import extract_json_object
    text = '{\n"scene": "date", // 这是场景\n"budgetMax": 150\n}'
    result, err = extract_json_object(text)
    assert result is not None, f"应提取成功，错误: {err}"
    assert result["scene"] == "date"
    print("✅ 行尾注释自动修复成功")


# ============================================================
# 2. 中文枚举映射测试
# ============================================================

def test_cn_scene_mapping():
    """中文 scene 映射"""
    from services.llm_interface import _map_cn_enum, SCENE_CN_MAP, VALID_SCENES
    assert _map_cn_enum("约会", SCENE_CN_MAP, VALID_SCENES) == "date"
    assert _map_cn_enum("朋友聚餐", SCENE_CN_MAP, VALID_SCENES) == "friends"
    assert _map_cn_enum("家庭聚餐", SCENE_CN_MAP, VALID_SCENES) == "family"
    assert _map_cn_enum("商务请客", SCENE_CN_MAP, VALID_SCENES) == "business"
    assert _map_cn_enum("一个人吃", SCENE_CN_MAP, VALID_SCENES) == "solo"
    assert _map_cn_enum("快速解决一餐", SCENE_CN_MAP, VALID_SCENES) == "casual"
    # 英文值直通
    assert _map_cn_enum("date", SCENE_CN_MAP, VALID_SCENES) == "date"
    assert _map_cn_enum("casual", SCENE_CN_MAP, VALID_SCENES) == "casual"
    print("✅ 中文 scene 映射成功")


def test_cn_priority_aspects_mapping():
    """中文 priorityAspects 映射"""
    from services.llm_interface import _map_cn_enum_list, PRIORITY_ASPECTS_CN_MAP, VALID_PRIORITY_ASPECTS
    result = _map_cn_enum_list(["味道", "环境", "拍照"], PRIORITY_ASPECTS_CN_MAP, VALID_PRIORITY_ASPECTS)
    assert result == ["taste", "environment", "photo"], f"实际: {result}"
    # 英文值直通
    result = _map_cn_enum_list(["taste", "service"], PRIORITY_ASPECTS_CN_MAP, VALID_PRIORITY_ASPECTS)
    assert result == ["taste", "service"]
    print("✅ 中文 priorityAspects 映射成功")


def test_cn_avoid_risks_mapping():
    """中文 avoidRisks 映射"""
    from services.llm_interface import _map_cn_enum_list, AVOID_RISKS_CN_MAP, VALID_AVOID_RISKS
    result = _map_cn_enum_list(["排队", "网红溢价", "刷评"], AVOID_RISKS_CN_MAP, VALID_AVOID_RISKS)
    assert result == ["long_queue", "influencer_hype", "fake_reviews"], f"实际: {result}"
    print("✅ 中文 avoidRisks 映射成功")


def test_cn_photo_need_mapping():
    """中文 photoNeed 映射"""
    from services.llm_interface import _map_cn_enum, PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS
    assert _map_cn_enum("无", PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS) == "none"
    assert _map_cn_enum("不需要", PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS) == "none"
    assert _map_cn_enum("重要", PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS) == "important"
    assert _map_cn_enum("必须", PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS) == "must"
    print("✅ 中文 photoNeed 映射成功")


def test_cn_risk_tolerance_mapping():
    """中文 riskTolerance 映射"""
    from services.llm_interface import _map_cn_enum, RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES
    assert _map_cn_enum("低", RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES) == "low"
    assert _map_cn_enum("不想踩雷", RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES) == "low"
    assert _map_cn_enum("中", RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES) == "medium"
    assert _map_cn_enum("高", RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES) == "high"
    print("✅ 中文 riskTolerance 映射成功")


# ============================================================
# 3. _normalize_llm_intent 宽容测试
# ============================================================

def test_normalize_missing_fields_get_defaults():
    """少字段时补默认值，不 fallback"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {
        "scene": "date",
        # 缺少 budgetMax, partySize, priorityAspects 等
    }
    result = _normalize_llm_intent(parsed)
    assert result["scene"] == "date"
    assert result["budgetMax"] is None  # 缺失时为 None，不是 200
    assert result["partySize"] == 2  # 默认值
    assert result["priorityAspects"] == ["taste"]  # 空列表回退为 ["taste"]
    assert result["photoNeed"] == "none"
    assert result["riskTolerance"] == "medium"
    assert result["needsDishAdvice"] is True
    assert result["needsPlanB"] is True
    assert result["wantsLocal"] is False
    assert result["distanceConcerned"] is False
    assert result["conflictPoints"] == []
    print("✅ 少字段补默认值成功")


def test_normalize_cn_enum_values():
    """中文枚举值在 normalize 中自动映射"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {
        "scene": "约会",
        "priorityAspects": ["味道", "环境"],
        "avoidRisks": ["排队", "网红溢价"],
        "photoNeed": "重要",
        "riskTolerance": "低",
    }
    result = _normalize_llm_intent(parsed)
    assert result["scene"] == "date", f"scene 应为 date，实际为 {result['scene']}"
    assert "taste" in result["priorityAspects"], f"priorityAspects 应含 taste，实际为 {result['priorityAspects']}"
    assert "environment" in result["priorityAspects"]
    assert "long_queue" in result["avoidRisks"]
    assert "influencer_hype" in result["avoidRisks"]
    assert result["photoNeed"] == "important"
    assert result["riskTolerance"] == "low"
    print("✅ 中文枚举值 normalize 映射成功")


def test_normalize_budget_max_null():
    """budgetMax 为 null 时保留 None，不强制为 200"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {"scene": "casual", "budgetMax": None}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None
    print("✅ budgetMax=null 保留 None")


def test_normalize_budget_max_extreme():
    """budgetMax 极端值设为 None（超出合理范围，按未提预算处理）"""
    from services.llm_interface import _normalize_llm_intent
    # 过高 → None
    parsed = {"scene": "casual", "budgetMax": 99999}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None, f"budgetMax 极端过高应为 None，实际为 {result['budgetMax']}"

    # 过低 → None
    parsed = {"scene": "casual", "budgetMax": -100}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None, f"budgetMax 极端过低应为 None，实际为 {result['budgetMax']}"

    # 边界值 19 → None
    parsed = {"scene": "casual", "budgetMax": 19}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None

    # 边界值 20 → 20 (合法)
    parsed = {"scene": "casual", "budgetMax": 20}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] == 20

    # 边界值 2000 → 2000 (合法)
    parsed = {"scene": "casual", "budgetMax": 2000}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] == 2000

    # 边界值 2001 → None
    parsed = {"scene": "casual", "budgetMax": 2001}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None

    # 非数字字符串 → None
    parsed = {"scene": "casual", "budgetMax": "很贵"}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None  # 非数字视为未提及
    print("✅ budgetMax 极端值设为 None")


def test_normalize_snake_case_fields():
    """snake_case 字段自动映射为 camelCase"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {
        "scene": "date",
        "budget_max": 150,
        "party_size": 3,
        "priority_aspects": ["taste"],
        "avoid_risks": ["long_queue"],
        "wait_tolerance_minutes": 20,
        "distance_tolerance_minutes": 25,
        "photo_need": "nice_to_have",
        "risk_tolerance": "low",
        "diet_constraints": [],
        "tolerated_weaknesses": [],
        "conflict_points": [],
    }
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] == 150
    assert result["partySize"] == 3
    assert result["priorityAspects"] == ["taste"]
    assert result["avoidRisks"] == ["long_queue"]
    assert result["waitToleranceMinutes"] == 20
    assert result["distanceToleranceMinutes"] == 25
    assert result["photoNeed"] == "nice_to_have"
    assert result["riskTolerance"] == "low"
    print("✅ snake_case 字段映射成功")


# ============================================================
# 4. should_fallback_to_rule 宽容判断测试
# ============================================================

def test_fallback_tolerant_few_warnings():
    """少量 warnings 不 fallback"""
    from services.llm_interface import should_fallback_to_rule
    intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "budgetMax": 150,
        "llmWarnings": ["budgetMax 超出合理范围，已按未提预算处理"],
    }
    assert should_fallback_to_rule(intent) is False
    print("✅ 少量 warnings 不 fallback")


def test_fallback_tolerant_scene_fallback_only():
    """scene 被回退但 priorityAspects 正常不 fallback"""
    from services.llm_interface import should_fallback_to_rule
    intent = {
        "scene": "casual",
        "priorityAspects": ["taste"],
        "budgetMax": None,
        "llmWarnings": ["scene 值不在合法范围，已按默认处理"],
    }
    assert should_fallback_to_rule(intent) is False
    print("✅ scene 单独回退不 fallback")


def test_fallback_severe_many_warnings():
    """scene + priorityAspects 同时异常不再单独 fallback，只有 warnings 超过 15 条才 fallback"""
    from services.llm_interface import should_fallback_to_rule
    intent = {
        "scene": "casual",
        "priorityAspects": ["taste"],
        "budgetMax": None,
        "llmWarnings": [
            "scene 值不在合法范围，已按默认处理",
            "priorityAspects 过滤非法项: {'abc'}",
        ],
    }
    # 只有 2 条 warning 不应 fallback
    assert should_fallback_to_rule(intent) is False
    print("✅ 少量 warnings 即使 scene+priorities 异常也不 fallback")


def test_fallback_many_warnings():
    """warnings 超过 15 条 fallback"""
    from services.llm_interface import should_fallback_to_rule
    intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "llmWarnings": [f"warning_{i}" for i in range(16)],
    }
    assert should_fallback_to_rule(intent) is True
    print("✅ 超过 15 条 warnings fallback")


def test_fallback_fifteen_warnings_ok():
    """15 条 warnings 不 fallback（阈值为 15）"""
    from services.llm_interface import should_fallback_to_rule
    intent = {
        "scene": "date",
        "priorityAspects": ["taste"],
        "llmWarnings": [f"warning_{i}" for i in range(15)],
    }
    assert should_fallback_to_rule(intent) is False
    print("✅ 15 条 warnings 不 fallback（阈值 15）")


# ============================================================
# 5. Agent 集成测试 — LLM intent parsing 成功
# ============================================================

def test_llm_intent_parsing_success_no_severe_error():
    """LLM 成功时 agentTrace 不应显示'LLM 输出严重异常'"""
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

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
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # agentTrace 中不应有"严重异常"
        for trace_entry in result.get("agentTrace", []):
            if trace_entry.get("step") == "parse_intent":
                assert "严重异常" not in trace_entry.get("detail", ""), \
                    f"成功时不应有'严重异常'，detail: {trace_entry.get('detail')}"
                assert trace_entry.get("data", {}).get("fallback") is not True, \
                    "成功时 fallback 不应为 True"

        # llmParsed 应为 True
        assert result.get("llmParsed") is True, f"llmParsed 应为 True，实际为 {result.get('llmParsed')}"

    print("✅ LLM 成功时 agentTrace 无'严重异常'")


def test_llm_intent_parsing_fallback_with_reason():
    """LLM 失败时 fallback 有明确原因"""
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

        # 应 fallback 到 rule
        assert result["aiMode"] == "rule"
        assert result["llmParsed"] is False

        # llmWarnings 应有具体原因
        assert len(result["llmWarnings"]) > 0, "fallback 时应有 llmWarnings"

        # agentTrace 中 parse_intent 应有 fallback 原因
        parse_trace = None
        for trace_entry in result.get("agentTrace", []):
            if trace_entry.get("step") == "parse_intent":
                parse_trace = trace_entry
                break
        assert parse_trace is not None, "应有 parse_intent trace"
        # fallbackReason 可能在 trace 顶层或 data 中
        fallback_reason = parse_trace.get("fallbackReason") or parse_trace.get("data", {}).get("fallbackReason")
        assert fallback_reason is not None, \
            f"fallback 应有具体原因，trace: {parse_trace}"

    print("✅ LLM fallback 有明确原因")


def test_llm_parsed_field():
    """llmParsed 字段正确反映 LLM 解析状态"""
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # LLM 成功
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

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=mock_llm_intent), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))
        assert result["llmParsed"] is True

    # LLM 失败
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
        assert result["llmParsed"] is False

    print("✅ llmParsed 字段正确")


# ============================================================
# 6. call_llm_json response_format 降级测试
# ============================================================

def test_call_llm_json_response_format_fallback():
    """response_format 不兼容时降级为普通调用"""
    from services.llm_interface import call_llm_json

    # 第一次调用（带 response_format）抛异常，第二次调用成功
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '{"result": "ok"}'

    call_count = 0

    async def mock_create(**kwargs):
        nonlocal call_count
        call_count += 1
        if "response_format" in kwargs and call_count == 1:
            raise TypeError("Unsupported parameter: response_format")
        return mock_response

    mock_client = AsyncMock()
    mock_client.chat.completions.create = mock_create

    with patch("services.llm_interface.get_llm_client", return_value=mock_client), \
         patch("services.llm_interface.LLM_AVAILABLE", True):

        async def _test():
            result = await call_llm_json("system", "user")
            assert result == {"result": "ok"}, f"降级后应成功，实际: {result}"

        asyncio.run(_test())

    print("✅ response_format 降级调用成功")


# ============================================================
# 7. LLM 返回 markdown 包裹 JSON — call_llm_json 层面
# ============================================================

def test_call_llm_json_with_markdown_wrapped_json():
    """call_llm_json 能处理 LLM 返回 markdown 包裹的 JSON"""
    from services.llm_interface import call_llm_json

    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '```json\n{"scene": "date", "budgetMax": 150}\n```'

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("services.llm_interface.get_llm_client", return_value=mock_client), \
         patch("services.llm_interface.LLM_AVAILABLE", True):

        async def _test():
            result = await call_llm_json("system", "user")
            assert result["scene"] == "date"
            assert result["budgetMax"] == 150

        asyncio.run(_test())

    print("✅ call_llm_json 处理 markdown 包裹 JSON 成功")


def test_call_llm_json_with_surrounding_text():
    """call_llm_json 能处理前后有解释文字的 JSON"""
    from services.llm_interface import call_llm_json

    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '好的，以下是结果：\n{"scene": "friends", "budgetMax": 100}\n请参考。'

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("services.llm_interface.get_llm_client", return_value=mock_client), \
         patch("services.llm_interface.LLM_AVAILABLE", True):

        async def _test():
            result = await call_llm_json("system", "user")
            assert result["scene"] == "friends"
            assert result["budgetMax"] == 100

        asyncio.run(_test())

    print("✅ call_llm_json 处理前后解释文字 JSON 成功")


# ============================================================
# 8. /api/decide 旧字段不变
# ============================================================

def test_api_decide_old_fields_unchanged():
    """/api/decide 旧字段不变"""
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    from services.agent import MealDecisionAgent

    with patch.dict(os.environ, {"LLM_ENABLE": "false", "LLM_API_KEY": "", "LLM_MODE": "rule_only"}):
        from services import llm_interface
        import importlib
        importlib.reload(llm_interface)

        agent = MealDecisionAgent()
        result = asyncio.run(agent.decide_meal("约会，预算150", [], restaurants))

        # 旧字段应存在
        expected_old_fields = [
            "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
            "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
            "dishAdvice", "planB", "decisionReview", "explanation",
            "llmUsed", "aiMode", "llmUsedFor", "llmWarnings",
            "agentTrace", "dataDisclaimer", "counterfactualExplanations",
            "finalDecision", "waitWorthAdvice", "evidenceCards",
            "decisionStyleApplied", "groupCompromise",
        ]
        for field in expected_old_fields:
            assert field in result, f"旧字段 {field} 不存在"

    print("✅ /api/decide 旧字段不变")


# ============================================================
# 9. LLM_DEBUG 环境变量测试
# ============================================================

def test_llm_debug_env_var():
    """LLM_DEBUG 环境变量正确读取"""
    with patch.dict(os.environ, {"LLM_DEBUG": "true", "LLM_ENABLE": "false", "LLM_API_KEY": ""}):
        from services import llm_interface
        import importlib
        importlib.reload(llm_interface)
        assert llm_interface.LLM_DEBUG is True

    with patch.dict(os.environ, {"LLM_DEBUG": "false", "LLM_ENABLE": "false", "LLM_API_KEY": ""}):
        importlib.reload(llm_interface)
        assert llm_interface.LLM_DEBUG is False

    print("✅ LLM_DEBUG 环境变量正确读取")


# ============================================================
# 10. LLM 返回完全非 JSON 才 fallback
# ============================================================

def test_completely_non_json_fallback():
    """LLM 返回完全非 JSON 时 fallback"""
    from services.llm_interface import call_llm_json

    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = '我无法理解这个请求。'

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

    print("✅ 完全非 JSON 正确 fallback")


# ============================================================
# 11. LLM 返回少字段不 fallback — 完整流程测试
# ============================================================

def test_llm_partial_fields_no_fallback():
    """LLM 返回少字段，normalize 补默认值，不 fallback"""
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
        restaurants = json.load(f).get("restaurants", [])

    # LLM 只返回 scene，其他字段缺失
    partial_llm_intent = {
        "scene": "date",
        "llmWarnings": [],  # _normalize_llm_intent 会补其他默认值
    }

    # 需要经过 _normalize_llm_intent 处理后的完整结果
    from services.llm_interface import _normalize_llm_intent
    normalized = _normalize_llm_intent(partial_llm_intent)
    # 补上 llmWarnings
    partial_llm_intent_normalized = normalized

    with patch("services.llm_interface.is_llm_enabled", return_value=True), \
         patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.llm_interface._LLM_MODE", "intent_only"), \
         patch("services.agent.llm_parse_meal_intent", new_callable=AsyncMock, return_value=partial_llm_intent_normalized), \
         patch("services.agent.llm_extract_review_signals", new_callable=AsyncMock, return_value=None), \
         patch("services.agent.llm_generate_explanation", new_callable=AsyncMock, return_value=None):

        from services.agent import MealDecisionAgent
        agent = MealDecisionAgent()
        agent.llm_available = True
        agent.llm_mode = "intent_only"

        result = asyncio.run(agent.decide_meal("约会", [], restaurants))

        # 不应 fallback
        assert result["aiMode"] != "rule", "少字段不应 fallback 到 rule"
        assert result["llmParsed"] is True, "少字段 llmParsed 应为 True"
        # mealIntent 应有默认值
        assert result["mealIntent"]["scene"] == "date"
        assert result["mealIntent"]["partySize"] == 2  # 默认值

    print("✅ LLM 少字段不 fallback，补默认值成功")


# ============================================================
# 12. 新增测试：None 值不 fallback + 数字字符串转换
# ============================================================

def test_budget_max_null_no_fallback():
    """LLM 返回 budgetMax: null，不 fallback，budgetMax 保持 None"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {"scene": "date", "budgetMax": None}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None, f"budgetMax 应为 None，实际为 {result['budgetMax']}"
    assert "budgetMax" not in " ".join(result["llmWarnings"]), "budgetMax=None 不应有 warning"
    assert should_fallback_to_rule(result) is False
    print("✅ budgetMax=null 不 fallback，保持 None")


def test_wait_tolerance_null_no_fallback():
    """LLM 返回 waitToleranceMinutes: null，不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {"scene": "date", "waitToleranceMinutes": None}
    result = _normalize_llm_intent(parsed)
    assert result["waitToleranceMinutes"] is None
    assert should_fallback_to_rule(result) is False
    print("✅ waitToleranceMinutes=null 不 fallback")


def test_distance_tolerance_null_no_fallback():
    """LLM 返回 distanceToleranceMinutes: null，不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {"scene": "date", "distanceToleranceMinutes": None}
    result = _normalize_llm_intent(parsed)
    assert result["distanceToleranceMinutes"] is None
    assert should_fallback_to_rule(result) is False
    print("✅ distanceToleranceMinutes=null 不 fallback")


def test_missing_fields_fill_defaults_no_fallback():
    """LLM 少字段时，补默认值，不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {"scene": "date"}  # 只有 scene
    result = _normalize_llm_intent(parsed)
    assert result["scene"] == "date"
    assert result["budgetMax"] is None
    assert result["partySize"] == 2
    assert result["cuisinePreference"] == []
    assert result["dietConstraints"] == []
    assert result["priorityAspects"] == ["taste"]
    assert result["toleratedWeaknesses"] == []
    assert result["avoidRisks"] == []
    assert result["waitToleranceMinutes"] is None
    assert result["distanceToleranceMinutes"] is None
    assert result["photoNeed"] == "none"
    assert result["riskTolerance"] == "medium"
    assert result["needsDishAdvice"] is True
    assert result["needsPlanB"] is True
    assert result["needsPackageAdvice"] is False
    assert result["wantsLocal"] is False
    assert result["locationPreference"] is None
    assert result["distanceConcerned"] is False
    assert result["conflictPoints"] == []
    assert should_fallback_to_rule(result) is False
    print("✅ 少字段补默认值，不 fallback")


def test_budget_max_string_number_conversion():
    """LLM 返回 budgetMax: "150"，转换为 150"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {"scene": "casual", "budgetMax": "150"}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] == 150, f"budgetMax 应为 150，实际为 {result['budgetMax']}"
    # "人均150" 格式
    parsed2 = {"scene": "casual", "budgetMax": "人均150元"}
    result2 = _normalize_llm_intent(parsed2)
    assert result2["budgetMax"] == 150, f"budgetMax 应提取 150，实际为 {result2['budgetMax']}"
    print("✅ budgetMax 字符串数字转换成功")


def test_budget_max_illegal_string_no_fallback():
    """LLM 返回 budgetMax: "随便"，设为 None，但不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {"scene": "date", "budgetMax": "随便"}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None, f"budgetMax 应为 None，实际为 {result['budgetMax']}"
    # 应有轻微 warning，但不 fallback
    has_warning = any("budgetMax" in w for w in result["llmWarnings"])
    assert has_warning, "budgetMax 非法应有轻微 warning"
    assert should_fallback_to_rule(result) is False
    print("✅ budgetMax 非法字符串设为 None，不 fallback")


def test_completely_non_json_only_fallback():
    """LLM 返回完全非 JSON，才 fallback"""
    from services.llm_interface import extract_json_object
    # 完全非 JSON
    result, err = extract_json_object("今天天气真好，我想吃火锅")
    assert result is None
    assert err is not None
    print("✅ 完全非 JSON 正确 fallback")


def test_snake_case_none_values_no_fallback():
    """snake_case 字段值为 None 时不误判，不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {
        "budget_max": None,
        "wait_tolerance_minutes": None,
        "distance_tolerance_minutes": None,
        "risk_tolerance": None,
        "photo_need": None,
    }
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None
    assert result["waitToleranceMinutes"] is None
    assert result["distanceToleranceMinutes"] is None
    assert result["riskTolerance"] == "medium"  # None 映射为默认值
    assert result["photoNeed"] == "none"  # None 映射为默认值
    # 不应有 "None" 被当作非法字符串的 warning
    none_warnings = [w for w in result["llmWarnings"] if "None" in w]
    assert len(none_warnings) == 0, f"不应有 None 误判 warning: {none_warnings}"
    assert should_fallback_to_rule(result) is False
    print("✅ snake_case None 值不误判，不 fallback")


def test_all_nullable_fields_null_no_fallback():
    """所有可 null 字段均为 null 时不 fallback"""
    from services.llm_interface import _normalize_llm_intent, should_fallback_to_rule
    parsed = {
        "scene": "date",
        "budgetMax": None,
        "waitToleranceMinutes": None,
        "distanceToleranceMinutes": None,
        "locationPreference": None,
    }
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None
    assert result["waitToleranceMinutes"] is None
    assert result["distanceToleranceMinutes"] is None
    assert should_fallback_to_rule(result) is False
    print("✅ 所有可 null 字段为 null 不 fallback")


def test_wait_tolerance_string_number():
    """waitToleranceMinutes 数字字符串转换"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {"scene": "casual", "waitToleranceMinutes": "30"}
    result = _normalize_llm_intent(parsed)
    assert result["waitToleranceMinutes"] == 30
    print("✅ waitToleranceMinutes 字符串数字转换成功")


def test_distance_tolerance_string_number():
    """distanceToleranceMinutes 数字字符串转换"""
    from services.llm_interface import _normalize_llm_intent
    parsed = {"scene": "casual", "distanceToleranceMinutes": "25"}
    result = _normalize_llm_intent(parsed)
    assert result["distanceToleranceMinutes"] == 25
    print("✅ distanceToleranceMinutes 字符串数字转换成功")


def test_no_budget_default_200():
    """未提预算不能默认 200，必须保持 None"""
    from services.llm_interface import _normalize_llm_intent
    # 完全没有 budgetMax 字段
    parsed = {"scene": "date"}
    result = _normalize_llm_intent(parsed)
    assert result["budgetMax"] is None, f"未提预算应为 None，不是 200，实际为 {result['budgetMax']}"

    # budgetMax 显式为 null
    parsed2 = {"scene": "date", "budgetMax": None}
    result2 = _normalize_llm_intent(parsed2)
    assert result2["budgetMax"] is None

    # budgetMax 为非法字符串
    parsed3 = {"scene": "date", "budgetMax": "随便"}
    result3 = _normalize_llm_intent(parsed3)
    assert result3["budgetMax"] is None, "非法字符串也应为 None，不是 200"

    print("✅ 未提预算保持 None，不默认 200")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有 LLM intent parsing 可用性测试"""
    print("=" * 60)
    print("LLM Intent Parsing 可用性修复测试")
    print("=" * 60)

    print("\n--- 1. extract_json_object 测试 ---")
    test_extract_json_pure()
    test_extract_json_markdown_fence()
    test_extract_json_with_surrounding_text()
    test_extract_json_array_returns_first_object()
    test_extract_json_code_block_no_language()
    test_extract_json_trailing_comma()
    test_extract_json_empty_input()
    test_extract_json_non_json_text()
    test_extract_json_line_comments()

    print("\n--- 2. 中文枚举映射测试 ---")
    test_cn_scene_mapping()
    test_cn_priority_aspects_mapping()
    test_cn_avoid_risks_mapping()
    test_cn_photo_need_mapping()
    test_cn_risk_tolerance_mapping()

    print("\n--- 3. _normalize_llm_intent 宽容测试 ---")
    test_normalize_missing_fields_get_defaults()
    test_normalize_cn_enum_values()
    test_normalize_budget_max_null()
    test_normalize_budget_max_extreme()
    test_normalize_snake_case_fields()

    print("\n--- 4. should_fallback_to_rule 宽容判断测试 ---")
    test_fallback_tolerant_few_warnings()
    test_fallback_tolerant_scene_fallback_only()
    test_fallback_severe_many_warnings()
    test_fallback_many_warnings()
    test_fallback_fifteen_warnings_ok()

    print("\n--- 5. Agent 集成测试 ---")
    test_llm_intent_parsing_success_no_severe_error()
    test_llm_intent_parsing_fallback_with_reason()
    test_llm_parsed_field()

    print("\n--- 6. response_format 降级测试 ---")
    test_call_llm_json_response_format_fallback()

    print("\n--- 7. call_llm_json JSON 提取测试 ---")
    test_call_llm_json_with_markdown_wrapped_json()
    test_call_llm_json_with_surrounding_text()

    print("\n--- 8. /api/decide 旧字段不变 ---")
    test_api_decide_old_fields_unchanged()

    print("\n--- 9. LLM_DEBUG 环境变量测试 ---")
    test_llm_debug_env_var()

    print("\n--- 10. 完全非 JSON fallback ---")
    test_completely_non_json_fallback()

    print("\n--- 11. 少字段不 fallback ---")
    test_llm_partial_fields_no_fallback()

    print("\n--- 12. None 值不 fallback + 数字字符串转换 ---")
    test_budget_max_null_no_fallback()
    test_wait_tolerance_null_no_fallback()
    test_distance_tolerance_null_no_fallback()
    test_missing_fields_fill_defaults_no_fallback()
    test_budget_max_string_number_conversion()
    test_budget_max_illegal_string_no_fallback()
    test_completely_non_json_only_fallback()
    test_snake_case_none_values_no_fallback()
    test_all_nullable_fields_null_no_fallback()
    test_wait_tolerance_string_number()
    test_distance_tolerance_string_number()
    test_no_budget_default_200()

    print("\n" + "=" * 60)
    print("🎉 所有 LLM Intent Parsing 可用性修复测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
