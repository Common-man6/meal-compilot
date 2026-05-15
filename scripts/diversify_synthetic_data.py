# -*- coding: utf-8 -*-
"""P0 synthetic data diversification.

This script is deterministic and only changes synthetic demo data. It enriches
restaurants with priceTier, qualityPositioning, and waitProfile, then appends a
small set of restaurants only when diversity targets are not yet met.
"""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "restaurants.json"
REPORT_PATH = ROOT / "docs" / "data_quality_report.md"
RANDOM = random.Random(20260511)


def read_text_compat(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_bytes().decode("utf-8", errors="ignore")


CORE_CUISINES = ["川菜", "湘菜", "火锅", "粤菜", "日料", "西餐", "烧烤", "韩餐", "江浙菜"]
CORE_CUISINE_ALIASES = {
    "川菜": ["川菜", "中餐-川菜"],
    "湘菜": ["湘菜", "中餐-湘菜"],
    "火锅": ["火锅"],
    "粤菜": ["粤菜", "中餐-粤菜"],
    "日料": ["日料"],
    "西餐": ["西餐"],
    "烧烤": ["烧烤"],
    "韩餐": ["韩餐"],
    "江浙菜": ["江浙菜", "中餐-江浙菜"],
}
TARGET_CORE_TIERS = ["budget", "mid", "premium"]
VALID_WAIT_CAUSES = {
    "taste_demand", "influencer_hype", "limited_seats",
    "peak_hour", "service_slow", "unknown",
}
ANSWER_FIELDS = {
    "shouldRecommend", "expectedRank", "targetRank", "forceTop",
    "bestForQuery", "answerLabel", "queryToRestaurant",
    "isBestForThisInput", "recommendForInput",
}
BAD_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]
BAD_DISH_TERMS = [
    "高价限定菜", "清爽小菜", "高价试验菜", "高价招牌菜",
    "低价小菜", "试验菜", "限定菜", "推荐菜", "普通菜",
    "特色菜", "拍照菜", "网红菜", "风险菜", "踩雷菜",
    "预算菜", "出片菜", "约会菜", "多人菜",
]


DISH_POOLS = {
    "川菜": ["水煮牛肉", "辣子鸡", "干锅花菜", "酸菜鱼", "小炒黄牛肉", "口水鸡", "麻婆豆腐", "蒜泥白肉", "剁椒鱼头"],
    "湘菜": ["小炒黄牛肉", "剁椒鱼头", "辣椒炒肉", "口味虾", "腊味合蒸", "酸豆角肉末", "擂辣椒皮蛋", "干锅牛蛙"],
    "火锅": ["鲜切牛肉", "毛肚", "黄喉", "鸭血", "手打虾滑", "菌菇拼盘", "蔬菜拼盘", "鲜鸭肠"],
    "粤菜": ["玫瑰豉油鸡", "白灼菜心", "干炒牛河", "虾饺", "烧鹅饭", "云吞面", "蜜汁叉烧", "清蒸石斑"],
    "日料": ["三文鱼刺身", "炙烤鳗鱼饭", "牛肉寿喜锅", "炸猪排咖喱饭", "玉子烧", "海鲜丼", "味噌汤", "天妇罗拼盘"],
    "西餐": ["黑椒牛排", "奶油蘑菇意面", "凯撒鸡肉沙拉", "香煎鳕鱼", "牛油果虾仁碗", "番茄肉酱意面", "南瓜浓汤", "烤鸡胸谷物碗"],
    "烧烤": ["羊肉串", "烤鸡翅", "烤茄子", "烤生蚝", "烤韭菜", "牛油小串", "蒜蓉金针菇", "烤掌中宝"],
    "韩餐": ["石锅拌饭", "部队锅", "辣炒年糕", "泡菜五花肉", "韩式炸鸡", "海鲜煎饼", "烤牛五花", "大酱汤"],
    "江浙菜": ["东坡肉", "龙井虾仁", "西湖醋鱼", "桂花糖藕", "清炒河虾仁", "葱油拌面", "油焖笋", "雪菜黄鱼"],
}

NAME_STEMS = {
    "川菜": ["锦府", "椒堂", "蜀味", "山城", "椒香"],
    "湘菜": ["湘炉", "潇湘", "辣院", "湘里", "洞庭"],
    "火锅": ["沸堂", "红炉", "牛鼎", "涮坊", "锅境"],
    "粤菜": ["澜庭", "粤轩", "金宴", "港味", "云禧"],
    "日料": ["和亭", "旬味", "樱割", "青岚", "海町"],
    "西餐": ["莫奈", "橄榄", "柏悦", "银匙", "炉边"],
    "烧烤": ["炭火", "夜炉", "串巷", "炙屋", "火塘"],
    "韩餐": ["首尔", "韩庭", "釜山", "石锅", "梨院"],
    "江浙菜": ["江南", "湖月", "临水", "杭味", "苏园"],
}


def main() -> None:
    data = json.loads(read_text_compat(DATA_PATH))
    restaurants = data.get("restaurants", [])

    for restaurant in restaurants:
        enrich_restaurant(restaurant)

    added = append_missing_diversity(restaurants)
    data["restaurants"] = restaurants
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    metrics = analyze(restaurants)
    write_report(metrics, added)
    print(json.dumps({
        "restaurants": len(restaurants),
        "added": added,
        "priceTier": metrics["price_tier_dist"],
        "waitCause": metrics["wait_cause_dist"],
        "premium_tasty": metrics["premium_tasty_count"],
        "long_wait_taste": metrics["long_wait_taste_count"],
        "high_price_low_wait_stable": metrics["high_price_low_wait_stable_count"],
    }, ensure_ascii=False, indent=2))


def append_missing_diversity(restaurants: list[dict[str, Any]]) -> int:
    added = 0
    next_id = _next_restaurant_number(restaurants)

    while (
        _count_premium_tasty(restaurants) < 16
        or _count_long_wait_taste(restaurants) < 16
        or _count_high_taste_demand(restaurants) < 12
    ):
        cuisine = CORE_CUISINES[added % len(CORE_CUISINES)]
        restaurant = make_restaurant(
            rid=f"r{next_id:02d}",
            cuisine=cuisine,
            archetype="premium_taste_long_wait",
            index=added + 1,
        )
        restaurants.append(restaurant)
        added += 1
        next_id += 1
        if added > 30:
            break

    stable_added = 0
    while _count_high_price_low_wait_stable(restaurants) < 15:
        cuisine = CORE_CUISINES[(stable_added + 3) % len(CORE_CUISINES)]
        restaurant = make_restaurant(
            rid=f"r{next_id:02d}",
            cuisine=cuisine,
            archetype="premium_low_wait_stable",
            index=stable_added,
        )
        restaurants.append(restaurant)
        added += 1
        stable_added += 1
        next_id += 1
        if stable_added > 20:
            break

    gradient_added = append_missing_core_price_tiers(restaurants, next_id)
    added += gradient_added
    next_id += gradient_added

    for restaurant in restaurants:
        enrich_restaurant(restaurant)
    return added


def append_missing_core_price_tiers(restaurants: list[dict[str, Any]], next_id: int) -> int:
    added = 0
    for cuisine, aliases in CORE_CUISINE_ALIASES.items():
        existing_tiers = {
            r.get("priceTier")
            for r in restaurants
            if r.get("cuisine") in aliases and r.get("priceTier")
        }
        for tier in TARGET_CORE_TIERS:
            if tier in existing_tiers:
                continue
            restaurant = make_restaurant(
                rid=f"r{next_id + added:02d}",
                cuisine=cuisine,
                archetype="premium_low_wait_stable",
                index=added + 20,
            )
            apply_core_tier_profile(restaurant, tier)
            restaurants.append(restaurant)
            added += 1
            existing_tiers.add(tier)
    return added


def apply_core_tier_profile(restaurant: dict[str, Any], tier: str) -> None:
    if tier == "budget":
        avg_price = RANDOM.randint(55, 85)
        restaurant.update({
            "avgPrice": avg_price,
            "priceTier": "budget",
            "qualityPositioning": "hidden_gem",
            "tasteScore": _rf(4.0, 4.35),
            "ingredientScore": _rf(3.8, 4.2),
            "environmentScore": _rf(3.1, 3.8),
            "serviceScore": _rf(3.1, 3.8),
            "valueScore": _rf(4.2, 4.7),
            "photoSocialScore": _rf(2.7, 3.5),
            "photoScore": _rf(2.7, 3.5),
            "consistencyScore": _rf(3.9, 4.35),
            "distanceMinutes": RANDOM.randint(6, 24),
            "influencerHypeRisk": "low",
            "consistencyRisk": "medium",
            "serviceRisk": "medium",
            "noiseRisk": "medium",
        })
        wait = RANDOM.randint(5, 18)
        queue_risk = "low" if wait <= 10 else "medium"
        wait_cause = "peak_hour"
    elif tier == "mid":
        avg_price = RANDOM.randint(105, 155)
        restaurant.update({
            "avgPrice": avg_price,
            "priceTier": "mid",
            "qualityPositioning": "balanced",
            "tasteScore": _rf(4.15, 4.55),
            "ingredientScore": _rf(4.0, 4.4),
            "environmentScore": _rf(3.6, 4.25),
            "serviceScore": _rf(3.6, 4.25),
            "valueScore": _rf(3.6, 4.25),
            "photoSocialScore": _rf(3.2, 4.0),
            "photoScore": _rf(3.2, 4.0),
            "consistencyScore": _rf(4.0, 4.45),
            "distanceMinutes": RANDOM.randint(8, 28),
            "influencerHypeRisk": "medium",
            "consistencyRisk": "low",
            "serviceRisk": "medium",
            "noiseRisk": "medium",
        })
        wait = RANDOM.randint(10, 30)
        queue_risk = "medium"
        wait_cause = "peak_hour"
    else:
        avg_price = RANDOM.randint(180, 260)
        restaurant.update({
            "avgPrice": avg_price,
            "priceTier": "premium",
            "qualityPositioning": "taste_driven",
            "tasteScore": _rf(4.45, 4.8),
            "ingredientScore": _rf(4.35, 4.75),
            "environmentScore": _rf(3.7, 4.4),
            "serviceScore": _rf(3.8, 4.45),
            "valueScore": _rf(2.9, 3.6),
            "photoSocialScore": _rf(3.0, 3.9),
            "photoScore": _rf(3.0, 3.9),
            "consistencyScore": _rf(4.35, 4.7),
            "distanceMinutes": RANDOM.randint(10, 34),
            "influencerHypeRisk": "low",
            "consistencyRisk": "low",
            "serviceRisk": "medium",
            "noiseRisk": "medium",
        })
        wait = RANDOM.randint(20, 45)
        queue_risk = "high" if wait >= 35 else "medium"
        wait_cause = "taste_demand"

    wait_profile = make_wait_profile(wait, queue_risk, wait_cause, "core_gradient")
    restaurant["waitProfile"] = wait_profile
    restaurant["queueInfo"] = {
        "isQueuing": wait > 10,
        "estimatedWaitMinutes": wait,
        "onlineQueueAvailable": wait_profile["onlineQueueSupported"],
        "peakHours": "18:00-20:30" if wait > 8 else "",
        "queueRisk": queue_risk,
        "maxWorthWaitMinutes": max(15, min(50, wait)),
    }


def make_restaurant(rid: str, cuisine: str, archetype: str, index: int) -> dict[str, Any]:
    if archetype == "premium_taste_long_wait":
        avg_price = RANDOM.randint(180, 380)
        estimated_wait = RANDOM.randint(42, 78)
        wait_cause = "taste_demand" if index % 3 != 0 else "limited_seats"
        queue_risk = "high"
        positioning = "taste_driven"
        scores = {
            "tasteScore": _rf(4.6, 4.95),
            "ingredientScore": _rf(4.5, 4.9),
            "consistencyScore": _rf(4.35, 4.8),
            "environmentScore": _rf(3.5, 4.4),
            "serviceScore": _rf(3.5, 4.3),
            "valueScore": _rf(2.8, 3.5),
            "photoSocialScore": _rf(2.8, 3.8),
        }
        risks = {"influencerHypeRisk": "low", "consistencyRisk": "low", "serviceRisk": "medium", "noiseRisk": "medium"}
    else:
        avg_price = RANDOM.randint(190, 430)
        estimated_wait = RANDOM.randint(0, 14)
        wait_cause = "peak_hour" if index % 2 == 0 else "unknown"
        queue_risk = "low"
        positioning = "business_friendly" if cuisine in {"粤菜", "西餐", "江浙菜", "日料"} else "balanced"
        scores = {
            "tasteScore": _rf(4.3, 4.75),
            "ingredientScore": _rf(4.25, 4.8),
            "consistencyScore": _rf(4.35, 4.85),
            "environmentScore": _rf(4.25, 4.9),
            "serviceScore": _rf(4.25, 4.85),
            "valueScore": _rf(2.5, 3.4),
            "photoSocialScore": _rf(3.5, 4.4),
        }
        risks = {"influencerHypeRisk": "none", "consistencyRisk": "low", "serviceRisk": "low", "noiseRisk": "low"}

    name = unique_name(cuisine, rid, archetype)
    dishes = make_dishes(cuisine, avg_price, archetype)
    recommended = [d for d in dishes if "risk_averse" not in d["avoidFor"]][:5]
    risky = [d for d in dishes if d["avoidFor"]][:2]
    reviews = make_reviews(rid, name, cuisine, archetype, estimated_wait)
    wait_profile = make_wait_profile(estimated_wait, queue_risk, wait_cause, archetype)

    restaurant = {
        "id": rid,
        "restaurantId": rid,
        "name": name,
        "restaurantName": name,
        "cuisine": cuisine,
        "area": RANDOM.choice(["静安寺", "望京", "珠江新城", "三里屯", "陆家嘴", "滨江", "科技园"]),
        "businessArea": "",
        "avgPrice": avg_price,
        "priceTier": infer_price_tier(avg_price),
        "qualityPositioning": positioning,
        "distanceMinutes": RANDOM.randint(8, 36),
        "platformRating": _rf(4.2, 4.8),
        "platformScore": 0,
        "reviewCount": RANDOM.randint(800, 4200),
        "tags": make_tags(cuisine, archetype),
        **scores,
        "photoScore": scores["photoSocialScore"],
        "waitingRisk": queue_risk,
        "fakeReviewRisk": "none",
        "preparedFoodRisk": "none",
        "recentTrend": "stable" if archetype == "premium_low_wait_stable" else "rising",
        "recentNegativeSignals": [],
        "queueInfo": {
            "isQueuing": estimated_wait > 10,
            "estimatedWaitMinutes": estimated_wait,
            "onlineQueueAvailable": wait_profile["onlineQueueSupported"],
            "peakHours": "18:00-20:30" if estimated_wait > 8 else "",
            "queueRisk": queue_risk,
            "maxWorthWaitMinutes": max(15, min(50, estimated_wait)),
        },
        "waitProfile": wait_profile,
        "recommendedDishes": recommended,
        "riskyDishes": risky,
        "dishes": dishes,
        "packages": make_packages(dishes, avg_price),
        "reviews": reviews,
        "goodForDating": "medium",
        "goodForGroup": "medium",
        "goodForSolo": "medium",
        "goodForPhoto": "medium",
        "goodForBusiness": "high" if archetype == "premium_low_wait_stable" else "medium",
        "goodForKids": "medium",
        "noSpicyOptions": "medium" if cuisine in {"川菜", "湘菜", "火锅", "烧烤", "韩餐"} else "high",
        "vegetarianOptions": "medium",
        "kidFriendly": "medium",
        "groupTableAvailability": "medium",
        "noiseLevel": "medium",
        "perPersonBudgetFit": {"budget": "low", "mid": "medium", "premium": "high", "luxury": "high"},
        "hygieneRisk": "none",
        **risks,
    }
    restaurant["businessArea"] = restaurant["area"]
    restaurant["platformScore"] = restaurant["platformRating"]
    return restaurant


def enrich_restaurant(r: dict[str, Any]) -> None:
    avg_price = int(r.get("avgPrice") or 0)
    r["priceTier"] = r.get("priceTier") or infer_price_tier(avg_price)
    r["qualityPositioning"] = r.get("qualityPositioning") or infer_quality_positioning(r)
    r["waitProfile"] = normalize_wait_profile(r)
    queue = r.setdefault("queueInfo", {})
    queue["estimatedWaitMinutes"] = int(queue.get("estimatedWaitMinutes") or r["waitProfile"]["estimatedWaitMinutes"])
    queue["queueRisk"] = queue.get("queueRisk") or r["waitProfile"]["queueRisk"]
    queue["onlineQueueAvailable"] = bool(queue.get("onlineQueueAvailable", r["waitProfile"]["onlineQueueSupported"]))
    queue["maxWorthWaitMinutes"] = int(queue.get("maxWorthWaitMinutes") or max(15, min(50, queue["estimatedWaitMinutes"])))
    if "isQueuing" not in queue:
        queue["isQueuing"] = queue["estimatedWaitMinutes"] > 10
    if "peakHours" not in queue:
        queue["peakHours"] = "18:00-20:30" if queue["estimatedWaitMinutes"] > 8 else ""
    normalize_reviews(r)


def normalize_reviews(r: dict[str, Any]) -> None:
    for idx, review in enumerate(r.get("reviews", []) or [], start=1):
        review.setdefault("reviewId", f"{r.get('id', 'restaurant')}-rv-{idx:02d}")
        review.setdefault("id", review["reviewId"])
        review.setdefault("userName", f"合成用户{idx:02d}")
        review.setdefault("userType", "general")
        review.setdefault("tags", review.get("aspects", []))
        review.setdefault("aspects", [])
        review.setdefault("sentiment", "neutral")
        review.setdefault("evidenceSpan", review.get("content", "")[:28])
        review.setdefault("mentionedDishes", [])


def normalize_wait_profile(r: dict[str, Any]) -> dict[str, Any]:
    existing = r.get("waitProfile") if isinstance(r.get("waitProfile"), dict) else {}
    queue = r.get("queueInfo") if isinstance(r.get("queueInfo"), dict) else {}
    est = int(existing.get("estimatedWaitMinutes", queue.get("estimatedWaitMinutes", 0)) or 0)
    est = max(0, min(180, est))
    queue_risk = existing.get("queueRisk") or queue.get("queueRisk") or infer_queue_risk(est)
    wait_cause = existing.get("waitCause") or infer_wait_cause(r, est)
    if wait_cause not in VALID_WAIT_CAUSES:
        wait_cause = "unknown"
    off_peak = int(existing.get("offPeakWaitMinutes", infer_off_peak_wait(est, wait_cause)) or 0)
    off_peak = max(0, min(est, off_peak))
    online = existing.get("onlineQueueSupported")
    if online is None:
        online = bool(queue.get("onlineQueueAvailable", est >= 25 and wait_cause != "service_slow"))
    reservation = existing.get("reservationSupported")
    if reservation is None:
        reservation = r.get("priceTier") in {"premium", "luxury"} or r.get("goodForBusiness") == "high"
    lead = int(existing.get("suggestedQueueLeadMinutes", max(0, est - off_peak)) or 0)
    return {
        "estimatedWaitMinutes": est,
        "queueRisk": queue_risk if queue_risk in {"low", "medium", "high"} else infer_queue_risk(est),
        "waitCause": wait_cause,
        "onlineQueueSupported": bool(online),
        "reservationSupported": bool(reservation),
        "offPeakWaitMinutes": off_peak,
        "suggestedQueueLeadMinutes": max(0, min(120, lead)),
    }


def infer_price_tier(price: int) -> str:
    if price <= 80:
        return "budget"
    if price <= 150:
        return "mid"
    if price <= 250:
        return "premium"
    return "luxury"


def infer_quality_positioning(r: dict[str, Any]) -> str:
    taste = float(r.get("tasteScore") or 0)
    env = float(r.get("environmentScore") or 0)
    photo = float(r.get("photoSocialScore", r.get("photoScore", 0)) or 0)
    value = float(r.get("valueScore") or 0)
    hype = r.get("influencerHypeRisk")
    if hype == "high" and photo >= 4.2:
        return "hype_driven"
    if taste >= 4.5 and float(r.get("consistencyScore") or 0) >= 4.3:
        return "taste_driven"
    if env >= 4.4 and taste < 4.3:
        return "environment_driven"
    if value >= 4.4 and int(r.get("avgPrice") or 0) <= 100:
        return "hidden_gem"
    if r.get("goodForBusiness") == "high":
        return "business_friendly"
    return "balanced"


def infer_wait_cause(r: dict[str, Any], est: int) -> str:
    taste = float(r.get("tasteScore") or 0)
    consistency = float(r.get("consistencyScore") or 0)
    photo = float(r.get("photoSocialScore", r.get("photoScore", 0)) or 0)
    hype = r.get("influencerHypeRisk")
    service_risk = r.get("serviceRisk")
    if est < 20:
        return "unknown" if est <= 8 else "peak_hour"
    if hype == "high" and photo >= 4.2:
        return "influencer_hype"
    if service_risk == "high":
        return "service_slow"
    if taste >= 4.5 and consistency >= 4.2 and hype in {"none", "low", None}:
        return "taste_demand"
    if taste >= 4.2 and est >= 30:
        return "limited_seats"
    return "peak_hour"


def infer_queue_risk(est: int) -> str:
    if est >= 35:
        return "high"
    if est >= 15:
        return "medium"
    return "low"


def infer_off_peak_wait(est: int, wait_cause: str) -> int:
    if wait_cause == "influencer_hype":
        return int(est * 0.65)
    if wait_cause == "taste_demand":
        return int(est * 0.6)
    if wait_cause == "limited_seats":
        return int(est * 0.55)
    if wait_cause == "peak_hour":
        return int(est * 0.45)
    if wait_cause == "service_slow":
        return int(est * 0.8)
    return int(est * 0.7)


def make_wait_profile(est: int, queue_risk: str, wait_cause: str, archetype: str) -> dict[str, Any]:
    off_peak = infer_off_peak_wait(est, wait_cause)
    return {
        "estimatedWaitMinutes": est,
        "queueRisk": queue_risk,
        "waitCause": wait_cause,
        "onlineQueueSupported": est >= 25 and wait_cause != "service_slow",
        "reservationSupported": archetype == "premium_low_wait_stable",
        "offPeakWaitMinutes": off_peak,
        "suggestedQueueLeadMinutes": max(0, est - off_peak),
    }


def make_tags(cuisine: str, archetype: str) -> list[str]:
    tags = [cuisine, "合成数据"]
    if archetype == "premium_taste_long_wait":
        tags.extend(["味道优先", "出品稳定", "适合提前规划"])
    else:
        tags.extend(["体验稳定", "商务约会", "低等待"])
    return tags


def make_dishes(cuisine: str, avg_price: int, archetype: str) -> list[dict[str, Any]]:
    pool = DISH_POOLS.get(cuisine, DISH_POOLS["粤菜"])
    names = pool[:]
    RANDOM.shuffle(names)
    dishes: list[dict[str, Any]] = []
    for i, name in enumerate(names[:7]):
        price = max(18, int(avg_price * RANDOM.uniform(0.18, 0.55)))
        spicy = "hot" if cuisine in {"川菜", "湘菜", "火锅", "烧烤", "韩餐"} and i % 3 == 0 else "medium" if i % 4 == 0 else "mild"
        recommended_for = ["taste_first"]
        if i <= 2:
            recommended_for.append("date" if archetype == "premium_low_wait_stable" else "group")
        avoid_for = []
        risk_reason = ""
        if i >= 5:
            avoid_for = ["budget_sensitive"] if avg_price >= 180 else ["risk_averse"]
            risk_reason = "价格偏高，适合明确想提升体验时点" if avg_price >= 180 else "口味较重，保守点菜时慎点"
        dishes.append({
            "name": name,
            "dishName": name,
            "reason": "食材和调味更稳定，适合味道优先时点",
            "referencePrice": price,
            "price": price,
            "spicyLevel": spicy,
            "tasteTags": ["鲜", "香", "稳定"] if cuisine not in {"川菜", "湘菜", "火锅"} else ["辣", "香", "重口"],
            "recommendedFor": recommended_for,
            "avoidFor": avoid_for,
            "dishEvidence": "合成评论中多次提到出品稳定、主菜完成度高",
            "riskReason": risk_reason,
        })
    return dishes


def make_packages(dishes: list[dict[str, Any]], avg_price: int) -> list[dict[str, Any]]:
    names = [d["dishName"] for d in dishes[:3]]
    return [{
        "name": "双人稳妥套餐",
        "price": max(avg_price * 2 - 20, sum(d["price"] for d in dishes[:3])),
        "dishes": names,
        "suitableFor": ["date", "taste_first"],
    }]


def make_reviews(rid: str, name: str, cuisine: str, archetype: str, est_wait: int) -> list[dict[str, Any]]:
    if archetype == "premium_taste_long_wait":
        templates = [
            "确实不便宜，但主菜完成度很高，专门来吃是说得过去的。",
            "排队时间偏长，错峰会舒服很多，味道稳定是它最大的理由。",
            "不是靠拍照出圈的店，主要还是菜本身有记忆点。",
            "如果临时很饿不建议硬等，提前取号或晚点来更合理。",
            "食材处理比较细，价格高但不是纯环境溢价。",
            "适合想认真吃一顿的人，环境不是最豪华但出品稳。",
            "高峰期等位明显，非高峰体验会好不少。",
            "几道招牌菜比同价位普通环境店更有说服力。",
        ]
    else:
        templates = [
            "价格偏高，但环境、服务和出品稳定性都在线。",
            "不太需要排队，适合不想折腾又想吃得体面的时候。",
            "味道不是最刺激的类型，但整体完成度很稳。",
            "适合商务或约会，节奏安静，服务响应比较稳。",
            "如果只追求极致味道，可能不是最猛的选择。",
            "贵在体验完整，不是靠性价比取胜。",
            "提前订位会更稳，现场等待压力不大。",
            "菜品保守但不容易踩雷，适合低风险饭局。",
        ]
    reviews = []
    for i, content in enumerate(templates):
        reviews.append({
            "reviewId": f"{rid}-rv-{i+1:02d}",
            "id": f"{rid}-rv-{i+1:02d}",
            "userName": f"合成用户{i+1:02d}",
            "date": f"2026-0{(i % 5) + 1}-{(i * 3 % 27) + 1:02d}",
            "rating": 5 if i % 5 != 4 else 4,
            "content": f"{name}：{content}",
            "aspects": ["taste", "dish", "wait"] if "排队" in content or "等位" in content else ["taste", "environment", "service"],
            "sentiment": "positive" if i % 5 != 4 else "neutral",
            "evidenceSpan": content[:28],
            "mentionedDishes": DISH_POOLS.get(cuisine, [])[:2],
            "userType": "taste_first" if archetype == "premium_taste_long_wait" else "business",
            "tags": ["合成评论", "味道"] if archetype == "premium_taste_long_wait" else ["合成评论", "体验"],
        })
    return reviews


def unique_name(cuisine: str, rid: str, archetype: str) -> str:
    naming = {
        "川菜": (["山城", "巴渝", "锦里", "川巷", "辣府", "渝味"], ["小馆", "川菜馆", "江湖菜", "私房菜"]),
        "湘菜": (["小湘", "湘里", "椒香", "望湘", "青椒"], ["小炒", "家常菜", "菜馆", "私房菜"]),
        "火锅": (["红汤", "锦锅", "蜀锅", "巷口", "老灶"], ["火锅", "串串", "老火锅", "锅物"]),
        "粤菜": (["港湾", "粤景", "南园", "金记", "禧悦"], ["茶餐厅", "烧味", "粥粉面", "粤菜馆", "小厨"]),
        "日料": (["青禾", "松月", "樱川", "竹里", "和风"], ["食堂", "寿司", "居酒屋", "日料", "小馆"]),
        "西餐": (["麦田", "白橡", "南岸", "黑松", "蓝湾"], ["西餐厅", "小馆", "牛排馆", "轻食", "Bistro"]),
        "烧烤": (["炭火", "夜巷", "炉边", "烤匠", "北巷"], ["烧烤", "烤肉", "小串", "炭烤"]),
        "韩餐": (["首尔", "明洞", "韩屋", "釜山", "石锅"], ["烤肉", "韩食", "小馆", "炸鸡", "部队锅"]),
        "江浙菜": (["江南", "南枝", "西湖", "桂雨", "沈园"], ["小馆", "本帮菜", "江浙菜", "私房菜"]),
    }
    prefixes, suffixes = naming.get(cuisine, (["街坊", "巷尾", "灶边", "烟火"], ["小馆", "食堂", "小厨", "菜馆"]))
    return f"{RANDOM.choice(prefixes)}{RANDOM.choice(suffixes)}"


def analyze(restaurants: list[dict[str, Any]]) -> dict[str, Any]:
    wait_profiles = [r.get("waitProfile", {}) for r in restaurants]
    by_cuisine_tier: dict[str, Counter] = defaultdict(Counter)
    for r in restaurants:
        by_cuisine_tier[r.get("cuisine", "unknown")][r.get("priceTier", "missing")] += 1
    reviews = [rv for r in restaurants for rv in r.get("reviews", [])]
    contents = [rv.get("content", "") for rv in reviews]
    dishes = [d for r in restaurants for d in r.get("dishes", [])]
    return {
        "restaurant_count": len(restaurants),
        "review_count": len(reviews),
        "dish_count": len(dishes),
        "price_tier_dist": dict(Counter(r.get("priceTier", "missing") for r in restaurants)),
        "cuisine_price_tier": {k: dict(v) for k, v in by_cuisine_tier.items()},
        "wait_cause_dist": dict(Counter(w.get("waitCause", "missing") for w in wait_profiles)),
        "queue_risk_dist": dict(Counter(w.get("queueRisk", "missing") for w in wait_profiles)),
        "online_queue_coverage": round(sum(1 for w in wait_profiles if w.get("onlineQueueSupported")) / max(1, len(wait_profiles)) * 100, 1),
        "reservation_coverage": round(sum(1 for w in wait_profiles if w.get("reservationSupported")) / max(1, len(wait_profiles)) * 100, 1),
        "premium_tasty_count": _count_premium_tasty(restaurants),
        "premium_env_premium_count": _count_premium_env_premium(restaurants),
        "long_wait_taste_count": _count_long_wait_taste(restaurants),
        "long_wait_hype_count": _count_long_wait_hype(restaurants),
        "high_price_low_wait_stable_count": _count_high_price_low_wait_stable(restaurants),
        "core_cuisine_coverage": core_cuisine_coverage(restaurants),
        "duplicate_review_ratio": round((len(contents) - len(set(contents))) / max(1, len(contents)), 4),
        "bad_dish_count": count_bad_dishes(restaurants),
        "bad_char_count": sum(1 for r in restaurants if any(ch in json.dumps(r, ensure_ascii=False) for ch in BAD_CHARS)),
        "answer_leak_count": count_answer_leaks(restaurants),
        "avg_reviews": round(mean([len(r.get("reviews", [])) for r in restaurants]), 2),
        "avg_dishes": round(mean([len(r.get("dishes", [])) for r in restaurants]), 2),
    }


def write_report(metrics: dict[str, Any], added: int) -> None:
    lines = [
        "# 合成数据质量报告",
        "",
        "本报告由 P0 合成数据多样性增强流程生成。当前数据为虚构合成餐厅数据，仅用于验证饭局决策 Copilot 的产品逻辑、接口结构和演示链路，不代表真实消费建议，也不来自真实平台评论。",
        "",
        "## 总览",
        f"- 总店铺数：{metrics['restaurant_count']}",
        f"- 本轮新增店铺数：{added}",
        f"- 评论数：{metrics['review_count']}，平均每店 {metrics['avg_reviews']} 条",
        f"- 菜品数：{metrics['dish_count']}，平均每店 {metrics['avg_dishes']} 个",
        f"- 评论重复率：{metrics['duplicate_review_ratio']:.2%}",
        "",
        "## priceTier 分布",
        _counter_line(metrics["price_tier_dist"]),
        "",
        "## cuisine × priceTier 交叉分布",
    ]
    for cuisine in sorted(metrics["cuisine_price_tier"]):
        lines.append(f"- {cuisine}: {_counter_line(metrics['cuisine_price_tier'][cuisine])}")
    lines.extend([
        "",
        "## waitCause 分布",
        _counter_line(metrics["wait_cause_dist"]),
        "",
        "## queueRisk 分布",
        _counter_line(metrics["queue_risk_dist"]),
        "",
        f"- onlineQueueSupported 覆盖率：{metrics['online_queue_coverage']}%",
        f"- reservationSupported 覆盖率：{metrics['reservation_coverage']}%",
        "",
        "## 关键原型数量",
        f"- 贵但真的好吃：{metrics['premium_tasty_count']}",
        f"- 贵但环境溢价：{metrics['premium_env_premium_count']}",
        f"- 排队久但味道强：{metrics['long_wait_taste_count']}",
        f"- 排队久且网红溢价：{metrics['long_wait_hype_count']}",
        f"- 高价低等待体验稳：{metrics['high_price_low_wait_stable_count']}",
        "",
        "## 核心菜系价格梯度",
    ])
    for cuisine, tiers in metrics["core_cuisine_coverage"].items():
        lines.append(f"- {cuisine}: {', '.join(tiers)}")
    lines.extend([
        "",
        "## 质量检查",
        f"- 菜名黑名单命中数：{metrics['bad_dish_count']}",
        f"- 乱码检查命中店铺数：{metrics['bad_char_count']}",
        f"- 答案标签泄漏命中数：{metrics['answer_leak_count']}",
        "",
        "## 数据边界",
        "- waitProfile、waitCause、onlineQueueSupported、reservationSupported 均为 demo 合成信号。",
        "- 不代表真实排队预测，不代表真实取号/预约能力。",
        "- 推荐排序仍由 mealIntent + weightProfile + score_restaurant 决定，数据中不包含答案标签。",
        "",
    ])
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def _counter_line(counter: dict[str, int]) -> str:
    return ", ".join(f"{k}: {v}" for k, v in sorted(counter.items()))


def core_cuisine_coverage(restaurants: list[dict[str, Any]]) -> dict[str, list[str]]:
    result = {}
    for cuisine, aliases in CORE_CUISINE_ALIASES.items():
        tiers = sorted({r.get("priceTier") for r in restaurants if r.get("cuisine") in aliases})
        result[cuisine] = [t for t in tiers if t]
    return result


def count_bad_dishes(restaurants: list[dict[str, Any]]) -> int:
    count = 0
    for r in restaurants:
        for d in r.get("dishes", []):
            name = d.get("dishName") or d.get("name") or ""
            if any(term in name for term in BAD_DISH_TERMS) or not name:
                count += 1
    return count


def count_answer_leaks(restaurants: list[dict[str, Any]]) -> int:
    count = 0
    def walk(value: Any) -> None:
        nonlocal count
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ANSWER_FIELDS:
                    count += 1
                walk(v)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk(restaurants)
    return count


def _count_premium_tasty(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and float(r.get("tasteScore") or 0) >= 4.5
        and float(r.get("ingredientScore") or 0) >= 4.3
        and float(r.get("consistencyScore") or 0) >= 4.3
    )


def _count_premium_env_premium(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and float(r.get("environmentScore") or 0) >= 4.4
        and float(r.get("photoSocialScore", r.get("photoScore", 0)) or 0) >= 4.2
        and float(r.get("tasteScore") or 0) < 4.3
    )


def _count_long_wait_taste(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") in {"taste_demand", "limited_seats"}
        and float(r.get("tasteScore") or 0) >= 4.5
        and float(r.get("consistencyScore") or 0) >= 4.2
        and r.get("influencerHypeRisk") in {"none", "low", "medium"}
    )


def _count_long_wait_hype(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") == "influencer_hype"
    )


def _count_high_taste_demand(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") == "taste_demand"
    )


def _count_high_price_low_wait_stable(restaurants: list[dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and (r.get("waitProfile") or {}).get("estimatedWaitMinutes", 999) <= 15
        and (r.get("waitProfile") or {}).get("queueRisk") in {"low", "medium"}
        and float(r.get("tasteScore") or 0) >= 4.3
        and float(r.get("environmentScore") or 0) >= 4.3
        and float(r.get("serviceScore") or 0) >= 4.2
        and float(r.get("consistencyScore") or 0) >= 4.3
    )


def _next_restaurant_number(restaurants: list[dict[str, Any]]) -> int:
    numbers = []
    for r in restaurants:
        rid = str(r.get("id", ""))
        if rid.startswith("r") and rid[1:].isdigit():
            numbers.append(int(rid[1:]))
    return max(numbers or [0]) + 1


def _rf(lo: float, hi: float) -> float:
    return round(RANDOM.uniform(lo, hi), 1)


if __name__ == "__main__":
    main()
