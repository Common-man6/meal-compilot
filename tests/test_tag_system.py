# -*- coding: utf-8 -*-
"""
标签体系纠偏测试模块 —— test_tag_system.py

验证纠偏后的输入体系：
1. 只输入自然语言 → 应能正常解析，不依赖标签
2. 只选标签（无自然语言）→ 应能正常生成画像和权重
3. 自然语言 + 标签融合 → 标签约束优先级高于 NLU 猜测
4. 标签驱动权重变化 → priorityAspects/avoidRisks 驱动权重，场景仅辅助
5. 标签不是硬编码推荐 → 同一标签在不同餐厅数据下结果不同
"""
import sys
import os
import json
import copy
import random

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.tag_registry import (
    TAG_GROUPS, TAG_REGISTRY, TAG_MAPPING,
    LEGACY_TAG_MAP,
    normalize_selected_tags,
    apply_tags_to_meal_intent,
    get_nocode_tag_config,
    get_all_tag_values,
    is_valid_tag,
)
from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile, DEFAULT_WEIGHTS
from services.scorer import score_restaurant, rank_restaurants


# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def _find_top_by_score(ranking):
    """获取排名第一的餐厅"""
    if ranking:
        return ranking[0].get("restaurant", {})
    return {}


# ============================================================
# 1. 只输入自然语言（无标签）
# ============================================================

def test_nl_only_produces_valid_intent():
    """
    纯自然语言输入（无标签）应能正常解析出完整 mealIntent。
    """
    user_input = "今晚约会，预算150，不想排队，味道不能翻车"
    intent = parse_meal_intent(user_input, [])

    assert intent["scene"] == "date", f"场景应为 date，实际为 {intent['scene']}"
    assert intent["budgetMax"] == 150, f"预算应为 150，实际为 {intent['budgetMax']}"
    assert intent["waitToleranceMinutes"] <= 30, f"等位容忍应 <=30，实际为 {intent['waitToleranceMinutes']}"
    assert len(intent["priorityAspects"]) > 0, "优先维度不应为空"
    assert "taste" in intent["priorityAspects"] or "environment" in intent["priorityAspects"], \
        f"约会场景应有 taste 或 environment 优先，实际为 {intent['priorityAspects']}"

    print("✅ 纯自然语言 → 完整 mealIntent 测试通过")


def test_nl_only_produces_valid_weights():
    """
    纯自然语言输入应能正常生成权重。
    """
    user_input = "我只关心味道，服务差点没关系"
    intent = parse_meal_intent(user_input, [])
    wp = build_weight_profile(intent)

    # 应有完整权重
    assert "weights" in wp
    assert len(wp["weights"]) == len(DEFAULT_WEIGHTS), \
        f"权重维度数应与默认一致，实际 {len(wp['weights'])} vs {len(DEFAULT_WEIGHTS)}"

    # taste_score 应显著高于默认
    assert wp["weights"]["taste_score"] > DEFAULT_WEIGHTS["taste_score"], \
        f"口味优先时 taste_score 权重应高于默认 {DEFAULT_WEIGHTS['taste_score']}，实际为 {wp['weights']['taste_score']}"

    # service_score 应低于默认（容忍服务短板）
    assert wp["weights"]["service_score"] < DEFAULT_WEIGHTS["service_score"], \
        f"容忍服务时 service_score 权重应低于默认 {DEFAULT_WEIGHTS['service_score']}，实际为 {wp['weights']['service_score']}"

    print("✅ 纯自然语言 → 权重生成测试通过")


def test_nl_only_produces_valid_ranking():
    """
    纯自然语言输入应能正常产生排序结果。
    """
    user_input = "朋友聚餐，人均100，别太贵"
    intent = parse_meal_intent(user_input, [])
    wp = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, wp)

    assert len(rank_result["decisionRanking"]) > 0, "决策排序不应为空"
    assert len(rank_result["platformRanking"]) > 0, "平台排序不应为空"

    print("✅ 纯自然语言 → 排序生成测试通过")


# ============================================================
# 2. 只选标签（无自然语言）
# ============================================================

def test_tags_only_produces_valid_intent():
    """
    纯标签输入（无自然语言）应能正常生成 mealIntent。
    标签应正确映射到画像字段。
    """
    tags = [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
        {"group": "price", "value": "budget_150", "label": "人均150以内"},
        {"group": "convenience", "value": "no_queue", "label": "不想排队"},
    ]

    intent = parse_meal_intent("", tags)

    # scene 应被标签 override 为 date
    assert intent["scene"] == "date", f"标签约会场景应为 date，实际为 {intent['scene']}"

    # taste_first 标签应追加 taste 到 priorityAspects
    assert "taste" in intent["priorityAspects"], \
        f"taste_first 标签应使 taste 进入 priorityAspects，实际为 {intent['priorityAspects']}"

    # budget_150 标签应设置 budgetMax=150
    assert intent["budgetMax"] == 150, f"budget_150 标签应设置预算为 150，实际为 {intent['budgetMax']}"

    # no_queue 标签应设置 waitToleranceMinutes=15 且 avoidRisks 含 long_queue
    assert intent["waitToleranceMinutes"] == 15, \
        f"no_queue 标签应设置等位容忍为 15，实际为 {intent['waitToleranceMinutes']}"
    assert "long_queue" in intent["avoidRisks"], \
        f"no_queue 标签应追加 long_queue 到 avoidRisks，实际为 {intent['avoidRisks']}"

    print("✅ 纯标签 → mealIntent 映射测试通过")


def test_tags_only_produces_valid_weights():
    """
    纯标签输入应能正常生成权重。
    标签驱动的 priorityAspects 和 avoidRisks 应影响权重。
    """
    tags = [
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
        {"group": "risk", "value": "no_fail", "label": "不要踩雷"},
    ]

    intent = parse_meal_intent("", tags)
    wp = build_weight_profile(intent)

    # taste_first → taste_score 权重提升
    assert wp["weights"]["taste_score"] > DEFAULT_WEIGHTS["taste_score"], \
        f"taste_first 标签应提升 taste_score 权重，实际为 {wp['weights']['taste_score']}"

    # no_fail → riskTolerance=very_low → 风险维度权重提升
    assert intent["riskTolerance"] == "very_low", \
        f"no_fail 标签应设置 riskTolerance=very_low，实际为 {intent['riskTolerance']}"
    assert wp["weights"]["influencer_hype_risk"] > DEFAULT_WEIGHTS["influencer_hype_risk"], \
        f"no_fail 标签应提升网红溢价风险权重，实际为 {wp['weights']['influencer_hype_risk']}"

    print("✅ 纯标签 → 权重生成测试通过")


def test_tags_only_produces_valid_ranking():
    """
    纯标签输入应能正常产生排序结果，且不报错。
    """
    tags = [
        {"group": "scene", "value": "friends", "label": "朋友聚餐"},
        {"group": "cuisine", "value": "火锅", "label": "火锅"},
        {"group": "price", "value": "budget_100", "label": "人均100以内"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
    ]

    intent = parse_meal_intent("", tags)
    wp = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, wp)

    assert len(rank_result["decisionRanking"]) > 0, "决策排序不应为空"

    print("✅ 纯标签 → 排序生成测试通过")


def test_tags_only_empty_input_default():
    """
    无自然语言也无标签时，应有默认画像。
    """
    intent = parse_meal_intent("", [])

    assert intent["scene"] == "casual", f"无输入场景应为 casual，实际为 {intent['scene']}"
    assert len(intent["priorityAspects"]) > 0, "无输入应有默认优先维度"

    print("✅ 无输入 → 默认画像测试通过")


# ============================================================
# 3. 自然语言 + 标签融合（含冲突检测）
# ============================================================

def test_nl_tag_fusion_tag_overrides_nlu():
    """
    标签约束优先级高于 NLU 猜测。
    场景：NL 说"随便吃吃"，但标签选了"约会"→ 场景应为 date。
    """
    user_input = "随便吃吃"
    tags = [{"group": "scene", "value": "date", "label": "约会"}]

    intent_nl_only = parse_meal_intent(user_input, [])
    intent_fused = parse_meal_intent(user_input, tags)

    # 纯 NL → casual
    assert intent_nl_only["scene"] == "casual", \
        f"纯 NL 场景应为 casual，实际为 {intent_nl_only['scene']}"

    # 融合后 → date（标签覆盖 NL）
    assert intent_fused["scene"] == "date", \
        f"标签约会应覆盖 NL casual，场景应为 date，实际为 {intent_fused['scene']}"

    print("✅ 标签覆盖 NLU 猜测测试通过")


def test_nl_tag_fusion_tag_overrides_budget():
    """
    标签中的预算约束应覆盖 NLU 解析的预算。
    NL 说"预算200"，标签选"人均100以内"→ budgetMax 应为 100。
    """
    user_input = "预算200"
    tags = [{"group": "price", "value": "budget_100", "label": "人均100以内"}]

    intent = parse_meal_intent(user_input, tags)

    # 标签预算应覆盖 NL 预算
    assert intent["budgetMax"] == 100, \
        f"标签预算 100 应覆盖 NL 预算 200，实际为 {intent['budgetMax']}"

    print("✅ 标签预算覆盖 NL 预算测试通过")


def test_nl_tag_fusion_tag_appends_priority():
    """
    标签的 append 类型应追加到 NL 已有维度，而非覆盖。
    NL 说"不想排队"→ avoidRisks 含 long_queue
    标签选"不要网红溢价"→ avoidRisks 应追加 influencer_hype
    """
    user_input = "不想排队"
    tags = [{"group": "risk", "value": "no_influencer", "label": "不要网红溢价"}]

    intent = parse_meal_intent(user_input, tags)

    # NL 的 long_queue + 标签的 influencer_hype
    assert "long_queue" in intent["avoidRisks"], \
        f"NL 的 long_queue 应保留，实际为 {intent['avoidRisks']}"
    assert "influencer_hype" in intent["avoidRisks"], \
        f"标签的 influencer_hype 应追加，实际为 {intent['avoidRisks']}"

    print("✅ 标签追加到 NL 已有维度测试通过")


def test_nl_tag_fusion_cuisine_constraint():
    """
    NL + 标签的菜系偏好应合并。
    NL 说"想吃火锅"，标签选"川菜"→ cuisinePreference 应含两者。
    """
    user_input = "想吃火锅"
    tags = [{"group": "cuisine", "value": "中餐-川菜", "label": "川菜"}]

    intent = parse_meal_intent(user_input, tags)

    assert "火锅" in intent["cuisinePreference"], \
        f"NL 的火锅应保留，实际为 {intent['cuisinePreference']}"
    assert "中餐-川菜" in intent["cuisinePreference"], \
        f"标签的川菜应追加，实际为 {intent['cuisinePreference']}"

    print("✅ NL + 标签菜系合并测试通过")


def test_nl_tag_conflict_detection_sichuan_nospicy():
    """
    冲突检测：川菜 + 不吃辣 → 应产生 conflictPoints。
    """
    tags = [
        {"group": "cuisine", "value": "中餐-川菜", "label": "川菜"},
        {"group": "diet", "value": "no_spicy", "label": "不吃辣"},
    ]

    intent = parse_meal_intent("", tags)

    assert len(intent["conflictPoints"]) > 0, \
        f"川菜+不吃辣应产生冲突，实际 conflictPoints 为 {intent['conflictPoints']}"

    # 冲突文本应提到辣
    conflict_text = " ".join(intent["conflictPoints"])
    assert "辣" in conflict_text, f"冲突文本应提到辣，实际为 {conflict_text}"

    print(f"✅ 冲突检测（川菜+不吃辣）测试通过，冲突: {intent['conflictPoints']}")


def test_nl_tag_conflict_detection_japanese_seafood():
    """
    冲突检测：日料 + 海鲜过敏 → 应产生 conflictPoints。
    """
    tags = [
        {"group": "cuisine", "value": "日料", "label": "日料"},
        {"group": "diet", "value": "allergy_seafood", "label": "海鲜过敏"},
    ]

    intent = parse_meal_intent("", tags)

    assert len(intent["conflictPoints"]) > 0, \
        f"日料+海鲜过敏应产生冲突，实际 conflictPoints 为 {intent['conflictPoints']}"

    conflict_text = " ".join(intent["conflictPoints"])
    assert "海鲜" in conflict_text or "日料" in conflict_text, \
        f"冲突文本应提到海鲜或日料，实际为 {conflict_text}"

    print(f"✅ 冲突检测（日料+海鲜过敏）测试通过，冲突: {intent['conflictPoints']}")


def test_nl_tag_conflict_detection_japanese_noraw():
    """
    冲突检测：日料 + 不吃生食 → 应产生 conflictPoints。
    """
    tags = [
        {"group": "cuisine", "value": "日料", "label": "日料"},
        {"group": "diet", "value": "no_raw", "label": "不吃生食"},
    ]

    intent = parse_meal_intent("", tags)

    assert len(intent["conflictPoints"]) > 0, \
        f"日料+不吃生食应产生冲突，实际 conflictPoints 为 {intent['conflictPoints']}"

    print(f"✅ 冲突检测（日料+不吃生食）测试通过，冲突: {intent['conflictPoints']}")


def test_nl_tag_conflict_detection_multiple_diet():
    """
    冲突检测：多重饮食约束（>=3）→ 应产生 conflictPoints。
    """
    tags = [
        {"group": "diet", "value": "no_spicy", "label": "不吃辣"},
        {"group": "diet", "value": "vegetarian", "label": "素食"},
        {"group": "diet", "value": "allergy_seafood", "label": "海鲜过敏"},
    ]

    intent = parse_meal_intent("", tags)

    assert len(intent["conflictPoints"]) > 0, \
        f"3 重饮食约束应产生冲突，实际 conflictPoints 为 {intent['conflictPoints']}"

    print(f"✅ 多重饮食约束冲突检测测试通过，冲突: {intent['conflictPoints']}")


# ============================================================
# 4. 标签驱动权重变化
# ============================================================

def test_priority_aspects_drive_weights_not_scene():
    """
    priorityAspects 应是权重主要驱动，scene 仅辅助。
    对比：相同 priorityAspects 但不同 scene → 核心权重应相近。
    """
    # 两个意图：相同 priorityAspects=[taste]，不同 scene
    tags_taste_date = [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
    ]
    tags_taste_solo = [
        {"group": "scene", "value": "solo", "label": "一个人吃"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
    ]

    intent_date = parse_meal_intent("", tags_taste_date)
    intent_solo = parse_meal_intent("", tags_taste_solo)

    wp_date = build_weight_profile(intent_date)
    wp_solo = build_weight_profile(intent_solo)

    # 核心 taste_score 权重应相近（差异来自场景辅助，不应超过 50%）
    date_taste = wp_date["weights"]["taste_score"]
    solo_taste = wp_solo["weights"]["taste_score"]

    # 场景辅助调整不应超过 50% 的偏差
    max_diff = max(date_taste, solo_taste) * 0.5
    assert abs(date_taste - solo_taste) <= max_diff, \
        f"相同 priorityAspects 不同 scene，taste_score 差异不应过大: date={date_taste}, solo={solo_taste}"

    print(f"✅ priorityAspects 驱动权重（场景仅辅助）测试通过 (date={date_taste:.3f}, solo={solo_taste:.3f})")


def test_avoid_risks_drive_weights():
    """
    avoidRisks 标签应驱动对应风险维度权重提升。
    """
    # 无规避风险
    intent_no_risk = parse_meal_intent("", [
        {"group": "scene", "value": "casual", "label": "快速解决一餐"},
    ])
    wp_no_risk = build_weight_profile(intent_no_risk)

    # 有规避风险：不要网红溢价 + 不要预制菜
    intent_with_risk = parse_meal_intent("", [
        {"group": "scene", "value": "casual", "label": "快速解决一餐"},
        {"group": "risk", "value": "no_influencer", "label": "不要网红溢价"},
        {"group": "risk", "value": "no_prepared_food", "label": "不要预制菜感"},
    ])
    wp_with_risk = build_weight_profile(intent_with_risk)

    # influencer_hype_risk 权重应提升
    assert wp_with_risk["weights"]["influencer_hype_risk"] > wp_no_risk["weights"]["influencer_hype_risk"], \
        f"no_influencer 标签应提升网红溢价风险权重，" \
        f"无规避: {wp_no_risk['weights']['influencer_hype_risk']}, " \
        f"有规避: {wp_with_risk['weights']['influencer_hype_risk']}"

    # prepared_food_risk 权重应提升
    assert wp_with_risk["weights"]["prepared_food_risk"] > wp_no_risk["weights"]["prepared_food_risk"], \
        f"no_prepared_food 标签应提升预制菜风险权重，" \
        f"无规避: {wp_no_risk['weights']['prepared_food_risk']}, " \
        f"有规避: {wp_with_risk['weights']['prepared_food_risk']}"

    print("✅ avoidRisks 驱动风险权重提升测试通过")


def test_different_priority_aspects_different_weights():
    """
    不同 priorityAspects 标签应产生显著不同的权重分布。
    """
    tag_sets = {
        "taste": [{"group": "taste", "value": "taste_first", "label": "味道优先"}],
        "environment": [{"group": "environment", "value": "env_comfortable", "label": "环境舒服"}],
        "value": [{"group": "price", "value": "value_for_money", "label": "性价比高"}],
        "photo": [{"group": "environment", "value": "photo_friendly", "label": "适合拍照"}],
    }

    weight_sets = {}
    for name, tags in tag_sets.items():
        intent = parse_meal_intent("", tags)
        wp = build_weight_profile(intent)
        weight_sets[name] = wp["weights"]

    # taste_first 的 taste_score > env_comfortable 的 taste_score
    assert weight_sets["taste"]["taste_score"] > weight_sets["environment"]["taste_score"], \
        f"taste_first 的口味权重应高于 env_comfortable"

    # env_comfortable 的 environment_score > taste_first 的 environment_score
    assert weight_sets["environment"]["environment_score"] > weight_sets["taste"]["environment_score"], \
        f"env_comfortable 的环境权重应高于 taste_first"

    # value_for_money 的 value_score > taste_first 的 value_score
    assert weight_sets["value"]["value_score"] > weight_sets["taste"]["value_score"], \
        f"value_for_money 的性价比权重应高于 taste_first"

    # photo_friendly 的 photo_social_score > taste_first 的 photo_social_score
    assert weight_sets["photo"]["photo_social_score"] > weight_sets["taste"]["photo_social_score"], \
        f"photo_friendly 的拍照权重应高于 taste_first"

    print("✅ 不同 priorityAspects 产生不同权重测试通过")


def test_diet_constraints_drive_weight():
    """
    dietConstraints 标签应驱动 diet_constraint_match 权重提升。
    """
    intent_no_diet = parse_meal_intent("", [
        {"group": "scene", "value": "casual", "label": "快速解决一餐"},
    ])
    intent_with_diet = parse_meal_intent("", [
        {"group": "scene", "value": "casual", "label": "快速解决一餐"},
        {"group": "diet", "value": "no_spicy", "label": "不吃辣"},
    ])

    wp_no_diet = build_weight_profile(intent_no_diet)
    wp_with_diet = build_weight_profile(intent_with_diet)

    assert wp_with_diet["weights"]["diet_constraint_match"] > wp_no_diet["weights"]["diet_constraint_match"], \
        f"不吃辣标签应提升饮食约束匹配权重，" \
        f"无约束: {wp_no_diet['weights']['diet_constraint_match']}, " \
        f"有约束: {wp_with_diet['weights']['diet_constraint_match']}"

    print("✅ dietConstraints 驱动权重测试通过")


def test_wait_tolerance_tag_drives_weight():
    """
    等位容忍标签应驱动 waiting_risk 权重变化。
    """
    # 赶时间 → waiting_risk 高
    intent_hurry = parse_meal_intent("", [
        {"group": "convenience", "value": "in_hurry", "label": "赶时间"},
    ])
    # 可以等60分钟 → waiting_risk 低
    intent_wait = parse_meal_intent("", [
        {"group": "convenience", "value": "wait_60", "label": "可以等60分钟"},
    ])

    wp_hurry = build_weight_profile(intent_hurry)
    wp_wait = build_weight_profile(intent_wait)

    assert wp_hurry["weights"]["waiting_risk"] > wp_wait["weights"]["waiting_risk"], \
        f"赶时间的等位风险权重应高于可等60分钟，" \
        f"赶时间: {wp_hurry['weights']['waiting_risk']}, 可等: {wp_wait['weights']['waiting_risk']}"

    print("✅ 等位容忍标签驱动权重测试通过")


def test_feature_tags_set_flags():
    """
    feature 组标签应设置对应的布尔标记。
    """
    tags = [
        {"group": "feature", "value": "need_dish_advice", "label": "想知道点什么"},
        {"group": "feature", "value": "need_plan_b", "label": "需要Plan B"},
    ]

    intent = parse_meal_intent("", tags)

    assert intent.get("needsDishAdvice") is True, "need_dish_advice 标签应设置 needsDishAdvice=True"
    assert intent.get("needsPlanB") is True, "need_plan_b 标签应设置 needsPlanB=True"

    print("✅ feature 组标签设置布尔标记测试通过")


# ============================================================
# 5. 标签不是硬编码推荐
# ============================================================

def test_same_tags_different_restaurants_different_results():
    """
    同一标签组合，在不同餐厅数据下应产生不同排序结果。
    证明标签驱动的是权重和约束，而非硬编码的推荐列表。
    """
    tags = [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
        {"group": "price", "value": "budget_150", "label": "人均150以内"},
    ]

    intent = parse_meal_intent("", tags)
    wp = build_weight_profile(intent)

    # 原始数据排序
    original_result = rank_restaurants(RESTAURANTS, intent, wp)
    original_ids = [r["restaurant"].get("id", "") for r in original_result["decisionRanking"][:5]]

    # 创建属性扰乱副本（扰乱原始排序 Top 5 的口味分，确保排序变化）
    modified = copy.deepcopy(RESTAURANTS)

    # 对 Top 5 的餐厅大幅降低口味分（因为标签是"味道优先"，口味权重最高）
    for r in modified:
        if r.get("id") in original_ids:
            r["tasteScore"] = max(1.0, r.get("tasteScore", 3.5) - 2.0)
            r["consistencyScore"] = max(1.0, r.get("consistencyScore", 3.5) - 1.5)

    modified_result = rank_restaurants(modified, intent, wp)
    modified_ids = [r["restaurant"].get("id", "") for r in modified_result["decisionRanking"][:5]]

    # 排序应不同（因为原 Top 5 口味分大幅下降，应被降权）
    assert original_ids != modified_ids, \
        f"属性改变后排序应不同。原始: {original_ids}, 修改后: {modified_ids}"

    print("✅ 同标签不同数据 → 不同排序测试通过")


def test_tags_do_not_determine_fixed_winner():
    """
    标签不应固定决定某个餐厅为首选。
    不同标签组合应产生不同首选。
    """
    tag_combos = {
        "taste_budget": [
            {"group": "taste", "value": "taste_first", "label": "味道优先"},
            {"group": "price", "value": "budget_100", "label": "人均100以内"},
        ],
        "env_photo": [
            {"group": "environment", "value": "env_comfortable", "label": "环境舒服"},
            {"group": "environment", "value": "photo_friendly", "label": "适合拍照"},
        ],
        "value_quick": [
            {"group": "price", "value": "value_for_money", "label": "性价比高"},
            {"group": "convenience", "value": "in_hurry", "label": "赶时间"},
        ],
        "risk_avoid": [
            {"group": "risk", "value": "no_fail", "label": "不要踩雷"},
            {"group": "taste", "value": "taste_baseline", "label": "不能难吃"},
        ],
    }

    top_ids = set()
    for name, tags in tag_combos.items():
        intent = parse_meal_intent("", tags)
        wp = build_weight_profile(intent)
        rank_result = rank_restaurants(RESTAURANTS, intent, wp)
        top = _find_top_by_score(rank_result["decisionRanking"])
        top_ids.add(top.get("id", ""))

    # 至少应有 2 种不同首选（标签组合不同 → 推荐不同）
    assert len(top_ids) >= 2, \
        f"4 种不同标签组合应产生至少 2 种不同首选，实际只有 {len(top_ids)} 种: {top_ids}"

    print(f"✅ 标签不固定首选测试通过（{len(top_ids)} 种不同首选）")


def test_tag_rename_does_not_change_ranking():
    """
    反硬编码核心测试：修改餐厅名称后，标签驱动的排序逻辑不应变化。
    """
    tags = [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
    ]

    intent = parse_meal_intent("", tags)
    wp = build_weight_profile(intent)

    # 原始排序
    original_result = rank_restaurants(RESTAURANTS, intent, wp)
    original_ids = [r["restaurant"].get("id", "") for r in original_result["decisionRanking"]]

    # 改名副本
    renamed = copy.deepcopy(RESTAURANTS)
    for i, r in enumerate(renamed):
        r["name"] = f"随机测试店_{random.randint(1000, 9999)}"

    renamed_result = rank_restaurants(renamed, intent, wp)
    renamed_ids = [r["restaurant"].get("id", "") for r in renamed_result["decisionRanking"]]

    assert original_ids == renamed_ids, \
        f"改名后排序应不变。原始: {original_ids}, 改名后: {renamed_ids}"

    print("✅ 标签驱动排序反硬编码（改名不变）测试通过")


# ============================================================
# 6. 旧格式标签兼容性测试
# ============================================================

def test_legacy_string_tags_compatible():
    """
    旧格式字符串标签应能正常工作。
    """
    old_tags = ["约会推荐", "不想排队", "不能难吃"]

    intent = parse_meal_intent("", old_tags)

    # 约会推荐 → date
    assert intent["scene"] == "date", \
        f"旧标签'约会推荐'应映射到 date，实际为 {intent['scene']}"

    # 不想排队 → no_queue → waitToleranceMinutes=15, avoidRisks 含 long_queue
    assert intent["waitToleranceMinutes"] == 15, \
        f"旧标签'不想排队'应设置等位容忍 15，实际为 {intent['waitToleranceMinutes']}"
    assert "long_queue" in intent["avoidRisks"], \
        f"旧标签'不想排队'应追加 long_queue，实际为 {intent['avoidRisks']}"

    # 不能难吃 → taste_baseline → priorityAspects 含 taste
    assert "taste" in intent["priorityAspects"], \
        f"旧标签'不能难吃'应追加 taste，实际为 {intent['priorityAspects']}"

    print("✅ 旧格式标签兼容性测试通过")


def test_mixed_old_new_tags():
    """
    新旧标签混用应能正常工作。
    """
    mixed_tags = [
        "约会推荐",  # 旧格式
        {"group": "price", "value": "budget_150", "label": "人均150以内"},  # 新格式
    ]

    intent = parse_meal_intent("", mixed_tags)

    assert intent["scene"] == "date", f"旧标签'约会推荐'应映射到 date"
    assert intent["budgetMax"] == 150, f"新标签'人均150以内'应设置预算 150"

    print("✅ 新旧标签混用测试通过")


# ============================================================
# 7. normalize_selected_tags 测试
# ============================================================

def test_normalize_dict_tags():
    """
    新格式标签应正确标准化。
    """
    tags = [
        {"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"},
    ]

    normalized = normalize_selected_tags(tags)

    assert len(normalized) == 2
    assert normalized[0]["group"] == "scene"
    assert normalized[0]["value"] == "date"
    assert normalized[1]["group"] == "taste"
    assert normalized[1]["value"] == "taste_first"

    print("✅ 新格式标签标准化测试通过")


def test_normalize_string_tags():
    """
    旧格式字符串标签应正确映射为标准对象。
    """
    tags = ["约会推荐", "性价比"]

    normalized = normalize_selected_tags(tags)

    assert len(normalized) == 2
    assert normalized[0]["value"] == "date"  # 约会推荐 → date
    assert normalized[1]["value"] == "value_for_money"  # 性价比 → value_for_money

    print("✅ 旧格式标签标准化测试通过")


def test_normalize_unknown_tags():
    """
    未知标签应原样保留（group=unknown）。
    """
    tags = [{"group": "custom", "value": "my_tag", "label": "自定义"}]

    normalized = normalize_selected_tags(tags)

    assert len(normalized) == 1
    assert normalized[0]["group"] == "custom"
    assert normalized[0]["value"] == "my_tag"

    print("✅ 未知标签标准化测试通过")


# ============================================================
# 8. tag_registry 基础设施测试
# ============================================================

def test_tag_registry_completeness():
    """
    TAG_REGISTRY 应包含所有 TAG_GROUPS 中定义的标签。
    """
    all_values = set()
    for group in TAG_GROUPS:
        for tag in group["tags"]:
            all_values.add(tag["value"])

    registry_values = set(TAG_REGISTRY.keys())

    # 所有标签值应在 registry 中
    missing = all_values - registry_values
    assert len(missing) == 0, f"TAG_REGISTRY 缺少标签: {missing}"

    print(f"✅ TAG_REGISTRY 完整性测试通过（{len(all_values)} 个标签）")


def test_tag_mapping_completeness():
    """
    所有 TAG_GROUPS 中的标签都应在 TAG_MAPPING 中有映射规则（可以为空列表）。
    """
    all_values = set()
    for group in TAG_GROUPS:
        for tag in group["tags"]:
            all_values.add(tag["value"])

    for value in all_values:
        assert value in TAG_MAPPING, f"标签 '{value}' 不在 TAG_MAPPING 中"

    print(f"✅ TAG_MAPPING 完整性测试通过（{len(all_values)} 个标签）")


def test_get_nocode_tag_config():
    """
    get_nocode_tag_config 应返回有效的标签配置。
    """
    config = get_nocode_tag_config()

    assert "tagGroups" in config
    assert len(config["tagGroups"]) == len(TAG_GROUPS)

    # 每个标签组应有 group、title、tags
    for group in config["tagGroups"]:
        assert "group" in group
        assert "title" in group
        assert "tags" in group
        assert len(group["tags"]) > 0

    print(f"✅ get_nocode_tag_config 测试通过（{len(config['tagGroups'])} 个标签组）")


def test_is_valid_tag():
    """
    is_valid_tag 应正确判断标签合法性。
    """
    assert is_valid_tag("date") is True
    assert is_valid_tag("taste_first") is True
    assert is_valid_tag("nonexistent_tag_xyz") is False

    # 旧格式标签在 LEGACY_TAG_MAP 中能映射到合法 value 的也应有效
    # (注意: is_valid_tag 检查的是 TAG_REGISTRY 的 key)
    assert is_valid_tag("约会推荐") is True  # 在 LEGACY_TAG_MAP 中映射到 date
    assert is_valid_tag("完全不存在的标签") is False

    print("✅ is_valid_tag 测试通过")


def test_get_all_tag_values():
    """
    get_all_tag_values 应返回包含所有合法标签值的集合。
    """
    values = get_all_tag_values()
    assert "date" in values
    assert "taste_first" in values
    assert len(values) > 50  # 应有较多标签

    print(f"✅ get_all_tag_values 测试通过（{len(values)} 个标签）")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有标签体系测试"""
    print("=" * 60)
    print("标签体系纠偏测试")
    print("=" * 60)

    print("\n--- 1. 只输入自然语言（无标签）---")
    test_nl_only_produces_valid_intent()
    test_nl_only_produces_valid_weights()
    test_nl_only_produces_valid_ranking()

    print("\n--- 2. 只选标签（无自然语言）---")
    test_tags_only_produces_valid_intent()
    test_tags_only_produces_valid_weights()
    test_tags_only_produces_valid_ranking()
    test_tags_only_empty_input_default()

    print("\n--- 3. 自然语言 + 标签融合（含冲突检测）---")
    test_nl_tag_fusion_tag_overrides_nlu()
    test_nl_tag_fusion_tag_overrides_budget()
    test_nl_tag_fusion_tag_appends_priority()
    test_nl_tag_fusion_cuisine_constraint()
    test_nl_tag_conflict_detection_sichuan_nospicy()
    test_nl_tag_conflict_detection_japanese_seafood()
    test_nl_tag_conflict_detection_japanese_noraw()
    test_nl_tag_conflict_detection_multiple_diet()

    print("\n--- 4. 标签驱动权重变化 ---")
    test_priority_aspects_drive_weights_not_scene()
    test_avoid_risks_drive_weights()
    test_different_priority_aspects_different_weights()
    test_diet_constraints_drive_weight()
    test_wait_tolerance_tag_drives_weight()
    test_feature_tags_set_flags()

    print("\n--- 5. 标签不是硬编码推荐 ---")
    test_same_tags_different_restaurants_different_results()
    test_tags_do_not_determine_fixed_winner()
    test_tag_rename_does_not_change_ranking()

    print("\n--- 6. 旧格式标签兼容性 ---")
    test_legacy_string_tags_compatible()
    test_mixed_old_new_tags()

    print("\n--- 7. normalize_selected_tags ---")
    test_normalize_dict_tags()
    test_normalize_string_tags()
    test_normalize_unknown_tags()

    print("\n--- 8. tag_registry 基础设施 ---")
    test_tag_registry_completeness()
    test_tag_mapping_completeness()
    test_get_nocode_tag_config()
    test_is_valid_tag()
    test_get_all_tag_values()

    print("\n" + "=" * 60)
    print("🎉 所有标签体系纠偏测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
