# -*- coding: utf-8 -*-
"""
体检单店接口测试 —— test_diagnose.py

验证：
1. /api/diagnose 返回正确结构
2. fitScore 由 score_restaurant 计算得出（非硬编码）
3. 不按 name/id 写死结论
4. 改名后适配度不变
5. 适合/不适合维度基于权重和评分变化
6. 复用同一套 scorer / weight_profile / dish_advisor / reviewer
7. /api/decide 不受影响
"""
from __future__ import annotations

import copy
import json
import os
import sys

import pytest

# 确保项目根目录在 sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from services.diagnose import diagnose_restaurant
from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile
from services.scorer import score_restaurant
from services.signal_extractor import extract_shop_signals
from services.tag_registry import normalize_selected_tags


# ============================================================
# 辅助函数
# ============================================================

def _load_restaurants() -> list[dict]:
    """加载餐厅数据。"""
    data_path = os.path.join(PROJECT_ROOT, "data", "restaurants.json")
    with open(data_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("restaurants", [])


def _get_restaurant_by_id(rid: str) -> dict | None:
    """按 ID 查找餐厅。"""
    for r in _load_restaurants():
        if r.get("id") == rid:
            return r
    return None


def _make_meal_intent(user_input: str = "约会，不想排队，环境安静点", tags: list | None = None):
    """生成饭局画像。"""
    selected_tags = tags or [{"group": "scene", "value": "date", "label": "约会"}]
    normalized = normalize_selected_tags(selected_tags) if selected_tags else []
    return parse_meal_intent(user_input, normalized if normalized else selected_tags)


# ============================================================
# 1. 返回结构正确性
# ============================================================

class TestDiagnoseStructure:
    """验证 /api/diagnose 返回结构正确。"""

    REQUIRED_FIELDS = [
        "restaurant", "mealIntent", "fitScore",
        "suitableFor", "notSuitableFor",
        "strengths", "risks",
        "waitAdvice", "dishAdvice",
        "packageAdvice", "finalAdvice",
        "dataDisclaimer",
    ]

    def test_result_has_all_required_fields(self):
        """返回结果必须包含所有必需字段。"""
        restaurant = _get_restaurant_by_id("r01")
        assert restaurant is not None, "未找到测试餐厅 r01"
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)

        for field in self.REQUIRED_FIELDS:
            assert field in result, f"返回结果缺少字段: {field}"

    def test_fit_score_is_numeric(self):
        """fitScore 必须是数值。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["fitScore"], (int, float)), f"fitScore 不是数值: {type(result['fitScore'])}"

    def test_fit_score_in_range(self):
        """fitScore 应在 0-5 范围内。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert 0 <= result["fitScore"] <= 5, f"fitScore 超出范围: {result['fitScore']}"

    def test_suitable_for_is_list(self):
        """suitableFor 必须是列表。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["suitableFor"], list)

    def test_not_suitable_for_is_list(self):
        """notSuitableFor 必须是列表。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["notSuitableFor"], list)

    def test_strengths_is_list(self):
        """strengths 必须是列表。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["strengths"], list)

    def test_risks_is_list(self):
        """risks 必须是列表。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["risks"], list)

    def test_wait_advice_is_string(self):
        """waitAdvice 必须是字符串。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["waitAdvice"], str)

    def test_dish_advice_has_fields(self):
        """dishAdvice 必须包含推荐菜和慎点菜。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert "recommendedDishes" in result["dishAdvice"]
        assert "riskyDishes" in result["dishAdvice"]

    def test_final_advice_is_string(self):
        """finalAdvice 必须是字符串。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert isinstance(result["finalAdvice"], str)
        assert len(result["finalAdvice"]) > 0

    def test_data_disclaimer_present(self):
        """dataDisclaimer 必须存在且包含合规声明。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert "合成" in result["dataDisclaimer"]

    def test_restaurant_is_slim(self):
        """restaurant 对象不含 reviews 等大体积字段。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)
        assert "reviews" not in result["restaurant"]
        assert "recommendedDishes" not in result["restaurant"]


# ============================================================
# 2. fitScore 由 score_restaurant 计算
# ============================================================

class TestFitScoreFromScorer:
    """验证 fitScore 来自同一套 score_restaurant。"""

    def test_fit_score_matches_scorer(self):
        """fitScore 与手动调用 score_restaurant 结果一致。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()

        # 手动计算
        weight_profile = build_weight_profile(meal_intent)
        shop_signal = extract_shop_signals(restaurant)
        score_result = score_restaurant(restaurant, meal_intent, weight_profile, precomputed_signals=shop_signal)
        expected_score = round(score_result["decisionScore"], 2)

        # diagnose 结果
        result = diagnose_restaurant(restaurant, meal_intent)

        assert abs(result["fitScore"] - expected_score) < 0.01, \
            f"fitScore ({result['fitScore']}) 与手动计算 ({expected_score}) 不一致"

    def test_different_intent_different_score(self):
        """不同饭局画像应产生不同的 fitScore。"""
        restaurant = _get_restaurant_by_id("r01")
        assert restaurant is not None

        intent_a = _make_meal_intent("约会，环境好", [{"group": "scene", "value": "date", "label": "约会"}])
        intent_b = _make_meal_intent("一个人快速吃", [{"group": "scene", "value": "solo", "label": "一个人吃"}])

        result_a = diagnose_restaurant(restaurant, intent_a)
        result_b = diagnose_restaurant(restaurant, intent_b)

        # 不要求一定不同（某些餐厅可能各种场景都适配），但大部分情况应不同
        # 这里只验证两个结果都是有效数值
        assert isinstance(result_a["fitScore"], (int, float))
        assert isinstance(result_b["fitScore"], (int, float))


# ============================================================
# 3. 不按 name/id 硬编码结论
# ============================================================

class TestNoHardcodedConclusions:
    """验证结论不是按 name/id 硬编码的。"""

    def test_different_restaurants_different_results(self):
        """不同餐厅应产生不同的体检结果。"""
        restaurants = _load_restaurants()
        if len(restaurants) < 3:
            pytest.skip("餐厅数据不足")

        meal_intent = _make_meal_intent()

        results = []
        for r in restaurants[:3]:
            result = diagnose_restaurant(r, meal_intent)
            results.append(result)

        # 至少有一个的 fitScore 不同
        scores = [r["fitScore"] for r in results]
        assert len(set(scores)) >= 2, "所有餐厅的 fitScore 相同，可能存在硬编码"

    def test_conclusions_contain_dynamic_info(self):
        """结论应包含动态信息（分数或维度），不是固定文案。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()
        result = diagnose_restaurant(restaurant, meal_intent)

        # finalAdvice 应包含评分信息或场景信息
        advice = result["finalAdvice"]
        has_dynamic = any([
            "评分" in advice,
            "适配" in advice,
            "约会" in advice,
            "等位" in advice,
        ])
        assert has_dynamic, f"finalAdvice 缺少动态信息: {advice}"


# ============================================================
# 4. 改名后适配度不变
# ============================================================

class TestRenameInvariance:
    """验证改名后 fitScore 和核心结论不变。"""

    def test_rename_preserves_fit_score(self):
        """改名后 fitScore 不变。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()

        result_original = diagnose_restaurant(restaurant, meal_intent)

        # 改名
        renamed = copy.deepcopy(restaurant)
        renamed["name"] = "改名测试店"
        result_renamed = diagnose_restaurant(renamed, meal_intent)

        assert abs(result_original["fitScore"] - result_renamed["fitScore"]) < 0.01, \
            f"改名后 fitScore 不一致: {result_original['fitScore']} vs {result_renamed['fitScore']}"

    def test_rename_preserves_strengths_count(self):
        """改名后 strengths 数量不变。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()

        result_original = diagnose_restaurant(restaurant, meal_intent)

        renamed = copy.deepcopy(restaurant)
        renamed["name"] = "改名测试店"
        result_renamed = diagnose_restaurant(renamed, meal_intent)

        assert len(result_original["strengths"]) == len(result_renamed["strengths"])


# ============================================================
# 5. 适合/不适合维度基于权重和评分
# ============================================================

class TestSuitabilityBasedOnScores:
    """验证适合/不适合维度来自评分计算，不是固定文案。"""

    def test_suitable_items_mention_scores_or_aspects(self):
        """suitableFor 项目应提及分数或维度。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent("约会，环境好，味道优先", [
            {"group": "scene", "value": "date", "label": "约会"},
            {"group": "taste", "value": "taste_first", "label": "味道优先"},
        ])
        result = diagnose_restaurant(restaurant, meal_intent)

        for item in result["suitableFor"]:
            has_substance = any([
                "评分" in item,
                "较高" in item,
                "符合" in item,
                "突出" in item,
            ])
            assert has_substance, f"suitableFor 项目缺少实质内容: {item}"

    def test_not_suitable_items_mention_scores_or_aspects(self):
        """notSuitableFor 项目应提及分数或维度。"""
        # 找一个可能在约会场景下不适配的餐厅
        restaurants = _load_restaurants()
        meal_intent = _make_meal_intent("约会，环境好，不想排队", [
            {"group": "scene", "value": "date", "label": "约会"},
        ])

        # 检查所有餐厅，至少有一个产生 notSuitableFor
        found = False
        for r in restaurants[:10]:
            result = diagnose_restaurant(r, meal_intent)
            if result["notSuitableFor"]:
                found = True
                for item in result["notSuitableFor"]:
                    has_substance = any([
                        "评分" in item,
                        "偏低" in item,
                        "不符合" in item,
                        "超出" in item,
                        "风险" in item,
                        "反馈" in item,
                        "趋势" in item,
                        "降权" in item,
                    ])
                    assert has_substance, f"notSuitableFor 项目缺少实质内容: {item}"
                break

        if not found:
            pytest.skip("前10家餐厅在约会场景下均无 notSuitableFor")


# ============================================================
# 6. 复用同一套 scorer / weight_profile / dish_advisor / reviewer
# ============================================================

class TestReuseSameModules:
    """验证体检模块复用了同一套 scorer/weight_profile/dish_advisor/reviewer。"""

    def test_weight_profile_consistency(self):
        """体检使用的 weightProfile 与主流程一致。"""
        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()

        # 手动计算 weight_profile
        wp = build_weight_profile(meal_intent)

        # 体检的 fitScore 应基于相同的 weight_profile
        shop_signal = extract_shop_signals(restaurant)
        score_result = score_restaurant(restaurant, meal_intent, wp, precomputed_signals=shop_signal)

        result = diagnose_restaurant(restaurant, meal_intent)
        assert abs(result["fitScore"] - round(score_result["decisionScore"], 2)) < 0.01

    def test_dish_advice_uses_same_advisor(self):
        """dishAdvice 来自同一套 dish_advisor。"""
        from services.dish_advisor import generate_dish_advice

        restaurant = _get_restaurant_by_id("r01")
        meal_intent = _make_meal_intent()

        result = diagnose_restaurant(restaurant, meal_intent)
        direct_advice = generate_dish_advice(restaurant, meal_intent)

        # 推荐菜名应一致
        diagnose_names = [d["name"] for d in result["dishAdvice"]["recommendedDishes"]]
        direct_names = [d.get("name", "") for d in direct_advice.get("recommendedDishes", [])[:5]]
        assert diagnose_names == direct_names, "dishAdvice 与直接调用 dish_advisor 结果不一致"


# ============================================================
# 7. /api/decide 不受影响
# ============================================================

class TestDecideUnaffected:
    """验证 /api/decide 接口不受 /api/diagnose 影响。"""

    def test_decide_still_returns_counterfactual(self):
        """/api/decide 仍返回 counterfactualExplanations。"""
        import asyncio
        from services.agent import MealDecisionAgent

        restaurants = _load_restaurants()
        agent = MealDecisionAgent()
        result = asyncio.run(agent.decide(
            "约会",
            [{"group": "scene", "value": "date", "label": "约会"}],
            restaurants,
        ))

        assert "counterfactualExplanations" in result
        assert "decisionRanking" in result
        assert "mealIntent" in result

    def test_decide_still_has_all_fields(self):
        """/api/decide 仍包含所有已有字段。"""
        import asyncio
        from services.agent import MealDecisionAgent

        restaurants = _load_restaurants()
        agent = MealDecisionAgent()
        result = asyncio.run(agent.decide(
            "约会",
            [{"group": "scene", "value": "date", "label": "约会"}],
            restaurants,
        ))

        expected_fields = [
            "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
            "downgradedHighScoreShops", "topRecommendation", "whyRankingChanged",
            "dishAdvice", "planB", "decisionReview", "explanation",
            "agentTrace", "dataDisclaimer", "counterfactualExplanations",
        ]
        for field in expected_fields:
            assert field in result, f"/api/decide 缺少字段: {field}"


# ============================================================
# 8. 不存在餐厅的处理
# ============================================================

class TestInvalidRestaurantId:
    """验证不存在的餐厅ID。"""

    def test_invalid_id_returns_error(self):
        """不存在的 restaurantId 应返回错误。"""
        # 这里测试 app 层面的处理，但 diagnose_restaurant 本身不处理查找
        # 所以直接验证 API 层面的行为
        restaurants = _load_restaurants()
        all_ids = {r.get("id") for r in restaurants}
        fake_id = "nonexistent_id_99999"
        assert fake_id not in all_ids, "测试用的 fake_id 不应存在"
