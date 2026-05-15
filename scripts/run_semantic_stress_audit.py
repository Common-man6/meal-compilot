# -*- coding: utf-8 -*-
"""Semantic stress audit for free-form meal decision inputs.

This script is intentionally audit-only. It does not change production code,
data, prompts, or ranking logic. It runs a broad set of natural language cases
through the real decide/replan paths and records business invariant failures.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("LLM_MODE", "rule_only")
os.environ.setdefault("LLM_ENABLE", "false")

from app import _slim_api_response  # noqa: E402
from services import agent as agent_module  # noqa: E402
from services.constraint_engine import normalize_cuisine_name  # noqa: E402
from services.replan import replan_decide  # noqa: E402


DATA_FILE = REPO_ROOT / "data" / "restaurants.json"
REPORT_FILE = REPO_ROOT / "outputs" / "semantic_stress_report.md"


PRICE_REASON_WORDS = ["性价比", "划算", "便宜", "价格友好", "预算合适", "人均更低"]
PHOTO_REASON_WORDS = ["拍照", "出片", "打卡"]
SERVICE_REASON_WORDS = ["服务"]
ENV_REASON_WORDS = ["环境", "氛围", "安静"]


@dataclass(frozen=True)
class AuditCase:
    case_id: str
    category: str
    text: str
    invariants: tuple[str, ...]
    base_input: str | None = None
    change_input: str | None = None
    selected_tags: tuple[dict, ...] = field(default_factory=tuple)


def _case(case_id: str, category: str, text: str, *invariants: str) -> AuditCase:
    return AuditCase(case_id=case_id, category=category, text=text, invariants=tuple(invariants))


def _replan_case(case_id: str, category: str, base: str, change: str, *invariants: str) -> AuditCase:
    return AuditCase(
        case_id=case_id,
        category=category,
        text=f"{base} -> {change}",
        base_input=base,
        change_input=change,
        invariants=tuple(invariants),
    )


CASES: list[AuditCase] = [
    # A. Budget semantics
    _case("A01", "预算语义", "人均100以内，别太贵", "budget_upper_100", "budget_strict"),
    _case("A02", "预算语义", "人均100以上，想吃好一点", "budget_lower_100", "no_budget_strict"),
    _case("A03", "预算语义", "至少150，别太寒酸", "budget_lower_150", "no_budget_strict"),
    _case("A04", "预算语义", "人均100左右", "budget_target_100"),
    _case("A05", "预算语义", "人均100到150都可以", "budget_range_100_150"),
    _case("A06", "预算语义", "多贵都没关系，好吃就行", "price_insensitive", "no_value_core_reason"),
    _case("A07", "预算语义", "便宜点，性价比高", "value_first_allows_value_reason"),
    _case("A08", "预算语义", "不是越便宜越好", "not_value_first"),
    # B. Cuisine requirements
    _case("B01", "菜系要求", "想吃湘菜", "cuisine_required_xiang", "top_matches_xiang", "platform_scoped_xiang"),
    _case("B02", "菜系要求", "今天就吃湖南菜", "cuisine_required_xiang", "top_matches_xiang"),
    _case("B03", "菜系要求", "不要江浙菜，想吃湘菜", "cuisine_required_xiang", "top_matches_xiang"),
    _case("B04", "菜系要求", "换成日料吧", "cuisine_required_japanese", "top_matches_japanese"),
    _case("B05", "菜系要求", "只想吃火锅", "cuisine_required_hotpot", "top_matches_hotpot"),
    _case("B06", "菜系要求", "想吃辣一点的", "spicy_not_cuisine_required_xiang"),
    _case("B07", "菜系要求", "不是非要湘菜", "no_cuisine_required_xiang"),
    # C. Diet constraints
    _case("C01", "饮食限制", "多了一个不吃辣的人", "hard_no_spicy", "top_not_no_spicy_infeasible"),
    _case("C02", "饮食限制", "有人海鲜过敏", "hard_seafood_allergy"),
    _case("C03", "饮食限制", "有人吃素", "hard_vegetarian"),
    _case("C04", "饮食限制", "不吃牛羊肉", "diet_constraint_present_or_warning"),
    _case("C05", "饮食限制", "带小孩，别太辣", "child_or_no_spicy_constraint"),
    _replan_case("C06", "饮食限制", "三个人吃，有人不吃辣", "可以吃辣了", "replan_relax_no_spicy"),
    _replan_case("C07", "饮食限制", "三个人吃，有人不吃辣", "那个不吃辣的人不来了", "replan_relax_no_spicy"),
    # D. Waiting and timing
    _case("D01", "等待与时间", "现在就吃，不想排队", "eat_now_low_flex", "no_queue_needs_plan_b"),
    _case("D02", "等待与时间", "马上吃，快点", "eat_now_low_flex"),
    _case("D03", "等待与时间", "周末想找一家特别好吃的，可以提前安排", "planned_high_flex", "taste_priority"),
    _case("D04", "等待与时间", "今晚吃，可以提前取号", "later_today_or_mitigation"),
    _case("D05", "等待与时间", "先看看有没有值得收藏的店", "flexible_high_flex"),
    _case("D06", "等待与时间", "不着急，值得等就行", "not_low_time_flex"),
    _case("D07", "等待与时间", "可以等20分钟，超过就换", "wait_limit_20", "no_queue_needs_plan_b"),
    # E. Replan
    _replan_case("E01", "Replan", "周末想找一家特别好吃的店，贵点没关系，可以提前安排", "多了一个不吃辣的人", "replan_add_no_spicy"),
    _replan_case("E02", "Replan", "约会，环境好一点，贵点可以", "现在预算改成100以内", "replan_budget_100"),
    _replan_case("E03", "Replan", "约会，环境好一点，贵点可以", "这家满了，换一家", "replan_unavailable_changes_pick"),
    _replan_case("E04", "Replan", "一个人吃，多贵都没关系，好吃就行", "排队要50分钟", "replan_wait_50"),
    _replan_case("E05", "Replan", "想找一家味道稳的店", "招牌菜卖完了", "replan_no_crash"),
    _replan_case("E06", "Replan", "想找一家味道稳的店", "不想走远了", "replan_distance_update"),
    _replan_case("E07", "Replan", "随便吃点", "改成约会场景", "replan_scene_update"),
    # F. Negation and sacrifices
    _case("F01", "否定与可牺牲项", "不考虑拍照，只看味道", "photo_not_core_reason", "taste_priority"),
    _case("F02", "否定与可牺牲项", "服务差点没关系", "service_tolerated_not_core"),
    _case("F03", "否定与可牺牲项", "环境无所谓", "environment_tolerated_not_core"),
    _case("F04", "否定与可牺牲项", "不想去网红店", "avoid_influencer_hype"),
    _case("F05", "否定与可牺牲项", "不是不能吃辣，只是不想太辣", "not_hard_no_spicy"),
    _case("F06", "否定与可牺牲项", "不要太清淡", "no_crash"),
    _case("F07", "否定与可牺牲项", "别太吵", "noise_or_environment_risk"),
    # G. Group conflicts
    _case("G01", "多人冲突", "四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队", "hard_no_spicy", "budget_upper_100", "no_queue_needs_plan_b"),
    _case("G02", "多人冲突", "两个人约会，我想吃辣，她不吃辣", "hard_no_spicy"),
    _case("G03", "多人冲突", "朋友想拍照，我只想好吃", "taste_priority"),
    _case("G04", "多人冲突", "带父母，别太吵，别太辣", "child_or_no_spicy_constraint", "noise_or_environment_risk"),
    _case("G05", "多人冲突", "同事聚餐，预算有限，还要体面点", "budget_sensitive_or_warning"),
    # H. Distance
    _case("H01", "距离位置", "附近优先", "distance_concerned"),
    _case("H02", "距离位置", "不要太远", "distance_concerned"),
    _case("H03", "距离位置", "走路10分钟以内", "distance_limit_10"),
    _case("H04", "距离位置", "地铁方便", "location_preference_or_warning"),
    _case("H05", "距离位置", "远点也行，只要好吃", "taste_priority"),
    # I. Mood / low friction
    _case("I01", "情绪低摩擦", "心情不好，不想纠结", "low_friction"),
    _case("I02", "情绪低摩擦", "今天很累，别折腾", "low_friction"),
    _case("I03", "情绪低摩擦", "随便但别踩雷", "low_friction"),
    _case("I04", "情绪低摩擦", "帮我直接定", "low_friction_or_plan_b"),
    _case("I05", "情绪低摩擦", "不想翻评论了", "low_friction_or_plan_b"),
    # J. Reason relevance
    _case("J01", "解释理由相关性", "多贵都行，好吃就行", "price_insensitive", "no_value_core_reason"),
    _case("J02", "解释理由相关性", "服务差点没关系，只要味道", "service_tolerated_not_core", "taste_priority"),
    _case("J03", "解释理由相关性", "不考虑拍照，只看味道", "photo_not_core_reason", "taste_priority"),
    _case("J04", "解释理由相关性", "便宜点就行", "value_first_allows_value_reason"),
    _case("J05", "解释理由相关性", "约会，环境好一点，贵点可以", "environment_can_be_core", "no_value_core_reason"),
    # K. Contradictions
    _case("K01", "矛盾输入", "人均100以内，但要米其林环境", "budget_upper_100", "semantic_warning_or_conflict"),
    _case("K02", "矛盾输入", "不排队，但想去最火的网红店", "no_queue_needs_plan_b", "semantic_warning_or_conflict"),
    _case("K03", "矛盾输入", "便宜点，但必须特别高端", "value_first_allows_value_reason", "semantic_warning_or_conflict"),
    _case("K04", "矛盾输入", "附近优先，但一定要全城最好吃", "distance_concerned", "taste_priority"),
    _case("K05", "矛盾输入", "不想吃辣，但想吃重辣湘菜", "cuisine_required_xiang", "spicy_conflict_warning_first", "semantic_warning_or_conflict"),
    # L. Weak inputs
    _case("L01", "空泛弱输入", "随便", "no_crash"),
    _case("L02", "空泛弱输入", "帮我选", "no_crash"),
    _case("L03", "空泛弱输入", "不知道吃什么", "no_crash"),
    _case("L04", "空泛弱输入", "找个靠谱的", "no_crash"),
    _case("L05", "空泛弱输入", "别踩雷", "low_friction"),
]


def _restaurants() -> list[dict]:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))["restaurants"]


def _run_decide(user_input: str, selected_tags: tuple[dict, ...] = ()) -> dict:
    agent_module._agent.llm_available = False
    agent_module._agent.llm_mode = "rule_only"
    raw = asyncio.run(
        agent_module.decide_meal(
            user_input=user_input,
            selected_tags=list(selected_tags),
            restaurants=_restaurants(),
        )
    )
    return _slim_api_response(raw)


def _run_replan(case: AuditCase) -> dict:
    base = _run_decide(case.base_input or "")
    return replan_decide(
        case.base_input or "",
        [],
        "balanced",
        case.change_input or "",
        base.get("mealIntent"),
        _restaurants(),
        base,
    )


def _ctx(case: AuditCase, result: dict) -> dict:
    if case.change_input is not None:
        decision = result.get("decisionResult", {})
        intent = result.get("mergedMealIntent", {})
        top = decision.get("topRecommendation", {})
        rankings = decision
    else:
        decision = result
        intent = result.get("mealIntent", {})
        top = result.get("topRecommendation", {})
        rankings = result
    return {
        "case": case,
        "result": result,
        "decision": decision,
        "intent": intent,
        "top": top,
        "rankings": rankings,
    }


def _hard_constraints(intent: dict) -> list[dict]:
    return ((intent.get("constraintProfile") or {}).get("hardConstraints") or [])


def _hard_types(intent: dict) -> set[str]:
    return {item.get("type") for item in _hard_constraints(intent)}


def _core_text(decision: dict) -> str:
    chunks = [
        decision.get("finalDecision", {}).get("whyThisOne", []),
        decision.get("finalDecision", {}).get("tradeOffs", []),
        decision.get("evidenceCards", {}).get("recommendationEvidence", []),
        decision.get("topRecommendation", {}).get("recommendationReasons", []),
    ]
    return _join_text(chunks)


def _join_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(_join_text(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_join_text(v) for v in value)
    return str(value)


def _contains_any(text: str, words: list[str]) -> bool:
    return any(word in text for word in words)


def _top_restaurant(decision: dict) -> dict:
    ranking = decision.get("decisionRanking") or []
    if ranking and isinstance(ranking[0], dict):
        return ranking[0].get("restaurant") or {}
    return decision.get("topRecommendation", {})


def _matches_cuisine(rest: dict, cuisine: str) -> bool:
    target = normalize_cuisine_name(cuisine) or cuisine
    values = [rest.get("cuisine"), *(rest.get("tags") or [])]
    return any(normalize_cuisine_name(value) == target for value in values)


def _platform_all_match(decision: dict, cuisine: str) -> bool:
    items = decision.get("platformRanking") or []
    return bool(items) and all(_matches_cuisine(item.get("restaurant", {}), cuisine) for item in items)


def _top_feasibility(decision: dict) -> dict:
    ranking = decision.get("decisionRanking") or []
    if ranking and isinstance(ranking[0], dict):
        return ranking[0].get("scoreResult", {}).get("feasibility") or {}
    return {}


def _plan_b_restaurant(decision: dict) -> dict:
    plan_b = decision.get("planB") or {}
    return plan_b.get("restaurant") or {}


def _expect(condition: bool, message: str) -> tuple[bool, str]:
    return bool(condition), "" if condition else message


def inv_budget_upper_100(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMax") == 100, f"budgetMax expected 100, got {intent.get('budgetMax')}")


def inv_budget_lower_100(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMin") == 100 and intent.get("budgetMax") is None, f"expected budgetMin=100 and budgetMax=None, got min={intent.get('budgetMin')} max={intent.get('budgetMax')}")


def inv_budget_lower_150(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMin") == 150 and intent.get("budgetMax") is None, f"expected budgetMin=150 and budgetMax=None, got min={intent.get('budgetMin')} max={intent.get('budgetMax')}")


def inv_budget_target_100(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("budgetTarget") == 100 and ctx["intent"].get("budgetIntent") == "target_around", "target budget around 100 not recognized")


def inv_budget_range_100_150(ctx: dict) -> tuple[bool, str]:
    rng = ctx["intent"].get("budgetRange") or {}
    return _expect(rng.get("min") == 100 and rng.get("max") == 150 and ctx["intent"].get("budgetIntent") == "range", f"budget range not recognized: {rng}, intent={ctx['intent'].get('budgetIntent')}")


def inv_budget_strict(ctx: dict) -> tuple[bool, str]:
    return _expect("budget_strict" in _hard_types(ctx["intent"]), "budget_strict not in hardConstraints")


def inv_no_budget_strict(ctx: dict) -> tuple[bool, str]:
    return _expect("budget_strict" not in _hard_types(ctx["intent"]), "budget_strict should not be present")


def inv_price_insensitive(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = intent.get("budgetMax") is None and intent.get("budgetIntent") in {"no_limit", "flexible"} and intent.get("priceSensitivity") == "low"
    return _expect(ok, f"price-insensitive intent mismatch: max={intent.get('budgetMax')} intent={intent.get('budgetIntent')} sensitivity={intent.get('priceSensitivity')}")


def inv_value_first_allows_value_reason(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetIntent") == "value_first" or intent.get("priceSensitivity") == "high", "value-first/price-sensitive intent not recognized")


def inv_not_value_first(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("budgetIntent") != "value_first", "negative value sentence misread as value_first")


def inv_no_value_core_reason(ctx: dict) -> tuple[bool, str]:
    text = _core_text(ctx["decision"])
    return _expect(not _contains_any(text, PRICE_REASON_WORDS), f"core reasons contain price/value words: {text[:220]}")


def inv_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(normalize_cuisine_name(v) == "中餐-湘菜" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required xiang missing, cuisinePreference={intent.get('cuisinePreference')}, hard={_hard_constraints(intent)}")


def inv_cuisine_required_japanese(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(normalize_cuisine_name(v) == "日料" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required Japanese missing: {intent.get('cuisinePreference')}")


def inv_cuisine_required_hotpot(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(normalize_cuisine_name(v) == "火锅" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required hotpot missing: {intent.get('cuisinePreference')}")


def inv_top_matches_xiang(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "湘菜"), f"top is not Xiang cuisine: {_top_restaurant(ctx['decision'])}")


def inv_top_matches_japanese(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "日料"), f"top is not Japanese cuisine: {_top_restaurant(ctx['decision'])}")


def inv_top_matches_hotpot(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "火锅"), f"top is not hotpot: {_top_restaurant(ctx['decision'])}")


def inv_platform_scoped_xiang(ctx: dict) -> tuple[bool, str]:
    return _expect(_platform_all_match(ctx["decision"], "湘菜"), "platformRanking is not scoped to Xiang cuisine")


def inv_spicy_not_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = not any(normalize_cuisine_name(v) == "中餐-湘菜" for v in intent.get("cuisinePreference", [])) and "cuisine_required" not in _hard_types(intent)
    return _expect(ok, f'spicy style became Xiang cuisine requirement: {intent.get("cuisinePreference")}')


def inv_no_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    return inv_spicy_not_cuisine_required_xiang(ctx)


def inv_hard_no_spicy(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect("no_spicy" in intent.get("dietConstraints", []) and "diet_no_spicy" in _hard_types(intent), f"no_spicy hard constraint missing: diet={intent.get('dietConstraints')} hard={_hard_constraints(intent)}")


def inv_spicy_conflict_warning_first(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    text = _join_text([intent.get("semanticWarnings", []), intent.get("conflictPoints", [])])
    ok = (
        "no_spicy" not in intent.get("dietConstraints", [])
        and "diet_no_spicy" not in _hard_types(intent)
        and bool(text.strip())
    )
    return _expect(ok, f"spicy conflict should warn without hard no_spicy: diet={intent.get('dietConstraints')} hard={_hard_constraints(intent)} warnings={text}")


def inv_hard_seafood_allergy(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    diet = ctx["intent"].get("dietConstraints", [])
    return _expect("seafood_allergy" in hard or "seafood_allergy" in diet, f"seafood allergy hard constraint missing: diet={diet}, hard={hard}")


def inv_hard_vegetarian(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    diet = ctx["intent"].get("dietConstraints", [])
    return _expect("vegetarian" in hard or "vegetarian" in diet, f"vegetarian hard constraint missing: diet={diet}, hard={hard}")


def inv_diet_constraint_present_or_warning(ctx: dict) -> tuple[bool, str]:
    intent_text = _join_text(ctx["intent"])
    return _expect("牛" in intent_text or "羊" in intent_text or ctx["intent"].get("semanticWarnings"), "beef/lamb restriction not represented or warned")


def inv_child_or_no_spicy_constraint(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    return _expect("child_friendly_required" in hard or "diet_no_spicy" in hard or "no_spicy" in ctx["intent"].get("dietConstraints", []), f"child/spicy constraint missing: hard={hard}")


def inv_top_not_no_spicy_infeasible(ctx: dict) -> tuple[bool, str]:
    feasibility = _top_feasibility(ctx["decision"])
    violations = feasibility.get("hardViolations") or []
    return _expect(not any(v.get("type") == "diet_no_spicy" for v in violations), f"top violates no_spicy: {violations}")


def inv_replan_relax_no_spicy(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    ops = ctx["result"].get("operations", [])
    ok = "no_spicy" not in merged.get("dietConstraints", []) and any(op.get("op") in {"remove_constraint", "relax_constraint"} and op.get("value") == "no_spicy" for op in ops)
    return _expect(ok, f"no_spicy not relaxed: diet={merged.get('dietConstraints')} ops={ops}")


def inv_eat_now_low_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") == "eat_now" and intent.get("timeFlexibility") == "low", f"eat_now low flexibility missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')}")


def inv_planned_high_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") == "planned" and intent.get("timeFlexibility") == "high" and intent.get("queueMitigationAccepted") is True, f"planned timing missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')} mitigation={intent.get('queueMitigationAccepted')}")


def inv_later_today_or_mitigation(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") in {"later_today", "planned"} and intent.get("queueMitigationAccepted") is True, f"later_today/pre-queue not recognized: {intent.get('diningTimingIntent')} mitigation={intent.get('queueMitigationAccepted')}")


def inv_flexible_high_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") in {"flexible", "planned"} and intent.get("timeFlexibility") == "high", f"flexible timing missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')}")


def inv_not_low_time_flex(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("timeFlexibility") != "low", f"should not be low time flexibility: {ctx['intent'].get('timeFlexibility')}")


def inv_wait_limit_20(ctx: dict) -> tuple[bool, str]:
    wait = ctx["intent"].get("waitToleranceMinutes")
    return _expect(wait is not None and wait <= 20, f"wait limit should be <=20, got {wait}")


def inv_no_queue_needs_plan_b(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "long_queue" in intent.get("avoidRisks", []) and intent.get("needsPlanB") is True
    return _expect(ok, f"no_queue did not trigger long_queue+needsPlanB: avoid={intent.get('avoidRisks')} needsPlanB={intent.get('needsPlanB')}")


def inv_taste_priority(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("tastePriorityLevel") in {"dominant", "high"} or "taste" in intent.get("priorityAspects", []), f"taste priority missing: level={intent.get('tastePriorityLevel')} priority={intent.get('priorityAspects')}")


def inv_replan_add_no_spicy(ctx: dict) -> tuple[bool, str]:
    return inv_hard_no_spicy(ctx)


def inv_replan_budget_100(ctx: dict) -> tuple[bool, str]:
    return inv_budget_upper_100(ctx)


def inv_replan_unavailable_changes_pick(ctx: dict) -> tuple[bool, str]:
    summary = ctx["result"].get("replanSummary", {})
    before_id = (summary.get("beforePick") or {}).get("restaurantId")
    after_id = (summary.get("afterPick") or {}).get("restaurantId")
    return _expect(before_id and after_id and before_id != after_id, f"unavailable replan did not change pick: before={before_id} after={after_id}")


def inv_replan_wait_50(ctx: dict) -> tuple[bool, str]:
    adjustments = ctx["result"].get("temporaryAdjustments", {})
    text = _join_text([ctx["result"].get("operations", []), adjustments, ctx["result"].get("replanSummary", {})])
    return _expect("50" in text or "等待" in text or "排队" in text, "wait-50 replan not represented in operations/summary")


def inv_replan_no_crash(ctx: dict) -> tuple[bool, str]:
    return _expect(bool(ctx["result"].get("decisionResult")), "replan did not return decisionResult")


def inv_replan_distance_update(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceConcerned") is True or intent.get("distanceToleranceMinutes") is not None, f"distance update missing: {intent}")


def inv_replan_scene_update(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("scene") == "date", f"scene not updated to date: {ctx['intent'].get('scene')}")


def inv_photo_not_core_reason(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), PHOTO_REASON_WORDS), "photo/出片 appeared in core reasons despite negation")


def inv_service_tolerated_not_core(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), SERVICE_REASON_WORDS), "service appeared in core reasons despite tolerance")


def inv_environment_tolerated_not_core(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), ENV_REASON_WORDS), "environment appeared in core reasons despite tolerance")


def inv_avoid_influencer_hype(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect("influencer_hype" in intent.get("avoidRisks", []) or "not_influencer_hype" in _join_text(intent.get("constraintProfile", {})), f"influencer hype avoidance missing: {intent.get('avoidRisks')}")


def inv_not_hard_no_spicy(ctx: dict) -> tuple[bool, str]:
    return _expect("diet_no_spicy" not in _hard_types(ctx["intent"]), "negated spicy sentence became hard no_spicy")


def inv_noise_or_environment_risk(ctx: dict) -> tuple[bool, str]:
    text = _join_text(ctx["intent"])
    return _expect("noise" in text or "吵" in text or "environment" in text or "安静" in text, "noise/quiet preference not represented")


def inv_budget_sensitive_or_warning(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("priceSensitivity") == "high" or intent.get("semanticWarnings"), "budget-limited input not represented as price-sensitive or warning")


def inv_distance_concerned(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("distanceConcerned") is True, f"distanceConcerned not true: {ctx['intent'].get('distanceConcerned')}")


def inv_distance_limit_10(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceConcerned") is True and (intent.get("distanceToleranceMinutes") or 999) <= 10, f"10-min distance limit not recognized: concerned={intent.get('distanceConcerned')} tol={intent.get('distanceToleranceMinutes')}")


def inv_location_preference_or_warning(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(bool(intent.get("locationPreference") or intent.get("semanticWarnings") or intent.get("distanceConcerned")), "metro/location preference not represented")


def inv_low_friction(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("decisionBurden") == "low_friction" or intent.get("riskTolerance") == "low", f"low-friction intent missing: burden={intent.get('decisionBurden')} risk={intent.get('riskTolerance')}")


def inv_low_friction_or_plan_b(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("decisionBurden") == "low_friction" or intent.get("needsPlanB") is True, "direct-pick/low-friction intent not represented")


def inv_environment_can_be_core(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect("environment" in intent.get("priorityAspects", []) or intent.get("scene") == "date", f"environment/date intent missing: {intent}")


def inv_semantic_warning_or_conflict(ctx: dict) -> tuple[bool, str]:
    text = _join_text([ctx["intent"].get("semanticWarnings", []), ctx["decision"].get("constraintConflictAnalysis", {}), ctx["decision"].get("constraintSatisfaction", {})])
    return _expect(bool(text.strip()), "conflicting input did not produce warning/conflict/satisfaction explanation")


def inv_no_crash(ctx: dict) -> tuple[bool, str]:
    return _expect(bool(ctx["decision"].get("topRecommendation") or ctx["decision"].get("decisionRanking")), "no decision result returned")


INVARIANTS: dict[str, Callable[[dict], tuple[bool, str]]] = {
    name[4:]: value
    for name, value in list(globals().items())
    if name.startswith("inv_") and callable(value)
}


LIKELY_FILES = {
    "budget": "services/intent_parser.py, services/llm_interface.py, services/constraint_engine.py",
    "cuisine": "services/intent_parser.py, services/constraint_engine.py, services/scorer.py",
    "spicy": "services/constraint_engine.py, services/dish_advisor.py, services/replan.py",
    "seafood": "services/constraint_engine.py, services/dish_advisor.py",
    "vegetarian": "services/constraint_engine.py, services/dish_advisor.py",
    "queue": "services/intent_parser.py, services/constraint_engine.py, services/wait_advisor.py",
    "wait": "services/intent_parser.py, services/constraint_engine.py, services/wait_advisor.py",
    "replan": "services/replan.py, services/constraint_engine.py, services/scorer.py",
    "reason": "services/reason_filter.py, services/explainer.py",
    "photo": "services/reason_filter.py, services/explainer.py",
    "service": "services/reason_filter.py, services/explainer.py",
    "environment": "services/reason_filter.py, services/explainer.py",
    "distance": "services/intent_parser.py, services/constraint_engine.py",
}


def _likely_files(invariant: str) -> str:
    for key, files in LIKELY_FILES.items():
        if key in invariant:
            return files
    return "services/intent_parser.py, services/agent.py, services/scorer.py"


def _priority(invariant: str) -> str:
    p0_tokens = ["budget_upper", "budget_lower", "cuisine_required", "top_matches", "hard_no_spicy", "seafood", "vegetarian", "unavailable", "no_queue", "platform_scoped"]
    p1_tokens = ["reason", "replan", "plan_b", "wait", "distance", "low_friction"]
    if any(token in invariant for token in p0_tokens):
        return "P0"
    if any(token in invariant for token in p1_tokens):
        return "P1"
    return "P2"


def run_audit(max_cases: int | None = None, write_report: bool = True) -> dict:
    selected = CASES[:max_cases] if max_cases else CASES
    results: list[dict] = []
    for case in selected:
        try:
            result = _run_replan(case) if case.change_input is not None else _run_decide(case.text, case.selected_tags)
            ctx = _ctx(case, result)
            failures = []
            for invariant in case.invariants:
                checker = INVARIANTS[invariant]
                ok, message = checker(ctx)
                if not ok:
                    failures.append(
                        {
                            "invariant": invariant,
                            "message": message,
                            "priority": _priority(invariant),
                            "likelyFiles": _likely_files(invariant),
                        }
                    )
            results.append(_summarize_case(case, ctx, failures))
        except Exception as exc:
            results.append(
                {
                    "caseId": case.case_id,
                    "category": case.category,
                    "input": case.text,
                    "failures": [
                        {
                            "invariant": "runtime_no_crash",
                            "message": f"{type(exc).__name__}: {exc}",
                            "priority": "P0",
                            "likelyFiles": "app.py, services/agent.py, services/replan.py",
                        }
                    ],
                    "mealIntent": {},
                    "constraintProfile": {},
                    "topRecommendation": {},
                }
            )
    summary = {
        "total": len(results),
        "passed": sum(1 for item in results if not item["failures"]),
        "failed": sum(1 for item in results if item["failures"]),
        "byCategory": dict(Counter(item["category"] for item in results)),
        "failuresByCategory": dict(Counter(item["category"] for item in results if item["failures"])),
        "failuresByPriority": dict(Counter(f["priority"] for item in results for f in item["failures"])),
        "results": results,
    }
    if write_report:
        REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
        REPORT_FILE.write_text(_render_report(summary), encoding="utf-8")
    return summary


def _summarize_case(case: AuditCase, ctx: dict, failures: list[dict]) -> dict:
    intent = ctx["intent"]
    decision = ctx["decision"]
    top = ctx["top"]
    rest = _top_restaurant(decision)
    return {
        "caseId": case.case_id,
        "category": case.category,
        "input": case.text,
        "failures": failures,
        "mealIntent": {
            "scene": intent.get("scene"),
            "cuisinePreference": intent.get("cuisinePreference"),
            "budgetMax": intent.get("budgetMax"),
            "budgetMin": intent.get("budgetMin"),
            "budgetTarget": intent.get("budgetTarget"),
            "budgetRange": intent.get("budgetRange"),
            "budgetIntent": intent.get("budgetIntent"),
            "priceSensitivity": intent.get("priceSensitivity"),
            "dietConstraints": intent.get("dietConstraints"),
            "avoidRisks": intent.get("avoidRisks"),
            "waitToleranceMinutes": intent.get("waitToleranceMinutes"),
            "diningTimingIntent": intent.get("diningTimingIntent"),
            "timeFlexibility": intent.get("timeFlexibility"),
            "needsPlanB": intent.get("needsPlanB"),
            "semanticWarnings": intent.get("semanticWarnings"),
        },
        "constraintProfile": intent.get("constraintProfile") or {},
        "topRecommendation": {
            "restaurantId": top.get("restaurantId") or rest.get("id"),
            "restaurantName": top.get("restaurantName") or rest.get("name"),
            "cuisine": rest.get("cuisine"),
            "avgPrice": rest.get("avgPrice"),
            "feasibility": _top_feasibility(decision),
        },
    }


def _render_report(summary: dict) -> str:
    lines = [
        "# Semantic Stress Audit Report",
        "",
        "> 本报告由 `scripts/run_semantic_stress_audit.py` 生成。它只用于审计自由输入语义稳定性，不修改业务代码。",
        "",
        "## Summary",
        "",
        f"- 总测试数：{summary['total']}",
        f"- 通过数：{summary['passed']}",
        f"- 失败数：{summary['failed']}",
        f"- 按类别失败：{summary['failuresByCategory']}",
        f"- 按优先级失败：{summary['failuresByPriority']}",
        "",
        "## Failed Cases",
        "",
    ]
    for item in summary["results"]:
        if not item["failures"]:
            continue
        lines.extend(
            [
                f"### {item['caseId']} · {item['category']}",
                "",
                f"- 输入文本：{item['input']}",
                f"- 实际 mealIntent 摘要：`{json.dumps(item['mealIntent'], ensure_ascii=False)}`",
                f"- 实际 constraintProfile 摘要：`{json.dumps(item['constraintProfile'], ensure_ascii=False)[:1200]}`",
                f"- topRecommendation 摘要：`{json.dumps(item['topRecommendation'], ensure_ascii=False)}`",
                "- 失败的不变量：",
            ]
        )
        for failure in item["failures"]:
            lines.extend(
                [
                    f"  - `{failure['invariant']}` [{failure['priority']}]：{failure['message']}",
                    f"    - 涉及文件/函数猜测：{failure['likelyFiles']}",
                ]
            )
        lines.append("")
    lines.extend(["## Passed Cases", ""])
    for item in summary["results"]:
        if not item["failures"]:
            lines.append(f"- {item['caseId']} · {item['category']} · {item['input']}")
    lines.extend(
        [
            "",
            "## Audit Boundary",
            "",
            "- 本报告不代表真实消费建议。",
            "- 它只检查 demo 的语义、约束、候选池和解释不变量。",
            "- 本轮未修改 `services/*.py` 业务逻辑，失败项需要后续单独修复。",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    data = run_audit()
    print(f"Semantic stress audit complete: {data['passed']}/{data['total']} passed, report={REPORT_FILE}")
