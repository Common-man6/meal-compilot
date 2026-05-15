# -*- coding: utf-8 -*-
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from scripts.check_data_quality import analyze, is_bad_dish_name


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "restaurants.json")


with open(DATA_PATH, "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def test_enhanced_data_loads_and_ids_unique():
    assert len(RESTAURANTS) >= 180
    ids = [r["id"] for r in RESTAURANTS]
    assert len(ids) == len(set(ids))
    assert all(r.get("restaurantId") == r.get("id") for r in RESTAURANTS)


def test_reviews_are_rich_and_not_repetitive():
    reviews = [rv for r in RESTAURANTS for rv in r.get("reviews", [])]
    contents = [rv.get("content", "") for rv in reviews]
    assert all(8 <= len(r.get("reviews", [])) <= 15 for r in RESTAURANTS)
    assert all(rv.get("aspects") for rv in reviews)
    assert all(rv.get("sentiment") in {"positive", "neutral", "negative"} for rv in reviews)
    assert all(rv.get("evidenceSpan") for rv in reviews)
    duplicate_ratio = (len(contents) - len(set(contents))) / max(1, len(contents))
    assert duplicate_ratio <= 0.05
    aspect_counts = Counter(a for rv in reviews for a in rv.get("aspects", []))
    for aspect in ["taste", "dish", "environment", "wait", "price", "photo"]:
        assert aspect_counts[aspect] > 0


def test_dishes_have_decision_fields():
    for r in RESTAURANTS:
        dishes = r.get("dishes", [])
        assert len(dishes) >= 5
        assert r.get("recommendedDishes")
        assert r.get("riskyDishes")
        assert any(d.get("spicyLevel") in {"none", "mild"} for d in dishes)
        for d in dishes:
            assert d.get("dishName")
            assert isinstance(d.get("price"), (int, float))
            assert d.get("spicyLevel") in {"none", "mild", "medium", "hot"}
            assert isinstance(d.get("recommendedFor"), list)
            assert isinstance(d.get("avoidFor"), list)
            assert d.get("dishEvidence")


def test_dish_names_are_menu_like_and_unique_per_restaurant():
    for r in RESTAURANTS:
        names = []
        for d in r.get("dishes", []):
            name = d.get("dishName") or d.get("name") or ""
            names.append(name)
            assert not is_bad_dish_name(name), f"{r.get('id')} has bad dishName: {name}"
            assert not any(ch in name for ch in ["ä", "å", "ç", "æ", "Ã", "�"])
        assert len(names) == len(set(names)), f"{r.get('id')} has duplicate dishName"


def test_wait_group_and_scene_fields_exist():
    for r in RESTAURANTS:
        queue = r.get("queueInfo", {})
        assert queue.get("queueRisk") in {"low", "medium", "high"}
        assert isinstance(queue.get("estimatedWaitMinutes"), int)
        assert isinstance(queue.get("maxWorthWaitMinutes"), int)
        for field in [
            "noSpicyOptions", "vegetarianOptions", "kidFriendly",
            "groupTableAvailability", "noiseLevel", "goodForDating",
            "goodForGroup", "goodForSolo", "goodForPhoto",
        ]:
            assert r.get(field) in {"low", "medium", "high"}
        assert isinstance(r.get("perPersonBudgetFit"), dict)


def test_no_answer_leakage_or_mojibake():
    metrics = analyze(RESTAURANTS)
    assert metrics["answer_fields"] == []
    assert metrics["bad_paths"] == []
    assert metrics["hardcoded_refs"] == []
    assert metrics["range_issues"] == []


def test_api_decide_works_with_enhanced_data(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rule_only")
    from fastapi.testclient import TestClient
    from app import app

    client = TestClient(app)
    resp = client.post(
        "/api/decide",
        json={"userInput": "四个人聚餐，一个不吃辣，一个想拍照，一个预算100，大家都不想排队", "selectedTags": []},
    )
    assert resp.status_code == 200
    data = resp.json()
    for field in ["mealIntent", "decisionRanking", "topRecommendation", "dishAdvice", "waitWorthAdvice", "evidenceCards", "planB"]:
        assert field in data
    assert data["dishAdvice"].get("recommendedDishes") is not None
    assert data["waitWorthAdvice"] is not None
    for group in ["recommendedDishes", "riskyDishes"]:
        for dish in data["dishAdvice"].get(group, []) or []:
            name = dish.get("dishName") or dish.get("name") or ""
            assert not is_bad_dish_name(name)


def test_typical_inputs_have_diverse_top_recommendations(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rule_only")
    from fastapi.testclient import TestClient
    from app import app

    inputs = [
        "约会，不想排队，环境安静点，味道不能翻车",
        "我只关心味道，服务差点没关系，不想去网红店",
        "想找适合拍照的店，环境要好，但菜不能难吃，人均200以内",
        "四个人聚餐，一个不吃辣，一个想拍照，一个预算100，大家都不想排队",
        "一个人吃，附近优先，快一点",
        "朋友聚餐，人均100，不要太吵",
        "想吃辣，环境无所谓，味道要好",
        "不想排队，预算80以内，随便吃点",
        "商务请客，环境安静，服务要稳",
        "想找隐藏宝藏店，不要网红",
    ]
    client = TestClient(app)
    top_ids = []
    for text in inputs:
        resp = client.post("/api/decide", json={"userInput": text, "selectedTags": []})
        assert resp.status_code == 200
        data = resp.json()
        top_ids.append(data["topRecommendation"]["restaurantId"])
        for field in ["finalDecision", "waitWorthAdvice", "dishAdvice"]:
            assert data.get(field) is not None
        assert "planB" in data
        if data["mealIntent"].get("needsPlanB"):
            assert data.get("planB") is not None
        route = data.get("decisionRoute") or {}
        seen = set()
        primary_id = (route.get("primary") or {}).get("restaurantId")
        if primary_id:
            seen.add(primary_id)
        for fallback in route.get("fallbacks", []) or []:
            rid = (fallback.get("restaurant") or {}).get("id")
            if rid:
                assert rid not in seen
                seen.add(rid)

    counts = Counter(top_ids)
    assert len(set(top_ids)) >= 5
    assert max(counts.values()) <= 3
