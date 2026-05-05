# -*- coding: utf-8 -*-
"""
决策审查模块 —— reviewer.py

对决策结果进行自检复核，确保推荐不违反用户硬约束。
所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。
"""
from __future__ import annotations

from typing import Dict, Any, List, Optional


def review_decision(result: dict, meal_intent: dict) -> dict:
    """
    对决策结果进行自检复核。

    核心变更：
    - 只检查用户明确提出的硬约束（budgetMax/waitToleranceMinutes/distanceToleranceMinutes 为 None 时跳过）
    - 未提及的要素不作为硬约束检查，仅作为信息性提示

    检查项：
    1. 预算硬约束：仅当用户明确提预算时，检查首选是否严重超预算
    2. 等位硬约束：仅当用户明确提等位容忍时，检查首选等位是否超出用户容忍
    3. 口味底线：首选口味是否低于及格线
    4. 风险规避约束：首选是否有未规避的高风险
    5. 降级可解释性：所有被降级店铺是否有原因
    6. Plan B 差异化：Plan B 与首选是否差异化
    7. 饮食约束：首选是否违反饮食约束
    8. 距离硬约束：仅当用户明确提距离容忍时，检查首选是否超出距离容忍
    9. 辣度约束：首选菜系是否冲突
    10. 网红溢价约束：首选是否有网红溢价风险

    Args:
        result: 决策结果（包含 platformRanking, decisionRanking 等）
        meal_intent: 饭局画像

    Returns:
        决策审查结果字典
    """
    checks: list[dict] = []
    suggestions: list[str] = []

    # 获取用户明确约束列表
    explicit_constraints = set(meal_intent.get("explicitConstraints", []))

    decision_ranking = result.get("decisionRanking", [])
    top_restaurant = decision_ranking[0].get("restaurant") if decision_ranking else None

    # 检查 1：预算硬约束（仅当用户明确提预算时才检查）
    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None and top_restaurant:
        avg_price = top_restaurant.get("avgPrice", 0)
        if avg_price > budget_max * 1.2:
            checks.append({
                "name": "预算硬约束",
                "passed": False,
                "detail": f"首选 {top_restaurant.get('name', '')} 人均 {avg_price} 元，超出您预算 {budget_max} 元 20% 以上",
            })
        else:
            checks.append({
                "name": "预算硬约束",
                "passed": True,
                "detail": f"首选在预算范围内（人均 {avg_price} 元 vs 预算 {budget_max} 元）",
            })
    elif budget_max is None and top_restaurant:
        # 用户未提预算，仅作信息性记录，不算硬约束失败
        avg_price = top_restaurant.get("avgPrice", 0)
        checks.append({
            "name": "预算（未提及）",
            "passed": True,  # 未提及不算失败
            "detail": f"您未提及预算，首选人均 {avg_price} 元",
        })

    # 检查 2：等位硬约束（仅当用户明确提等位容忍时才检查）
    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if wait_tolerance is not None and top_restaurant:
        wait_min = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        if wait_min > wait_tolerance:
            checks.append({
                "name": "等位硬约束",
                "passed": False,
                "detail": f"首选 {top_restaurant.get('name', '')} 等位约 {wait_min} 分钟，超出您 {wait_tolerance} 分钟的容忍",
            })
        else:
            checks.append({
                "name": "等位硬约束",
                "passed": True,
                "detail": f"首选等位约 {wait_min} 分钟，在您 {wait_tolerance} 分钟容忍内",
            })
    elif wait_tolerance is None and top_restaurant:
        # 用户未提等位容忍，仅作信息性记录
        wait_min = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        checks.append({
            "name": "等位（未提及）",
            "passed": True,  # 未提及不算失败
            "detail": f"您未提及等位容忍，首选等位约 {wait_min} 分钟",
        })

    # 检查 3：口味底线
    if top_restaurant:
        priority_aspects = meal_intent.get("priorityAspects", [])
        avoid_risks = meal_intent.get("avoidRisks", [])
        need_taste_check = "taste" in priority_aspects or "inconsistent" in avoid_risks
        if need_taste_check:
            taste_score = top_restaurant.get("tasteScore", 0)
            if taste_score < 4.0:
                checks.append({
                    "name": "口味底线",
                    "passed": False,
                    "detail": f"首选 {top_restaurant.get('name', '')} 口味评分仅 {taste_score}，低于 4.0 及格线，存在翻车风险",
                })
            else:
                checks.append({
                    "name": "口味底线",
                    "passed": True,
                    "detail": f"首选口味评分 {taste_score}，高于 4.0 及格线",
                })

    # 检查 4：风险规避约束
    if top_restaurant:
        avoid_risks = meal_intent.get("avoidRisks", [])
        risk_tolerance = meal_intent.get("riskTolerance", "medium")
        high_risks: list[str] = []
        if top_restaurant.get("fakeReviewRisk") == "high" and ("fake_reviews" in avoid_risks or risk_tolerance in ("low", "very_low")):
            high_risks.append("刷评风险高")
        if top_restaurant.get("influencerHypeRisk") == "high" and ("influencer_hype" in avoid_risks or risk_tolerance in ("low", "very_low")):
            high_risks.append("网红溢价风险高")
        if top_restaurant.get("preparedFoodRisk") == "high" and ("prepared_food" in avoid_risks or risk_tolerance in ("low", "very_low")):
            high_risks.append("预制菜风险高")
        checks.append({
            "name": "风险规避约束",
            "passed": len(high_risks) == 0,
            "detail": f"首选存在未规避的高风险：{'、'.join(high_risks)}" if high_risks else "首选无未规避的高风险",
        })

    # 检查 5：降级可解释性
    downgraded = result.get("downgradedHighScoreShops", [])
    has_reasons = all(len(d.get("downgradeReasons", [])) > 0 for d in downgraded) if downgraded else True
    checks.append({
        "name": "降级可解释性",
        "passed": has_reasons,
        "detail": "所有被降级的店铺均有明确原因" if has_reasons else "存在被降级但无明确原因的店铺",
    })

    # 检查 6：Plan B 差异化
    plan_b = result.get("planB")
    if plan_b and top_restaurant:
        different_cuisine = plan_b.get("restaurant", {}).get("cuisine") != top_restaurant.get("cuisine")
        plan_b_wait = plan_b.get("restaurant", {}).get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        top_wait = top_restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        shorter_wait = plan_b_wait < top_wait
        checks.append({
            "name": "Plan B 差异化",
            "passed": different_cuisine or shorter_wait,
            "detail": "Plan B 与首选在菜系或等待时间上形成差异化" if (different_cuisine or shorter_wait) else "Plan B 与首选差异化不足",
        })
    else:
        checks.append({
            "name": "Plan B 差异化",
            "passed": True,
            "detail": "无 Plan B（候选不足），不检查",
        })

    # ---- 新增检查项 ----

    # 检查 7：饮食约束
    diet_constraints = meal_intent.get("dietConstraints", [])
    if top_restaurant and diet_constraints:
        cuisine = top_restaurant.get("cuisine", "")
        diet_violations = _check_diet_for_review(diet_constraints, top_restaurant)
        if diet_violations:
            checks.append({
                "name": "饮食约束",
                "passed": False,
                "detail": f"首选可能违反饮食约束：{'；'.join(diet_violations)}",
            })
        else:
            checks.append({
                "name": "饮食约束",
                "passed": True,
                "detail": "首选符合饮食约束",
            })

    # 检查 8：距离硬约束（仅当用户明确提距离容忍时才检查）
    dist_tolerance = meal_intent.get("distanceToleranceMinutes")
    distance_concerned = meal_intent.get("distanceConcerned", False)
    if dist_tolerance is not None and top_restaurant:
        dist_min = top_restaurant.get("distanceMinutes", 0)
        if dist_min > dist_tolerance * 1.5:
            checks.append({
                "name": "距离硬约束",
                "passed": False,
                "detail": f"首选距离约 {dist_min} 分钟，超出您 {dist_tolerance} 分钟的容忍 50% 以上",
            })
        else:
            checks.append({
                "name": "距离硬约束",
                "passed": True,
                "detail": f"首选距离约 {dist_min} 分钟，在您容忍范围内",
            })
    elif dist_tolerance is None and top_restaurant:
        # 用户未提距离容忍，仅作信息性记录
        dist_min = top_restaurant.get("distanceMinutes", 0)
        if distance_concerned and dist_min > 25:
            # 用户关心距离但未设容忍值，远距离作为软约束提示
            checks.append({
                "name": "距离（偏好）",
                "passed": True,
                "detail": f"您偏好附近，首选距离约 {dist_min} 分钟，稍远",
            })
        else:
            checks.append({
                "name": "距离（未提及）",
                "passed": True,  # 未提及不算失败
                "detail": f"您未提及距离容忍，首选距离约 {dist_min} 分钟",
            })

    # 检查 9：辣度约束
    if top_restaurant and "no_spicy" in (diet_constraints or []):
        spicy_cuisines = ["中餐-川菜", "中餐-湘菜", "火锅"]
        cuisine = top_restaurant.get("cuisine", "")
        if cuisine in spicy_cuisines:
            checks.append({
                "name": "辣度约束",
                "passed": False,
                "detail": f"首选菜系为{cuisine}，可能偏辣，与您「不吃辣」约束冲突",
            })
        else:
            checks.append({
                "name": "辣度约束",
                "passed": True,
                "detail": f"首选菜系为{cuisine}，无辣度冲突",
            })

    # 检查 10：网红溢价约束
    if top_restaurant:
        avoid_risks = meal_intent.get("avoidRisks", [])
        if "influencer_hype" in avoid_risks and top_restaurant.get("influencerHypeRisk") == "high":
            checks.append({
                "name": "网红溢价约束",
                "passed": False,
                "detail": f"首选 {top_restaurant.get('name', '')} 网红溢价风险高，与您规避网红溢价的需求冲突",
            })
        else:
            checks.append({
                "name": "网红溢价约束",
                "passed": True,
                "detail": "首选无网红溢价冲突",
            })

    passed = all(c.get("passed", True) for c in checks)
    if not passed:
        failed_checks = [c["name"] for c in checks if not c.get("passed", True)]
        suggestions.append(f"以下检查未通过：{'、'.join(failed_checks)}，建议检查评分逻辑是否需要调整")

    return {
        "passed": passed,
        "checks": checks,
        "suggestions": suggestions,
    }


def _check_diet_for_review(constraints: list[str], restaurant: dict) -> list[str]:
    """检查饮食约束违反"""
    violations = []
    cuisine = restaurant.get("cuisine", "")

    for constraint in constraints:
        if constraint == "no_spicy":
            spicy_cuisines = ["中餐-川菜", "中餐-湘菜", "火锅", "韩餐"]
            if cuisine in spicy_cuisines:
                violations.append(f"菜系为{cuisine}，可能偏辣")
        elif constraint == "allergy_seafood":
            seafood_cuisines = ["日料", "中餐-粤菜"]
            if cuisine in seafood_cuisines:
                violations.append(f"菜系为{cuisine}，含海鲜菜品较多")
        elif constraint == "halal":
            non_halal = ["火锅", "中餐-川菜", "日料", "韩餐", "西餐", "烧烤"]
            if cuisine in non_halal:
                violations.append(f"菜系为{cuisine}，可能不适合清真饮食")

    return violations
