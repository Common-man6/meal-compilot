# -*- coding: utf-8 -*-
import json
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app import app
from services import llm_interface


OLD_BUDGET_WARNING = "budgetMax 非数字: None，回退 200"


def _mock_llm_client(raw_content: str) -> MagicMock:
    response = MagicMock()
    response.choices = [MagicMock()]
    response.choices[0].message.content = raw_content

    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=response)
    return client


def _post_decide_with_raw_llm(raw_content: str, user_input: str = "约会，环境安静点") -> dict:
    llm_interface._intent_cache.clear()
    client = _mock_llm_client(raw_content)

    with patch("services.llm_interface.LLM_AVAILABLE", True), \
         patch("services.llm_interface._LLM_MODE", "intent_only"), \
         patch("services.llm_interface.get_llm_client", return_value=client), \
         patch("services.agent._agent.llm_available", True), \
         patch("services.agent._agent.llm_mode", "intent_only"):
        response = TestClient(app).post(
            "/api/decide",
            json={"userInput": user_input, "selectedTags": []},
        )

    assert response.status_code == 200
    return response.json()


def _json_payload(**overrides) -> str:
    payload = {
        "scene": "date",
        "budgetMax": None,
        "partySize": 2,
        "cuisinePreference": [],
        "dietConstraints": [],
        "priorityAspects": ["taste", "environment"],
        "toleratedWeaknesses": [],
        "avoidRisks": [],
        "waitToleranceMinutes": None,
        "distanceToleranceMinutes": None,
        "photoNeed": "nice_to_have",
        "riskTolerance": "low",
        "needsDishAdvice": True,
        "needsPlanB": True,
        "needsPackageAdvice": False,
        "wantsLocal": False,
        "locationPreference": None,
        "distanceConcerned": False,
        "conflictPoints": [],
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def _parse_intent_trace(result: dict) -> dict:
    traces = [t for t in result.get("agentTrace", []) if t.get("step") == "parse_intent"]
    assert traces, "agentTrace should include parse_intent"
    return traces[0]


def _assert_no_legacy_fallback(result: dict) -> None:
    warnings_text = "\n".join(result.get("llmWarnings", []))
    assert OLD_BUDGET_WARNING not in warnings_text
    assert "回退 200" not in warnings_text
    assert "budgetMax 非数字: None" not in warnings_text
    assert "LLM 画像解析输出严重异常" not in warnings_text

    trace = _parse_intent_trace(result)
    assert trace.get("fallback") is not True
    assert trace.get("fallback") != "rule"
    assert trace.get("fallbackReason") is None
    assert "LLM 输出严重异常" not in trace.get("detail", "")


def test_api_decide_llm_budget_null_keeps_none_without_fallback():
    result = _post_decide_with_raw_llm(_json_payload(budgetMax=None))

    assert result["mealIntent"]["budgetMax"] is None
    assert "intent_parsing" in result["llmUsedFor"]
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_wait_null_keeps_none_without_fallback():
    result = _post_decide_with_raw_llm(_json_payload(waitToleranceMinutes=None))

    assert result["mealIntent"]["waitToleranceMinutes"] is None
    assert "intent_parsing" in result["llmUsedFor"]
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_distance_null_keeps_none_without_fallback():
    result = _post_decide_with_raw_llm(_json_payload(distanceToleranceMinutes=None))

    assert result["mealIntent"]["distanceToleranceMinutes"] is None
    assert "intent_parsing" in result["llmUsedFor"]
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_missing_budget_fills_none_without_fallback():
    payload = json.loads(_json_payload())
    payload.pop("budgetMax")

    result = _post_decide_with_raw_llm(json.dumps(payload, ensure_ascii=False))

    assert result["mealIntent"]["budgetMax"] is None
    assert "intent_parsing" in result["llmUsedFor"]
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_budget_numeric_string_converts_to_int():
    result = _post_decide_with_raw_llm(_json_payload(budgetMax="150"))

    assert result["mealIntent"]["budgetMax"] == 150
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_budget_text_with_number_converts_to_int():
    result = _post_decide_with_raw_llm(_json_payload(budgetMax="人均150以内"))

    assert result["mealIntent"]["budgetMax"] == 150
    _assert_no_legacy_fallback(result)


def test_api_decide_llm_budget_free_text_becomes_none_without_fallback():
    result = _post_decide_with_raw_llm(_json_payload(budgetMax="随便"))

    assert result["mealIntent"]["budgetMax"] is None
    assert any("budgetMax" in warning for warning in result["llmWarnings"])
    _assert_no_legacy_fallback(result)


def test_api_decide_non_json_llm_output_falls_back_to_rule():
    result = _post_decide_with_raw_llm("今天想吃点好的，但我不输出 JSON")

    assert result["aiMode"] == "rule"
    assert result["llmParsed"] is False
    assert "intent_parsing" not in result["llmUsedFor"]
    assert result["decisionRanking"]
    trace = _parse_intent_trace(result)
    assert trace.get("fallback") is True
    assert trace.get("fallbackReason")


def test_api_decide_agent_merge_does_not_treat_none_as_invalid():
    result = _post_decide_with_raw_llm(
        _json_payload(
            budgetMax=None,
            waitToleranceMinutes=None,
            distanceToleranceMinutes=None,
        )
    )

    assert result["mealIntent"]["budgetMax"] is None
    assert result["mealIntent"]["waitToleranceMinutes"] is None
    assert result["mealIntent"]["distanceToleranceMinutes"] is None
    assert result["llmParsed"] is True
    _assert_no_legacy_fallback(result)


def test_api_decide_existing_fields_still_present_with_llm_intent():
    result = _post_decide_with_raw_llm(_json_payload(budgetMax=None))

    expected_fields = [
        "mealIntent", "weightProfile", "platformRanking", "decisionRanking",
        "topRecommendation", "downgradedHighScoreShops", "whyRankingChanged",
        "dishAdvice", "planB", "decisionReview", "explanation",
        "agentTrace", "llmUsed", "llmParsed", "aiMode", "llmUsedFor",
        "llmWarnings", "llmExplanation", "timing", "dataDisclaimer",
        "counterfactualExplanations", "finalDecision", "waitWorthAdvice",
        "evidenceCards", "decisionStyleApplied", "groupCompromise",
    ]
    missing = [field for field in expected_fields if field not in result]
    assert not missing
