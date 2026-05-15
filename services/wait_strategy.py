# -*- coding: utf-8 -*-
"""Wait strategy advice.

This module is explanation-only: it uses waitProfile plus existing
waitWorthAdvice/Plan B to describe waiting as a decision cost. It does not
change scoring, filtering, or ranking.
"""
from __future__ import annotations

from typing import Any, Optional


DATA_NOTE = "基于 demo 合成等待字段，不代表真实排队预测。"
VALID_DECISIONS = {"go_now", "pre_queue", "reserve", "off_peak", "switch_plan_b", "avoid", "unknown"}


def generate_wait_strategy_advice(
    top_recommendation: dict,
    meal_intent: dict,
    wait_worth_advice: Optional[dict],
    plan_b: Optional[dict],
    decision_ranking: list[dict],
) -> dict:
    """Generate waitCause-aware action advice without changing ranking."""
    restaurant = _find_top_restaurant(top_recommendation, decision_ranking)
    if not restaurant:
        return _build("unknown", "unknown", "暂时缺少等待信息。", "先按当前推荐判断，现场再确认排队情况。", "", DATA_NOTE)

    wait_profile = _get_wait_profile(restaurant)
    wait_cause = wait_profile.get("waitCause", "unknown")
    wait_minutes = _to_int(wait_profile.get("estimatedWaitMinutes"), _get_estimated_wait(restaurant))
    queue_risk = wait_profile.get("queueRisk") or restaurant.get("waitingRisk") or "unknown"
    online_queue = bool(wait_profile.get("onlineQueueSupported"))
    reservation = bool(wait_profile.get("reservationSupported"))
    off_peak = _to_int(wait_profile.get("offPeakWaitMinutes"), wait_minutes)
    lead_minutes = _to_int(wait_profile.get("suggestedQueueLeadMinutes"), max(0, wait_minutes - off_peak))
    max_wait = _to_int((wait_worth_advice or {}).get("maxSuggestedWaitMinutes"), 0)
    fallback_trigger = _build_fallback_trigger(plan_b, max_wait)
    timing = meal_intent.get("diningTimingIntent", "unknown")
    mitigation_accepted = meal_intent.get("queueMitigationAccepted")
    planning_context = timing in {"planned", "flexible"} or (timing == "later_today" and mitigation_accepted is True)
    no_queue = "long_queue" in set(meal_intent.get("avoidRisks", []))
    wait_tolerance = meal_intent.get("waitToleranceMinutes")

    taste = _to_float(restaurant.get("tasteScore"))
    consistency = _to_float(restaurant.get("consistencyScore"))
    hype_risk = str(restaurant.get("influencerHypeRisk", "unknown"))
    high_wait = queue_risk == "high" or wait_minutes > max(max_wait, 20)

    if timing == "eat_now" and high_wait and (no_queue or (wait_tolerance is not None and wait_minutes > wait_tolerance)):
        decision = "switch_plan_b" if plan_b else "avoid"
        reason = "现在就吃时，长等待会直接变成决策成本。"
        if wait_cause == "taste_demand":
            reason += "这家等待可能来自味道需求，但本次不适合现场硬等。"
        elif wait_cause == "influencer_hype":
            reason += "这家等待更多来自打卡热度，不建议为此长等。"
        elif wait_cause == "service_slow":
            reason += "等待还可能来自翻台慢或服务慢，体验风险更高。"
        action = "现在不建议直接等，建议切换 Plan B；如果现场等待低于上限再考虑保留。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if planning_context and high_wait and wait_cause not in {"influencer_hype", "service_slow"}:
        if reservation:
            decision = "reserve"
            action = "适合提前预约；到店前仍需确认等待状态，超过上限就切换 Plan B。"
        elif online_queue:
            decision = "pre_queue"
            action = f"适合提前取号；建议预留约 {max(lead_minutes, 10)} 分钟机动，到店等待超过上限就切换 Plan B。"
        elif off_peak < wait_minutes:
            decision = "off_peak"
            action = "适合错峰或收藏后提前安排，不建议临时直接排。"
        else:
            decision = "pre_queue"
            action = "适合提前安排；如果无法提前确认等待，保留 Plan B。"
        reason = "本次不是必须马上吃，等待可以作为可管理成本处理。"
        if wait_cause == "taste_demand":
            reason += "等待更多来自味道稳定和复购需求，不是单纯网红热度。"
        elif wait_cause == "limited_seats":
            reason += "等待更多来自座位少，错峰更合适。"
        elif wait_cause == "peak_hour":
            reason += "等待主要来自高峰期，错峰后成本会下降。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if wait_cause == "taste_demand":
        if reservation:
            decision = "reserve"
            action = "如果不是马上吃，建议先预约；无法预约或现场等待超出上限时切换 Plan B。"
        elif online_queue:
            decision = "pre_queue"
            action = f"如果不是马上吃，建议提前取号；建议提前约 {max(lead_minutes, 10)} 分钟关注排队状态。"
        elif off_peak < wait_minutes:
            decision = "off_peak"
            action = "如果时间能调整，建议错峰再去；现场等待超出上限时切换 Plan B。"
        else:
            decision = "go_now" if wait_minutes <= max(max_wait, 20) else "switch_plan_b"
            action = "可以保留为首选，但到店等待超出上限时不要硬等。"
        reason = "这家等待更多来自味道稳定和复购需求，不是单纯网红打卡热度。"
        if taste >= 4.5 and consistency >= 4.2:
            reason += " 口味和出品稳定性足够强，等待是需要管理的成本。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if wait_cause == "influencer_hype":
        weak_taste = taste < 4.3 or consistency < 4.2
        decision = "avoid" if weak_taste and not plan_b else "switch_plan_b"
        reason = "等待成本主要来自打卡热度"
        if weak_taste or hype_risk in {"medium", "high"}:
            reason += "，且口味稳定性不足。"
        else:
            reason += "。"
        action = "不建议为了网红热度长时间等待；如果现场排队明显，直接切换 Plan B。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if wait_cause == "limited_seats":
        decision = "off_peak" if off_peak < wait_minutes else "pre_queue"
        reason = "等待更多来自座位少，不一定代表体验差，错峰会更合适。"
        action = "避开高峰或提前安排；如果现场等待超过上限，再切换 Plan B。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if wait_cause == "peak_hour":
        if off_peak <= max(0, wait_minutes - 10):
            decision = "off_peak"
            reason = "等待主要来自高峰期，错峰后等待成本明显下降。"
            action = "如果时间能调整，建议错峰；如果必须现在去，超过等待上限就切 Plan B。"
        elif wait_minutes <= max(max_wait, 20):
            decision = "go_now"
            reason = "等待主要来自高峰期，但当前等待成本仍可控。"
            action = "可以按当前方案去，但到店先确认排队状态。"
        else:
            decision = "switch_plan_b"
            reason = "等待主要来自高峰期，当前等待成本偏高。"
            action = "如果无法错峰，建议切换 Plan B。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if wait_cause == "service_slow":
        decision = "switch_plan_b" if plan_b else "avoid"
        reason = "等待不只是热度问题，可能来自服务或翻台慢，会影响整体体验。"
        action = "不建议硬等；如果有备选，优先切换 Plan B。"
        return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)

    if queue_risk == "high" or (wait_tolerance is not None and wait_minutes > wait_tolerance):
        decision = "switch_plan_b" if no_queue or plan_b else "unknown"
        reason = "等待原因不明确，且当前等待成本偏高。"
        action = "建议到店前先确认排队状态；如果等待超出上限，切换 Plan B。"
    else:
        decision = "go_now"
        reason = "等待原因不明确，但当前等待成本相对可控。"
        action = "可以保留当前选择，到店前确认排队状态。"
    return _build(decision, wait_cause, reason, action, fallback_trigger, DATA_NOTE)


def _build(decision: str, wait_cause: str, reason: str, action: str, fallback_trigger: str, data_note: str) -> dict:
    if decision not in VALID_DECISIONS:
        decision = "unknown"
    return {
        "decision": decision,
        "waitCause": wait_cause or "unknown",
        "reason": reason,
        "action": action,
        "fallbackTrigger": fallback_trigger,
        "dataNote": data_note,
    }


def _find_top_restaurant(top_recommendation: dict, decision_ranking: list[dict]) -> Optional[dict]:
    top_id = top_recommendation.get("restaurantId") or (top_recommendation.get("restaurant") or {}).get("id")
    for item in decision_ranking or []:
        restaurant = item.get("restaurant", {})
        if restaurant.get("id") == top_id or restaurant.get("restaurantId") == top_id:
            return restaurant
    if decision_ranking:
        return decision_ranking[0].get("restaurant")
    return top_recommendation.get("restaurant") if isinstance(top_recommendation.get("restaurant"), dict) else None


def _get_wait_profile(restaurant: dict) -> dict:
    existing = restaurant.get("waitProfile")
    if isinstance(existing, dict):
        profile = dict(existing)
    else:
        profile = {}
    queue_info = restaurant.get("queueInfo", {}) if isinstance(restaurant.get("queueInfo"), dict) else {}
    estimated = _to_int(profile.get("estimatedWaitMinutes"), _to_int(queue_info.get("estimatedWaitMinutes"), 0))
    queue_risk = profile.get("queueRisk") or queue_info.get("queueRisk") or restaurant.get("waitingRisk") or _infer_queue_risk(estimated)
    profile.setdefault("estimatedWaitMinutes", estimated)
    profile.setdefault("queueRisk", queue_risk)
    profile.setdefault("waitCause", "unknown")
    profile.setdefault("onlineQueueSupported", bool(queue_info.get("onlineQueueAvailable", False)))
    profile.setdefault("reservationSupported", False)
    profile.setdefault("offPeakWaitMinutes", max(0, int(estimated * 0.7)))
    profile.setdefault("suggestedQueueLeadMinutes", max(0, estimated - profile["offPeakWaitMinutes"]))
    return profile


def _get_estimated_wait(restaurant: dict) -> int:
    queue_info = restaurant.get("queueInfo", {}) if isinstance(restaurant.get("queueInfo"), dict) else {}
    return _to_int(queue_info.get("estimatedWaitMinutes"), 0)


def _build_fallback_trigger(plan_b: Optional[dict], max_wait: int) -> str:
    effective_wait = max_wait if max_wait > 0 else 20
    if not plan_b:
        return "暂无稳妥备选；到店前更需要先确认排队状态。"
    restaurant = plan_b.get("restaurant", {}) if isinstance(plan_b, dict) else {}
    name = restaurant.get("name") or restaurant.get("restaurantName") or "Plan B"
    return f"现场等待超过 {effective_wait} 分钟，或无法提前取号/预约时，切换到「{name}」。"


def _infer_queue_risk(wait_minutes: int) -> str:
    if wait_minutes >= 35:
        return "high"
    if wait_minutes >= 15:
        return "medium"
    return "low"


def _to_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default
