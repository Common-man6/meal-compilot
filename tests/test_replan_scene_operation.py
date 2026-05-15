# -*- coding: utf-8 -*-
import os

os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.replan import _fallback_replan_delta


client = TestClient(app)


def test_replan_fallback_creates_scene_replace_operation():
    delta = _fallback_replan_delta("改成约会场景。", {"scene": "casual"}, None)

    assert any(
        op.get("op") == "replace_value"
        and op.get("field") == "scene"
        and op.get("value") == "date"
        for op in delta["operations"]
    )


def test_replan_changes_casual_scene_to_date():
    base_input = "随便吃点。"
    base = client.post("/api/decide", json={"userInput": base_input, "selectedTags": []}).json()

    response = client.post(
        "/api/replan",
        json={
            "baseUserInput": base_input,
            "selectedTags": [],
            "decisionStyle": "balanced",
            "changeInput": "改成约会场景。",
            "baseMealIntent": base["mealIntent"],
            "baseDecisionResult": base,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert any(
        op.get("op") == "replace_value"
        and op.get("field") == "scene"
        and op.get("value") == "date"
        for op in data["intentDelta"]["operations"]
    )
    assert data["mergedMealIntent"]["scene"] == "date"
    assert data["mergedMealIntent"]["sceneLabel"] == "约会"
    assert data["decisionResult"]["finalDecision"]
