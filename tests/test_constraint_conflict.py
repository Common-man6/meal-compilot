# -*- coding: utf-8 -*-
import asyncio
import copy
import json
import os
import re
from pathlib import Path

os.environ.setdefault("LLM_MODE", "rule_only")
os.environ.setdefault("LLM_ENABLE", "false")

from services.constraint_conflict import generate_constraint_conflict_analysis
from services import agent as agent_module


REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = REPO_ROOT / "data" / "restaurants.json"


def _r(
    rid,
    name,
    price,
    distance,
    taste,
    env,
    photo,
    wait,
    platform=4.4,
    hype="low",
    consistency=4.0,
):
    return {
        "id": rid,
        "restaurantId": rid,
        "name": name,
        "restaurantName": name,
        "cuisine": "融合菜",
        "avgPrice": price,
        "distanceMinutes": distance,
        "platformRating": platform,
        "platformScore": platform,
        "tasteScore": taste,
        "environmentScore": env,
        "photoScore": photo,
        "photoSocialScore": photo,
        "consistencyScore": consistency,
        "queueInfo": {"estimatedWaitMinutes": wait, "queueRisk": "high" if wait >= 35 else "low"},
        "waitingRisk": "high" if wait >= 35 else "low",
        "influencerHypeRisk": hype,
    }


def _ranking(restaurants):
    return [
        {"restaurant": rest, "rank": idx + 1, "score": 5 - idx * 0.2, "boostReasons": [], "penaltyReasons": []}
        for idx, rest in enumerate(restaurants)
    ]


def _analysis(intent, restaurants, **extra):
    ranking = _ranking(restaurants)
    return generate_constraint_conflict_analysis(
        meal_intent=intent,
        weight_profile={},
        decision_ranking=ranking,
        platform_ranking=extra.get("platform_ranking", []),
        final_decision={"pick": {"restaurantId": restaurants[0]["id"], "restaurantName": restaurants[0]["name"]}},
        plan_b={"restaurant": restaurants[1]} if len(restaurants) > 1 else None,
        decision_route={},
        group_compromise=extra.get("group_compromise", {}),
        group_fairness_ledger=extra.get("group_fairness_ledger", {}),
        evidence_cards={},
        why_ranking_changed="",
    )


def _conflict_types(result):
    return {item["conflictType"] for item in result.get("conflicts", [])}


def test_budget_environment_conflict():
    chosen = _r("a", "预算稳妥小馆", 92, 10, 4.1, 3.7, 3.5, 8)
    env_first = _r("b", "安静花园餐厅", 168, 15, 4.0, 4.6, 4.5, 15)

    result = _analysis(
        {"budgetMax": 100, "scene": "date", "priorityAspects": ["environment"]},
        [chosen, env_first],
    )

    assert "budget_vs_environment" in _conflict_types(result)
    conflict = result["conflicts"][0]
    assert conflict["options"][0]["restaurant"]["restaurantId"] == "a"
    assert conflict["options"][1]["restaurant"]["restaurantId"] == "b"


def test_wait_popularity_conflict():
    chosen = _r("a", "少等稳妥店", 120, 8, 4.2, 4.0, 3.8, 8)
    hot = _r("b", "热门出片店", 150, 10, 4.1, 4.6, 4.8, 55, platform=4.8, hype="high")

    result = _analysis(
        {"avoidRisks": ["long_queue"], "waitToleranceMinutes": 15, "priorityAspects": ["photo"]},
        [chosen, hot],
    )

    assert "wait_vs_popularity" in _conflict_types(result)
    conflict = next(c for c in result["conflicts"] if c["conflictType"] == "wait_vs_popularity")
    assert conflict["chosenStrategy"] == "short_wait_first"


def test_taste_photo_conflict():
    taste_first = _r("a", "口味稳定店", 130, 12, 4.8, 3.7, 3.5, 12, consistency=4.8)
    photo_first = _r("b", "出片氛围店", 150, 15, 4.0, 4.7, 4.8, 20)

    result = _analysis(
        {"priorityAspects": ["taste", "photo"], "photoNeed": "important"},
        [taste_first, photo_first],
    )

    assert "taste_vs_photo" in _conflict_types(result)
    conflict = next(c for c in result["conflicts"] if c["conflictType"] == "taste_vs_photo")
    strategies = {option["strategy"] for option in conflict["options"]}
    assert {"taste_first", "photo_first"} <= strategies


def test_group_hard_constraints_vs_soft_preferences_conflict():
    chosen = _r("a", "多人稳妥店", 98, 12, 4.2, 4.0, 3.6, 10)
    photo_first = _r("b", "拍照氛围店", 150, 16, 4.0, 4.7, 4.8, 25)

    result = _analysis(
        {
            "partySize": 4,
            "dietConstraints": ["no_spicy"],
            "budgetMax": 100,
            "avoidRisks": ["long_queue"],
            "priorityAspects": ["photo"],
            "conflictPoints": ["一个不吃辣，一个想拍照"],
        },
        [chosen, photo_first],
        group_compromise={"enabled": True, "strategy": "先保障饮食和预算，再兼顾拍照。"},
        group_fairness_ledger={"enabled": True, "summary": "不吃辣和预算被优先保护。"},
    )

    assert "hard_constraints_vs_soft_preferences" in _conflict_types(result)
    conflict = next(c for c in result["conflicts"] if c["conflictType"] == "hard_constraints_vs_soft_preferences")
    assert conflict["chosenStrategy"] == "hard_constraints_first"


def test_distance_quality_conflict():
    nearby = _r("a", "附近快吃店", 90, 6, 3.8, 3.7, 3.4, 5)
    better_far = _r("b", "稍远品质店", 120, 22, 4.6, 4.4, 4.0, 12)

    result = _analysis(
        {"distanceConcerned": True, "distanceToleranceMinutes": 15, "priorityAspects": ["taste"]},
        [nearby, better_far],
    )

    assert "distance_vs_quality" in _conflict_types(result)


def test_no_obvious_conflict_returns_false():
    balanced = _r("a", "均衡小馆", 110, 10, 4.3, 4.2, 4.0, 8)
    backup = _r("b", "普通备选", 115, 12, 4.1, 4.0, 3.9, 10)

    result = _analysis({"scene": "casual", "priorityAspects": ["taste"]}, [balanced, backup])

    assert result["hasConflict"] is False
    assert result["conflicts"] == []


def test_analysis_does_not_mutate_or_change_ranking():
    restaurants = [
        _r("a", "首选", 100, 8, 4.5, 3.8, 3.5, 5),
        _r("b", "备选", 160, 12, 4.2, 4.6, 4.7, 18),
    ]
    ranking = _ranking(restaurants)
    before = copy.deepcopy(ranking)

    result = generate_constraint_conflict_analysis(
        meal_intent={"budgetMax": 100, "scene": "date", "priorityAspects": ["environment"]},
        weight_profile={},
        decision_ranking=ranking,
        final_decision={"pick": {"restaurantId": "a", "restaurantName": "首选"}},
    )

    assert result["hasConflict"] is True
    assert ranking == before
    assert ranking[0]["restaurant"]["id"] == "a"


def test_conflict_copy_has_no_fake_precision_percentages():
    restaurants = [
        _r("a", "首选", 92, 8, 4.5, 3.8, 3.5, 5),
        _r("b", "环境备选", 168, 12, 4.2, 4.7, 4.8, 18),
    ]
    result = _analysis({"budgetMax": 100, "scene": "date", "priorityAspects": ["environment"]}, restaurants)

    assert not re.search(r"\d+%", json.dumps(result, ensure_ascii=False))


def test_api_decide_includes_constraint_conflict_and_old_fields(monkeypatch):
    monkeypatch.setattr(agent_module._agent, "llm_available", False)
    restaurants = json.loads(DATA_FILE.read_text(encoding="utf-8"))["restaurants"]

    result = asyncio.run(
        agent_module.decide_meal(
            user_input="约会，环境要好，人均100以内，不想太贵",
            selected_tags=[],
            restaurants=restaurants,
        )
    )

    for field in [
        "mealIntent",
        "weightProfile",
        "platformRanking",
        "decisionRanking",
        "topRecommendation",
        "finalDecision",
        "planB",
        "dataDisclaimer",
    ]:
        assert field in result
    assert "constraintConflictAnalysis" in result
    assert isinstance(result["constraintConflictAnalysis"], dict)
