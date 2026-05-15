from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import normalize_cuisine_name


client = TestClient(app)


def _expected_xiang() -> str:
    return normalize_cuisine_name("湘菜") or "湘菜"


def _is_cuisine(rest: dict, expected: str) -> bool:
    cuisine = normalize_cuisine_name(rest.get("cuisine")) or rest.get("cuisine")
    tags = [normalize_cuisine_name(tag) or tag for tag in rest.get("tags", [])]
    return cuisine == expected or expected in tags


def _decide(user_input: str) -> dict:
    response = client.post("/api/decide", json={"userInput": user_input, "selectedTags": []})
    assert response.status_code == 200
    return response.json()


def test_explicit_xiang_uses_one_scoped_candidate_set():
    expected = _expected_xiang()
    data = _decide("想吃湘菜，多贵都行，好吃就行。")

    scope = data.get("candidateSetScope", {})
    assert any(item.startswith("cuisine_required:") and expected in item for item in scope.get("appliedHardConstraints", []))
    assert scope.get("eligibleCount", 0) > 0
    assert _is_cuisine(data["topRecommendation"], expected)

    for ranking_name in ("platformRanking", "decisionRanking"):
        assert data[ranking_name], f"{ranking_name} should not be empty"
        for item in data[ranking_name]:
            assert _is_cuisine(item["restaurant"], expected), f"{ranking_name} leaked non-target cuisine"

    plan_b = data.get("planB")
    if plan_b:
        assert _is_cuisine(plan_b["restaurant"], expected)


def test_explicit_xiang_no_queue_keeps_platform_and_decision_scoped():
    expected = _expected_xiang()
    data = _decide("想吃湘菜，不想排队。")

    assert _is_cuisine(data["topRecommendation"], expected)
    assert all(_is_cuisine(item["restaurant"], expected) for item in data["platformRanking"])
    assert all(_is_cuisine(item["restaurant"], expected) for item in data["decisionRanking"])


def test_budget_strict_scopes_platform_ranking_away_from_obvious_over_budget():
    data = _decide("人均100以内，环境别太差。")

    scope = data.get("candidateSetScope", {})
    assert any(item.startswith("budget_strict:") for item in scope.get("appliedHardConstraints", []))
    assert data["platformRanking"]
    assert data["decisionRanking"]
    assert data["platformRanking"][0]["restaurant"].get("avgPrice", 0) <= 135
    assert data["decisionRanking"][0]["restaurant"].get("avgPrice", 0) <= 135


def test_no_spicy_scopes_both_rankings_away_from_infeasible_top():
    data = _decide("多人聚餐，有人不吃辣。")

    for ranking_name in ("platformRanking", "decisionRanking"):
        assert data[ranking_name]
        top_feasibility = data[ranking_name][0].get("constraintFeasibility", {})
        assert top_feasibility.get("status") != "infeasible"
        assert not any(v.get("type") == "diet_no_spicy" for v in top_feasibility.get("hardViolations", []))

    plan_b = data.get("planB")
    if plan_b:
        text = str(plan_b)
        assert "diet_no_spicy" not in text


def test_spicy_style_does_not_scope_to_xiang():
    data = _decide("想吃辣，越辣越好。")

    scope = data.get("candidateSetScope", {})
    assert not any(item.startswith("cuisine_required:") for item in scope.get("appliedHardConstraints", []))
    assert data["platformRanking"]
