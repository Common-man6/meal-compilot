# -*- coding: utf-8 -*-
"""
数据可信性测试模块 —— test_data_integrity.py

核心测试目标：证明项目不是"对着答案写过程"

测试 1：改名不影响排序 — 排序靠属性不靠名字
测试 2：删除 tags 不应完全崩溃 — 数值字段仍能工作
测试 3：删除 archetype 不影响排序 — 数据中不应有 archetype
测试 4：反事实因子测试 — 改属性应改变排序
测试 5：不同需求不同排序 — 不能所有输入都推荐同一家

禁止项检查：
- 数据中不应存在答案型字段（bestFor, shouldRecommendFor, expectedRank, 等）
- 数据中不应存在场景答案型 tags（约会推荐, 朋友聚会, 商务宴请, 家庭聚餐, 一人食）
- 代码中不应硬编码 name/id/archetype
"""
import sys
import os
import json
import copy
import random

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile
from services.scorer import score_restaurant, rank_restaurants
from services.signal_extractor import extract_shop_signals

# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])

# 答案型字段（不应存在于数据中）
ANSWER_FIELDS = {
    "bestFor", "shouldRecommendFor", "expectedRank", "targetScene",
    "isPlanB", "dateFriendly", "tasteFirstRecommended", "photoRecommended",
    "archetype", "force_top", "expected_rank", "target_restaurant",
}

# 答案型 tags（不应存在于 restaurant.tags 中）
ANSWER_TAGS = {"约会推荐", "朋友聚会", "商务宴请", "家庭聚餐", "一人食"}

# 允许的可观察特征字段
OBSERVABLE_FIELDS = {
    "id", "name", "cuisine", "area", "avgPrice", "distanceMinutes",
    "platformRating", "reviewCount", "tasteScore", "ingredientScore",
    "consistencyScore", "environmentScore", "serviceScore", "valueScore",
    "photoSocialScore", "waitingRisk", "fakeReviewRisk", "influencerHypeRisk",
    "preparedFoodRisk", "recentTrend", "recentNegativeSignals", "queueInfo",
    "recommendedDishes", "riskyDishes", "packages", "reviews", "tags",
}


def _get_ranked_ids(rank_result, n=5):
    """获取排名前 n 的餐厅 ID 列表"""
    return [r["restaurant"].get("id") for r in rank_result["decisionRanking"][:n]]


# ============================================================
# 测试 0：数据中不应存在答案型字段和标签
# ============================================================

def test_no_answer_fields_in_data():
    """
    restaurants.json 中不应存在答案型字段。
    """
    found_fields = set()
    for r in RESTAURANTS:
        for key in r.keys():
            if key in ANSWER_FIELDS:
                found_fields.add(key)

    assert len(found_fields) == 0, \
        f"数据中存在答案型字段: {found_fields}，应移除"

    print("✅ 数据中无答案型字段")


def test_no_answer_tags_in_data():
    """
    restaurant.tags 中不应存在场景答案型标签。
    """
    found_tags = set()
    for r in RESTAURANTS:
        for tag in r.get("tags", []):
            if tag in ANSWER_TAGS:
                found_tags.add(tag)

    assert len(found_tags) == 0, \
        f"数据中存在答案型 tags: {found_tags}，应移除"

    print("✅ 数据中无场景答案型 tags")


def test_all_fields_are_observable():
    """
    所有字段都应是可观察特征或元数据字段。
    """
    non_observable = set()
    for r in RESTAURANTS:
        for key in r.keys():
            if key not in OBSERVABLE_FIELDS:
                non_observable.add(key)

    if non_observable:
        print(f"⚠️ 发现非标准字段: {non_observable}（可能是合法字段但需确认）")
    else:
        print("✅ 所有字段均为可观察特征或元数据")


# ============================================================
# 测试 1：改名不影响排序
# ============================================================

def test_rename_does_not_change_ranking():
    """
    反硬编码核心测试：修改餐厅名称后，排序逻辑不应发生本质变化。
    如果排序靠的是属性而非店名，改名后结果应一致。
    """
    user_inputs = [
        "约会，预算150，不想排队，环境安静点",
        "我只关心味道，服务差点没关系",
    ]

    for user_input in user_inputs:
        intent = parse_meal_intent(user_input, [])
        weight_profile = build_weight_profile(intent)

        # 原始排序
        original_result = rank_restaurants(RESTAURANTS, intent, weight_profile)
        original_ids = _get_ranked_ids(original_result, 5)

        # 创建改名副本
        renamed = copy.deepcopy(RESTAURANTS)
        for i, r in enumerate(renamed):
            r["name"] = f"随机测试店_{random.randint(1000, 9999)}"

        # 改名后排序
        renamed_result = rank_restaurants(renamed, intent, weight_profile)
        renamed_ids = _get_ranked_ids(renamed_result, 5)

        # 排序结果应完全一致
        assert original_ids == renamed_ids, \
            f"改名后排序应不变。输入: {user_input}，原始: {original_ids}, 改名后: {renamed_ids}"

    print("✅ 改名不影响排序测试通过（2 种输入）")


# ============================================================
# 测试 2：删除 tags 不应完全崩溃
# ============================================================

def test_removing_tags_does_not_crash():
    """
    删除所有 descriptive tags 后，算法仍能基于数值字段运行。
    排名可以略变，但不能完全失效。
    """
    user_input = "约会，预算150，不想排队"
    intent = parse_meal_intent(user_input, [])
    weight_profile = build_weight_profile(intent)

    # 原始排序
    original_result = rank_restaurants(RESTAURANTS, intent, weight_profile)
    original_score = original_result["decisionRanking"][0]["score"] if original_result["decisionRanking"] else 0

    # 删除所有 tags
    no_tags = copy.deepcopy(RESTAURANTS)
    for r in no_tags:
        r["tags"] = []

    # 无 tags 排序
    no_tags_result = rank_restaurants(no_tags, intent, weight_profile)
    no_tags_score = no_tags_result["decisionRanking"][0]["score"] if no_tags_result["decisionRanking"] else 0

    # 算法仍能正常运行（不崩溃）
    assert len(no_tags_result["decisionRanking"]) > 0, "删除 tags 后算法不应崩溃"

    # 首选分数差异不应太大（tags 影响有限，核心靠数值字段）
    score_diff = abs(original_score - no_tags_score)
    assert score_diff < 1.0, \
        f"删除 tags 后分数差异过大: 原始={original_score}, 无tags={no_tags_score}, 差={score_diff}"

    print(f"✅ 删除 tags 不崩溃测试通过（原始分: {original_score:.2f}, 无tags分: {no_tags_score:.2f}, 差: {score_diff:.2f}）")


# ============================================================
# 测试 3：删除 archetype 不影响排序
# ============================================================

def test_no_archetype_in_data():
    """
    数据中不应存在 archetype 字段。
    如果存在，删除后排序应不变。
    """
    has_archetype = any("archetype" in r for r in RESTAURANTS)

    if has_archetype:
        # 删除 archetype 后排序应不变
        user_input = "约会，预算150"
        intent = parse_meal_intent(user_input, [])
        weight_profile = build_weight_profile(intent)

        original_result = rank_restaurants(RESTAURANTS, intent, weight_profile)
        original_ids = _get_ranked_ids(original_result, 5)

        no_arch = copy.deepcopy(RESTAURANTS)
        for r in no_arch:
            r.pop("archetype", None)

        no_arch_result = rank_restaurants(no_arch, intent, weight_profile)
        no_arch_ids = _get_ranked_ids(no_arch_result, 5)

        assert original_ids == no_arch_ids, \
            f"删除 archetype 后排序应不变: {original_ids} vs {no_arch_ids}"

        print("⚠️ archetype 字段存在但已验证删除后不影响排序")
    else:
        print("✅ 数据中无 archetype 字段")


# ============================================================
# 测试 4：反事实因子测试
# ============================================================

def test_counterfactual_waiting_risk():
    """
    反事实测试：将一家高等待店的 waitingRisk 从 high 改为 low，
    在"不想排队"输入下，它的分数应上升。
    """
    # 找一家高等待的餐厅
    high_wait = [r for r in RESTAURANTS if r.get("waitingRisk") == "high"]
    if not high_wait:
        print("⚠️ 无高等待餐厅，跳过反事实等位测试")
        return

    test_r = high_wait[0]
    intent = parse_meal_intent("不想排队，赶时间", [])
    weight_profile = build_weight_profile(intent)

    # 原始分数
    signals_orig = extract_shop_signals(test_r)
    score_orig = score_restaurant(test_r, intent, weight_profile, precomputed_signals=signals_orig)
    original_score = score_orig["decisionScore"]

    # 修改 waitingRisk → low
    modified = copy.deepcopy(test_r)
    modified["waitingRisk"] = "low"
    modified["queueInfo"]["estimatedWaitMinutes"] = 5

    signals_mod = extract_shop_signals(modified)
    score_mod = score_restaurant(modified, intent, weight_profile, precomputed_signals=signals_mod)
    modified_score = score_mod["decisionScore"]

    assert modified_score > original_score, \
        f"降低等待风险后分数应上升: 原始={original_score}, 修改后={modified_score}"

    print(f"✅ 反事实等位测试通过（{test_r['name']}: 高等位={original_score:.2f} → 低等位={modified_score:.2f}）")


def test_counterfactual_taste_score():
    """
    反事实测试：将一家味道高的店的 tasteScore 降低，
    在"味道优先"输入下，它的分数应下降。
    """
    # 找一家味道高的餐厅
    high_taste = [r for r in RESTAURANTS if r.get("tasteScore", 0) >= 4.5]
    if not high_taste:
        print("⚠️ 无高分口味餐厅，跳过反事实口味测试")
        return

    test_r = high_taste[0]
    intent = parse_meal_intent("我只关心味道，服务差点没关系", [])
    weight_profile = build_weight_profile(intent)

    # 原始分数
    signals_orig = extract_shop_signals(test_r)
    score_orig = score_restaurant(test_r, intent, weight_profile, precomputed_signals=signals_orig)
    original_score = score_orig["decisionScore"]

    # 降低 tasteScore
    modified = copy.deepcopy(test_r)
    modified["tasteScore"] = 2.5  # 大幅降低

    signals_mod = extract_shop_signals(modified)
    score_mod = score_restaurant(modified, intent, weight_profile, precomputed_signals=signals_mod)
    modified_score = score_mod["decisionScore"]

    assert modified_score < original_score, \
        f"降低口味分数后分数应下降: 原始={original_score}, 修改后={modified_score}"

    print(f"✅ 反事实口味测试通过（{test_r['name']}: 高口味={original_score:.2f} → 低口味={modified_score:.2f}）")


def test_counterfactual_environment_score():
    """
    反事实测试：将一家环境好的店的 environmentScore 降低，
    在"约会"输入下，它的分数应下降。
    """
    high_env = [r for r in RESTAURANTS if r.get("environmentScore", 0) >= 4.5]
    if not high_env:
        print("⚠️ 无高分环境餐厅，跳过反事实环境测试")
        return

    test_r = high_env[0]
    intent = parse_meal_intent("约会，环境安静点", [])
    weight_profile = build_weight_profile(intent)

    signals_orig = extract_shop_signals(test_r)
    score_orig = score_restaurant(test_r, intent, weight_profile, precomputed_signals=signals_orig)
    original_score = score_orig["decisionScore"]

    modified = copy.deepcopy(test_r)
    modified["environmentScore"] = 2.5

    signals_mod = extract_shop_signals(modified)
    score_mod = score_restaurant(modified, intent, weight_profile, precomputed_signals=signals_mod)
    modified_score = score_mod["decisionScore"]

    assert modified_score < original_score, \
        f"降低环境分数后分数应下降: 原始={original_score}, 修改后={modified_score}"

    print(f"✅ 反事实环境测试通过（{test_r['name']}: 高环境={original_score:.2f} → 低环境={modified_score:.2f}）")


# ============================================================
# 测试 5：不同需求不同排序
# ============================================================

def test_different_needs_different_rankings():
    """
    不同用户需求应产生不同的排序结果。
    不能所有输入都推荐同一家店。
    """
    test_inputs = [
        "我只关心味道，服务差点没关系",
        "想找拍照出片的店，但不能难吃",
        "约会，不想排队，环境安静点",
        "一个人吃，附近优先，快一点",
    ]

    top_ids = []
    intent_snapshots = []
    weight_snapshots = []

    for user_input in test_inputs:
        intent = parse_meal_intent(user_input, [])
        weight_profile = build_weight_profile(intent)
        rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

        if rank_result["decisionRanking"]:
            top = rank_result["decisionRanking"][0]["restaurant"]
            top_ids.append(top.get("id", ""))
        else:
            top_ids.append("")

        intent_snapshots.append({
            "scene": intent.get("scene"),
            "priorityAspects": intent.get("priorityAspects", []),
        })
        weight_snapshots.append(weight_profile["weights"])

    # 验证 mealIntent 不同
    scenes = [s["scene"] for s in intent_snapshots]
    unique_scenes = set(scenes)
    assert len(unique_scenes) >= 2, \
        f"不同输入应产生不同场景，实际: {scenes}"

    # 验证 weightProfile 不同
    w0 = weight_snapshots[0]
    w_others = weight_snapshots[1:]
    has_diff = any(
        any(abs(w0.get(k, 0) - w.get(k, 0)) > 0.3 for k in w0.keys())
        for w in w_others
    )
    assert has_diff, "不同输入的权重应有显著差异"

    # 验证 topRecommendation 不完全相同
    unique_tops = set(top_ids)
    assert len(unique_tops) >= 2, \
        f"不同输入应产生不同的首选推荐，实际全部为: {unique_tops}"

    print(f"✅ 不同需求不同排序测试通过（{len(unique_tops)} 种不同首选，{len(unique_scenes)} 种场景）")


# ============================================================
# 测试 6：scorer 不读取 name/id/archetype
# ============================================================

def test_scorer_ignores_name_and_id():
    """
    scorer 的 decisionScore 不应依赖 name 或 id。
    修改 name/id 后分数应完全不变。
    """
    test_r = RESTAURANTS[0]
    intent = parse_meal_intent("约会，预算150", [])
    weight_profile = build_weight_profile(intent)

    signals = extract_shop_signals(test_r)
    score_orig = score_restaurant(test_r, intent, weight_profile, precomputed_signals=signals)

    # 修改 name 和 id
    modified = copy.deepcopy(test_r)
    modified["name"] = "随机改名测试店"
    modified["id"] = "fake_id_999"

    signals_mod = extract_shop_signals(modified)
    score_mod = score_restaurant(modified, intent, weight_profile, precomputed_signals=signals_mod)

    assert score_mod["decisionScore"] == score_orig["decisionScore"], \
        f"修改 name/id 后分数应不变: 原始={score_orig['decisionScore']}, 修改后={score_mod['decisionScore']}"

    print("✅ scorer 不依赖 name/id 测试通过")


def test_scorer_no_archetype_dependency():
    """
    如果给数据添加 archetype 字段，scorer 分数应不变。
    """
    test_r = RESTAURANTS[0]
    intent = parse_meal_intent("约会，预算150", [])
    weight_profile = build_weight_profile(intent)

    signals = extract_shop_signals(test_r)
    score_orig = score_restaurant(test_r, intent, weight_profile, precomputed_signals=signals)

    # 添加 archetype 字段
    modified = copy.deepcopy(test_r)
    modified["archetype"] = "influencer_photo_shop"

    signals_mod = extract_shop_signals(modified)
    score_mod = score_restaurant(modified, intent, weight_profile, precomputed_signals=signals_mod)

    assert score_mod["decisionScore"] == score_orig["decisionScore"], \
        f"添加 archetype 后分数应不变: 原始={score_orig['decisionScore']}, 修改后={score_mod['decisionScore']}"

    print("✅ scorer 不依赖 archetype 测试通过")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有数据可信性测试"""
    print("=" * 60)
    print("数据可信性测试 —— 证明项目不是'对着答案写过程'")
    print("=" * 60)

    print("\n--- 0. 数据中不应存在答案型字段/标签 ---")
    test_no_answer_fields_in_data()
    test_no_answer_tags_in_data()
    test_all_fields_are_observable()

    print("\n--- 1. 改名不影响排序 ---")
    test_rename_does_not_change_ranking()

    print("\n--- 2. 删除 tags 不应完全崩溃 ---")
    test_removing_tags_does_not_crash()

    print("\n--- 3. 删除 archetype 不影响排序 ---")
    test_no_archetype_in_data()

    print("\n--- 4. 反事实因子测试 ---")
    test_counterfactual_waiting_risk()
    test_counterfactual_taste_score()
    test_counterfactual_environment_score()

    print("\n--- 5. 不同需求不同排序 ---")
    test_different_needs_different_rankings()

    print("\n--- 6. scorer 不读取 name/id/archetype ---")
    test_scorer_ignores_name_and_id()
    test_scorer_no_archetype_dependency()

    print("\n" + "=" * 60)
    print("🎉 所有数据可信性测试通过！")
    print("证明：项目不是'对着答案写过程'")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
