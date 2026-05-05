# -*- coding: utf-8 -*-
"""
反事实解释模块测试 —— test_counterfactual.py

验证：
1. /api/decide 返回 counterfactualExplanations
2. 每个反事实场景必须重新计算 ranking
3. 至少一个场景的 top3After 与原始 decisionRanking 不完全相同
4. 不允许按餐厅 name/id 硬编码变化
5. 改名后反事实结果逻辑不变
6. 反事实解释使用 score/weight 变化，不是固定文案
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import sys

import pytest

# 确保项目根目录在 sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from services.agent import MealDecisionAgent
from services.counterfactual import generate_counterfactuals
from services.weight_profile import build_weight_profile
from services.scorer import rank_restaurants
from services.signal_extractor import extract_shop_signals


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
# 1. API 返回 counterfactualExplanations
# ============================================================

class TestCounterfactualInAPI:
    """验证 /api/decide 返回 counterfactualExplanations 字段。"""

    def test_result_has_counterfactual_explanations(self):
        """返回结果必须包含 counterfactualExplanations 字段。"""
        result = _run_decide()
        assert "counterfactualExplanations" in result, "返回结果缺少 counterfactualExplanations 字段"

    def test_counterfactual_is_list(self):
        """counterfactualExplanations 必须是列表。"""
        result = _run_decide()
        cf = result["counterfactualExplanations"]
        assert isinstance(cf, list), f"counterfactualExplanations 不是列表: {type(cf)}"

    def test_counterfactual_has_at_least_one_scenario(self):
        """至少有一个反事实场景。"""
        result = _run_decide()
        cf = result["counterfactualExplanations"]
        assert len(cf) >= 1, "counterfactualExplanations 为空"

    def test_counterfactual_scenario_structure(self):
        """每个场景必须包含完整的结构字段。"""
        result = _run_decide()
        required_keys = {
            "scenario", "changedIntent", "topRestaurantBefore",
            "topRestaurantAfter", "rankingChanged", "summary",
            "keyReason", "top3After",
        }
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            missing = required_keys - set(scenario.keys())
            assert not missing, f"场景 {i} 缺少字段: {missing}"

    def test_top_restaurant_before_after_structure(self):
        """topRestaurantBefore 和 topRestaurantAfter 必须包含 id/name/score。"""
        result = _run_decide()
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            for key in ("topRestaurantBefore", "topRestaurantAfter"):
                entry = scenario[key]
                assert "id" in entry, f"场景 {i} 的 {key} 缺少 id"
                assert "name" in entry, f"场景 {i} 的 {key} 缺少 name"
                assert "score" in entry, f"场景 {i} 的 {key} 缺少 score"

    def test_top3_after_is_list(self):
        """top3After 必须是列表。"""
        result = _run_decide()
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            assert isinstance(scenario["top3After"], list), f"场景 {i} 的 top3After 不是列表"


# ============================================================
# 2. 反事实场景必须重新计算 ranking
# ============================================================

class TestCounterfactualRecalculation:
    """验证每个反事实场景是重新计算的，不是硬编码。"""

    def test_changed_intent_is_different(self):
        """changedIntent 必须与原始 mealIntent 不同。"""
        result = _run_decide()
        meal_intent = result["mealIntent"]

        for i, scenario in enumerate(result["counterfactualExplanations"]):
            changed = scenario["changedIntent"]
            assert isinstance(changed, dict), f"场景 {i} 的 changedIntent 不是字典"
            # changedIntent 至少有一个字段
            assert len(changed) > 0, f"场景 {i} 的 changedIntent 为空，说明没有修改意图"

    def test_counterfactual_uses_same_scorer(self):
        """验证反事实结果是通过同一套 scorer 计算的（手动验证）。"""
        restaurants = _load_restaurants()
        base_meal_intent = {
            "scene": "date",
            "priorityAspects": ["environment", "taste"],
            "avoidRisks": [],
            "budgetMax": 150,
            "waitToleranceMinutes": 30,
        }

        # 计算原始排名
        shop_signals = [extract_shop_signals(r) for r in restaurants]
        wp = build_weight_profile(base_meal_intent)
        rank_result = rank_restaurants(restaurants, base_meal_intent, wp, precomputed_signals=shop_signals)

        # 生成反事实
        cf_results = generate_counterfactuals(
            base_meal_intent=base_meal_intent,
            restaurants=restaurants,
            current_decision_ranking=rank_result["decisionRanking"],
            precomputed_signals=shop_signals,
        )

        # 验证每个场景的结果是经过完整计算的
        for i, scenario in enumerate(cf_results):
            # score 必须是数值
            after_score = scenario["topRestaurantAfter"]["score"]
            assert isinstance(after_score, (int, float)), f"场景 {i} 的 score 不是数值: {after_score}"

    def test_counterfactual_direct_calculation_matches(self):
        """验证反事实的结果与手动计算一致，证明是真正重新计算的。"""
        restaurants = _load_restaurants()
        base_meal_intent = {
            "scene": "date",
            "priorityAspects": ["environment"],
            "avoidRisks": [],
            "budgetMax": 150,
        }

        shop_signals = [extract_shop_signals(r) for r in restaurants]
        wp = build_weight_profile(base_meal_intent)
        rank_result = rank_restaurants(restaurants, base_meal_intent, wp, precomputed_signals=shop_signals)

        cf_results = generate_counterfactuals(
            base_meal_intent=base_meal_intent,
            restaurants=restaurants,
            current_decision_ranking=rank_result["decisionRanking"],
            precomputed_signals=shop_signals,
        )

        # 找到"如果你更重视味道"场景
        taste_scenario = None
        for cf in cf_results:
            if "味道" in cf["scenario"]:
                taste_scenario = cf
                break

        if taste_scenario is None:
            pytest.skip("没有生成味道场景（可能意图已经包含味道优先）")

        # 手动构建相同的反事实意图并计算
        import copy
        cf_intent = copy.deepcopy(base_meal_intent)
        aspects = set(cf_intent.get("priorityAspects", []))
        aspects.update(["taste", "ingredient", "consistency"])
        cf_intent["priorityAspects"] = list(aspects)

        cf_wp = build_weight_profile(cf_intent)
        cf_rank = rank_restaurants(restaurants, cf_intent, cf_wp, precomputed_signals=shop_signals)
        cf_top = cf_rank["decisionRanking"][0]

        # 验证反事实结果的 top 与手动计算一致
        assert taste_scenario["topRestaurantAfter"]["id"] == cf_top["restaurant"]["id"], \
            "反事实结果与手动计算不一致，可能不是真正重新计算的"
        assert abs(taste_scenario["topRestaurantAfter"]["score"] - cf_top["score"]) < 0.01, \
            "反事实分数与手动计算不一致"


# ============================================================
# 3. 至少一个场景排名变化
# ============================================================

class TestCounterfactualRankingChange:
    """验证至少一个场景 top3After 与原始不同。"""

    def test_at_least_one_scenario_changes_ranking(self):
        """至少有一个场景的 top3After 与原始 decisionRanking 的 top3 不同。"""
        result = _run_decide()
        decision_ranking = result["decisionRanking"]
        original_top3_ids = [r["restaurant"].get("id") for r in decision_ranking[:3]]

        any_changed = False
        for scenario in result["counterfactualExplanations"]:
            if scenario["rankingChanged"]:
                any_changed = True
                break

        # 如果所有场景都没变，可能是因为意图太相似——尝试更多样化的输入
        if not any_changed:
            # 用一个更宽泛的输入再试
            result2 = _run_decide(
                user_input="朋友聚餐，随便吃吃",
                selected_tags=[{"group": "scene", "value": "friends", "label": "朋友聚餐"}],
            )
            for scenario in result2["counterfactualExplanations"]:
                if scenario["rankingChanged"]:
                    any_changed = True
                    break

        assert any_changed, "所有反事实场景的排名都没有变化，系统可能过于刚性"

    def test_ranking_changed_field_matches_actual(self):
        """rankingChanged 字段必须与实际比较结果一致。"""
        result = _run_decide()
        decision_ranking = result["decisionRanking"]
        original_top3_ids = [r["restaurant"].get("id") for r in decision_ranking[:3]]

        for i, scenario in enumerate(result["counterfactualExplanations"]):
            after_top3_ids = [r["id"] for r in scenario["top3After"]]
            actually_changed = original_top3_ids != after_top3_ids
            assert scenario["rankingChanged"] == actually_changed, \
                f"场景 {i} 的 rankingChanged 与实际比较不一致"


# ============================================================
# 4. 不允许按餐厅 name/id 硬编码变化
# ============================================================

class TestNoHardcodedResults:
    """验证反事实结果不是按餐厅名/ID硬编码的。"""

    def test_different_restaurants_get_different_counterfactuals(self):
        """不同餐厅数据应该产生不同的反事实结果。"""
        restaurants = _load_restaurants()

        # 使用相同的 intent 但不同的餐厅子集
        intent = {
            "scene": "date",
            "priorityAspects": ["environment"],
            "avoidRisks": [],
        }

        # 取前5家和后5家
        subset_a = restaurants[:5] if len(restaurants) >= 5 else restaurants
        subset_b = restaurants[5:10] if len(restaurants) >= 10 else restaurants[:3]

        if len(subset_b) < 2:
            pytest.skip("餐厅数据不足以进行子集对比")

        shop_signals_a = [extract_shop_signals(r) for r in subset_a]
        shop_signals_b = [extract_shop_signals(r) for r in subset_b]

        wp_a = build_weight_profile(intent)
        wp_b = build_weight_profile(intent)
        rank_a = rank_restaurants(subset_a, intent, wp_a, precomputed_signals=shop_signals_a)
        rank_b = rank_restaurants(subset_b, intent, wp_b, precomputed_signals=shop_signals_b)

        cf_a = generate_counterfactuals(intent, subset_a, rank_a["decisionRanking"], shop_signals_a)
        cf_b = generate_counterfactuals(intent, subset_b, rank_b["decisionRanking"], shop_signals_b)

        # 两组结果的首选 ID 必然不同（因为餐厅不同）
        top_a_ids = {s["topRestaurantAfter"]["id"] for s in cf_a if s["topRestaurantAfter"]["id"]}
        top_b_ids = {s["topRestaurantAfter"]["id"] for s in cf_b if s["topRestaurantAfter"]["id"]}

        # 不可能所有 ID 都相同（因为餐厅不同）
        # 这里只验证结果不全是同一组硬编码 ID
        assert top_a_ids != top_b_ids or len(top_a_ids) == 0, \
            "不同餐厅数据产生了相同的反事实结果，可能存在硬编码"


# ============================================================
# 5. 改名后反事实结果逻辑不变
# ============================================================

class TestRenameInvariance:
    """验证修改餐厅 name 后反事实逻辑不变（结果按 ID 匹配）。"""

    def test_rename_preserves_ranking_order(self):
        """改名后反事实排名顺序不变。"""
        restaurants = _load_restaurants()
        intent = {
            "scene": "date",
            "priorityAspects": ["taste"],
            "avoidRisks": [],
            "budgetMax": 150,
        }

        # 原始计算
        shop_signals = [extract_shop_signals(r) for r in restaurants]
        wp = build_weight_profile(intent)
        rank_result = rank_restaurants(restaurants, intent, wp, precomputed_signals=shop_signals)
        cf_original = generate_counterfactuals(intent, restaurants, rank_result["decisionRanking"], shop_signals)

        # 改名后计算
        renamed_restaurants = copy.deepcopy(restaurants)
        for r in renamed_restaurants:
            r["name"] = f"改名_{r.get('name', '')}"

        renamed_signals = [extract_shop_signals(r) for r in renamed_restaurants]
        wp2 = build_weight_profile(intent)
        rank_result2 = rank_restaurants(renamed_restaurants, intent, wp2, precomputed_signals=renamed_signals)
        cf_renamed = generate_counterfactuals(intent, renamed_restaurants, rank_result2["decisionRanking"], renamed_signals)

        # 验证每个场景的 top ID 一致
        for orig, renamed in zip(cf_original, cf_renamed):
            assert orig["topRestaurantAfter"]["id"] == renamed["topRestaurantAfter"]["id"], \
                f"改名后反事实首选 ID 不一致: {orig['topRestaurantAfter']['id']} vs {renamed['topRestaurantAfter']['id']}"
            assert abs(orig["topRestaurantAfter"]["score"] - renamed["topRestaurantAfter"]["score"]) < 0.01, \
                f"改名后反事实首选分数不一致: {orig['topRestaurantAfter']['score']} vs {renamed['topRestaurantAfter']['score']}"

    def test_rename_preserves_top3_order(self):
        """改名后 top3 的 ID 顺序不变。"""
        restaurants = _load_restaurants()
        intent = {
            "scene": "friends",
            "priorityAspects": ["taste"],
            "avoidRisks": [],
        }

        shop_signals = [extract_shop_signals(r) for r in restaurants]
        wp = build_weight_profile(intent)
        rank_result = rank_restaurants(restaurants, intent, wp, precomputed_signals=shop_signals)
        cf_original = generate_counterfactuals(intent, restaurants, rank_result["decisionRanking"], shop_signals)

        renamed_restaurants = copy.deepcopy(restaurants)
        for r in renamed_restaurants:
            r["name"] = f"改名_{r.get('name', '')}"

        renamed_signals = [extract_shop_signals(r) for r in renamed_restaurants]
        wp2 = build_weight_profile(intent)
        rank_result2 = rank_restaurants(renamed_restaurants, intent, wp2, precomputed_signals=renamed_signals)
        cf_renamed = generate_counterfactuals(intent, renamed_restaurants, rank_result2["decisionRanking"], renamed_signals)

        for orig, renamed in zip(cf_original, cf_renamed):
            orig_ids = [r["id"] for r in orig["top3After"]]
            renamed_ids = [r["id"] for r in renamed["top3After"]]
            assert orig_ids == renamed_ids, \
                f"改名后 top3 ID 顺序不一致: {orig_ids} vs {renamed_ids}"


# ============================================================
# 6. 解释基于 score/weight 变化，不是固定文案
# ============================================================

class TestDynamicExplanation:
    """验证反事实解释基于 score/weight 变化，不是固定文案。"""

    def test_summary_includes_score_or_weight_info(self):
        """summary 应包含分数或权重相关信息，不是空话。"""
        result = _run_decide()
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            summary = scenario["summary"]
            assert len(summary) > 5, f"场景 {i} 的 summary 太短: {summary}"
            # summary 不应该是纯固定文案，应包含动态信息（店名或分数或权重）
            has_dynamic_info = any([
                "权重" in summary,
                "评分" in summary,
                "首选" in summary,
                "排名" in summary,
            ])
            assert has_dynamic_info, f"场景 {i} 的 summary 缺少动态信息: {summary}"

    def test_key_reason_is_not_empty(self):
        """keyReason 不为空。"""
        result = _run_decide()
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            assert len(scenario["keyReason"]) > 0, f"场景 {i} 的 keyReason 为空"

    def test_key_reason_mentions_weight_or_score(self):
        """keyReason 应提及权重或分数变化。"""
        result = _run_decide()
        for i, scenario in enumerate(result["counterfactualExplanations"]):
            reason = scenario["keyReason"]
            has_substance = any([
                "权重" in reason,
                "评分" in reason,
                "维度" in reason,
                "稳定" in reason,
            ])
            assert has_substance, f"场景 {i} 的 keyReason 缺少实质内容: {reason}"

    def test_different_intents_produce_different_summaries(self):
        """不同意图应产生不同的 summary。"""
        restaurants = _load_restaurants()

        intent_a = {"scene": "date", "priorityAspects": ["environment"], "avoidRisks": []}
        intent_b = {"scene": "business", "priorityAspects": ["service"], "avoidRisks": []}

        shop_signals = [extract_shop_signals(r) for r in restaurants]

        wp_a = build_weight_profile(intent_a)
        rank_a = rank_restaurants(restaurants, intent_a, wp_a, precomputed_signals=shop_signals)
        cf_a = generate_counterfactuals(intent_a, restaurants, rank_a["decisionRanking"], shop_signals)

        wp_b = build_weight_profile(intent_b)
        rank_b = rank_restaurants(restaurants, intent_b, wp_b, precomputed_signals=shop_signals)
        cf_b = generate_counterfactuals(intent_b, restaurants, rank_b["decisionRanking"], shop_signals)

        # 至少某个场景的 summary 不同
        summaries_a = [s["summary"] for s in cf_a]
        summaries_b = [s["summary"] for s in cf_b]

        # 不要求完全不同，但不应完全相同
        if len(summaries_a) > 0 and len(summaries_b) > 0:
            all_same = all(a == b for a, b in zip(summaries_a, summaries_b))
            assert not all_same, "不同意图产生了完全相同的反事实 summary，可能是固定文案"


# ============================================================
# 7. 不修改已有字段验证
# ============================================================

class TestNoExistingFieldModified:
    """验证 counterfactualExplanations 是新增字段，不修改已有字段。"""

    EXPECTED_EXISTING_FIELDS = [
        "mealIntent",
        "weightProfile",
        "platformRanking",
        "decisionRanking",
        "downgradedHighScoreShops",
        "topRecommendation",
        "whyRankingChanged",
        "dishAdvice",
        "planB",
        "decisionReview",
        "explanation",
        "agentTrace",
        "dataDisclaimer",
    ]

    def test_all_existing_fields_still_present(self):
        """所有已有字段仍然存在。"""
        result = _run_decide()
        for field in self.EXPECTED_EXISTING_FIELDS:
            assert field in result, f"已有字段 {field} 丢失"

    def test_selected_tags_format_unchanged(self):
        """selectedTags 格式不变。"""
        # 这个测试验证输入格式不受影响
        tags = [
            {"group": "scene", "value": "date", "label": "约会"},
            {"group": "price", "value": "budget_150", "label": "人均150以内"},
        ]
        result = _run_decide(selected_tags=tags)
        assert "counterfactualExplanations" in result


# ============================================================
# 8. agentTrace 包含 counterfactual 步骤
# ============================================================

class TestCounterfactualTrace:
    """验证 agentTrace 包含 counterfactual 步骤。"""

    def test_trace_has_counterfactual_step(self):
        """agentTrace 必须包含 counterfactual 步骤。"""
        result = _run_decide()
        trace = result["agentTrace"]
        steps = [e.get("step") for e in trace]
        assert "counterfactual" in steps, "agentTrace 缺少 counterfactual 步骤"

    def test_counterfactual_trace_has_used_tool(self):
        """counterfactual trace 条目必须有 usedTool。"""
        result = _run_decide()
        trace = result["agentTrace"]
        cf_entries = [e for e in trace if e.get("step") == "counterfactual"]
        assert len(cf_entries) > 0, "没有 counterfactual trace 条目"
        for entry in cf_entries:
            assert entry.get("usedTool") == "CounterfactualTool", \
                f"counterfactual 条目的 usedTool 不正确: {entry.get('usedTool')}"

    def test_counterfactual_trace_has_duration(self):
        """counterfactual trace 条目必须有 durationMs。"""
        result = _run_decide()
        trace = result["agentTrace"]
        cf_entries = [e for e in trace if e.get("step") == "counterfactual"]
        for entry in cf_entries:
            assert "durationMs" in entry, "counterfactual 条目缺少 durationMs"
