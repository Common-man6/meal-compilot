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


def test_replan_explicit_xiang_rebuilds_scoped_platform_ranking():
    expected = _expected_xiang()
    base_input = "周末想找一家特别好吃的店，贵点没关系，可以提前安排。"
    base = client.post("/api/decide", json={"userInput": base_input, "selectedTags": []}).json()

    response = client.post(
        "/api/replan",
        json={
            "baseUserInput": base_input,
            "selectedTags": [],
            "decisionStyle": "balanced",
            "changeInput": "我明确想吃湘菜。",
            "baseMealIntent": base["mealIntent"],
            "baseDecisionResult": base,
        },
    )

    assert response.status_code == 200
    data = response.json()
    decision = data["decisionResult"]

    assert data["mergedMealIntent"]["cuisinePreference"] == [expected]
    assert all(_is_cuisine(item["restaurant"], expected) for item in decision["platformRanking"])
    assert all(_is_cuisine(item["restaurant"], expected) for item in decision["decisionRanking"])
    assert _is_cuisine(decision["topRecommendation"], expected)

    scope = decision.get("candidateSetScope", {})
    assert any(item.startswith("cuisine_required:") and expected in item for item in scope.get("appliedHardConstraints", []))
    assert "候选池" in str(data["replanSummary"].get("whyChanged", []))


def test_decision_contrast_uses_scoped_platform_top_for_xiang():
    expected = _expected_xiang()
    data = client.post(
        "/api/decide",
        json={"userInput": "想吃湘菜，多贵都行，好吃就行。", "selectedTags": []},
    ).json()

    platform_top = data["platformRanking"][0]["restaurant"]
    decision_top = data["decisionRanking"][0]["restaurant"]

    assert _is_cuisine(platform_top, expected)
    assert _is_cuisine(decision_top, expected)
    assert data["whyRankingChanged"]
