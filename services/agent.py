# -*- coding: utf-8 -*-
"""
MealDecisionAgent 主流程模块 —— agent.py

将所有子模块串联为统一的 Agent 决策流程。
核心定位：饭局决策 Copilot 不是替代平台评分，而是在平台评分之上增加一层 AI 决策解释能力。

Agent 工具链：
1. IntentParsingTool   — parse_meal_intent    — 解析用户自然语言，生成饭局画像
2. SignalExtractionTool — extract_shop_signals — 抽取餐厅结构化信号
3. WeightProfileTool   — build_weight_profile — 根据画像动态生成权重
4. ScoringTool         — score_restaurant     — 统一算法评分（LLM 不直接决定排名）
5. RankingTool         — rank_restaurants     — 双榜排序（平台评分榜 + 饭局决策榜）
6. ReviewTool          — review_decision      — 硬约束复核
7. DishAdviceTool      — generate_dish_advice — 点菜建议
8. PlanBTool           — generate_plan_b      — 备选方案
9. ExplanationTool     — generate_*_explanation — 排序变化解释 + 全局解释 + 首选推荐解释

LLM 在 Agent 中的边界：
- 可以解析需求（IntentParsingTool 的 LLM 增强）
- 可以辅助抽取评论信号（SignalExtractionTool 的 LLM 增强，仅 full 模式）
- 可以生成解释（ExplanationTool 的 LLM 增强，仅 full 模式）
- 不能直接决定最终排名（排名必须来自 ScoringTool + RankingTool 的统一算法）

原则：
- 不允许针对某几个示例输入写死结果
- 不允许根据目标答案反推规则
- 所有推荐结果必须来自画像 + 信号 + 权重 + 统一算法 + 风险复核
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional

from .intent_parser import build_meal_intent_display, parse_meal_intent, validate_meal_intent
from .signal_extractor import extract_shop_signals
from .weight_profile import build_weight_profile
from .scorer import score_restaurant, rank_restaurants
from .explainer import (
    generate_restaurant_explanation,
    generate_why_ranking_changed,
    generate_decision_explanation,
)
from .dish_advisor import generate_dish_advice
from .plan_b import generate_plan_b
from .reviewer import review_decision
from .counterfactual import generate_counterfactuals
from .decision_maker import generate_final_decision, generate_final_decision_text
from .wait_advisor import generate_wait_worth_advice
from .wait_strategy import generate_wait_strategy_advice
from .evidence_cards import generate_evidence_cards
from .group_compromise import generate_group_compromise
from .decision_route import generate_decision_route
from .group_fairness import generate_group_fairness_ledger
from .action_timeline import generate_action_timeline
from .constraint_conflict import generate_constraint_conflict_analysis
from .constraint_engine import build_constraint_profile, build_constraint_satisfaction
from .decision_style import (
    validate_decision_style,
    build_decision_style_applied,
    infer_decision_style_from_input,
    infer_decision_style_from_tags,
)
from .llm_interface import (
    is_llm_enabled,
    get_llm_mode,
    get_ai_mode_label,
    llm_parse_meal_intent,
    llm_extract_review_signals,
    llm_generate_explanation,
    should_fallback_to_rule,
    LLM_DEBUG,
)


# ============================================================
# 数据合规声明
# ============================================================

DATA_DISCLAIMER = (
    "⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，"
    "不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。"
    "真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、"
    "用户授权反馈和真实时间序列数据。"
)


# ============================================================
# Agent 工具注册表 — 明确标记每个子模块为 Agent Tool
# ============================================================

AGENT_TOOLS: dict[str, dict[str, str]] = {
    "IntentParsingTool": {
        "module": "services.intent_parser",
        "function": "parse_meal_intent",
        "description": "解析用户自然语言和标签，生成结构化饭局画像（mealIntent）",
        "llm_enhanced": "是（intent_only / full 模式下 LLM 辅助解析）",
    },
    "SignalExtractionTool": {
        "module": "services.signal_extractor",
        "function": "extract_shop_signals",
        "description": "从餐厅数据中抽取结构化信号（口味/环境/风险/趋势等）",
        "llm_enhanced": "是（full 模式下 LLM 评论信号增强，仅 Top-K）",
    },
    "WeightProfileTool": {
        "module": "services.weight_profile",
        "function": "build_weight_profile",
        "description": "根据 mealIntent 动态生成 15 维权重和调权解释",
        "llm_enhanced": "否",
    },
    "ScoringTool": {
        "module": "services.scorer",
        "function": "score_restaurant",
        "description": "统一算法评分：加权求和 + 优先维度放大 + 风险扣分 + 约束分级",
        "llm_enhanced": "否（LLM 不直接决定评分和排名）",
    },
    "RankingTool": {
        "module": "services.scorer",
        "function": "rank_restaurants",
        "description": "双榜排序：平台评分榜 + 饭局决策榜，输出降级高分店",
        "llm_enhanced": "否",
    },
    "ReviewTool": {
        "module": "services.reviewer",
        "function": "review_decision",
        "description": "硬约束复核：检查首选是否违反用户明确约束",
        "llm_enhanced": "否",
    },
    "DishAdviceTool": {
        "module": "services.dish_advisor",
        "function": "generate_dish_advice",
        "description": "点菜建议：推荐菜/慎点菜/饮食约束提醒/预算组合/套餐/点菜策略",
        "llm_enhanced": "否",
    },
    "PlanBTool": {
        "module": "services.plan_b",
        "function": "generate_plan_b",
        "description": "备选方案：硬约束过滤 + 差异化 + 个性化触发条件",
        "llm_enhanced": "否",
    },
    "ExplanationTool": {
        "module": "services.explainer",
        "function": "generate_*_explanation",
        "description": "解释生成：首选推荐理由 + 排序变化解释 + 全局建议",
        "llm_enhanced": "是（full 模式下 LLM 增强解释）",
    },
    "DecisionMakerTool": {
        "module": "services.decision_maker",
        "function": "generate_final_decision",
        "description": "纠结终结器：从已有结果推导最终决策建议（取舍 + 拍板）",
        "llm_enhanced": "否",
    },
    "WaitAdvisorTool": {
        "module": "services.wait_advisor",
        "function": "generate_wait_worth_advice",
        "description": "等位建议：基于用户画像和餐厅等位风险推导值不值得等",
        "llm_enhanced": "否",
    },
    "EvidenceCardsTool": {
        "module": "services.evidence_cards",
        "function": "generate_evidence_cards",
        "description": "证据卡片：从已有数据提炼结构化证据，提升推荐可信度",
        "llm_enhanced": "否",
    },
    "DecisionStyleTool": {
        "module": "services.decision_style",
        "function": "apply_decision_style_to_weights",
        "description": "决策风格辅助调权：根据用户风格偏好微调 weightProfile",
        "llm_enhanced": "否",
    },
    "GroupCompromiseTool": {
        "module": "services.group_compromise",
        "function": "generate_group_compromise",
        "description": "多人折中推荐：推导多人饭局的共同约束、冲突点和折中策略",
        "llm_enhanced": "否",
    },
    "DecisionRouteTool": {
        "module": "services.decision_route",
        "function": "generate_decision_route",
        "description": "备选路线：基于已有决策结果生成 A/B/C 可执行路线",
        "llm_enhanced": "否",
    },
    "GroupFairnessTool": {
        "module": "services.group_fairness",
        "function": "generate_group_fairness_ledger",
        "description": "多人妥协账本：说明每类需求被保障了什么、妥协了什么",
        "llm_enhanced": "否",
    },
    "ActionTimelineTool": {
        "module": "services.action_timeline",
        "function": "generate_action_timeline",
        "description": "行动时间线：把选哪家、最多等多久、什么时候换转成行动步骤",
        "llm_enhanced": "否",
    },
}


# ============================================================
# AgentContext — Agent 上下文对象
# ============================================================

@dataclass
class AgentContext:
    """
    饭局决策 Agent 的上下文对象。

    记录每一步的输入、中间结果和 LLM 状态，供后续步骤和调试使用。
    所有工具模块共享此上下文，确保工具链一致性。
    """

    # ---- 输入 ----
    user_input: str = ""
    selected_tags: list[Any] = field(default_factory=list)
    decision_style: str = "balanced"

    # ---- 中间结果 ----
    meal_intent: Optional[dict] = None
    shop_signals: list[dict] = field(default_factory=list)
    weight_profile: Optional[dict] = None
    scored_restaurants: list[dict] = field(default_factory=list)
    platform_ranking: list[dict] = field(default_factory=list)
    decision_ranking: list[dict] = field(default_factory=list)
    downgraded_high_score_shops: list[dict] = field(default_factory=list)
    pre_review: Optional[dict] = None
    decision_review: Optional[dict] = None
    top_restaurant: Optional[dict] = None
    dish_advice: Optional[dict] = None
    plan_b: Optional[dict] = None
    top_recommendation: Optional[dict] = None
    why_ranking_changed: str = ""
    explanation: Optional[dict] = None
    llm_explanation: Optional[str] = None
    llm_used: bool = False

    # ---- LLM 状态 ----
    llm_status: dict = field(default_factory=lambda: {
        "llmUsedFor": [],
        "llmWarnings": [],
        "llmActuallyUsed": False,
        "intentFromCache": False,
    })

    # ---- timing ----
    timing: dict = field(default_factory=lambda: {
        "totalMs": 0,
        "intentParsingMs": 0,
        "rankingMs": 0,
    })

    # ---- trace —— 记录每一步的执行信息 ----
    trace: list[dict] = field(default_factory=list)

    def add_trace(
        self,
        step: str,
        detail: str,
        *,
        used_tool: str = "",
        input_summary: str = "",
        output_summary: str = "",
        fallback: str = "",
        duration_ms: int = 0,
        data: Optional[dict] = None,
    ) -> None:
        """
        记录一步 trace。

        Args:
            step: 步骤标识，如 "parse_intent"、"extract_signals" 等
            detail: 步骤详情描述（人类可读）
            used_tool: 使用的 Agent 工具名，如 "IntentParsingTool"
            input_summary: 该步骤的输入摘要
            output_summary: 该步骤的输出摘要
            fallback: 如果发生了 fallback，记录回退到什么
            duration_ms: 该步骤耗时（毫秒）
            data: 其他动态字段
        """
        entry: dict = {
            "step": step,
            "detail": detail,
            "timestamp": time.time(),
        }
        # 只在非空时添加增强字段，保持向后兼容
        if used_tool:
            entry["usedTool"] = used_tool
        if input_summary:
            entry["inputSummary"] = input_summary
        if output_summary:
            entry["outputSummary"] = output_summary
        if fallback:
            entry["fallback"] = fallback
        if duration_ms >= 0 and used_tool:  # 有工具的步骤才记录耗时
            entry["durationMs"] = duration_ms
        if data:
            entry.update(data)
        self.trace.append(entry)


# ============================================================
# MealDecisionAgent
# ============================================================

class MealDecisionAgent:
    """
    饭局决策 Agent。

    设计原则：
    - 单主 Agent 编排多个工具模块，不需要多 Agent 协作
    - LLM 只负责自然语言理解、信号抽取和解释增强，不直接决定排名
    - 通过 AgentContext 保存中间状态，确保工具链一致性
    - 通过 agentTrace 暴露决策链路，可审计可解释
    - LLM 失败时自动 fallback 到规则模式，保证结果可用
    """

    def __init__(self):
        self.llm_available = is_llm_enabled()
        self.llm_mode = get_llm_mode()

    async def decide(
        self,
        user_input: str,
        selected_tags: list[Any],
        restaurants: list[dict],
        decision_style: str = "balanced",
    ) -> dict:
        """
        饭局决策主流程（Agent decide）。

        Args:
            user_input: 用户自然语言输入
            selected_tags: 用户选择的标签列表
            restaurants: 餐厅数据列表
            decision_style: 决策风格，默认 "balanced"

        Returns:
            完整决策结果字典
        """
        # 校验并规范化 decisionStyle
        validated_style = validate_decision_style(decision_style)
        ctx = AgentContext(user_input=user_input, selected_tags=selected_tags, decision_style=validated_style)
        ctx.add_trace("start", f"开始决策，用户输入: {user_input[:50]}",
                      input_summary=f"input='{user_input[:30]}', tags={len(selected_tags)}")

        # ---- 计时开始 ----
        t_start = time.time()
        t_intent_start = time.time()

        # ============================================================
        # Step 1: parse_intent (IntentParsingTool)
        # ============================================================
        meal_intent = None
        if self.llm_available and self.llm_mode != "rule_only":
            meal_intent = await self._parse_intent_with_llm(ctx, user_input, selected_tags)

        if meal_intent is None:
            t0 = time.time()
            meal_intent = parse_meal_intent(user_input, selected_tags)
            dur = int((time.time() - t0) * 1000)
            ctx.add_trace("parse_intent", "规则解析完成",
                          used_tool="IntentParsingTool",
                          input_summary=f"input='{user_input[:30]}'",
                          output_summary=f"scene={meal_intent.get('scene')}, priorities={meal_intent.get('priorityAspects', [])}",
                          duration_ms=dur,
                          data={"source": "rule", "scene": meal_intent.get("scene"), "has_tags": bool(selected_tags)})

        meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)
        meal_intent_display = build_meal_intent_display(meal_intent)
        ctx.meal_intent = meal_intent
        intent_parsing_ms = int((time.time() - t_intent_start) * 1000)

        # ---- 决策风格合并逻辑 ----
        # 优先级：请求体显式 decisionStyle > 标签/自然语言推断 > balanced
        if validated_style == "balanced" and meal_intent.get("inferredDecisionStyle"):
            validated_style = meal_intent["inferredDecisionStyle"]
        ctx.decision_style = validated_style

        # ============================================================
        # Step 2: extract_signals (SignalExtractionTool)
        # ============================================================
        t0 = time.time()
        shop_signals = [extract_shop_signals(r) for r in restaurants]
        ctx.shop_signals = shop_signals
        dur_signals = int((time.time() - t0) * 1000)
        ctx.add_trace("extract_signals", f"已为 {len(restaurants)} 家餐厅抽取基础信号（规则）",
                      used_tool="SignalExtractionTool",
                      input_summary=f"{len(restaurants)} 家餐厅",
                      output_summary=f"{len(shop_signals)} 组信号",
                      duration_ms=dur_signals,
                      data={"total": len(restaurants), "llm_enhanced": 0})

        # ============================================================
        # Step 3: build_weights (WeightProfileTool)
        # ============================================================
        t0 = time.time()
        weight_profile = build_weight_profile(meal_intent, decision_style=validated_style)
        ctx.weight_profile = weight_profile
        dur_weights = int((time.time() - t0) * 1000)
        top_weights = dict(sorted(weight_profile["weights"].items(), key=lambda x: x[1], reverse=True)[:5])
        ctx.add_trace("build_weights", "动态权重生成完成",
                      used_tool="WeightProfileTool",
                      input_summary=f"scene={meal_intent.get('scene')}, priorities={meal_intent.get('priorityAspects', [])}",
                      output_summary=f"top_weights={list(top_weights.keys())}",
                      duration_ms=dur_weights,
                      data={"top_weights": top_weights})

        # ============================================================
        # Step 4 & 5: score_and_rank (ScoringTool + RankingTool)
        # ============================================================
        t0 = time.time()
        rank_result = rank_restaurants(restaurants, meal_intent, weight_profile, precomputed_signals=shop_signals)

        # ---- LLM 评论信号增强：仅对 Top-K（Top 10），仅 full 模式 ----
        llm_signal_enhanced_count = 0
        if self.llm_available and self.llm_mode == "full":
            llm_signal_enhanced_count = await self._enhance_signals_with_llm(ctx, rank_result, restaurants, shop_signals)

            # 如果有 LLM 信号增强，重新排序
            if llm_signal_enhanced_count > 0:
                rank_result = rank_restaurants(restaurants, meal_intent, weight_profile, precomputed_signals=shop_signals)
                ctx.add_trace("llm_signal_enhance", f"LLM 评论信号增强完成，Top-{llm_signal_enhanced_count} 家重新排序",
                              used_tool="SignalExtractionTool",
                              input_summary=f"Top-{llm_signal_enhanced_count} 餐厅评论",
                              output_summary="信号已合并，重新排序",
                              data={"llm_enhanced": llm_signal_enhanced_count})

        dur_rank = int((time.time() - t0) * 1000)

        # 将评分结果存入 context
        ctx.scored_restaurants = rank_result.get("allScored", [])
        ctx.platform_ranking = rank_result["platformRanking"]
        ctx.decision_ranking = rank_result["decisionRanking"]
        ctx.downgraded_high_score_shops = rank_result["downgradedHighScoreShops"]

        top_decision_name = (
            rank_result["decisionRanking"][0]["restaurant"].get("name", "")
            if rank_result["decisionRanking"] else "无"
        )
        ctx.add_trace("score_and_rank", "评分排序完成",
                      used_tool="ScoringTool+RankingTool",
                      input_summary=f"{len(restaurants)} 家餐厅, scene={meal_intent.get('scene')}",
                      output_summary=f"top_decision={top_decision_name}, downgraded={len(rank_result['downgradedHighScoreShops'])}",
                      duration_ms=dur_rank,
                      data={"top_decision": top_decision_name, "downgraded_count": len(rank_result["downgradedHighScoreShops"])})

        # ============================================================
        # Step 5.5: counterfactual_explanations (CounterfactualTool)
        # 反事实解释：通过改变 mealIntent → 重新 build_weight_profile → 重新 score_restaurant
        # ============================================================
        t0 = time.time()
        counterfactual_explanations = generate_counterfactuals(
            base_meal_intent=meal_intent,
            restaurants=restaurants,
            current_decision_ranking=rank_result["decisionRanking"],
            precomputed_signals=shop_signals,
        )
        dur_cf = int((time.time() - t0) * 1000)
        ctx.add_trace("counterfactual", f"反事实解释生成完成，{len(counterfactual_explanations)} 个场景",
                      used_tool="CounterfactualTool",
                      input_summary=f"scene={meal_intent.get('scene')}",
                      output_summary=f"{len(counterfactual_explanations)} scenarios",
                      duration_ms=dur_cf)

        # ============================================================
        # Step 6: review_decision (ReviewTool — 预审)
        # ============================================================
        t0 = time.time()
        review_input = {
            "decisionRanking": rank_result["decisionRanking"],
            "downgradedHighScoreShops": rank_result["downgradedHighScoreShops"],
            "planB": None,
        }
        pre_review = review_decision(review_input, meal_intent)
        ctx.pre_review = pre_review
        dur_review = int((time.time() - t0) * 1000)
        failed_checks = [c["name"] for c in pre_review.get("checks", []) if not c.get("passed", True)]
        ctx.add_trace("review_decision", f"预审完成，通过: {pre_review.get('passed', False)}",
                      used_tool="ReviewTool",
                      input_summary=f"top={top_decision_name}",
                      output_summary=f"passed={pre_review.get('passed', False)}, failed={len(failed_checks)}",
                      duration_ms=dur_review,
                      data={"failed_checks": failed_checks})

        # ============================================================
        # Step 7: generate_dish_advice (DishAdviceTool)
        # ============================================================
        t0 = time.time()
        top_restaurant = (
            rank_result["decisionRanking"][0]["restaurant"]
            if rank_result["decisionRanking"] else None
        )
        ctx.top_restaurant = top_restaurant

        if top_restaurant:
            dish_advice = generate_dish_advice(top_restaurant, meal_intent)
        else:
            dish_advice = {
                "restaurantId": "",
                "restaurantName": "",
                "recommendedDishes": [],
                "riskyDishes": [],
                "dietWarnings": [],
                "budgetCombo": None,
                "recommendedPackage": None,
                "orderingStrategy": "",
            }
        ctx.dish_advice = dish_advice
        dur_dish = int((time.time() - t0) * 1000)

        dish_trace_data: dict = {
            "recommendedCount": len(dish_advice.get("recommendedDishes", [])),
            "riskyCount": len(dish_advice.get("riskyDishes", [])),
            "dietWarningsCount": len(dish_advice.get("dietWarnings", [])),
            "hasBudgetCombo": dish_advice.get("budgetCombo") is not None,
            "hasPackage": dish_advice.get("recommendedPackage") is not None,
        }
        ctx.add_trace("dish_advice", "点菜建议生成完成（融合饭局画像）",
                      used_tool="DishAdviceTool",
                      input_summary=f"restaurant={top_restaurant.get('name', '') if top_restaurant else '无'}, diet={meal_intent.get('dietConstraints', [])}",
                      output_summary=f"recommended={dish_trace_data['recommendedCount']}, risky={dish_trace_data['riskyCount']}",
                      duration_ms=dur_dish,
                      data=dish_trace_data)

        # ============================================================
        # Step 8: generate_plan_b (PlanBTool)
        # ============================================================
        t0 = time.time()
        if top_restaurant and meal_intent.get("needsPlanB", True):
            candidates = [
                sr["restaurant"]
                for sr in rank_result.get("candidateScored", rank_result.get("allScored", []))
                if sr.get("restaurant", {}).get("id") != top_restaurant.get("id")
            ]
            plan_b = generate_plan_b(
                top_restaurant, candidates, meal_intent,
                all_scored=rank_result.get("candidateScored", rank_result.get("allScored", [])),
            )
        else:
            plan_b = None
        ctx.plan_b = plan_b
        dur_planb = int((time.time() - t0) * 1000)
        planb_name = plan_b.get("restaurant", {}).get("name", "") if plan_b else "无"
        ctx.add_trace("plan_b", f"Plan B 生成: {plan_b is not None}",
                      used_tool="PlanBTool",
                      input_summary=f"top={top_restaurant.get('name', '') if top_restaurant else '无'}, candidates={len(rank_result['decisionRanking']) - 1}",
                      output_summary=f"plan_b={planb_name}",
                      duration_ms=dur_planb)

        # ============================================================
        # Step 9: generate_explanation (ExplanationTool)
        # ============================================================
        t0 = time.time()
        if top_restaurant:
            # 从 allScored 中获取完整 scoreResult（含 decisionScore, scoreBreakdown 等）
            top_sr = None
            for sr in rank_result.get("allScored", []):
                if sr["restaurant"].get("id") == top_restaurant.get("id"):
                    top_sr = sr["scoreResult"]
                    break
            top_recommendation = generate_restaurant_explanation(top_restaurant, meal_intent, score_result=top_sr)
        else:
            top_recommendation = {
                "restaurantId": "",
                "restaurantName": "",
                "recommendationReasons": [],
                "riskWarnings": [],
                "recentTrendSummary": "",
                "dishAdviceSummary": "",
                "intentMatchScore": 0,
                "oneLiner": "无合适推荐",
            }
        ctx.top_recommendation = top_recommendation

        # 排序变化解释
        why_ranking_changed = generate_why_ranking_changed(
            rank_result["downgradedHighScoreShops"],
            meal_intent,
            top_recommendation,
        )
        ctx.why_ranking_changed = why_ranking_changed

        # 全局决策解释
        explanation = generate_decision_explanation(
            meal_intent,
            rank_result["downgradedHighScoreShops"],
            top_recommendation,
            plan_b,
        )
        ctx.explanation = explanation

        # 尝试 LLM 增强解释（仅 full 模式）
        llm_explanation = None
        if self.llm_available and self.llm_mode == "full":
            llm_explanation = await self._generate_llm_explanation(ctx, meal_intent, top_recommendation, rank_result)

        ctx.llm_explanation = llm_explanation
        ctx.llm_used = ctx.llm_status["llmActuallyUsed"]

        dur_explanation = int((time.time() - t0) * 1000)
        ctx.add_trace("explanation", "解释生成完成",
                      used_tool="ExplanationTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}, downgraded={len(rank_result['downgradedHighScoreShops'])}",
                      output_summary=f"whyChanged={len(why_ranking_changed)}chars, llmExplanation={'yes' if llm_explanation else 'no'}",
                      duration_ms=dur_explanation)

        # ============================================================
        # Step 10: final_review (ReviewTool — 最终审查)
        # ============================================================
        t0 = time.time()
        review_input["planB"] = plan_b
        decision_review = review_decision(review_input, meal_intent)
        ctx.decision_review = decision_review

        # 复核不通过时，生成降级建议
        downgrade_suggestions: list[str] = []
        if not decision_review.get("passed", True):
            failed_final_checks = [
                c["name"] for c in decision_review.get("checks", [])
                if not c.get("passed", True)
            ]
            if ctx.decision_ranking and len(ctx.decision_ranking) >= 2:
                second = ctx.decision_ranking[1]
                downgrade_suggestions.append(
                    f"首选未通过 {', '.join(failed_final_checks)} 检查，"
                    f"建议考虑排名第二的「{second['restaurant'].get('name', '')}」"
                )
            dur_final = int((time.time() - t0) * 1000)
            ctx.add_trace("final_review", "最终审查未通过，已生成降级建议",
                          used_tool="ReviewTool",
                          input_summary=f"top={top_recommendation.get('restaurantName', '')}, planB={planb_name}",
                          output_summary=f"passed=false, failed={failed_final_checks}",
                          duration_ms=dur_final,
                          data={"failed_checks": failed_final_checks, "suggestions": downgrade_suggestions})
        else:
            dur_final = int((time.time() - t0) * 1000)
            ctx.add_trace("final_review", "最终审查通过",
                          used_tool="ReviewTool",
                          input_summary=f"top={top_recommendation.get('restaurantName', '')}, planB={planb_name}",
                          output_summary="passed=true",
                          duration_ms=dur_final)

        # ============================================================
        # Step 10.5: finalDecision + waitWorthAdvice (DecisionMakerTool + WaitAdvisorTool)
        # 必须在 decision_review 生成之后调用
        # ============================================================
        t0 = time.time()
        final_decision = generate_final_decision(
            top_recommendation=top_recommendation,
            meal_intent=meal_intent,
            weight_profile=weight_profile,
            decision_ranking=rank_result["decisionRanking"],
            dish_advice=dish_advice,
            plan_b=plan_b,
            decision_review=decision_review,
        )
        wait_worth_advice = generate_wait_worth_advice(
            top_recommendation=top_recommendation,
            meal_intent=meal_intent,
            plan_b=plan_b,
            decision_ranking=rank_result["decisionRanking"],
        )
        wait_strategy_advice = generate_wait_strategy_advice(
            top_recommendation=top_recommendation,
            meal_intent=meal_intent,
            wait_worth_advice=wait_worth_advice,
            plan_b=plan_b,
            decision_ranking=rank_result["decisionRanking"],
        )
        dur_decision = int((time.time() - t0) * 1000)
        ctx.add_trace("final_decision", "纠结终结器 + 等位建议生成完成",
                      used_tool="DecisionMakerTool+WaitAdvisorTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}",
                      output_summary=f"decision={final_decision.get('decision', '')[:30]}, worthWaiting={wait_worth_advice.get('worthWaiting')}",
                      duration_ms=dur_decision)

        # ============================================================
        # Step 10.6: evidenceCards (EvidenceCardsTool)
        # ============================================================
        t0 = time.time()
        evidence_cards = generate_evidence_cards(
            top_recommendation=top_recommendation,
            meal_intent=meal_intent,
            decision_ranking=rank_result["decisionRanking"],
            dish_advice=dish_advice,
            plan_b=plan_b,
            decision_review=decision_review,
            wait_worth_advice=wait_worth_advice,
            wait_strategy_advice=wait_strategy_advice,
            query=user_input,
        )
        dur_ec = int((time.time() - t0) * 1000)
        ctx.add_trace("evidence_cards", "证据卡片生成完成",
                      used_tool="EvidenceCardsTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}",
                      output_summary=f"rec={len(evidence_cards.get('recommendationEvidence', []))}, risk={len(evidence_cards.get('riskEvidence', []))}, reviews={len(evidence_cards.get('reviewEvidence', []))}",
                      duration_ms=dur_ec)

        # ============================================================
        # Step 10.7: groupCompromise (GroupCompromiseTool)
        # ============================================================
        t0 = time.time()
        group_compromise = generate_group_compromise(
            meal_intent=meal_intent,
            top_recommendation=top_recommendation,
            decision_ranking=rank_result["decisionRanking"],
            dish_advice=dish_advice,
        )
        dur_gc = int((time.time() - t0) * 1000)
        ctx.add_trace("group_compromise", "多人折中推荐生成完成",
                      used_tool="GroupCompromiseTool",
                      input_summary=f"partySize={meal_intent.get('partySize', 2)}, conflicts={len(meal_intent.get('conflictPoints', []))}",
                      output_summary=f"enabled={group_compromise.get('enabled')}, conflicts={len(group_compromise.get('conflicts', []))}",
                      duration_ms=dur_gc)

        # ============================================================
        # Step 10.8: decisionRoute (DecisionRouteTool)
        # A/B/C 备选路线：基于已有决策结果生成可执行路线
        # ============================================================
        t0 = time.time()
        decision_route = generate_decision_route(
            final_decision=final_decision,
            top_recommendation=top_recommendation,
            plan_b=plan_b,
            decision_ranking=rank_result["decisionRanking"],
            meal_intent=meal_intent,
            wait_worth_advice=wait_worth_advice,
        )
        dur_dr = int((time.time() - t0) * 1000)
        fallback_count = len(decision_route.get("fallbacks", []))
        ctx.add_trace("decision_route", "决策路线生成完成",
                      used_tool="DecisionRouteTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}, hasPlanB={plan_b is not None}",
                      output_summary=f"fallbacks={fallback_count}, summary={decision_route.get('routeSummary', '')[:50]}",
                      duration_ms=dur_dr)

        # ============================================================
        # Step 10.9: groupFairnessLedger (GroupFairnessTool)
        # 多人妥协账本：说明每类需求被保障了什么、妥协了什么
        # ============================================================
        t0 = time.time()
        group_fairness_ledger = generate_group_fairness_ledger(
            meal_intent=meal_intent,
            top_recommendation=top_recommendation,
            decision_ranking=rank_result["decisionRanking"],
            group_compromise=group_compromise,
        )
        dur_gf = int((time.time() - t0) * 1000)
        stakeholder_count = len(group_fairness_ledger.get("stakeholders", []))
        ctx.add_trace("group_fairness", "多人妥协账本生成完成",
                      used_tool="GroupFairnessTool",
                      input_summary=f"partySize={meal_intent.get('partySize', 2)}, gc_enabled={group_compromise.get('enabled')}",
                      output_summary=f"enabled={group_fairness_ledger.get('enabled')}, stakeholders={stakeholder_count}",
                      duration_ms=dur_gf)

        # ============================================================
        # Step 10.10: actionTimeline (ActionTimelineTool)
        # 行动时间线：把"选哪家、最多等多久、什么时候换"转成行动步骤
        # ============================================================
        t0 = time.time()
        action_timeline = generate_action_timeline(
            top_recommendation=top_recommendation,
            meal_intent=meal_intent,
            wait_worth_advice=wait_worth_advice,
            plan_b=plan_b,
            decision_route=decision_route,
            decision_ranking=rank_result["decisionRanking"],
        )
        dur_at = int((time.time() - t0) * 1000)
        step_count = len(action_timeline.get("steps", []))
        ctx.add_trace("action_timeline", "行动时间线生成完成",
                      used_tool="ActionTimelineTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}, maxWait={wait_worth_advice.get('maxSuggestedWaitMinutes', 0) if wait_worth_advice else 0}",
                      output_summary=f"steps={step_count}, cta={action_timeline.get('cta', '')[:50]}",
                      duration_ms=dur_at)

        # ============================================================
        # Step 10.11: constraintConflictAnalysis (ConstraintConflictTool)
        # Explanation-only aggregation. It reuses existing ranking and
        # decision artifacts, and does not change score or ranking.
        # ============================================================
        t0 = time.time()
        constraint_conflict_analysis = generate_constraint_conflict_analysis(
            meal_intent=meal_intent,
            weight_profile=weight_profile,
            decision_ranking=rank_result["decisionRanking"],
            platform_ranking=rank_result["platformRanking"],
            final_decision=final_decision,
            plan_b=plan_b,
            decision_route=decision_route,
            group_compromise=group_compromise,
            group_fairness_ledger=group_fairness_ledger,
            evidence_cards=evidence_cards,
            why_ranking_changed=why_ranking_changed,
        )
        dur_cc = int((time.time() - t0) * 1000)
        ctx.add_trace("constraint_conflict", "多约束冲突解释聚合",
                      used_tool="ConstraintConflictTool",
                      input_summary=f"top={top_recommendation.get('restaurantName', '')}, conflicts={len(constraint_conflict_analysis.get('conflicts', []))}",
                      output_summary=f"hasConflict={constraint_conflict_analysis.get('hasConflict')}",
                      duration_ms=dur_cc)

        # ============================================================
        # Step 11: build_response — 组装结果
        # ============================================================
        constraint_satisfaction = build_constraint_satisfaction(
            meal_intent=meal_intent,
            top_restaurant=top_restaurant,
            rank_result=rank_result,
        )
        final_decision_text = generate_final_decision_text(
            final_decision=final_decision,
            wait_worth_advice=wait_worth_advice,
            plan_b=plan_b,
            constraint_satisfaction=constraint_satisfaction,
        )

        t_end = time.time()
        total_ms = int((t_end - t_start) * 1000)
        ranking_ms = total_ms - intent_parsing_ms  # 近似

        ctx.timing = {
            "totalMs": total_ms,
            "intentParsingMs": intent_parsing_ms,
            "rankingMs": ranking_ms,
        }

        llm_used_for = ctx.llm_status["llmUsedFor"]
        llm_warnings = ctx.llm_status["llmWarnings"]
        llm_actually_used = ctx.llm_status["llmActuallyUsed"]

        # llmParsed: LLM 调用过且 intent_parsing 成功
        llm_parsed = llm_actually_used and "intent_parsing" in llm_used_for

        result = {
            "mealIntent": meal_intent,
            "mealIntentDisplay": meal_intent_display,
            "weightProfile": weight_profile,
            "platformRanking": rank_result["platformRanking"],
            "decisionRanking": rank_result["decisionRanking"],
            "downgradedHighScoreShops": rank_result["downgradedHighScoreShops"],
            "topRecommendation": top_recommendation,
            "whyRankingChanged": why_ranking_changed,
            "dishAdvice": dish_advice,
            "planB": plan_b,
            "decisionReview": decision_review,
            "explanation": explanation,
            "llmExplanation": llm_explanation,
            "llmUsed": llm_actually_used,
            "llmParsed": llm_parsed,
            "aiMode": get_ai_mode_label(llm_actually_used, llm_used_for),
            "llmUsedFor": llm_used_for,
            "llmWarnings": llm_warnings,
            "timing": ctx.timing,
            "agentTrace": ctx.trace,
            "downgradeSuggestions": downgrade_suggestions,
            "dataDisclaimer": DATA_DISCLAIMER,
            "counterfactualExplanations": counterfactual_explanations,
            "finalDecision": final_decision,
            "finalDecisionText": final_decision_text,
            "waitWorthAdvice": wait_worth_advice,
            "waitStrategyAdvice": wait_strategy_advice,
            "evidenceCards": evidence_cards,
            "decisionStyleApplied": build_decision_style_applied(validated_style),
            "groupCompromise": group_compromise,
            "decisionRoute": decision_route,
            "groupFairnessLedger": group_fairness_ledger,
            "actionTimeline": action_timeline,
            "constraintConflictAnalysis": constraint_conflict_analysis,
            "constraintSatisfaction": constraint_satisfaction,
            "candidateSetScope": rank_result.get("candidateSetScope", {}),
        }

        # LLM_DEBUG=true 时附加 llmRawPreview（从 agentTrace 中提取）
        if LLM_DEBUG:
            for trace_entry in ctx.trace:
                if trace_entry.get("step") == "parse_intent" and trace_entry.get("usedTool") == "IntentParsingTool":
                    debug_data = trace_entry.get("debug", {})
                    if debug_data.get("rawPreview"):
                        result["llmRawPreview"] = debug_data["rawPreview"][:500]
                        break

        return result

    # ============================================================
    # 兼容入口：保持 decide_meal 方法可用
    # ============================================================

    async def decide_meal(
        self,
        user_input: str,
        selected_tags: list[Any],
        restaurants: list[dict],
        decision_style: str = "balanced",
    ) -> dict:
        """
        饭局决策主流程（兼容入口，委托给 decide）。
        """
        return await self.decide(user_input, selected_tags, restaurants, decision_style=decision_style)

    # ============================================================
    # LLM 增强私有方法
    # ============================================================

    async def _parse_intent_with_llm(
        self,
        ctx: AgentContext,
        user_input: str,
        selected_tags: list[Any],
    ) -> Optional[dict]:
        """尝试 LLM 增强解析意图，失败则返回 None（fallback 到规则）。"""
        t0 = time.time()
        llm_debug_info = None  # 从 llm_parse_meal_intent 返回的调试信息

        try:
            llm_intent = await llm_parse_meal_intent(user_input, selected_tags)

            # 提取调试信息（如果存在）
            if llm_intent:
                llm_debug_info = llm_intent.pop("_llmDebug", None)
                if llm_intent.pop("_llmParseFailed", False):
                    llm_intent = None

            if not llm_intent:
                # LLM 返回 None — 记录 fallback 原因
                dur = int((time.time() - t0) * 1000)
                fallback_reason = "LLM 返回为空"
                if llm_debug_info and llm_debug_info.get("fallbackReason"):
                    fallback_reason = llm_debug_info["fallbackReason"]
                ctx.llm_status["llmWarnings"].append(f"LLM intent parsing fallback: {fallback_reason}")
                trace_data: dict = {
                    "source": "rule_fallback",
                    "fallback": True,
                    "fallbackReason": fallback_reason,
                }
                if LLM_DEBUG and llm_debug_info:
                    trace_data["debug"] = {
                        "rawPreview": llm_debug_info.get("rawPreview", "")[:500],
                        "parseError": fallback_reason,
                        "stage": "llm_call_or_parse",
                    }
                ctx.add_trace("parse_intent", f"LLM 返回可解析失败，已回退规则解析",
                              used_tool="IntentParsingTool",
                              input_summary=f"input='{user_input[:30]}'",
                              output_summary=f"fallback to rule: {fallback_reason[:80]}",
                              fallback="rule",
                              duration_ms=dur,
                              data=trace_data)
                return None

            # 检查是否来自缓存
            intent_from_cache = llm_intent.pop("_llmFromCache", False)
            ctx.llm_status["intentFromCache"] = intent_from_cache

            # 收集 LLM warnings
            ctx.llm_status["llmWarnings"].extend(llm_intent.get("llmWarnings", []))

            # 检查是否需要 fallback 到规则解析
            if should_fallback_to_rule(llm_intent):
                fallback_reason = "LLM intent 解析结果不可可靠修复（warnings 数量过多）"
                ctx.llm_status["llmWarnings"].append(f"{fallback_reason}，已回退到规则模式")
                dur = int((time.time() - t0) * 1000)
                trace_data = {
                    "source": "rule_fallback",
                    "fallback": True,
                    "fallbackReason": fallback_reason,
                    "llmWarnings": llm_intent.get("llmWarnings", []),
                }
                if LLM_DEBUG and llm_debug_info:
                    trace_data["debug"] = {
                        "rawPreview": llm_debug_info.get("rawPreview", "")[:500],
                        "parseError": fallback_reason,
                        "stage": "normalize",
                    }
                ctx.add_trace("parse_intent", "LLM intent 解析结果不可可靠修复，fallback 到规则",
                              used_tool="IntentParsingTool",
                              input_summary=f"input='{user_input[:30]}'",
                              output_summary="fallback to rule",
                              fallback="rule",
                              duration_ms=dur,
                              data=trace_data)
                return None

            # LLM + 规则合并
            rule_intent = parse_meal_intent(user_input, selected_tags)
            meal_intent = _merge_intents(rule_intent, llm_intent, user_input)
            ctx.llm_status["llmUsedFor"].append("intent_parsing")
            ctx.llm_status["llmActuallyUsed"] = True
            if intent_from_cache:
                ctx.llm_status["llmUsedFor"].append("intent_cache_hit")

            dur = int((time.time() - t0) * 1000)
            trace_data = {
                "source": "llm_merged",
                "fallback": False,
                "from_cache": intent_from_cache,
                "scene": meal_intent.get("scene"),
                "llmWarnings": llm_intent.get("llmWarnings", []),
            }
            if LLM_DEBUG and llm_debug_info:
                trace_data["debug"] = {
                    "rawPreview": llm_debug_info.get("rawPreview", "")[:500],
                    "durationMs": llm_debug_info.get("durationMs", dur),
                    "jsonExtracted": llm_debug_info.get("jsonExtracted", True),
                    "normalizeOk": llm_debug_info.get("normalizeOk", True),
                }
            ctx.add_trace("parse_intent", "LLM + 规则合并解析成功" + ("（缓存命中）" if intent_from_cache else ""),
                          used_tool="IntentParsingTool",
                          input_summary=f"input='{user_input[:30]}'",
                          output_summary=f"scene={meal_intent.get('scene')}, priorities={meal_intent.get('priorityAspects', [])}",
                          duration_ms=dur,
                          data=trace_data)
            return meal_intent

        except Exception as e:
            fallback_reason = f"LLM 画像解析调用异常: {str(e)[:100]}"
            ctx.llm_status["llmWarnings"].append(f"{fallback_reason}，已回退到规则模式")
            dur = int((time.time() - t0) * 1000)
            trace_data = {
                "source": "rule_fallback",
                "fallback": True,
                "fallbackReason": fallback_reason,
            }
            if LLM_DEBUG:
                trace_data["debug"] = {
                    "parseError": str(e)[:200],
                    "stage": "exception",
                }
            ctx.add_trace("parse_intent", f"LLM 解析失败，fallback 到规则: {e}",
                          used_tool="IntentParsingTool",
                          input_summary=f"input='{user_input[:30]}'",
                          output_summary="fallback to rule",
                          fallback="rule",
                          duration_ms=dur,
                          data=trace_data)
            return None

    async def _enhance_signals_with_llm(
        self,
        ctx: AgentContext,
        rank_result: dict,
        restaurants: list[dict],
        shop_signals: list[dict],
    ) -> int:
        """LLM 评论信号增强，仅对 Top-K（Top 10），仅 full 模式。返回增强数量。"""
        llm_signal_enhanced_count = 0
        top_k = rank_result.get("allScored", [])[:10]
        for sr in top_k:
            r = sr["restaurant"]
            try:
                reviews = r.get("reviews", [])
                if reviews:
                    llm_signals = await llm_extract_review_signals(reviews)
                    if llm_signals:
                        r_idx = next((i for i, rest in enumerate(restaurants) if rest.get("id") == r.get("id")), None)
                        if r_idx is not None and r_idx < len(shop_signals):
                            shop_signals[r_idx] = _merge_shop_signals(shop_signals[r_idx], llm_signals)
                            llm_signal_enhanced_count += 1
                            if "review_signal_extraction" not in ctx.llm_status["llmUsedFor"]:
                                ctx.llm_status["llmUsedFor"].append("review_signal_extraction")
                                ctx.llm_status["llmActuallyUsed"] = True
            except Exception:
                # LLM 信号提取失败不影响主流程
                pass
        return llm_signal_enhanced_count

    async def _generate_llm_explanation(
        self,
        ctx: AgentContext,
        meal_intent: dict,
        top_recommendation: dict,
        rank_result: dict,
    ) -> Optional[str]:
        """尝试 LLM 增强解释，仅 full 模式。失败返回 None。"""
        try:
            full_result_for_llm = {
                "mealIntent": meal_intent,
                "topRecommendation": top_recommendation,
                "downgradedHighScoreShops": rank_result["downgradedHighScoreShops"],
            }
            llm_explanation = await llm_generate_explanation(full_result_for_llm)
            if llm_explanation:
                ctx.llm_status["llmUsedFor"].append("explanation_generation")
                ctx.llm_status["llmActuallyUsed"] = True
            return llm_explanation
        except Exception as e:
            ctx.llm_status["llmWarnings"].append("LLM 解释生成失败，已回退到模板解释")
            ctx.add_trace("llm_explanation", f"LLM 解释生成失败: {e}",
                          used_tool="ExplanationTool",
                          fallback="template")
            return None


# ============================================================
# 兼容入口：保持 decide_meal 函数可用
# ============================================================

# 全局 Agent 实例
_agent = MealDecisionAgent()


async def decide_meal(
    user_input: str,
    selected_tags: list[Any],
    restaurants: list[dict],
    decision_style: str = "balanced",
) -> dict:
    """
    饭局决策主流程（兼容入口）。

    内部委托给 MealDecisionAgent 实例。
    """
    return await _agent.decide_meal(user_input, selected_tags, restaurants, decision_style=decision_style)


# ============================================================
# 内部辅助函数
# ============================================================

def _merge_intents(rule_intent: dict, llm_intent: dict, raw_user_input: str | None = None) -> dict:
    """
    合并规则解析和 LLM 解析结果。
    规则解析为基础，LLM 结果覆盖和补充。

    合并策略：
    - 列表字段：合并去重
    - 数值字段：取 LLM 值（但有安全边界校验）
    - 其他字段：LLM 有值则用 LLM 的
    """
    merged = dict(rule_intent)

    # Protect rule-parsed budget range from LLM overwrite.
    # If the rule parser identified a clear budget range (budgetIntent="range"
    # with concrete min/max), and the LLM returns a vaguer intent like
    # "flexible"/"no_limit"/"unknown", keep the rule-parsed range.
    rule_budget_intent = rule_intent.get("budgetIntent")
    if rule_budget_intent == "range" and rule_intent.get("budgetMax") is not None and rule_intent.get("budgetMin") is not None:
        llm_budget_intent = llm_intent.get("budgetIntent")
        if llm_budget_intent in {"flexible", "no_limit", "unknown", "value_first"}:
            # Keep rule-parsed range values and intent
            merged["budgetMax"] = rule_intent["budgetMax"]
            merged["budgetMin"] = rule_intent["budgetMin"]
            merged["budgetTarget"] = rule_intent.get("budgetTarget")
            merged["budgetRange"] = rule_intent.get("budgetRange", {"min": rule_intent["budgetMin"], "max": rule_intent["budgetMax"]})
            merged["budgetIntent"] = "range"
            merged["budgetFlexibility"] = rule_intent.get("budgetFlexibility", "medium")
            merged["priceSensitivity"] = rule_intent.get("priceSensitivity", "medium")

    # 数值字段：LLM 优先，但需安全校验
    _SAFE_RANGES = {
        "budgetMax": (10, 5000),
        "budgetMin": (10, 5000),
        "budgetTarget": (10, 5000),
        "partySize": (1, 50),
        "waitToleranceMinutes": (0, 300),
        "distanceToleranceMinutes": (0, 300),
    }
    for key in _SAFE_RANGES:
        if key in llm_intent and llm_intent[key] is not None:
            val = llm_intent[key]
            lo, hi = _SAFE_RANGES[key]
            if isinstance(val, (int, float)) and lo <= val <= hi:
                merged[key] = val
    # Only let LLM overwrite budgetRange if LLM actually provides concrete min/max
    if isinstance(llm_intent.get("budgetRange"), dict):
        llm_br = llm_intent["budgetRange"]
        if llm_br.get("min") is not None and llm_br.get("max") is not None:
            merged["budgetRange"] = llm_br

    # 字符串枚举字段：LLM 优先，但需在合法枚举内
    _VALID_ENUMS = {
        "scene": {"date", "family", "friends", "business", "solo",
                  "celebration", "casual", "late_night"},
        "photoNeed": {"none", "nice_to_have", "important", "must"},
        "riskTolerance": {"very_low", "low", "medium", "high"},
        "budgetFlexibility": {"high", "medium", "low", "unknown"},
        "priceSensitivity": {"low", "medium", "high"},
        "budgetIntent": {
            "strict_limit", "lower_bound", "target_around", "range",
            "flexible", "no_limit", "value_first", "premium_preferred", "unknown",
        },
        "tastePriorityLevel": {"dominant", "high", "medium", "unknown"},
        "decisionBurden": {"low_friction", "normal", "exploratory"},
        "diningTimingIntent": {"eat_now", "later_today", "planned", "flexible", "unknown"},
        "timeFlexibility": {"low", "medium", "high", "unknown"},
    }
    neutral_values = {
        "scene": {"casual"},
        "budgetFlexibility": {"unknown"},
        "priceSensitivity": {"medium"},
        "budgetIntent": {"unknown"},
        "tastePriorityLevel": {"unknown"},
        "decisionBurden": {"normal"},
        "diningTimingIntent": {"unknown"},
        "timeFlexibility": {"unknown"},
    }
    for key, valid_set in _VALID_ENUMS.items():
        if key in llm_intent and llm_intent[key] in valid_set:
            if llm_intent[key] in neutral_values.get(key, set()) and merged.get(key) not in neutral_values.get(key, set()):
                continue
            if (
                key == "budgetIntent"
                and merged.get("budgetMax") is not None
                and merged.get("budgetIntent") in {"strict_limit", "range"}
                and llm_intent[key] in {"value_first", "flexible", "no_limit"}
            ):
                continue
            # Also protect priceSensitivity/budgetFlexibility when rule parsed a concrete budget
            if (
                key in {"priceSensitivity", "budgetFlexibility"}
                and merged.get("budgetMax") is not None
                and merged.get("budgetIntent") in {"strict_limit", "range"}
                and llm_intent.get("budgetIntent") in {"flexible", "no_limit", "unknown"}
            ):
                continue
            merged[key] = llm_intent[key]

    # 列表字段：合并去重
    for key in ["priorityAspects", "avoidRisks", "toleratedWeaknesses", "dietConstraints",
                "cuisinePreference", "conflictPoints"]:
        rule_list = set(merged.get(key, []))
        llm_list = set(llm_intent.get(key, []))
        merged[key] = list(rule_list | llm_list)
    if merged.get("spicyTolerance") == "mild" and "no_spicy" not in (rule_intent.get("dietConstraints") or []):
        merged["dietConstraints"] = [d for d in merged.get("dietConstraints", []) if d != "no_spicy"]

    # 布尔字段
    for key in ["needsPlanB", "needsDishAdvice", "wantsLocal", "queueMitigationAccepted"]:
        if key in llm_intent and llm_intent[key] is not None:
            merged[key] = llm_intent[key]

    return validate_meal_intent(merged, raw_user_input)


def _merge_shop_signals(rule_signals: dict, llm_signals: dict) -> dict:
    """
    合并规则信号和 LLM 评论信号。

    合并策略：
    - 规则信号为基础（来自结构化数据，可靠）
    - LLM 信号为微调（来自评论语义理解，可能有噪声）
    - 每个信号维度取加权平均：规则权重 0.7，LLM 权重 0.3
    - LLM 信号如果含有 llmWarnings，则降低 LLM 权重到 0.1

    Args:
        rule_signals: 规则方法抽取的信号
        llm_signals: LLM 评论信号

    Returns:
        合并后的信号字典
    """
    merged = dict(rule_signals)

    llm_weight = 0.3
    if llm_signals.get("llmWarnings"):
        llm_weight = 0.1

    rule_weight = 1.0 - llm_weight

    signal_key_map = {
        "taste_signal": "taste_signal",
        "service_signal": "service_signal",
        "environment_signal": "environment_signal",
        "waiting_signal": "waiting_signal",
        "photo_signal": "photo_signal",
        "value_signal": "value_signal",
        "recent_trend_signal": "recent_trend_signal",
        "prepared_food_risk": "prepared_food_risk_signal",
        "influencer_hype_risk": "influencer_hype_risk_signal",
        "review_reliability_signal": "review_reliability_signal",
    }

    for llm_key, rule_key in signal_key_map.items():
        llm_val = llm_signals.get(llm_key)
        rule_val = merged.get(rule_key)

        if llm_val is not None and rule_val is not None:
            merged[rule_key] = round(rule_val * rule_weight + llm_val * llm_weight, 4)

    merged["llm_enhanced"] = True

    return merged
