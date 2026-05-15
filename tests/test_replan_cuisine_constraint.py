from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import normalize_cuisine_name
from services.replan import _fallback_replan_delta


client = TestClient(app)


def _is_cuisine(rest: dict, expected: str) -> bool:
    cuisine = normalize_cuisine_name(rest.get("cuisine")) or rest.get("cuisine")
    tags = [normalize_cuisine_name(tag) or tag for tag in rest.get("tags", [])]
    return cuisine == expected or expected in tags


def test_replan_fallback_parses_explicit_cuisine_constraint():
    delta = _fallback_replan_delta("我明确想吃湘菜。", {}, None)

    assert any(
        op["field"] == "cuisinePreference"
        and op["op"] == "replace_or_add_constraint"
        and op["value"] == ["中餐-湘菜"]
        for op in delta["operations"]
    )


def test_replan_explicit_hunan_changes_non_hunan_pick():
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

    assert data["mergedMealIntent"]["cuisinePreference"] == ["中餐-湘菜"]
    assert any(
        item["type"] == "cuisine_required"
        for item in data["mergedMealIntent"]["constraintProfile"]["hardConstraints"]
    )
    assert _is_cuisine(decision["topRecommendation"], "中餐-湘菜")
    if not _is_cuisine(base["topRecommendation"], "中餐-湘菜"):
        assert data["replanSummary"]["rankingChanged"] is True
        assert "菜系" in data["replanSummary"]["whyOriginalPickChanged"]

