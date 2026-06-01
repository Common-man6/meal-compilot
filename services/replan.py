# -*- coding: utf-8 -*-
"""LLM-first semantic delta engine for /api/replan.

/api/replan is not an open chat endpoint. It takes the previous meal intent,
the previous decision result, and one new user sentence, then turns that
sentence into precise delta operations. Ranking still comes from the existing
mealIntent + weightProfile + score_restaurant chain.
"""
from __future__ import annotations

import asyncio
import copy
import json
import re
from typing import Any, Optional

from .action_timeline import generate_action_timeline
from .counterfactual import generate_counterfactuals
from .decision_maker import generate_final_decision, generate_final_decision_text
from .decision_route import generate_decision_route
from .decision_style import build_decision_style_applied, validate_decision_style
from .dish_advisor import generate_dish_advice
from .evidence_cards import generate_evidence_cards
from .explainer import (
    generate_decision_explanation,
    generate_restaurant_explanation,
    generate_why_ranking_changed,
)
from .group_compromise import generate_group_compromise
from .group_fairness import generate_group_fairness_ledger
from .intent_parser import (
    _is_excluded_cuisine_context,
    _is_optional_cuisine_context,
    parse_meal_intent,
    validate_meal_intent,
)
from .llm_interface import call_llm_json, is_llm_enabled
from .plan_b import generate_plan_b
from .reviewer import review_decision
from .scorer import rank_restaurants
from .signal_extractor import extract_shop_signals
from .tag_registry import normalize_selected_tags
from .wait_advisor import generate_wait_worth_advice
from .weight_profile import build_weight_profile
from .constraint_engine import (
    build_constraint_profile,
    build_constraint_satisfaction,
    evaluate_candidate_feasibility,
    feasibility_rank_key,
    normalize_cuisine_preferences,
)


DATA_DISCLAIMER = (
    "本项目使用 demo 合成餐厅数据，仅用于验证饭局决策解释和二次决策链路，"
    "不代表真实商家质量、真实排队时间或真实消费建议。"
)

RESTAURANT_SUMMARY_FIELDS = [
    "id",
    "name",
    "cuisine",
    "avgPrice",
    "distanceMinutes",
    "distanceKm",
    "walkMinutes",
    "taxiMinutes",
    "transitMinutes",
    "distanceLabel",
    "platformRating",
    "queueInfo",
    "waitingRisk",
    "environmentTags",
    "dishHighlights",
    "photoFriendly",
    "businessHours",
]

LIST_FIELDS = {
    "dietConstraints",
    "avoidRisks",
    "priorityAspects",
    "toleratedWeaknesses",
    "conflictPoints",
    "cuisinePreference",
}
VALUE_FIELDS = {
    "budgetMax",
    "budgetIntent",
    "budgetFlexibility",
    "priceSensitivity",
    "waitToleranceMinutes",
    "distanceToleranceMinutes",
    "partySize",
    "photoNeed",
    "riskTolerance",
    "distanceConcerned",
    "wantsLocal",
    "locationPreference",
    "needsPlanB",
    "scene",
    "groupPreferences",
    "commonConstraints",
    "tastePreference",
    "spicyPreference",
    "spicyTolerance",
}
VALID_OPS = {
    "add_constraint",
    "remove_constraint",
    "relax_constraint",
    "replace_value",
    "add_preference",
    "remove_preference",
    "increase_tolerance",
    "decrease_tolerance",
    "penalize_restaurant",
    "exclude_restaurant",
    "mark_unavailable",
    "replace_or_add_constraint",
}
VALID_TARGET_TYPES = {
    "current_primary",
    "plan_b",
    "plan_c",
    "specific_restaurant",
    "all_candidates",
    "user_preferences",
}
VALID_REPLAN_TYPES = {
    "live_replan",
    "what_if",
    "preference_update",
    "constraint_update",
    "availability_issue",
    "group_change",
    "unknown",
}


def _default_delta(change_input: str = "") -> dict:
    return {
        "replanType": "unknown",
        "confidence": 0.0,
        "changeTypes": [],
        "operations": [],
        "affectedTarget": {
            "targetType": "user_preferences",
            "restaurantId": None,
            "restaurantName": None,
            "reason": "暂未识别到明确影响对象",
        },
        "explanation": "暂未识别到明确变化，先保留原决策。",
        "rawInput": change_input or "",
        "changedFields": {},
        "addedConstraints": [],
        "relaxedConstraints": [],
        "addedRisks": [],
        "removedRisks": [],
        "dietChanges": [],
        "preferenceChanges": [],
    }


def _clean_text(value: Any) -> Any:
    """Best-effort cleanup for historical mojibake without manual JSON encoding."""
    if isinstance(value, str):
        fixed = value
        for _ in range(2):
            if not any(mark in fixed for mark in ("\u00c3", "\u00c2", "\ufffd")):
                break
            try:
                fixed = fixed.encode("latin1").decode("utf-8")
            except UnicodeError:
                break
        return fixed
    if isinstance(value, list):
        return [_clean_text(item) for item in value]
    if isinstance(value, dict):
        return {key: _clean_text(item) for key, item in value.items()}
    return value


CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "俩": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def _cn_int(text: str) -> Optional[int]:
    text = (text or "").strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    total = 0
    current = 0
    unit_seen = False
    for ch in text:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch == "十":
            unit_seen = True
            total += (current or 1) * 10
            current = 0
        elif ch == "百":
            unit_seen = True
            total += (current or 1) * 100
            current = 0
        else:
            return None
    return total + current if unit_seen or current else None


def parse_duration_minutes(text: str) -> Optional[int]:
    """Parse Chinese/Arabic duration expressions into minutes."""
    if not text:
        return None
    s = str(text).replace(" ", "").replace("個", "个")
    if "半小时" in s or "半个小时" in s:
        return 30

    hour = re.search(r"([0-9]+|[零〇一二两俩三四五六七八九十百]+)个?小时", s)
    if hour:
        n = _cn_int(hour.group(1))
        return n * 60 if n is not None else None

    minute = re.search(r"([0-9]+|[零〇一二两俩三四五六七八九十百]+)分钟", s)
    if minute:
        return _cn_int(minute.group(1))

    return None


def _parse_budget(text: str) -> Optional[int]:
    if not text:
        return None
    if any(k in text for k in ("不限", "无所谓", "随便")):
        return None
    match = re.search(r"(?:预算|人均|提高到|降到|到|以内|控制在)?\s*([0-9]{2,4})\s*(?:元|块)?", text)
    return int(match.group(1)) if match else None


def _has_budget_upper_bound_language(text: str) -> bool:
    """Whether a replan sentence states a concrete budget ceiling."""
    if not text:
        return False
    compact = str(text).replace(" ", "")
    return any(
        keyword in compact
        for keyword in (
            "以内",
            "不超过",
            "别超过",
            "最多",
            "控制在",
            "上限",
            "封顶",
        )
    )


def _parse_party_delta(text: str, base_party_size: int) -> Optional[int]:
    if not text:
        return None
    if "一个人" in text or "我一个人" in text or "只有我" in text:
        return 1
    absolute = re.search(r"(?:变成|临时变成|现在|一共|总共)?\s*([0-9一二两俩三四五六七八九十]+)\s*个人", text)
    if absolute and any(k in text for k in ("变成", "现在", "一共", "总共", "临时")):
        n = _cn_int(absolute.group(1))
        return n if n else None
    added = re.search(r"(?:多了|又多了|加了)\s*([0-9一二两俩三四五六七八九十]+)\s*个人", text)
    if added:
        n = _cn_int(added.group(1))
        return base_party_size + n if n else None
    if "多了个小孩" in text or "多了一个小孩" in text:
        return base_party_size + 1
    return None


def _parse_added_person_count(text: str) -> int:
    """Parse second-turn additions like “他爸爸也要来” without treating them as total party size."""
    compact = (text or "").replace(" ", "")
    if not compact:
        return 0

    explicit = re.search(r"(?:多了|又多了|加了|新增|来了|加上)\s*([0-9一二两俩三四五六七八九十]+)\s*(?:个人|人|位)", compact)
    if explicit:
        return _cn_int(explicit.group(1)) or 0

    pairs = ("爸妈", "父母", "爸爸妈妈", "爹妈")
    if any(f"{word}也" in compact or f"{word}要来" in compact or f"{word}一起来" in compact for word in pairs):
        return 2

    single_people = (
        "爸爸",
        "妈妈",
        "父亲",
        "母亲",
        "老公",
        "老婆",
        "男朋友",
        "女朋友",
        "对象",
        "朋友",
        "同事",
        "孩子",
        "小孩",
        "儿子",
        "女儿",
    )
    arrival_markers = ("也要来", "也来", "要来", "一起来", "一起过来", "也过去", "也去")
    if any(person in compact and any(marker in compact for marker in arrival_markers) for person in single_people):
        return 1

    if any(marker in compact for marker in ("也要来", "也来", "一起来")):
        return 1
    return 0


def _parse_removed_person_count(text: str) -> int:
    compact = (text or "").replace(" ", "")
    if not compact:
        return 0
    explicit = re.search(r"(?:少了|走了|不来了|临时少)\s*([0-9一二两俩三四五六七八九十]+)\s*(?:个人|人|位)", compact)
    if explicit:
        return _cn_int(explicit.group(1)) or 0
    if any(k in compact for k in ("爸爸不来了", "妈妈不来了", "朋友不来了", "同事不来了", "孩子不来了", "小孩不来了", "他不来了", "她不来了")):
        return 1
    return 0


def _detect_spicy_preference(text: str) -> bool:
    """Detect wanting spicy food; this is a taste preference, not no_spicy."""
    compact = (text or "").replace(" ", "")
    if not compact:
        return False
    if any(k in compact for k in ("可以吃辣了", "能吃辣了", "都能吃辣了", "不吃辣的人不来了")):
        return False
    if any(k in compact for k in ("不吃辣", "不能吃辣", "不要辣", "别太辣", "不想太辣", "微辣")):
        return False
    return any(k in compact for k in ("要吃辣", "想吃辣", "吃辣一点", "辣一点", "重辣", "越辣越好"))


def _append_group_preference(base_intent: dict, count: int, preferences: dict, constraints: Optional[dict] = None) -> list[dict]:
    groups = copy.deepcopy(base_intent.get("groupPreferences") or [])
    if count <= 0:
        return groups
    groups.append(
        {
            "count": count,
            "preferences": preferences or {},
            "constraints": constraints or {},
        }
    )
    return groups


def _append_incremental_conflict_warnings(intent: dict) -> dict:
    """Keep merged intent coherent after applying second-turn operations."""
    merged = copy.deepcopy(intent or {})
    diet = merged.setdefault("dietConstraints", [])
    conflicts = merged.setdefault("conflictPoints", [])
    warnings = merged.setdefault("semanticWarnings", [])
    wants_spicy = merged.get("tastePreference") == "spicy" or merged.get("spicyPreference") == "heavy_spicy"
    if "no_spicy" in diet and wants_spicy:
        _append_unique(conflicts, "spicy_conflict")
        _append_unique(warnings, "你同时表达了不吃辣约束和吃辣偏好，系统会优先保护不能吃辣的人，并把辣味需求作为可选偏好处理。")
    return merged


def _infer_change_types_from_operations(operations: list[dict]) -> list[str]:
    change_types: list[str] = []
    for op in operations or []:
        field = op.get("field")
        action = op.get("op")
        if field == "partySize":
            _append_unique(change_types, "ADD_PERSON")
        elif field == "restaurantAvailability" or action in {"penalize_restaurant", "exclude_restaurant", "mark_unavailable"}:
            _append_unique(change_types, "CHANGE_SITUATION")
        elif field in {"dietConstraints", "avoidRisks", "budgetMax", "cuisinePreference"}:
            _append_unique(change_types, "ADD_CONSTRAINT" if action in {"add_constraint", "replace_or_add_constraint", "replace_value"} else "CHANGE_PREFERENCE")
        elif field in {"priorityAspects", "photoNeed", "tastePreference", "spicyPreference", "spicyTolerance", "scene"}:
            _append_unique(change_types, "CHANGE_PREFERENCE")
    return change_types


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _pick_from_result(result: Optional[dict]) -> dict:
    result = result or {}
    pick = (result.get("finalDecision") or {}).get("pick") or {}
    if pick.get("restaurantId") or pick.get("restaurantName"):
        return {
            "restaurantId": pick.get("restaurantId") or None,
            "restaurantName": pick.get("restaurantName") or None,
        }
    top = result.get("topRecommendation") or {}
    return {
        "restaurantId": top.get("restaurantId") or top.get("id") or None,
        "restaurantName": top.get("restaurantName") or top.get("name") or None,
    }


def _collect_targets(result: Optional[dict]) -> list[dict]:
    result = result or {}
    targets: list[dict] = []

    def add(kind: str, rid: Any, name: Any, reason: str) -> None:
        if rid or name:
            targets.append(
                {
                    "targetType": kind,
                    "restaurantId": rid or None,
                    "restaurantName": name or None,
                    "reason": reason,
                }
            )

    primary = _pick_from_result(result)
    add("current_primary", primary.get("restaurantId"), primary.get("restaurantName"), "上一轮当前首选店")

    route = result.get("decisionRoute") or {}
    route_primary = route.get("primary") or {}
    add(
        "current_primary",
        route_primary.get("restaurantId"),
        route_primary.get("restaurantName"),
        "decisionRoute A 首选",
    )

    plan_b = result.get("planB") or {}
    b_rest = plan_b.get("restaurant") or {}
    add("plan_b", b_rest.get("id") or b_rest.get("restaurantId"), b_rest.get("name") or b_rest.get("restaurantName"), "上一轮 Plan B")

    for fb in route.get("fallbacks", []) or []:
        rest = fb.get("restaurant") or {}
        level = str(fb.get("level", "")).upper()
        kind = "plan_b" if level == "B" else "plan_c" if level == "C" else "specific_restaurant"
        add(kind, rest.get("id") or rest.get("restaurantId"), rest.get("name") or rest.get("restaurantName"), f"decisionRoute {level} 备选")

    for item in result.get("decisionRanking", []) or []:
        rest = item.get("restaurant") or {}
        add("specific_restaurant", rest.get("id") or rest.get("restaurantId"), rest.get("name") or rest.get("restaurantName"), "饭局决策榜候选")

    deduped = []
    seen = set()
    for target in targets:
        key = (target.get("targetType"), target.get("restaurantId"), target.get("restaurantName"))
        if key not in seen:
            seen.add(key)
            deduped.append(target)
    return deduped


def _resolve_target(delta_target: Optional[dict], change_input: str, base_result: Optional[dict],
                    current_restaurant_id: Optional[str] = None) -> dict:
    targets = _collect_targets(base_result)
    text = (change_input or "").replace(" ", "")

    if current_restaurant_id:
        for target in targets:
            if target.get("restaurantId") == current_restaurant_id:
                return {**target, "targetType": "current_primary", "reason": "前端指定当前正在考虑的餐厅"}

    target = copy.deepcopy(delta_target or {})
    target_type = target.get("targetType")
    if target_type == "plan_b" or "PlanB" in text or "planB" in text or "备选" in text or "B店" in text:
        for item in targets:
            if item.get("targetType") == "plan_b":
                return {**item, "targetType": "plan_b", "reason": target.get("reason") or "用户提到 Plan B 或备选失败"}
        return {
            "targetType": "plan_b",
            "restaurantId": None,
            "restaurantName": None,
            "reason": target.get("reason") or "用户提到 Plan B，但上一轮结果中未找到具体 Plan B",
        }

    name = target.get("restaurantName")
    rid = target.get("restaurantId")
    if rid or name:
        for item in targets:
            if rid and item.get("restaurantId") == rid:
                return {**item, "targetType": target_type if target_type in VALID_TARGET_TYPES else item.get("targetType"), "reason": target.get("reason") or item.get("reason")}
            if name and item.get("restaurantName") and name in item["restaurantName"]:
                return {**item, "targetType": "specific_restaurant", "reason": target.get("reason") or "用户点名了具体餐厅"}

    for item in targets:
        name = item.get("restaurantName")
        if name and name.replace(" ", "") in text:
            return {**item, "targetType": "specific_restaurant", "reason": "用户点名了具体餐厅"}

    if target_type in {"current_primary", "specific_restaurant", "plan_c", "all_candidates", "user_preferences"}:
        if target_type == "current_primary":
            primary = _pick_from_result(base_result)
            return {
                "targetType": "current_primary",
                "restaurantId": primary.get("restaurantId"),
                "restaurantName": primary.get("restaurantName"),
                "reason": target.get("reason") or "按当前首选店处理",
            }
        return {
            "targetType": target_type,
            "restaurantId": target.get("restaurantId"),
            "restaurantName": target.get("restaurantName"),
            "reason": target.get("reason") or "LLM 识别出的影响对象",
        }

    if any(k in text for k in ("排队", "等", "满了", "没位置", "不开", "关门", "卖完", "招牌菜")):
        primary = _pick_from_result(base_result)
        return {
            "targetType": "current_primary",
            "restaurantId": primary.get("restaurantId"),
            "restaurantName": primary.get("restaurantName"),
            "reason": "用户未指定店名，按当前首选店处理",
        }

    return {
        "targetType": "user_preferences",
        "restaurantId": None,
        "restaurantName": None,
        "reason": target.get("reason") or "该变化影响用户偏好或约束，而不是某个具体餐厅",
    }


def _operation(op: str, field: str, value: Any = None, old_value: Any = None, reason: str = "") -> dict:
    return {
        "op": op,
        "field": field,
        "value": value,
        "oldValue": old_value,
        "reason": reason,
    }


def _normalize_operations(ops: Any, warnings: list[str]) -> list[dict]:
    if not isinstance(ops, list):
        return []
    normalized = []
    for raw in ops:
        if not isinstance(raw, dict):
            warnings.append(f"忽略非法 operation: {raw}")
            continue
        op = raw.get("op")
        field = raw.get("field")
        if op not in VALID_OPS:
            warnings.append(f"忽略未知 operation: {op}")
            continue
        if not field:
            warnings.append(f"忽略缺少 field 的 operation: {op}")
            continue
        normalized.append(
            {
                "op": op,
                "field": field,
                "value": raw.get("value"),
                "oldValue": raw.get("oldValue"),
                "reason": raw.get("reason") or "",
            }
        )
    return normalized


def _build_delta_from_parsed(parsed: dict, change_input: str, base_result: Optional[dict],
                             current_restaurant_id: Optional[str] = None) -> tuple[dict, list[str]]:
    warnings: list[str] = []
    delta = _default_delta(change_input)
    if not isinstance(parsed, dict):
        warnings.append("LLM replan delta 输出不是 object")
        return delta, warnings

    replan_type = parsed.get("replanType") or parsed.get("type") or "unknown"
    if replan_type not in VALID_REPLAN_TYPES:
        warnings.append(f"未知 replanType: {replan_type}")
        replan_type = "unknown"

    operations = _normalize_operations(parsed.get("operations"), warnings)
    target = _resolve_target(parsed.get("affectedTarget"), change_input, base_result, current_restaurant_id)
    confidence = max(0.0, min(1.0, _safe_float(parsed.get("confidence"), 0.0)))

    delta.update(
        {
            "replanType": replan_type,
            "confidence": confidence,
            "operations": operations,
            "affectedTarget": target,
            "explanation": parsed.get("explanation") or _explain_operations(operations),
            "rawInput": change_input or "",
            "changeTypes": parsed.get("changeTypes") if isinstance(parsed.get("changeTypes"), list) else _infer_change_types_from_operations(operations),
        }
    )
    _populate_compat_fields(delta)
    return delta, warnings


def _summarize_decision_result(result: Optional[dict]) -> dict:
    result = result or {}
    route = result.get("decisionRoute") or {}
    plan_b = result.get("planB") or {}
    ranking = []
    for item in (result.get("decisionRanking") or [])[:6]:
        rest = item.get("restaurant") or {}
        ranking.append(
            {
                "restaurantId": rest.get("id") or rest.get("restaurantId"),
                "restaurantName": rest.get("name") or rest.get("restaurantName"),
                "rank": item.get("rank"),
            }
        )
    return {
        "finalDecision": result.get("finalDecision"),
        "topRecommendation": result.get("topRecommendation"),
        "planB": plan_b,
        "decisionRoute": {
            "primary": route.get("primary"),
            "fallbacks": route.get("fallbacks", []),
        },
        "decisionRanking": ranking,
        "waitWorthAdvice": result.get("waitWorthAdvice"),
    }


def _replan_delta_schema() -> dict:
    return {
        "replanType": "constraint_update",
        "confidence": 0.85,
        "operations": [
            {
                "op": "remove_constraint",
                "field": "dietConstraints",
                "value": "no_spicy",
                "oldValue": "no_spicy",
                "reason": "用户表示现在可以吃辣，说明上一轮的不吃辣约束被放宽",
            }
        ],
        "affectedTarget": {
            "targetType": "user_preferences",
            "restaurantId": None,
            "restaurantName": None,
            "reason": "该变化影响用户饮食约束，而不是某个具体餐厅",
        },
        "explanation": "用户放宽了不吃辣约束，应重新评估可选餐厅和菜品。",
    }


async def parse_replan_delta_with_llm(
    base_meal_intent: dict,
    base_decision_result: Optional[dict],
    change_input: str,
) -> dict:
    """Use LLM to parse the second-turn change into delta operations only."""
    system_prompt = """
你是饭局决策 Copilot 的二次决策语义解析器。
你不是在解析一条孤立的新需求，而是在解析“第二轮变化”。
你必须结合 baseMealIntent 判断用户是在新增约束、移除约束、放宽约束、替换约束、新增偏好、移除偏好、增加容忍度、降低容忍度、标记当前店不可用、标记 Plan B 不可用，还是只是问 what-if。

边界：
- 你只输出 JSON object。
- 你只负责解析变化，不得直接推荐餐厅，不得输出 ranking。
- 不要编造餐厅 id；如果目标来自上下文，使用上下文里的 id/name。
- “可以吃辣了”表示放宽 no_spicy，不表示必须吃辣，不要把 spicy 加入 priorityAspects。
- budgetMax/waitToleranceMinutes/distanceToleranceMinutes 为 null 是合法值。

operation 取值：
add_constraint, remove_constraint, relax_constraint, replace_value, add_preference,
remove_preference, increase_tolerance, decrease_tolerance, penalize_restaurant,
exclude_restaurant, mark_unavailable

field 取值：
dietConstraints, avoidRisks, priorityAspects, toleratedWeaknesses, budgetMax,
waitToleranceMinutes, distanceToleranceMinutes, partySize, photoNeed,
conflictPoints, restaurantAvailability, groupPreferences, commonConstraints,
tastePreference, spicyPreference, spicyTolerance

示例：
1. baseMealIntent.dietConstraints=["no_spicy"], changeInput="可以吃辣了"
   -> remove_constraint dietConstraints no_spicy
2. baseMealIntent.priorityAspects=["photo","environment"], changeInput="不考虑拍照了，只看味道"
   -> remove_preference priorityAspects photo + add_preference priorityAspects taste
3. baseMealIntent.budgetMax=100, changeInput="预算可以提高到200"
   -> replace_value budgetMax oldValue=100 value=200
4. baseMealIntent.waitToleranceMinutes=15, changeInput="可以多等一会儿"
   -> increase_tolerance waitToleranceMinutes
5. baseDecisionResult.finalDecision.pick 是当前首选店, changeInput="排队要五十分钟"
   -> penalize_restaurant 或 exclude_restaurant, affectedTarget=current_primary, value 包含 observedWaitMinutes=50
6. baseDecisionResult.planB 是某店, changeInput="Plan B也满了"
   -> mark_unavailable, affectedTarget=plan_b
7. baseMealIntent.dietConstraints=["no_spicy"], changeInput="那个不吃辣的人不来了"
   -> remove_constraint dietConstraints no_spicy
8. baseMealIntent.partySize=3, changeInput="又多了两个人"
   -> replace_value partySize oldValue=3 value=5
9. baseMealIntent.partySize=2, changeInput="他爸爸也要来，要吃辣"
   -> replace_value partySize oldValue=2 value=3 + replace_value tastePreference value="spicy"
      注意：“要吃辣”是口味偏好，不是 no_spicy 约束。
""".strip()
    user_prompt = json.dumps(
        {
            "baseMealIntent": base_meal_intent or {},
            "baseDecisionResult": _summarize_decision_result(base_decision_result),
            "changeInput": change_input or "",
        },
        ensure_ascii=False,
    )
    return await call_llm_json(system_prompt, user_prompt, schema_hint=_replan_delta_schema())


def _fallback_replan_delta(change_input: str, base_intent: dict, base_result: Optional[dict],
                           current_restaurant_id: Optional[str] = None) -> dict:
    """Small fallback parser for high-frequency cases. LLM remains the primary path."""
    text = (change_input or "").replace(" ", "")
    base_intent = base_intent or {}
    operations: list[dict] = []
    change_types: list[str] = []
    replan_type = "unknown"
    confidence = 0.35
    explanation = "暂未识别到明确变化，先保留原决策。"
    target = {"targetType": "user_preferences", "restaurantId": None, "restaurantName": None, "reason": "影响用户偏好或约束"}

    duration = parse_duration_minutes(text)
    budget = _parse_budget(text)
    hypothetical = any(k in text for k in ("如果", "假如", "要是", "能不能", "可以"))

    scene_change = _detect_scene_change(change_input)
    if scene_change:
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "preference_update"
        confidence = max(confidence, 0.82)
        operations.append(
            _operation(
                "replace_value",
                "scene",
                scene_change,
                base_intent.get("scene"),
                "用户修改饭局场景",
            )
        )
        explanation = "你修改了饭局场景，系统会按新场景重新拍板。"

    cuisine_preferences = [
        cuisine
        for cuisine in normalize_cuisine_preferences([text])
        if not _is_optional_cuisine_context(text, cuisine)
        and not _is_excluded_cuisine_context(text, cuisine)
    ]
    if cuisine_preferences:
        _append_unique(change_types, "ADD_CONSTRAINT")
        replan_type = "constraint_update"
        confidence = max(confidence, 0.88)
        operations.append(
            _operation(
                "replace_or_add_constraint",
                "cuisinePreference",
                cuisine_preferences,
                base_intent.get("cuisinePreference"),
                "用户明确指定菜系",
            )
        )
        explanation = f"你明确指定想吃{'、'.join(cuisine_preferences)}，系统会优先在该菜系内重新拍板。"

    relax_spicy = any(k in text for k in ("可以吃辣", "能吃辣", "都能吃辣", "吃辣了", "不吃辣的人不来了", "不吃辣的那个人不来了"))
    add_no_spicy = any(k in text for k in ("不吃辣", "不能吃辣", "不要辣", "怕辣")) and not relax_spicy
    if relax_spicy:
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "constraint_update"
        confidence = 0.86
        operations.append(_operation("remove_constraint", "dietConstraints", "no_spicy", "no_spicy", "你已经放宽了不吃辣约束"))
        operations.append(_operation("remove_constraint", "conflictPoints", "no_spicy", "no_spicy", "不吃辣相关冲突已不再作为硬约束"))
        explanation = "你已经放宽了不吃辣约束，系统会重新纳入部分辣味餐厅，但不会默认你必须吃辣。"
    elif add_no_spicy:
        _append_unique(change_types, "ADD_CONSTRAINT")
        replan_type = "constraint_update"
        confidence = 0.82
        operations.append(_operation("add_constraint", "dietConstraints", "no_spicy", None, "新增不吃辣饮食限制"))
        operations.append(_operation("add_constraint", "conflictPoints", "同行有人不吃辣", None, "多人饮食需求需要折中"))
        explanation = "新增了不吃辣约束，系统会优先避开辣味风险。"

    if any(k in text for k in ("不考虑拍照", "不看拍照", "不看出片", "只看味道", "只想吃好吃")):
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "preference_update"
        confidence = max(confidence, 0.84)
        operations.append(_operation("remove_preference", "priorityAspects", "photo", "photo", "不再把拍照作为优先项"))
        operations.append(_operation("add_preference", "priorityAspects", "taste", None, "更看重味道稳定"))
        operations.append(_operation("replace_value", "photoNeed", "none", base_intent.get("photoNeed"), "拍照需求降低"))
        explanation = "你把重点从出片转到味道，系统会降低拍照权重、提高口味稳定性。"
    elif any(k in text for k in ("更想拍照", "想拍照", "出片", "环境好拍")):
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "preference_update"
        confidence = max(confidence, 0.78)
        operations.append(_operation("add_preference", "priorityAspects", "photo", None, "新增拍照出片偏好"))
        operations.append(_operation("replace_value", "photoNeed", "important", base_intent.get("photoNeed"), "拍照需求提高"))
        explanation = "你提高了拍照出片需求，系统会重新评估环境和出片价值。"

    budget_context = any(k in text for k in ("预算", "人均", "贵", "便宜", "价格", "钱", "消费", "不超过", "最多", "控制在", "别超过"))
    if budget_context:
        _append_unique(change_types, "ADD_CONSTRAINT" if budget is not None else "CHANGE_PREFERENCE")
        replan_type = "what_if" if hypothetical else "constraint_update"
        confidence = max(confidence, 0.84)
        budget_is_upper_bound = budget is not None and _has_budget_upper_bound_language(text)
        budget_op = "replace_or_add_constraint" if budget_is_upper_bound else "replace_value"
        operations.append(_operation(budget_op, "budgetMax", budget, base_intent.get("budgetMax"), "预算发生变化"))
        if budget_is_upper_bound:
            operations.append(_operation("replace_value", "budgetIntent", "strict_limit", base_intent.get("budgetIntent"), "预算上限收紧"))
            operations.append(_operation("replace_value", "priceSensitivity", "high", base_intent.get("priceSensitivity"), "预算上限收紧"))
            operations.append(_operation("replace_value", "budgetFlexibility", "low", base_intent.get("budgetFlexibility"), "预算上限收紧"))
        if budget is None:
            explanation = "你放宽了预算限制，系统会重新纳入价格更高但体验可能更好的候选。"
        elif budget_is_upper_bound:
            explanation = f"预算上限收紧到 {budget} 元以内，系统会优先选择更符合预算的店。"
        elif base_intent.get("budgetMax") is not None and budget < base_intent.get("budgetMax"):
            explanation = f"预算降到 {budget} 后，超预算候选会被降权。"
        else:
            explanation = f"预算提高到 {budget} 后，系统会重新评估更高预算内的选择。"

    wait_relax = any(k in text for k in ("多等", "等久一点", "可以等", "能等", "愿意等")) and not any(k in text for k in ("排队要", "到了", "发现"))
    if wait_relax:
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "what_if"
        confidence = max(confidence, 0.82)
        value = duration
        operations.append(_operation("increase_tolerance", "waitToleranceMinutes", value, base_intent.get("waitToleranceMinutes"), "放宽等待容忍"))
        explanation = "你放宽了等待容忍，系统会重新评估原首选和需要等待的候选。"

    no_queue_update = any(k in text for k in ("不想排", "不排队", "不等了", "不想等", "别排队", "别等", "不排")) and not wait_relax
    explicit_wait_limit = any(k in text for k in ("最多等", "超过", "等待上限", "最多排", "最多"))
    if no_queue_update or explicit_wait_limit:
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "constraint_update" if replan_type == "unknown" else replan_type
        confidence = max(confidence, 0.84)
        tolerance = duration if explicit_wait_limit and duration is not None else min(int(base_intent.get("waitToleranceMinutes") or 15), 15)
        operations.append(_operation("add_constraint", "avoidRisks", "long_queue", None, "用户明确不想排队"))
        operations.append(_operation("replace_value", "waitToleranceMinutes", tolerance, base_intent.get("waitToleranceMinutes"), "等待上限收紧"))
        operations.append(_operation("replace_value", "needsPlanB", True, base_intent.get("needsPlanB"), "等待上限收紧后需要备选"))
        explanation = f"等待上限收紧到 {tolerance} 分钟，超过就应切换备选。"

    wait_problem = any(k in text for k in ("排队", "要排", "等位", "要等", "排很久", "等太久")) and not wait_relax
    if wait_problem:
        _append_unique(change_types, "CHANGE_SITUATION")
        replan_type = "live_replan"
        confidence = max(confidence, 0.9)
        target = _resolve_target({"targetType": "current_primary"}, change_input, base_result, current_restaurant_id)
        operations.append(
            _operation(
                "exclude_restaurant" if duration and duration >= 45 else "penalize_restaurant",
                "restaurantAvailability",
                {"observedWaitMinutes": duration, "restaurantId": target.get("restaurantId")},
                None,
                "当前首选店现场等待过长",
            )
        )
        explanation = f"当前首选店现场等待约 {duration or '较久'} 分钟，建议切换备选路线。"

    unavailable = any(k in text for k in ("满了", "没位置", "不开", "关门", "卖完", "不行"))
    if unavailable:
        _append_unique(change_types, "CHANGE_SITUATION")
        replan_type = "availability_issue"
        confidence = max(confidence, 0.86)
        target = _resolve_target({}, change_input, base_result, current_restaurant_id)
        op = "mark_unavailable" if "卖完" not in text else "penalize_restaurant"
        value = {"restaurantId": target.get("restaurantId"), "restaurantName": target.get("restaurantName")}
        if "卖完" in text:
            value["soldOutSignatureDish"] = True
        operations.append(
            _operation(
                op,
                "restaurantAvailability",
                value,
                None,
                "该候选出现现场不可用风险",
            )
        )
        if target.get("targetType") == "plan_b":
            explanation = "Plan B 也不可用，系统会继续寻找下一备选。"
        else:
            explanation = "当前候选出现现场不可用风险，建议切换到更稳选择。"

    if any(k in text for k in ("下雨", "不想走远", "附近优先", "赶时间", "快点吃上", "不想跑远")):
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "constraint_update"
        confidence = max(confidence, 0.8)
        operations.append(_operation("replace_value", "distanceConcerned", True, base_intent.get("distanceConcerned"), "距离和省时优先"))
        operations.append(_operation("decrease_tolerance", "distanceToleranceMinutes", 15, base_intent.get("distanceToleranceMinutes"), "不想走远"))
        operations.append(_operation("add_preference", "priorityAspects", "time_saving", None, "更想尽快吃上"))
        explanation = "你更在意距离和省时，系统会重新评估远距离或等待较久的候选。"

    base_party_size = int(base_intent.get("partySize") or 2)
    added_people = _parse_added_person_count(text)
    removed_people = _parse_removed_person_count(text)
    spicy_preference = _detect_spicy_preference(text)
    if added_people:
        new_party = min(20, base_party_size + added_people)
        _append_unique(change_types, "ADD_PERSON")
        replan_type = "group_change"
        confidence = max(confidence, 0.84)
        operations.append(_operation("replace_value", "partySize", new_party, base_intent.get("partySize"), "新增同行人"))
        if spicy_preference:
            groups = _append_group_preference(
                base_intent,
                added_people,
                {"tastePreference": "spicy", "priorityAspects": ["taste"]},
                {},
            )
            operations.append(_operation("replace_value", "groupPreferences", groups, base_intent.get("groupPreferences"), "新增同行人的吃辣偏好"))
        explanation = f"新增 {added_people} 位同行者，用餐人数调整为 {new_party} 人，系统会重新评估多人约束和偏好。"
    elif removed_people:
        new_party = max(1, base_party_size - removed_people)
        _append_unique(change_types, "REMOVE_PERSON")
        replan_type = "group_change"
        confidence = max(confidence, 0.78)
        operations.append(_operation("replace_value", "partySize", new_party, base_intent.get("partySize"), "减少同行人"))
        explanation = f"同行人数减少 {removed_people} 位，用餐人数调整为 {new_party} 人。"
    else:
        new_party = _parse_party_delta(text, base_party_size)
    has_party_operation = any(op.get("field") == "partySize" for op in operations)
    if new_party is not None and not has_party_operation:
        _append_unique(change_types, "ADD_PERSON" if new_party > base_party_size else "REMOVE_PERSON" if new_party < base_party_size else "CHANGE_PREFERENCE")
        replan_type = "group_change"
        confidence = max(confidence, 0.78)
        operations.append(_operation("replace_value", "partySize", new_party, base_intent.get("partySize"), "人数发生变化"))
        explanation = f"用餐人数调整为 {new_party} 人，系统会重新评估等位、环境和多人折中。"

    if spicy_preference:
        _append_unique(change_types, "ADD_CONSTRAINT")
        _append_unique(change_types, "CHANGE_PREFERENCE")
        replan_type = "group_change" if added_people else "preference_update"
        confidence = max(confidence, 0.82)
        operations.append(_operation("replace_value", "tastePreference", "spicy", base_intent.get("tastePreference"), "新增吃辣口味偏好"))
        operations.append(_operation("replace_value", "spicyPreference", "spicy", base_intent.get("spicyPreference"), "新增吃辣口味偏好"))
        operations.append(_operation("replace_value", "spicyTolerance", "hot", base_intent.get("spicyTolerance"), "新增吃辣口味偏好"))
        operations.append(_operation("add_preference", "priorityAspects", "taste", None, "吃辣偏好仍按口味维度处理"))
        if not added_people:
            explanation = "你新增了吃辣口味偏好，系统会按口味偏好重新判断，但不会把它当成不吃辣约束。"

    if not operations:
        delta = _default_delta(change_input)
    else:
        delta = {
            **_default_delta(change_input),
            "replanType": replan_type,
            "confidence": confidence,
            "operations": operations,
            "affectedTarget": target,
            "explanation": explanation,
            "changeTypes": change_types,
        }

    _populate_compat_fields(delta)
    return delta


def _detect_scene_change(text: str) -> Optional[str]:
    compact = (text or "").replace(" ", "")
    scene_patterns = [
        ("date", ("改成约会场景", "变成约会", "这次是约会", "按约会来选", "约会场景")),
        ("business", ("改成商务请客", "变成商务请客", "商务请客", "按商务来选", "商务场景")),
        ("family", ("带父母吃", "带爸妈吃", "带家人吃", "家庭聚餐", "家人聚餐")),
        ("friends", ("变成朋友聚餐", "朋友聚餐", "朋友聚会", "多人聚餐", "同事聚餐")),
        ("solo", ("变成一人食", "改成一人食", "一个人吃", "我一个人", "自己吃")),
        ("casual", ("改成日常", "随便吃点", "简单吃点", "日常吃饭")),
    ]
    for scene, patterns in scene_patterns:
        if any(pattern in compact for pattern in patterns):
            return scene
    return None


def identify_replan_event(change_input: str) -> dict:
    """Backward-compatible event classifier built from fallback delta."""
    delta = _fallback_replan_delta(change_input, {}, None)
    return _event_from_delta(delta, change_input)


def classify_replan_type(change_input: str) -> str:
    return identify_replan_event(change_input).get("eventType", "unknown")


def _event_from_delta(delta: dict, change_input: str) -> dict:
    replan_type = delta.get("replanType", "unknown")
    sub_type = "other"
    observed_wait = None
    for op in delta.get("operations", []) or []:
        value = op.get("value")
        if isinstance(value, dict) and value.get("observedWaitMinutes") is not None:
            observed_wait = value.get("observedWaitMinutes")
        if op.get("field") == "restaurantAvailability":
            if observed_wait is not None:
                sub_type = "wait_too_long"
            elif delta.get("affectedTarget", {}).get("targetType") == "plan_b":
                sub_type = "plan_b_failed"
            else:
                sub_type = "availability_failed"
        elif op.get("field") == "budgetMax":
            sub_type = "budget_change"
        elif op.get("field") == "dietConstraints":
            sub_type = "diet_change"
        elif op.get("field") == "priorityAspects":
            sub_type = "taste_focus" if op.get("value") == "taste" else "photo_change"
        elif op.get("field") == "distanceToleranceMinutes":
            sub_type = "distance_change"
        elif op.get("field") == "partySize":
            sub_type = "party_size_change"
        elif op.get("field") == "waitToleranceMinutes":
            sub_type = "wait_relaxed"
    event = {
        "eventType": replan_type,
        "eventSubType": sub_type,
        "confidence": delta.get("confidence", 0),
        "rawInput": change_input or "",
        "normalizedMeaning": delta.get("explanation", ""),
        "isHypothetical": replan_type == "what_if",
    }
    if observed_wait is not None:
        event["observedWaitMinutes"] = observed_wait
    return event


def identify_affected_target(change_input: str, base_result: Optional[dict],
                             current_restaurant_id: Optional[str], event: dict) -> dict:
    preferred = "current_primary" if event.get("eventType") in {"live_replan", "availability_issue"} else "user_preferences"
    if event.get("eventSubType") == "plan_b_failed":
        preferred = "plan_b"
    return _resolve_target({"targetType": preferred}, change_input, base_result, current_restaurant_id)


def parse_intent_delta(change_input: str, base_intent: dict, event: Optional[dict] = None) -> dict:
    """Backward-compatible rule fallback parser."""
    return _fallback_replan_delta(change_input, base_intent or {}, None)


def _append_unique(items: list, value: Any) -> None:
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            _append_unique(items, item)
        return
    if value not in items:
        items.append(value)


def _remove_value(items: list, value: Any) -> None:
    if value is None:
        return
    values = set(value if isinstance(value, list) else [value])
    normalized = {str(v).lower() for v in values}
    items[:] = [item for item in items if item not in values and str(item).lower() not in normalized and not _related_constraint(item, values)]


def _related_constraint(item: Any, values: set) -> bool:
    text = str(item)
    if "no_spicy" in values:
        return "不吃辣" in text or "怕辣" in text or "no_spicy" in text
    return False


def _coerce_value(field: str, value: Any, warnings: list[str]) -> Any:
    if field == "budgetMax":
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return int(value)
        if isinstance(value, str):
            parsed = _parse_budget(value)
            if parsed is not None:
                return parsed
        warnings.append(f"budgetMax 无法解析为数字，已设为 None: {value}")
        return None
    if field in {"waitToleranceMinutes", "distanceToleranceMinutes"}:
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return max(0, int(value))
        if isinstance(value, str):
            parsed = parse_duration_minutes(value) or _parse_budget(value)
            if parsed is not None:
                return parsed
        warnings.append(f"{field} 无法解析为分钟数，已保留原值")
        raise ValueError(f"invalid {field}")
    if field == "partySize":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return max(1, min(20, int(value)))
        if isinstance(value, str):
            n = _cn_int(value) or _parse_budget(value)
            if n:
                return max(1, min(20, int(n)))
        warnings.append(f"partySize 无法解析，已保留原值: {value}")
        raise ValueError("invalid partySize")
    if field in {"distanceConcerned", "wantsLocal"}:
        return bool(value)
    return value


def _apply_operations_with_report(base_intent: dict, operations: list[dict]) -> tuple[dict, list[dict], list[str]]:
    merged = copy.deepcopy(base_intent or {})
    warnings: list[str] = []
    applied: list[dict] = []

    for field in LIST_FIELDS:
        if not isinstance(merged.get(field), list):
            merged[field] = []

    for op in operations or []:
        try:
            action = op.get("op")
            field = op.get("field")
            value = op.get("value")
            if field == "restaurantAvailability":
                applied.append(op)
                continue
            if field in LIST_FIELDS:
                target_list = merged.setdefault(field, [])
                if action in {"add_constraint", "add_preference"}:
                    values = normalize_cuisine_preferences(value) if field == "cuisinePreference" else (value if isinstance(value, list) else [value])
                    for item in values:
                        _append_unique(target_list, item)
                elif action in {"remove_constraint", "relax_constraint", "remove_preference"}:
                    _remove_value(target_list, value)
                elif action in {"replace_value", "replace_or_add_constraint"}:
                    if field == "cuisinePreference":
                        merged[field] = normalize_cuisine_preferences(value)
                    else:
                        merged[field] = value if isinstance(value, list) else ([] if value is None else [value])
                else:
                    warnings.append(f"{action} 不适用于数组字段 {field}")
                    continue
            elif field in VALUE_FIELDS:
                if action in {"replace_value", "replace_or_add_constraint"}:
                    merged[field] = _coerce_value(field, value, warnings)
                elif action == "increase_tolerance" and field in {"waitToleranceMinutes", "distanceToleranceMinutes"}:
                    base_value = merged.get(field)
                    if isinstance(value, (int, float)):
                        merged[field] = max(int(base_value or 0), int(value))
                    elif value is None:
                        merged[field] = int(base_value or 15) + 20
                    else:
                        parsed = parse_duration_minutes(str(value))
                        merged[field] = max(int(base_value or 0), parsed or int(base_value or 15) + 20)
                elif action == "decrease_tolerance" and field in {"waitToleranceMinutes", "distanceToleranceMinutes"}:
                    parsed = value if isinstance(value, (int, float)) else parse_duration_minutes(str(value))
                    merged[field] = int(parsed if parsed is not None else max(5, int(merged.get(field) or 20) - 10))
                else:
                    warnings.append(f"{action} 不适用于值字段 {field}")
                    continue
            else:
                warnings.append(f"未知字段 {field}，已忽略")
                continue
            applied.append(op)
        except Exception as exc:
            warnings.append(f"operation 应用失败: {op.get('op')} {op.get('field')} ({exc})")

    if "no_spicy" not in merged.get("dietConstraints", []):
        _remove_value(merged.setdefault("conflictPoints", []), "no_spicy")

    if "photo" not in merged.get("priorityAspects", []) and merged.get("photoNeed") in {"important", "must"}:
        merged["photoNeed"] = "nice_to_have"

    # Budget consistency: if budgetMax was set to a concrete value but budgetIntent
    # is still "flexible"/"no_limit"/"unknown", validate_meal_intent will clear
    # budgetMax. Proactively fix this here.
    if merged.get("budgetMax") is not None and merged.get("budgetIntent") in {"flexible", "no_limit", "unknown"}:
        if merged.get("budgetMin") is not None:
            merged["budgetIntent"] = "range"
            merged["budgetRange"] = {"min": merged["budgetMin"], "max": merged["budgetMax"]}
        else:
            merged["budgetIntent"] = "strict_limit"
            merged["budgetRange"] = {"min": None, "max": merged["budgetMax"]}
        merged["priceSensitivity"] = "high"
        merged["budgetFlexibility"] = "low"

    # Budget relaxation consistency: if budgetMax was cleared (user relaxed budget),
    # budgetIntent and related fields should reflect the relaxed state.
    if merged.get("budgetMax") is None and merged.get("budgetIntent") in {"strict_limit", "range"}:
        if merged.get("budgetMin") is not None:
            merged["budgetIntent"] = "lower_bound"
            merged["budgetRange"] = {"min": merged["budgetMin"], "max": None}
            merged["priceSensitivity"] = "medium"
            merged["budgetFlexibility"] = "medium"
        else:
            merged["budgetIntent"] = "flexible"
            merged["budgetRange"] = {"min": None, "max": None}
            merged["priceSensitivity"] = "low"
            merged["budgetFlexibility"] = "high"

    return merged, applied, warnings


def apply_operations_to_intent(base_intent: dict, operations: list[dict]) -> dict:
    merged, _, _ = _apply_operations_with_report(base_intent, operations)
    return merged


def merge_intent_delta(base_intent: dict, intent_delta: dict) -> dict:
    return apply_operations_to_intent(base_intent or {}, intent_delta.get("operations", []))


def _populate_compat_fields(delta: dict) -> None:
    changed: dict[str, Any] = {}
    added_constraints: list[str] = []
    relaxed_constraints: list[str] = []
    diet_changes: list[str] = []
    preference_changes: list[str] = []
    added_risks: list[str] = []
    removed_risks: list[str] = []

    for op in delta.get("operations", []) or []:
        field = op.get("field")
        value = op.get("value")
        action = op.get("op")
        if action in {"replace_value", "replace_or_add_constraint"}:
            changed[field] = value
        if action in {"add_constraint", "add_preference"}:
            added_constraints.append(str(value))
        if action in {"remove_constraint", "relax_constraint", "remove_preference"}:
            relaxed_constraints.append(str(value))
        if field == "dietConstraints":
            diet_changes.append(str(value))
        if field == "priorityAspects":
            preference_changes.append(str(value))
        if field == "avoidRisks" and action == "add_constraint":
            added_risks.append(str(value))
        if field == "avoidRisks" and action in {"remove_constraint", "relax_constraint"}:
            removed_risks.append(str(value))

    delta["changedFields"] = changed
    delta["addedConstraints"] = added_constraints
    delta["relaxedConstraints"] = relaxed_constraints
    delta["addedRisks"] = added_risks
    delta["removedRisks"] = removed_risks
    delta["dietChanges"] = diet_changes
    delta["preferenceChanges"] = preference_changes


def _explain_operations(operations: list[dict]) -> str:
    if not operations:
        return "暂未识别到明确变化，先保留原决策。"
    reasons = [op.get("reason") for op in operations if op.get("reason")]
    return "；".join(reasons[:3]) if reasons else "已识别到新的饭局约束或偏好，正在重新判断。"


def build_temporary_adjustments(event: dict, target: dict, intent_delta: dict,
                                before_result: Optional[dict]) -> dict:
    adjustments = {
        "excludeRestaurantIds": [],
        "penalizeRestaurantIds": [],
        "boostConditions": [],
        "extraHardConstraints": [],
        "currentPick": {},
        "notes": [],
    }
    target = target or {}
    operations = intent_delta.get("operations", []) if intent_delta else []
    wait_limit = ((before_result or {}).get("waitWorthAdvice") or {}).get("maxSuggestedWaitMinutes")

    for op in operations:
        field = op.get("field")
        value = op.get("value")
        action = op.get("op")
        if field == "restaurantAvailability":
            rid = None
            if isinstance(value, dict):
                rid = value.get("restaurantId")
            rid = rid or target.get("restaurantId")
            if not rid:
                adjustments["notes"].append("未能定位具体餐厅，暂不做餐厅级排除。")
                continue
            observed = value.get("observedWaitMinutes") if isinstance(value, dict) else None
            current_pick = adjustments.setdefault("currentPick", {})
            is_current_pick = target.get("targetType") in {"current_primary", "current_pick"} or (
                rid and rid == (target.get("restaurantId") or _pick_from_result(before_result).get("restaurantId"))
            )
            if is_current_pick:
                current_pick["restaurantId"] = rid
                current_pick["restaurantName"] = target.get("restaurantName") or _pick_from_result(before_result).get("restaurantName")
                if observed is not None:
                    current_pick["estimatedWaitMinutesOverride"] = observed
                    current_pick["queueRiskOverride"] = "high"
                if isinstance(value, dict) and value.get("soldOutSignatureDish"):
                    current_pick["soldOutSignatureDish"] = True
                if action == "mark_unavailable":
                    current_pick["unavailable"] = True
            hard = action in {"exclude_restaurant", "mark_unavailable"} or (
                observed is not None and wait_limit is not None and observed > wait_limit
            )
            if hard:
                if rid not in adjustments["excludeRestaurantIds"]:
                    adjustments["excludeRestaurantIds"].append(rid)
            else:
                adjustments["penalizeRestaurantIds"].append(
                    {
                        "restaurantId": rid,
                        "reason": op.get("reason") or "现场条件变差",
                        "penaltyStrength": "high",
                    }
                )
            name = target.get("restaurantName") or "该餐厅"
            if observed is not None:
                adjustments["notes"].append(f"{name}现场等待约 {observed} 分钟，超过建议等待上限时应切换备选。")
            elif target.get("targetType") == "plan_b":
                adjustments["notes"].append(f"Plan B「{name}」也不可用，继续寻找下一备选。")
            else:
                adjustments["notes"].append(f"「{name}」出现现场不可用风险，先切换到更稳选择。")
        elif field == "budgetMax" and action in {"replace_value", "replace_or_add_constraint"}:
            adjustments["extraHardConstraints"].append({"type": "budgetMax", "value": value})
            if value is None:
                adjustments["notes"].append("预算限制已放宽，重新纳入更高价格候选。")
            else:
                adjustments["notes"].append(f"预算按 {value} 元重新判断，超预算候选会自然降权。")
        elif field == "distanceConcerned" and value is True:
            adjustments["extraHardConstraints"].append({"type": "distanceConcerned", "value": True})
            adjustments["notes"].append("距离和省时优先，远距离候选会被重新评估。")

    if not operations and event.get("eventType") == "availability_issue" and target.get("restaurantId"):
        rid = target["restaurantId"]
        if rid not in adjustments["excludeRestaurantIds"]:
            adjustments["excludeRestaurantIds"].append(rid)
        name = target.get("restaurantName") or "该候选"
        adjustments["notes"].append(f"「{name}」出现现场不可用风险，先切换到更稳选择。")

    return adjustments


def parse_replan_event(change_input: str, base_decision: Optional[dict], event: dict,
                       target: dict, intent_delta: dict, temporary_adjustments: dict) -> dict:
    """Supervisor-facing event summary for replan execution.

    This does not replace the legacy ``event`` field. It gives the replan
    supervisor a stable view of whether the change is about the current pick,
    the meal intent, or all candidates.
    """
    adjustments = temporary_adjustments or {}
    current_pick = adjustments.get("currentPick") or {}
    operations = intent_delta.get("operations", []) if intent_delta else []
    event_type = event.get("eventType", "unknown")
    supervisor_type = event_type
    supervisor_target = (target or {}).get("targetType") or "meal_intent"

    if current_pick.get("estimatedWaitMinutesOverride") is not None or current_pick.get("unavailable") or current_pick.get("soldOutSignatureDish"):
        supervisor_type = "current_restaurant_status"
        supervisor_target = "current_pick"
    elif any(op.get("field") == "scene" for op in operations):
        supervisor_type = "scene_update"
        supervisor_target = "meal_intent"
    elif any(op.get("field") in {"budgetMax", "budgetIntent", "priceSensitivity", "waitToleranceMinutes"} for op in operations):
        supervisor_type = "constraint_update"
        supervisor_target = "meal_intent"
    elif any(op.get("field") in {"dietConstraints", "partySize"} for op in operations):
        supervisor_type = "party_change"
        supervisor_target = "meal_intent"
    elif any(op.get("field") in {"priorityAspects", "photoNeed", "toleratedWeaknesses"} for op in operations):
        supervisor_type = "preference_update"
        supervisor_target = "meal_intent"

    warnings = []
    if (intent_delta or {}).get("fallbackUsed"):
        warnings.append((intent_delta or {}).get("fallbackReason") or "未识别结构化变化，已回退处理。")
    elif event_type == "unknown" and not operations:
        warnings.append("暂未识别到明确变化，已保留原决策。")

    return {
        "eventType": supervisor_type,
        "legacyEventType": event_type,
        "target": supervisor_target,
        "operations": operations,
        "temporaryAdjustments": adjustments,
        "semanticWarnings": warnings,
    }


def _pick_restaurant_for_review(result: Optional[dict], restaurants: Optional[list[dict]]) -> Optional[dict]:
    pick = _pick_from_result(result)
    return _find_restaurant_for_pick(pick, result, restaurants)


def review_decision_consistency(decision: dict, meal_intent: dict, constraint_profile: Optional[dict],
                                temporary_adjustments: Optional[dict], restaurants: Optional[list[dict]] = None) -> dict:
    """Check the replan output before returning it and suggest one repair pass."""
    meal_intent = copy.deepcopy(meal_intent or {})
    if constraint_profile:
        meal_intent["constraintProfile"] = constraint_profile

    restaurant = _pick_restaurant_for_review(decision, restaurants)
    violations: list[dict] = []
    repair_actions: list[dict] = []
    feasibility = {"status": "unknown", "hardViolations": [], "softWarnings": []}

    if not restaurant:
        violations.append({"type": "missing_pick", "message": "未能定位最终首选，无法完成复核。"})
    else:
        feasibility = evaluate_candidate_feasibility(restaurant, meal_intent, temporary_adjustments)
        if feasibility.get("status") == "infeasible":
            violations.extend(feasibility.get("hardViolations", []) or [])

        rid = restaurant.get("id") or restaurant.get("restaurantId")
        current_pick = (temporary_adjustments or {}).get("currentPick") or {}
        if rid and current_pick.get("restaurantId") == rid:
            observed = current_pick.get("estimatedWaitMinutesOverride")
            tolerance = meal_intent.get("waitToleranceMinutes")
            if current_pick.get("unavailable"):
                violations.append({"type": "restaurant_unavailable", "message": "当前首选已被标记不可用。"})
            if observed is not None and tolerance is not None and observed > tolerance:
                violations.append({
                    "type": "wait_limit",
                    "message": f"当前首选现场等待约 {observed} 分钟，超过本次等待上限 {tolerance} 分钟。",
                })

    seen_types = {v.get("type") for v in violations}
    if violations and restaurant:
        rid = restaurant.get("id") or restaurant.get("restaurantId")
        if rid:
            repair_actions.append({
                "action": "exclude_restaurant_once",
                "restaurantId": rid,
                "reason": "首选在复核中违反当前硬约束或现场变化。",
            })

    plan_b_restaurant = ((decision or {}).get("planB") or {}).get("restaurant") or {}
    if plan_b_restaurant:
        plan_b_full = _find_restaurant_for_pick(plan_b_restaurant, decision, restaurants) or plan_b_restaurant
        plan_b_feasibility = evaluate_candidate_feasibility(plan_b_full, meal_intent, temporary_adjustments)
        if plan_b_feasibility.get("status") == "infeasible":
            violations.append({
                "type": "plan_b_infeasible",
                "message": "Plan B 仍然违反硬约束，需要继续寻找下一备选。",
            })

    passed = not violations
    return {
        "passed": passed,
        "status": feasibility.get("status", "unknown"),
        "violations": list({str(v): v for v in violations}.values()),
        "repairActions": repair_actions if seen_types or violations else [],
    }


def _repair_decision_once(after_result: dict, meal_intent: dict, restaurants: list[dict], decision_style: str,
                          temporary_adjustments: dict, review: dict) -> tuple[dict, dict, dict]:
    """Run one bounded repair pass by excluding the invalid pick for this replan."""
    if review.get("passed"):
        return after_result, temporary_adjustments, review

    repair_adjustments = copy.deepcopy(temporary_adjustments or {})
    excluded = repair_adjustments.setdefault("excludeRestaurantIds", [])
    notes = repair_adjustments.setdefault("notes", [])
    for action in review.get("repairActions", []) or []:
        if action.get("action") == "exclude_restaurant_once" and action.get("restaurantId"):
            if action["restaurantId"] not in excluded:
                excluded.append(action["restaurantId"])
            notes.append(action.get("reason") or "复核发现首选已失效，自动切换一次备选。")

    repaired = decide_from_meal_intent(meal_intent, restaurants, decision_style, repair_adjustments)
    repaired_review = review_decision_consistency(
        repaired,
        meal_intent,
        meal_intent.get("constraintProfile"),
        repair_adjustments,
        restaurants,
    )
    repaired_review["repairAttempted"] = True
    repaired_review["initialViolations"] = review.get("violations", [])
    return repaired, repair_adjustments, repaired_review


def decide_from_meal_intent(
    meal_intent: dict,
    restaurants: list[dict],
    decision_style: str = "balanced",
    temporary_adjustments: Optional[dict] = None,
) -> dict:
    validated_style = validate_decision_style(decision_style)
    if validated_style == "balanced" and meal_intent.get("inferredDecisionStyle"):
        validated_style = meal_intent["inferredDecisionStyle"]

    meal_intent["constraintProfile"] = build_constraint_profile(meal_intent)
    shop_signals = [extract_shop_signals(r) for r in restaurants]
    weight_profile = build_weight_profile(meal_intent, decision_style=validated_style)
    rank_result = rank_restaurants(
        restaurants,
        meal_intent,
        weight_profile,
        precomputed_signals=shop_signals,
        temporary_adjustments=temporary_adjustments,
    )

    top_restaurant = rank_result["decisionRanking"][0]["restaurant"] if rank_result["decisionRanking"] else None
    if top_restaurant:
        dish_advice = generate_dish_advice(top_restaurant, meal_intent)
        top_sr = _score_for(top_restaurant.get("id"), rank_result.get("allScored", []))
        top_recommendation = generate_restaurant_explanation(top_restaurant, meal_intent, score_result=top_sr)
    else:
        dish_advice = {
            "restaurantId": "",
            "restaurantName": "",
            "recommendedDishes": [],
            "riskyDishes": [],
            "dietWarnings": [],
            "budgetCombo": None,
            "recommendedPackage": None,
            "orderingStrategy": "",
        }
        top_recommendation = {
            "restaurantId": "",
            "restaurantName": "",
            "recommendationReasons": [],
            "riskWarnings": [],
            "recentTrendSummary": "",
            "dishAdviceSummary": "",
            "intentMatchScore": 0,
            "oneLiner": "暂无可用推荐",
        }

    candidates = [
        sr["restaurant"]
        for sr in rank_result.get("candidateScored", rank_result.get("allScored", []))
        if top_restaurant and sr.get("restaurant", {}).get("id") != top_restaurant.get("id")
    ]
    plan_b = (
        generate_plan_b(
            top_restaurant,
            candidates,
            meal_intent,
            all_scored=rank_result.get("candidateScored", rank_result.get("allScored", [])),
        )
        if top_restaurant and meal_intent.get("needsPlanB", True)
        else None
    )
    why_ranking_changed = generate_why_ranking_changed(rank_result["downgradedHighScoreShops"], meal_intent, top_recommendation)
    explanation = generate_decision_explanation(meal_intent, rank_result["downgradedHighScoreShops"], top_recommendation, plan_b)
    review_input = {
        "decisionRanking": rank_result["decisionRanking"],
        "downgradedHighScoreShops": rank_result["downgradedHighScoreShops"],
        "planB": plan_b,
    }
    decision_review = review_decision(review_input, meal_intent)
    final_decision = generate_final_decision(
        top_recommendation,
        meal_intent,
        weight_profile,
        rank_result["decisionRanking"],
        dish_advice,
        plan_b,
        decision_review,
    )
    wait_worth_advice = generate_wait_worth_advice(top_recommendation, meal_intent, plan_b, rank_result["decisionRanking"])
    evidence_cards = generate_evidence_cards(
        top_recommendation,
        meal_intent,
        rank_result["decisionRanking"],
        dish_advice,
        plan_b,
        decision_review,
        wait_worth_advice,
    )
    group_compromise = generate_group_compromise(meal_intent, top_recommendation, rank_result["decisionRanking"], dish_advice)
    decision_route = generate_decision_route(final_decision, top_recommendation, plan_b, rank_result["decisionRanking"], meal_intent, wait_worth_advice)
    group_fairness_ledger = generate_group_fairness_ledger(meal_intent, top_recommendation, rank_result["decisionRanking"], group_compromise)
    action_timeline = generate_action_timeline(top_recommendation, meal_intent, wait_worth_advice, plan_b, decision_route, rank_result["decisionRanking"])
    counterfactual_explanations = generate_counterfactuals(meal_intent, restaurants, rank_result["decisionRanking"], precomputed_signals=shop_signals)
    constraint_satisfaction = build_constraint_satisfaction(meal_intent, top_restaurant, rank_result)
    final_decision_text = generate_final_decision_text(
        final_decision=final_decision,
        wait_worth_advice=wait_worth_advice,
        plan_b=plan_b,
        constraint_satisfaction=constraint_satisfaction,
    )

    return _clean_text(
        {
            "mealIntent": meal_intent,
            "weightProfile": weight_profile,
            "platformRanking": rank_result["platformRanking"],
            "decisionRanking": rank_result["decisionRanking"],
            "downgradedHighScoreShops": rank_result["downgradedHighScoreShops"],
            "topRecommendation": top_recommendation,
            "whyRankingChanged": why_ranking_changed,
            "dishAdvice": dish_advice,
            "planB": plan_b,
            "decisionReview": decision_review,
            "explanation": explanation,
            "llmExplanation": None,
            "llmUsed": False,
            "llmParsed": False,
            "aiMode": "rule",
            "llmUsedFor": [],
            "llmWarnings": [],
            "agentTrace": [],
            "downgradeSuggestions": [],
            "dataDisclaimer": DATA_DISCLAIMER,
            "timing": {"totalMs": 0, "intentParsingMs": 0, "rankingMs": 0},
            "counterfactualExplanations": counterfactual_explanations,
            "finalDecision": final_decision,
            "finalDecisionText": final_decision_text,
            "waitWorthAdvice": wait_worth_advice,
            "evidenceCards": evidence_cards,
            "decisionStyleApplied": build_decision_style_applied(validated_style),
            "groupCompromise": group_compromise,
            "decisionRoute": decision_route,
            "groupFairnessLedger": group_fairness_ledger,
            "actionTimeline": action_timeline,
            "constraintSatisfaction": constraint_satisfaction,
            "candidateSetScope": rank_result.get("candidateSetScope", {}),
        }
    )


def _score_for(rid: Optional[str], all_scored: list[dict]) -> Optional[dict]:
    for item in all_scored:
        if item.get("restaurant", {}).get("id") == rid:
            return item.get("scoreResult")
    return None


def _apply_temporary_adjustments(rank_result: dict, adjustments: dict) -> dict:
    excluded = set(adjustments.get("excludeRestaurantIds") or [])
    penalties = {p.get("restaurantId"): p for p in adjustments.get("penalizeRestaurantIds") or []}
    strength_value = {"medium": 0.8, "high": 1.8, "hard": 5.0}
    scored = []
    for item in rank_result.get("allScored", []):
        sr = copy.deepcopy(item)
        rid = sr["restaurant"].get("id")
        score_result = sr["scoreResult"]
        if rid in excluded:
            score_result["decisionScore"] = -1
            score_result.setdefault("penaltyReasons", []).append(
                {
                    "type": "temporary_exclude",
                    "description": "现场条件变化，暂不作为本轮推荐。",
                    "constraint_level": "hard",
                }
            )
            continue
        if rid in penalties:
            penalty = penalties[rid]
            amount = strength_value.get(penalty.get("penaltyStrength"), 1.0)
            score_result["decisionScore"] = max(0, score_result.get("decisionScore", 0) - amount)
            score_result.setdefault("penaltyReasons", []).append(
                {
                    "type": "temporary_penalty",
                    "description": penalty.get("reason", "现场条件变差"),
                    "constraint_level": "hard" if penalty.get("penaltyStrength") == "hard" else "soft",
                }
            )
        scored.append(sr)

    if not scored:
        scored = copy.deepcopy(rank_result.get("allScored", []))
    scored.sort(key=feasibility_rank_key, reverse=True)
    decision_ranking = [
        {
            "restaurant": sr["restaurant"],
            "rank": i + 1,
            "score": sr["scoreResult"]["decisionScore"],
            "scoreBreakdown": sr["scoreResult"].get("scoreBreakdown", {}),
            "boostReasons": sr["scoreResult"].get("boostReasons", []),
            "penaltyReasons": sr["scoreResult"].get("penaltyReasons", []),
            "constraintFeasibility": sr["scoreResult"].get("constraintFeasibility", {}),
        }
        for i, sr in enumerate(scored[:5])
    ]
    new_result = dict(rank_result)
    new_result["allScored"] = scored
    new_result["decisionRanking"] = decision_ranking
    return new_result


def _constraint_label_for_replan(ctype: Optional[str]) -> str:
    return {
        "cuisine_required": "指定菜系",
        "diet_no_spicy": "不吃辣",
        "vegetarian": "素食",
        "seafood_allergy": "海鲜过敏",
        "budget_strict": "预算上限",
        "no_queue": "不排队",
        "wait_limit": "等待上限",
        "distance_limit": "距离上限",
        "restaurant_unavailable": "餐厅不可用",
        "child_friendly_required": "带小孩友好",
    }.get(ctype or "", ctype or "新增约束")


def _constraint_types(profile: Optional[dict]) -> set[str]:
    return {
        str(item.get("type"))
        for item in (profile or {}).get("hardConstraints", []) or []
        if item.get("type")
    }


def _added_hard_constraints(
    base_meal_intent: Optional[dict],
    merged_meal_intent: Optional[dict],
    adjustments: Optional[dict],
) -> list[dict]:
    base_profile = (base_meal_intent or {}).get("constraintProfile") or build_constraint_profile(base_meal_intent or {})
    merged_profile = (merged_meal_intent or {}).get("constraintProfile") or build_constraint_profile(merged_meal_intent or {})
    base_types = _constraint_types(base_profile)
    added_types = _constraint_types(merged_profile) - base_types
    current_pick = (adjustments or {}).get("currentPick") or {}
    excluded_for_wait = current_pick.get("estimatedWaitMinutesOverride") is not None and not current_pick.get("unavailable")
    if ((adjustments or {}).get("excludeRestaurantIds") or (adjustments or {}).get("unavailableRestaurantIds")) and not excluded_for_wait:
        added_types.add("restaurant_unavailable")

    hard_by_type = {
        item.get("type"): item
        for item in (merged_profile or {}).get("hardConstraints", []) or []
        if item.get("type")
    }
    result = []
    for ctype in sorted(added_types):
        item = hard_by_type.get(ctype, {})
        result.append(
            {
                "type": ctype,
                "label": _constraint_label_for_replan(ctype),
                "value": item.get("value"),
                "reason": item.get("reason") or _constraint_added_reason(ctype),
            }
        )
    return result


def _constraint_added_reason(ctype: str) -> str:
    return {
        "cuisine_required": "用户明确指定菜系，需要优先在该菜系内重新判断。",
        "diet_no_spicy": "用户新增了不吃辣同行者，需要优先确认非辣选择。",
        "vegetarian": "用户新增了素食约束，需要确认可点菜品。",
        "seafood_allergy": "用户新增了海鲜过敏约束，需要规避高风险菜品。",
        "budget_strict": "用户新增了明确预算上限，需要守住人均价格。",
        "no_queue": "用户明确不想排队，需要控制现场等待风险。",
        "wait_limit": "用户给出了等待上限，需要控制现场等待时间。",
        "distance_limit": "用户新增了距离限制，需要优先选择更近的候选。",
        "restaurant_unavailable": "用户标记当前候选不可用，需要切换方案。",
        "child_friendly_required": "用户新增了小孩友好约束，需要规避高辣、高噪音风险。",
    }.get(ctype, "用户新增了硬约束，需要重新判断候选是否可选。")


def _find_restaurant_for_pick(pick: Optional[dict], result: Optional[dict], restaurants: Optional[list[dict]]) -> Optional[dict]:
    pick = pick or {}
    rid = pick.get("restaurantId") or pick.get("id")
    name = pick.get("restaurantName") or pick.get("name")
    for restaurant in restaurants or []:
        if rid and str(restaurant.get("id") or restaurant.get("restaurantId")) == str(rid):
            return restaurant
        if name and (restaurant.get("name") == name or restaurant.get("restaurantName") == name):
            return restaurant
    for key in ("decisionRanking", "platformRanking"):
        for item in (result or {}).get(key, []) or []:
            restaurant = item.get("restaurant") or {}
            if rid and str(restaurant.get("id") or restaurant.get("restaurantId")) == str(rid):
                return restaurant
            if name and (restaurant.get("name") == name or restaurant.get("restaurantName") == name):
                return restaurant
    top = (result or {}).get("topRecommendation") or {}
    if rid and str(top.get("restaurantId") or top.get("id")) == str(rid):
        return top
    if name and (top.get("restaurantName") == name or top.get("name") == name):
        return top
    return None


def _assessment_for_pick(
    pick: Optional[dict],
    result: Optional[dict],
    restaurants: Optional[list[dict]],
    meal_intent: Optional[dict],
    adjustments: Optional[dict],
) -> tuple[dict, dict, Optional[dict]]:
    restaurant = _find_restaurant_for_pick(pick, result, restaurants)
    name = (pick or {}).get("restaurantName") or (restaurant or {}).get("name") or (restaurant or {}).get("restaurantName") or ""
    if not restaurant:
        assessment = {"restaurantName": name, "status": "unknown", "reasons": ["未找到完整餐厅数据，只能保留原有判断。"]}
        return assessment, {"status": "unknown", "hardViolations": [], "softWarnings": []}, None

    feasibility = evaluate_candidate_feasibility(restaurant, meal_intent or {}, adjustments)
    assessment = {
        "restaurantName": name or restaurant.get("name") or restaurant.get("restaurantName") or "",
        "status": feasibility.get("status", "feasible"),
        "reasons": _assessment_reasons(feasibility),
    }
    return assessment, feasibility, restaurant


def _assessment_reasons(feasibility: dict) -> list[str]:
    reasons = []
    for violation in feasibility.get("hardViolations", []) or []:
        reasons.append(_reason_for_constraint_type(violation.get("type"), severe=True))
    for warning in feasibility.get("softWarnings", []) or []:
        reasons.append(_reason_for_constraint_type(warning.get("type"), severe=False))
    for note in feasibility.get("compatibilityNotes", []) or []:
        if isinstance(note, str) and note:
            reasons.append(note)
    return list(dict.fromkeys([r for r in reasons if r]))[:5]


def _reason_for_constraint_type(ctype: Optional[str], severe: bool = False) -> str:
    if ctype == "restaurant_unavailable":
        return "当前候选已被标记不可用，不能继续作为首选。"
    if ctype == "cuisine_required":
        return "菜系不符合用户明确要求，不能继续作为首选。"
    if ctype == "diet_no_spicy":
        return "非辣选择不足或辣味风险偏高，不适合明确不吃辣的同行者。"
    if ctype == "vegetarian":
        return "素食可选项不足，需要更稳妥的候选。"
    if ctype == "seafood_allergy":
        return "海鲜相关风险较高，不适合海鲜过敏约束。"
    if ctype == "budget_strict":
        return "人均价格超过本次预算上限。"
    if ctype in {"no_queue", "wait_limit"}:
        return "等待成本超过本次可接受范围。"
    if ctype == "distance_limit":
        return "距离超过本次可接受范围。"
    if ctype == "child_friendly_required":
        return "小孩友好度不足，可能存在高辣或高噪音风险。"
    return "存在需要确认的约束风险。" if severe else "存在轻微约束风险，需要点单或到店前确认。"


def _constraint_type_set(feasibility: Optional[dict]) -> set[str]:
    items = (feasibility or {}).get("hardViolations", []) + (feasibility or {}).get("softWarnings", [])
    return {str(item.get("type")) for item in items if item.get("type")}


def _current_pick_observed_wait(adjustments: Optional[dict]) -> Optional[int]:
    current_pick = (adjustments or {}).get("currentPick") or {}
    observed = current_pick.get("estimatedWaitMinutesOverride")
    if isinstance(observed, (int, float)) and not isinstance(observed, bool):
        return int(observed)
    return None


def _explain_original_pick_change(
    before_pick: dict,
    original_assessment: dict,
    original_feasibility: dict,
    added_constraints: list[dict],
    ranking_changed: bool,
    adjustments: Optional[dict] = None,
) -> str:
    name = before_pick.get("restaurantName") or original_assessment.get("restaurantName") or "原首选"
    issue_types = _constraint_type_set(original_feasibility)
    added_types = {item.get("type") for item in added_constraints}
    observed_wait = _current_pick_observed_wait(adjustments)
    if observed_wait is not None:
        return f"到店后发现「{name}」需要等待约 {observed_wait} 分钟，且本次已经收紧等待要求，因此原方案不再适合作为首选。"
    if "restaurant_unavailable" in issue_types or "restaurant_unavailable" in added_types:
        return f"「{name}」已被标记不可用，因此不能继续作为首选。"
    if "cuisine_required" in issue_types:
        return f"用户明确指定菜系后，「{name}」菜系不符合要求，因此不再作为首选。"
    if "diet_no_spicy" in issue_types:
        return f"新增不吃辣同行者后，「{name}」非辣选择不足或辣味风险偏高，因此被降权。"
    if "budget_strict" in issue_types:
        return f"新增预算上限后，「{name}」人均明显超出预算，因此被降权。"
    if "seafood_allergy" in issue_types:
        return f"新增海鲜过敏约束后，「{name}」海鲜相关风险较高，因此不再稳妥。"
    if "vegetarian" in issue_types:
        return f"新增素食约束后，「{name}」素食可选项不足，因此不再稳妥。"
    if issue_types & {"no_queue", "wait_limit"}:
        return f"新增等待约束后，「{name}」等待成本偏高，因此不再是最稳妥选择。"
    if "distance_limit" in issue_types:
        return f"新增距离限制后，「{name}」距离成本偏高，因此被降权。"
    if "child_friendly_required" in issue_types:
        return f"新增小孩友好约束后，「{name}」在辣度、噪音或环境上存在风险。"
    if not ranking_changed and added_constraints:
        labels = "、".join(item.get("label", "") for item in added_constraints if item.get("label"))
        return f"原首选仍可保留，因为它基本满足新增约束：{labels}。"
    if ranking_changed:
        return f"新增约束后，「{name}」不再是当前饭局下最稳妥的首选。"
    return "原首选仍基本符合这次补充信息，排序没有明显变化。"


def _explain_new_pick_wins(after_pick: dict, new_assessment: dict, added_constraints: list[dict]) -> str:
    name = after_pick.get("restaurantName") or new_assessment.get("restaurantName") or "新首选"
    status = new_assessment.get("status")
    labels = [item.get("label") for item in added_constraints if item.get("label")]
    if labels:
        kept = "、".join(labels[:3])
        if status == "feasible":
            return f"「{name}」更稳，是因为它优先守住了新增硬约束：{kept}。"
        return f"「{name}」相对更稳，能更好照顾：{kept}；但仍有细节需要确认。"
    if status == "feasible":
        return f"「{name}」在当前约束下更稳，能保持较低风险。"
    return f"「{name}」是当前候选里风险较低的选择，但仍建议到店前确认关键约束。"


def _explain_replan_tradeoff(
    before_pick: dict,
    after_pick: dict,
    before_restaurant: Optional[dict],
    after_restaurant: Optional[dict],
    added_constraints: list[dict],
) -> str:
    added_types = {item.get("type") for item in added_constraints}
    if "diet_no_spicy" in added_types:
        return "相比原首选，新方案可能牺牲一部分重口味或招牌特色，但更适合新增的不吃辣约束。"
    if "budget_strict" in added_types:
        return "新方案优先守住预算，可能牺牲部分环境、食材或服务上限。"
    if "restaurant_unavailable" in added_types:
        return "新方案牺牲了原首选的部分优势，换来当前可执行性。"
    if "seafood_allergy" in added_types or "vegetarian" in added_types:
        return "新方案优先保障饮食安全和可点范围，可能牺牲一部分口味特色。"
    if {"no_queue", "wait_limit"} & added_types:
        return "新方案优先降低等待成本，可能牺牲一点热门度或招牌体验。"
    if "distance_limit" in added_types:
        return "新方案优先降低路程成本，可能牺牲一点品质上限。"
    if before_restaurant and after_restaurant:
        taste_before = _safe_float(before_restaurant.get("tasteScore"))
        taste_after = _safe_float(after_restaurant.get("tasteScore"))
        env_before = _safe_float(before_restaurant.get("environmentScore"))
        env_after = _safe_float(after_restaurant.get("environmentScore"))
        if taste_after + 0.2 < taste_before:
            return "新方案更稳地满足新增约束，但可能牺牲一点味道上限。"
        if env_after + 0.2 < env_before:
            return "新方案更稳地满足新增约束，但环境体验可能不如原首选。"
    return "新方案优先满足新增约束，可能牺牲原首选的一部分优势。"


def _merge_replan_constraint_satisfaction(base: dict, summary: dict) -> dict:
    merged = copy.deepcopy(base or {})
    original = summary.get("originalPickAssessment") or {}
    new = summary.get("newPickAssessment") or {}
    if original:
        merged["originalPickAssessment"] = original
    if new:
        merged["newPickAssessment"] = new
    if original.get("status") in {"risky", "infeasible"} and new.get("status") == "feasible":
        merged["summary"] = "原首选在新增约束下风险升高，新首选更适合当前饭局。"
    return merged


def generate_replan_summary(
    before_result: dict,
    after_result: dict,
    intent_delta: dict,
    event: Optional[dict] = None,
    target: Optional[dict] = None,
    adjustments: Optional[dict] = None,
    base_meal_intent: Optional[dict] = None,
    merged_meal_intent: Optional[dict] = None,
    restaurants: Optional[list[dict]] = None,
) -> dict:
    event = event or _event_from_delta(intent_delta, intent_delta.get("rawInput", ""))
    before_pick = _pick_from_result(before_result)
    after_pick = _pick_from_result(after_result)
    ranking_changed = before_pick.get("restaurantId") != after_pick.get("restaurantId")
    added_constraints = _added_hard_constraints(base_meal_intent, merged_meal_intent, adjustments)
    original_assessment, original_feasibility, before_restaurant = _assessment_for_pick(
        before_pick, before_result, restaurants, merged_meal_intent, adjustments
    )
    new_assessment, _, after_restaurant = _assessment_for_pick(
        after_pick, after_result, restaurants, merged_meal_intent, adjustments
    )
    why_original_changed = _explain_original_pick_change(
        before_pick, original_assessment, original_feasibility, added_constraints, ranking_changed, adjustments
    )
    why_new_wins = _explain_new_pick_wins(after_pick, new_assessment, added_constraints)
    trade_off = _explain_replan_tradeoff(
        before_pick, after_pick, before_restaurant, after_restaurant, added_constraints
    )
    why_changed = []
    if intent_delta.get("explanation"):
        why_changed.append(intent_delta["explanation"])
    if any(op.get("field") == "scene" and op.get("op") == "replace_value" for op in intent_delta.get("operations", []) or []):
        why_changed.append("饭局场景已按用户补充重新调整，后续画像、权重和解释都会按新场景处理。")
    why_changed.extend((adjustments or {}).get("notes", []))
    scope_description = (after_result or {}).get("candidateSetScope", {}).get("scopeDescription", "")
    if scope_description:
        why_changed.append(scope_description)
    why_changed.extend([why_original_changed, why_new_wins, trade_off])
    if ranking_changed:
        why_changed.append(
            f"推荐已从「{before_pick.get('restaurantName') or '原首选'}」切换到「{after_pick.get('restaurantName') or '新选择'}」。"
        )

    action_advice = _action_advice(event, before_pick, after_pick, ranking_changed, target, intent_delta)
    return {
        "rankingChanged": ranking_changed,
        "changeType": event.get("eventSubType") or event.get("eventType") or intent_delta.get("replanType", "unknown"),
        "addedHardConstraints": added_constraints,
        "whyOriginalPickChanged": why_original_changed,
        "whyNewPickWins": why_new_wins,
        "tradeOff": trade_off,
        "beforePick": before_pick,
        "afterPick": after_pick,
        "whyChanged": list(dict.fromkeys([w for w in why_changed if w]))[:5],
        "actionAdvice": action_advice,
        "userFacingSummary": action_advice,
        "originalPickAssessment": original_assessment,
        "newPickAssessment": new_assessment,
    }


def _action_advice(event: dict, before_pick: dict, after_pick: dict, changed: bool,
                   target: Optional[dict], intent_delta: dict) -> str:
    before_name = before_pick.get("restaurantName") or "原首选"
    after_name = after_pick.get("restaurantName") or "新选择"
    sub_type = event.get("eventSubType")
    if sub_type == "wait_too_long":
        wait = event.get("observedWaitMinutes")
        if changed:
            return f"当前首选店现场等待约 {wait or '较久'} 分钟，超过建议等待上限，建议直接切换到「{after_name}」。"
        return "现场等待已经偏长，但暂时没有更稳备选；建议先查看取号状态，再决定是否继续等。"
    if sub_type == "plan_b_failed":
        return f"Plan B 也不可用，建议跳过它，改看下一条备选路线「{after_name}」。"
    if event.get("eventType") == "availability_issue":
        return f"「{target.get('restaurantName') if target else before_name}」出现现场不可用风险，建议切换到「{after_name}」。"
    if sub_type == "diet_change":
        if any(op.get("op") in {"remove_constraint", "relax_constraint"} and op.get("value") == "no_spicy" for op in intent_delta.get("operations", [])):
            return "你已经放宽了不吃辣约束，系统会重新纳入部分辣味餐厅，但不会默认你必须吃辣。"
        return "新的饮食限制已加入，建议优先选择能照顾硬约束的方案。"
    if sub_type == "budget_change":
        return f"预算变化后，系统已重新评估价格和体验取舍；当前建议是「{after_name}」。"
    if sub_type in {"taste_focus", "photo_change"}:
        return f"偏好变化后，系统已重新判断味道、环境和出片的取舍；当前建议是「{after_name}」。"
    if sub_type == "distance_change":
        return f"距离和省时优先级提高后，远距离或等待久的候选已重新评估；当前建议是「{after_name}」。"
    if event.get("eventType") == "unknown":
        return "这句话还没有形成明确变化，先保留原决策；可以补充“预算变到多少”“哪家满了”“谁不能吃什么”。"
    if changed:
        return f"基于新的约束和偏好，建议从「{before_name}」切换到「{after_name}」。"
    return f"重新判断后，原选择「{after_name or before_name}」仍然成立。"


async def replan_decide_async(
    base_user_input: str,
    selected_tags: list,
    decision_style: str,
    change_input: str,
    base_meal_intent: Optional[dict],
    restaurants: list[dict],
    base_decision_result: Optional[dict] = None,
    current_restaurant_id: Optional[str] = None,
) -> dict:
    llm_warnings: list[str] = []
    llm_used = False
    llm_used_for: list[str] = []
    try:
        normalized = normalize_selected_tags(selected_tags) if selected_tags else []
        if base_meal_intent and isinstance(base_meal_intent, dict):
            base_intent = copy.deepcopy(base_meal_intent)
        else:
            base_intent = parse_meal_intent(base_user_input or "", normalized if normalized else selected_tags)

        before_result = _clean_text(base_decision_result) if base_decision_result else decide_from_meal_intent(base_intent, restaurants, decision_style)
        agent_trace: list[dict] = []

        delta = None
        if is_llm_enabled():
            try:
                parsed = await parse_replan_delta_with_llm(base_intent, before_result, change_input)
                delta, normalize_warnings = _build_delta_from_parsed(parsed, change_input, before_result, current_restaurant_id)
                llm_warnings.extend(normalize_warnings)
                llm_used = True
                llm_used_for.append("replan_delta_parsing")
            except Exception as exc:
                llm_warnings.append(f"LLM replan delta parsing fallback: {str(exc)[:160]}")

        if delta is None or not delta.get("operations"):
            delta = _fallback_replan_delta(change_input, base_intent, before_result, current_restaurant_id)
            delta["source"] = "rule_fallback"
        else:
            delta["source"] = "llm"
        agent_trace.append(
            {
                "step": "replan_event_understanding",
                "source": delta.get("source"),
                "changeTypes": delta.get("changeTypes", []),
                "operationCount": len(delta.get("operations", []) or []),
                "rawInput": change_input or "",
            }
        )

        target = _resolve_target(delta.get("affectedTarget"), change_input, before_result, current_restaurant_id)
        delta["affectedTarget"] = target
        event = _event_from_delta(delta, change_input)
        merged_intent, applied_operations, apply_warnings = _apply_operations_with_report(base_intent, delta.get("operations", []))
        merged_intent = validate_meal_intent(merged_intent, change_input)
        text_concat_fallback_used = False
        if not applied_operations and event.get("eventType") == "unknown" and base_user_input:
            fallback_input = f"{base_user_input}，{change_input}" if change_input else base_user_input
            merged_intent = parse_meal_intent(fallback_input, normalized if normalized else selected_tags)
            merged_intent = validate_meal_intent(merged_intent, fallback_input)
            text_concat_fallback_used = True
            delta["source"] = "text_concat_fallback"
            delta["fallbackUsed"] = True
            delta["fallbackReason"] = "未识别结构化增量变化，回退到合并文本解析。"
            llm_warnings.append("未识别结构化增量变化，已回退到合并文本解析。")
            agent_trace.append(
                {
                    "step": "fallback",
                    "source": "text_concat_fallback",
                    "reason": delta["fallbackReason"],
                }
            )
        merged_intent = _append_incremental_conflict_warnings(merged_intent)
        merged_intent["constraintProfile"] = build_constraint_profile(merged_intent)
        llm_warnings.extend(apply_warnings)
        adjustments = build_temporary_adjustments(event, target, delta, before_result)
        replan_event = parse_replan_event(change_input, before_result, event, target, delta, adjustments)

        if event.get("eventType") == "unknown" and not applied_operations and not text_concat_fallback_used and base_decision_result:
            after_result = before_result
            supervisor_review = {
                "passed": True,
                "status": "kept_original",
                "violations": [],
                "repairActions": [],
            }
        else:
            after_result = decide_from_meal_intent(merged_intent, restaurants, decision_style, adjustments)
            supervisor_review = review_decision_consistency(
                after_result,
                merged_intent,
                merged_intent.get("constraintProfile"),
                adjustments,
                restaurants,
            )
            after_result, adjustments, supervisor_review = _repair_decision_once(
                after_result,
                merged_intent,
                restaurants,
                decision_style,
                adjustments,
                supervisor_review,
            )
            replan_event = parse_replan_event(change_input, before_result, event, target, delta, adjustments)

        summary = generate_replan_summary(
            before_result,
            after_result,
            delta,
            event,
            target,
            adjustments,
            base_meal_intent=base_intent,
            merged_meal_intent=merged_intent,
            restaurants=restaurants,
        )
        after_result["constraintSatisfaction"] = _merge_replan_constraint_satisfaction(
            after_result.get("constraintSatisfaction", {}),
            summary,
        )
        result = {
            "replanType": delta.get("replanType", event.get("eventType", "unknown")),
            "event": event,
            "replanEvent": replan_event,
            "affectedTarget": target,
            "intentDelta": delta,
            "operations": delta.get("operations", []),
            "appliedOperations": applied_operations,
            "temporaryAdjustments": adjustments,
            "baseMealIntent": base_intent,
            "mergedMealIntent": merged_intent,
            "replanSummary": summary,
            "decisionResult": _slim_replan_result(after_result),
            "decisionReview": supervisor_review,
            "constraintSatisfaction": after_result.get("constraintSatisfaction", {}),
            "llmUsed": llm_used,
            "llmUsedFor": llm_used_for,
            "llmWarnings": llm_warnings,
            "agentTrace": agent_trace,
            "dataDisclaimer": DATA_DISCLAIMER,
        }
        return _clean_text(result)
    except Exception as exc:
        before_result = base_decision_result or {}
        fallback_pick = _pick_from_result(before_result)
        warning = f"replan 失败，已保留原决策: {str(exc)[:160]}"
        return {
            "replanType": "unknown",
            "event": {
                "eventType": "unknown",
                "eventSubType": "other",
                "confidence": 0.0,
                "rawInput": change_input or "",
                "normalizedMeaning": "暂无法重新判断",
                "isHypothetical": False,
            },
            "replanEvent": {
                "eventType": "unknown",
                "legacyEventType": "unknown",
                "target": "meal_intent",
                "operations": [],
                "temporaryAdjustments": {},
                "semanticWarnings": [warning],
            },
            "affectedTarget": {"targetType": "user_preferences", "restaurantId": None, "restaurantName": None, "reason": "replan 失败，保留原决策"},
            "intentDelta": _default_delta(change_input),
            "operations": [],
            "appliedOperations": [],
            "temporaryAdjustments": {"excludeRestaurantIds": [], "penalizeRestaurantIds": [], "boostConditions": [], "extraHardConstraints": [], "notes": [warning]},
            "baseMealIntent": base_meal_intent or {},
            "mergedMealIntent": base_meal_intent or {},
            "replanSummary": {
                "rankingChanged": False,
                "changeType": "unknown",
                "addedHardConstraints": [],
                "whyOriginalPickChanged": "",
                "whyNewPickWins": "",
                "tradeOff": "",
                "beforePick": fallback_pick,
                "afterPick": fallback_pick,
                "whyChanged": ["暂无法重新判断，已保留原决策。"],
                "actionAdvice": "暂无法重新判断，建议先按原决策执行或补充更明确的信息。",
                "userFacingSummary": "暂无法重新判断，建议先按原决策执行或补充更明确的信息。",
            },
            "decisionResult": before_result,
            "decisionReview": {
                "passed": False,
                "status": "failed",
                "violations": [{"type": "replan_failed", "message": warning}],
                "repairActions": [],
            },
            "constraintSatisfaction": {
                "summary": "暂无法重新判断，已保留原决策。",
                "satisfied": [],
                "violated": [],
                "warnings": [warning],
                "originalPickAssessment": {"restaurantName": fallback_pick.get("restaurantName") or "", "status": "unknown", "reasons": [warning]},
                "newPickAssessment": {"restaurantName": fallback_pick.get("restaurantName") or "", "status": "unknown", "reasons": [warning]},
            },
            "llmUsed": llm_used,
            "llmUsedFor": llm_used_for,
            "llmWarnings": llm_warnings + [warning],
            "dataDisclaimer": DATA_DISCLAIMER,
        }


def replan_decide(
    base_user_input: str,
    selected_tags: list,
    decision_style: str,
    change_input: str,
    base_meal_intent: Optional[dict],
    restaurants: list[dict],
    base_decision_result: Optional[dict] = None,
    current_restaurant_id: Optional[str] = None,
) -> dict:
    """Synchronous compatibility wrapper for tests and direct Python usage."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            replan_decide_async(
                base_user_input,
                selected_tags,
                decision_style,
                change_input,
                base_meal_intent,
                restaurants,
                base_decision_result,
                current_restaurant_id,
            )
        )
    raise RuntimeError("replan_decide cannot be called synchronously inside a running event loop; use replan_decide_async")


def _slim_restaurant(rest: dict) -> dict:
    return {k: rest.get(k) for k in RESTAURANT_SUMMARY_FIELDS if k in rest}


def _slim_replan_result(result: dict) -> dict:
    slimmed = copy.deepcopy(result or {})
    for ranking_key in ["platformRanking", "decisionRanking"]:
        for item in slimmed.get(ranking_key, []) or []:
            if isinstance(item.get("restaurant"), dict):
                item["restaurant"] = _slim_restaurant(item["restaurant"])
    for item in slimmed.get("downgradedHighScoreShops", []) or []:
        if isinstance(item.get("restaurant"), dict):
            item["restaurant"] = _slim_restaurant(item["restaurant"])
    # topRecommendation — 合并餐厅摘要字段（距离、价格等），确保前端不需要从 decisionRanking 兜底
    top_rec = slimmed.get("topRecommendation")
    if isinstance(top_rec, dict) and top_rec.get("restaurantId"):
        top_rec_rest_id = top_rec.get("restaurantId") or ""
        for item in slimmed.get("decisionRanking", []) or []:
            rest = item.get("restaurant") or {}
            if rest.get("id") == top_rec_rest_id:
                slim_rest = _slim_restaurant(rest)
                enriched = dict(slim_rest)
                enriched.update(top_rec)
                slimmed["topRecommendation"] = enriched
                break
    plan_b = slimmed.get("planB")
    if isinstance(plan_b, dict) and isinstance(plan_b.get("restaurant"), dict):
        plan_b["restaurant"] = _slim_restaurant(plan_b["restaurant"])
    route = slimmed.get("decisionRoute")
    if isinstance(route, dict):
        for fb in route.get("fallbacks", []) or []:
            if isinstance(fb.get("restaurant"), dict):
                fb["restaurant"] = _slim_restaurant(fb["restaurant"])
        if not route.get("fallbacks"):
            route["fallbacks"] = []
            route["routeSummary"] = route.get("routeSummary") or "暂无更稳妥的第三选择"
    return _clean_text(slimmed)
