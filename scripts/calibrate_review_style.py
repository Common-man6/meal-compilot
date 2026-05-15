# -*- coding: utf-8 -*-
"""Calibrate synthetic review style from an aspect-labeled reference CSV.

The calibration CSV is used only for aggregate statistics and abstract style
patterns. This script never copies reference review text, shop names, user ids,
or locations into the demo data.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRAIN = ROOT / "data" / "calibration" / "train.csv"
DEFAULT_DATA = ROOT / "data" / "restaurants.json"
DEFAULT_LEGACY_PROFILE = ROOT / "data" / "style_profiles" / "legacy_aspect_profile.json"
DEFAULT_MODERN_OVERLAY = ROOT / "data" / "style_profiles" / "modern_review_style_overlay.json"
DEFAULT_PROFILE = ROOT / "data" / "style_profiles" / "dining_review_style_profile.json"
DEFAULT_REPORT = ROOT / "docs" / "style_profile_report.md"
SEED = 20260512

SENTIMENT_MAP = {"1": "positive", "0": "neutral", "-1": "negative", "-2": "not_mentioned"}
ASPECT_GROUPS = {
    "food": ["Food#Taste", "Food#Portion", "Food#Appearance", "Food#Recommend"],
    "service": ["Service#Queue", "Service#Hospitality", "Service#Parking", "Service#Timely"],
    "price": ["Price#Level", "Price#Cost_effective", "Price#Discount"],
    "ambience": ["Ambience#Decoration", "Ambience#Noise", "Ambience#Space", "Ambience#Sanitary"],
    "location": ["Location#Transportation", "Location#Downtown", "Location#Easy_to_find"],
}
SYNTHETIC_ASPECT_TO_REFERENCE = {
    "taste": "Food#Taste",
    "dish": "Food#Recommend",
    "price": "Price#Cost_effective",
    "wait": "Service#Queue",
    "service": "Service#Hospitality",
    "environment": "Ambience#Decoration",
    "noise": "Ambience#Noise",
    "location": "Location#Transportation",
    "photo": "Food#Appearance",
}
USER_TYPES = {
    "taste": ["taste_first", "solo", "group"],
    "dish": ["taste_first", "group", "date"],
    "price": ["budget_sensitive", "group"],
    "wait": ["time_sensitive", "couple"],
    "service": ["business", "group"],
    "environment": ["couple", "business", "photo_lover"],
    "noise": ["couple", "business"],
    "location": ["solo", "time_sensitive"],
    "photo": ["photo_lover", "date"],
}
BAD_CHARS_RE = re.compile(r"[äåçæÃ�]")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
URL_RE = re.compile(r"https?://|www\.", re.I)
ADDRESS_HINT_RE = re.compile(r"(路|街|大道|广场|商场|地铁|楼|层|号)")


def read_calibration_rows(path: Path = DEFAULT_TRAIN) -> tuple[list[str], list[dict[str, str]]]:
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                rows = [dict(row) for row in reader]
                return list(reader.fieldnames or []), rows
        except UnicodeDecodeError as exc:
            last_error = exc
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        rows = [dict(row) for row in reader]
        return list(reader.fieldnames or []), rows
    if last_error:
        raise last_error
    return [], []


def percentile(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
    return int(ordered[idx])


def safe_ratio(part: int, total: int) -> float:
    return round(part / max(1, total), 4)


def build_style_profile(fields: list[str], rows: list[dict[str, str]]) -> dict[str, Any]:
    aspect_columns = [field for field in fields if "#" in field]
    reviews = [row.get("review", "") or "" for row in rows]
    lengths = [len(review) for review in reviews]
    star_counts = Counter(row.get("star", "unknown") for row in rows)

    aspect_mention_distribution = {}
    aspect_sentiment_distribution = {}
    for aspect in aspect_columns:
        counts = Counter(SENTIMENT_MAP.get(str(row.get(aspect, "")).strip(), "unknown") for row in rows)
        mentioned = len(rows) - counts.get("not_mentioned", 0)
        aspect_mention_distribution[aspect] = safe_ratio(mentioned, len(rows))
        aspect_sentiment_distribution[aspect] = {
            label: safe_ratio(counts.get(label, 0), len(rows))
            for label in ["positive", "neutral", "negative", "not_mentioned"]
        }

    group_distribution = {}
    for group, columns in ASPECT_GROUPS.items():
        mentioned = 0
        for row in rows:
            if any(str(row.get(column, "")).strip() != "-2" for column in columns):
                mentioned += 1
        group_distribution[group] = safe_ratio(mentioned, len(rows))

    aspect_count_dist: Counter[int] = Counter()
    cooccurrence: Counter[str] = Counter()
    combos_by_star: dict[str, Counter[str]] = defaultdict(Counter)
    combos_by_sentiment: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        mentioned_aspects = [
            aspect for aspect in aspect_columns
            if str(row.get(aspect, "")).strip() != "-2"
        ]
        aspect_count_dist[len(mentioned_aspects)] += 1
        for i, left in enumerate(mentioned_aspects):
            for right in mentioned_aspects[i + 1:]:
                cooccurrence[f"{left} + {right}"] += 1
        combo = " + ".join(mentioned_aspects[:4]) if mentioned_aspects else "none"
        combos_by_star[str(row.get("star", "unknown"))][combo] += 1
        for aspect in mentioned_aspects:
            label = SENTIMENT_MAP.get(str(row.get(aspect, "")).strip(), "unknown")
            combos_by_sentiment[label][combo] += 1

    return {
        "source": "data/calibration/train.csv",
        "sourceRole": "aspect_distribution_calibration_source",
        "usageBoundary": (
            "Aggregate style calibration only. No raw review text, shop name, user id, "
            "address, phone, or link is copied into synthetic demo data."
        ),
        "rowCount": len(rows),
        "fields": fields,
        "starDistribution": {
            star: {"count": count, "ratio": safe_ratio(count, len(rows))}
            for star, count in sorted(star_counts.items())
        },
        "reviewLengthProfile": {
            "average": round(mean(lengths), 2) if lengths else 0,
            "median": median(lengths) if lengths else 0,
            "p25": percentile(lengths, 0.25),
            "p75": percentile(lengths, 0.75),
            "min": min(lengths) if lengths else 0,
            "max": max(lengths) if lengths else 0,
            "shortRatio": safe_ratio(sum(1 for length in lengths if length < 160), len(lengths)),
            "mediumRatio": safe_ratio(sum(1 for length in lengths if 160 <= length <= 420), len(lengths)),
            "longRatio": safe_ratio(sum(1 for length in lengths if length > 420), len(lengths)),
        },
        "aspectMentionDistribution": aspect_mention_distribution,
        "broadAspectMentionDistribution": group_distribution,
        "aspectSentimentDistribution": aspect_sentiment_distribution,
        "notMentionedRatio": {
            aspect: aspect_sentiment_distribution[aspect]["not_mentioned"]
            for aspect in aspect_columns
        },
        "aspectCountPerReviewDistribution": {
            str(count): {"count": item_count, "ratio": safe_ratio(item_count, len(rows))}
            for count, item_count in sorted(aspect_count_dist.items())
        },
        "aspectCooccurrence": {
            pair: {"count": count, "ratio": safe_ratio(count, len(rows))}
            for pair, count in cooccurrence.most_common(60)
        },
        "commonAspectCombinationsByStar": {
            star: dict(counter.most_common(12))
            for star, counter in combos_by_star.items()
        },
        "commonAspectCombinationsBySentiment": {
            label: dict(counter.most_common(12))
            for label, counter in combos_by_sentiment.items()
        },
        "foodAspectPatterns": _food_patterns(),
        "serviceAspectPatterns": _service_patterns(),
        "priceAspectPatterns": _price_patterns(),
        "ambienceAspectPatterns": _ambience_patterns(),
        "locationAspectPatterns": _location_patterns(),
        "privacyScan": _privacy_scan(reviews),
        "generationGuidelines": [
            "High-star synthetic reviews may include one small drawback.",
            "Low-star synthetic reviews may still mention a concrete advantage.",
            "Most synthetic reviews should mention one or two aspects, not every aspect.",
            "Food taste can be frequent, while price and queue should appear only when relevant.",
            "Do not make every review about cost effectiveness.",
            "Do not make every popular restaurant review about waiting.",
            "Evidence spans must be copied from newly generated synthetic reviews only.",
            "Never copy reference review text or real-world names into restaurants.json.",
        ],
    }


def _food_patterns() -> dict[str, Any]:
    return {
        "Food#Taste": ["dish-specific taste judgment", "stability comparison", "seasoning intensity"],
        "Food#Portion": ["portion adequacy", "sharing suitability", "single-person burden"],
        "Food#Appearance": ["plating/photo impression", "appearance versus taste trade-off"],
        "Food#Recommend": ["signature dish recall", "avoid/reorder suggestion", "not-every-dish-is-safe"],
    }


def _service_patterns() -> dict[str, Any]:
    return {
        "Service#Queue": ["wait length", "queue tolerance", "off-peak or pre-queue advice"],
        "Service#Hospitality": ["attitude", "response speed", "business/date steadiness"],
        "Service#Parking": ["arrival friction", "nearby convenience"],
        "Service#Timely": ["serving speed", "turnover friction", "not suitable when rushed"],
    }


def _price_patterns() -> dict[str, Any]:
    return {
        "Price#Level": ["expensive/affordable as context, not always a recommendation reason"],
        "Price#Cost_effective": ["value only when user is price-sensitive"],
        "Price#Discount": ["package or promotion as secondary information"],
    }


def _ambience_patterns() -> dict[str, Any]:
    return {
        "Ambience#Decoration": ["decoration style", "date/photo/business fit"],
        "Ambience#Noise": ["quiet/noisy trade-off", "group versus date tension"],
        "Ambience#Space": ["table spacing", "group capacity", "crowding"],
        "Ambience#Sanitary": ["cleanliness as hard risk when negative"],
    }


def _location_patterns() -> dict[str, Any]:
    return {
        "Location#Transportation": ["arrival convenience", "time cost"],
        "Location#Downtown": ["business area convenience and crowding"],
        "Location#Easy_to_find": ["easy/hard to find as friction"],
    }


def _privacy_scan(reviews: list[str]) -> dict[str, Any]:
    return {
        "emptyReviewCount": sum(1 for review in reviews if not review.strip()),
        "mojibakeLikeCount": sum(1 for review in reviews if BAD_CHARS_RE.search(review)),
        "phoneLikeCount": sum(1 for review in reviews if PHONE_RE.search(review)),
        "urlLikeCount": sum(1 for review in reviews if URL_RE.search(review)),
        "addressHintCount": sum(1 for review in reviews if ADDRESS_HINT_RE.search(review)),
        "note": "Counts are reported to guide privacy hygiene; none of these strings are copied.",
    }


def build_modern_review_style_overlay() -> dict[str, Any]:
    return {
        "source": "handcrafted_project_rules",
        "sourceRole": "modern_language_style_overlay",
        "usageBoundary": (
            "General contemporary local-life expression rules only. This overlay is not "
            "built from crawled modern reviews and contains no real review text."
        ),
        "languageStyle": {
            "tone": ["口语化", "短句", "轻微情绪表达", "有转折", "行动建议感"],
            "commonModernExpressions": [
                "不踩雷", "避雷", "出片", "打卡", "排队", "取号", "错峰",
                "套餐", "团购", "适合约会", "适合一人食", "适合朋友聚餐",
                "味道在线", "价格不便宜但有记忆点", "环境比味道更出彩",
                "不是网红那种虚热", "主要是菜做得稳",
            ],
            "avoidOveruse": [
                "每条都讲性价比",
                "每条都讲服务",
                "每条都像模板",
                "过度小红书化",
                "过度网络黑话",
            ],
            "bannedOverlyTrendyExpressions": ["绝绝子", "yyds", "狠狠爱了", "谁懂啊"],
        },
        "reviewMixRules": {
            "shortMediumLongMix": "短评、中评、长评混合；demo 合成评论以中短评为主。",
            "aspectCount": "多数评论只覆盖 1-2 个 aspect。",
            "balancedSentiment": "高分评论可带小缺点，中低分评论也可有亮点。",
            "priceMentionRule": "性价比只在价格敏感、预算友好、套餐场景中出现。",
            "queueMentionRule": "排队表达必须结合 waitCause，不把所有排队都写成网红。",
        },
        "waitCauseLanguage": {
            "taste_demand": ["不是网红那种虚热，主要是菜做得稳", "味道在线，所以高峰会排队"],
            "limited_seats": ["座位少会放大等位", "错峰会舒服很多"],
            "influencer_hype": ["打卡热度高，但要看味道是否撑得住", "不建议只为出片长等"],
            "peak_hour": ["高峰排队明显", "晚一点或错峰会轻松很多"],
            "service_slow": ["翻台节奏慢会影响体验", "赶时间不太建议硬等"],
            "unknown": ["到店前最好再确认排队状态"],
        },
    }


def write_profile(profile: dict[str, Any], path: Path = DEFAULT_PROFILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report(profile: dict[str, Any], path: Path = DEFAULT_REPORT, overlay: dict[str, Any] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 评论风格与 Aspect 分布校准报告",
        "",
        "## 数据来源说明",
        "",
        "- 输入文件：`data/calibration/train.csv`",
        "- 用途：仅用于统计评论长度、星级、aspect 提及和情感分布，并抽象生成风格规则。",
        "- 边界：不会复制真实评论原文、店名、用户信息、地址、电话或链接到最终 demo 数据。",
        "",
        "## 基础统计",
        "",
        f"- 行数：{profile['rowCount']}",
        f"- 字段数：{len(profile['fields'])}",
        f"- 平均评论长度：{profile['reviewLengthProfile']['average']}",
        f"- 中位数评论长度：{profile['reviewLengthProfile']['median']}",
        f"- P25 / P75：{profile['reviewLengthProfile']['p25']} / {profile['reviewLengthProfile']['p75']}",
        "",
        "## Star 分布",
        "",
        "| star | count | ratio |",
        "| --- | ---: | ---: |",
    ]
    for star, item in profile["starDistribution"].items():
        lines.append(f"| {star} | {item['count']} | {item['ratio']:.2%} |")

    lines.extend([
        "",
        "## Aspect 提及分布",
        "",
        "| aspect | mention ratio |",
        "| --- | ---: |",
    ])
    for aspect, ratio in sorted(profile["aspectMentionDistribution"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"| {aspect} | {ratio:.2%} |")

    lines.extend([
        "",
        "## 各 Aspect 情感分布",
        "",
        "| aspect | positive | neutral | negative | not mentioned |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for aspect, dist in profile["aspectSentimentDistribution"].items():
        lines.append(
            f"| {aspect} | {dist['positive']:.2%} | {dist['neutral']:.2%} | "
            f"{dist['negative']:.2%} | {dist['not_mentioned']:.2%} |"
        )

    lines.extend([
        "",
        "## 对合成数据生成的启发",
        "",
        "- 评论不应每条都覆盖所有方面，1-2 个 aspect 更自然。",
        "- 食物味道是高频证据，但服务、价格、环境、位置会穿插出现。",
        "- 高分评论可以带小缺点，低分评论也可以承认亮点。",
        "- 性价比和排队不应被机械地写进每条评论。",
        "- evidenceSpan 必须来自新生成的合成评论，而不是校准文件。",
        "",
        "## 隐私与原文不复制声明",
        "",
        "- 本报告不保存任何 `review` 原文样例。",
        "- `restaurants.json` 不并入 `train.csv` 原始评论。",
        "- 合成店名、评论、菜品仍为虚构 demo 数据，不代表真实消费建议。",
        "",
        "## 数据边界",
        "",
        "该校准只改善文本风格和 aspect 分布，不用于证明推荐准确率，也不代表真实平台数据接入。",
        "",
    ])
    overlay = overlay or build_modern_review_style_overlay()
    lines.extend(
        [
            "",
            "## Final Calibration Design",
            "",
            "- `train.csv` is treated as `aspect_distribution_calibration_source`.",
            "- It calibrates aspect mention probability, sentiment distribution, co-occurrence, and review structure only.",
            "- Modern wording comes from `modern_review_style_overlay.json`, a hand-written project rule set.",
            "- Final demo reviews are newly generated fictional comments based on synthetic restaurant fields.",
            "- No raw review text, real shop name, user id, phone, URL, or address is copied.",
            "",
            "## Modern Overlay Summary",
            "",
            f"- tone: {', '.join(overlay.get('languageStyle', {}).get('tone', []))}",
            f"- common expressions: {', '.join(overlay.get('languageStyle', {}).get('commonModernExpressions', [])[:12])}",
            f"- avoid overuse: {', '.join(overlay.get('languageStyle', {}).get('avoidOveruse', []))}",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def load_style_profile_or_default(path: Path = DEFAULT_PROFILE) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return build_style_profile([], [])


def load_modern_overlay_or_default(path: Path = DEFAULT_MODERN_OVERLAY) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return build_modern_review_style_overlay()


def calibrate_restaurant_reviews(
    data_path: Path = DEFAULT_DATA,
    profile_path: Path = DEFAULT_LEGACY_PROFILE,
    overlay_path: Path = DEFAULT_MODERN_OVERLAY,
) -> dict[str, Any]:
    profile = load_style_profile_or_default(profile_path)
    overlay = load_modern_overlay_or_default(overlay_path)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    restaurants = data.get("restaurants", data if isinstance(data, list) else [])
    rng = random.Random(SEED)
    for restaurant in restaurants:
        _calibrate_one_restaurant(restaurant, profile, overlay, rng)
    data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    reviews = [review for restaurant in restaurants for review in restaurant.get("reviews", [])]
    return {
        "restaurantCount": len(restaurants),
        "reviewCount": len(reviews),
        "duplicateReviewRatio": round((len(reviews) - len({r.get("content", "") for r in reviews})) / max(1, len(reviews)), 4),
    }


def _calibrate_one_restaurant(
    restaurant: dict[str, Any],
    profile: dict[str, Any],
    overlay: dict[str, Any],
    rng: random.Random,
) -> None:
    rid = str(restaurant.get("id") or restaurant.get("restaurantId") or "restaurant")
    name = str(restaurant.get("restaurantName") or restaurant.get("name") or "这家店")
    dishes = restaurant.get("dishes") or restaurant.get("recommendedDishes") or []
    review_count = max(8, min(12, len(restaurant.get("reviews", []) or []) or rng.randint(8, 11)))
    aspect_plan = _build_aspect_plan(restaurant, profile, review_count, rng)
    reviews = []
    for idx, aspects in enumerate(aspect_plan, start=1):
        sentiment = _choose_review_sentiment(restaurant, aspects, rng)
        content, evidence, mentioned = _compose_review(name, restaurant, dishes, aspects, sentiment, overlay, rng)
        rating = _rating_for_sentiment(sentiment, restaurant, rng)
        review_id = f"{rid}-rev-{idx:02d}"
        reviews.append(
            {
                "id": review_id,
                "reviewId": review_id,
                "userName": f"合成用户{idx:02d}",
                "userType": rng.choice(USER_TYPES.get(aspects[0], ["general"])),
                "content": content,
                "rating": rating,
                "tags": _tags_for_aspects(aspects, sentiment),
                "aspects": aspects,
                "sentiment": sentiment,
                "evidenceSpan": evidence,
                "mentionedDishes": mentioned,
                "date": f"2026-04-{(idx % 28) + 1:02d}T12:00:00Z",
            }
        )
    restaurant["reviews"] = reviews


def _build_aspect_plan(restaurant: dict[str, Any], profile: dict[str, Any], count: int, rng: random.Random) -> list[list[str]]:
    weights = {
        "taste": _aspect_weight(profile, "Food#Taste", 1.0),
        "dish": _aspect_weight(profile, "Food#Recommend", 0.55),
        "price": _aspect_weight(profile, "Price#Cost_effective", 0.45),
        "wait": _aspect_weight(profile, "Service#Queue", 0.35),
        "service": _aspect_weight(profile, "Service#Hospitality", 0.6),
        "environment": _aspect_weight(profile, "Ambience#Decoration", 0.55),
        "noise": _aspect_weight(profile, "Ambience#Noise", 0.25),
        "location": _aspect_weight(profile, "Location#Transportation", 0.25),
        "photo": _aspect_weight(profile, "Food#Appearance", 0.25),
    }
    if restaurant.get("tasteScore", 0) >= 4.3:
        weights["taste"] *= 1.35
        weights["dish"] *= 1.2
    if restaurant.get("valueScore", 0) >= 4.2 or restaurant.get("avgPrice", 0) <= 90:
        weights["price"] *= 1.35
    if (restaurant.get("waitProfile") or {}).get("queueRisk") == "high":
        weights["wait"] *= 1.8
    if restaurant.get("environmentScore", 0) >= 4.2:
        weights["environment"] *= 1.3
    if restaurant.get("photoScore", restaurant.get("photoSocialScore", 0)) >= 4.2:
        weights["photo"] *= 1.4
    if restaurant.get("noiseRisk") == "high" or restaurant.get("noiseLevel") == "high":
        weights["noise"] *= 1.7

    aspects = list(weights)
    result: list[list[str]] = []
    for _ in range(count):
        first = _weighted_choice(aspects, [weights[a] for a in aspects], rng)
        item = [first]
        if rng.random() < 0.28:
            remaining = [a for a in aspects if a != first]
            second = _weighted_choice(remaining, [weights[a] * 0.6 for a in remaining], rng)
            item.append(second)
        result.append(item)

    required = ["taste", "service", "environment"]
    if (restaurant.get("waitProfile") or {}).get("estimatedWaitMinutes", 0) >= 20:
        required.append("wait")
    if restaurant.get("valueScore", 0) >= 4.0 or restaurant.get("avgPrice", 0) >= 180:
        required.append("price")
    for idx, aspect in enumerate(required[:count]):
        if aspect not in result[idx]:
            result[idx] = [aspect] + [a for a in result[idx] if a != aspect][:1]
    return result


def _aspect_weight(profile: dict[str, Any], aspect: str, default: float) -> float:
    value = profile.get("aspectMentionDistribution", {}).get(aspect)
    return float(value if value is not None else default)


def _weighted_choice(items: list[str], weights: list[float], rng: random.Random) -> str:
    total = sum(max(0.01, weight) for weight in weights)
    mark = rng.random() * total
    acc = 0.0
    for item, weight in zip(items, weights):
        acc += max(0.01, weight)
        if acc >= mark:
            return item
    return items[-1]


def _choose_review_sentiment(restaurant: dict[str, Any], aspects: list[str], rng: random.Random) -> str:
    score_map = {
        "taste": restaurant.get("tasteScore", 3.5),
        "dish": restaurant.get("tasteScore", 3.5),
        "price": restaurant.get("valueScore", 3.5),
        "wait": 5 - _wait_penalty_score(restaurant),
        "service": restaurant.get("serviceScore", 3.5),
        "environment": restaurant.get("environmentScore", 3.5),
        "noise": 5 - _risk_level_score(restaurant.get("noiseRisk")),
        "location": 5 - min(4, restaurant.get("distanceMinutes", 15) / 12),
        "photo": restaurant.get("photoScore", restaurant.get("photoSocialScore", 3.5)),
    }
    avg = mean([score_map.get(aspect, 3.5) for aspect in aspects])
    if avg >= 4.25:
        return rng.choices(["positive", "neutral", "negative"], weights=[0.72, 0.22, 0.06])[0]
    if avg >= 3.55:
        return rng.choices(["positive", "neutral", "negative"], weights=[0.42, 0.43, 0.15])[0]
    return rng.choices(["positive", "neutral", "negative"], weights=[0.2, 0.42, 0.38])[0]


def _wait_penalty_score(restaurant: dict[str, Any]) -> float:
    wait_profile = restaurant.get("waitProfile") or {}
    wait = wait_profile.get("estimatedWaitMinutes", restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0))
    risk = wait_profile.get("queueRisk", restaurant.get("queueInfo", {}).get("queueRisk", "low"))
    base = {"low": 0.8, "medium": 2.0, "high": 3.4}.get(risk, 1.5)
    return min(4.5, base + wait / 60)


def _risk_level_score(level: Any) -> float:
    return {"none": 0.4, "low": 0.9, "medium": 2.2, "high": 3.6}.get(str(level), 1.5)


def _compose_review(
    name: str,
    restaurant: dict[str, Any],
    dishes: list[dict[str, Any]],
    aspects: list[str],
    sentiment: str,
    overlay: dict[str, Any],
    rng: random.Random,
) -> tuple[str, str, list[str]]:
    dish = _pick_dish(dishes, aspects, rng)
    clauses = [_clause_for_aspect(name, restaurant, aspect, sentiment, dish, overlay, rng) for aspect in aspects]
    if sentiment == "positive" and rng.random() < 0.36:
        clauses.append(rng.choice(["不过高峰期还是建议早点去", "小缺点是座位间距不算特别宽", "价格不算低，但体验比较完整"]))
    if sentiment == "negative" and rng.random() < 0.42:
        clauses.append(rng.choice(["但有一两个菜还是能吃出用心", "好在位置不难找", "如果错峰来可能会好一点"]))
    if len(clauses) == 1 and rng.random() < 0.45:
        clauses.append(rng.choice(["整体不是大而全的店，更适合按需求来选", "这类店优缺点都比较明显", "同行人诉求不同的话要提前想好取舍"]))
    content = "，".join(clauses) + "。"
    if name not in content:
        content = f"{name}这次体验是，{content}"
    content = _extend_review_to_natural_length(content, sentiment, rng)
    evidence = _evidence_span(content)
    mentioned = [dish.get("dishName") or dish.get("name")] if dish else []
    return content, evidence, [item for item in mentioned if item]


def _extend_review_to_natural_length(content: str, sentiment: str, rng: random.Random) -> str:
    target = rng.choices([72, 96, 128, 160], weights=[0.35, 0.38, 0.2, 0.07])[0]
    additions = {
        "positive": [
            "比较适合提前想好点什么，不用临场纠结太久",
            "整体更像稳稳吃一顿的选择，不是只靠某个噱头",
            "同行人要求不多的话，体验会比较顺",
        ],
        "neutral": [
            "优点和短板都比较清楚，适合按当次需求来判断",
            "如果只是顺路吃一顿，它的表现算可预期",
            "不建议把期待拉太满，但也不是容易翻车的类型",
        ],
        "negative": [
            "如果当天状态比较累，最好提前准备一个备选",
            "不是完全不能选，但需要接受它的现实短板",
            "更适合需求匹配时再去，不适合盲冲",
        ],
    }
    while len(content) < target:
        clause = rng.choice(additions.get(sentiment, additions["neutral"]))
        content = content.rstrip("。") + "，" + clause + "。"
    return content


def _pick_dish(dishes: list[dict[str, Any]], aspects: list[str], rng: random.Random) -> dict[str, Any] | None:
    if not dishes:
        return None
    if "price" in aspects:
        return min(dishes, key=lambda d: d.get("price", d.get("referencePrice", 99)))
    if "dish" in aspects or "taste" in aspects:
        recommended = [d for d in dishes if d.get("role") == "recommended" or "signature" in d.get("tags", [])]
        return rng.choice(recommended or dishes)
    risky = [d for d in dishes if d.get("riskReason") or d.get("avoidFor")]
    return rng.choice(risky or dishes)


def _clause_for_aspect(
    name: str,
    restaurant: dict[str, Any],
    aspect: str,
    sentiment: str,
    dish: dict[str, Any] | None,
    overlay: dict[str, Any],
    rng: random.Random,
) -> str:
    dish_name = (dish or {}).get("dishName") or (dish or {}).get("name") or "主菜"
    wait_profile = restaurant.get("waitProfile") or {}
    wait = wait_profile.get("estimatedWaitMinutes", restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0))
    wait_cause = wait_profile.get("waitCause", "unknown")
    templates = {
        "taste": {
            "positive": [f"{name}的{dish_name}味道很稳，调味有记忆点", f"{dish_name}吃得出出品稳定，不是只靠摆盘", f"{dish_name}味道是在线的，不太容易踩雷"],
            "neutral": [f"{dish_name}不算惊艳，但没有明显踩雷", f"口味是稳妥型，适合不想冒险的时候来"],
            "negative": [f"{dish_name}这次火候有点飘，味道没有撑住期待", f"味道表现不够稳定，专门为口味来会犹豫"],
        },
        "dish": {
            "positive": [f"{dish_name}可以作为主点，搭配两三个小菜负担不重", f"招牌菜比普通菜更稳，{dish_name}值得优先考虑"],
            "neutral": [f"菜品选择够用，但最好围绕{dish_name}来点", f"菜单不难选，不过并不是每道菜都同样稳"],
            "negative": [f"点菜需要避坑，部分菜比{dish_name}弱不少", f"菜单看着丰富，但稳定菜不算多"],
        },
        "price": {
            "positive": [f"人均和出品匹配度还可以，不是单纯便宜", f"如果预算敏感，这家的组合会比较好控"],
            "neutral": [f"价格谈不上惊喜，主要看你是否接受这类体验", f"花费在同类里中等，不是最大优势"],
            "negative": [f"价格偏高，适合明确想要这种风格时再选", f"如果只看性价比，这家不算轻松"],
        },
        "wait": {
            "positive": [f"等位成本可控，临时去也不太折腾", f"排队压力不大，适合不想等太久的时候"],
            "neutral": [f"高峰大概要等{wait}分钟，最好提前看一下排队状态", _wait_cause_clause(wait_cause, wait, overlay)],
            "negative": [f"等位成本偏高，现场等超过{max(15, min(40, wait // 2))}分钟就该考虑备选", _wait_cause_clause(wait_cause, wait, overlay)],
        },
        "service": {
            "positive": [f"服务响应比较稳，带人来不太容易尴尬", f"上菜和沟通都算顺，体验负担低"],
            "neutral": [f"服务是正常水平，不是主要加分点", f"服务没有明显短板，但也谈不上惊喜"],
            "negative": [f"服务节奏有点慢，赶时间会影响体验", f"人多时服务稳定性要打个问号"],
        },
        "environment": {
            "positive": [f"环境比较舒服，坐下来聊天不会太累", f"空间和氛围比同价位更稳"],
            "neutral": [f"环境够用但不算出片，重点还是吃饭本身", f"氛围中规中矩，不适合把环境当唯一卖点"],
            "negative": [f"环境短板比较明显，介意氛围的话要慎选", f"空间体验一般，更适合快速吃完"],
        },
        "noise": {
            "positive": [f"噪音控制还可以，聊天不费劲", f"整体不吵，适合想安静吃一顿"],
            "neutral": [f"热闹程度中等，介意安静的话建议错峰", f"人多时会有点声音，但不至于影响吃饭"],
            "negative": [f"店里偏吵，约会或商务场景不太稳", f"噪音是主要风险，想安静的话要换方案"],
        },
        "location": {
            "positive": [f"位置不绕，过去的时间成本比较低", f"动线简单，适合临时决定"],
            "neutral": [f"位置便利度一般，主要看你是否顺路", f"不是最近的选择，但还算好找"],
            "negative": [f"到店成本偏高，不适合赶时间", f"位置有点绕，临时去会增加决策成本"],
        },
        "photo": {
            "positive": [f"摆盘和光线比较友好，想拍照会有素材", f"出片能力不错，但菜也没有完全让位给颜值", f"适合打卡，但不是只有照片好看"],
            "neutral": [f"拍照表现中等，不适合只为出片来", f"菜品颜值够用，但不是核心优势"],
            "negative": [f"出片感弱，如果重视照片会失望", f"视觉呈现一般，优势不在拍照"],
        },
    }
    return rng.choice(templates.get(aspect, templates["taste"]).get(sentiment, templates["taste"]["neutral"]))


def _wait_cause_clause(wait_cause: str, wait: int, overlay: dict[str, Any] | None = None) -> str:
    overlay_phrases = (overlay or {}).get("waitCauseLanguage", {}).get(wait_cause) or []
    if overlay_phrases:
        base = overlay_phrases[0]
        if wait >= 25 and "等" not in base and "排队" not in base:
            return f"{base}，现场等待大约{wait}分钟"
        return base
    if wait_cause == "taste_demand":
        return f"排队更多来自口味复购，等{wait}分钟前最好先判断是否值得"
    if wait_cause == "influencer_hype":
        return f"等待更多来自打卡热度，不建议只为热度长等"
    if wait_cause == "limited_seats":
        return f"座位少会放大等位，错峰会更合适"
    if wait_cause == "service_slow":
        return f"等待可能和翻台节奏有关，体验风险要算进去"
    if wait_cause == "peak_hour":
        return f"高峰等待明显，错峰后会轻松很多"
    return f"等待信息有限，到店前最好再确认"


def _evidence_span(content: str) -> str:
    for sep in ["，", "。", "；"]:
        if sep in content:
            return content.split(sep)[0][:36]
    return content[:36]


def _rating_for_sentiment(sentiment: str, restaurant: dict[str, Any], rng: random.Random) -> int:
    if sentiment == "positive":
        return rng.choice([4, 5, 5])
    if sentiment == "negative":
        return rng.choice([2, 3])
    platform = restaurant.get("platformScore", restaurant.get("platformRating", 4.0))
    return 4 if platform >= 4.3 and rng.random() < 0.4 else 3


def _tags_for_aspects(aspects: list[str], sentiment: str) -> list[str]:
    labels = {
        "taste": "口味",
        "dish": "菜品",
        "price": "价格",
        "wait": "等位",
        "service": "服务",
        "environment": "环境",
        "noise": "噪音",
        "location": "位置",
        "photo": "出片",
    }
    suffix = {"positive": "正向", "neutral": "中性", "negative": "风险"}.get(sentiment, "中性")
    return [f"{labels.get(aspect, aspect)}{suffix}" for aspect in aspects]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, default=DEFAULT_TRAIN)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--legacy-profile", type=Path, default=DEFAULT_LEGACY_PROFILE)
    parser.add_argument("--modern-overlay", type=Path, default=DEFAULT_MODERN_OVERLAY)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="Compatibility combined profile path.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--skip-data", action="store_true", help="Only write style profile and report.")
    args = parser.parse_args()

    fields, rows = read_calibration_rows(args.train)
    legacy_profile = build_style_profile(fields, rows)
    modern_overlay = build_modern_review_style_overlay()
    write_profile(legacy_profile, args.legacy_profile)
    write_profile(modern_overlay, args.modern_overlay)
    write_profile(
        {
            **legacy_profile,
            "compatibilityNote": "Use legacy_aspect_profile.json and modern_review_style_overlay.json for the split design.",
            "modernReviewStyleOverlay": modern_overlay,
        },
        args.profile,
    )
    write_report(legacy_profile, args.report, modern_overlay)
    result = {
        "legacyProfile": str(args.legacy_profile),
        "modernOverlay": str(args.modern_overlay),
        "profile": str(args.profile),
        "report": str(args.report),
        "rowCount": len(rows),
    }
    if not args.skip_data:
        result["calibration"] = calibrate_restaurant_reviews(args.data, args.legacy_profile, args.modern_overlay)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
