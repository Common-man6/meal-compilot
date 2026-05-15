# -*- coding: utf-8 -*-
"""
Lightweight constraint conflict analysis.

This module only explains trade-offs already implied by mealIntent and the
existing rankings. It does not score restaurants and must not change ranking.
"""
from __future__ import annotations

from typing import Any, Callable, Optional


RISK_VALUE = {"none": 0, "low": 1, "medium": 2, "high": 3}


def generate_constraint_conflict_analysis(
    meal_intent: dict,
    weight_profile: dict,
    decision_ranking: list[dict],
    platform_ranking: Optional[list[dict]] = None,
    final_decision: Optional[dict] = None,
    plan_b: Optional[dict] = None,
    decision_route: Optional[dict] = None,
    group_compromise: Optional[dict] = None,
    group_fairness_ledger: Optional[dict] = None,
    evidence_cards: Optional[dict] = None,
    why_ranking_changed: str | None = None,
) -> dict:
    """Build user-facing conflict explanations without changing ranking."""
    ctx = {
        "meal_intent": meal_intent or {},
        "weight_profile": weight_profile or {},
        "decision_ranking": decision_ranking or [],
        "platform_ranking": platform_ranking or [],
        "final_decision": final_decision or {},
        "plan_b": plan_b,
        "decision_route": decision_route or {},
        "group_compromise": group_compromise or {},
        "group_fairness_ledger": group_fairness_ledger or {},
        "evidence_cards": evidence_cards or {},
        "why_ranking_changed": why_ranking_changed or "",
    }

    detectors: list[Callable[[dict], Optional[dict]]] = [
        detect_budget_environment_conflict,
        detect_wait_popularity_conflict,
        detect_taste_photo_conflict,
        detect_group_constraint_conflict,
        detect_distance_quality_conflict,
    ]

    conflicts: list[dict] = []
    seen_types: set[str] = set()
    for detector in detectors:
        conflict = detector(ctx)
        if conflict and conflict.get("conflictType") not in seen_types:
            conflicts.append(conflict)
            seen_types.add(conflict["conflictType"])

    if not conflicts:
        return {
            "hasConflict": False,
            "summary": "当前需求冲突较少，首选方案能较好兼顾主要约束。",
            "conflicts": [],
        }

    conflict_names = [_conflict_label(c.get("conflictType", "")) for c in conflicts]
    return {
        "hasConflict": True,
        "summary": "这次主要冲突在于" + "、".join(conflict_names[:3]) + "，系统按已表达的硬约束和首要偏好做了折中。",
        "conflicts": conflicts,
    }


def detect_budget_environment_conflict(ctx: dict) -> Optional[dict]:
    intent = ctx["meal_intent"]
    budget = _num(intent.get("budgetMax"))
    if budget is None or budget > 130:
        return None

    priority = _as_set(intent.get("priorityAspects"))
    asks_for_environment = (
        intent.get("scene") in {"date", "business", "celebration"}
        or bool(priority & {"environment", "service", "photo"})
        or intent.get("photoNeed") in {"important", "must"}
    )
    if not asks_for_environment:
        return None

    chosen_item = _first_item(ctx["decision_ranking"])
    chosen = _restaurant(chosen_item)
    if not chosen:
        return None

    env_candidate = _best_candidate(
        ctx["decision_ranking"] + ctx["platform_ranking"],
        exclude_ids={_rid(chosen)},
        predicate=lambda r: _score(r, "environment") >= _score(chosen, "environment") + 0.3
        and _num(r.get("avgPrice"), 0) > max(budget, _num(chosen.get("avgPrice"), 0) + 20),
        key=lambda r: (_score(r, "environment"), _score(r, "photo"), _num(r.get("avgPrice"), 0)),
    )
    if not env_candidate:
        return None

    chosen_in_budget = _num(chosen.get("avgPrice"), 0) <= budget
    return {
        "conflictType": "budget_vs_environment",
        "userConflict": f"人均{int(budget)}以内和更好的环境/体面感在当前候选里较难同时满足。",
        "whyConflictExists": f"{_name(env_candidate)}的环境更强，但人均更高；{_name(chosen)}更接近预算要求。",
        "chosenStrategy": "budget_first" if chosen_in_budget else "balanced_budget",
        "chosenReason": "系统本次优先守住你明确给出的预算边界，同时保留可接受的环境下限。",
        "options": [
            _option(
                "budget_first",
                chosen,
                keeps=["预算更可控", "当前排序首选", "减少超预算风险"],
                sacrifices=["环境上限不是最高"],
                suitable_when="你不想为了环境明显提高人均预算。",
            ),
            _option(
                "environment_first",
                env_candidate,
                keeps=["环境和体面感更强"],
                sacrifices=["人均预算可能上浮"],
                suitable_when="你愿意为约会、商务或仪式感多花一些预算。",
            ),
        ],
        "suggestedRelaxations": ["如果更看重环境，可以放宽人均预算或接受稍远一点的店。"],
    }


def detect_wait_popularity_conflict(ctx: dict) -> Optional[dict]:
    intent = ctx["meal_intent"]
    avoid_risks = _as_set(intent.get("avoidRisks"))
    wait_tol = _num(intent.get("waitToleranceMinutes"))
    wants_short_wait = "long_queue" in avoid_risks or (wait_tol is not None and wait_tol <= 30)
    if not wants_short_wait:
        return None

    chosen = _restaurant(_first_item(ctx["decision_ranking"]))
    if not chosen:
        return None

    popular = _best_candidate(
        ctx["decision_ranking"] + ctx["platform_ranking"],
        exclude_ids={_rid(chosen)},
        predicate=lambda r: _is_popular(r)
        and _wait_minutes(r) >= max(_wait_minutes(chosen) + 10, wait_tol or 25),
        key=lambda r: (_num(r.get("platformRating") or r.get("platformScore"), 0), _score(r, "photo"), _wait_minutes(r)),
    )
    if not popular:
        return None

    return {
        "conflictType": "wait_vs_popularity",
        "userConflict": "不想排队和想要热门/高分/出片体验之间存在拉扯。",
        "whyConflictExists": f"{_name(popular)}更热门或更出片，但等待风险更高；{_name(chosen)}更适合少等一点直接吃。",
        "chosenStrategy": "short_wait_first",
        "chosenReason": "你明确表达了不想排队，系统本次把低等待和可执行性放在更前面。",
        "options": [
            _option(
                "short_wait_first",
                chosen,
                keeps=["等待更可控", "今晚更容易执行"],
                sacrifices=["热门感或出片上限可能没那么强"],
                suitable_when="你不想把这顿饭耗在排队上。",
            ),
            _option(
                "popularity_first",
                popular,
                keeps=["平台热度或出片体验更强"],
                sacrifices=["等待时间更不可控"],
                suitable_when="你愿意为热门体验多等一会儿。",
            ),
        ],
        "suggestedRelaxations": ["如果愿意多等，可以提高等待容忍度；如果不想等，超过建议等待上限就切 Plan B。"],
    }


def detect_taste_photo_conflict(ctx: dict) -> Optional[dict]:
    intent = ctx["meal_intent"]
    priority = _as_set(intent.get("priorityAspects"))
    wants_taste = "taste" in priority or "consistency" in priority
    wants_photo = "photo" in priority or intent.get("photoNeed") in {"important", "must"}
    if not (wants_taste and wants_photo):
        return None

    taste_item = _best_item(
        ctx["decision_ranking"],
        key=lambda item: (_score(_restaurant(item), "taste"), _score(_restaurant(item), "consistency")),
    )
    photo_item = _best_item(
        ctx["decision_ranking"],
        key=lambda item: (_score(_restaurant(item), "photo"), _score(_restaurant(item), "environment")),
    )
    taste_rest = _restaurant(taste_item)
    photo_rest = _restaurant(photo_item)
    if not taste_rest or not photo_rest or _rid(taste_rest) == _rid(photo_rest):
        return None

    if abs(_score(taste_rest, "taste") - _score(photo_rest, "taste")) < 0.25 and abs(_score(photo_rest, "photo") - _score(taste_rest, "photo")) < 0.25:
        return None

    chosen = _restaurant(_first_item(ctx["decision_ranking"]))
    chosen_strategy = "taste_first" if _rid(chosen) == _rid(taste_rest) else "photo_first"
    return {
        "conflictType": "taste_vs_photo",
        "userConflict": "既要味道稳定又要拍照出片时，当前候选里不一定是同一家店最强。",
        "whyConflictExists": f"{_name(taste_rest)}更偏口味稳定，{_name(photo_rest)}更偏环境和出片。",
        "chosenStrategy": chosen_strategy,
        "chosenReason": "系统按当前排序选择更能综合匹配本次饭局目标的方案。",
        "options": [
            _option(
                "taste_first",
                taste_rest,
                keeps=["口味稳定性", "少踩雷"],
                sacrifices=["出片或环境可能不是最强"],
                suitable_when="这顿饭最怕菜不好吃。",
            ),
            _option(
                "photo_first",
                photo_rest,
                keeps=["环境和出片效果"],
                sacrifices=["口味稳定性可能略弱"],
                suitable_when="这顿饭更在意仪式感和拍照。",
            ),
        ],
        "suggestedRelaxations": ["如果味道是底线，把出片降为加分项；如果是纪念日，可以接受口味略有波动。"],
    }


def detect_group_constraint_conflict(ctx: dict) -> Optional[dict]:
    intent = ctx["meal_intent"]
    group_compromise = ctx["group_compromise"] or {}
    group_fairness = ctx["group_fairness_ledger"] or {}
    is_group = (
        _num(intent.get("partySize"), 2) > 2
        or bool(intent.get("conflictPoints"))
        or bool(group_compromise.get("enabled"))
        or bool(group_fairness.get("enabled"))
    )
    if not is_group:
        return None

    hard_needs = []
    if intent.get("dietConstraints"):
        hard_needs.append("饮食限制")
    if intent.get("budgetMax") is not None:
        hard_needs.append("预算")
    if "long_queue" in _as_set(intent.get("avoidRisks")) or intent.get("waitToleranceMinutes") is not None:
        hard_needs.append("等待")
    if not hard_needs:
        return None

    soft_prefs = []
    priority = _as_set(intent.get("priorityAspects"))
    for aspect, label in [("photo", "拍照"), ("environment", "环境"), ("service", "服务")]:
        if aspect in priority:
            soft_prefs.append(label)
    if intent.get("photoNeed") in {"important", "must"} and "拍照" not in soft_prefs:
        soft_prefs.append("拍照")
    if not soft_prefs:
        soft_prefs.append("氛围")

    chosen = _restaurant(_first_item(ctx["decision_ranking"]))
    soft_candidate = _best_candidate(
        ctx["decision_ranking"],
        exclude_ids={_rid(chosen)},
        predicate=lambda r: _score(r, "photo") > _score(chosen, "photo") or _score(r, "environment") > _score(chosen, "environment"),
        key=lambda r: (_score(r, "photo") + _score(r, "environment"), -_num(r.get("avgPrice"), 0)),
    ) or _restaurant_from_plan_b(ctx["plan_b"])

    options = [
        _option(
            "hard_constraints_first",
            chosen,
            keeps=[f"优先保障{need}" for need in hard_needs[:3]],
            sacrifices=[f"{pref}可能不是最强" for pref in soft_prefs[:2]],
            suitable_when="同行人的底线需求不能被牺牲。",
        )
    ]
    if soft_candidate:
        options.append(
            _option(
                "soft_preferences_first",
                soft_candidate,
                keeps=[f"{pref}体验更好" for pref in soft_prefs[:2]],
                sacrifices=[f"{need}需要更灵活" for need in hard_needs[:2]],
                suitable_when="大家愿意为了体验放宽部分底线。",
            )
        )

    fairness_note = group_fairness.get("summary") or group_compromise.get("strategy") or ""
    return {
        "conflictType": "hard_constraints_vs_soft_preferences",
        "userConflict": "多人饭局里，饮食、预算、等待这类底线需求会和拍照、环境等软偏好发生冲突。",
        "whyConflictExists": fairness_note or "当前输入包含多人或多偏好，系统需要先保护底线，再在软偏好之间折中。",
        "chosenStrategy": "hard_constraints_first",
        "chosenReason": "系统本次优先保护不容易补救的硬约束，再尽量兼顾拍照、环境和服务。",
        "options": options,
        "suggestedRelaxations": ["如果想提高拍照或环境上限，需要放宽预算、等待或距离中的至少一项。"],
    }


def detect_distance_quality_conflict(ctx: dict) -> Optional[dict]:
    intent = ctx["meal_intent"]
    dist_tol = _num(intent.get("distanceToleranceMinutes"))
    distance_concerned = bool(intent.get("distanceConcerned")) or bool(intent.get("wantsLocal")) or (dist_tol is not None and dist_tol <= 25)
    if not distance_concerned:
        return None

    chosen = _restaurant(_first_item(ctx["decision_ranking"]))
    if not chosen:
        return None

    far_better = _best_candidate(
        ctx["decision_ranking"],
        exclude_ids={_rid(chosen)},
        predicate=lambda r: _distance(r) >= _distance(chosen) + 8 and _quality(r) >= _quality(chosen) + 0.25,
        key=lambda r: (_quality(r), -_distance(r)),
    )
    if not far_better:
        return None

    return {
        "conflictType": "distance_vs_quality",
        "userConflict": "附近优先和更高品质之间存在取舍。",
        "whyConflictExists": f"{_name(chosen)}距离更友好，{_name(far_better)}整体品质更强但需要多走一段。",
        "chosenStrategy": "nearby_first",
        "chosenReason": "你表达了附近优先，系统本次把到店成本控制在更前面。",
        "options": [
            _option(
                "nearby_first",
                chosen,
                keeps=["距离更近", "更快开始吃"],
                sacrifices=["品质上限可能不是最高"],
                suitable_when="你现在不想多跑。",
            ),
            _option(
                "quality_first",
                far_better,
                keeps=["口味、环境或稳定性更强"],
                sacrifices=["到店时间更长"],
                suitable_when="你愿意为更稳的体验多走一段。",
            ),
        ],
        "suggestedRelaxations": ["如果可以接受更远一点，优先看品质更强的备选；如果时间紧，守住附近优先。"],
    }


def _conflict_label(conflict_type: str) -> str:
    return {
        "budget_vs_environment": "预算和环境",
        "wait_vs_popularity": "等待和热门体验",
        "taste_vs_photo": "味道和出片",
        "hard_constraints_vs_soft_preferences": "多人硬约束和软偏好",
        "distance_vs_quality": "距离和品质",
    }.get(conflict_type, "需求取舍")


def _option(strategy: str, restaurant: dict, keeps: list[str], sacrifices: list[str], suitable_when: str) -> dict:
    return {
        "strategy": strategy,
        "restaurant": _restaurant_brief(restaurant),
        "keeps": keeps,
        "sacrifices": sacrifices,
        "suitableWhen": suitable_when,
    }


def _restaurant_brief(restaurant: dict) -> dict:
    if not restaurant:
        return {}
    return {
        "restaurantId": _rid(restaurant),
        "restaurantName": _name(restaurant),
        "cuisine": restaurant.get("cuisine", ""),
        "avgPrice": restaurant.get("avgPrice"),
        "distanceMinutes": restaurant.get("distanceMinutes"),
        "platformRating": restaurant.get("platformRating") or restaurant.get("platformScore"),
    }


def _first_item(ranking: list[dict]) -> dict:
    return ranking[0] if ranking else {}


def _restaurant(item: dict) -> dict:
    return (item or {}).get("restaurant") or item or {}


def _restaurant_from_plan_b(plan_b: Optional[dict]) -> dict:
    if not plan_b:
        return {}
    return plan_b.get("restaurant") or {}


def _best_item(items: list[dict], key: Callable[[dict], Any]) -> dict:
    if not items:
        return {}
    return max(items, key=key)


def _best_candidate(
    items: list[dict],
    exclude_ids: Optional[set[str]] = None,
    predicate: Optional[Callable[[dict], bool]] = None,
    key: Optional[Callable[[dict], Any]] = None,
) -> dict:
    exclude_ids = exclude_ids or set()
    candidates = []
    for item in items:
        rest = _restaurant(item)
        rid = _rid(rest)
        if rid and rid in exclude_ids:
            continue
        if predicate and not predicate(rest):
            continue
        candidates.append(rest)
    if not candidates:
        return {}
    if key:
        return max(candidates, key=key)
    return candidates[0]


def _rid(restaurant: dict) -> str:
    return str(restaurant.get("restaurantId") or restaurant.get("id") or "")


def _name(restaurant: dict) -> str:
    return str(restaurant.get("restaurantName") or restaurant.get("name") or "备选餐厅")


def _num(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_set(value: Any) -> set[str]:
    if not value:
        return set()
    if isinstance(value, str):
        return {value}
    if isinstance(value, (list, tuple, set)):
        return {str(v) for v in value if v is not None}
    return set()


def _risk_value(value: Any) -> int:
    return RISK_VALUE.get(str(value or "none"), 0)


def _score(restaurant: dict, aspect: str) -> float:
    fields = {
        "taste": ("tasteScore",),
        "environment": ("environmentScore",),
        "service": ("serviceScore",),
        "value": ("valueScore",),
        "photo": ("photoScore", "photoSocialScore"),
        "consistency": ("consistencyScore",),
    }
    for field in fields.get(aspect, (aspect,)):
        if field in restaurant:
            return _num(restaurant.get(field), 0.0) or 0.0
    return 0.0


def _wait_minutes(restaurant: dict) -> float:
    queue_info = restaurant.get("queueInfo") or {}
    return _num(queue_info.get("estimatedWaitMinutes"), _num(restaurant.get("estimatedWaitMinutes"), 0.0)) or 0.0


def _distance(restaurant: dict) -> float:
    return _num(restaurant.get("distanceMinutes"), 0.0) or 0.0


def _quality(restaurant: dict) -> float:
    return (_score(restaurant, "taste") + _score(restaurant, "environment") + _score(restaurant, "consistency")) / 3.0


def _is_popular(restaurant: dict) -> bool:
    return (
        _num(restaurant.get("platformRating") or restaurant.get("platformScore"), 0.0) >= 4.6
        or _risk_value(restaurant.get("influencerHypeRisk")) >= 2
        or _score(restaurant, "photo") >= 4.4
        or bool(restaurant.get("goodForPhoto"))
    )
