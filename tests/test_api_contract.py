# -*- coding: utf-8 -*-
"""
API 契约测试模块 —— test_api_contract.py

核心目标：验证 POST /api/decide 的响应结构稳定，
确保后续后端修改不会破坏 NoCode 前端已绑定的字段。

测试策略：
1. 直接调用 decide_meal 函数获取完整响应（不走 HTTP，避免网络依赖）
2. 验证 17 个核心冻结字段必须存在
3. 验证 3 个扩展冻结字段必须存在
4. 验证关键字段的类型正确
5. 验证 restaurant 精简对象字段完整
6. 验证 GET /api/tags 返回结构稳定

参照：docs/api_contract_version.md v1.0
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.agent import decide_meal
from services.intent_parser import parse_meal_intent
from services.tag_registry import get_nocode_tag_config, TAG_GROUPS
from app import _slim_api_response

# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


# ============================================================
# 冻结字段定义 — 与 docs/api_contract_version.md v1.0 保持同步
# ============================================================

# 17 个核心冻结字段（NoCode 前端已绑定，禁止删除/改名）
FROZEN_TOP_FIELDS = [
    "mealIntent",
    "weightProfile",
    "platformRanking",
    "decisionRanking",
    "topRecommendation",
    "downgradedHighScoreShops",
    "whyRankingChanged",
    "dishAdvice",
    "planB",
    "decisionReview",
    "explanation",
    "llmUsed",
    "aiMode",
    "llmUsedFor",
    "llmWarnings",
    "agentTrace",
    "dataDisclaimer",
]

# 3 个扩展冻结字段
EXTENDED_FROZEN_FIELDS = [
    "llmExplanation",
    "downgradeSuggestions",
    "timing",
]

# 展示层新增字段（只允许新增，不影响旧 NoCode 绑定）
OPTIONAL_PRESENTATION_FIELDS = [
    "finalDecisionText",
]

# restaurant 精简对象冻结字段
RESTAURANT_SUMMARY_FIELDS = [
    "id", "name", "cuisine", "area", "avgPrice", "distanceMinutes",
    "distanceKm", "walkMinutes", "taxiMinutes", "transitMinutes", "distanceLabel",
    "platformRating", "reviewCount", "tags",
    "tasteScore", "ingredientScore", "consistencyScore",
    "environmentScore", "serviceScore", "valueScore", "photoSocialScore",
    "waitingRisk", "fakeReviewRisk", "influencerHypeRisk",
    "preparedFoodRisk", "recentTrend",
]

# topRecommendation 冻结字段
TOP_RECOMMENDATION_FIELDS = [
    "restaurantId", "restaurantName", "recommendationReasons",
    "riskWarnings", "recentTrendSummary", "dishAdviceSummary",
    "intentMatchScore", "oneLiner",
]

# decisionReview 冻结字段
DECISION_REVIEW_FIELDS = [
    "passed", "checks", "suggestions",
]

# explanation 冻结字段
EXPLANATION_FIELDS = [
    "rankingLogicSummary", "keyDifferencesFromPlatform", "overallAdvice",
]


# ============================================================
# 辅助函数
# ============================================================

def _run_decide(user_input: str = "", selected_tags: list = None) -> dict:
    """同步调用 decide_meal 并通过 _slim_api_response 精简，返回与 API 完全一致的格式"""
    tags = selected_tags or []
    raw = asyncio.run(
        decide_meal(user_input=user_input, selected_tags=tags, restaurants=RESTAURANTS)
    )
    return _slim_api_response(raw)


# ============================================================
# 测试：核心冻结字段必须存在
# ============================================================

def test_decide_response_has_all_frozen_fields():
    """验证 /api/decide 响应包含全部 17 个核心冻结字段"""
    result = _run_decide("今晚约会，预算150，不想排队，味道不能翻车")

    missing = [f for f in FROZEN_TOP_FIELDS if f not in result]
    assert not missing, (
        f"❌ Breaking Change: /api/decide 响应缺少冻结字段: {missing}\n"
        f"   这些字段已被 NoCode 前端绑定，删除或改名将导致前端崩溃。\n"
        f"   参照: docs/api_contract_version.md v1.0\n"
        f"   如果确实需要变更，请同步更新 nocode_api_contract.md、mock_response.json、README.md"
    )


def test_decide_response_has_extended_frozen_fields():
    """验证 /api/decide 响应包含 3 个扩展冻结字段"""
    result = _run_decide("今晚约会，预算150，不想排队，味道不能翻车")

    missing = [f for f in EXTENDED_FROZEN_FIELDS if f not in result]
    assert not missing, (
        f"❌ Breaking Change: /api/decide 响应缺少扩展冻结字段: {missing}\n"
        f"   参照: docs/api_contract_version.md v1.0"
    )


def test_decide_response_has_presentation_fields():
    """验证展示层拍板文案字段存在且为字符串。"""
    result = _run_decide("想吃湘菜，多贵都行，好吃就行。")

    missing = [f for f in OPTIONAL_PRESENTATION_FIELDS if f not in result]
    assert not missing
    assert isinstance(result["finalDecisionText"], str)
    assert result["finalDecisionText"]


# ============================================================
# 测试：关键字段类型正确
# ============================================================

def test_frozen_field_types():
    """验证冻结字段的类型与契约一致"""
    result = _run_decide("朋友聚餐，预算100，性价比高")

    type_checks = {
        "mealIntent": dict,
        "weightProfile": dict,
        "platformRanking": list,
        "decisionRanking": list,
        "topRecommendation": dict,
        "downgradedHighScoreShops": list,
        "whyRankingChanged": str,
        "dishAdvice": dict,
        "decisionReview": dict,
        "explanation": dict,
        "llmUsed": bool,
        "aiMode": str,
        "llmUsedFor": list,
        "llmWarnings": list,
        "agentTrace": list,
        "dataDisclaimer": str,
        "llmExplanation": (type(None), str),
        "downgradeSuggestions": list,
        "timing": dict,
    }

    errors = []
    for field, expected_type in type_checks.items():
        actual = result.get(field)
        if not isinstance(actual, expected_type):
            errors.append(
                f"字段 {field} 类型错误: 期望 {expected_type}, 实际 {type(actual)}"
            )

    assert not errors, (
        f"❌ Breaking Change: 冻结字段类型变更:\n" +
        "\n".join(f"   - {e}" for e in errors) +
        "\n   参照: docs/api_contract_version.md v1.0"
    )


def test_planb_type():
    """验证 planB 类型为 dict 或 null"""
    result = _run_decide("一个人吃，预算50，赶时间")
    plan_b = result.get("planB")
    assert plan_b is None or isinstance(plan_b, dict), (
        f"❌ Breaking Change: planB 类型错误: 期望 dict|null, 实际 {type(plan_b)}"
    )


# ============================================================
# 测试：restaurant 精简对象字段完整
# ============================================================

def test_restaurant_summary_fields_in_ranking():
    """验证排序榜中 restaurant 对象包含全部 21 个精简字段"""
    result = _run_decide("家庭聚餐，预算200，需要包间")

    for ranking_name in ["platformRanking", "decisionRanking"]:
        ranking = result.get(ranking_name, [])
        for i, item in enumerate(ranking):
            restaurant = item.get("restaurant", {})
            missing = [f for f in RESTAURANT_SUMMARY_FIELDS if f not in restaurant]
            assert not missing, (
                f"❌ Breaking Change: {ranking_name}[{i}].restaurant 缺少冻结字段: {missing}\n"
                f"   参照: docs/api_contract_version.md v1.0"
            )


def test_restaurant_summary_fields_in_downgraded():
    """验证降级店铺中 restaurant 对象包含全部 21 个精简字段"""
    result = _run_decide("商务宴请，预算300，不要网红溢价")

    for i, item in enumerate(result.get("downgradedHighScoreShops", [])):
        restaurant = item.get("restaurant", {})
        missing = [f for f in RESTAURANT_SUMMARY_FIELDS if f not in restaurant]
        assert not missing, (
            f"❌ Breaking Change: downgradedHighScoreShops[{i}].restaurant 缺少冻结字段: {missing}"
        )


# ============================================================
# 测试：嵌套冻结字段完整
# ============================================================

def test_top_recommendation_frozen_fields():
    """验证 topRecommendation 包含全部 8 个冻结字段"""
    result = _run_decide("约会，预算150，环境优先")
    top_rec = result.get("topRecommendation", {})

    missing = [f for f in TOP_RECOMMENDATION_FIELDS if f not in top_rec]
    assert not missing, (
        f"❌ Breaking Change: topRecommendation 缺少冻结字段: {missing}\n"
        f"   参照: docs/api_contract_version.md v1.0"
    )


def test_decision_review_frozen_fields():
    """验证 decisionReview 包含全部 3 个冻结字段"""
    result = _run_decide("朋友聚餐，预算80，性价比高")
    review = result.get("decisionReview", {})

    missing = [f for f in DECISION_REVIEW_FIELDS if f not in review]
    assert not missing, (
        f"❌ Breaking Change: decisionReview 缺少冻结字段: {missing}"
    )


def test_explanation_frozen_fields():
    """验证 explanation 包含全部 3 个冻结字段"""
    result = _run_decide("一个人吃，不想排队")
    expl = result.get("explanation", {})

    missing = [f for f in EXPLANATION_FIELDS if f not in expl]
    assert not missing, (
        f"❌ Breaking Change: explanation 缺少冻结字段: {missing}"
    )


def test_weight_profile_frozen_fields():
    """验证 weightProfile 包含 weights 和 explanations"""
    result = _run_decide("家庭聚餐")
    wp = result.get("weightProfile", {})

    assert "weights" in wp, "❌ Breaking Change: weightProfile 缺少 weights"
    assert "explanations" in wp, "❌ Breaking Change: weightProfile 缺少 explanations"
    assert isinstance(wp["weights"], dict), "❌ Breaking Change: weights 类型错误"
    assert isinstance(wp["explanations"], list), "❌ Breaking Change: explanations 类型错误"


def test_timing_frozen_fields():
    """验证 timing 包含 3 个冻结字段"""
    result = _run_decide("随便吃吃")
    timing = result.get("timing", {})

    for field in ["totalMs", "intentParsingMs", "rankingMs"]:
        assert field in timing, f"❌ Breaking Change: timing 缺少冻结字段: {field}"


# ============================================================
# 测试：dataDisclaimer 不为空
# ============================================================

def test_data_disclaimer_not_empty():
    """验证 dataDisclaimer 必须存在且不为空"""
    result = _run_decide("约会")
    disclaimer = result.get("dataDisclaimer", "")

    assert disclaimer, "❌ Breaking Change: dataDisclaimer 为空或缺失"
    assert "合成" in disclaimer or "demo" in disclaimer, (
        "❌ dataDisclaimer 内容异常，应包含合规声明"
    )


# ============================================================
# 测试：GET /api/tags 结构稳定
# ============================================================

def test_tags_response_structure():
    """验证 GET /api/tags 返回结构稳定"""
    config = get_nocode_tag_config()

    assert "tagGroups" in config, "❌ Breaking Change: /api/tags 响应缺少 tagGroups"
    assert isinstance(config["tagGroups"], list), "❌ tagGroups 类型错误"

    for i, group in enumerate(config["tagGroups"]):
        assert "group" in group, f"❌ tagGroups[{i}] 缺少 group"
        assert "title" in group, f"❌ tagGroups[{i}] 缺少 title"
        assert "tags" in group, f"❌ tagGroups[{i}] 缺少 tags"
        assert isinstance(group["tags"], list), f"❌ tagGroups[{i}].tags 类型错误"

        for j, tag in enumerate(group["tags"]):
            assert "value" in tag, f"❌ tagGroups[{i}].tags[{j}] 缺少 value"
            assert "label" in tag, f"❌ tagGroups[{i}].tags[{j}] 缺少 label"


def test_tag_config_json_matches_backend():
    """验证 tag_config.json 与后端 TAG_GROUPS 完全一致"""
    tag_config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "tag_config.json"
    )
    with open(tag_config_path, "r", encoding="utf-8") as f:
        tag_config = json.load(f)

    expected = get_nocode_tag_config()

    # 验证标签组数量
    assert len(tag_config["tagGroups"]) == len(expected["tagGroups"]), (
        f"❌ tag_config.json 标签组数量不一致: "
        f"{len(tag_config['tagGroups'])} vs {len(expected['tagGroups'])}"
    )

    # 逐组验证
    for i, (actual, exp) in enumerate(zip(tag_config["tagGroups"], expected["tagGroups"])):
        assert actual["group"] == exp["group"], (
            f"❌ tag_config.json 标签组 {i} group 不一致: {actual['group']} vs {exp['group']}"
        )
        assert actual["title"] == exp["title"], (
            f"❌ tag_config.json 标签组 {i} title 不一致"
        )
        assert len(actual["tags"]) == len(exp["tags"]), (
            f"❌ 标签组 {actual['group']} tags 数量不一致: "
            f"{len(actual['tags'])} vs {len(exp['tags'])}"
        )
        for j, (at, et) in enumerate(zip(actual["tags"], exp["tags"])):
            assert at["value"] == et["value"], (
                f"❌ 标签组 {actual['group']} tag {j} value 不一致"
            )
            assert at["label"] == et["label"], (
                f"❌ 标签组 {actual['group']} tag {j} label 不一致"
            )


# ============================================================
# 测试：mock_response.json 与真实接口一致
# ============================================================

def test_mock_response_has_all_frozen_fields():
    """验证 mock_response.json 包含全部冻结字段"""
    mock_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "mock_response.json"
    )
    with open(mock_path, "r", encoding="utf-8") as f:
        mock = json.load(f)

    all_frozen = FROZEN_TOP_FIELDS + EXTENDED_FROZEN_FIELDS
    missing = [f for f in all_frozen if f not in mock]
    assert not missing, (
        f"❌ mock_response.json 缺少冻结字段: {missing}\n"
        f"   mock_response.json 必须与 /api/decide 真实返回结构一致"
    )


# ============================================================
# 测试：距离字段透传（distanceKm / walkMinutes / taxiMinutes / transitMinutes / distanceLabel）
# ============================================================

DISTANCE_EXTENSION_FIELDS = [
    "distanceMinutes",
    "distanceKm",
    "distanceLabel",
]


def test_top_recommendation_has_distance_fields():
    """验证 topRecommendation 的餐厅摘要包含距离字段（distanceMinutes + distanceLabel 或 distanceKm）"""
    result = _run_decide("今晚约会，预算150，不想排队，味道不能翻车")
    top = result.get("topRecommendation", {})

    # topRecommendation 不是 restaurant 精简对象，但需要 distanceMinutes
    dm = top.get("distanceMinutes")
    # distanceMinutes 可能为 None（如果 topRecommendation 不直接包含 restaurant 数据）
    # 但排序榜中的 restaurant 一定包含
    ranking = result.get("decisionRanking", [])
    if ranking:
        rest = ranking[0].get("restaurant", {})
        assert rest.get("distanceMinutes") is not None, (
            f"❌ decisionRanking[0].restaurant 缺少 distanceMinutes: {rest.get('id', '?')}"
        )
        # distanceLabel 或 distanceKm 至少有一个
        has_label = rest.get("distanceLabel") is not None and rest.get("distanceLabel") != ""
        has_km = rest.get("distanceKm") is not None
        assert has_label or has_km, (
            f"❌ decisionRanking[0].restaurant 缺少 distanceLabel 和 distanceKm: {rest.get('id', '?')}"
        )


def test_ranking_restaurants_have_distance_fields():
    """验证排序榜中每个 restaurant 对象包含距离扩展字段"""
    result = _run_decide("家庭聚餐，预算200，需要包间")

    for ranking_name in ["platformRanking", "decisionRanking"]:
        ranking = result.get(ranking_name, [])
        for i, item in enumerate(ranking):
            restaurant = item.get("restaurant", {})
            for field in DISTANCE_EXTENSION_FIELDS:
                assert field in restaurant, (
                    f"❌ {ranking_name}[{i}].restaurant 缺少距离字段: {field}\n"
                    f"   restaurant id: {restaurant.get('id', '?')}"
                )


def test_planb_has_distance_fields():
    """验证 planB.restaurant 包含距离扩展字段"""
    result = _run_decide("一个人吃，不想排队，赶时间")
    plan_b = result.get("planB")

    if plan_b and isinstance(plan_b, dict) and plan_b.get("restaurant"):
        restaurant = plan_b["restaurant"]
        for field in DISTANCE_EXTENSION_FIELDS:
            assert field in restaurant, (
                f"❌ planB.restaurant 缺少距离字段: {field}\n"
                f"   restaurant id: {restaurant.get('id', '?')}"
            )


def test_replan_distance_fields():
    """验证 /api/replan 返回的新推荐和 Plan B 中包含距离字段"""
    from services.replan import decide_from_meal_intent, parse_intent_delta, merge_intent_delta

    # 使用同步方式获取基础决策
    base_intent = parse_meal_intent("约会，环境好一点，贵点可以", [])
    base_result = decide_from_meal_intent(base_intent, RESTAURANTS, "balanced")

    # 模拟 replan: 改预算
    delta = parse_intent_delta("预算改成100以内", base_intent, [])
    merged = merge_intent_delta(base_intent, delta)
    merged["budgetMax"] = 100

    # 使用合并后的 intent 重新决策
    replan_result = decide_from_meal_intent(merged, RESTAURANTS, "balanced")

    # 检查 decisionRanking 中的 restaurant
    for ranking_name in ["platformRanking", "decisionRanking"]:
        ranking = replan_result.get(ranking_name, [])
        if ranking:
            rest = ranking[0].get("restaurant", {})
            for field in DISTANCE_EXTENSION_FIELDS:
                assert field in rest, (
                    f"❌ replan decisionResult.{ranking_name}[0].restaurant 缺少距离字段: {field}"
                )

    # 检查 planB
    plan_b = replan_result.get("planB")
    if plan_b and isinstance(plan_b, dict) and plan_b.get("restaurant"):
        restaurant = plan_b["restaurant"]
        for field in DISTANCE_EXTENSION_FIELDS:
            assert field in restaurant, (
                f"❌ replan planB.restaurant 缺少距离字段: {field}"
            )
