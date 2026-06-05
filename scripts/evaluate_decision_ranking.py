# -*- coding: utf-8 -*-
"""Offline proxy evaluation for platform ranking vs decision ranking.

This script intentionally uses observable synthetic fields only. It does not
use hidden labels, real platform data, or real consumer outcomes.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.intent_parser import parse_meal_intent
from services.scorer import rank_restaurants
from services.weight_profile import build_weight_profile


QUERIES = [
    "约会，环境安静一点，人均150以内，不想排太久",
    "只看味道，服务差一点可以接受，别太贵",
    "朋友聚餐，预算100左右，可以排队但不能踩雷",
    "不想去网红店，想找本地人常去的小馆",
    "带小孩，别太辣，距离近一点",
    "现在就吃，不想排队，帮我直接拍板",
    "想吃火锅，别给我只适合拍照的店",
]


def load_restaurants() -> list[dict]:
    path = ROOT / "data" / "restaurants.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f).get("restaurants", [])


def proxy_relevance(restaurant: dict, meal_intent: dict) -> float:
    """Observable synthetic proxy, not real-world relevance."""
    score = 0.0
    priority = set(meal_intent.get("priorityAspects", []) or [])

    if "taste" in priority:
        score += float(restaurant.get("tasteScore", 0.0)) * 0.35
        score += float(restaurant.get("ingredientScore", 0.0)) * 0.20
        score += float(restaurant.get("consistencyScore", 0.0)) * 0.15
    elif "environment" in priority:
        score += float(restaurant.get("environmentScore", 0.0)) * 0.35
        score += float(restaurant.get("serviceScore", 0.0)) * 0.15
        score += float(restaurant.get("tasteScore", 0.0)) * 0.20
    else:
        score += float(restaurant.get("tasteScore", 0.0)) * 0.25
        score += float(restaurant.get("consistencyScore", 0.0)) * 0.20
        score += float(restaurant.get("valueScore", 0.0)) * 0.15

    budget_max = meal_intent.get("budgetMax")
    if budget_max is not None:
        score += 0.6 if float(restaurant.get("avgPrice", 0)) <= float(budget_max) else -0.6

    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    wait_min = float((restaurant.get("queueInfo") or {}).get("estimatedWaitMinutes", 0))
    if wait_tolerance is not None:
        score += 0.5 if wait_min <= float(wait_tolerance) else -0.5

    risk_penalty = {
        "none": 0.0,
        "low": 0.15,
        "medium": 0.35,
        "high": 0.65,
    }
    score -= risk_penalty.get(str(restaurant.get("fakeReviewRisk", "none")), 0.2)
    score -= risk_penalty.get(str(restaurant.get("influencerHypeRisk", "none")), 0.2)
    score -= risk_penalty.get(str(restaurant.get("preparedFoodRisk", "none")), 0.2)
    return round(score, 4)


def dcg(values: list[float]) -> float:
    return sum(value / math.log2(idx + 2) for idx, value in enumerate(values))


def ndcg_at_k(ranked_ids: list[str], relevance: dict[str, float], k: int = 5) -> float:
    actual = [relevance.get(rid, 0.0) for rid in ranked_ids[:k]]
    ideal = sorted(relevance.values(), reverse=True)[:k]
    ideal_dcg = dcg(ideal)
    if ideal_dcg <= 0:
        return 0.0
    return round(dcg(actual) / ideal_dcg, 4)


def hit_at_k(ranked_ids: list[str], ideal_ids: set[str], k: int = 5) -> float:
    return 1.0 if any(rid in ideal_ids for rid in ranked_ids[:k]) else 0.0


def fake_avoid_at_k(rows: list[dict], k: int = 5) -> float:
    top = rows[:k]
    if not top:
        return 0.0
    safe = [
        row for row in top
        if row["restaurant"].get("fakeReviewRisk") != "high"
    ]
    return round(len(safe) / float(len(top)), 4)


def middle_score_discovery_at_k(rows: list[dict], k: int = 5) -> float:
    top = rows[:k]
    if not top:
        return 0.0
    found = [
        row for row in top
        if float(row["restaurant"].get("platformRating", 0.0)) < 4.5
        and (
            float(row["restaurant"].get("tasteScore", 0.0))
            + float(row["restaurant"].get("consistencyScore", 0.0))
        ) / 2.0 >= 4.2
    ]
    return round(len(found) / float(len(top)), 4)


def evaluate() -> dict[str, Any]:
    restaurants = load_restaurants()
    rows = []

    for query in QUERIES:
        meal_intent = parse_meal_intent(query, [])
        weights = build_weight_profile(meal_intent)
        ranked = rank_restaurants(restaurants, meal_intent, weights)
        platform = ranked["platformRanking"]
        decision = ranked["decisionRanking"]

        relevance = {
            restaurant["id"]: proxy_relevance(restaurant, meal_intent)
            for restaurant in restaurants
        }
        cutoff = sorted(relevance.values(), reverse=True)[max(0, int(len(relevance) * 0.2) - 1)]
        ideal_ids = {rid for rid, value in relevance.items() if value >= cutoff}

        platform_ids = [row["restaurant"]["id"] for row in platform]
        decision_ids = [row["restaurant"]["id"] for row in decision]

        rows.append({
            "query": query,
            "platform_hit_at_5": hit_at_k(platform_ids, ideal_ids, 5),
            "decision_hit_at_5": hit_at_k(decision_ids, ideal_ids, 5),
            "platform_ndcg_at_5": ndcg_at_k(platform_ids, relevance, 5),
            "decision_ndcg_at_5": ndcg_at_k(decision_ids, relevance, 5),
            "platform_fake_avoid_at_5": fake_avoid_at_k(platform, 5),
            "decision_fake_avoid_at_5": fake_avoid_at_k(decision, 5),
            "platform_middle_score_discovery_at_5": middle_score_discovery_at_k(platform, 5),
            "decision_middle_score_discovery_at_5": middle_score_discovery_at_k(decision, 5),
            "platform_top": [row["restaurant"]["name"] for row in platform[:5]],
            "decision_top": [row["restaurant"]["name"] for row in decision[:5]],
        })

    summary = {
        "query_count": len(rows),
        "platform_hit_at_5": round(mean(row["platform_hit_at_5"] for row in rows), 4),
        "decision_hit_at_5": round(mean(row["decision_hit_at_5"] for row in rows), 4),
        "platform_ndcg_at_5": round(mean(row["platform_ndcg_at_5"] for row in rows), 4),
        "decision_ndcg_at_5": round(mean(row["decision_ndcg_at_5"] for row in rows), 4),
        "platform_fake_avoid_at_5": round(mean(row["platform_fake_avoid_at_5"] for row in rows), 4),
        "decision_fake_avoid_at_5": round(mean(row["decision_fake_avoid_at_5"] for row in rows), 4),
        "platform_middle_score_discovery_at_5": round(mean(row["platform_middle_score_discovery_at_5"] for row in rows), 4),
        "decision_middle_score_discovery_at_5": round(mean(row["decision_middle_score_discovery_at_5"] for row in rows), 4),
    }
    return {
        "boundary": {
            "evaluation_type": "synthetic_proxy_evaluation",
            "uses_real_platform_data": False,
            "uses_hidden_labels": False,
            "proves_real_world_ranking_quality": False,
        },
        "summary": summary,
        "rows": rows,
    }


def write_report(report: dict[str, Any]) -> None:
    output_dir = ROOT / "outputs"
    output_dir.mkdir(exist_ok=True)
    json_path = output_dir / "decision_ranking_proxy_eval.json"
    md_path = output_dir / "decision_ranking_proxy_eval.md"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = report["summary"]
    lines = [
        "# Decision Ranking Proxy Evaluation",
        "",
        "Boundary: synthetic proxy evaluation only; no real platform data, no hidden labels, no real consumer outcomes.",
        "",
        "## Summary",
        "",
        "| Metric | Platform | Decision |",
        "| --- | ---: | ---: |",
        f"| Hit@5 | {summary['platform_hit_at_5']} | {summary['decision_hit_at_5']} |",
        f"| NDCG@5 | {summary['platform_ndcg_at_5']} | {summary['decision_ndcg_at_5']} |",
        f"| Fake Avoid@5 | {summary['platform_fake_avoid_at_5']} | {summary['decision_fake_avoid_at_5']} |",
        f"| Middle-score Discovery@5 | {summary['platform_middle_score_discovery_at_5']} | {summary['decision_middle_score_discovery_at_5']} |",
        "",
        "## Query Rows",
        "",
    ]
    for row in report["rows"]:
        lines.extend([
            f"### {row['query']}",
            "",
            f"- Platform NDCG@5: {row['platform_ndcg_at_5']}",
            f"- Decision NDCG@5: {row['decision_ndcg_at_5']}",
            f"- Platform Top5: {', '.join(row['platform_top'])}",
            f"- Decision Top5: {', '.join(row['decision_top'])}",
            "",
        ])
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print("Wrote", json_path)
    print("Wrote", md_path)


def main() -> None:
    report = evaluate()
    write_report(report)


if __name__ == "__main__":
    main()
