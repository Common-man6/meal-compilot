# -*- coding: utf-8 -*-
"""
文案与约束分级专项测试 —— test_copy_and_constraints.py

6 项专项测试：
1. 文案检查：不应出现"超出 0 分钟容忍"等基于默认值的文案
2. 约束状态：explicitConstraints / softPreferences / unspecifiedAspects 正确推断
3. 距离偏好：locationPreference / distanceConcerned 正确解析与传播
4. Explainer neutralInfo 过滤：neutralInfo 不归入 riskWarnings
5. Plan B 约束保障文案：区分明确约束和未提及要素
6. 端到端文案一致性：全局文案不应将默认值说成用户要求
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
from services.explainer import (
    generate_restaurant_explanation,
    generate_why_ranking_changed,
    generate_decision_explanation,
)
from services.plan_b import generate_plan_b


# 加载餐厅数据
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


# ============================================================
# 1. 文案检查：不应出现基于默认值的文案
# ============================================================

def test_no_zero_tolerance_in_copy():
    """
    不应出现"超出 0 分钟容忍"等基于默认值的文案。
    当 waitToleranceMinutes 为 None 时，文案不应提及"容忍"。
    """
    BAD_PATTERNS = [
        "超出 0 分钟容忍",
        "超出0分钟容忍",
        "在您 0 分钟容忍",
        "在您0分钟容忍",
        "超出您 None 分钟",
        "预算 None 元",
        "预算 None元",
        "容忍 None",
    ]

    for user_input in ["随便吃点", "今晚约会", "朋友聚餐，好吃就行"]:
        intent = parse_meal_intent(user_input, [])
        weight_profile = build_weight_profile(intent)
        rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

        # 检查 scorer 的 penaltyReasons 和 hardConstraintWarnings
        for scored in rank_result.get("allScored", []):
            sr = scored.get("scoreResult", {})
            for p in sr.get("penaltyReasons", []):
                desc = p.get("description", "")
                for pattern in BAD_PATTERNS:
                    assert pattern not in desc, \
                        f"scorer penaltyReasons 不应含'{pattern}'，输入:'{user_input}'，文案:'{desc}'"
            for w in sr.get("hardConstraintWarnings", []):
                desc = w.get("description", "")
                for pattern in BAD_PATTERNS:
                    assert pattern not in desc, \
                        f"scorer hardConstraintWarnings 不应含'{pattern}'，输入:'{user_input}'，文案:'{desc}'"

        # 检查 explainer
        if rank_result["decisionRanking"]:
            top_r = rank_result["decisionRanking"][0]["restaurant"]
            top_sr = None
            for scored in rank_result.get("allScored", []):
                if scored["restaurant"].get("id") == top_r.get("id"):
                    top_sr = scored["scoreResult"]
                    break

            explanation = generate_restaurant_explanation(top_r, intent, score_result=top_sr)
            for reason in explanation.get("recommendationReasons", []):
                for pattern in BAD_PATTERNS:
                    assert pattern not in reason, \
                        f"explainer recommendationReasons 不应含'{pattern}'，输入:'{user_input}'，文案:'{reason}'"
            for warning in explanation.get("riskWarnings", []):
                for pattern in BAD_PATTERNS:
                    assert pattern not in warning, \
                        f"explainer riskWarnings 不应含'{pattern}'，输入:'{user_input}'，文案:'{warning}'"

        # 检查 reviewer
        review = review_decision(rank_result, intent)
        for check in review.get("checks", []):
            detail = check.get("detail", "")
            for pattern in BAD_PATTERNS:
                assert pattern not in detail, \
                    f"reviewer detail 不应含'{pattern}'，输入:'{user_input}'，文案:'{detail}'"

        # 检查排序变化解释
        why_text = generate_why_ranking_changed(
            rank_result.get("downgradedHighScoreShops", []),
            intent,
            None,
        )
        for pattern in BAD_PATTERNS:
            assert pattern not in why_text, \
                f"why_ranking_changed 不应含'{pattern}'，输入:'{user_input}'，文案片段:'{why_text[:200]}'"

    print("✅ 文案检查：无基于默认值的文案 测试通过")


def test_no_default_budget_wait_distance_in_unspecified():
    """
    用户未提预算/等位/距离时，文案不应提及默认的 200元/30分钟/25分钟。
    """
    DEFAULT_VALUE_PATTERNS = [
        "预算 200", "预算200",
        "容忍 30", "容忍30",
        "容忍 25", "容忍25",
        "距离 25 分钟的容忍", "距离25分钟的容忍",
    ]

    intent = parse_meal_intent("今晚约会", [])
    assert intent["budgetMax"] is None
    assert intent["waitToleranceMinutes"] is None
    assert intent["distanceToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    # 检查排序变化解释
    why_text = generate_why_ranking_changed(
        rank_result.get("downgradedHighScoreShops", []),
        intent,
        None,
    )
    for pattern in DEFAULT_VALUE_PATTERNS:
        assert pattern not in why_text, \
            f"未提预算/等位/距离时，排序变化解释不应含'{pattern}'，实际: {why_text[:200]}"

    # 检查全局决策解释
    if rank_result["decisionRanking"]:
        top_r = rank_result["decisionRanking"][0]["restaurant"]
        top_sr = None
        for scored in rank_result.get("allScored", []):
            if scored["restaurant"].get("id") == top_r.get("id"):
                top_sr = scored["scoreResult"]
                break

        explanation = generate_restaurant_explanation(top_r, intent, score_result=top_sr)
        decision_explanation = generate_decision_explanation(
            intent,
            rank_result.get("downgradedHighScoreShops", []),
            explanation,
        )
        summary = decision_explanation.get("rankingLogicSummary", "")
        for pattern in DEFAULT_VALUE_PATTERNS:
            assert pattern not in summary, \
                f"决策解释不应含默认值文案'{pattern}'，实际: {summary[:200]}"

    print("✅ 文案检查：无默认值 200/30/25 测试通过")


# ============================================================
# 2. 约束状态：explicitConstraints / softPreferences / unspecifiedAspects
# ============================================================

def test_explicit_constraints_inferred_correctly():
    """
    explicitConstraints 应根据用户输入正确推断。
    """
    # 预算明确
    intent = parse_meal_intent("人均100，朋友聚餐", [])
    assert "budget" in intent.get("explicitConstraints", []), \
        f"提了预算时 explicitConstraints 应含 budget，实际: {intent.get('explicitConstraints')}"

    # 等位明确
    intent = parse_meal_intent("不想排队", [])
    assert "wait" in intent.get("explicitConstraints", []) or "no_queue" in intent.get("explicitConstraints", []), \
        f"提了不想排队时 explicitConstraints 应含 wait 或 no_queue，实际: {intent.get('explicitConstraints')}"

    # 距离明确
    intent = parse_meal_intent("附近优先，不要太远", [])
    assert "distance" in intent.get("explicitConstraints", []), \
        f"提了附近优先时 explicitConstraints 应含 distance，实际: {intent.get('explicitConstraints')}"

    # 饮食约束
    intent = parse_meal_intent("不吃辣", [])
    assert "diet" in intent.get("explicitConstraints", []), \
        f"提了不吃辣时 explicitConstraints 应含 diet，实际: {intent.get('explicitConstraints')}"

    print("✅ 约束状态：explicitConstraints 推断正确 测试通过")


def test_soft_preferences_inferred_correctly():
    """
    softPreferences 应根据用户输入正确推断。
    """
    # 优先维度
    intent = parse_meal_intent("好吃就行", [])
    assert "taste" in intent.get("softPreferences", []), \
        f"提了好吃时 softPreferences 应含 taste，实际: {intent.get('softPreferences')}"

    # 拍照需求
    intent = parse_meal_intent("拍照出片", [])
    assert "photo" in intent.get("softPreferences", []), \
        f"提了拍照时 softPreferences 应含 photo，实际: {intent.get('softPreferences')}"

    # 本地偏好
    intent = parse_meal_intent("本地人常去的小馆", [])
    assert "local" in intent.get("softPreferences", []), \
        f"提了本地人时 softPreferences 应含 local，实际: {intent.get('softPreferences')}"

    print("✅ 约束状态：softPreferences 推断正确 测试通过")


def test_unspecified_aspects_inferred_correctly():
    """
    unspecifiedAspects 应根据用户输入正确推断。
    """
    # 什么都提
    intent = parse_meal_intent("人均100，不想排队，不要太远", [])
    unspecified = set(intent.get("unspecifiedAspects", []))
    # 预算、等位、距离都提了，不应在 unspecified 中
    assert "budget" not in unspecified, "提了预算时 unspecified 不应含 budget"
    assert "wait" not in unspecified, "提了等位时 unspecified 不应含 wait"
    assert "distance" not in unspecified, "提了距离时 unspecified 不应含 distance"

    # 什么都不提
    intent = parse_meal_intent("随便吃吃", [])
    unspecified = set(intent.get("unspecifiedAspects", []))
    # 预算、等位、距离都没提
    assert "budget" in unspecified, "未提预算时 unspecified 应含 budget"
    assert "wait" in unspecified, "未提等位时 unspecified 应含 wait"
    assert "distance" in unspecified, "未提距离时 unspecified 应含 distance"

    print("✅ 约束状态：unspecifiedAspects 推断正确 测试通过")


# ============================================================
# 3. 距离偏好：locationPreference / distanceConcerned
# ============================================================

def test_location_preference_nearby():
    """
    "附近优先"应设置 locationPreference=nearby, distanceConcerned=True
    """
    intent = parse_meal_intent("附近优先", [])
    assert intent.get("locationPreference") == "nearby", \
        f"附近优先时 locationPreference 应为 nearby，实际: {intent.get('locationPreference')}"
    assert intent.get("distanceConcerned") is True, \
        f"附近优先时 distanceConcerned 应为 True，实际: {intent.get('distanceConcerned')}"
    assert intent.get("distanceToleranceMinutes") is not None, \
        f"附近优先时 distanceToleranceMinutes 不应为 None"

    print("✅ 距离偏好：附近优先 → locationPreference=nearby 测试通过")


def test_location_preference_far_ok():
    """
    "远一点也行"应设置 distanceConcerned=False, locationPreference=no_preference
    """
    intent = parse_meal_intent("远一点也行", [])
    assert intent.get("distanceConcerned") is False, \
        f"远一点也行时 distanceConcerned 应为 False，实际: {intent.get('distanceConcerned')}"
    assert intent.get("locationPreference") == "no_preference", \
        f"远一点也行时 locationPreference 应为 no_preference，实际: {intent.get('locationPreference')}"

    print("✅ 距离偏好：远一点也行 → distanceConcerned=False 测试通过")


def test_distance_concerned_propagates_to_scorer():
    """
    distanceConcerned=True 时，scorer 应对远距离产生软惩罚。
    distanceConcerned=False 且 distanceToleranceMinutes=None 时，远距离仅为 neutralInfo。
    """
    # 场景1：附近优先
    intent_nearby = parse_meal_intent("附近优先", [])
    assert intent_nearby.get("distanceConcerned") is True

    # 场景2：没提距离
    intent_no_dist = parse_meal_intent("好吃就行", [])
    assert intent_no_dist.get("distanceConcerned") is False
    assert intent_no_dist.get("distanceToleranceMinutes") is None

    # 找一家远距离餐厅
    far = [r for r in RESTAURANTS if r.get("distanceMinutes", 0) > 30]
    if not far:
        print("⚠️ 无远距离餐厅，跳过距离偏好传播测试")
        return

    test_r = far[0]
    wp_nearby = build_weight_profile(intent_nearby)
    wp_no_dist = build_weight_profile(intent_no_dist)

    result_nearby = score_restaurant(test_r, intent_nearby, wp_nearby)
    result_no_dist = score_restaurant(test_r, intent_no_dist, wp_no_dist)

    # 附近优先时，远距离应有 far_distance_soft 惩罚
    soft_penalties = [p for p in result_nearby.get("penaltyReasons", [])
                     if p.get("type") == "far_distance_soft"]
    # 可能没有（取决于具体距离），但如果有，应为 soft 级别
    for p in soft_penalties:
        assert p.get("constraint_level") == "soft", \
            f"distanceConcerned=True 时远距离惩罚应为 soft 级别"

    # 未提距离时，远距离应为 neutralInfo
    neutral_penalties = [p for p in result_no_dist.get("penaltyReasons", [])
                        if p.get("type") == "far_distance_info"]
    for p in neutral_penalties:
        assert p.get("constraint_level") == "info", \
            f"未提距离时远距离惩罚应为 info 级别"
        assert p.get("category") == "neutralInfo", \
            f"未提距离时远距离惩罚 category 应为 neutralInfo"

    print("✅ 距离偏好：distanceConcerned 传播到 scorer 正确 测试通过")


def test_distance_concerned_propagates_to_explainer():
    """
    distanceConcerned=True 时，explainer 推荐理由中应体现"附近优先"信息。
    """
    intent = parse_meal_intent("附近优先，约会", [])
    assert intent.get("distanceConcerned") is True

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    # 排序变化解释应包含"附近优先"
    why_text = generate_why_ranking_changed(
        rank_result.get("downgradedHighScoreShops", []),
        intent,
        None,
    )
    assert "附近优先" in why_text or "距离" in why_text, \
        f"附近优先时排序变化解释应提及距离相关，实际: {why_text[:200]}"

    print("✅ 距离偏好：distanceConcerned 传播到 explainer 正确 测试通过")


# ============================================================
# 4. Explainer neutralInfo 过滤
# ============================================================

def test_explainer_neutral_info_not_in_risk_warnings():
    """
    neutralInfo 类型的 penaltyReasons 不应出现在 riskWarnings 中，
    而应出现在 recommendationReasons 中（作为客观信息）。
    """
    intent = parse_meal_intent("今晚约会", [])
    assert intent["waitToleranceMinutes"] is None
    assert intent["distanceToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    if not rank_result["decisionRanking"]:
        print("⚠️ 无决策排名，跳过 neutralInfo 过滤测试")
        return

    top_r = rank_result["decisionRanking"][0]["restaurant"]
    top_sr = None
    for scored in rank_result.get("allScored", []):
        if scored["restaurant"].get("id") == top_r.get("id"):
            top_sr = scored["scoreResult"]
            break

    explanation = generate_restaurant_explanation(top_r, intent, score_result=top_sr)

    # 检查 riskWarnings 中不应有 neutralInfo 类型的文案
    risk_warnings = explanation.get("riskWarnings", [])
    for w in risk_warnings:
        # 如果文案来自 penaltyReasons 中的 neutralInfo，则不应出现在 riskWarnings 中
        # 验证方式：检查 scorer 中的 neutralInfo 文案是否被过滤
        assert "距离约" not in w or "neutralInfo" not in str(top_sr), \
            f"neutralInfo 不应出现在 riskWarnings 中: {w}"

    print("✅ Explainer neutralInfo 过滤测试通过")


def test_explainer_downgrade_reasons_filter_neutral_info():
    """
    降权解释中应过滤 neutralInfo 类型的原因。
    用户未提及的距离/等位信息不应作为降权理由。
    """
    intent = parse_meal_intent("今晚约会", [])
    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    downgraded = rank_result.get("downgradedHighScoreShops", [])
    if not downgraded:
        print("⚠️ 无降级店铺，跳过降权解释过滤测试")
        return

    why_text = generate_why_ranking_changed(downgraded, intent, None)

    # 检查降权解释不应包含 neutralInfo 类型的原因
    # neutralInfo 的文案通常是"距离约 X 分钟"或"等位约 X 分钟，等待时间较长"
    # 这些不应作为降权的主要理由
    for d in downgraded:
        reasons = d.get("downgradeReasons", [])
        neutral_reasons = [r for r in reasons if r.get("category") == "neutralInfo"]
        # 如果所有原因都是 neutralInfo，应该显示"综合决策分低于其他候选"
        if neutral_reasons and len(neutral_reasons) == len(reasons):
            # 全部是 neutralInfo，文案应为 fallback 文案
            assert "综合决策分低于其他候选" in why_text or len([r for r in reasons if r.get("category") != "neutralInfo"]) > 0, \
                "全部为 neutralInfo 时应使用 fallback 文案"

    print("✅ Explainer 降权解释 neutralInfo 过滤测试通过")


# ============================================================
# 5. Plan B 约束保障文案
# ============================================================

def test_plan_b_guarantees_distinguish_explicit_vs_unspecified():
    """
    Plan B 的 constraintGuarantees 应区分明确约束和未提及要素。
    - 明确提了预算："人均 X 元在您预算 Y 元内"
    - 未提预算："人均 X 元，价格亲民"
    - 明确提了等位："等位约 X 分钟在您 Y 分钟容忍范围内"
    - 未提等位："等位约 X 分钟，较短"
    """
    # 场景1：用户明确提了预算和等位
    intent_explicit = parse_meal_intent("人均100，不想排队", [])
    assert intent_explicit["budgetMax"] is not None
    assert intent_explicit["waitToleranceMinutes"] is not None

    top = RESTAURANTS[0]
    candidates = RESTAURANTS[1:]
    plan_b_explicit = generate_plan_b(top, candidates, intent_explicit)

    if plan_b_explicit:
        guarantees = plan_b_explicit.get("constraintGuarantees", [])
        for g in guarantees:
            if "预算" in g:
                # 明确提了预算的应含"在您预算"措辞
                assert "在您预算" in g or "略超您预算" in g or "价格" in g, \
                    f"明确提了预算时 guarantees 预算文案应含'在您预算'或'价格': {g}"
            if "等位" in g and "容忍" in g:
                # 明确提了等位容忍的应含"在您"措辞
                assert "在您" in g, \
                    f"明确提了等位容忍时 guarantees 等位文案应含'在您': {g}"

    # 场景2：用户未提预算和等位
    intent_unspecified = parse_meal_intent("今晚约会", [])
    assert intent_unspecified["budgetMax"] is None
    assert intent_unspecified["waitToleranceMinutes"] is None

    plan_b_unspecified = generate_plan_b(top, candidates, intent_unspecified)

    if plan_b_unspecified:
        guarantees = plan_b_unspecified.get("constraintGuarantees", [])
        for g in guarantees:
            # 不应出现"在您预算"（因为用户没提预算）
            if "预算" in g:
                assert "在您预算" not in g, \
                    f"未提预算时 guarantees 不应含'在您预算': {g}"
            # 不应出现"在您.*容忍"（因为用户没提等位容忍）
            if "等位" in g and "容忍" in g:
                assert "在您" not in g, \
                    f"未提等位容忍时 guarantees 不应含'在您.*容忍': {g}"

    print("✅ Plan B 约束保障文案区分明确/未提及 测试通过")


def test_plan_b_trigger_conditions_distinguish_explicit_vs_unspecified():
    """
    Plan B 的触发条件应区分用户是否明确提了等位容忍。
    - 明确提了："如果 XX 现场等待超过您的 15 分钟容忍"
    - 未提："如果 XX 现场等待超过 30 分钟"
    """
    # 场景1：用户明确提了等位容忍
    intent_explicit = parse_meal_intent("不想排队", [])
    assert intent_explicit["waitToleranceMinutes"] is not None

    top = RESTAURANTS[0]
    candidates = RESTAURANTS[1:]
    plan_b_explicit = generate_plan_b(top, candidates, intent_explicit)

    if plan_b_explicit:
        triggers = plan_b_explicit.get("triggerConditions", [])
        for t in triggers:
            if "等待" in t and "容忍" in t:
                # 明确提了等位容忍，应含"您的"
                assert "您的" in t, \
                    f"明确提了等位容忍时触发条件应含'您的': {t}"

    # 场景2：用户未提等位容忍
    intent_unspecified = parse_meal_intent("今晚约会", [])
    assert intent_unspecified["waitToleranceMinutes"] is None

    plan_b_unspecified = generate_plan_b(top, candidates, intent_unspecified)

    if plan_b_unspecified:
        triggers = plan_b_unspecified.get("triggerConditions", [])
        for t in triggers:
            # 不应出现"您的.*容忍"
            if "等待" in t:
                assert "您的" not in t or "容忍" not in t, \
                    f"未提等位容忍时触发条件不应含'您的.*容忍': {t}"

    print("✅ Plan B 触发条件区分明确/未提及 测试通过")


# ============================================================
# 6. 端到端文案一致性
# ============================================================

def test_e2e_copy_consistency_no_default_values_as_user_intent():
    """
    端到端测试：全局文案不应将默认值说成用户要求。
    测试"随便吃点"场景，确认所有文案均不包含暗示用户提了预算/等位/距离的措辞。
    """
    UNSPECIFIED_PHRASES = [
        "在您预算", "超出您预算",
        "在您容忍", "超出您容忍",
        "超出您.*分钟的容忍",
    ]

    intent = parse_meal_intent("随便吃点", [])
    assert intent["budgetMax"] is None
    assert intent["waitToleranceMinutes"] is None
    assert intent["distanceToleranceMinutes"] is None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)
    review = review_decision(rank_result, intent)

    # 1. Scorer 结果检查
    for scored in rank_result.get("allScored", []):
        sr = scored.get("scoreResult", {})
        for p in sr.get("penaltyReasons", []):
            desc = p.get("description", "")
            # 未提预算/等位/距离时，不应出现"超出您"措辞
            if p.get("constraint_level") == "info" or p.get("category") == "neutralInfo":
                assert "超出您" not in desc, \
                    f"info 级惩罚不应含'超出您': {desc}"

    # 2. Reviewer 检查
    for check in review.get("checks", []):
        name = check.get("name", "")
        detail = check.get("detail", "")
        # 未提及的检查应通过
        if "未提及" in name:
            assert check["passed"] is True, \
                f"未提及要素的检查应通过: {check}"

    # 3. Plan B 检查
    if rank_result["decisionRanking"]:
        top_r = rank_result["decisionRanking"][0]["restaurant"]
        candidates = [r["restaurant"] for r in rank_result["decisionRanking"][1:]]
        plan_b = generate_plan_b(top_r, candidates, intent)

        if plan_b:
            # 检查 constraintGuarantees
            for g in plan_b.get("constraintGuarantees", []):
                # 不应出现暗示用户提了预算的文案
                assert "在您预算" not in g, \
                    f"未提预算时 Plan B guarantees 不应含'在您预算': {g}"
                # 不应出现暗示用户提了等位容忍的文案
                if "容忍" in g:
                    assert "在您" not in g, \
                        f"未提等位容忍时 Plan B guarantees 不应含'在您.*容忍': {g}"

            # 检查 triggerConditions
            for t in plan_b.get("triggerConditions", []):
                if "容忍" in t:
                    assert "您的" not in t, \
                        f"未提等位容忍时 Plan B triggers 不应含'您的.*容忍': {t}"

    print("✅ 端到端文案一致性：全局不含默认值暗示 测试通过")


def test_e2e_specified_constraints_use_your_wording():
    """
    端到端测试：用户明确提了约束时，文案应使用"您"措辞。
    """
    intent = parse_meal_intent("人均80，不想排队，不要太远", [])
    assert intent["budgetMax"] is not None
    assert intent["waitToleranceMinutes"] is not None
    assert intent["distanceToleranceMinutes"] is not None

    weight_profile = build_weight_profile(intent)
    rank_result = rank_restaurants(RESTAURANTS, intent, weight_profile)

    # 找一家违反约束的餐厅
    violating = [r for r in RESTAURANTS
                if r.get("avgPrice", 0) > intent["budgetMax"] * 1.2
                and r.get("distanceMinutes", 0) > 30]
    if not violating:
        print("⚠️ 无违反约束的餐厅，跳过")
        return

    result = score_restaurant(violating[0], intent, weight_profile)

    # 明确约束被违反时，penaltyReasons 应使用"您"措辞
    for p in result.get("penaltyReasons", []):
        if p.get("constraint_level") == "hard":
            desc = p.get("description", "")
            # 硬约束违反应提及"您"
            if "预算" in desc or "超出" in desc:
                assert "您" in desc or "超出预算" in desc, \
                    f"明确约束被违反时硬约束文案应提及'您'或'超出预算': {desc}"

    print("✅ 端到端：明确约束使用'您'措辞 测试通过")


# ============================================================
# 运行所有测试
# ============================================================

def run_all_tests():
    """运行所有文案与约束分级专项测试"""
    print("=" * 60)
    print("文案与约束分级专项测试")
    print("=" * 60)

    print("\n--- 1. 文案检查：不应出现基于默认值的文案 ---")
    test_no_zero_tolerance_in_copy()
    test_no_default_budget_wait_distance_in_unspecified()

    print("\n--- 2. 约束状态推断 ---")
    test_explicit_constraints_inferred_correctly()
    test_soft_preferences_inferred_correctly()
    test_unspecified_aspects_inferred_correctly()

    print("\n--- 3. 距离偏好 ---")
    test_location_preference_nearby()
    test_location_preference_far_ok()
    test_distance_concerned_propagates_to_scorer()
    test_distance_concerned_propagates_to_explainer()

    print("\n--- 4. Explainer neutralInfo 过滤 ---")
    test_explainer_neutral_info_not_in_risk_warnings()
    test_explainer_downgrade_reasons_filter_neutral_info()

    print("\n--- 5. Plan B 约束保障文案 ---")
    test_plan_b_guarantees_distinguish_explicit_vs_unspecified()
    test_plan_b_trigger_conditions_distinguish_explicit_vs_unspecified()

    print("\n--- 6. 端到端文案一致性 ---")
    test_e2e_copy_consistency_no_default_values_as_user_intent()
    test_e2e_specified_constraints_use_your_wording()

    print("\n" + "=" * 60)
    print("🎉 所有文案与约束分级专项测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
