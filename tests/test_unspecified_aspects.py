# -*- coding: utf-8 -*-
"""
未提及要素测试模块 —— test_unspecified_aspects.py

核心测试目标：
1. 用户未提预算/等位/距离时，这些要素不应作为硬约束
2. 用户明确提了预算/等位/距离时，应作为硬约束
3. penaltyReasons 中 constraint_level 应正确区分 hard / soft / info
4. reviewer 不应对未提及要素报硬约束失败
5. explainer 文案不应将默认值说成用户要求
6. plan_b 不应对未提及要素做硬约束过滤
7. dish_advisor 不应将默认预算当用户要求
"""
import sys
import os
import json
import asyncio

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.intent_parser import parse_meal_intent, validate_meal_intent
from services.weight_profile import build_weight_profile
from services.scorer import score_restaurant, rank_restaurants
from services.signal_extractor import extract_shop_signals
from services.reviewer import review_decision
from services.explainer import generate_restaurant_explanation, generate_why_ranking_changed
from services.plan_b import generate_plan_b
from services.dish_advisor import generate_dish_advice


# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


# ============================================================
# 1. Intent Parser 测试：未提及要素应为 None
# ============================================================

def test_unspecified_budget_is_none():
    """
    用户未提预算时，budgetMax 应为 None（而非默认 200）
    """
    intent = parse_meal_intent("今晚约会，不想排队", [])
    assert intent["budgetMax"] is None, \
        f"未提预算时 budgetMax 应为 None，实际为 {intent['budgetMax']}"

    # 同时应出现在 unspecifiedAspects 中
    assert "budget" in intent.get("unspecifiedAspects", []), \
        f"未提预算时 unspecifiedAspects 应包含 'budget'，实际为 {intent['unspecifiedAspects']}"

    print("✅ 未提预算 → budgetMax=None 测试通过")


def test_unspecified_wait_is_none():
    """
    用户未提等位容忍时，waitToleranceMinutes 应为 None（而非默认 30）
    """
    intent = parse_meal_intent("今晚约会，预算150", [])
    assert intent["waitToleranceMinutes"] is None, \
        f"未提等位时 waitToleranceMinutes 应为 None，实际为 {intent['waitToleranceMinutes']}"

    assert "wait" in intent.get("unspecifiedAspects", []), \
        f"未提等位时 unspecifiedAspects 应包含 'wait'，实际为 {intent['unspecifiedAspects']}"

    print("✅ 未提等位 → waitToleranceMinutes=None 测试通过")


def test_unspecified_distance_is_none():
    """
    用户未提距离容忍时，distanceToleranceMinutes 应为 None（而非默认 25）
    """
    intent = parse_meal_intent("今晚约会，不想排队", [])
    assert intent["distanceToleranceMinutes"] is None, \
        f"未提距离时 distanceToleranceMinutes 应为 None，实际为 {intent['distanceToleranceMinutes']}"

    assert "distance" in intent.get("unspecifiedAspects", []), \
        f"未提距离时 unspecifiedAspects 应包含 'distance'，实际为 {intent['unspecifiedAspects']}"

    print("✅ 未提距离 → distanceToleranceMinutes=None 测试通过")


def test_specified_budget_is_value():
    """
    用户明确提了预算时，budgetMax 应为具体值
    """
    intent = parse_meal_intent("朋友聚餐，人均100，别太贵", [])
    assert intent["budgetMax"] == 100, \
        f"提了预算 100 时 budgetMax 应为 100，实际为 {intent['budgetMax']}"

    assert "budget" in intent.get("explicitConstraints", []), \
        f"提了预算时 explicitConstraints 应包含 'budget'，实际为 {intent['explicitConstraints']}"

    assert "budget" not in intent.get("unspecifiedAspects", []), \
        f"提了预算时 unspecifiedAspects 不应包含 'budget'"

    print("✅ 明确预算 → budgetMax=100 测试通过")


def test_specified_wait_is_value():
    """
    用户明确提了不想排队时，waitToleranceMinutes 应为具体值
    """
    intent = parse_meal_intent("不想排队", [])
    assert intent["waitToleranceMinutes"] is not None, \
        f"提了不想排队时 waitToleranceMinutes 不应为 None"

    assert intent["waitToleranceMinutes"] <= 15, \
        f"不想排队时 waitToleranceMinutes 应 <=15，实际为 {intent['waitToleranceMinutes']}"

    print("✅ 明确等位 → waitToleranceMinutes 有值 测试通过")


def test_explicit_constraints_vs_unspecified():
    """
    explicitConstraints 和 unspecifiedAspects 应互不重叠
    """
    # 场景1：什么都提
    intent_full = parse_meal_intent("约会，预算150，不想排队，不要太远", [])
    # 场景2：什么都不提
    intent_empty = parse_meal_intent("随便吃点", [])

    explicit_full = set(intent_full.get("explicitConstraints", []))
    unspecified_full = set(intent_full.get("unspecifiedAspects", []))

    # explicit 和 unspecified 不应有交集
    overlap = explicit_full & unspecified_full
    assert len(overlap) == 0, \
        f"explicit 和 unspecified 不应重叠，交集: {overlap}"

    explicit_empty = set(intent_empty.get("explicitConstraints", []))
    unspecified_empty = set(intent_empty.get("unspecifiedAspects", []))
    overlap_empty = explicit_empty & unspecified_empty
    assert len(overlap_empty) == 0, \
        f"空输入时 explicit 和 unspecified 也不应重叠，交集: {overlap_empty}"

    print("✅ explicitConstraints 与 unspecifiedAspects 互不重叠 测试通过")


# ============================================================
# 2. Scorer 测试：未提及要素不触发硬约束
# ============================================================

def test_scorer_no_budget_hard_constraint_when_unspecified():
    """
    用户未提预算时，scorer 不应产生 over_budget 硬约束警告
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None

    weight_profile = build_weight_profile(intent)

    # 找一家比较贵的餐厅
    expensive = [r for r in RESTAURANTS if r.get("avgPrice", 0) > 200]
    if not expensive:
        print("⚠️ 无高端餐厅，跳过预算硬约束测试")
        return

    result = score_restaurant(expensive[0], intent, weight_profile)

    # 不应有 over_budget 类型的硬约束
    hard_warnings = result.get("hardConstraintWarnings", [])
    over_budget_hard = [w for w in hard_warnings if w.get("type") == "budget_hard_constraint"]
    assert len(over_budget_hard) == 0, \
        f"未提预算时不应有预算硬约束警告，实际有: {over_budget_hard}"

    # penaltyReasons 中也不应有 constraint_level=hard 的 over_budget
    over_budget_penalty = [p for p in result.get("penaltyReasons", [])
                          if p.get("type") == "over_budget"]
    assert len(over_budget_penalty) == 0, \
        f"未提预算时不应有 over_budget 惩罚，实际有: {over_budget_penalty}"

    print("✅ Scorer 未提预算 → 无预算硬约束 测试通过")


def test_scorer_no_wait_hard_constraint_when_unspecified():
    """
    用户未提等位容忍时，scorer 不应产生 queue_exceeds_tolerance 硬约束警告
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["waitToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)

    # 找一家等位很长的餐厅
    long_wait = [r for r in RESTAURANTS if r.get("queueInfo", {}).get("estimatedWaitMinutes", 0) > 45]
    if not long_wait:
        print("⚠️ 无长等位餐厅，跳过等位硬约束测试")
        return

    result = score_restaurant(long_wait[0], intent, weight_profile)

    # 不应有 queue_exceeds_tolerance 类型的硬约束
    hard_warnings = result.get("hardConstraintWarnings", [])
    queue_hard = [w for w in hard_warnings if w.get("type") == "wait_hard_constraint"]
    assert len(queue_hard) == 0, \
        f"未提等位容忍时不应有等位硬约束警告，实际有: {queue_hard}"

    # penaltyReasons 中可以有 long_wait_info，但不应有 queue_exceeds_tolerance
    queue_exceeds = [p for p in result.get("penaltyReasons", [])
                    if p.get("type") == "queue_exceeds_tolerance"]
    assert len(queue_exceeds) == 0, \
        f"未提等位容忍时不应有 queue_exceeds_tolerance 惩罚，实际有: {queue_exceeds}"

    # 可能有 long_wait_info（info 级别），这是正确的
    long_wait_info = [p for p in result.get("penaltyReasons", [])
                     if p.get("type") == "long_wait_info"]
    if long_wait_info:
        assert long_wait_info[0].get("constraint_level") == "info", \
            f"long_wait_info 应为 info 级别，实际为 {long_wait_info[0].get('constraint_level')}"

    print("✅ Scorer 未提等位 → 无等位硬约束（仅有 info 级提醒） 测试通过")


def test_scorer_no_distance_hard_constraint_when_unspecified():
    """
    用户未提距离容忍时，scorer 不应产生 too_far 硬约束警告
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["distanceToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)

    # 找一家距离较远的餐厅
    far = [r for r in RESTAURANTS if r.get("distanceMinutes", 0) > 35]
    if not far:
        print("⚠️ 无远距离餐厅，跳过距离硬约束测试")
        return

    result = score_restaurant(far[0], intent, weight_profile)

    # 不应有 too_far 类型的硬约束
    hard_warnings = result.get("hardConstraintWarnings", [])
    too_far_hard = [w for w in hard_warnings if "distance" in w.get("type", "").lower()]
    assert len(too_far_hard) == 0, \
        f"未提距离容忍时不应有距离硬约束警告，实际有: {too_far_hard}"

    # penaltyReasons 中不应有 constraint_level=hard 的距离惩罚
    too_far_penalty = [p for p in result.get("penaltyReasons", [])
                      if p.get("type") == "too_far"]
    assert len(too_far_penalty) == 0, \
        f"未提距离容忍时不应有 too_far 惩罚，实际有: {too_far_penalty}"

    # 可能有 far_distance_info（info 级别），这是正确的
    far_info = [p for p in result.get("penaltyReasons", [])
               if p.get("type") == "far_distance_info"]
    if far_info:
        assert far_info[0].get("constraint_level") == "info", \
            f"far_distance_info 应为 info 级别，实际为 {far_info[0].get('constraint_level')}"

    print("✅ Scorer 未提距离 → 无距离硬约束（仅有 info 级提醒） 测试通过")


def test_scorer_hard_constraint_when_specified():
    """
    用户明确提了预算时，scorer 应产生 over_budget 硬约束
    """
    intent = parse_meal_intent("朋友聚餐，人均50", [])
    assert intent["budgetMax"] == 50

    weight_profile = build_weight_profile(intent)

    # 找一家贵的餐厅（超过50*1.2=60）
    expensive = [r for r in RESTAURANTS if r.get("avgPrice", 0) > 60]
    if not expensive:
        print("⚠️ 无足够贵的餐厅，跳过")
        return

    result = score_restaurant(expensive[0], intent, weight_profile)

    # 应有 over_budget 惩罚
    over_budget = [p for p in result.get("penaltyReasons", [])
                  if p.get("type") == "over_budget"]
    assert len(over_budget) > 0, \
        f"明确预算 50 元但餐厅超 60 元，应有 over_budget 惩罚"

    # constraint_level 应为 hard
    assert over_budget[0].get("constraint_level") == "hard", \
        f"明确提了预算时的超预算应为 hard 级别，实际为 {over_budget[0].get('constraint_level')}"

    print("✅ Scorer 明确预算 → 超预算产生 hard 约束 测试通过")


def test_scorer_constraint_levels_correct():
    """
    penaltyReasons 中 constraint_level 应正确区分：
    - hard: 用户明确提了且违反
    - info: 用户未提，系统仅提醒
    """
    # 场景1：用户什么都提了
    intent_explicit = parse_meal_intent("约会，预算80，不想排队，不要太远", [])
    weight_explicit = build_weight_profile(intent_explicit)

    # 找一家贵的、远的长等位餐厅
    test_r = next((r for r in RESTAURANTS
                   if r.get("avgPrice", 0) > 100
                   and r.get("distanceMinutes", 0) > 30
                   and r.get("queueInfo", {}).get("estimatedWaitMinutes", 0) > 20),
                  RESTAURANTS[0])

    result_explicit = score_restaurant(test_r, intent_explicit, weight_explicit)

    # 明确约束违反应为 hard
    hard_penalties = [p for p in result_explicit.get("penaltyReasons", [])
                     if p.get("constraint_level") == "hard"]
    # 至少应有一些 hard 约束（如果餐厅确实违反了）
    print(f"  明确约束场景 hard 级惩罚: {len(hard_penalties)} 个")

    # 场景2：用户什么都不提
    intent_implicit = parse_meal_intent("随便吃点", [])
    weight_implicit = build_weight_profile(intent_implicit)

    result_implicit = score_restaurant(test_r, intent_implicit, weight_implicit)

    # 未提及要素不应有 hard 级惩罚
    hard_for_unspecified = [p for p in result_implicit.get("penaltyReasons", [])
                           if p.get("constraint_level") == "hard"
                           and p.get("type") in ("over_budget", "queue_exceeds_tolerance", "too_far")]
    assert len(hard_for_unspecified) == 0, \
        f"未提预算/等位/距离时不应有 hard 级惩罚，实际有: {hard_for_unspecified}"

    print("✅ constraint_level 正确区分 hard/info 测试通过")


# ============================================================
# 3. Reviewer 测试：未提及要素不触发硬约束失败
# ============================================================

def test_reviewer_no_budget_fail_when_unspecified():
    """
    用户未提预算时，reviewer 不应因预算硬约束失败
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    review = review_decision(rank_result, intent)

    # 预算硬约束检查不应失败
    budget_check = [c for c in review.get("checks", [])
                   if "预算" in c.get("name", "")]
    for check in budget_check:
        if "未提及" in check.get("name", ""):
            # 未提及的检查应总是通过
            assert check["passed"] is True, \
                f"未提及预算的检查应通过，实际: {check}"
        else:
            # 如果是硬约束检查，也不应失败（因为用户没提预算）
            assert check["passed"] is True, \
                f"用户未提预算时预算硬约束检查不应失败: {check}"

    print("✅ Reviewer 未提预算 → 不因预算硬约束失败 测试通过")


def test_reviewer_no_wait_fail_when_unspecified():
    """
    用户未提等位容忍时，reviewer 不应因等位硬约束失败
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["waitToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    review = review_decision(rank_result, intent)

    # 等位硬约束检查不应失败
    wait_checks = [c for c in review.get("checks", [])
                  if "等位" in c.get("name", "")]
    for check in wait_checks:
        if "未提及" in check.get("name", ""):
            assert check["passed"] is True, \
                f"未提及等位的检查应通过，实际: {check}"
        else:
            assert check["passed"] is True, \
                f"用户未提等位时等位硬约束检查不应失败: {check}"

    print("✅ Reviewer 未提等位 → 不因等位硬约束失败 测试通过")


def test_reviewer_no_distance_fail_when_unspecified():
    """
    用户未提距离容忍时，reviewer 不应因距离硬约束失败
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["distanceToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    review = review_decision(rank_result, intent)

    # 距离硬约束检查不应失败
    dist_checks = [c for c in review.get("checks", [])
                  if "距离" in c.get("name", "")]
    for check in dist_checks:
        if "未提及" in check.get("name", ""):
            assert check["passed"] is True, \
                f"未提及距离的检查应通过，实际: {check}"
        else:
            assert check["passed"] is True, \
                f"用户未提距离时距离硬约束检查不应失败: {check}"

    print("✅ Reviewer 未提距离 → 不因距离硬约束失败 测试通过")


def test_reviewer_hard_constraint_when_specified():
    """
    用户明确提了预算且首选超预算时，reviewer 应报告硬约束失败
    """
    # 低预算场景
    intent = parse_meal_intent("人均50，随便吃吃", [])
    assert intent["budgetMax"] == 50

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    review = review_decision(rank_result, intent)

    # 检查是否有预算硬约束检查（可能通过也可能不通过，取决于首选是否超预算）
    budget_checks = [c for c in review.get("checks", [])
                    if "预算" in c.get("name", "") and "未提及" not in c.get("name", "")]
    # 应该有预算检查项（因为用户明确提了预算）
    assert len(budget_checks) > 0, \
        "用户明确提了预算，应有预算硬约束检查"

    print(f"✅ Reviewer 明确预算 → 有预算检查项 测试通过")


# ============================================================
# 4. Explainer 测试：文案不把默认值当用户要求
# ============================================================

def test_explainer_no_default_budget_in_text():
    """
    用户未提预算时，explainer 文案不应出现"预算 200 元"
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    # 检查排序变化解释
    explanation_text = generate_why_ranking_changed(
        rank_result.get("downgradedHighScoreShops", []),
        intent,
        None,
    )

    # 不应出现"预算 200 元"这种默认值文案
    assert "预算 200" not in explanation_text, \
        f"未提预算时解释文案不应出现'预算 200'，实际: {explanation_text[:200]}"

    print("✅ Explainer 未提预算 → 文案不含默认预算值 测试通过")


def test_explainer_no_default_wait_tolerance_in_text():
    """
    用户未提等位容忍时，explainer 文案不应出现"容忍范围内"
    """
    intent = parse_meal_intent("今晚约会，预算200", [])
    assert intent["waitToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    if rank_result["decisionRanking"]:
        top_r = rank_result["decisionRanking"][0]["restaurant"]
        # 重新计算 score_result 以获取完整的评分结构（含 decisionScore）
        signals = extract_shop_signals(top_r)
        score_result = score_restaurant(top_r, intent, weight_profile, precomputed_signals=signals)

        explanation = generate_restaurant_explanation(
            top_r, intent, score_result
        )

        # 检查推荐理由中不应有"在您容忍范围内"且暗示等位容忍的文案
        reasons = explanation.get("recommendationReasons", [])
        wait_tolerance_reasons = [r for r in reasons if "容忍范围" in r and "等位" in r]
        assert len(wait_tolerance_reasons) == 0, \
            f"未提等位容忍时不应有'在您容忍范围内'等位文案: {wait_tolerance_reasons}"

    print("✅ Explainer 未提等位 → 文案不含默认容忍值 测试通过")


# ============================================================
# 5. Plan B 测试：未提及要素不做硬约束过滤
# ============================================================

def test_plan_b_no_budget_filter_when_unspecified():
    """
    用户未提预算时，Plan B 不应因预算硬约束淘汰候选
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None

    top = RESTAURANTS[0]
    candidates = RESTAURANTS[1:]

    plan_b = generate_plan_b(top, candidates, intent)

    # Plan B 应能正常生成（不会因为默认预算200而淘汰所有候选）
    # 或者至少不会因为"超出预算 200"而淘汰
    if plan_b:
        # 检查 constraintGuarantees 不应包含默认预算文案
        guarantees = plan_b.get("constraintGuarantees", [])
        for g in guarantees:
            assert "预算 200" not in g, \
                f"未提预算时 constraintGuarantees 不应含默认预算 200: {g}"

    print("✅ Plan B 未提预算 → 不因默认预算淘汰候选 测试通过")


def test_plan_b_no_wait_filter_when_unspecified():
    """
    用户未提等位容忍时，Plan B 不应因等位硬约束淘汰候选
    """
    intent = parse_meal_intent("今晚约会，预算200", [])
    assert intent["waitToleranceMinutes"] is None

    top = RESTAURANTS[0]
    candidates = RESTAURANTS[1:]

    plan_b = generate_plan_b(top, candidates, intent)

    if plan_b:
        # 不应有 "超出容忍" 相关文案
        guarantees = plan_b.get("constraintGuarantees", [])
        for g in guarantees:
            if "容忍" in g and "等位" in g:
                # 如果出现，说明用了默认容忍值
                assert False, f"未提等位容忍时不应出现容忍相关文案: {g}"

    print("✅ Plan B 未提等位 → 不因默认等位容忍淘汰候选 测试通过")


# ============================================================
# 6. Dish Advisor 测试：未提及预算不影响建议
# ============================================================

def test_dish_advisor_no_default_budget_in_strategy():
    """
    用户未提预算时，dish_advisor 策略不应提及"超预算"
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None

    restaurant = RESTAURANTS[0]
    advice = generate_dish_advice(restaurant, intent)

    strategy = advice.get("orderingStrategy", "")
    # 策略中不应出现"超您预算"（因为用户没提预算）
    assert "超您预算" not in strategy, \
        f"未提预算时策略不应有'超您预算': {strategy}"

    print("✅ Dish Advisor 未提预算 → 策略不含'超您预算' 测试通过")


# ============================================================
# 7. Weight Profile 测试：未提及要素不触发权重提升
# ============================================================

def test_weight_no_budget_boost_when_unspecified():
    """
    用户未提预算时，weight_profile 不应提升预算匹配权重
    """
    intent_unspecified = parse_meal_intent("今晚约会", [])
    intent_specified_low = parse_meal_intent("约会，人均50", [])

    wp_unspecified = build_weight_profile(intent_unspecified)
    wp_specified_low = build_weight_profile(intent_specified_low)

    # 明确低预算时 budget_match 权重应更高
    assert wp_specified_low["weights"]["budget_match"] > wp_unspecified["weights"]["budget_match"], \
        (f"明确低预算时 budget_match 权重应高于未提预算时，"
         f"指定: {wp_specified_low['weights']['budget_match']}, "
         f"未提: {wp_unspecified['weights']['budget_match']}")

    print("✅ Weight Profile 未提预算 → 不提升预算权重 测试通过")


def test_weight_no_wait_boost_when_unspecified():
    """
    用户未提等位容忍时，weight_profile 不应提升等位风险权重
    """
    intent_unspecified = parse_meal_intent("今晚约会", [])
    intent_specified = parse_meal_intent("约会，不想排队", [])

    wp_unspecified = build_weight_profile(intent_unspecified)
    wp_specified = build_weight_profile(intent_specified)

    # 明确不想排队时 waiting_risk 权重应更高
    assert wp_specified["weights"]["waiting_risk"] > wp_unspecified["weights"]["waiting_risk"], \
        (f"明确不想排队时 waiting_risk 权重应高于未提等位时，"
         f"指定: {wp_specified['weights']['waiting_risk']}, "
         f"未提: {wp_unspecified['weights']['waiting_risk']}")

    print("✅ Weight Profile 未提等位 → 不提升等位权重 测试通过")


def test_weight_no_distance_boost_when_unspecified():
    """
    用户未提距离容忍时，weight_profile 不应提升距离权重
    """
    intent_unspecified = parse_meal_intent("今晚约会", [])
    intent_specified_near = parse_meal_intent("约会，不要太远", [])

    wp_unspecified = build_weight_profile(intent_unspecified)
    wp_specified_near = build_weight_profile(intent_specified_near)

    # 明确要近时 distance_minutes 权重应更高
    assert wp_specified_near["weights"]["distance_minutes"] > wp_unspecified["weights"]["distance_minutes"], \
        (f"明确要近时 distance_minutes 权重应高于未提距离时，"
         f"指定: {wp_specified_near['weights']['distance_minutes']}, "
         f"未提: {wp_unspecified['weights']['distance_minutes']}")

    print("✅ Weight Profile 未提距离 → 不提升距离权重 测试通过")


# ============================================================
# 8. 综合端到端测试
# ============================================================

def test_e2e_unspecified_no_false_hard_constraints():
    """
    端到端测试：用户只说"随便吃点"，系统不应产生任何基于默认值的硬约束警告
    """
    intent = parse_meal_intent("随便吃点", [])
    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)
    review = review_decision(rank_result, intent)

    # 检查 review 不应有因默认值而失败的检查
    failed_checks = [c for c in review.get("checks", []) if not c.get("passed", True)]

    # 所有与预算/等位/距离相关的失败都不应该出现
    for check in failed_checks:
        name = check.get("name", "")
        # 不应出现"预算硬约束"失败（因为用户没提预算）
        assert "预算硬约束" not in name or "未提及" in name, \
            f"随便吃吃场景不应有预算硬约束失败: {check}"
        assert "等位硬约束" not in name or "未提及" in name, \
            f"随便吃吃场景不应有等位硬约束失败: {check}"
        assert "距离硬约束" not in name or "未提及" in name, \
            f"随便吃吃场景不应有距离硬约束失败: {check}"

    # 检查 scorer 结果：首选餐厅不应有基于默认值的硬约束警告
    if rank_result["decisionRanking"]:
        top_r = rank_result["decisionRanking"][0]["restaurant"]
        top_score = score_restaurant(top_r, intent, weight_profile)
        hard_warnings = top_score.get("hardConstraintWarnings", [])

        # 不应有基于默认值的硬约束
        default_value_warnings = [w for w in hard_warnings
                                 if w.get("type") in ("budget_hard_constraint", "wait_hard_constraint")]
        assert len(default_value_warnings) == 0, \
            f"随便吃吃场景不应有基于默认值的硬约束: {default_value_warnings}"

    print("✅ 端到端：随便吃点 → 无基于默认值的硬约束 测试通过")


def test_e2e_specified_constraints_work():
    """
    端到端测试：用户明确提了预算/等位/距离时，硬约束应生效
    """
    intent = parse_meal_intent("人均50，不想排队，不要太远", [])

    assert intent["budgetMax"] == 50
    assert intent["waitToleranceMinutes"] is not None
    assert intent["distanceToleranceMinutes"] is not None

    weight_profile = build_weight_profile(intent)

    # 找一家明显违反所有约束的餐厅
    violating = [r for r in RESTAURANTS
                if r.get("avgPrice", 0) > 60
                and r.get("queueInfo", {}).get("estimatedWaitMinutes", 0) > 20
                and r.get("distanceMinutes", 0) > 30]

    if not violating:
        print("⚠️ 无明显违反约束的餐厅，跳过")
        return

    result = score_restaurant(violating[0], intent, weight_profile)

    # 应有 hard 级惩罚
    hard_penalties = [p for p in result.get("penaltyReasons", [])
                     if p.get("constraint_level") == "hard"]
    assert len(hard_penalties) > 0, \
        f"明确约束被违反时应有 hard 级惩罚，实际: {result.get('penaltyReasons', [])}"

    print(f"✅ 端到端：明确约束 → hard 级惩罚生效（{len(hard_penalties)} 个） 测试通过")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有未提及要素测试"""
    print("=" * 60)
    print("未提及要素测试 —— 确保不会将默认值当成用户要求")
    print("=" * 60)

    print("\n--- 1. Intent Parser 测试 ---")
    test_unspecified_budget_is_none()
    test_unspecified_wait_is_none()
    test_unspecified_distance_is_none()
    test_specified_budget_is_value()
    test_specified_wait_is_value()
    test_explicit_constraints_vs_unspecified()

    print("\n--- 2. Scorer 测试 ---")
    test_scorer_no_budget_hard_constraint_when_unspecified()
    test_scorer_no_wait_hard_constraint_when_unspecified()
    test_scorer_no_distance_hard_constraint_when_unspecified()
    test_scorer_hard_constraint_when_specified()
    test_scorer_constraint_levels_correct()

    print("\n--- 3. Reviewer 测试 ---")
    test_reviewer_no_budget_fail_when_unspecified()
    test_reviewer_no_wait_fail_when_unspecified()
    test_reviewer_no_distance_fail_when_unspecified()
    test_reviewer_hard_constraint_when_specified()

    print("\n--- 4. Explainer 测试 ---")
    test_explainer_no_default_budget_in_text()
    test_explainer_no_default_wait_tolerance_in_text()

    print("\n--- 5. Plan B 测试 ---")
    test_plan_b_no_budget_filter_when_unspecified()
    test_plan_b_no_wait_filter_when_unspecified()

    print("\n--- 6. Dish Advisor 测试 ---")
    test_dish_advisor_no_default_budget_in_strategy()

    print("\n--- 7. Weight Profile 测试 ---")
    test_weight_no_budget_boost_when_unspecified()
    test_weight_no_wait_boost_when_unspecified()
    test_weight_no_distance_boost_when_unspecified()

    print("\n--- 8. 综合端到端测试 ---")
    test_e2e_unspecified_no_false_hard_constraints()
    test_e2e_specified_constraints_work()

    print("\n" + "=" * 60)
    print("🎉 所有未提及要素测试通过！")
    print("核心验证：未提及要素 → 不作为硬约束；明确要素 → 作为硬约束")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
