# -*- coding: utf-8 -*-
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("LLM_MODE", "rule_only")

from fastapi.testclient import TestClient

from app import app
from scripts.check_data_quality import analyze, is_bad_dish_name


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "restaurants.json")
BAD_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]
RESIDUE_TERMS = ["味研所", "食验室", "研究所", "实验室", "料理局", "味觉工厂"]
LABEL_TERMS = [
    "高价餐厅", "低价小馆", "网红店", "宝藏店", "高端味道店", "排队味道店",
    "性价比餐厅", "约会餐厅", "商务餐厅", "川菜店",
]
NUMERIC_SUFFIX_RE = re.compile(r"[\u4e00-\u9fffA-Za-z·]+[0-9]{2,}$")


with open(DATA_PATH, "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def _name(restaurant):
    return restaurant.get("restaurantName") or restaurant.get("name") or ""


def test_restaurant_names_have_no_generator_residue():
    names = [_name(r) for r in RESTAURANTS]
    assert len(names) == len(set(names))
    for restaurant in RESTAURANTS:
        name = _name(restaurant)
        assert name
        assert not NUMERIC_SUFFIX_RE.search(name), f"{restaurant.get('id')} has numeric suffix: {name}"
        assert not any(ch in name for ch in BAD_CHARS), f"{restaurant.get('id')} has mojibake: {name}"
        assert not any(term in name for term in RESIDUE_TERMS), f"{restaurant.get('id')} has residue: {name}"
        assert not any(term in name for term in LABEL_TERMS), f"{restaurant.get('id')} has label-like name: {name}"
        assert 2 <= len(re.findall(r"[\u4e00-\u9fff]", name)) <= 14


def test_reviews_do_not_contain_old_name_or_template_residue():
    for restaurant in RESTAURANTS:
        current_name = _name(restaurant)
        for review in restaurant.get("reviews", []) or []:
            content = review.get("content", "")
            assert not any(ch in content for ch in BAD_CHARS)
            assert not any(term in content for term in RESIDUE_TERMS)
            assert "这是一条合成评论" not in content
            assert "真实平台" not in content
            if content.startswith(current_name):
                continue
            assert not NUMERIC_SUFFIX_RE.search(content[:20])


def test_dish_names_still_clean_after_name_repair():
    for restaurant in RESTAURANTS:
        seen = set()
        for dish in restaurant.get("dishes", []) or []:
            dish_name = dish.get("dishName") or dish.get("name") or ""
            assert dish_name not in seen
            seen.add(dish_name)
            assert not is_bad_dish_name(dish_name)
            assert not any(ch in dish_name for ch in BAD_CHARS)


def test_quality_script_reports_no_hard_name_or_review_errors():
    metrics = analyze(RESTAURANTS)
    assert metrics["restaurant_name_quality"]["hard_errors"] == 0
    assert metrics["review_quality"]["hard_errors"] == 0
    assert metrics["wait_profile_quality"]["hard_errors"] == 0
    assert metrics["answer_fields"] == []


def test_api_decide_and_tags_still_work():
    client = TestClient(app)
    tags_response = client.get("/api/tags")
    assert tags_response.status_code == 200

    decide_response = client.post(
        "/api/decide",
        json={"userInput": "一个人吃，多贵都没关系，好吃就行，不排队。", "selectedTags": []},
    )
    assert decide_response.status_code == 200
    data = decide_response.json()
    assert data.get("topRecommendation")
    assert data.get("decisionRanking")
    assert data.get("finalDecision")
