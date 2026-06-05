# -*- coding: utf-8 -*-
import json
import os
import sys
from copy import deepcopy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.evidence_retriever import retrieve_evidence_reviews
from services.intent_parser import parse_meal_intent
from services.scorer import rank_restaurants
from services.weight_profile import build_weight_profile


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(DATA_DIR, "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])


def test_retrieve_evidence_reviews_not_empty():
    meal_intent = parse_meal_intent("约会，环境安静一点，人均150以内", [])
    restaurant = next(r for r in RESTAURANTS if r.get("reviews"))

    evidence = retrieve_evidence_reviews(
        restaurant,
        meal_intent,
        query="约会 环境 安静",
        limit=3,
    )

    assert evidence
    assert len(evidence) <= 3
    assert evidence[0]["source"] == "synthetic_review"
    assert evidence[0]["rankingBoundary"] == "explanation_only_not_used_for_score"
    assert evidence[0]["evidenceText"]


def test_retrieve_evidence_reviews_does_not_mutate_ranking():
    meal_intent = parse_meal_intent("只看味道，服务差一点可以接受", [])
    weights = build_weight_profile(meal_intent)
    restaurants_before = deepcopy(RESTAURANTS)

    before = rank_restaurants(restaurants_before, meal_intent, weights)
    top_restaurant = before["decisionRanking"][0]["restaurant"]

    retrieve_evidence_reviews(top_restaurant, meal_intent, query="味道", limit=5)

    after = rank_restaurants(restaurants_before, meal_intent, weights)

    before_ids = [row["restaurant"]["id"] for row in before["decisionRanking"][:5]]
    after_ids = [row["restaurant"]["id"] for row in after["decisionRanking"][:5]]
    before_scores = [row["score"] for row in before["decisionRanking"][:5]]
    after_scores = [row["score"] for row in after["decisionRanking"][:5]]

    assert before_ids == after_ids
    assert before_scores == after_scores
