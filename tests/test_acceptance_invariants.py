import json

from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import normalize_cuisine_name


client = TestClient(app)


def _decide(user_input: str) -> dict:
    response = client.post("/api/decide", json={"userInput": user_input, "selectedTags": []})
    assert response.status_code == 200
    return response.json()


def _replan(base: dict, base_input: str, change_input: str) -> dict:
    response = client.post(
        "/api/replan",
        json={
            "baseUserInput": base_input,
            "selectedTags": [],
            "changeInput": change_input,
            "baseMealIntent": base.get("mealIntent"),
            "baseDecisionResult": base,
            "currentRestaurantId": base.get("topRecommendation", {}).get("restaurantId"),
        },
    )
    assert response.status_code == 200
    return response.json()


def _hard_constraint_types(meal_intent: dict) -> set[str]:
    profile = meal_intent.get("constraintProfile") or {}
    return {item.get("type") for item in profile.get("hardConstraints", [])}


def _is_cuisine(restaurant: dict, expected: str) -> bool:
    cuisine = normalize_cuisine_name(restaurant.get("cuisine")) or restaurant.get("cuisine")
    tags = [normalize_cuisine_name(tag) or tag for tag in restaurant.get("tags", [])]
    return cuisine == expected or expected in tags


def _restaurant_from_ranking_item(item: dict) -> dict:
    return item.get("restaurant") or item


def _core_explanation_text(data: dict) -> str:
    pieces = [
        data.get("finalDecision", {}),
        data.get("evidenceCards", {}),
        data.get("tradeOffLedger", {}),
        data.get("decisionContrast", {}),
        data.get("topRecommendation", {}).get("recommendationReasons", []),
    ]
    return json.dumps(pieces, ensure_ascii=False)


def test_budget_upper_and_lower_semantics_are_not_reversed():
    upper = _decide("人均100以内，别太贵。")
    upper_intent = upper["mealIntent"]
    assert upper_intent.get("budgetMax") == 100
    assert upper_intent.get("budgetIntent") == "strict_limit"
    assert "budget_strict" in _hard_constraint_types(upper_intent)

    lower = _decide("人均100以上，想吃好一点。")
    lower_intent = lower["mealIntent"]
    assert lower_intent.get("budgetMax") != 100
    assert lower_intent.get("budgetMin") == 100
    assert "budget_strict" not in _hard_constraint_types(lower_intent)

    no_limit = _decide("多贵都行，好吃就行。")
    no_limit_intent = no_limit["mealIntent"]
    assert no_limit_intent.get("budgetMax") is None
    assert no_limit_intent.get("budgetIntent") in {"no_limit", "flexible"}
    assert "budget_strict" not in _hard_constraint_types(no_limit_intent)


def test_required_cuisine_scopes_all_main_rankings_and_plan_b():
    expected = normalize_cuisine_name("湘菜")
    data = _decide("我明确想吃湘菜，多贵都行。")

    assert "cuisine_required" in _hard_constraint_types(data["mealIntent"])
    assert _is_cuisine(data["topRecommendation"], expected)

    for ranking_name in ("platformRanking", "decisionRanking"):
        assert data[ranking_name], f"{ranking_name} should not be empty"
        for item in data[ranking_name]:
            assert _is_cuisine(_restaurant_from_ranking_item(item), expected)

    plan_b = data.get("planB")
    if plan_b and plan_b.get("restaurant"):
        assert _is_cuisine(plan_b["restaurant"], expected)


def test_optional_cuisine_does_not_create_required_constraint():
    data = _decide("不是非要湘菜，别太贵就行。")
    assert "cuisine_required" not in _hard_constraint_types(data["mealIntent"])


def test_no_spicy_constraint_reaches_ranking_and_dish_advice():
    data = _decide("多了一个不吃辣的人。")
    assert "diet_no_spicy" in _hard_constraint_types(data["mealIntent"])

    top_feasibility = data["decisionRanking"][0].get("constraintFeasibility", {})
    assert top_feasibility.get("status") != "infeasible"
    assert not any(
        violation.get("type") == "diet_no_spicy"
        for violation in top_feasibility.get("hardViolations", [])
    )

    recommended = data.get("dishAdvice", {}).get("recommendedDishes", [])
    assert recommended
    assert all(dish.get("spicyLevel") != "hot" for dish in recommended)


def test_replan_unavailable_current_pick_cannot_remain_top():
    base_input = "多贵都行，好吃就行。"
    base = _decide(base_input)
    before_id = base["topRecommendation"]["restaurantId"]

    data = _replan(base, base_input, "这家满了。")
    decision_result = data["decisionResult"]
    after_id = decision_result["topRecommendation"]["restaurantId"]
    assert after_id != before_id

    summary = data.get("replanSummary", {})
    text = json.dumps(summary, ensure_ascii=False)
    assert any(keyword in text for keyword in ("满", "不可用", "不能继续", "换"))


def test_eat_now_no_queue_has_plan_b_and_does_not_silently_choose_long_wait():
    data = _decide("现在就吃，好吃点，但不想排队。")
    intent = data["mealIntent"]
    assert intent.get("diningTimingIntent") == "eat_now"
    assert "long_queue" in intent.get("avoidRisks", [])
    assert intent.get("needsPlanB") is True

    top = data["decisionRanking"][0]
    wait_profile = top.get("restaurant", {}).get("waitProfile") or {}
    wait_minutes = wait_profile.get("estimatedWaitMinutes")
    tolerance = intent.get("waitToleranceMinutes") or 20
    if isinstance(wait_minutes, (int, float)) and wait_minutes > tolerance:
        explanation = json.dumps(
            {
                "waitWorthAdvice": data.get("waitWorthAdvice"),
                "waitStrategyAdvice": data.get("waitStrategyAdvice"),
                "planB": data.get("planB"),
                "constraintSatisfaction": data.get("constraintSatisfaction"),
            },
            ensure_ascii=False,
        )
        assert any(keyword in explanation for keyword in ("Plan B", "备选", "切换", "等待", "排队"))


def test_reason_relevance_does_not_promote_irrelevant_selling_points():
    price_free = _decide("多贵都行，好吃就行。")
    price_free_text = _core_explanation_text(price_free)
    assert "性价比" not in price_free_text
    assert "划算" not in price_free_text
    assert "价格友好" not in price_free_text
    assert "预算合适" not in price_free_text

    taste_only = _decide("不考虑拍照，只看味道。")
    taste_only_text = _core_explanation_text(taste_only)
    assert "出片" not in taste_only_text
    assert "拍照" not in taste_only_text

    service_ok = _decide("好吃就行，服务差点没关系。")
    service_text = _core_explanation_text(service_ok)
    assert "服务更好" not in service_text
    assert "服务稳定" not in service_text
