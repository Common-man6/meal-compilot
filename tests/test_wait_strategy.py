# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.wait_strategy import DATA_NOTE, generate_wait_strategy_advice


def _restaurant(wait_cause, wait=50, taste=4.7, consistency=4.6, hype="low", **profile):
    wait_profile = {
        "estimatedWaitMinutes": wait,
        "queueRisk": "high" if wait >= 35 else "medium" if wait >= 15 else "low",
        "waitCause": wait_cause,
        "onlineQueueSupported": False,
        "reservationSupported": False,
        "offPeakWaitMinutes": max(0, int(wait * 0.5)),
        "suggestedQueueLeadMinutes": max(0, wait - int(wait * 0.5)),
    }
    wait_profile.update(profile)
    return {
        "id": "r-test",
        "restaurantId": "r-test",
        "name": "测试餐厅",
        "restaurantName": "测试餐厅",
        "tasteScore": taste,
        "consistencyScore": consistency,
        "influencerHypeRisk": hype,
        "waitingRisk": wait_profile["queueRisk"],
        "queueInfo": {
            "estimatedWaitMinutes": wait_profile["estimatedWaitMinutes"],
            "queueRisk": wait_profile["queueRisk"],
            "onlineQueueAvailable": wait_profile["onlineQueueSupported"],
        },
        "waitProfile": wait_profile,
    }


def _advice_for(restaurant, plan_b=True):
    plan_b_obj = {"restaurant": {"id": "r-b", "name": "备选餐厅"}} if plan_b else None
    return generate_wait_strategy_advice(
        top_recommendation={"restaurantId": restaurant["id"], "restaurantName": restaurant["name"]},
        meal_intent={"avoidRisks": ["long_queue"], "waitToleranceMinutes": 15},
        wait_worth_advice={"maxSuggestedWaitMinutes": 20},
        plan_b=plan_b_obj,
        decision_ranking=[{"restaurant": restaurant}],
    )


def test_taste_demand_wait_can_be_managed():
    advice = _advice_for(_restaurant("taste_demand", onlineQueueSupported=True))
    assert advice["decision"] in {"pre_queue", "off_peak", "reserve"}
    assert "味道稳定" in advice["reason"] or "复购" in advice["reason"]
    assert "不是单纯网红" in advice["reason"]
    assert "不推荐" not in advice["reason"]


def test_influencer_hype_wait_switches_or_avoids():
    advice = _advice_for(_restaurant("influencer_hype", taste=4.0, consistency=3.9, hype="high"))
    assert advice["decision"] in {"avoid", "switch_plan_b"}
    assert "打卡热度" in advice["reason"]
    assert "口味稳定性不足" in advice["reason"]
    assert "长时间等待" in advice["action"]


def test_limited_seats_wait_suggests_off_peak_or_pre_queue():
    advice = _advice_for(_restaurant("limited_seats", offPeakWaitMinutes=18))
    assert advice["decision"] in {"off_peak", "pre_queue"}
    assert "座位少" in advice["reason"]
    assert "错峰" in advice["reason"] or "错峰" in advice["action"]


def test_peak_hour_wait_suggests_off_peak_when_lower():
    advice = _advice_for(_restaurant("peak_hour", wait=45, offPeakWaitMinutes=15))
    assert advice["decision"] == "off_peak"
    assert "高峰" in advice["reason"]
    assert "错峰" in advice["action"]


def test_service_slow_wait_switches_or_avoids():
    advice = _advice_for(_restaurant("service_slow", wait=45))
    assert advice["decision"] in {"switch_plan_b", "avoid"}
    assert "翻台慢" in advice["reason"] or "服务" in advice["reason"]
    assert "体验" in advice["reason"]


def test_wait_strategy_has_data_note_and_no_real_capability_claims():
    advice = _advice_for(_restaurant("taste_demand", onlineQueueSupported=True))
    assert advice["dataNote"] == DATA_NOTE
    text = "".join(str(v) for v in advice.values())
    forbidden = ["真实取号成功", "真实预约", "真实预测", "已为你取号", "预约成功"]
    assert not any(term in text for term in forbidden)


def test_decide_includes_wait_strategy_and_keeps_old_fields():
    client = TestClient(app)
    response = client.post(
        "/api/decide",
        json={"userInput": "一个人吃，多贵都没关系，好吃就行，不排队。", "selectedTags": []},
    )
    assert response.status_code == 200
    data = response.json()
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
        "evidenceCards",
        "dataDisclaimer",
    ]:
        assert field in data
    advice = data.get("waitStrategyAdvice")
    assert isinstance(advice, dict)
    assert advice.get("decision") in {"go_now", "pre_queue", "reserve", "off_peak", "switch_plan_b", "avoid", "unknown"}
    assert advice.get("dataNote") == DATA_NOTE
    waiting_evidence = data.get("evidenceCards", {}).get("waitingEvidence", [])
    assert isinstance(waiting_evidence, list)
    assert not any("真实取号成功" in str(item) or "真实预测" in str(item) for item in waiting_evidence)
