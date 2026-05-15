# -*- coding: utf-8 -*-
"""
数据扩充专项测试模块 —— test_data_expansion.py

针对扩充后合成数据的专项测试，验证：
1. 数据规模测试：90+ 家餐厅
2. 字段自洽测试：各原型属性逻辑一致性
3. 性能测试：rule/intent 模式不降速
4. Top-K 测试：LLM 仅对 Top-K 增强，全量不被遍历
"""
import sys
import os
import json
import time
import copy
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile
from services.scorer import score_restaurant, rank_restaurants
from services.signal_extractor import extract_shop_signals
from services.agent import MealDecisionAgent

# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])

# 必需字段列表
REQUIRED_FIELDS = {
    "id", "name", "cuisine", "area", "avgPrice", "distanceMinutes",
    "platformRating", "reviewCount", "tasteScore", "ingredientScore",
    "consistencyScore", "environmentScore", "serviceScore", "valueScore",
    "photoSocialScore", "waitingRisk", "fakeReviewRisk", "influencerHypeRisk",
    "preparedFoodRisk", "recentTrend", "recentNegativeSignals", "queueInfo",
    "recommendedDishes", "riskyDishes", "packages", "reviews", "tags",
}

# 数值评分字段（1-5 范围）
SCORE_FIELDS = {
    "tasteScore", "ingredientScore", "consistencyScore",
    "environmentScore", "serviceScore", "valueScore", "photoSocialScore",
}

# 风险等级字段及其合法值
RISK_FIELDS = {
    "waitingRisk": {"none", "low", "medium", "high", "extreme"},
    "fakeReviewRisk": {"none", "low", "medium", "high"},
    "influencerHypeRisk": {"none", "low", "medium", "high"},
    "preparedFoodRisk": {"none", "low", "medium", "high"},
}

# 趋势字段合法值
VALID_TRENDS = {"rising", "stable", "declining", "volatile"}

# 答案型字段（不应存在于数据中）
ANSWER_FIELDS = {
    "bestFor", "shouldRecommendFor", "expectedRank", "targetScene",
    "isPlanB", "dateFriendly", "tasteFirstRecommended", "photoRecommended",
    "archetype", "force_top", "expected_rank", "target_restaurant",
}

# 答案型 tags（不应存在于 restaurant.tags 中）
ANSWER_TAGS = {"约会推荐", "朋友聚会", "商务宴请", "家庭聚餐", "一人食"}


# ============================================================
# 一、数据规模测试
# ============================================================

def test_data_scale_at_least_90():
    """
    数据规模测试：扩充后应有至少 90 家餐厅。
    """
    count = len(RESTAURANTS)
    assert count >= 90, \
        f"数据规模应至少 90 家，当前仅 {count} 家"
    print(f"✅ 数据规模测试通过：共 {count} 家餐厅（≥90）")


def test_data_id_uniqueness():
    """
    ID 唯一性测试：所有餐厅 ID 应唯一。
    """
    ids = [r["id"] for r in RESTAURANTS]
    unique_ids = set(ids)
    assert len(ids) == len(unique_ids), \
        f"存在重复 ID，总数 {len(ids)}，唯一 {len(unique_ids)}"
    print(f"✅ ID 唯一性测试通过：{len(ids)} 家餐厅 ID 均唯一")


def test_data_name_uniqueness():
    """
    名称唯一性测试：所有餐厅名称应唯一。
    """
    names = [r["name"] for r in RESTAURANTS]
    unique_names = set(names)
    assert len(names) == len(unique_names), \
        f"存在重复名称，总数 {len(names)}，唯一 {len(unique_names)}"
    print(f"✅ 名称唯一性测试通过：{len(names)} 家餐厅名称均唯一")


def test_data_cuisine_diversity():
    """
    菜系多样性测试：至少覆盖 8 种菜系。
    """
    cuisines = set(r["cuisine"] for r in RESTAURANTS)
    assert len(cuisines) >= 8, \
        f"菜系种类应至少 8 种，当前仅 {len(cuisines)} 种：{cuisines}"
    print(f"✅ 菜系多样性测试通过：覆盖 {len(cuisines)} 种菜系")


def test_data_all_required_fields_present():
    """
    必需字段完整性测试：每家餐厅都应包含所有必需字段。
    """
    missing_fields = {}
    for r in RESTAURANTS:
        r_missing = REQUIRED_FIELDS - set(r.keys())
        if r_missing:
            missing_fields[r["id"]] = r_missing

    assert len(missing_fields) == 0, \
        f"以下餐厅缺少必需字段：{missing_fields}"
    print(f"✅ 必需字段完整性测试通过：{len(RESTAURANTS)} 家餐厅字段完整")


def test_data_no_answer_fields():
    """
    答案型字段检查：数据中不应存在答案型字段。
    """
    found = set()
    for r in RESTAURANTS:
        for key in r.keys():
            if key in ANSWER_FIELDS:
                found.add(key)
    assert len(found) == 0, \
        f"数据中存在答案型字段：{found}"
    print(f"✅ 答案型字段检查通过：无答案型字段")


def test_data_no_answer_tags():
    """
    答案型 tags 检查：tags 中不应存在场景答案型标签。
    """
    found = set()
    for r in RESTAURANTS:
        for tag in r.get("tags", []):
            if tag in ANSWER_TAGS:
                found.add(tag)
    assert len(found) == 0, \
        f"数据中存在答案型 tags：{found}"
    print(f"✅ 答案型 tags 检查通过：无场景答案型标签")


# ============================================================
# 二、字段自洽测试（原型逻辑一致性）
# ============================================================

def test_score_fields_in_valid_range():
    """
    评分字段范围测试：所有评分字段应在 1.0-5.0 范围内。
    """
    out_of_range = []
    for r in RESTAURANTS:
        for field in SCORE_FIELDS:
            val = r.get(field, 0)
            if not (1.0 <= val <= 5.0):
                out_of_range.append((r["id"], field, val))

    assert len(out_of_range) == 0, \
        f"以下评分超出 1.0-5.0 范围：{out_of_range[:10]}"
    print(f"✅ 评分字段范围测试通过：所有评分在 1.0-5.0 范围内")


def test_risk_fields_valid_values():
    """
    风险字段合法值测试：风险等级应仅包含合法枚举值。
    """
    invalid = []
    for r in RESTAURANTS:
        for field, valid_set in RISK_FIELDS.items():
            val = r.get(field, "")
            if val not in valid_set:
                invalid.append((r["id"], field, val))

    assert len(invalid) == 0, \
        f"以下风险字段值不合法：{invalid[:10]}"
    print(f"✅ 风险字段合法值测试通过")


def test_recent_trend_valid_values():
    """
    趋势字段合法值测试。
    """
    invalid = []
    for r in RESTAURANTS:
        val = r.get("recentTrend", "")
        if val not in VALID_TRENDS:
            invalid.append((r["id"], val))

    assert len(invalid) == 0, \
        f"以下趋势值不合法：{invalid[:10]}"
    print(f"✅ 趋势字段合法值测试通过")


def test_queue_info_consistency():
    """
    等位信息自洽性测试：queueInfo 字段逻辑应自洽。
    - isQueuing 为 True 时 estimatedWaitMinutes 应 > 0
    - estimatedWaitMinutes 与 waitingRisk 应大致匹配
    """
    inconsistencies = []
    for r in RESTAURANTS:
        qi = r.get("queueInfo", {})
        wait_min = qi.get("estimatedWaitMinutes", 0)
        is_queuing = qi.get("isQueuing", False)
        waiting_risk = r.get("waitingRisk", "none")

        # isQueuing 为 True 时应有等待时间
        if is_queuing and wait_min <= 0:
            inconsistencies.append((r["id"], "isQueuing=True 但等待时间为0"))

        # 等待时间与风险等级大致匹配
        if waiting_risk == "high" and wait_min < 30:
            inconsistencies.append((r["id"], f"waitingRisk=high 但等待仅 {wait_min} 分钟"))
        if waiting_risk == "none" and wait_min > 15:
            inconsistencies.append((r["id"], f"waitingRisk=none 但等待 {wait_min} 分钟"))

    assert len(inconsistencies) == 0, \
        f"等位信息不自洽：{inconsistencies[:10]}"
    print(f"✅ 等位信息自洽性测试通过")


def test_price_and_value_consistency():
    """
    价格与性价比自洽性测试：
    - 高 avgPrice 的店 valueScore 不应过高
    - 低 avgPrice 的店 valueScore 不应过低
    """
    inconsistencies = []
    for r in RESTAURANTS:
        avg_price = r.get("avgPrice", 0)
        value_score = r.get("valueScore", 3.0)

        # 高价店（>300）性价比不应 > 4.0
        if avg_price > 300 and value_score > 4.0:
            inconsistencies.append((r["id"], f"高价 {avg_price} 元但性价比 {value_score} 偏高"))

        # 低价店（<60）性价比不应 < 3.0
        if avg_price < 60 and value_score < 3.0:
            inconsistencies.append((r["id"], f"低价 {avg_price} 元但性价比 {value_score} 偏低"))

    assert len(inconsistencies) == 0, \
        f"价格与性价比不自洽：{inconsistencies[:10]}"
    print(f"✅ 价格与性价比自洽性测试通过")


def test_photo_score_and_environment_consistency():
    """
    出片与环境自洽性测试：
    - 高 photoSocialScore 的店 environmentScore 应较高（拍照需要环境支撑）
    - 低 environmentScore 的店 photoSocialScore 不应极高
    """
    inconsistencies = []
    for r in RESTAURANTS:
        photo = r.get("photoSocialScore", 0)
        env = r.get("environmentScore", 0)

        # 出片极高但环境极低不合逻辑
        if photo >= 4.5 and env < 3.5:
            inconsistencies.append((r["id"], f"出片 {photo} 但环境仅 {env}"))

        # 环境极低但出片极高
        if env < 3.0 and photo >= 4.0:
            inconsistencies.append((r["id"], f"环境 {env} 但出片 {photo}"))

    assert len(inconsistencies) == 0, \
        f"出片与环境不自洽：{inconsistencies[:10]}"
    print(f"✅ 出片与环境自洽性测试通过")


def test_influencer_risk_and_photo_consistency():
    """
    网红溢价与出片自洽性测试：
    - influencerHypeRisk 为 high/medium 的店 photoSocialScore 应较高
    """
    inconsistencies = []
    for r in RESTAURANTS:
        risk = r.get("influencerHypeRisk", "none")
        photo = r.get("photoSocialScore", 0)

        if risk in ("high", "medium") and photo < 3.5:
            inconsistencies.append((r["id"], f"网红溢价风险 {risk} 但出片仅 {photo}"))

    assert len(inconsistencies) == 0, \
        f"网红溢价与出片不自洽：{inconsistencies[:10]}"
    print(f"✅ 网红溢价与出片自洽性测试通过")


def test_reviews_structure():
    """
    评论结构测试：每家餐厅应有 8-15 条评论，评论字段完整。
    """
    issues = []
    for r in RESTAURANTS:
        reviews = r.get("reviews", [])
        if len(reviews) < 8:
            issues.append((r["id"], f"评论数不足：{len(reviews)} < 8"))
        if len(reviews) > 15:
            issues.append((r["id"], f"评论数过多：{len(reviews)} > 15"))

        for rev in reviews:
            for req_field in ("id", "reviewId", "userName", "userType", "content", "rating", "tags", "date", "aspects", "sentiment", "evidenceSpan", "mentionedDishes"):
                if req_field not in rev:
                    issues.append((r["id"], f"评论缺字段 {req_field}"))
            # rating 应在 1-5 范围
            rating = rev.get("rating", 0)
            if not (1 <= rating <= 5):
                issues.append((r["id"], f"评论评分 {rating} 超出 1-5"))

    assert len(issues) == 0, \
        f"评论结构问题：{issues[:10]}"
    print(f"✅ 评论结构测试通过")


def test_dishes_structure():
    """
    菜品结构测试：推荐菜和慎点菜字段完整。
    """
    issues = []
    for r in RESTAURANTS:
        rec = r.get("recommendedDishes", [])
        risky = r.get("riskyDishes", [])

        if len(rec) < 2:
            issues.append((r["id"], f"推荐菜不足：{len(rec)} < 2"))
        if len(risky) < 1:
            issues.append((r["id"], f"慎点菜不足：{len(risky)} < 1"))

        for d in rec + risky:
            for req_field in ("name", "dishName", "reason", "referencePrice", "price", "spicyLevel", "tasteTags", "recommendedFor", "avoidFor", "dishEvidence", "riskReason"):
                if req_field not in d:
                    issues.append((r["id"], f"菜品缺字段 {req_field}"))

    assert len(issues) == 0, \
        f"菜品结构问题：{issues[:10]}"
    print(f"✅ 菜品结构测试通过")


def test_platform_rating_vs_scores_consistency():
    """
    平台评分与各维度评分自洽性测试：
    - 平台评分不应远高于所有维度评分的均值（防止虚高）
    - 平台评分不应远低于所有维度评分的均值
    - 对于刷评/网红溢价风险店，平台评分高于维度均值是合理的（这正是风险信号的本质）
    """
    inconsistencies = []
    for r in RESTAURANTS:
        platform = r.get("platformRating", 0)
        dims = [r.get(f, 3.0) for f in SCORE_FIELDS]
        avg_dim = sum(dims) / len(dims) if dims else 3.0

        # 有刷评/网红溢价风险的店，平台评分高于维度均值是预期行为，跳过
        has_review_risk = r.get("fakeReviewRisk", "none") in ("medium", "high")
        has_influencer_risk = r.get("influencerHypeRisk", "none") in ("medium", "high")

        # 平台评分比维度均值高 1.5 以上才算不自洽（有风险的店放宽）
        threshold = 2.0 if (has_review_risk or has_influencer_risk) else 1.5
        if platform - avg_dim > threshold:
            inconsistencies.append((r["id"], f"平台 {platform} 远高于维度均值 {avg_dim:.2f}"))

        # 平台评分比维度均值低 1.0 以上也不合理
        if avg_dim - platform > 1.0:
            inconsistencies.append((r["id"], f"维度均值 {avg_dim:.2f} 远高于平台 {platform}"))

    assert len(inconsistencies) == 0, \
        f"平台评分与维度评分不自洽：{inconsistencies[:10]}"
    print(f"✅ 平台评分与维度评分自洽性测试通过")


# ============================================================
# 三、性能测试（rule/intent 模式不降速）
# ============================================================

def test_ranking_performance_under_threshold():
    """
    性能测试：对 100+ 家餐厅的规则排序应在合理时间内完成。
    验证数据扩充后 rule_only 模式不降速。
    """
    user_inputs = [
        "约会，预算150，不想排队，环境安静点",
        "我只关心味道，服务差点没关系",
        "一个人吃，附近优先，快一点",
        "商务请客，环境好，预算300",
    ]

    # 每种输入测一次，取最大耗时
    max_ms = 0
    for user_input in user_inputs:
        intent = parse_meal_intent(user_input, [])
        weight_profile = build_weight_profile(intent)

        # 预计算信号
        signals = [extract_shop_signals(r) for r in RESTAURANTS]

        t_start = time.time()
        rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)
        elapsed_ms = (time.time() - t_start) * 1000

        max_ms = max(max_ms, elapsed_ms)

        # 验证排序结果正确
        assert len(rank_result["decisionRanking"]) <= 5
        assert len(rank_result["platformRanking"]) <= 5
        assert "allScored" in rank_result

    # 排序 100+ 家餐厅应在 500ms 内完成（含信号预计算则更宽松）
    assert max_ms < 500, \
        f"排序 100+ 家餐厅耗时 {max_ms:.0f}ms，超过 500ms 阈值"
    print(f"✅ 性能测试通过：100+ 家餐厅排序最大耗时 {max_ms:.0f}ms（<500ms）")


def test_signal_extraction_performance():
    """
    信号抽取性能测试：对 100+ 家餐厅抽取信号应在合理时间内。
    """
    t_start = time.time()
    for r in RESTAURANTS:
        extract_shop_signals(r)
    elapsed_ms = (time.time() - t_start) * 1000

    assert elapsed_ms < 200, \
        f"信号抽取 100+ 家餐厅耗时 {elapsed_ms:.0f}ms，超过 200ms 阈值"
    print(f"✅ 信号抽取性能测试通过：{len(RESTAURANTS)} 家耗时 {elapsed_ms:.0f}ms（<200ms）")


def test_full_ranking_pipeline_performance():
    """
    完整排序流水线性能测试（不含 LLM）：
    parse_intent → extract_signals → build_weights → score + rank
    """
    user_input = "约会，预算150，不想排队，环境安静点"

    t_start = time.time()
    intent = parse_meal_intent(user_input, [])
    signals = [extract_shop_signals(r) for r in RESTAURANTS]
    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)
    elapsed_ms = (time.time() - t_start) * 1000

    assert elapsed_ms < 500, \
        f"完整排序流水线耗时 {elapsed_ms:.0f}ms，超过 500ms 阈值"
    print(f"✅ 完整排序流水线性能测试通过：耗时 {elapsed_ms:.0f}ms（<500ms）")


# ============================================================
# 四、Top-K 测试（LLM 仅增强 Top-K，不全量遍历）
# ============================================================

def test_rank_result_contains_all_scored():
    """
    rank_restaurants 应返回 allScored 字段，包含全量评分结果。
    """
    intent = parse_meal_intent("约会，预算150", [])
    weight_profile = build_weight_profile(intent)
    signals = [extract_shop_signals(r) for r in RESTAURANTS]
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)

    assert "allScored" in rank_result, \
        "rank_result 应包含 allScored 字段"
    assert len(rank_result["allScored"]) == len(RESTAURANTS), \
        f"allScored 应包含全量餐厅，期望 {len(RESTAURANTS)}，实际 {len(rank_result['allScored'])}"
    print(f"✅ allScored 字段测试通过：包含 {len(rank_result['allScored'])} 家餐厅")


def test_top_k_from_all_scored():
    """
    Top-K 应从 allScored 中截取，且数量不超过 10。
    模拟 agent.py 中的 Top-K 逻辑。
    """
    intent = parse_meal_intent("约会，预算150，不想排队", [])
    weight_profile = build_weight_profile(intent)
    signals = [extract_shop_signals(r) for r in RESTAURANTS]
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)

    all_scored = rank_result.get("allScored", [])
    top_k = all_scored[:10]

    # Top-K 不应超过 10
    assert len(top_k) <= 10, \
        f"Top-K 应不超过 10，实际 {len(top_k)}"

    # Top-K 应按分数降序
    for i in range(len(top_k) - 1):
        score_i = top_k[i]["scoreResult"]["decisionScore"]
        score_next = top_k[i + 1]["scoreResult"]["decisionScore"]
        assert score_i >= score_next, \
            f"Top-K 未按分数降序：第 {i} 位 {score_i} < 第 {i+1} 位 {score_next}"

    # Top-K 的第一个应与 decisionRanking 的第一个一致
    if top_k and rank_result["decisionRanking"]:
        top_k_id = top_k[0]["restaurant"].get("id")
        decision_top_id = rank_result["decisionRanking"][0]["restaurant"].get("id")
        assert top_k_id == decision_top_id, \
            f"Top-K 首选 {top_k_id} 与 decisionRanking 首选 {decision_top_id} 不一致"

    print(f"✅ Top-K 截取测试通过：取前 {len(top_k)} 家，按分数降序，与 decisionRanking 首选一致")


def test_agent_top_k_limited_llm_calls():
    """
    验证 Agent 在 full 模式下 LLM 评论信号增强仅对 Top-K（前10家）执行。
    通过 mock LLM 接口验证调用次数。
    """
    import unittest.mock as mock

    agent = MealDecisionAgent()
    # 模拟 LLM 可用 + full 模式
    agent.llm_available = True
    agent.llm_mode = "full"

    # Mock LLM 接口
    with mock.patch("services.agent.llm_extract_review_signals") as mock_llm_extract, \
         mock.patch("services.agent.llm_parse_meal_intent") as mock_llm_intent, \
         mock.patch("services.agent.llm_generate_explanation") as mock_llm_explain, \
         mock.patch("services.agent.is_llm_enabled", return_value=True), \
         mock.patch("services.agent.get_llm_mode", return_value="full"), \
         mock.patch("services.agent.should_fallback_to_rule", return_value=True):

        # LLM intent 解析返回异常使其 fallback 到规则
        mock_llm_intent.return_value = None
        # LLM 信号抽取返回简单结果
        mock_llm_extract.return_value = {"taste_signal": 0.6}
        # LLM 解释返回
        mock_llm_explain.return_value = "LLM 生成的解释"

        result = asyncio.run(agent.decide_meal(
            "约会，预算150，不想排队",
            [],
            RESTAURANTS,
        ))

        # 验证 llm_extract_review_signals 调用次数 ≤ 10
        llm_call_count = mock_llm_extract.call_count
        assert llm_call_count <= 10, \
            f"LLM 评论信号增强调用次数 {llm_call_count} 超过 Top-K=10 限制"

        print(f"✅ Agent Top-K 限制测试通过：LLM 信号增强调用 {llm_call_count} 次（≤10）")


def test_decision_ranking_max_5():
    """
    decisionRanking 和 platformRanking 应最多 5 条。
    """
    intent = parse_meal_intent("约会，预算150", [])
    weight_profile = build_weight_profile(intent)
    signals = [extract_shop_signals(r) for r in RESTAURANTS]
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)

    assert len(rank_result["decisionRanking"]) <= 5, \
        f"decisionRanking 应最多 5 条，实际 {len(rank_result['decisionRanking'])}"
    assert len(rank_result["platformRanking"]) <= 5, \
        f"platformRanking 应最多 5 条，实际 {len(rank_result['platformRanking'])}"
    print(f"✅ 排序榜数量限制测试通过：decisionRanking {len(rank_result['decisionRanking'])} 条，platformRanking {len(rank_result['platformRanking'])} 条")


def test_all_scored_contains_score_results():
    """
    allScored 中每个条目应包含完整的 scoreResult（含 decisionScore、scoreBreakdown 等）。
    """
    intent = parse_meal_intent("味道优先", [])
    weight_profile = build_weight_profile(intent)
    signals = [extract_shop_signals(r) for r in RESTAURANTS]
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile, precomputed_signals=signals)

    all_scored = rank_result.get("allScored", [])
    missing = []
    for sr in all_scored:
        score_result = sr.get("scoreResult", {})
        if "decisionScore" not in score_result:
            missing.append((sr["restaurant"].get("id"), "decisionScore"))
        if "scoreBreakdown" not in score_result:
            missing.append((sr["restaurant"].get("id"), "scoreBreakdown"))

    assert len(missing) == 0, \
        f"allScored 中缺少字段：{missing[:10]}"
    print(f"✅ allScored scoreResult 完整性测试通过：{len(all_scored)} 家均有 decisionScore + scoreBreakdown")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有数据扩充专项测试"""
    print("=" * 60)
    print("数据扩充专项测试")
    print("=" * 60)

    print("\n--- 一、数据规模测试 ---")
    test_data_scale_at_least_90()
    test_data_id_uniqueness()
    test_data_name_uniqueness()
    test_data_cuisine_diversity()
    test_data_all_required_fields_present()
    test_data_no_answer_fields()
    test_data_no_answer_tags()

    print("\n--- 二、字段自洽测试 ---")
    test_score_fields_in_valid_range()
    test_risk_fields_valid_values()
    test_recent_trend_valid_values()
    test_queue_info_consistency()
    test_price_and_value_consistency()
    test_photo_score_and_environment_consistency()
    test_influencer_risk_and_photo_consistency()
    test_reviews_structure()
    test_dishes_structure()
    test_platform_rating_vs_scores_consistency()

    print("\n--- 三、性能测试 ---")
    test_ranking_performance_under_threshold()
    test_signal_extraction_performance()
    test_full_ranking_pipeline_performance()

    print("\n--- 四、Top-K 测试 ---")
    test_rank_result_contains_all_scored()
    test_top_k_from_all_scored()
    test_agent_top_k_limited_llm_calls()
    test_decision_ranking_max_5()
    test_all_scored_contains_score_results()

    print("\n" + "=" * 60)
    print("🎉 所有数据扩充专项测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
