# -*- coding: utf-8 -*-
"""Lightweight constraint engine for meal decisions.

The engine keeps ranking algorithmic: it does not pick restaurants directly.
It classifies meal intent into constraints/preferences, evaluates whether a
candidate is selectable for the current meal, and gives ranking/Plan B/replan a
single source of truth for hard constraints.
"""
from __future__ import annotations

from typing import Any, Optional


RISK_VALUE = {"none": 0, "low": 1, "medium": 2, "high": 3}
VALID_WAIT_CAUSES = {
    "taste_demand",
    "influencer_hype",
    "limited_seats",
    "peak_hour",
    "service_slow",
    "unknown",
}

CUISINE_ALIASES = {
    "湘菜": "中餐-湘菜",
    "湖南菜": "中餐-湘菜",
    "湘味": "中餐-湘菜",
    "小炒": "中餐-湘菜",
    "川菜": "中餐-川菜",
    "四川菜": "中餐-川菜",
    "川味": "中餐-川菜",
    "麻辣川菜": "中餐-川菜",
    "粤菜": "中餐-粤菜",
    "广东菜": "中餐-粤菜",
    "茶餐厅": "中餐-粤菜",
    "烧味": "中餐-粤菜",
    "江浙菜": "中餐-江浙菜",
    "本帮菜": "中餐-江浙菜",
    "杭帮菜": "中餐-江浙菜",
    "淮扬菜": "中餐-江浙菜",
    "日料": "日料",
    "日本料理": "日料",
    "寿司": "日料",
    "居酒屋": "日料",
    "韩餐": "韩餐",
    "韩国料理": "韩餐",
    "烤肉": "韩餐",
    "部队锅": "韩餐",
    "火锅": "火锅",
    "老火锅": "火锅",
    "串串": "火锅",
    "锅物": "火锅",
    "烧烤": "烧烤",
    "烤串": "烧烤",
    "炭烤": "烧烤",
    "西餐": "西餐",
    "牛排": "西餐",
    "意面": "西餐",
    "Bistro": "西餐",
    "bistro": "西餐",
    "轻食": "轻食沙拉",
    "沙拉": "轻食沙拉",
    "健康餐": "轻食沙拉",
    "甜品": "咖啡甜点",
    "下午茶": "咖啡甜点",
    "烘焙": "咖啡甜点",
}


def normalize_cuisine_name(value: Any) -> Optional[str]:
    """Normalize user/data cuisine names without using restaurant names."""
    text = str(value or "").strip()
    if not text:
        return None
    if text in CUISINE_ALIASES.values():
        return text
    if text in CUISINE_ALIASES:
        return CUISINE_ALIASES[text]
    compact = text.replace(" ", "")
    for alias, canonical in CUISINE_ALIASES.items():
        if alias and alias in compact:
            return canonical
    return None


def normalize_cuisine_preferences(values: Any) -> list[str]:
    """Normalize cuisinePreference into canonical cuisine names, dropping taste-style words."""
    normalized: list[str] = []
    for value in _as_list(values):
        cuisine = normalize_cuisine_name(value)
        if cuisine and cuisine not in normalized:
            normalized.append(cuisine)
    return normalized


def build_constraint_profile(meal_intent: dict) -> dict:
    """Build a normalized constraint profile from existing mealIntent fields."""
    intent = meal_intent or {}
    hard: list[dict] = []
    strong: list[dict] = []
    soft: list[dict] = []

    def add(bucket: list[dict], ctype: str, value: Any = True, *, severity: str = "must",
            reason: str = "", source: str = "") -> None:
        if any(item.get("type") == ctype and item.get("value") == value for item in bucket):
            return
        item = {"type": ctype, "value": value, "reason": reason or _default_reason(ctype)}
        if bucket is hard:
            item["severity"] = severity
        if source:
            item["sourceText"] = source
        bucket.append(item)

    diet_constraints = set(intent.get("dietConstraints") or [])
    cuisine_preferences = normalize_cuisine_preferences(intent.get("cuisinePreference") or [])
    if cuisine_preferences:
        add(
            hard,
            "cuisine_required",
            cuisine_preferences,
            reason=f"用户明确指定想吃{'、'.join(cuisine_preferences)}，菜系要求不能被评分高的非目标菜系覆盖",
        )

    if "no_spicy" in diet_constraints:
        add(hard, "diet_no_spicy", True, reason="同行者或用户明确不能吃辣，饮食限制优先于口味偏好")
    if "vegetarian" in diet_constraints:
        add(hard, "vegetarian", True, reason="存在素食需求，需要有可点的素食选择")
    if "allergy_seafood" in diet_constraints:
        add(hard, "seafood_allergy", True, reason="海鲜过敏属于安全约束，不能只作为普通偏好处理")
    limited_diets_strong = {
        "no_seafood": "不吃海鲜",
    }
    for constraint, label in limited_diets_strong.items():
        if constraint in diet_constraints:
            add(hard, f"diet_{constraint}", True, severity="must", reason=f"用户明确{label}，与过敏风险同级，需严格避开海鲜菜品")
    limited_diets = {
        "no_beef_lamb": "不吃牛羊肉",
        "no_beef": "不吃牛肉",
        "no_lamb": "不吃羊肉",
        "no_pork": "不吃猪肉",
        "no_raw_cold": "不吃生冷",
        "halal_preferred": "清真优先",
        "kid_friendly": "带小孩友好",
    }
    for constraint, label in limited_diets.items():
        if constraint in diet_constraints:
            add(hard, f"diet_{constraint}", True, severity="strong", reason=f"用户提出{label}，需要优先避开明显冲突菜品")

    budget_intent = intent.get("budgetIntent", "unknown")
    price_sensitivity = intent.get("priceSensitivity", "medium")
    budget_max = intent.get("budgetMax")
    if budget_max is not None and budget_intent in {"strict_limit", "range"}:
        add(hard, "budget_strict", budget_max, reason=f"用户给出预算上限，需要优先守住人均 {budget_max}")
    elif budget_max is not None and budget_intent == "value_first" and price_sensitivity == "high":
        add(hard, "budget_strict", budget_max, reason=f"用户明确重视价格，需要优先守住人均 {budget_max}")

    wait_tolerance = intent.get("waitToleranceMinutes")
    avoid_risks = set(intent.get("avoidRisks") or [])
    if "long_queue" in avoid_risks:
        add(hard, "no_queue", wait_tolerance, reason="用户明确不想排队，长等待不能被其他软偏好覆盖")
    if wait_tolerance is not None and wait_tolerance <= 20:
        add(hard, "wait_limit", wait_tolerance, reason=f"用户等待容忍较低，建议控制在 {wait_tolerance} 分钟以内")

    distance_tolerance = intent.get("distanceToleranceMinutes")
    if distance_tolerance is not None and intent.get("distanceConcerned") is True:
        add(hard, "distance_limit", distance_tolerance, severity="strong", reason=f"用户给出距离/到店时间上限 {distance_tolerance} 分钟")

    if intent.get("childFriendlyRequired") or "kid" in diet_constraints or "child_friendly" in (intent.get("explicitConstraints") or []):
        add(hard, "child_friendly_required", True, reason="带小孩场景需要降低辣度、噪音和环境风险")

    if "taste" in (intent.get("priorityAspects") or []) or intent.get("tastePriorityLevel") in {"dominant", "high"}:
        add(strong, "taste_first", True, reason="味道是本次核心偏好")
    if "environment" in (intent.get("priorityAspects") or []):
        add(strong, "environment_good", True, reason="环境是本次重要偏好")
    if "service" in (intent.get("priorityAspects") or []):
        add(strong, "service_stable", True, reason="服务体验是本次重要偏好")
    if "consistency" in (intent.get("priorityAspects") or []) or intent.get("decisionBurden") == "low_friction":
        add(strong, "stable_output", True, reason="用户需要更省心、稳定、少踩雷的选择")
    if "long_queue" in avoid_risks or wait_tolerance is not None:
        add(strong, "low_wait", True, reason="等待成本会显著影响本次决策")
    if "influencer_hype" in avoid_risks:
        add(strong, "not_influencer_hype", True, reason="用户不想为网红热度买单")
    if intent.get("spicyTolerance") == "mild":
        add(strong, "mild_spicy", True, reason="用户不是完全不能吃辣，但希望降低辣度、避免重辣")
    if budget_intent in {"lower_bound", "premium_preferred"} and intent.get("budgetMin") is not None:
        add(strong, "premium_preferred", intent.get("budgetMin"), reason="用户不追求低价，更愿意为更好的体验或品质付费")
    if budget_intent == "target_around" and intent.get("budgetTarget") is not None:
        add(strong, "budget_target", intent.get("budgetTarget"), reason="用户给出目标价位，接近该价位更合适")
    if budget_intent == "value_first" or "value" in (intent.get("priorityAspects") or []):
        add(strong, "value_first", True, reason="用户明确希望价格友好或性价比更稳")
    transport = intent.get("transportPreference") or {}
    if isinstance(transport, dict) and any(transport.values()):
        add(strong, "transport_convenient", True, reason="用户希望交通更方便；当前 demo 仅作为弱偏好处理")

    priority_aspects = set(intent.get("priorityAspects") or [])
    if "photo" in priority_aspects or intent.get("photoNeed") in {"important", "must"}:
        add(soft, "photo_friendly", True, reason="拍照/出片是加分项，但不应压过硬约束")
    if "novelty" in priority_aspects:
        add(soft, "novelty", True, reason="新鲜感是加分项")

    return {
        "hardConstraints": hard,
        "strongPreferences": strong,
        "softPreferences": soft,
    }


def evaluate_candidate_feasibility(
    restaurant: dict,
    meal_intent: dict,
    temporaryAdjustments: Optional[dict] = None,
) -> dict:
    """Return whether a restaurant is feasible/risky/infeasible for mealIntent."""
    restaurant = _restaurant_with_temporary_overrides(restaurant or {}, temporaryAdjustments)
    meal_intent = meal_intent or {}
    profile = meal_intent.get("constraintProfile") or build_constraint_profile(meal_intent)
    hard_types = {item.get("type") for item in profile.get("hardConstraints", [])}

    hard_violations: list[dict] = []
    soft_warnings: list[dict] = []
    notes: list[str] = []
    actions: list[str] = []

    _evaluate_temporary_availability(restaurant, temporaryAdjustments, hard_violations)

    if "cuisine_required" in hard_types:
        _evaluate_cuisine_required(profile, restaurant, hard_violations, soft_warnings, notes)
    if "diet_no_spicy" in hard_types:
        _evaluate_no_spicy(restaurant, hard_violations, soft_warnings, notes, actions)
    if "vegetarian" in hard_types:
        _evaluate_vegetarian(restaurant, hard_violations, soft_warnings, notes, actions)
    if "seafood_allergy" in hard_types:
        _evaluate_seafood_allergy(restaurant, hard_violations, soft_warnings, notes, actions)
    if "diet_no_seafood" in hard_types:
        _evaluate_no_seafood(restaurant, hard_violations, soft_warnings, notes, actions)
    for constraint in (
        "no_beef_lamb", "no_beef", "no_lamb", "no_pork",
        "no_raw_cold", "halal_preferred", "kid_friendly",
    ):
        if f"diet_{constraint}" in hard_types:
            _evaluate_limited_diet(restaurant, constraint, soft_warnings, notes, actions)
    if "budget_strict" in hard_types:
        _evaluate_budget(restaurant, meal_intent, hard_violations, soft_warnings)
    if "no_queue" in hard_types or "wait_limit" in hard_types:
        _evaluate_wait(restaurant, meal_intent, hard_violations, soft_warnings, notes, actions)
    if "distance_limit" in hard_types:
        _evaluate_distance(restaurant, meal_intent, hard_violations, soft_warnings)
    if "child_friendly_required" in hard_types:
        _evaluate_child_friendly(restaurant, hard_violations, soft_warnings, notes)

    status = "feasible"
    if hard_violations:
        if any(v.get("severity") == "must" for v in hard_violations):
            status = "infeasible"
        else:
            status = "risky"
    elif soft_warnings:
        status = "risky"

    return {
        "feasible": status != "infeasible",
        "status": status,
        "hardViolations": hard_violations,
        "softWarnings": soft_warnings,
        "compatibilityNotes": notes,
        "requiredActions": actions,
    }


def build_candidate_set(
    restaurants: list[dict],
    meal_intent: dict,
    temporaryAdjustments: Optional[dict] = None,
) -> dict:
    """Build one scoped candidate set for all rankings in the current decision."""
    restaurants = restaurants or []
    meal_intent = meal_intent or {}
    profile = meal_intent.get("constraintProfile") or build_constraint_profile(meal_intent)
    hard_constraints = profile.get("hardConstraints", []) or []

    eligible: list[dict] = []
    risky: list[dict] = []
    infeasible: list[dict] = []
    feasibility_by_id: dict[str, dict] = {}

    for restaurant in restaurants:
        feasibility = evaluate_candidate_feasibility(restaurant, meal_intent, temporaryAdjustments)
        rid = _restaurant_id(restaurant)
        if rid:
            feasibility_by_id[rid] = feasibility
        status = feasibility.get("status", "feasible")
        if status == "feasible":
            eligible.append(restaurant)
        elif status == "risky":
            risky.append(restaurant)
        else:
            infeasible.append(restaurant)

    fallback_used = False
    fallback_reason = ""
    if eligible:
        ranking_candidates = eligible + risky
    elif risky:
        fallback_used = True
        fallback_reason = "没有完全满足全部硬约束的候选，本轮先使用风险较低的候选并给出提醒。"
        ranking_candidates = risky
    else:
        fallback_used = True
        fallback_reason = "当前硬约束过紧，没有可用候选，本轮仅给出风险最小的兜底参考。"
        ranking_candidates = infeasible

    applied = [_format_constraint_scope_item(item) for item in hard_constraints]

    return {
        "eligibleCandidates": eligible,
        "riskyCandidates": risky,
        "infeasibleCandidates": infeasible,
        "rankingCandidates": ranking_candidates,
        "feasibilityByRestaurantId": feasibility_by_id,
        "scope": {
            "scopeDescription": _build_scope_description(hard_constraints, fallback_used),
            "appliedHardConstraints": applied,
            "eligibleCount": len(eligible),
            "riskyCount": len(risky),
            "infeasibleCount": len(infeasible),
            "fallbackUsed": fallback_used,
            "fallbackReason": fallback_reason,
        },
    }


def apply_feasibility_to_score(score_result: dict, feasibility: dict) -> dict:
    """Attach feasibility and apply strong penalties without changing score formula."""
    result = dict(score_result or {})
    result["constraintFeasibility"] = feasibility
    result.setdefault("penaltyReasons", [])
    result.setdefault("hardConstraintWarnings", [])

    for violation in feasibility.get("hardViolations", []):
        desc = violation.get("message") or violation.get("reason") or "该候选不满足本次硬约束"
        result["hardConstraintWarnings"].append({
            "type": violation.get("type", "constraint_violation"),
            "description": desc,
        })
        result["penaltyReasons"].append({
            "type": violation.get("type", "constraint_violation"),
            "description": desc,
            "dimension": "constraint_feasibility",
            "constraint_level": "hard",
        })

    for warning in feasibility.get("softWarnings", []):
        result["penaltyReasons"].append({
            "type": warning.get("type", "constraint_warning"),
            "description": warning.get("message") or warning.get("reason") or "该候选存在约束风险",
            "dimension": "constraint_feasibility",
            "constraint_level": "soft",
        })

    score = float(result.get("decisionScore", 0) or 0)
    if feasibility.get("status") == "infeasible":
        score = max(0.0, min(score, 0.8))
    elif feasibility.get("status") == "risky":
        score = max(0.0, score - 0.8)
    result["decisionScore"] = round(score, 2)
    return result


def build_constraint_satisfaction(meal_intent: dict, top_restaurant: Optional[dict],
                                  rank_result: Optional[dict] = None) -> dict:
    """Build a user-facing summary from constraint profile and top feasibility."""
    profile = (meal_intent or {}).get("constraintProfile") or build_constraint_profile(meal_intent or {})
    feasibility = None
    if top_restaurant:
        for item in (rank_result or {}).get("allScored", []):
            if item.get("restaurant", {}).get("id") == top_restaurant.get("id"):
                feasibility = item.get("scoreResult", {}).get("constraintFeasibility")
                break
        if not feasibility:
            feasibility = evaluate_candidate_feasibility(top_restaurant, meal_intent)

    satisfied = []
    violated = []
    warnings = []
    for item in profile.get("hardConstraints", []):
        label = _constraint_label(item.get("type"))
        if feasibility and any(v.get("type") == item.get("type") for v in feasibility.get("hardViolations", [])):
            continue
        satisfied.append({"type": item.get("type"), "label": label, "reason": item.get("reason", "")})

    if feasibility:
        violated = [
            {
                "type": v.get("type"),
                "label": _constraint_label(v.get("type")),
                "reason": v.get("message") or v.get("reason", ""),
            }
            for v in feasibility.get("hardViolations", [])
        ]
        warnings = [
            {
                "type": w.get("type"),
                "label": _constraint_label(w.get("type")),
                "reason": w.get("message") or w.get("reason", ""),
            }
            for w in feasibility.get("softWarnings", [])
        ]

    if violated:
        summary = "当前首选仍存在硬约束风险，建议优先查看 Plan B 或确认风险。"
    elif warnings:
        summary = "当前首选基本满足硬约束，但仍有需要确认的风险点。"
    elif satisfied:
        summary = "当前首选已优先守住本次明确约束。"
    else:
        summary = "本次没有明显硬约束，主要按偏好和取舍排序。"

    return {
        "summary": summary,
        "satisfied": satisfied[:6],
        "violated": violated[:6],
        "warnings": warnings[:6],
    }


def feasibility_rank_key(item: dict) -> tuple[int, int, int, float]:
    """Sort feasible first, then risky, then infeasible; preserve score inside each."""
    score_result = item.get("scoreResult", {})
    status = (score_result.get("constraintFeasibility") or {}).get("status", "feasible")
    feasibility = score_result.get("constraintFeasibility") or {}
    group = {"feasible": 2, "risky": 1, "infeasible": 0}.get(status, 1)
    hard_count = len(feasibility.get("hardViolations", []))
    warning_count = len(feasibility.get("softWarnings", []))
    return group, -hard_count, -warning_count, float(score_result.get("decisionScore", 0) or 0)


def is_restaurant_feasible_for_constraints(restaurant: dict, meal_intent: dict,
                                           temporary_adjustments: Optional[dict] = None) -> bool:
    return evaluate_candidate_feasibility(restaurant, meal_intent, temporary_adjustments).get("status") != "infeasible"


def _evaluate_temporary_availability(restaurant: dict, adjustments: Optional[dict], violations: list[dict]) -> None:
    adjustments = adjustments or {}
    rid = _restaurant_id(restaurant)
    excluded = set(adjustments.get("excludeRestaurantIds") or [])
    excluded |= set(adjustments.get("unavailableRestaurantIds") or [])
    current_pick = adjustments.get("currentPick") or {}
    if rid and current_pick.get("restaurantId") == rid and current_pick.get("unavailable") is True:
        excluded.add(rid)
    if rid and rid in excluded:
        violations.append(_violation("restaurant_unavailable", "该餐厅已被标记为不可用，不能继续作为首选", "must"))


def _restaurant_with_temporary_overrides(restaurant: dict, adjustments: Optional[dict]) -> dict:
    """Apply per-replan observations without mutating source restaurant data."""
    adjustments = adjustments or {}
    current_pick = adjustments.get("currentPick") or {}
    rid = _restaurant_id(restaurant)
    if not rid or current_pick.get("restaurantId") != rid:
        return restaurant

    overridden = dict(restaurant)
    wait_profile = dict(_wait_profile(overridden))
    if current_pick.get("estimatedWaitMinutesOverride") is not None:
        wait_profile["estimatedWaitMinutes"] = current_pick.get("estimatedWaitMinutesOverride")
    if current_pick.get("queueRiskOverride"):
        wait_profile["queueRisk"] = current_pick.get("queueRiskOverride")
    overridden["waitProfile"] = wait_profile
    return overridden


def _evaluate_cuisine_required(profile: dict, restaurant: dict, violations: list[dict],
                               warnings: list[dict], notes: list[str]) -> None:
    required: list[str] = []
    for item in profile.get("hardConstraints", []) or []:
        if item.get("type") == "cuisine_required":
            required.extend(normalize_cuisine_preferences(item.get("value")))
    required = list(dict.fromkeys(required))
    if not required:
        return

    restaurant_cuisine = normalize_cuisine_name(restaurant.get("cuisine")) or str(restaurant.get("cuisine") or "")
    tag_cuisines = [
        cuisine
        for cuisine in (normalize_cuisine_name(tag) for tag in _as_list(restaurant.get("tags")))
        if cuisine
    ]
    if restaurant_cuisine in required or any(cuisine in required for cuisine in tag_cuisines):
        notes.append(f"已满足明确菜系要求：{restaurant_cuisine or '目标菜系'}。")
        return

    wanted = "、".join(required)
    actual = restaurant_cuisine or str(restaurant.get("cuisine") or "其他菜系")
    violations.append(
        _violation(
            "cuisine_required",
            f"用户明确想吃{wanted}，但该店属于{actual}，不能作为首选。",
            "must",
        )
    )


def _evaluate_no_spicy(restaurant: dict, violations: list[dict], warnings: list[dict],
                       notes: list[str], actions: list[str]) -> None:
    no_spicy_options = _level_value(restaurant.get("noSpicyOptions"))
    spicy_risk = _level_value(restaurant.get("spicyRisk"))
    dishes = _all_dishes(restaurant)
    mild_count = _safe_dish_count_for_no_spicy(dishes)
    hot_count = sum(1 for d in dishes if _dish_spicy_level(d) == "hot" or "no_spicy" in _as_list(d.get("avoidFor")))

    if mild_count >= 2:
        notes.append("有至少 2 个非辣或微辣菜品可选")
        if spicy_risk >= 2 or hot_count >= 3:
            warnings.append(_warning("diet_no_spicy", "该店整体口味偏重，建议明确点非辣/少辣菜"))
            actions.append("点菜时避开中辣/重辣菜，优先选择非辣或微辣选项")
        return

    if no_spicy_options >= 2:
        warnings.append(_warning("diet_no_spicy", "非辣选择存在但菜品信息不足，点菜时需要确认辣度"))
        actions.append("到店前确认是否可做不辣")
        return

    if no_spicy_options <= 1 and spicy_risk >= 2:
        violations.append(_violation("diet_no_spicy", "非辣选择不足，且辣味风险较高，不适合明确不吃辣同行者", "must"))
    else:
        warnings.append(_warning("diet_no_spicy", "非辣适配信息不足，存在点菜受限风险"))
        actions.append("优先确认是否有不辣菜")


def _evaluate_vegetarian(restaurant: dict, violations: list[dict], warnings: list[dict],
                         notes: list[str], actions: list[str]) -> None:
    veg_options = _level_value(restaurant.get("vegetarianOptions"))
    dishes = _all_dishes(restaurant)
    veg_count = sum(1 for d in dishes if "vegetarian" in _as_list(d.get("recommendedFor")) and "vegetarian" not in _as_list(d.get("avoidFor")))
    if veg_options >= 2 or veg_count >= 2:
        notes.append("有素食可选项")
    elif veg_options == 1 or veg_count == 1:
        warnings.append(_warning("vegetarian", "素食选择较少，点菜空间有限"))
        actions.append("提前确认素食菜品")
    else:
        violations.append(_violation("vegetarian", "素食选择不足，不适合明确吃素同行者", "must"))


def _evaluate_seafood_allergy(restaurant: dict, violations: list[dict], warnings: list[dict],
                              notes: list[str], actions: list[str]) -> None:
    dishes = _all_dishes(restaurant)
    seafood_dishes = [d for d in dishes if _looks_like_seafood(d)]
    avoid_marked = [d for d in dishes if "seafood_allergy" in _as_list(d.get("avoidFor"))]
    cuisine = str(restaurant.get("cuisine", ""))
    if len(seafood_dishes) + len(avoid_marked) >= max(3, len(dishes) // 2):
        violations.append(_violation("seafood_allergy", "海鲜相关菜品占比较高，不适合海鲜过敏者", "must"))
    elif seafood_dishes or avoid_marked or any(k in cuisine for k in ("海鲜", "日料", "粤菜")):
        warnings.append(_warning("seafood_allergy", "存在海鲜或交叉接触风险，需要避开相关菜品"))
        actions.append("点菜前确认过敏原和后厨交叉接触")
    else:
        notes.append("未发现明显海鲜主导风险")


def _evaluate_no_seafood(restaurant: dict, violations: list[dict], warnings: list[dict],
                          notes: list[str], actions: list[str]) -> None:
    """Evaluate 'no_seafood' (不吃海鲜) as a strict constraint similar to allergy.

    Unlike allergy_seafood (which is a medical safety issue), no_seafood is a
    strong dietary preference but still warrants strict avoidance of seafood-heavy
    restaurants. The key difference: allergy triggers cross-contamination warnings,
    while no_seafood triggers dish-level avoidance.
    """
    dishes = _all_dishes(restaurant)
    seafood_dishes = [d for d in dishes if _looks_like_seafood(d)]
    avoid_marked = [d for d in dishes if "no_seafood" in _as_list(d.get("avoidFor")) or "seafood_allergy" in _as_list(d.get("avoidFor"))]
    cuisine = str(restaurant.get("cuisine", ""))

    if len(seafood_dishes) + len(avoid_marked) >= max(3, len(dishes) // 2):
        violations.append(_violation("diet_no_seafood", "海鲜相关菜品占比较高，不适合不吃海鲜的同行者", "must"))
    elif seafood_dishes or avoid_marked or any(k in cuisine for k in ("海鲜", "日料", "粤菜")):
        warnings.append(_warning("diet_no_seafood", "存在海鲜菜品，需要避开相关菜品"))
        actions.append("点菜时避开海鲜菜品")
    else:
        notes.append("未发现明显海鲜主导风险")


LIMITED_DIET_TERMS = {
    "no_beef_lamb": ("牛", "羊", "牛肉", "羊肉"),
    "no_beef": ("牛", "牛肉", "牛排", "肥牛"),
    "no_lamb": ("羊", "羊肉"),
    "no_pork": ("猪", "猪肉", "排骨", "五花肉", "肥肠", "红烧肉"),
    "no_seafood": ("海鲜", "虾", "蟹", "贝", "蚝", "鱼", "三文鱼", "鳗鱼"),
    "no_raw_cold": ("刺身", "生鱼", "生蚝", "生冷", "冰", "凉拌"),
    "halal_preferred": ("猪", "猪肉", "排骨", "五花肉", "肥肠", "红烧肉"),
    "kid_friendly": ("重辣", "麻辣", "烈酒", "生冷"),
}


def _evaluate_limited_diet(restaurant: dict, constraint: str, warnings: list[dict],
                           notes: list[str], actions: list[str]) -> None:
    terms = LIMITED_DIET_TERMS.get(constraint, ())
    if not terms:
        return
    dishes = _all_dishes(restaurant)
    conflict_count = 0
    for dish in dishes:
        text = " ".join(str(dish.get(k, "")) for k in ("name", "dishName", "reason", "dishEvidence", "riskReason"))
        avoid_for = _as_list(dish.get("avoidFor"))
        if constraint in avoid_for or any(term in text for term in terms):
            conflict_count += 1
    if conflict_count:
        warnings.append(_warning(f"diet_{constraint}", "当前数据对该饮食限制为轻量判断，点菜时需要避开明显冲突菜品。"))
        actions.append("点菜前确认食材和做法，必要时请店员协助避开冲突菜品。")
    else:
        notes.append("未发现明显冲突菜品；但合成数据无法覆盖全部食材细节。")


def _evaluate_budget(restaurant: dict, meal_intent: dict, violations: list[dict], warnings: list[dict]) -> None:
    budget = meal_intent.get("budgetMax")
    if budget is None:
        return
    avg_price = _number(restaurant.get("avgPrice"))
    if avg_price <= budget:
        return
    ratio = avg_price / max(float(budget), 1.0)
    if ratio > 1.35:
        violations.append(_violation("budget_strict", f"人均约 {avg_price:g}，明显超过预算上限 {budget}", "must"))
    else:
        warnings.append(_warning("budget_strict", f"人均约 {avg_price:g}，略高于预算上限 {budget}"))


def _evaluate_wait(restaurant: dict, meal_intent: dict, violations: list[dict], warnings: list[dict],
                   notes: list[str], actions: list[str]) -> None:
    wait_profile = _wait_profile(restaurant)
    wait = _number(wait_profile.get("estimatedWaitMinutes"))
    queue_risk = wait_profile.get("queueRisk") or restaurant.get("waitingRisk") or "unknown"
    wait_cause = wait_profile.get("waitCause") or "unknown"
    tolerance = meal_intent.get("waitToleranceMinutes")
    avoid_long_queue = "long_queue" in set(meal_intent.get("avoidRisks") or [])
    timing = meal_intent.get("diningTimingIntent", "unknown")
    time_flexibility = meal_intent.get("timeFlexibility", "unknown")
    mitigation_accepted = meal_intent.get("queueMitigationAccepted")
    planning_context = timing in {"planned", "flexible"} or (timing == "later_today" and mitigation_accepted is True)
    immediate_context = timing == "eat_now" or (time_flexibility == "low" and mitigation_accepted is not True)

    if tolerance is None:
        tolerance = 15 if avoid_long_queue else None
    if tolerance is None:
        return

    mitigated = bool(wait_profile.get("onlineQueueSupported") or wait_profile.get("reservationSupported"))
    off_peak = _number(wait_profile.get("offPeakWaitMinutes"))
    can_reduce = off_peak and off_peak <= tolerance
    if wait <= tolerance:
        notes.append("等待时间在用户容忍范围内")
        return

    if wait > float(tolerance) * 2 and queue_risk == "high":
        if wait_cause == "service_slow":
            if immediate_context:
                violations.append(_violation("wait_limit", f"预计等待约 {wait:g} 分钟，且等待来自翻台慢/服务慢，不适合现在直接等。", "must"))
            else:
                warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，等待来自翻台慢/服务慢，即使提前规划也有体验风险。"))
                actions.append("建议优先确认可用性；体验不稳时切换 Plan B。")
        elif wait_cause == "influencer_hype" and (_number(restaurant.get("tasteScore")) < 4.3 or _number(restaurant.get("consistencyScore")) < 4.2):
            if immediate_context:
                violations.append(_violation("wait_limit", f"预计等待约 {wait:g} 分钟，且等待更多来自打卡热度，不适合本次长等。", "must"))
            else:
                warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，等待更多来自打卡热度，未必值得专门安排。"))
                actions.append("如果只看味道，建议比较 Plan B。")
        elif planning_context and wait_cause in {"taste_demand", "limited_seats", "peak_hour"} and (mitigated or can_reduce or mitigation_accepted is True):
            warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，但本次可提前安排，等待可通过取号、预约或错峰缓解。"))
            actions.append("建议提前取号、预约或错峰；到店等待超过上限再切换 Plan B。")
        elif wait_cause in {"taste_demand", "limited_seats", "peak_hour"} and (mitigated or can_reduce):
            warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，超过容忍上限，但可通过取号/预约/错峰缓解"))
            actions.append("如果无法提前安排，现场等待超过上限就切换 Plan B")
        else:
            violations.append(_violation("wait_limit", f"预计等待约 {wait:g} 分钟，明显超过用户等待上限 {tolerance}", "must"))
    else:
        if planning_context and wait_cause in {"taste_demand", "limited_seats", "peak_hour"} and (mitigated or can_reduce or mitigation_accepted is True):
            warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，略超等待上限；提前安排时可控。"))
            actions.append("建议提前取号、预约或错峰，并保留 Plan B。")
        else:
            warnings.append(_warning("wait_limit", f"预计等待约 {wait:g} 分钟，超过用户等待上限 {tolerance}"))
            actions.append("到店前确认排队状态，超过上限时切换 Plan B")


def _evaluate_distance(restaurant: dict, meal_intent: dict, violations: list[dict], warnings: list[dict]) -> None:
    tolerance = meal_intent.get("distanceToleranceMinutes")
    if tolerance is None:
        return
    distance = _number(restaurant.get("distanceMinutes"))
    if distance <= tolerance:
        return
    if distance > float(tolerance) * 1.5:
        violations.append(_violation("distance_limit", f"到店约 {distance:g} 分钟，明显超过距离容忍 {tolerance}", "strong"))
    else:
        warnings.append(_warning("distance_limit", f"到店约 {distance:g} 分钟，略高于距离容忍 {tolerance}"))


def _evaluate_child_friendly(restaurant: dict, violations: list[dict], warnings: list[dict], notes: list[str]) -> None:
    kid = _level_value(restaurant.get("kidFriendly"))
    noise = _level_value(restaurant.get("noiseRisk") or restaurant.get("noiseLevel"))
    spicy = _level_value(restaurant.get("spicyRisk"))
    if kid >= 2 and noise <= 1 and spicy <= 1:
        notes.append("儿童友好度较高")
    elif kid == 0 or noise >= 3 or spicy >= 3:
        violations.append(_violation("child_friendly_required", "儿童友好度不足，噪音或辣度风险偏高", "must"))
    else:
        warnings.append(_warning("child_friendly_required", "带小孩场景下需要确认座位、噪音和菜品辣度"))


def _all_dishes(restaurant: dict) -> list[dict]:
    dishes = []
    for key in ("recommendedDishes", "riskyDishes", "dishes"):
        for dish in restaurant.get(key) or []:
            if isinstance(dish, dict):
                dishes.append(dish)
    return dishes


def _safe_dish_count_for_no_spicy(dishes: list[dict]) -> int:
    count = 0
    for dish in dishes:
        spicy_level = _dish_spicy_level(dish)
        avoid_for = _as_list(dish.get("avoidFor"))
        if spicy_level in {"none", "mild"} and "no_spicy" not in avoid_for:
            count += 1
    return count


def _dish_spicy_level(dish: dict) -> str:
    return str(dish.get("spicyLevel") or "").strip().lower()


def _looks_like_seafood(dish: dict) -> bool:
    text = " ".join(str(dish.get(k, "")) for k in ("name", "dishName", "reason", "dishEvidence"))
    seafood_terms = ("虾", "蟹", "鱼", "贝", "蚝", "海鲜", "三文鱼", "鳗鱼", "黄鱼", "河虾")
    tags = _as_list(dish.get("tasteTags")) + _as_list(dish.get("tags"))
    return any(term in text for term in seafood_terms) or "seafood" in tags


def _wait_profile(restaurant: dict) -> dict:
    wait_profile = dict(restaurant.get("waitProfile") or {})
    queue_info = restaurant.get("queueInfo") or {}
    if "estimatedWaitMinutes" not in wait_profile:
        wait_profile["estimatedWaitMinutes"] = queue_info.get("estimatedWaitMinutes", 0)
    if "queueRisk" not in wait_profile:
        wait_profile["queueRisk"] = queue_info.get("queueRisk") or restaurant.get("waitingRisk", "unknown")
    if "onlineQueueSupported" not in wait_profile:
        wait_profile["onlineQueueSupported"] = queue_info.get("onlineQueueAvailable", False)
    if "waitCause" not in wait_profile or wait_profile.get("waitCause") not in VALID_WAIT_CAUSES:
        wait_profile["waitCause"] = "unknown"
    return wait_profile


def _restaurant_id(restaurant: dict) -> str:
    return str(restaurant.get("id") or restaurant.get("restaurantId") or "")


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _level_value(value: Any) -> int:
    if isinstance(value, bool):
        return 3 if value else 0
    if value is None:
        return 1
    if isinstance(value, (int, float)):
        return max(0, min(3, int(value)))
    return RISK_VALUE.get(str(value).lower(), {"false": 0, "true": 3}.get(str(value).lower(), 1))


def _violation(ctype: str, message: str, severity: str = "must") -> dict:
    return {"type": ctype, "message": message, "severity": severity}


def _warning(ctype: str, message: str) -> dict:
    return {"type": ctype, "message": message}


def _constraint_label(ctype: Optional[str]) -> str:
    return {
        "cuisine_required": "指定菜系",
        "diet_no_spicy": "不吃辣",
        "vegetarian": "素食",
        "seafood_allergy": "海鲜过敏",
        "diet_no_beef_lamb": "不吃牛羊肉",
        "diet_no_beef": "不吃牛肉",
        "diet_no_lamb": "不吃羊肉",
        "diet_no_pork": "不吃猪肉",
        "diet_no_seafood": "不吃海鲜（严格）",
        "diet_no_raw_cold": "不吃生冷",
        "diet_halal_preferred": "清真优先",
        "diet_kid_friendly": "带小孩友好",
        "budget_strict": "预算上限",
        "no_queue": "不排队",
        "wait_limit": "等待上限",
        "distance_limit": "距离上限",
        "restaurant_unavailable": "餐厅不可用",
        "child_friendly_required": "带小孩友好",
    }.get(ctype or "", ctype or "约束")


def _default_reason(ctype: str) -> str:
    return {
        "cuisine_required": "明确菜系要求优先保障",
        "diet_no_spicy": "饮食限制优先保障",
        "vegetarian": "饮食限制优先保障",
        "seafood_allergy": "过敏风险优先规避",
        "diet_no_beef_lamb": "饮食限制优先提示",
        "diet_no_beef": "饮食限制优先提示",
        "diet_no_lamb": "饮食限制优先提示",
        "diet_no_pork": "饮食限制优先提示",
        "diet_no_seafood": "不吃海鲜严格规避",
        "diet_no_raw_cold": "饮食限制优先提示",
        "diet_halal_preferred": "饮食限制优先提示",
        "diet_kid_friendly": "带小孩友好优先提示",
        "budget_strict": "明确预算上限优先保障",
        "no_queue": "明确不排队优先保障",
        "wait_limit": "等待容忍上限优先保障",
    }.get(ctype, "")
def _format_constraint_scope_item(item: dict) -> str:
    ctype = str(item.get("type") or "")
    value = item.get("value")
    if isinstance(value, list):
        value_text = ",".join(str(v) for v in value if v)
    elif value is None or value is True:
        value_text = ""
    else:
        value_text = str(value)
    return f"{ctype}:{value_text}" if value_text else ctype


def _build_scope_description(hard_constraints: list[dict], fallback_used: bool) -> str:
    if not hard_constraints:
        return "本轮没有明确硬约束，候选池使用全部演示餐厅。"
    labels = [_constraint_label(item.get("type")) for item in hard_constraints if item.get("type")]
    label_text = "、".join(dict.fromkeys(labels))
    if fallback_used:
        return f"本轮先按{label_text}收缩候选池，但没有完全满足全部约束的选择，因此启用风险较低的兜底候选。"
    return f"本轮候选池已按{label_text}收缩，平台榜和饭局榜都只在同一候选池内比较。"
