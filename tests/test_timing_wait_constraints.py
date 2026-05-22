# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from services.constraint_engine import build_constraint_profile, evaluate_candidate_feasibility
from services.intent_parser import parse_meal_intent
from services.wait_strategy import DATA_NOTE, generate_wait_strategy_advice


def _restaurant(wait_cause, wait=50, taste=4.7, consistency=4.6, hype="low", **profile):
    wait_profile = {
        "estimatedWaitMinutes": wait,
        "queueRisk": "high" if wait >= 35 else "medium" if wait >= 15 else "low",
        "waitCause": wait_cause,
        "onlineQueueSupported": False,
        "reservationSupported": False,
        "offPeakWaitMinutes": max(0, int(wait * 0.4)),
        "suggestedQueueLeadMinutes": max(0, wait - int(wait * 0.4)),
    }
    wait_profile.update(profile)
    return {
        "id": f"r-{wait_cause}",
        "restaurantId": f"r-{wait_cause}",
        "name": f"{wait_cause}测试店",
        "restaurantName": f"{wait_cause}测试店",
        "cuisine": "川菜",
        "avgPrice": 160,
        "priceTier": "premium",
        "tasteScore": taste,
        "ingredientScore": 4.5,
        "consistencyScore": consistency,
        "environmentScore": 4.0,
        "serviceScore": 4.0,
        "valueScore": 3.5,
        "influencerHypeRisk": hype,
        "waitingRisk": wait_profile["queueRisk"],
        "queueInfo": {
            "estimatedWaitMinutes": wait_profile["estimatedWaitMinutes"],
            "queueRisk": wait_profile["queueRisk"],
            "onlineQueueAvailable": wait_profile["onlineQueueSupported"],
        },
        "waitProfile": wait_profile,
        "recommendedDishes": [
            {"dishName": "招牌椒麻鸡", "spicyLevel": "medium", "avoidFor": []},
            {"dishName": "清炒时蔬", "spicyLevel": "none", "avoidFor": []},
        ],
    }


def _strategy(restaurant, meal_intent, plan_b=True):
    plan_b_obj = {"restaurant": {"id": "r-plan-b", "name": "稳妥备选店"}} if plan_b else None
    return generate_wait_strategy_advice(
        top_recommendation={"restaurantId": restaurant["id"], "restaurantName": restaurant["restaurantName"]},
        meal_intent=meal_intent,
        wait_worth_advice={"maxSuggestedWaitMinutes": 20},
        plan_b=plan_b_obj,
        decision_ranking=[{"restaurant": restaurant}],
    )


def test_eat_now_no_queue_makes_long_wait_risky_or_infeasible():
    intent = parse_meal_intent("现在就吃，好吃点，但不想排队。")
    intent["constraintProfile"] = build_constraint_profile(intent)
    restaurant = _restaurant("taste_demand", wait=50, onlineQueueSupported=True)

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    advice = _strategy(restaurant, intent)

    assert intent["diningTimingIntent"] == "eat_now"
    assert intent["timeFlexibility"] == "low"
    assert intent["queueMitigationAccepted"] is False
    assert feasibility["status"] in {"risky", "infeasible"}
    assert advice["decision"] in {"switch_plan_b", "avoid", "go_now"}
    assert "现在" in advice["reason"] or "现在" in advice["action"]


def test_planned_taste_demand_wait_can_be_managed():
    intent = parse_meal_intent("周末想找一家特别好吃的店，贵点没关系，可以提前安排。")
    intent["waitToleranceMinutes"] = 20
    intent["avoidRisks"] = ["long_queue"]
    intent["constraintProfile"] = build_constraint_profile(intent)
    restaurant = _restaurant("taste_demand", wait=50, onlineQueueSupported=True)

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    advice = _strategy(restaurant, intent)

    assert intent["diningTimingIntent"] == "planned"
    assert intent["timeFlexibility"] == "high"
    assert intent["queueMitigationAccepted"] is True
    assert feasibility["status"] != "infeasible"
    assert advice["decision"] in {"pre_queue", "reserve", "off_peak"}
    assert "提前" in advice["action"] or "错峰" in advice["action"] or "预约" in advice["action"]


def test_flexible_save_for_later_does_not_one_vote_veto_wait():
    intent = parse_meal_intent("先看看有没有值得周末去吃的店，不急。")
    intent["waitToleranceMinutes"] = 20
    intent["avoidRisks"] = ["long_queue"]
    intent["constraintProfile"] = build_constraint_profile(intent)
    restaurant = _restaurant("limited_seats", wait=45, offPeakWaitMinutes=15)

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    advice = _strategy(restaurant, intent)

    assert intent["diningTimingIntent"] in {"flexible", "planned"}
    assert intent["timeFlexibility"] == "high"
    assert feasibility["status"] != "infeasible"
    assert advice["decision"] in {"pre_queue", "reserve", "off_peak"}


def test_later_today_with_pre_queue_suggests_mitigation():
    intent = parse_meal_intent("今晚想吃一家好点的，可以提前取号。")
    intent["waitToleranceMinutes"] = 20
    intent["avoidRisks"] = ["long_queue"]
    restaurant = _restaurant("peak_hour", wait=40, onlineQueueSupported=True, offPeakWaitMinutes=12)

    advice = _strategy(restaurant, intent)

    assert intent["diningTimingIntent"] == "later_today"
    assert intent["queueMitigationAccepted"] is True
    assert advice["decision"] in {"pre_queue", "reserve", "off_peak"}
    assert "提前" in advice["action"] or "错峰" in advice["action"] or "预约" in advice["action"]


def test_no_queue_without_time_does_not_default_to_eat_now():
    intent = parse_meal_intent("一个人吃，多贵都没关系，好吃就行，不排队。")

    assert intent["diningTimingIntent"] == "unknown"
    assert intent["timeFlexibility"] == "low"
    assert intent["queueMitigationAccepted"] is False


def test_influencer_hype_wait_is_not_released_by_planning_context():
    intent = parse_meal_intent("我只关心味道，不想去网红店。")
    intent.update({
        "diningTimingIntent": "planned",
        "timeFlexibility": "high",
        "queueMitigationAccepted": True,
        "waitToleranceMinutes": 20,
        "avoidRisks": list(set(intent.get("avoidRisks", []) + ["long_queue", "influencer_hype"])),
    })
    intent["constraintProfile"] = build_constraint_profile(intent)
    restaurant = _restaurant("influencer_hype", wait=50, taste=4.0, consistency=3.8, hype="high")

    feasibility = evaluate_candidate_feasibility(restaurant, intent)
    advice = _strategy(restaurant, intent)

    assert feasibility["status"] in {"risky", "infeasible"}
    assert advice["decision"] in {"avoid", "switch_plan_b"}
    assert "打卡热度" in advice["reason"]


def test_decide_exposes_timing_fields_and_keeps_old_contract():
    client = TestClient(app)
    response = client.post(
        "/api/decide",
        json={"userInput": "周末想找一家特别好吃的店，贵点没关系，可以提前安排。", "selectedTags": []},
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
        "dataDisclaimer",
    ]:
        assert field in data
    assert data["mealIntent"]["diningTimingIntent"] == "planned"
    assert data["mealIntent"]["timeFlexibility"] == "high"
    assert data["mealIntent"]["queueMitigationAccepted"] is True
    assert data["waitStrategyAdvice"]["dataNote"] == DATA_NOTE
    text = str(data["waitStrategyAdvice"])
    assert "真实取号" not in text
    assert "真实预约" not in text
    assert "真实预测" not in text


# ============================================================
# P2: "值得等"时间灵活性解析
# ============================================================

def test_worth_waiting_sets_high_wait_tolerance():
    """'值得等'应设置较高的等待容忍度，而非触发距离上限。"""
    intent = parse_meal_intent("找一家值得等的店，好吃就行。")

    # 应有较高等待容忍
    assert intent["waitToleranceMinutes"] is None or intent["waitToleranceMinutes"] >= 30
    # 不应触发不想排队的规避
    assert "long_queue" not in intent.get("avoidRisks", [])


def test_worth_waiting_queue_sets_patient_tolerance():
    """'值得排队'应设置高等待容忍并移除 long_queue 规避。"""
    intent = parse_meal_intent("有一家值得排队的店，推荐一下。")

    assert intent["waitToleranceMinutes"] is None or intent["waitToleranceMinutes"] >= 30
    assert "long_queue" not in intent.get("avoidRisks", [])


def test_worth_waiting_does_not_set_distance_constraint():
    """'值得等'不应触发距离约束或 distanceConcerned。"""
    intent = parse_meal_intent("值得等的好吃的店。")

    assert intent.get("distanceConcerned") is not True
    assert intent.get("distanceToleranceMinutes") is None


def test_worth_going_sets_distance_tolerance_but_not_wait():
    """'值得去/值得跑'应设置距离容忍，但不影响等待。"""
    intent = parse_meal_intent("值得跑远去吃的好店。")

    # 应设置较高的距离容忍
    assert intent.get("distanceToleranceMinutes") is not None
    assert intent.get("distanceToleranceMinutes", 0) >= 30
    assert intent.get("distanceConcerned") is False


def test_worth_waiting_timing_is_flexible():
    """'值得等'应推断为 flexible 时间意图和 high 灵活度。"""
    intent = parse_meal_intent("值得等的一家店，不着急。")

    assert intent["diningTimingIntent"] in {"flexible", "planned", "unknown"}
    if intent["diningTimingIntent"] == "flexible":
        assert intent["timeFlexibility"] == "high"
        assert intent["queueMitigationAccepted"] is True


def test_worth_waiting_feasibility_is_not_infeasible():
    """'值得等'场景下，中等等待时间餐厅不应被判定为 infeasible。"""
    restaurant = _restaurant("taste_demand", wait=40, taste=4.8, consistency=4.6)
    intent = parse_meal_intent("值得等的好吃的店，不着急。")
    intent["constraintProfile"] = build_constraint_profile(intent)

    feasibility = evaluate_candidate_feasibility(restaurant, intent)

    assert feasibility["status"] != "infeasible"
