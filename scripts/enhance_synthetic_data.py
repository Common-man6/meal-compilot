# -*- coding: utf-8 -*-
"""
Enhance synthetic restaurant data for the meal decision demo.

This script keeps all legacy fields used by the app and adds richer synthetic
signals for reviews, dishes, waiting, group dining, and scenario fit. It is
deterministic with a fixed random seed and does not use real platform data.
"""
import argparse
import json
import random
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


SEED = 20260509
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "restaurants.json"
DEFAULT_OUTPUT = ROOT / "data" / "restaurants.json"
DEFAULT_TARGET_COUNT = 207

LEVELS = ("low", "medium", "high")
RISK_LEVELS = ("none", "low", "medium", "high")

SCENARIO_ARCHETYPES = [
    {
        "key": "high_score_long_queue",
        "count": 5,
        "cuisines": ["日料", "中餐-粤菜", "西餐", "火锅"],
        "tags": ["口味靠谱", "热门排队"],
        "price": (130, 260),
        "distance": (10, 28),
        "platform": (4.7, 4.9),
        "scores": {"tasteScore": (4.3, 4.8), "ingredientScore": (4.2, 4.8), "consistencyScore": (4.1, 4.6), "environmentScore": (3.6, 4.4), "serviceScore": (3.5, 4.2), "valueScore": (3.0, 3.8), "photoSocialScore": (3.0, 4.1)},
        "wait": (50, 95), "risks": {"waitingRisk": "high"},
    },
    {
        "key": "high_score_hype",
        "count": 5,
        "cuisines": ["西餐", "咖啡甜点", "东南亚菜", "韩餐"],
        "tags": ["网红店", "拍照出片"],
        "price": (170, 320), "distance": (12, 32), "platform": (4.6, 4.9),
        "scores": {"tasteScore": (3.2, 4.0), "ingredientScore": (3.4, 4.0), "consistencyScore": (3.0, 3.8), "environmentScore": (4.4, 5.0), "serviceScore": (3.2, 4.0), "valueScore": (2.5, 3.4), "photoSocialScore": (4.6, 5.0)},
        "wait": (35, 80), "risks": {"waitingRisk": "high", "influencerHypeRisk": "high", "fakeReviewRisk": "medium"},
    },
    {
        "key": "low_score_stable_taste",
        "count": 5,
        "cuisines": ["中餐-川菜", "中餐-湘菜", "中餐-江浙菜", "小吃快餐"],
        "tags": ["本地人常去", "口味靠谱"],
        "price": (35, 90), "distance": (8, 24), "platform": (3.6, 4.1),
        "scores": {"tasteScore": (4.3, 4.9), "ingredientScore": (4.0, 4.6), "consistencyScore": (4.2, 4.7), "environmentScore": (2.4, 3.3), "serviceScore": (2.6, 3.4), "valueScore": (4.0, 4.8), "photoSocialScore": (1.6, 2.8)},
        "wait": (5, 25), "risks": {"waitingRisk": "low"},
    },
    {
        "key": "taste_good_env_bad",
        "count": 5,
        "cuisines": ["烧烤", "中餐-川菜", "中餐-东北菜", "中餐-云南菜"],
        "tags": ["口味靠谱", "老字号"],
        "price": (55, 130), "distance": (8, 26), "platform": (3.8, 4.4),
        "scores": {"tasteScore": (4.4, 4.9), "ingredientScore": (4.0, 4.6), "consistencyScore": (3.8, 4.5), "environmentScore": (2.2, 3.0), "serviceScore": (2.6, 3.5), "valueScore": (3.6, 4.4), "photoSocialScore": (1.5, 2.6)},
        "wait": (8, 35), "risks": {"noiseRisk": "high"},
    },
    {
        "key": "env_good_food_mid",
        "count": 5,
        "cuisines": ["西餐", "咖啡甜点", "中餐-江浙菜"],
        "tags": ["安静氛围", "拍照出片"],
        "price": (120, 230), "distance": (8, 24), "platform": (4.1, 4.6),
        "scores": {"tasteScore": (3.0, 3.7), "ingredientScore": (3.2, 3.8), "consistencyScore": (3.4, 4.0), "environmentScore": (4.4, 5.0), "serviceScore": (3.7, 4.5), "valueScore": (2.8, 3.6), "photoSocialScore": (4.0, 4.8)},
        "wait": (5, 25), "risks": {},
    },
    {
        "key": "date_pricey",
        "count": 5,
        "cuisines": ["西餐", "日料", "中餐-粤菜"],
        "tags": ["安静氛围", "高端商务"],
        "price": (220, 420), "distance": (10, 28), "platform": (4.4, 4.8),
        "scores": {"tasteScore": (3.8, 4.5), "ingredientScore": (4.0, 4.7), "consistencyScore": (4.0, 4.7), "environmentScore": (4.4, 5.0), "serviceScore": (4.2, 4.8), "valueScore": (2.4, 3.2), "photoSocialScore": (3.6, 4.4)},
        "wait": (0, 18), "risks": {},
    },
    {
        "key": "group_not_date",
        "count": 5,
        "cuisines": ["火锅", "烧烤", "中餐-东北菜", "韩餐"],
        "tags": ["分量足", "性价比高"],
        "price": (70, 130), "distance": (6, 22), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (3.8, 4.5), "ingredientScore": (3.5, 4.2), "consistencyScore": (3.5, 4.2), "environmentScore": (2.8, 3.6), "serviceScore": (3.0, 3.8), "valueScore": (4.2, 4.9), "photoSocialScore": (2.0, 3.0)},
        "wait": (10, 35), "risks": {"noiseRisk": "high"},
    },
    {
        "key": "no_spicy_friendly",
        "count": 5,
        "cuisines": ["中餐-粤菜", "中餐-江浙菜", "轻食沙拉", "日料"],
        "tags": ["清淡", "清淡可选"],
        "price": (60, 150), "distance": (6, 22), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (3.7, 4.4), "ingredientScore": (3.8, 4.5), "consistencyScore": (3.8, 4.5), "environmentScore": (3.4, 4.2), "serviceScore": (3.3, 4.2), "valueScore": (3.4, 4.3), "photoSocialScore": (2.5, 3.8)},
        "wait": (0, 22), "risks": {},
    },
    {
        "key": "vegetarian_friendly",
        "count": 5,
        "cuisines": ["素食轻食", "轻食沙拉", "咖啡甜点"],
        "tags": ["素食友好", "健康饮食"],
        "price": (50, 130), "distance": (5, 20), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (3.5, 4.2), "ingredientScore": (4.0, 4.7), "consistencyScore": (3.8, 4.4), "environmentScore": (3.4, 4.3), "serviceScore": (3.4, 4.1), "valueScore": (3.3, 4.2), "photoSocialScore": (3.0, 4.1)},
        "wait": (0, 18), "risks": {},
    },
    {
        "key": "photo_low_value",
        "count": 5,
        "cuisines": ["西餐", "咖啡甜点", "东南亚菜"],
        "tags": ["拍照出片", "氛围感强"],
        "price": (180, 330), "distance": (10, 26), "platform": (4.2, 4.7),
        "scores": {"tasteScore": (3.2, 4.0), "ingredientScore": (3.3, 4.0), "consistencyScore": (3.1, 3.8), "environmentScore": (4.3, 5.0), "serviceScore": (3.2, 4.0), "valueScore": (2.3, 3.1), "photoSocialScore": (4.6, 5.0)},
        "wait": (20, 55), "risks": {"influencerHypeRisk": "medium"},
    },
    {
        "key": "budget_service_mid",
        "count": 5,
        "cuisines": ["小吃快餐", "中餐-川菜", "韩餐", "中餐-湘菜"],
        "tags": ["性价比高", "分量足"],
        "price": (30, 75), "distance": (4, 18), "platform": (3.8, 4.3),
        "scores": {"tasteScore": (3.6, 4.3), "ingredientScore": (3.2, 4.0), "consistencyScore": (3.4, 4.2), "environmentScore": (2.6, 3.5), "serviceScore": (2.5, 3.3), "valueScore": (4.4, 5.0), "photoSocialScore": (1.8, 3.0)},
        "wait": (0, 15), "risks": {},
    },
    {
        "key": "nearby_average",
        "count": 5,
        "cuisines": ["小吃快餐", "轻食沙拉", "中餐-粤菜"],
        "tags": ["出餐快", "一人食友好"],
        "price": (35, 95), "distance": (1, 8), "platform": (3.6, 4.2),
        "scores": {"tasteScore": (3.0, 3.8), "ingredientScore": (3.0, 3.8), "consistencyScore": (3.5, 4.2), "environmentScore": (2.8, 3.6), "serviceScore": (3.2, 4.0), "valueScore": (3.6, 4.5), "photoSocialScore": (1.5, 2.8)},
        "wait": (0, 8), "risks": {"preparedFoodRisk": "medium"},
    },
    {
        "key": "far_worth_trip",
        "count": 5,
        "cuisines": ["中餐-江浙菜", "中餐-云南菜", "日料"],
        "tags": ["宝藏店", "本地人常去"],
        "price": (90, 180), "distance": (28, 45), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (4.5, 4.9), "ingredientScore": (4.3, 4.8), "consistencyScore": (4.2, 4.8), "environmentScore": (3.0, 4.0), "serviceScore": (3.3, 4.0), "valueScore": (3.8, 4.5), "photoSocialScore": (2.0, 3.3)},
        "wait": (0, 18), "risks": {},
    },
    {
        "key": "package_value",
        "count": 5,
        "cuisines": ["火锅", "烧烤", "韩餐", "中餐-粤菜"],
        "tags": ["套餐划算", "性价比高"],
        "price": (80, 150), "distance": (6, 22), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (3.6, 4.3), "ingredientScore": (3.5, 4.2), "consistencyScore": (3.6, 4.3), "environmentScore": (3.0, 3.8), "serviceScore": (3.0, 3.8), "valueScore": (4.4, 5.0), "photoSocialScore": (2.2, 3.4)},
        "wait": (5, 25), "risks": {},
    },
    {
        "key": "dish_trap",
        "count": 5,
        "cuisines": ["西餐", "日料", "东南亚菜", "咖啡甜点"],
        "tags": ["拍照出片"],
        "price": (120, 260), "distance": (8, 28), "platform": (4.0, 4.6),
        "scores": {"tasteScore": (3.1, 3.9), "ingredientScore": (3.0, 3.8), "consistencyScore": (2.6, 3.5), "environmentScore": (4.0, 4.8), "serviceScore": (3.2, 4.0), "valueScore": (2.6, 3.4), "photoSocialScore": (4.0, 4.8)},
        "wait": (10, 40), "risks": {"preparedFoodRisk": "medium"},
    },
    {
        "key": "short_queue_plain",
        "count": 5,
        "cuisines": ["小吃快餐", "中餐-东北菜", "轻食沙拉"],
        "tags": ["出餐快"],
        "price": (30, 85), "distance": (3, 15), "platform": (3.5, 4.0),
        "scores": {"tasteScore": (3.0, 3.7), "ingredientScore": (3.0, 3.6), "consistencyScore": (3.5, 4.1), "environmentScore": (2.6, 3.4), "serviceScore": (3.2, 4.0), "valueScore": (3.6, 4.4), "photoSocialScore": (1.5, 2.6)},
        "wait": (0, 5), "risks": {},
    },
    {
        "key": "service_good_taste_mid",
        "count": 5,
        "cuisines": ["中餐-粤菜", "西餐", "日料"],
        "tags": ["服务好", "安静氛围"],
        "price": (120, 240), "distance": (8, 26), "platform": (4.1, 4.6),
        "scores": {"tasteScore": (3.2, 3.9), "ingredientScore": (3.4, 4.0), "consistencyScore": (3.8, 4.5), "environmentScore": (3.8, 4.6), "serviceScore": (4.4, 5.0), "valueScore": (2.8, 3.6), "photoSocialScore": (2.8, 3.8)},
        "wait": (0, 20), "risks": {},
    },
    {
        "key": "quiet_not_photo",
        "count": 5,
        "cuisines": ["中餐-江浙菜", "中餐-粤菜", "素食轻食"],
        "tags": ["安静氛围"],
        "price": (90, 190), "distance": (6, 24), "platform": (4.0, 4.5),
        "scores": {"tasteScore": (3.6, 4.3), "ingredientScore": (3.6, 4.3), "consistencyScore": (3.8, 4.5), "environmentScore": (4.0, 4.7), "serviceScore": (3.7, 4.5), "valueScore": (3.0, 3.8), "photoSocialScore": (1.8, 3.0)},
        "wait": (0, 18), "risks": {},
    },
    {
        "key": "photo_noisy",
        "count": 5,
        "cuisines": ["韩餐", "西餐", "咖啡甜点"],
        "tags": ["拍照出片", "网红店"],
        "price": (120, 230), "distance": (6, 24), "platform": (4.0, 4.6),
        "scores": {"tasteScore": (3.3, 4.0), "ingredientScore": (3.3, 4.0), "consistencyScore": (3.2, 3.9), "environmentScore": (4.0, 4.8), "serviceScore": (3.0, 3.8), "valueScore": (2.8, 3.6), "photoSocialScore": (4.5, 5.0)},
        "wait": (10, 45), "risks": {"noiseRisk": "high", "influencerHypeRisk": "medium"},
    },
    {
        "key": "business_host",
        "count": 5,
        "cuisines": ["中餐-粤菜", "西餐", "日料", "中餐-江浙菜"],
        "tags": ["高端商务", "包间", "安静氛围"],
        "price": (260, 520), "distance": (10, 30), "platform": (4.4, 4.9),
        "scores": {"tasteScore": (3.8, 4.5), "ingredientScore": (4.0, 4.7), "consistencyScore": (4.2, 4.8), "environmentScore": (4.4, 5.0), "serviceScore": (4.4, 5.0), "valueScore": (2.2, 3.2), "photoSocialScore": (3.2, 4.2)},
        "wait": (0, 15), "risks": {},
    },
]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _risk_from_score(score: float, *, inverse: bool = True) -> str:
    value = 5.0 - score if inverse else score
    if value >= 2.2:
        return "high"
    if value >= 1.4:
        return "medium"
    if value >= 0.7:
        return "low"
    return "none"


def _level_from_score(score: float, high: float = 4.2, medium: float = 3.5) -> str:
    if score >= high:
        return "high"
    if score >= medium:
        return "medium"
    return "low"


def _risk_to_queue(risk: str) -> str:
    if risk in ("extreme", "high"):
        return "high"
    if risk == "medium":
        return "medium"
    return "low"


def _infer_archetype(r: Dict[str, Any]) -> str:
    cuisine = r.get("cuisine", "")
    tags = set(r.get("tags", []))
    avg_price = r.get("avgPrice", 0)
    taste = r.get("tasteScore", 0)
    env = r.get("environmentScore", 0)
    photo = r.get("photoSocialScore", 0)
    value = r.get("valueScore", 0)
    wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    hype = r.get("influencerHypeRisk", "none")

    if hype in ("high", "medium") and photo >= 4.2:
        return "photo_hype"
    if "素食" in cuisine or "健康饮食" in tags or "清淡" in tags:
        return "diet_friendly"
    if avg_price >= 230 and env >= 4.2:
        return "business"
    if taste >= 4.3 and env <= 3.6:
        return "taste_shop"
    if env >= 4.2 and wait <= 20:
        return "date_friendly"
    if avg_price <= 65 and value >= 3.8:
        return "budget_quick"
    if "火锅" in cuisine or "烧烤" in cuisine or value >= 4.1:
        return "group_value"
    return "balanced"


def _scenario_fit(r: Dict[str, Any], archetype: str) -> Dict[str, str]:
    avg_price = r.get("avgPrice", 0)
    wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    taste = r.get("tasteScore", 0)
    env = r.get("environmentScore", 0)
    service = r.get("serviceScore", 0)
    photo = r.get("photoSocialScore", 0)
    value = r.get("valueScore", 0)
    noise = _noise_level(r, archetype)

    dating_score = env * 0.4 + taste * 0.25 + service * 0.2 + (5 - min(wait, 60) / 15) * 0.15
    group_score = value * 0.3 + taste * 0.25 + (4.5 if noise != "low" else 3.5) * 0.2 + (5 - min(avg_price, 250) / 80) * 0.25
    solo_score = (5 - min(wait, 60) / 15) * 0.45 + (5 - min(avg_price, 160) / 40) * 0.35 + taste * 0.2
    business_score = env * 0.35 + service * 0.35 + taste * 0.2 + (4.5 if avg_price >= 160 else 3.4) * 0.1
    kids_score = (5 if noise == "low" else 3.2) * 0.25 + _diet_level_score(r, "no_spicy") * 0.35 + env * 0.2 + (5 - min(wait, 60) / 15) * 0.2

    return {
        "goodForDating": _level_from_score(dating_score, 4.0, 3.3),
        "goodForGroup": _level_from_score(group_score, 4.0, 3.3),
        "goodForSolo": _level_from_score(solo_score, 4.0, 3.2),
        "goodForPhoto": _level_from_score(photo, 4.2, 3.4),
        "goodForBusiness": _level_from_score(business_score, 4.1, 3.4),
        "goodForKids": _level_from_score(kids_score, 4.0, 3.3),
    }


def _noise_level(r: Dict[str, Any], archetype: str) -> str:
    cuisine = r.get("cuisine", "")
    tags = set(r.get("tags", []))
    if "火锅" in cuisine or "烧烤" in cuisine or "深夜食堂" in tags:
        return "high"
    if archetype in {"group_value", "photo_hype"}:
        return "medium"
    if r.get("environmentScore", 0) >= 4.2 and "安静氛围" in tags:
        return "low"
    return "medium"


def _diet_level_score(r: Dict[str, Any], kind: str) -> float:
    cuisine = r.get("cuisine", "")
    tags = set(r.get("tags", []))
    dishes = r.get("recommendedDishes", []) + r.get("riskyDishes", [])
    if kind == "vegetarian":
        if "素食" in cuisine or "素食友好" in tags:
            return 5.0
        veg = sum(1 for d in dishes if "vegetarian" in d.get("tags", []))
        return 3.2 + min(1.4, veg * 0.45)
    if kind == "no_spicy":
        spicy = "川菜" in cuisine or "湘菜" in cuisine or "火锅" in cuisine or "烧烤" in cuisine
        mild = sum(1 for d in dishes if "mild" in d.get("tags", []) or "vegetarian" in d.get("tags", []))
        return _clamp((4.4 if not spicy else 2.8) + mild * 0.25, 1.0, 5.0)
    return 3.0


def _add_aliases_and_group_fields(r: Dict[str, Any], archetype: str) -> None:
    r["restaurantId"] = r.get("id", "")
    r["restaurantName"] = r.get("name", "")
    r["platformScore"] = r.get("platformRating", 0)
    r["businessArea"] = r.get("area", "")
    r["photoScore"] = r.get("photoSocialScore", 0)

    r["consistencyRisk"] = _risk_from_score(r.get("consistencyScore", 3.0))
    r["serviceRisk"] = _risk_from_score(r.get("serviceScore", 3.0))
    r["noiseLevel"] = _noise_level(r, archetype)
    r["noiseRisk"] = {"low": "none", "medium": "medium", "high": "high"}[r["noiseLevel"]]
    r["hygieneRisk"] = "low" if r.get("preparedFoodRisk") in ("medium", "high") else "none"

    r["noSpicyOptions"] = _level_from_score(_diet_level_score(r, "no_spicy"), 4.2, 3.3)
    r["vegetarianOptions"] = _level_from_score(_diet_level_score(r, "vegetarian"), 4.2, 3.3)
    r["kidFriendly"] = "high" if r["noSpicyOptions"] == "high" and r["noiseLevel"] != "high" else ("medium" if r["noSpicyOptions"] != "low" else "low")
    r["groupTableAvailability"] = "high" if archetype in {"group_value", "business"} else ("medium" if r.get("avgPrice", 0) <= 180 else "low")
    r["perPersonBudgetFit"] = {
        "under80": _budget_fit(r.get("avgPrice", 0), 80),
        "under100": _budget_fit(r.get("avgPrice", 0), 100),
        "under150": _budget_fit(r.get("avgPrice", 0), 150),
        "under200": _budget_fit(r.get("avgPrice", 0), 200),
    }
    _apply_allround_guardrails(r)
    r["perPersonBudgetFit"] = {
        "under80": _budget_fit(r.get("avgPrice", 0), 80),
        "under100": _budget_fit(r.get("avgPrice", 0), 100),
        "under150": _budget_fit(r.get("avgPrice", 0), 150),
        "under200": _budget_fit(r.get("avgPrice", 0), 200),
    }
    r.update(_scenario_fit(r, archetype))


def _apply_allround_guardrails(r: Dict[str, Any]) -> None:
    scores = [
        r.get("tasteScore", 0),
        r.get("environmentScore", 0),
        r.get("serviceScore", 0),
        r.get("valueScore", 0),
        r.get("photoSocialScore", 0),
        r.get("consistencyScore", 0),
    ]
    queue_risk = r.get("queueInfo", {}).get("queueRisk", "low")
    too_allround = (
        min(scores) >= 4.2
        and queue_risk == "low"
        and r.get("distanceMinutes", 99) <= 12
        and r.get("avgPrice", 999) <= 120
    )
    if too_allround:
        r["serviceScore"] = round(min(r.get("serviceScore", 0), 3.8), 1)
        r["photoSocialScore"] = round(min(r.get("photoSocialScore", 0), 3.4), 1)
        r["serviceRisk"] = "medium"

    if r.get("platformRating", 0) >= 4.7:
        has_cost = (
            r.get("queueInfo", {}).get("queueRisk") == "high"
            or r.get("avgPrice", 0) >= 180
            or r.get("distanceMinutes", 0) >= 25
            or r.get("noiseRisk") == "high"
            or r.get("influencerHypeRisk") == "high"
            or r.get("serviceRisk") == "medium"
            or r.get("photoSocialScore", 0) < 3.5
        )
        if not has_cost:
            r["avgPrice"] = max(r.get("avgPrice", 0), 180)
            r["valueScore"] = round(min(r.get("valueScore", 0), 3.4), 1)
            r["perPersonBudgetFit"] = {
                "under80": _budget_fit(r.get("avgPrice", 0), 80),
                "under100": _budget_fit(r.get("avgPrice", 0), 100),
                "under150": _budget_fit(r.get("avgPrice", 0), 150),
                "under200": _budget_fit(r.get("avgPrice", 0), 200),
            }

    if r.get("avgPrice", 0) <= 60:
        r["environmentScore"] = round(min(r.get("environmentScore", 0), 3.8), 1)
        r["serviceScore"] = round(min(r.get("serviceScore", 0), 3.8), 1)
        r["serviceRisk"] = "medium" if r.get("serviceScore", 0) < 3.2 else r.get("serviceRisk", "low")

    if r.get("photoSocialScore", 0) >= 4.6:
        if r.get("queueInfo", {}).get("queueRisk") == "low" and r.get("avgPrice", 0) < 130:
            r["avgPrice"] = 130
        if r.get("influencerHypeRisk") == "none":
            r["influencerHypeRisk"] = "medium"

    if r.get("tasteScore", 0) >= 4.6:
        r["environmentScore"] = round(min(r.get("environmentScore", 0), 4.0), 1)
        if r.get("serviceScore", 0) > 4.4:
            r["serviceScore"] = 4.0

    if (
        r.get("tasteScore", 0) >= 4.6
        and r.get("valueScore", 0) >= 4.6
        and r.get("queueInfo", {}).get("estimatedWaitMinutes", 99) <= 5
        and r.get("avgPrice", 999) <= 70
    ):
        # Hidden-gem type shops can be excellent, but they should still have a
        # real cost so they do not become universal winners for every query.
        r["distanceMinutes"] = max(r.get("distanceMinutes", 0), 24)
        r["valueScore"] = round(min(r.get("valueScore", 0), 4.2), 1)
        r["serviceScore"] = round(min(r.get("serviceScore", 0), 3.4), 1)
        r["serviceRisk"] = "medium"


def _budget_fit(avg_price: int, budget: int) -> str:
    if avg_price <= budget:
        return "high"
    if avg_price <= budget * 1.2:
        return "medium"
    return "low"


def _enhance_queue(r: Dict[str, Any], archetype: str) -> None:
    queue_info = dict(r.get("queueInfo", {}))
    wait = int(queue_info.get("estimatedWaitMinutes", 0))
    if archetype == "photo_hype":
        wait = max(wait, 35)
    elif archetype in {"date_friendly", "business", "diet_friendly"}:
        wait = min(wait, 25)
    elif archetype == "budget_quick":
        wait = min(wait, 12)

    queue_risk = _risk_to_queue(r.get("waitingRisk", "low"))
    if wait >= 55:
        queue_risk = "high"
    elif wait >= 25:
        queue_risk = "medium"
    else:
        queue_risk = "low"

    value_strength = (
        r.get("tasteScore", 0) * 0.35
        + r.get("environmentScore", 0) * 0.25
        + r.get("photoSocialScore", 0) * 0.15
        + r.get("valueScore", 0) * 0.25
    )
    max_worth = int(_clamp(round((value_strength - 2.5) * 14 + 12), 8, 55))
    if queue_risk == "high":
        max_worth = min(max_worth, 35)
    if archetype == "photo_hype" and r.get("tasteScore", 0) < 3.5:
        max_worth = min(max_worth, 20)

    queue_info.update(
        {
            "estimatedWaitMinutes": wait,
            "queueRisk": queue_risk,
            "peakHours": queue_info.get("peakHours") or ("18:00-20:30" if queue_risk != "low" else "12:00-13:30"),
            "maxWorthWaitMinutes": max_worth,
        }
    )
    r["queueInfo"] = queue_info
    r["waitingRisk"] = {"low": "low", "medium": "medium", "high": "high"}[queue_risk]


def _spicy_level(d: Dict[str, Any], cuisine: str, rng: random.Random) -> str:
    tags = set(d.get("tags", []))
    name = d.get("name", "")
    if "spicy" in tags or any(k in name for k in ("辣", "椒", "麻", "川", "湘")):
        return rng.choice(["medium", "hot"])
    if any(k in cuisine for k in ("川菜", "湘菜", "火锅", "烧烤")) and "mild" not in tags:
        return rng.choice(["mild", "medium"])
    return "none" if "mild" in tags or "vegetarian" in tags else rng.choice(["none", "mild"])


def _taste_tags(d: Dict[str, Any], spicy: str, cuisine: str) -> List[str]:
    tags = set(d.get("tags", []))
    result = []  # type: List[str]
    if spicy in {"medium", "hot"}:
        result.extend(["辣", "重口"])
    elif spicy == "mild":
        result.append("微辣")
    else:
        result.append("清淡")
    if "signature" in tags:
        result.append("招牌")
    if "photo_friendly" in tags:
        result.append("摆盘好看")
    if "vegetarian" in tags:
        result.append("素食")
    if "seafood" in tags or "日料" in cuisine:
        result.append("鲜")
    if "value" in tags:
        result.append("划算")
    return list(dict.fromkeys(result))[:5]


def _recommended_for(d: Dict[str, Any], spicy: str, r: Dict[str, Any], role: str) -> List[str]:
    tags = set(d.get("tags", []))
    result = []
    if "signature" in tags:
        result.append("taste_first")
    if "photo_friendly" in tags:
        result.extend(["photo", "date"])
    if "value" in tags or d.get("referencePrice", 0) <= 45:
        result.extend(["budget", "group"])
    if "vegetarian" in tags:
        result.extend(["vegetarian", "no_spicy"])
    if spicy in {"none", "mild"}:
        result.extend(["no_spicy", "kid"])
    if role == "risky":
        result = [x for x in result if x not in {"kid", "no_spicy"}]
    return list(dict.fromkeys(result))[:5]


def _avoid_for(d: Dict[str, Any], spicy: str, role: str) -> List[str]:
    result = []
    price = d.get("referencePrice", 0)
    tags = set(d.get("tags", []))
    if spicy in {"medium", "hot"}:
        result.extend(["no_spicy", "kid", "light_taste"])
    if price >= 120:
        result.append("budget_sensitive")
    if "raw" in tags:
        result.extend(["kid", "light_taste"])
    if role == "risky":
        result.append("risk_averse")
    return list(dict.fromkeys(result))


def _enhance_dish(d: Dict[str, Any], r: Dict[str, Any], role: str, rng: random.Random) -> Dict[str, Any]:
    dish = dict(d)
    spicy = _spicy_level(dish, r.get("cuisine", ""), rng)
    dish["dishName"] = dish.get("name", "")
    dish["price"] = dish.get("referencePrice", 0)
    dish["spicyLevel"] = spicy
    dish["tasteTags"] = _taste_tags(dish, spicy, r.get("cuisine", ""))
    dish["recommendedFor"] = _recommended_for(dish, spicy, r, role)
    dish["avoidFor"] = _avoid_for(dish, spicy, role)
    dish["dishEvidence"] = dish.get("reason", "") or "来自合成菜品标签的稳妥建议"
    dish["riskReason"] = dish.get("reason", "") if role == "risky" else ""
    dish["role"] = role
    return dish


def _extra_dish_templates(cuisine: str, avg_price: int) -> List[Dict[str, Any]]:
    base_price = max(18, int(avg_price * 0.35))
    if "川菜" in cuisine or "湘菜" in cuisine:
        return [
            {"name": "清炒时蔬", "reason": "给不吃辣的人留出安全选择", "referencePrice": 28, "tags": ["mild", "vegetarian", "value"]},
            {"name": "招牌小炒肉", "reason": "锅气足，适合重口味聚餐", "referencePrice": max(38, base_price), "tags": ["signature", "spicy"]},
            {"name": "爆辣隐藏菜单", "reason": "辣度高，不适合不能吃辣的人", "referencePrice": max(48, base_price), "tags": ["spicy"]},
        ]
    if "火锅" in cuisine or "烧烤" in cuisine:
        return [
            {"name": "鸳鸯锅底", "reason": "兼顾吃辣和不吃辣的人", "referencePrice": 58, "tags": ["mild", "value"]},
            {"name": "拼盘组合", "reason": "多人分享更划算", "referencePrice": max(88, base_price * 2), "tags": ["signature", "value"]},
            {"name": "重辣蘸料", "reason": "口味刺激但不适合清淡需求", "referencePrice": 12, "tags": ["spicy"]},
        ]
    if "素食" in cuisine or "轻食" in cuisine:
        return [
            {"name": "低脂谷物碗", "reason": "清淡稳妥，适合控预算和健康需求", "referencePrice": max(32, base_price), "tags": ["mild", "vegetarian", "value"]},
            {"name": "烤蔬菜拼盘", "reason": "素食友好，也适合多人分享", "referencePrice": max(42, base_price), "tags": ["vegetarian", "photo_friendly"]},
            {"name": "冷压果蔬汁", "reason": "价格偏高，饱腹感一般", "referencePrice": 42, "tags": []},
        ]
    if "西餐" in cuisine or "咖啡" in cuisine:
        return [
            {"name": "季节沙拉", "reason": "摆盘清爽，约会和拍照都稳", "referencePrice": max(48, base_price), "tags": ["mild", "photo_friendly", "vegetarian"]},
            {"name": "分享小食盘", "reason": "适合两到四人先垫一口", "referencePrice": max(68, base_price), "tags": ["value"]},
            {"name": "限定甜品塔", "reason": "出片强但价格偏高", "referencePrice": max(88, base_price), "tags": ["photo_friendly"]},
        ]
    return [
        {"name": "清爽小菜", "reason": "口味温和，适合照顾不吃辣的人", "referencePrice": 26, "tags": ["mild", "vegetarian", "value"]},
        {"name": "双人分享盘", "reason": "份量适中，适合多人试菜", "referencePrice": max(58, base_price), "tags": ["value"]},
        {"name": "高价限定款", "reason": "价格偏高，预算敏感时慎点", "referencePrice": max(128, base_price * 2), "tags": []},
    ]


def _enhance_dishes(r: Dict[str, Any], rng: random.Random) -> None:
    rec = [_enhance_dish(d, r, "recommended", rng) for d in r.get("recommendedDishes", [])]
    risky = [_enhance_dish(d, r, "risky", rng) for d in r.get("riskyDishes", [])]
    existing = {d.get("name") for d in rec + risky}
    extras = _extra_dish_templates(r.get("cuisine", ""), r.get("avgPrice", 100))
    for idx, extra in enumerate(extras):
        if extra["name"] in existing:
            continue
        role = "risky" if idx == len(extras) - 1 and len(risky) < 3 else "recommended"
        enhanced = _enhance_dish(extra, r, role, rng)
        if role == "risky":
            risky.append(enhanced)
        elif len(rec) < 8:
            rec.append(enhanced)
    r["recommendedDishes"] = rec[:8]
    r["riskyDishes"] = risky[:3]
    r["dishes"] = r["recommendedDishes"] + r["riskyDishes"]


USER_NAMES = {
    "couple": ["晚风和栗子", "约会观察员", "周五见面"],
    "group": ["饭搭子小队", "四人局代表", "聚餐组织者"],
    "solo": ["一个人也要吃好", "午饭快跑", "附近优先"],
    "photo_lover": ["拍照狂魔", "出片研究所", "镜头先吃"],
    "taste_first": ["味觉旅人", "只看锅气", "认真吃饭"],
    "budget_sensitive": ["精打细算", "人均控", "套餐研究员"],
    "family": ["带娃吃饭中", "家庭局记录", "清淡优先"],
}

NAME_PARTS = {
    "high_score_long_queue": ["云顶", "金盏", "澜庭", "松月", "雅集"],
    "high_score_hype": ["滤镜", "花境", "镜里", "浮光", "昼梦"],
    "low_score_stable_taste": ["巷口", "老灶", "烟火", "灶边", "街坊"],
    "taste_good_env_bad": ["炉边", "铁锅", "辣巷", "炭火", "山城"],
    "env_good_food_mid": ["水岸", "栖光", "花房", "慢庭", "月廊"],
    "date_pricey": ["银月", "棠影", "星幕", "云岚", "青榭"],
    "group_not_date": ["聚炉", "大碗", "围坐", "热场", "兄弟"],
    "no_spicy_friendly": ["清禾", "南风", "润园", "苏小", "白露"],
    "vegetarian_friendly": ["青蔬", "谷雨", "素里", "禾光", "绿集"],
    "photo_low_value": ["花镜", "霓光", "落日", "云朵", "绮窗"],
    "budget_service_mid": ["饭点", "小碗", "街角", "米仓", "便当"],
    "nearby_average": ["近邻", "转角", "快手", "楼下", "便捷"],
    "far_worth_trip": ["山外", "远香", "隐舍", "溪谷", "慢行"],
    "package_value": ["合桌", "满盘", "团圆", "锅边", "拼桌"],
    "dish_trap": ["菜单", "试味", "花样", "惊喜", "谨点"],
    "short_queue_plain": ["快吃", "简饭", "轻便", "短等", "即食"],
    "service_good_taste_mid": ["礼遇", "暖厅", "迎客", "稳座", "知味"],
    "quiet_not_photo": ["静处", "清谈", "小隐", "竹声", "无声"],
    "photo_noisy": ["热拍", "声浪", "闪光", "潮间", "喧甜"],
    "business_host": ["宴庭", "上席", "和宴", "雅宴", "鼎席"],
}

NAME_SUFFIXES = ["小馆", "餐厅", "食堂", "酒馆", "料理", "食社", "轩", "坊", "馆", "厨房"]
AREAS = [
    "星澜里商圈", "老城南巷", "翠湖畔", "月牙街", "望京SOHO",
    "银泰中心", "国贸CBD", "五道口", "三里屯", "合生汇",
    "大悦城", "静安寺", "新天地", "陆家嘴", "天河城",
    "春熙路", "太古里", "宽窄巷", "解放碑", "湖滨路",
    "中关村", "西单", "王府井", "南锣鼓巷", "前门大街",
    "大学城后街", "城北美食街", "金融中心大厦", "文创园南区",
]


def _rand_float(rng: random.Random, low: float, high: float) -> float:
    return round(rng.uniform(low, high), 1)


def _rand_int(rng: random.Random, low: int, high: int) -> int:
    return rng.randint(low, high)


def _new_restaurant_name(key: str, index: int) -> str:
    parts = NAME_PARTS.get(key, ["新店"])
    return f"{parts[index % len(parts)]}{NAME_SUFFIXES[index % len(NAME_SUFFIXES)]}{index + 1}"


def _make_base_dishes(cuisine: str, key: str, avg_price: int) -> tuple:
    base = max(24, int(avg_price * 0.35))
    common = _extra_dish_templates(cuisine, avg_price)
    rec = common[:2]
    risky = common[2:3]
    if key in {"photo_low_value", "photo_noisy", "high_score_hype"}:
        rec.append({"name": "花园摆盘甜品", "reason": "摆盘好看但甜度偏高", "referencePrice": max(68, base), "tags": ["photo_friendly"]})
        risky.append({"name": "限定拍照套餐", "reason": "价格偏高，更多是为出片买单", "referencePrice": max(168, base * 3), "tags": ["photo_friendly"]})
    elif key in {"taste_good_env_bad", "low_score_stable_taste", "far_worth_trip"}:
        rec.append({"name": "锅气招牌菜", "reason": "火候足，口味记忆点强", "referencePrice": max(48, base), "tags": ["signature"]})
        risky.append({"name": "重油下酒菜", "reason": "油盐偏重，清淡口味慎点", "referencePrice": max(58, base), "tags": ["heavy_oil", "spicy"]})
    elif key in {"business_host", "date_pricey"}:
        rec.append({"name": "主厨慢炖例菜", "reason": "出品稳，适合正式饭局", "referencePrice": max(128, base * 2), "tags": ["signature", "mild"]})
        risky.append({"name": "高价季节限定", "reason": "预算敏感时不建议盲点", "referencePrice": max(238, base * 3), "tags": []})
    elif key in {"group_not_date", "package_value"}:
        rec.append({"name": "多人分享拼盘", "reason": "分量足，适合四人以上分享", "referencePrice": max(98, base * 2), "tags": ["value"]})
        risky.append({"name": "单人小份菜", "reason": "多人局性价比不高", "referencePrice": max(46, base), "tags": []})
    else:
        rec.append({"name": "稳妥招牌菜", "reason": "口味稳定，适合第一次来", "referencePrice": max(48, base), "tags": ["signature"]})
        risky.append({"name": "高价试验菜", "reason": "反馈分化，保守点菜可跳过", "referencePrice": max(118, base * 2), "tags": []})
    return rec, risky


# ---------------------------------------------------------------------------
# Dish name quality guard
#
# The early synthetic generator used placeholder-like dish names such as
# "高价限定款" and "清爽小菜".  They carried useful structure in other fields,
# but read like tags instead of menu items.  The functions below intentionally
# keep price/risk/user-fit signals in structured fields while forcing dishName
# to come from cuisine-aware generic menu names.

REALISTIC_DISH_POOLS = {
    "川湘菜": [
        "水煮牛肉", "辣子鸡", "干锅花菜", "酸菜鱼", "小炒黄牛肉", "口水鸡",
        "麻婆豆腐", "蒜泥白肉", "剁椒鱼头", "农家小炒肉", "虎皮青椒",
    ],
    "粤菜": [
        "叉烧双拼饭", "玫瑰豉油鸡", "白灼菜心", "干炒牛河", "虾饺",
        "烧鹅饭", "云吞面", "蜜汁叉烧", "豉汁蒸排骨", "艇仔粥",
    ],
    "江浙菜": [
        "东坡肉", "龙井虾仁", "西湖醋鱼", "桂花糖藕", "清炒河虾仁",
        "葱油拌面", "油焖笋", "雪菜黄鱼", "蟹粉豆腐", "酒酿圆子",
    ],
    "火锅": [
        "鲜切牛肉", "毛肚", "黄喉", "鸭血", "手打虾滑", "午餐肉",
        "菌菇拼盘", "蔬菜拼盘", "番茄锅底", "鲜鸭肠",
    ],
    "日料": [
        "三文鱼刺身", "炙烤鳗鱼饭", "牛肉寿喜锅", "炸猪排咖喱饭",
        "玉子烧", "海鲜丼", "味噌汤", "天妇罗拼盘", "照烧鸡腿饭",
    ],
    "韩餐": [
        "石锅拌饭", "部队锅", "辣炒年糕", "泡菜五花肉", "韩式炸鸡",
        "海鲜煎饼", "烤牛五花", "大酱汤", "芝士玉米", "冷面",
    ],
    "西餐": [
        "黑椒牛排", "奶油蘑菇意面", "凯撒鸡肉沙拉", "香煎鳕鱼",
        "牛油果虾仁碗", "番茄肉酱意面", "南瓜浓汤", "烤鸡胸谷物碗",
        "松露奶油蘑菇意面", "香草烤半鸡",
    ],
    "烧烤": [
        "羊肉串", "烤鸡翅", "烤茄子", "烤生蚝", "烤韭菜", "牛油小串",
        "蒜蓉金针菇", "烤掌中宝", "烤五花肉", "锡纸花甲",
    ],
    "甜品": [
        "芋泥麻薯盒子", "提拉米苏", "杨枝甘露", "抹茶千层",
        "草莓奶油蛋糕", "桂花酒酿小圆子", "芝士奶盖茶", "焦糖布丁",
        "伯爵红茶蛋糕", "芒果班戟",
    ],
    "东南亚": [
        "冬阴功汤", "咖喱牛腩饭", "青木瓜沙拉", "海南鸡饭",
        "泰式炒河粉", "椰香咖喱鸡", "香茅烤鸡", "芒果糯米饭",
        "越南牛肉粉", "咖喱蟹",
    ],
    "东北菜": [
        "锅包肉", "地三鲜", "小鸡炖蘑菇", "酸菜白肉锅", "东北大拉皮",
        "酱骨架", "尖椒干豆腐", "溜肉段", "铁锅炖鱼",
    ],
    "云南菜": [
        "汽锅鸡", "野菌炒饭", "薄荷牛肉", "傣味柠檬鱼", "包浆豆腐",
        "香茅草烤鱼", "过桥米线", "酸木瓜鸡", "黑三剁",
    ],
    "鲁菜": [
        "九转大肠", "葱烧海参", "糖醋鲤鱼", "油爆双脆", "扒鸡",
        "芙蓉鸡片", "爆炒腰花", "锅塌豆腐",
    ],
    "轻食": [
        "凯撒鸡肉沙拉", "牛油果虾仁碗", "烤鸡胸谷物碗", "藜麦南瓜沙拉",
        "烟熏三文鱼贝果", "羽衣甘蓝沙拉", "番茄罗勒开放三明治",
    ],
    "快餐": [
        "牛肉汤粉", "卤肉饭", "番茄鸡蛋面", "鸡腿饭", "酸汤米线",
        "葱油拌面", "鲜肉小馄饨", "叉烧双拼饭", "牛腩盖饭",
    ],
}

GENERIC_DISH_NAMES = {
    "高价限定菜", "清爽小菜", "高价试验菜", "高价招牌菜", "低价小菜",
    "试验菜", "限定菜", "高价限定款", "高价季节限定", "限定拍照套餐",
    "锅气招牌菜", "稳妥招牌菜", "多人分享拼盘", "双人分享盘", "分享小食盘",
    "招牌菜", "推荐菜", "普通菜", "特色菜", "拍照菜", "网红菜", "风险菜",
    "踩雷菜", "预算菜", "出片菜", "约会菜", "多人菜", "小菜", "限定甜品塔",
    "拼盘组合", "主厨慢炖例菜", "单人小份菜", "重油下酒菜", "爆辣隐藏菜单",
    "热食套餐", "全餐",
}

GENERIC_DISH_TERMS = [
    "高价", "低价", "限定款", "试验菜", "季节限定", "拍照套餐",
    "分享盘", "分享拼盘", "小食盘",
]

MOJIBAKE_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]


def _dish_pool_key(cuisine: str) -> str:
    if "川菜" in cuisine or "湘菜" in cuisine:
        return "川湘菜"
    if "粤菜" in cuisine:
        return "粤菜"
    if "江浙" in cuisine:
        return "江浙菜"
    if "火锅" in cuisine:
        return "火锅"
    if "日料" in cuisine:
        return "日料"
    if "韩餐" in cuisine:
        return "韩餐"
    if "西餐" in cuisine:
        return "西餐"
    if "烧烤" in cuisine:
        return "烧烤"
    if "甜点" in cuisine or "咖啡" in cuisine:
        return "甜品"
    if "东南亚" in cuisine:
        return "东南亚"
    if "东北" in cuisine:
        return "东北菜"
    if "云南" in cuisine:
        return "云南菜"
    if "鲁菜" in cuisine:
        return "鲁菜"
    if "轻食" in cuisine or "沙拉" in cuisine or "素食" in cuisine:
        return "轻食"
    if "小吃" in cuisine or "快餐" in cuisine:
        return "快餐"
    return "快餐"


def _dish_pool(cuisine: str) -> List[str]:
    return REALISTIC_DISH_POOLS[_dish_pool_key(cuisine)]


def _is_bad_dish_name(name: str) -> bool:
    if not name or len(name.strip()) < 2:
        return True
    if any(ch in name for ch in MOJIBAKE_CHARS):
        return True
    if name in GENERIC_DISH_NAMES:
        return True
    if any(term in name for term in GENERIC_DISH_TERMS):
        return True
    if name.endswith("招牌菜") and len(name) <= 6:
        return True
    if name.endswith("小菜") and len(name) <= 4:
        return True
    return False


def _next_realistic_dish_name(cuisine: str, used_names: set, rng: random.Random, tags: List[str] = None) -> str:
    tags = tags or []
    pool = list(_dish_pool(cuisine))
    if "vegetarian" in tags or "mild" in tags:
        mild_words = ["菜心", "沙拉", "糖藕", "豆腐", "菌菇", "蔬菜", "南瓜", "汤"]
        mild_pool = [name for name in pool if any(word in name for word in mild_words)]
        if mild_pool:
            pool = mild_pool + [name for name in pool if name not in mild_pool]
    elif "spicy" in tags:
        spicy_words = ["辣", "麻", "椒", "酸菜", "小炒", "剁椒", "泡菜"]
        spicy_pool = [name for name in pool if any(word in name for word in spicy_words)]
        if spicy_pool:
            pool = spicy_pool + [name for name in pool if name not in spicy_pool]

    start = rng.randrange(len(pool)) if pool else 0
    for offset in range(len(pool)):
        candidate = pool[(start + offset) % len(pool)]
        if candidate not in used_names:
            return candidate
    for candidate in pool:
        with_prefix = "招牌" + candidate
        if with_prefix not in used_names:
            return with_prefix
    return "家常小炒牛肉"


def _repair_dish_names(r: Dict[str, Any], rng: random.Random) -> int:
    used = set()
    repaired = 0
    for dish in r.get("recommendedDishes", []) + r.get("riskyDishes", []):
        name = dish.get("dishName") or dish.get("name") or ""
        if _is_bad_dish_name(name) or name in used:
            name = _next_realistic_dish_name(r.get("cuisine", ""), used, rng, dish.get("tags", []))
            repaired += 1
        dish["name"] = name
        dish["dishName"] = name
        dish["price"] = dish.get("price", dish.get("referencePrice", 0))
        dish["referencePrice"] = dish.get("referencePrice", dish.get("price", 0))
        used.add(name)
    return repaired


def _extra_dish_templates(cuisine: str, avg_price: int) -> List[Dict[str, Any]]:
    base_price = max(18, int(avg_price * 0.35))
    pool = _dish_pool(cuisine)
    return [
        {"name": pool[0], "reason": "口味稳定，适合作为第一道安全牌", "referencePrice": max(32, base_price), "tags": ["signature"]},
        {"name": pool[1], "reason": "风味清晰，适合多人试菜时分享", "referencePrice": max(42, base_price), "tags": ["value"]},
        {"name": pool[2], "reason": "口味或价格存在取舍，预算敏感或保守点菜时慎点", "referencePrice": max(88, base_price * 2), "tags": []},
    ]


def _make_base_dishes(cuisine: str, key: str, avg_price: int) -> tuple:
    base = max(24, int(avg_price * 0.35))
    pool = _dish_pool(cuisine)
    rec = [
        {"name": pool[0], "reason": "口味稳定，适合第一次来先点", "referencePrice": max(42, base), "tags": ["signature"]},
        {"name": pool[1], "reason": "分量和味道比较稳，适合多人分享", "referencePrice": max(48, base), "tags": ["value"]},
    ]
    risky = [
        {"name": pool[2], "reason": "反馈有分化，保守点菜时可以跳过", "referencePrice": max(78, base * 2), "tags": []}
    ]
    if key in {"photo_low_value", "photo_noisy", "high_score_hype"}:
        rec.append({"name": pool[3], "reason": "摆盘或色彩更适合拍照，但不要只为出片点太多", "referencePrice": max(68, base), "tags": ["photo_friendly"]})
        risky.append({"name": pool[4], "reason": "价格偏高，更多是为仪式感买单", "referencePrice": max(168, base * 3), "tags": ["photo_friendly"]})
    elif key in {"taste_good_env_bad", "low_score_stable_taste", "far_worth_trip"}:
        rec.append({"name": pool[4], "reason": "火候足，口味记忆点强", "referencePrice": max(48, base), "tags": ["signature"]})
        risky.append({"name": pool[5], "reason": "口味较重，不适合清淡或不吃辣的人", "referencePrice": max(58, base), "tags": ["heavy_oil", "spicy"]})
    elif key in {"business_host", "date_pricey"}:
        rec.append({"name": pool[5], "reason": "出品稳，适合需要体面一点的饭局", "referencePrice": max(128, base * 2), "tags": ["signature", "mild"]})
        risky.append({"name": pool[6], "reason": "价格偏高，预算敏感时不建议盲点", "referencePrice": max(238, base * 3), "tags": []})
    elif key in {"group_not_date", "package_value"}:
        rec.append({"name": pool[6], "reason": "分量足，适合四人以上分享", "referencePrice": max(98, base * 2), "tags": ["value"]})
        risky.append({"name": pool[7], "reason": "口味存在偏好门槛，点前先确认同行接受度", "referencePrice": max(46, base), "tags": []})
    else:
        rec.append({"name": pool[3], "reason": "口味稳定，适合作为第一轮点菜", "referencePrice": max(48, base), "tags": ["signature"]})
        risky.append({"name": pool[4], "reason": "反馈分化，保守点菜可跳过", "referencePrice": max(118, base * 2), "tags": []})
    return rec, risky


def _enhance_dishes(r: Dict[str, Any], rng: random.Random) -> None:
    rec = [_enhance_dish(d, r, "recommended", rng) for d in r.get("recommendedDishes", [])]
    risky = [_enhance_dish(d, r, "risky", rng) for d in r.get("riskyDishes", [])]
    existing = {d.get("name") for d in rec + risky}
    extras = _extra_dish_templates(r.get("cuisine", ""), r.get("avgPrice", 100))
    for idx, extra in enumerate(extras):
        if extra["name"] in existing:
            continue
        role = "risky" if idx == len(extras) - 1 and len(risky) < 3 else "recommended"
        enhanced = _enhance_dish(extra, r, role, rng)
        if role == "risky":
            risky.append(enhanced)
        elif len(rec) < 8:
            rec.append(enhanced)
    r["recommendedDishes"] = rec[:8]
    r["riskyDishes"] = risky[:3]
    _repair_dish_names(r, rng)
    r["dishes"] = r["recommendedDishes"] + r["riskyDishes"]


def _make_packages(cuisine: str, avg_price: int, key: str, rec: list) -> list:
    if key not in {"group_not_date", "package_value", "business_host", "date_pricey"}:
        return []
    dishes = [d["name"] for d in rec[:3]]
    people = 4 if key in {"group_not_date", "package_value"} else 2
    price = int(avg_price * people * (0.82 if key in {"package_value", "group_not_date"} else 1.15))
    return [{
        "name": f"{people}人稳妥套餐",
        "type": "group" if people >= 4 else "date",
        "price": price,
        "suitMinPeople": people,
        "suitMaxPeople": people + 1,
        "includedDishes": dishes,
        "valueComment": "合成套餐信号，用于验证预算和多人点菜建议",
    }]


def _make_new_restaurant(rid: str, spec: dict, index: int, seed: int) -> Dict[str, Any]:
    rng = random.Random(seed + index * 131)
    cuisine = rng.choice(spec["cuisines"])
    avg_price = _rand_int(rng, *spec["price"])
    rec, risky = _make_base_dishes(cuisine, spec["key"], avg_price)
    score_profile = spec["scores"]
    r = {
        "id": rid,
        "name": _new_restaurant_name(spec["key"], index),
        "cuisine": cuisine,
        "area": rng.choice(AREAS),
        "avgPrice": avg_price,
        "distanceMinutes": _rand_int(rng, *spec["distance"]),
        "platformRating": _rand_float(rng, *spec["platform"]),
        "reviewCount": _rand_int(rng, 180, 5800),
        "tasteScore": _rand_float(rng, *score_profile["tasteScore"]),
        "ingredientScore": _rand_float(rng, *score_profile["ingredientScore"]),
        "consistencyScore": _rand_float(rng, *score_profile["consistencyScore"]),
        "environmentScore": _rand_float(rng, *score_profile["environmentScore"]),
        "serviceScore": _rand_float(rng, *score_profile["serviceScore"]),
        "valueScore": _rand_float(rng, *score_profile["valueScore"]),
        "photoSocialScore": _rand_float(rng, *score_profile["photoSocialScore"]),
        "waitingRisk": spec.get("risks", {}).get("waitingRisk", "low"),
        "fakeReviewRisk": spec.get("risks", {}).get("fakeReviewRisk", "none"),
        "influencerHypeRisk": spec.get("risks", {}).get("influencerHypeRisk", "none"),
        "preparedFoodRisk": spec.get("risks", {}).get("preparedFoodRisk", "none"),
        "recentTrend": rng.choice(["stable", "stable", "rising", "declining", "volatile"]),
        "recentNegativeSignals": [],
        "queueInfo": {
            "isQueuing": spec["wait"][1] > 20,
            "estimatedWaitMinutes": _rand_int(rng, *spec["wait"]),
            "onlineQueueAvailable": spec["wait"][1] > 20,
            "peakHours": "18:00-20:30",
        },
        "recommendedDishes": rec,
        "riskyDishes": risky,
        "packages": _make_packages(cuisine, avg_price, spec["key"], rec),
        "reviews": [],
        "tags": list(dict.fromkeys(spec["tags"])),
    }
    if spec["key"] in {"dish_trap", "high_score_hype", "photo_low_value"}:
        r["recentNegativeSignals"] = [
            {"type": "inconsistent_quality", "severity": "medium", "description": "部分菜品反馈分化，点菜需要避坑"}
        ]
    if spec["key"] in {"high_score_long_queue", "high_score_hype"}:
        r["recentNegativeSignals"].append(
            {"type": "queue_excessive", "severity": "high", "description": "高峰等待时间偏长"}
        )
    return r


def _expand_restaurants(restaurants: List[Dict[str, Any]], target_count: int, seed: int) -> List[Dict[str, Any]]:
    result = deepcopy(restaurants)
    if len(result) >= target_count:
        return result[:target_count]

    existing_ids = {r.get("id") for r in result}
    next_num = 1
    for r in result:
        rid = str(r.get("id", ""))
        if rid.startswith("r") and rid[1:].isdigit():
            next_num = max(next_num, int(rid[1:]) + 1)

    generated_index = 0
    while len(result) < target_count:
        for spec in SCENARIO_ARCHETYPES:
            for _ in range(spec["count"]):
                if len(result) >= target_count:
                    break
                rid = f"r{next_num:03d}"
                next_num += 1
                if rid in existing_ids:
                    continue
                result.append(_make_new_restaurant(rid, spec, generated_index, seed))
                existing_ids.add(rid)
                generated_index += 1
            if len(result) >= target_count:
                break
    return result


def _pick_review_dish(r: Dict[str, Any], aspect: str, rng: random.Random) -> str:
    dishes = r.get("recommendedDishes", [])
    if aspect in {"price", "group"}:
        value_dishes = [d for d in dishes if "budget" in d.get("recommendedFor", []) or "group" in d.get("recommendedFor", [])]
        dishes = value_dishes or dishes
    if aspect == "spicy":
        spicy = [d for d in r.get("dishes", []) if d.get("spicyLevel") in {"medium", "hot"}]
        dishes = spicy or dishes
    if not dishes:
        return ""
    return rng.choice(dishes).get("name", "")


def _review_specs(r: Dict[str, Any], archetype: str) -> List[Tuple[str, str, str]]:
    wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    specs = [  # type: List[Tuple[str, str, str]]
        ("taste", "positive" if r.get("tasteScore", 0) >= 4.0 else "neutral", "taste_first"),
        ("dish", "positive", "taste_first"),
        ("environment", "positive" if r.get("environmentScore", 0) >= 4.0 else "neutral", "couple"),
        ("wait", "negative" if wait >= 30 else "positive", "solo"),
        ("price", "positive" if r.get("valueScore", 0) >= 4.0 else "neutral", "budget_sensitive"),
        ("service", "positive" if r.get("serviceScore", 0) >= 4.0 else "neutral", "group"),
        ("photo", "positive" if r.get("photoSocialScore", 0) >= 4.0 else "neutral", "photo_lover"),
        ("noise", "negative" if r.get("noiseLevel") == "high" else "neutral", "couple"),
        ("spicy", "positive" if r.get("noSpicyOptions") != "low" else "negative", "family"),
    ]
    if archetype == "photo_hype":
        specs.append(("hype", "negative", "photo_lover"))
    if archetype == "taste_shop":
        specs.append(("environment", "negative", "group"))
    if archetype in {"diet_friendly", "group_value"}:
        specs.append(("group", "positive", "group"))
    return specs[:11]


def _review_text(r: Dict[str, Any], aspect: str, sentiment: str, dish: str, rng: random.Random) -> Tuple[str, str, List[str]]:
    name = r.get("name", "这家店")
    wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    price = r.get("avgPrice", 0)
    options = {
        "taste": {
            "positive": [f"{dish or name}的味道比预期稳，调味有记忆点，不是只靠环境撑着。", f"冲着口味来不失望，{dish or '招牌菜'}出品稳定，适合认真吃饭。"],
            "neutral": [f"味道不算惊艳但也不翻车，{dish or '主菜'}属于稳妥型。"],
            "negative": [f"口味有点飘，{dish or '招牌菜'}这次没有评论里说得那么稳。"],
        },
        "dish": {
            "positive": [f"{dish or '推荐菜'}可以点，份量和味道都比较稳，适合先作为安全牌。"],
            "neutral": [f"{dish or '菜品'}中规中矩，适合凑单，但不是非点不可。"],
            "negative": [f"{dish or '这道菜'}不太建议盲点，价格和表现有点不匹配。"],
        },
        "environment": {
            "positive": [f"环境比较舒服，聊天不会太费劲，适合约会或小范围聚餐。"],
            "neutral": [f"环境普通但干净，重点还是看吃饭本身。"],
            "negative": [f"环境有点局促，坐满之后聊天体验一般。"],
        },
        "wait": {
            "positive": [f"到店基本没怎么等，动线清楚，适合不想耗时间的时候。"],
            "neutral": [f"高峰会等一会儿，建议提前看取号状态。"],
            "negative": [f"排队大概 {wait} 分钟，临时饭局会有点拖节奏。"],
        },
        "price": {
            "positive": [f"人均大概 {price} 元，按这个出品算比较好接受。"],
            "neutral": [f"人均 {price} 元左右，预算卡得紧的话需要控制点菜。"],
            "negative": [f"价格偏高，想吃得舒服容易超过预期预算。"],
        },
        "service": {
            "positive": [f"服务响应挺快，催菜和加水都比较顺。"],
            "neutral": [f"服务正常，不算加分也不太扣分。"],
            "negative": [f"忙起来服务会断档，适合心理预期放低一点。"],
        },
        "photo": {
            "positive": [f"拍照确实出片，{dish or '摆盘'}也比较上镜。"],
            "neutral": [f"能拍，但不建议只为了出片专门来。"],
            "negative": [f"照片比现场更好看，实际体验没有那么惊艳。"],
        },
        "noise": {
            "positive": [f"店里不吵，适合慢慢聊。"],
            "neutral": [f"音量中等，普通朋友局没问题。"],
            "negative": [f"人多的时候偏吵，不太适合需要安静聊天的饭局。"],
        },
        "spicy": {
            "positive": [f"不吃辣也有选择，{dish or '清淡菜'}比较安全。"],
            "neutral": [f"有些菜偏辣，点菜前最好确认辣度。"],
            "negative": [f"辣菜占比高，不吃辣的人选择会比较受限。"],
        },
        "hype": {
            "negative": [f"热度挺高也确实出片，但排队和价格会放大期待差。"],
            "neutral": [f"网红感明显，适合拍照，但不要按口味天花板期待。"],
            "positive": [f"虽然热门，但出品没有明显翻车，适合有拍照需求的人。"],
        },
        "group": {
            "positive": [f"多人点菜比较好搭，非辣和共享菜都能照顾到。"],
            "neutral": [f"多人来也可以，但最好提前确认桌位。"],
            "negative": [f"桌距和菜量对多人局不算友好。"],
        },
    }
    text = rng.choice(options.get(aspect, options["taste"]).get(sentiment, options["taste"]["neutral"]))
    if dish and dish not in text and aspect in {"taste", "dish", "photo", "spicy"}:
        text = f"{text} 这次提到的菜是{dish}。"
    evidence_span = text.split("，")[0].replace("。", "")
    tags = _review_tags(aspect, sentiment)
    return text, evidence_span, tags


def _review_tags(aspect: str, sentiment: str) -> List[str]:
    mapping = {
        "taste": ("口味好", "口味一般", "口味差"),
        "dish": ("招牌", "出品稳定", "不稳定"),
        "environment": ("环境好", "环境一般", "环境一般"),
        "wait": ("出餐快", "等位久", "等位久"),
        "price": ("性价比高", "价格高", "价格高"),
        "service": ("服务好", "服务一般", "服务一般"),
        "photo": ("拍照出片", "拍照一般", "网红溢价"),
        "noise": ("安静", "环境一般", "太吵"),
        "spicy": ("清淡", "够辣", "太辣"),
        "hype": ("拍照出片", "网红溢价", "网红溢价"),
        "group": ("分量足", "适合聚餐", "桌位一般"),
    }
    labels = mapping.get(aspect, mapping["taste"])
    idx = {"positive": 0, "neutral": 1, "negative": 2}.get(sentiment, 1)
    return [labels[idx]]


def _enhance_reviews(r: Dict[str, Any], archetype: str, rng: random.Random) -> None:
    specs = _review_specs(r, archetype)
    reviews = []
    base_date = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
    shop_name = r.get("name", "这家店")
    area = r.get("area", "")
    for idx, (aspect, sentiment, user_type) in enumerate(specs):
        dish = _pick_review_dish(r, aspect, rng)
        content, evidence, tags = _review_text(r, aspect, sentiment, dish, rng)
        context_prefix = rng.choice([
            f"在{area}吃{shop_name}，",
            f"{shop_name}这次体验是，",
            f"这次到{shop_name}，",
        ])
        content = context_prefix + content
        evidence = (context_prefix + evidence)[:48]
        rating_base = {"positive": rng.choice([4, 5]), "neutral": rng.choice([3, 4]), "negative": rng.choice([2, 3])}[sentiment]
        review_id = f"{r.get('id')}-rev-{idx + 1:02d}"
        reviews.append(
            {
                "id": review_id,
                "reviewId": review_id,
                "userName": rng.choice(USER_NAMES[user_type]),
                "userType": user_type,
                "content": content,
                "rating": rating_base,
                "tags": tags,
                "aspects": [aspect],
                "sentiment": sentiment,
                "evidenceSpan": evidence,
                "mentionedDishes": [dish] if dish else [],
                "date": (base_date - timedelta(days=idx * rng.randint(2, 5))).isoformat().replace("+00:00", "Z"),
            }
        )
    r["reviews"] = reviews


def enhance(restaurants: List[Dict[str, Any]], seed: int = SEED, target_count: int = DEFAULT_TARGET_COUNT) -> List[Dict[str, Any]]:
    enhanced = _expand_restaurants(restaurants, target_count, seed)
    for idx, r in enumerate(enhanced):
        rng = random.Random(seed + idx * 97)
        archetype = _infer_archetype(r)
        _enhance_queue(r, archetype)
        _add_aliases_and_group_fields(r, archetype)
        _enhance_dishes(r, rng)
        _enhance_reviews(r, archetype, rng)
    return enhanced


def main() -> int:
    parser = argparse.ArgumentParser(description="Enhance synthetic restaurant data.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--target-count", type=int, default=DEFAULT_TARGET_COUNT)
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    data = json.loads(input_path.read_text(encoding="utf-8"))
    restaurants = data.get("restaurants", [])
    data["restaurants"] = enhance(restaurants, args.seed, args.target_count)
    data.setdefault("meta", {})
    data["meta"].update(
        {
            "synthetic": True,
            "source": "generated_demo_data",
            "seed": args.seed,
            "dataNote": "合成虚构餐厅数据，仅用于验证饭局决策 Copilot 的产品逻辑，不代表真实消费建议。",
        }
    )
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"enhanced {len(restaurants)} restaurants to {len(data['restaurants'])} -> {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
