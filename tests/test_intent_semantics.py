# -*- coding: utf-8 -*-
import asyncio
import json
import os
from pathlib import Path

os.environ.setdefault("LLM_MODE", "rule_only")
os.environ.setdefault("LLM_ENABLE", "false")

from app import _slim_api_response
from services import agent as agent_module
from services.intent_parser import build_meal_intent_display, parse_meal_intent
from services.weight_profile import build_weight_profile


REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = REPO_ROOT / "data" / "restaurants.json"


def _restaurants():
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))["restaurants"]


def _run_decide(user_input: str) -> dict:
    agent_module._agent.llm_available = False
    agent_module._agent.llm_mode = "rule_only"
    return asyncio.run(
        agent_module.decide_meal(
            user_input=user_input,
            selected_tags=[],
            restaurants=_restaurants(),
        )
    )


def test_solo_no_limit_taste_first_no_queue_semantics():
    text = "一个人吃，多贵都没关系，好吃就行，不排队"
    intent = parse_meal_intent(text, [])
    display = build_meal_intent_display(intent)
    weights = build_weight_profile(intent)["weights"]

    assert intent["scene"] == "solo"
    assert display["sceneLabel"] in {"一人食", "独自用餐"}
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["budgetFlexibility"] == "high"
    assert intent["priceSensitivity"] == "low"
    assert {"taste", "ingredient", "consistency"}.issubset(set(intent["priorityAspects"]))
    assert intent["tastePriorityLevel"] in {"dominant", "high"}
    assert "long_queue" in intent["avoidRisks"]
    assert intent["waitToleranceMinutes"] <= 15
    assert weights["taste_score"] > weights["value_score"]
    assert weights["taste_score"] > weights["budget_match"]
    assert intent["budgetMax"] != 200
    assert "随便吃吃" not in json.dumps({"intent": intent, "display": display}, ensure_ascii=False)


def test_solo_no_limit_taste_first_api_keeps_display_and_old_fields():
    result = _slim_api_response(_run_decide("一个人吃，多贵都没关系，好吃就行，不排队"))

    for field in [
        "mealIntent",
        "weightProfile",
        "platformRanking",
        "decisionRanking",
        "topRecommendation",
        "dishAdvice",
        "planB",
        "finalDecision",
        "waitWorthAdvice",
        "dataDisclaimer",
    ]:
        assert field in result

    intent = result["mealIntent"]
    assert result["mealIntentDisplay"]["sceneLabel"] in {"一人食", "独自用餐"}
    assert intent["scene"] == "solo"
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["waitToleranceMinutes"] <= 15
    assert "随便吃吃" not in json.dumps(result, ensure_ascii=False)


def test_casual_value_first_is_not_solo():
    intent = parse_meal_intent("随便吃点，便宜点就行", [])
    display = build_meal_intent_display(intent)

    assert intent["scene"] == "casual"
    assert display["sceneLabel"] in {"日常简餐", "日常吃饭"}
    assert intent["budgetIntent"] in {"value_first", "strict_limit"}
    assert intent["priceSensitivity"] == "high"
    assert "value" in intent["priorityAspects"]
    assert intent["scene"] != "solo"


def test_solo_nearby_fast_semantics():
    intent = parse_meal_intent("一个人吃，附近优先，快一点", [])
    display = build_meal_intent_display(intent)
    weights = build_weight_profile(intent)["weights"]

    assert intent["scene"] == "solo"
    assert intent["distanceConcerned"] is True
    assert weights["waiting_risk"] > 0.5 or weights["distance_minutes"] > 0.3
    assert "随便吃吃" not in json.dumps({"intent": intent, "display": display}, ensure_ascii=False)


def test_date_flexible_budget_environment_no_queue_semantics():
    intent = parse_meal_intent("约会，贵点可以，环境好一点，别排队", [])

    assert intent["scene"] == "date"
    assert intent["budgetFlexibility"] in {"high", "medium"}
    assert intent["priceSensitivity"] in {"low", "medium"}
    assert "environment" in intent["priorityAspects"]
    assert "long_queue" in intent["avoidRisks"]
    assert intent["waitToleranceMinutes"] <= 15


def test_taste_only_tolerates_service_and_avoids_hype():
    intent = parse_meal_intent("我只关心味道，服务差点没关系，不想去网红店", [])
    weights = build_weight_profile(intent)["weights"]

    assert intent["tastePriorityLevel"] in {"dominant", "high"}
    assert "service" in intent["toleratedWeaknesses"]
    assert "influencer_hype" in intent["avoidRisks"]
    assert weights["taste_score"] > 2.0
    assert weights["service_score"] < 0.5


def test_solo_explicit_no_limit_low_friction_no_queue_semantics():
    text = "我一个人吃，吃多贵的都没事，心情不好，所以不想排队等太久。"
    intent = parse_meal_intent(text, [])
    display = build_meal_intent_display(intent)
    weights = build_weight_profile(intent)["weights"]

    assert intent["scene"] == "solo"
    assert intent["partySize"] == 1
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["budgetFlexibility"] == "high"
    assert intent["priceSensitivity"] == "low"
    assert "budget" not in intent["explicitConstraints"]
    assert "budget" not in intent["unspecifiedAspects"]
    assert "value" not in intent["priorityAspects"]
    assert intent["tastePriorityLevel"] != "unknown"
    assert "long_queue" in intent["avoidRisks"]
    assert intent["waitToleranceMinutes"] <= 20
    assert intent["needsPlanB"] is True
    assert intent["decisionBurden"] == "low_friction"
    assert weights["taste_score"] > weights["value_score"]
    assert weights["consistency_score"] > weights["value_score"]
    assert weights["waiting_risk"] > weights["budget_match"]
    assert display["budgetLabel"] != "未明确预算"
    assert display["moodLabel"] == "想省心、少踩雷"


def test_solo_cheap_casual_explicit_value_first():
    intent = parse_meal_intent("一个人吃，随便吃点，便宜点就行", [])

    assert intent["scene"] == "solo"
    assert intent["budgetIntent"] == "value_first"
    assert intent["priceSensitivity"] == "high"
    assert "value" in intent["priorityAspects"]


def test_price_insensitive_is_not_budget_hard_constraint():
    intent = parse_meal_intent("我一个人吃，吃多贵的都没事，心情不好，所以不想排队等太久。", [])

    assert intent["budgetIntent"] in {"no_limit", "flexible"}
    assert intent["priceSensitivity"] == "low"
    assert intent["budgetFlexibility"] == "high"
    assert intent["budgetMax"] is None
    assert "budget" not in intent["explicitConstraints"]
    assert "budget" not in intent["unspecifiedAspects"]
    assert "value" not in intent["priorityAspects"]


def test_taste_priority_level_consistent_with_taste_priority():
    intent = parse_meal_intent("一个人吃，多贵都没关系，好吃就行，不排队。", [])

    assert "taste" in intent["priorityAspects"]
    assert intent["tastePriorityLevel"] in {"dominant", "high"}


def test_no_queue_triggers_plan_b():
    intent = parse_meal_intent("我一个人吃，吃多贵的都没事，心情不好，所以不想排队等太久。", [])

    assert "long_queue" in intent["avoidRisks"]
    assert intent["waitToleranceMinutes"] <= 20
    assert intent["needsPlanB"] is True
    assert "wait" in intent["explicitConstraints"] or "no_queue" in intent["explicitConstraints"]


def test_solo_scene_does_not_mean_value():
    intent = parse_meal_intent("一个人吃", [])

    assert intent["scene"] == "solo"
    assert intent["partySize"] == 1
    assert "value" not in intent["priorityAspects"]
    assert intent["budgetIntent"] == "unknown"
    assert intent["priceSensitivity"] == "medium"


def test_cheap_phrase_triggers_value_for_solo():
    intent = parse_meal_intent("一个人吃，便宜点就行。", [])

    assert intent["scene"] == "solo"
    assert intent["budgetIntent"] == "value_first"
    assert intent["priceSensitivity"] == "high"
    assert "value" in intent["priorityAspects"]


def test_solo_flexible_budget_taste_stability_without_value_default():
    intent = parse_meal_intent("我一个人吃，贵点没关系，好吃稳定就行", [])

    assert intent["scene"] == "solo"
    assert intent["budgetIntent"] in {"flexible", "no_limit"}
    assert intent["priceSensitivity"] in {"low", "medium"}
    assert {"taste", "consistency"}.issubset(set(intent["priorityAspects"]))
    assert "value" not in intent["priorityAspects"]


def test_tired_low_friction_no_queue_risk_control():
    intent = parse_meal_intent("今天很累，不想纠结，别排队，别踩雷", [])
    weights = build_weight_profile(intent)["weights"]

    assert intent["decisionBurden"] == "low_friction"
    assert "long_queue" in intent["avoidRisks"]
    assert "inconsistent" in intent["avoidRisks"]
    assert intent["riskTolerance"] in {"low", "very_low"}
    assert intent["needsPlanB"] is True
    assert weights["consistency_score"] > weights["value_score"]
    assert weights["waiting_risk"] > weights["value_score"]


def test_casual_unspecified_budget_is_not_no_limit_or_value_first():
    intent = parse_meal_intent("随便吃点，没啥要求", [])

    assert intent["scene"] == "casual"
    assert intent["budgetMax"] is None
    assert intent["budgetIntent"] == "unknown"
    assert intent["priceSensitivity"] == "medium"
