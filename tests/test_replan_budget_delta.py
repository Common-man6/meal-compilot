from fastapi.testclient import TestClient

from app import app


client = TestClient(app)


def _decide(user_input: str) -> dict:
    response = client.post("/api/decide", json={"userInput": user_input, "selectedTags": []})
    assert response.status_code == 200
    return response.json()


def _replan(base_input: str, change_input: str) -> dict:
    base = _decide(base_input)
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
    return {"base": base, "replan": response.json()}


def _hard_types(intent: dict) -> set[str]:
    profile = intent.get("constraintProfile") or {}
    return {item.get("type") for item in profile.get("hardConstraints", [])}


def _budget_max_op(result: dict) -> dict | None:
    for op in result.get("operations", []):
        if op.get("field") == "budgetMax":
            return op
    return None


def test_replan_budget_upper_bound_becomes_strict_constraint():
    payload = _replan("约会，环境好一点，贵点可以", "现在预算改成100以内")
    result = payload["replan"]
    intent = result["mergedMealIntent"]

    op = _budget_max_op(result)
    assert op is not None
    assert op["op"] == "replace_or_add_constraint"
    assert op["value"] == 100

    assert intent["budgetMax"] == 100
    assert intent["budgetIntent"] == "strict_limit"
    assert intent["priceSensitivity"] == "high"
    assert "budget_strict" in _hard_types(intent)

    summary = result["replanSummary"]
    summary_text = str(summary)
    assert "预算" in summary_text
    assert "100" in summary_text


def test_replan_budget_upper_bound_aliases_are_supported():
    for change_input in ("人均100以内", "不超过100", "最多100", "控制在100以内"):
        result = _replan("约会，环境好一点，贵点可以", change_input)["replan"]
        intent = result["mergedMealIntent"]

        assert intent["budgetMax"] == 100, change_input
        assert intent["budgetIntent"] == "strict_limit", change_input
        assert intent["priceSensitivity"] == "high", change_input
        assert "budget_strict" in _hard_types(intent), change_input


def test_replan_budget_upper_bound_can_move_expensive_original_pick():
    payload = _replan("约会，环境好一点，贵点可以", "现在预算改成100以内")
    base = payload["base"]
    result = payload["replan"]

    before = base["decisionRanking"][0]["restaurant"]
    after = result["decisionResult"]["decisionRanking"][0]["restaurant"]
    if before.get("avgPrice", 0) > 120:
        assert after.get("id") != before.get("id")
        assert after.get("avgPrice", 0) <= 135

    summary = result["replanSummary"]
    assert summary["addedHardConstraints"]
    assert any(item["type"] == "budget_strict" for item in summary["addedHardConstraints"])
