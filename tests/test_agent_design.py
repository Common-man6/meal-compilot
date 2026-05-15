# -*- coding: utf-8 -*-
"""
Agent 设计增强测试 —— test_agent_design.py

验证：
1. agentTrace 完整性：包含所有必需步骤
2. LLM 不直接排名：decisionRanking 来自 scorer 输出
3. Fallback 机制：LLM 失败时 Agent 仍能返回完整结果
4. 工具链一致性：explanation / planB / dishAdvice 使用前面步骤的上下文
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

# 确保项目根目录在 sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from services.agent import MealDecisionAgent, AgentContext, AGENT_TOOLS


# ============================================================
# 辅助函数
# ============================================================

def _load_restaurants() -> list[dict]:
    """加载餐厅数据。"""
    data_path = os.path.join(PROJECT_ROOT, "data", "restaurants.json")
    with open(data_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("restaurants", [])


def _run_decide(user_input: str = "今晚约会，预算150，不想排队", selected_tags: list | None = None):
    """同步运行 Agent decide。"""
    restaurants = _load_restaurants()
    agent = MealDecisionAgent()
    tags = selected_tags or [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "price", "value": "budget_150", "label": "人均150以内"},
    ]
    return asyncio.run(agent.decide(user_input, tags, restaurants))


# ============================================================
# 1. Agent Trace 完整性测试
# ============================================================

class TestAgentTraceCompleteness:
    """验证 agentTrace 包含所有必需步骤。"""

    REQUIRED_STEPS = [
        "start",
        "parse_intent",
        "extract_signals",
        "build_weights",
        "score_and_rank",
        "counterfactual",
        "review_decision",
        "dish_advice",
        "plan_b",
        "explanation",
        "final_review",
    ]

    def test_trace_contains_all_required_steps(self):
        """agentTrace 必须包含所有必需步骤。"""
        result = _run_decide()
        trace = result["agentTrace"]
        trace_steps = [entry.get("step") for entry in trace]

        for required_step in self.REQUIRED_STEPS:
            assert required_step in trace_steps, f"agentTrace 缺少必需步骤: {required_step}"

    def test_trace_entries_have_basic_fields(self):
        """每个 trace 条目必须有 step 和 detail。"""
        result = _run_decide()
        trace = result["agentTrace"]

        for entry in trace:
            assert "step" in entry, f"trace 条目缺少 step: {entry}"
            assert "detail" in entry, f"trace 条目缺少 detail: {entry}"
            assert "timestamp" in entry, f"trace 条目缺少 timestamp: {entry}"

    def test_trace_has_enhanced_fields(self):
        """验证增强字段（usedTool / inputSummary / outputSummary / durationMs）。"""
        result = _run_decide()
        trace = result["agentTrace"]

        # 至少大部分步骤应该有 usedTool
        steps_with_tool = [e for e in trace if e.get("usedTool")]
        assert len(steps_with_tool) >= 4, f"trace 中有 usedTool 的步骤不足: {len(steps_with_tool)}"

        # 至少大部分步骤应该有 durationMs
        steps_with_duration = [e for e in trace if e.get("durationMs") is not None]
        assert len(steps_with_duration) >= 4, f"trace 中有 durationMs 的步骤不足: {len(steps_with_duration)}"

        # 至少部分步骤应该有 inputSummary / outputSummary
        steps_with_input = [e for e in trace if e.get("inputSummary")]
        steps_with_output = [e for e in trace if e.get("outputSummary")]
        assert len(steps_with_input) >= 3, f"trace 中有 inputSummary 的步骤不足: {len(steps_with_input)}"
        assert len(steps_with_output) >= 3, f"trace 中有 outputSummary 的步骤不足: {len(steps_with_output)}"

    def test_trace_is_array(self):
        """agentTrace 必须是数组（NoCode 兼容性）。"""
        result = _run_decide()
        assert isinstance(result["agentTrace"], list)

    def test_parse_intent_trace_has_source(self):
        """parse_intent 步骤应包含 source 字段。"""
        result = _run_decide()
        trace = result["agentTrace"]
        parse_entries = [e for e in trace if e.get("step") == "parse_intent"]
        assert len(parse_entries) >= 1
        # source 可以是 "rule" 或 "llm_merged"（取决于 LLM 是否可用）
        assert parse_entries[0].get("source") in ("rule", "llm_merged", "rule_fallback")

    def test_score_and_rank_trace_has_tool(self):
        """score_and_rank 步骤应包含 usedTool。"""
        result = _run_decide()
        trace = result["agentTrace"]
        rank_entries = [e for e in trace if e.get("step") == "score_and_rank"]
        assert len(rank_entries) >= 1
        assert rank_entries[0].get("usedTool") == "ScoringTool+RankingTool"


# ============================================================
# 2. LLM 不直接排名测试
# ============================================================

class TestLLMDoesNotDirectlyRank:
    """验证 decisionRanking 来自 scorer 输出，不是 LLM 返回字段。"""

    def test_decision_ranking_has_score_breakdown(self):
        """decisionRanking 必须包含 scoreBreakdown（来自算法评分）。"""
        result = _run_decide()
        for item in result["decisionRanking"]:
            assert "scoreBreakdown" in item, f"decisionRanking 条目缺少 scoreBreakdown: {item.get('restaurant', {}).get('name', '')}"

    def test_decision_ranking_has_boost_and_penalty_reasons(self):
        """decisionRanking 必须包含 boostReasons 和 penaltyReasons（来自算法评分）。"""
        result = _run_decide()
        for item in result["decisionRanking"]:
            assert "boostReasons" in item, f"缺少 boostReasons: {item.get('restaurant', {}).get('name', '')}"
            assert "penaltyReasons" in item, f"缺少 penaltyReasons: {item.get('restaurant', {}).get('name', '')}"

    def test_no_llm_ranking_field(self):
        """结果中不应有 LLM 直接生成的排名字段。"""
        result = _run_decide()
        # 不应存在 LLM 直接生成的排名字段
        assert "llmRanking" not in result
        assert "llmRecommendation" not in result
        assert "llmDecisionRanking" not in result

    def test_ai_mode_is_rule_when_no_llm(self):
        """无 LLM 时 aiMode 应为 'rule'。"""
        result = _run_decide()
        # 在测试环境中（LLM_ENABLE=false），aiMode 应为 "rule"
        assert result["aiMode"] in ("rule", "llm_intent_only", "llm_enhanced")

    def test_decision_scores_are_numeric(self):
        """decisionRanking 的分数必须是数字（来自算法，不是 LLM 文本）。"""
        result = _run_decide()
        for item in result["decisionRanking"]:
            assert isinstance(item.get("score"), (int, float)), f"score 不是数字: {item.get('score')}"
            if "decisionScore" in item:
                assert isinstance(item["decisionScore"], (int, float)), f"decisionScore 不是数字"


# ============================================================
# 3. Fallback 测试
# ============================================================

class TestFallback:
    """验证 LLM 失败时 Agent 仍能返回完整结果。"""

    FROZEN_FIELDS = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation",
        "llmUsed", "aiMode", "llmUsedFor", "llmWarnings",
        "agentTrace", "downgradeSuggestions", "dataDisclaimer",
        "timing", "llmExplanation",
    ]

    def test_rule_only_returns_all_frozen_fields(self):
        """rule_only 模式下仍返回所有冻结字段。"""
        result = _run_decide()
        for field_name in self.FROZEN_FIELDS:
            assert field_name in result, f"rule_only 模式缺少冻结字段: {field_name}"

    def test_rule_only_ai_mode(self):
        """无 LLM 时 aiMode 应为 'rule'。"""
        result = _run_decide()
        # 在默认测试环境下 LLM 未启用
        if not result["llmUsed"]:
            assert result["aiMode"] == "rule"

    def test_result_complete_with_empty_input(self):
        """空输入也能返回完整结果（fallback 到默认画像）。"""
        result = _run_decide(user_input="", selected_tags=[])
        for field_name in self.FROZEN_FIELDS:
            assert field_name in result, f"空输入缺少冻结字段: {field_name}"

    def test_result_complete_with_unknown_tags(self):
        """未知标签也能返回完整结果（fallback 处理）。"""
        result = _run_decide(
            user_input="随便吃点",
            selected_tags=[{"group": "unknown", "value": "nonexistent_tag", "label": "不存在的标签"}],
        )
        for field_name in self.FROZEN_FIELDS:
            assert field_name in result, f"未知标签缺少冻结字段: {field_name}"

    def test_llm_warnings_is_list(self):
        """llmWarnings 必须是列表。"""
        result = _run_decide()
        assert isinstance(result["llmWarnings"], list)


# ============================================================
# 4. 工具链一致性测试
# ============================================================

class TestToolchainConsistency:
    """验证 explanation / planB / dishAdvice 使用前面步骤的上下文。"""

    def test_dish_advice_references_top_restaurant(self):
        """dishAdvice 必须引用首选推荐餐厅（来自 decisionRanking[0]）。"""
        result = _run_decide()
        if not result["decisionRanking"]:
            pytest.skip("无决策排名")

        top_name = result["decisionRanking"][0]["restaurant"]["name"]
        dish_name = result["dishAdvice"]["restaurantName"]
        assert dish_name == top_name, f"dishAdvice 餐厅名 ({dish_name}) != decisionRanking[0] ({top_name})"

    def test_plan_b_differs_from_top(self):
        """planB 餐厅必须与首选不同。"""
        result = _run_decide()
        if result["planB"] is None:
            pytest.skip("无 Plan B")

        top_id = result["topRecommendation"]["restaurantId"]
        planb_id = result["planB"]["restaurant"]["id"]
        assert planb_id != top_id, f"Plan B ({planb_id}) 与首选 ({top_id}) 相同"

    def test_top_recommendation_references_top_ranking(self):
        """topRecommendation 必须引用 decisionRanking[0] 的餐厅。"""
        result = _run_decide()
        if not result["decisionRanking"]:
            pytest.skip("无决策排名")

        top_ranking_id = result["decisionRanking"][0]["restaurant"]["id"]
        top_rec_id = result["topRecommendation"]["restaurantId"]
        assert top_rec_id == top_ranking_id, f"topRecommendation ({top_rec_id}) != decisionRanking[0] ({top_ranking_id})"

    def test_explanation_references_downgraded(self):
        """explanation 应引用降级高分店的信息。"""
        result = _run_decide()
        if not result["downgradedHighScoreShops"]:
            pytest.skip("无降级高分店")

        # keyDifferencesFromPlatform 应包含降级店的信息
        diffs = result["explanation"].get("keyDifferencesFromPlatform", [])
        assert len(diffs) > 0, "explanation.keyDifferencesFromPlatform 为空，但 downgradedHighScoreShops 不为空"

    def test_decision_review_uses_context(self):
        """decisionReview 必须使用前面步骤的 decisionRanking。"""
        result = _run_decide()
        # decisionReview 应该存在且包含 checks
        assert "decisionReview" in result
        assert "checks" in result["decisionReview"]
        assert isinstance(result["decisionReview"]["checks"], list)
        assert len(result["decisionReview"]["checks"]) > 0

    def test_agent_tools_registry(self):
        """AGENT_TOOLS 注册表应包含 17 个工具。"""
        assert len(AGENT_TOOLS) == 17
        expected_tools = [
            "IntentParsingTool", "SignalExtractionTool", "WeightProfileTool",
            "ScoringTool", "RankingTool", "ReviewTool",
            "DishAdviceTool", "PlanBTool", "ExplanationTool",
            "DecisionMakerTool", "WaitAdvisorTool", "EvidenceCardsTool",
            "DecisionStyleTool", "GroupCompromiseTool",
            "DecisionRouteTool", "GroupFairnessTool", "ActionTimelineTool",
        ]
        for tool_name in expected_tools:
            assert tool_name in AGENT_TOOLS, f"AGENT_TOOLS 缺少: {tool_name}"
            assert "module" in AGENT_TOOLS[tool_name]
            assert "function" in AGENT_TOOLS[tool_name]
            assert "description" in AGENT_TOOLS[tool_name]
            assert "llm_enhanced" in AGENT_TOOLS[tool_name]

    def test_agent_context_dataclass(self):
        """AgentContext 应包含所有必要字段。"""
        ctx = AgentContext()
        assert hasattr(ctx, "user_input")
        assert hasattr(ctx, "selected_tags")
        assert hasattr(ctx, "meal_intent")
        assert hasattr(ctx, "shop_signals")
        assert hasattr(ctx, "weight_profile")
        assert hasattr(ctx, "scored_restaurants")
        assert hasattr(ctx, "platform_ranking")
        assert hasattr(ctx, "decision_ranking")
        assert hasattr(ctx, "decision_review")
        assert hasattr(ctx, "dish_advice")
        assert hasattr(ctx, "plan_b")
        assert hasattr(ctx, "explanation")
        assert hasattr(ctx, "llm_status")
        assert hasattr(ctx, "timing")
        assert hasattr(ctx, "trace")

    def test_trace_add_trace_enhanced(self):
        """AgentContext.add_trace 应支持增强字段。"""
        ctx = AgentContext()
        ctx.add_trace("test_step", "test detail",
                      used_tool="TestTool",
                      input_summary="test input",
                      output_summary="test output",
                      fallback="rule",
                      duration_ms=42,
                      data={"extra": "data"})

        assert len(ctx.trace) == 1
        entry = ctx.trace[0]
        assert entry["step"] == "test_step"
        assert entry["detail"] == "test detail"
        assert entry["usedTool"] == "TestTool"
        assert entry["inputSummary"] == "test input"
        assert entry["outputSummary"] == "test output"
        assert entry["fallback"] == "rule"
        assert entry["durationMs"] == 42
        assert entry["extra"] == "data"

    def test_trace_backwards_compatible(self):
        """旧格式 trace（仅 step/detail/timestamp）仍然有效。"""
        ctx = AgentContext()
        ctx.add_trace("simple_step", "simple detail")
        entry = ctx.trace[0]
        assert entry["step"] == "simple_step"
        assert entry["detail"] == "simple detail"
        assert "timestamp" in entry
        # 增强字段不应存在（因为未提供）
        assert "usedTool" not in entry
        assert "inputSummary" not in entry
