# -*- coding: utf-8 -*-
"""Lightweight review evidence retrieval for Meal Decision Copilot.

This module is intentionally explanation-only: retrieved reviews are returned
to support evidence cards and LLM grounding, but they must not change ranking
scores or candidate ordering.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any


ASPECT_ALIASES: dict[str, list[str]] = {
    "taste": ["taste", "good", "bad", "flavor"],
    "ingredient": ["ingredient", "fresh"],
    "consistency": ["consistent", "stable"],
    "environment": ["environment", "quiet", "date"],
    "service": ["service", "attitude"],
    "value": ["value", "price", "budget"],
    "photo": ["photo"],
    "waiting": ["wait", "queue"],
    "hygiene": ["hygiene", "clean"],
}


def tokenize_text(text: Any) -> list[str]:
    text = str(text or "").lower()
    ascii_tokens = re.findall(r"[a-z0-9_]+", text)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", text)
    cjk_bigrams = ["".join(cjk_chars[i : i + 2]) for i in range(max(0, len(cjk_chars) - 1))]
    cjk_trigrams = ["".join(cjk_chars[i : i + 3]) for i in range(max(0, len(cjk_chars) - 2))]
    return ascii_tokens + cjk_bigrams + cjk_trigrams


def build_evidence_query(meal_intent: dict, fallback_query: str = "") -> str:
    parts: list[str] = []
    if fallback_query:
        parts.append(fallback_query)

    for value in meal_intent.get("priorityAspects", []) or []:
        parts.append(str(value))
        parts.extend(ASPECT_ALIASES.get(str(value), []))

    for value in meal_intent.get("avoidRisks", []) or []:
        parts.append(str(value))
        parts.extend(ASPECT_ALIASES.get(str(value), []))

    for value in meal_intent.get("toleratedWeaknesses", []) or []:
        parts.append(str(value))
        parts.extend(ASPECT_ALIASES.get(str(value), []))

    scene = meal_intent.get("scene")
    if scene:
        parts.append(str(scene))
    return " ".join(parts)


def retrieve_evidence_reviews(
    restaurant: dict,
    meal_intent: dict,
    query: str = "",
    *,
    limit: int = 5,
    method: str = "bm25",
) -> list[dict]:
    """Return review snippets relevant to the current meal decision.

    The function reads only observable review fields from the restaurant object.
    It does not read hidden labels and does not write back to the restaurant.
    """
    reviews = restaurant.get("reviews", []) or []
    if not reviews:
        return []

    evidence_query = build_evidence_query(meal_intent, query)
    if method == "keyword":
        return _keyword_retrieval(restaurant, reviews, meal_intent, evidence_query, limit)
    return _bm25_retrieval(restaurant, reviews, meal_intent, evidence_query, limit)


def _keyword_retrieval(
    restaurant: dict,
    reviews: list[dict],
    meal_intent: dict,
    query: str,
    limit: int,
) -> list[dict]:
    query_tokens = tokenize_text(query)
    wanted_aspects = _wanted_aspects(meal_intent)

    def score(review: dict) -> float:
        text = _review_text(review)
        tokens = set(tokenize_text(text))
        value = float(len(tokens & set(query_tokens)))
        value += 1.2 * len(set(review.get("aspects", []) or []) & wanted_aspects)
        value += 0.4 if review.get("sentiment") == "positive" else 0.0
        value += 0.3 if review.get("sentiment") == "mixed" else 0.0
        return value

    ranked = sorted(reviews, key=score, reverse=True)
    return [_format_review(restaurant, review, "keyword", score(review), query_tokens) for review in ranked[:limit]]


def _bm25_retrieval(
    restaurant: dict,
    reviews: list[dict],
    meal_intent: dict,
    query: str,
    limit: int,
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict]:
    query_tokens = tokenize_text(query)
    if not query_tokens:
        return _keyword_retrieval(restaurant, reviews, meal_intent, query, limit)

    wanted_aspects = _wanted_aspects(meal_intent)
    doc_tokens = [tokenize_text(_review_text(review)) for review in reviews]
    doc_lengths = [len(tokens) for tokens in doc_tokens]
    avgdl = sum(doc_lengths) / float(len(doc_lengths) or 1)

    df: Counter[str] = Counter()
    for tokens in doc_tokens:
        df.update(set(tokens))
    total_docs = len(reviews)
    idf = {
        token: math.log(1.0 + (total_docs - freq + 0.5) / (freq + 0.5))
        for token, freq in df.items()
    }

    def score_at(index: int) -> float:
        tokens = doc_tokens[index]
        tf = Counter(tokens)
        length = doc_lengths[index] or 1
        value = 0.0
        for token in query_tokens:
            freq = tf.get(token, 0)
            if not freq:
                continue
            denom = freq + k1 * (1.0 - b + b * length / (avgdl or 1.0))
            value += idf.get(token, 0.0) * freq * (k1 + 1.0) / denom

        review = reviews[index]
        value += 0.45 * len(set(review.get("aspects", []) or []) & wanted_aspects)
        value += 0.15 if review.get("evidenceSpan") else 0.0
        return value

    scored = [(idx, score_at(idx)) for idx in range(len(reviews))]
    scored.sort(key=lambda row: row[1], reverse=True)
    return [
        _format_review(restaurant, reviews[idx], "bm25", score, query_tokens)
        for idx, score in scored[:limit]
    ]


def _wanted_aspects(meal_intent: dict) -> set[str]:
    wanted: set[str] = set()
    wanted.update(meal_intent.get("priorityAspects", []) or [])
    wanted.update(meal_intent.get("avoidRisks", []) or [])
    wanted.update(meal_intent.get("toleratedWeaknesses", []) or [])
    if "fake_reviews" in wanted:
        wanted.add("review_reliability")
    if "long_queue" in wanted:
        wanted.add("waiting")
    return {str(item) for item in wanted}


def _review_text(review: dict) -> str:
    return str(review.get("content") or review.get("text") or "")


def _format_review(
    restaurant: dict,
    review: dict,
    method: str,
    score: float,
    query_tokens: list[str],
) -> dict:
    text = _review_text(review)
    matched = _matched_terms(text, query_tokens)
    return {
        "restaurantId": restaurant.get("id", ""),
        "restaurantName": restaurant.get("name", ""),
        "reviewId": review.get("reviewId") or review.get("id") or "",
        "evidenceText": text,
        "evidenceSpan": review.get("evidenceSpan", ""),
        "sentiment": review.get("sentiment", ""),
        "aspects": list(review.get("aspects", []) or []),
        "matchedTerms": matched,
        "mentionedDishes": list(review.get("mentionedDishes", []) or []),
        "evidenceMethod": method,
        "evidenceScore": round(float(score), 4),
        "source": "synthetic_review",
        "rankingBoundary": "explanation_only_not_used_for_score",
    }


def _matched_terms(text: str, tokens: list[str]) -> list[str]:
    text = str(text or "").lower()
    matches = []
    for token in tokens:
        if token and token in text:
            matches.append(token)
    return list(dict.fromkeys(matches))[:8]
