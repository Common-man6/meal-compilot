# -*- coding: utf-8 -*-
"""
Synthetic data quality checker.

The checker prints a concise summary and can write docs/data_quality_report.md.
It validates field coverage, duplicate review ratio, mojibake, value ranges,
and answer-leakage fields. It does not call external services.
"""
import argparse
import asyncio
import csv
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_DATA = ROOT / "data" / "restaurants.json"
DEFAULT_REPORT = ROOT / "docs" / "data_quality_report.md"
DEFAULT_CALIBRATION = ROOT / "data" / "calibration" / "train.csv"

ANSWER_FIELD_RE = re.compile(
    r"(shouldRecommend|expectedRank|targetRank|forceTop|isBest|bestForQuery|bestForThisQuery|labelForRecommendation)",
    re.I,
)
BAD_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]
DISH_BAD_CHARS = BAD_CHARS
DISH_GENERIC_EXACT = {
    "高价限定菜", "清爽小菜", "高价试验菜", "高价招牌菜", "低价小菜",
    "试验菜", "限定菜", "高价限定款", "高价季节限定", "限定拍照套餐",
    "锅气招牌菜", "稳妥招牌菜", "多人分享拼盘", "双人分享盘", "分享小食盘",
    "招牌菜", "推荐菜", "普通菜", "特色菜", "拍照菜", "网红菜", "风险菜",
    "踩雷菜", "预算菜", "出片菜", "约会菜", "多人菜", "小菜", "限定甜品塔",
    "拼盘组合", "主厨慢炖例菜", "单人小份菜", "重油下酒菜", "爆辣隐藏菜单",
    "热食套餐", "全餐",
}
DISH_GENERIC_TERMS = [
    "高价", "低价", "限定款", "试验菜", "季节限定", "拍照套餐",
    "分享盘", "分享拼盘", "小食盘",
]
DISH_CUISINE_KEYWORDS = {
    "川湘菜": ["水煮", "辣子", "干锅", "酸菜", "小炒", "口水", "麻婆", "蒜泥", "剁椒", "虎皮"],
    "粤菜": ["叉烧", "豉油", "菜心", "牛河", "虾饺", "烧鹅", "云吞", "豉汁", "艇仔"],
    "江浙菜": ["东坡", "龙井", "西湖", "糖藕", "河虾", "葱油", "油焖", "雪菜", "蟹粉", "酒酿"],
    "火锅": ["牛肉", "毛肚", "黄喉", "鸭血", "虾滑", "午餐肉", "菌菇", "蔬菜", "锅底"],
    "日料": ["刺身", "鳗鱼", "寿喜锅", "咖喱饭", "玉子烧", "海鲜丼", "味噌", "天妇罗", "照烧"],
    "韩餐": ["石锅", "部队锅", "年糕", "泡菜", "炸鸡", "煎饼", "牛五花", "大酱", "冷面"],
    "西餐": ["牛排", "意面", "沙拉", "鳕鱼", "牛油果", "南瓜", "谷物碗", "松露", "烤半鸡"],
    "烧烤": ["羊肉串", "鸡翅", "烤", "牛油", "蒜蓉", "掌中宝", "锡纸"],
    "甜品": ["芋泥", "提拉米苏", "杨枝甘露", "千层", "蛋糕", "奶盖", "布丁", "班戟"],
    "东南亚": ["冬阴功", "咖喱", "木瓜", "海南鸡", "泰式", "椰香", "香茅", "糯米饭", "越南"],
    "东北菜": ["锅包肉", "地三鲜", "小鸡", "酸菜", "大拉皮", "酱骨架", "干豆腐", "溜肉段", "铁锅"],
    "云南菜": ["汽锅", "野菌", "薄荷", "傣味", "包浆", "香茅", "米线", "木瓜", "黑三剁"],
    "鲁菜": ["九转", "葱烧", "糖醋", "油爆", "扒鸡", "芙蓉", "爆炒", "锅塌"],
    "轻食": ["沙拉", "牛油果", "谷物碗", "藜麦", "贝果", "羽衣甘蓝", "三明治"],
    "快餐": ["粉", "饭", "面", "米线", "馄饨", "盖饭"],
}
KEY_FIELDS = [
    "id", "restaurantId", "name", "restaurantName", "cuisine", "avgPrice",
    "platformRating", "platformScore", "distanceMinutes", "area", "businessArea",
    "distanceKm", "walkMinutes", "taxiMinutes", "transitMinutes", "distanceLabel",
    "tasteScore", "ingredientScore", "environmentScore", "serviceScore",
    "valueScore", "photoSocialScore", "photoScore", "consistencyScore",
    "queueInfo", "influencerHypeRisk", "fakeReviewRisk", "preparedFoodRisk",
    "consistencyRisk", "serviceRisk", "noiseRisk", "hygieneRisk",
    "goodForDating", "goodForGroup", "goodForSolo", "goodForPhoto",
    "goodForBusiness", "goodForKids", "noSpicyOptions", "vegetarianOptions",
    "kidFriendly", "groupTableAvailability", "noiseLevel", "perPersonBudgetFit",
    "recommendedDishes", "riskyDishes", "dishes", "reviews",
    "priceTier", "qualityPositioning", "waitProfile",
]

NAME_BAD_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]
NAME_RESIDUE_TERMS = ["味研所", "食验室", "研究所", "实验室", "料理局", "味觉工厂"]
NAME_LABEL_TERMS = [
    "高价餐厅", "低价小馆", "网红店", "宝藏店", "高端味道店", "排队味道店",
    "性价比餐厅", "约会餐厅", "商务餐厅", "川菜店",
]
NAME_NUMERIC_SUFFIX_RE = re.compile(r"[\u4e00-\u9fffA-Za-z·]+[0-9]{2,}$")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
URL_RE = re.compile(r"https?://|www\.", re.I)
EMPLOYEE_NAME_RE = re.compile(r"(服务员|店员|经理|老板)[小阿]?[一-龥]{1,3}")
REAL_USER_KEY_RE = re.compile(r"(userId|uid|memberId|openId|avatar|profileUrl|nickname|nickName)", re.I)
MODERN_TERMS = ["不踩雷", "避雷", "出片", "打卡", "排队", "取号", "错峰", "套餐", "团购", "一人食"]
OVER_TRENDY_TERMS = ["绝绝子", "yyds", "狠狠爱了", "谁懂啊"]
VALUE_TERMS = ["性价比", "划算", "价格友好", "预算合适"]
WAIT_CAUSE_TERMS = {
    "taste_demand": ["口味复购", "菜做得稳", "味道在线", "不是网红那种虚热"],
    "influencer_hype": ["打卡热度", "出片", "只为出片", "网红"],
    "limited_seats": ["座位少", "错峰"],
    "peak_hour": ["高峰", "错峰"],
    "service_slow": ["翻台", "节奏慢"],
    "unknown": ["确认排队", "排队状态"],
}

DOMINANCE_INPUTS = [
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


def load_data(path: Path = DEFAULT_DATA) -> List[Dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8")).get("restaurants", [])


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


def is_bad_dish_name(name: str) -> bool:
    if not name or len(name.strip()) < 2:
        return True
    if any(ch in name for ch in DISH_BAD_CHARS):
        return True
    if name in DISH_GENERIC_EXACT:
        return True
    if any(term in name for term in DISH_GENERIC_TERMS):
        return True
    if name.endswith("招牌菜") and len(name) <= 6:
        return True
    if name.endswith("小菜") and len(name) <= 4:
        return True
    return False


def _dish_name_cuisine_mismatch(cuisine: str, dish_name: str) -> bool:
    keywords = DISH_CUISINE_KEYWORDS.get(_dish_pool_key(cuisine), [])
    if not keywords:
        return False
    return not any(keyword in dish_name for keyword in keywords)


def _dish_price_bucket(price: Any) -> str:
    try:
        value = float(price)
    except (TypeError, ValueError):
        return "missing"
    if value < 40:
        return "<40"
    if value < 80:
        return "40-79"
    if value < 120:
        return "80-119"
    if value < 200:
        return "120-199"
    return ">=200"


def _analyze_dish_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    blacklist_hits = []
    mojibake_hits = []
    empty_hits = []
    short_hits = []
    duplicates = []
    cuisine_mismatches = []
    shops_lt_five = []
    shops_without_recommended = []
    shops_without_risky = []
    examples = []
    spicy_dist = Counter()
    price_dist = Counter()
    recommended_for_dist = Counter()
    avoid_for_dist = Counter()

    for r in restaurants:
        rid = r.get("id", "")
        dishes = r.get("dishes", r.get("recommendedDishes", []) + r.get("riskyDishes", []))
        if len(dishes) < 5:
            shops_lt_five.append(rid)
        if not r.get("recommendedDishes"):
            shops_without_recommended.append(rid)
        if not r.get("riskyDishes"):
            shops_without_risky.append(rid)

        seen = set()
        for d in dishes:
            name = d.get("dishName") or d.get("name") or ""
            if not name:
                empty_hits.append(rid)
            if len(name.strip()) < 2:
                short_hits.append(f"{rid}:{name}")
            if name in seen:
                duplicates.append(f"{rid}:{name}")
            seen.add(name)
            if is_bad_dish_name(name):
                blacklist_hits.append(f"{rid}:{name}")
                if len(examples) < 10:
                    examples.append(f"{rid}:{name}")
            if any(ch in name for ch in DISH_BAD_CHARS):
                mojibake_hits.append(f"{rid}:{name}")
            if _dish_name_cuisine_mismatch(r.get("cuisine", ""), name):
                cuisine_mismatches.append(f"{rid}:{name}")
            spicy_dist[d.get("spicyLevel", "missing")] += 1
            price_dist[_dish_price_bucket(d.get("price", d.get("referencePrice")))] += 1
            recommended_for_dist.update(d.get("recommendedFor", []))
            avoid_for_dist.update(d.get("avoidFor", []))

    hard_errors = (
        len(blacklist_hits) + len(mojibake_hits) + len(empty_hits) + len(short_hits)
        + len(duplicates) + len(shops_lt_five) + len(shops_without_recommended)
        + len(shops_without_risky)
    )
    return {
        "blacklist_hits": blacklist_hits,
        "mojibake_hits": mojibake_hits,
        "empty_hits": empty_hits,
        "short_hits": short_hits,
        "duplicates": duplicates,
        "cuisine_mismatches": cuisine_mismatches,
        "shops_lt_five": shops_lt_five,
        "shops_without_recommended": shops_without_recommended,
        "shops_without_risky": shops_without_risky,
        "spicy_dist": spicy_dist,
        "price_dist": price_dist,
        "recommended_for_dist": recommended_for_dist,
        "avoid_for_dist": avoid_for_dist,
        "examples": examples,
        "hard_errors": hard_errors,
    }


def _walk_keys(value: Any, path: str = "") -> List[str]:
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            next_path = f"{path}.{key}" if path else key
            if ANSWER_FIELD_RE.search(str(key)):
                found.append(next_path)
            found.extend(_walk_keys(child, next_path))
    elif isinstance(value, list):
        for idx, child in enumerate(value):
            found.extend(_walk_keys(child, f"{path}[{idx}]"))
    return found


def analyze(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    reviews = [rv for r in restaurants for rv in r.get("reviews", [])]
    contents = [rv.get("content", "") for rv in reviews]
    dishes = [d for r in restaurants for d in r.get("dishes", r.get("recommendedDishes", []) + r.get("riskyDishes", []))]
    review_counts = [len(r.get("reviews", [])) for r in restaurants]
    dish_counts = [len(r.get("dishes", r.get("recommendedDishes", []) + r.get("riskyDishes", []))) for r in restaurants]

    field_coverage = {
        field: round(sum(1 for r in restaurants if r.get(field) not in (None, "", [], {})) / max(1, len(restaurants)) * 100, 1)
        for field in KEY_FIELDS
    }
    aspect_dist = Counter(a for rv in reviews for a in rv.get("aspects", []))
    scenario_dist = {
        field: Counter(r.get(field, "missing") for r in restaurants)
        for field in ["goodForDating", "goodForGroup", "goodForSolo", "goodForPhoto", "goodForBusiness", "goodForKids"]
    }
    risk_dist = {
        field: Counter(r.get(field, "missing") for r in restaurants)
        for field in ["influencerHypeRisk", "fakeReviewRisk", "preparedFoodRisk", "consistencyRisk", "serviceRisk", "noiseRisk", "hygieneRisk"]
    }
    archetype_dist = Counter(_infer_report_archetype(r) for r in restaurants)
    spicy_dist = Counter(d.get("spicyLevel", "missing") for d in dishes)
    prices = [r.get("avgPrice", 0) for r in restaurants]
    waits = [r.get("queueInfo", {}).get("estimatedWaitMinutes", 0) for r in restaurants]
    wait_profiles = [r.get("waitProfile", {}) for r in restaurants]
    price_tier_dist = Counter(r.get("priceTier", "missing") for r in restaurants)
    wait_cause_dist = Counter(w.get("waitCause", "missing") for w in wait_profiles)
    wait_profile_queue_risk_dist = Counter(w.get("queueRisk", "missing") for w in wait_profiles)
    cuisine_price_tier = _cuisine_price_tier(restaurants)
    bad_paths = []
    for idx, r in enumerate(restaurants):
        blob = json.dumps(r, ensure_ascii=False)
        if any(ch in blob for ch in BAD_CHARS):
            bad_paths.append(r.get("id", f"index-{idx}"))
    answer_fields = []
    for r in restaurants:
        answer_fields.extend(_walk_keys(r, r.get("id", "")))

    range_issues = []
    for r in restaurants:
        rid = r.get("id", "")
        if not (10 <= r.get("avgPrice", 0) <= 600):
            range_issues.append(f"{rid}.avgPrice={r.get('avgPrice')}")
        if not (1 <= r.get("platformRating", 0) <= 5):
            range_issues.append(f"{rid}.platformRating={r.get('platformRating')}")
        if not (0 <= r.get("distanceMinutes", 0) <= 90):
            range_issues.append(f"{rid}.distanceMinutes={r.get('distanceMinutes')}")
        # 可选衍生距离字段检查
        dk = r.get("distanceKm")
        if dk is not None and not (0.1 <= dk <= 15):
            range_issues.append(f"{rid}.distanceKm={dk}")
        wm = r.get("walkMinutes")
        if wm is not None and not (1 <= wm <= 200):
            range_issues.append(f"{rid}.walkMinutes={wm}")
        tm = r.get("taxiMinutes")
        if tm is not None and not (1 <= tm <= 90):
            range_issues.append(f"{rid}.taxiMinutes={tm}")
        trm = r.get("transitMinutes")
        if trm is not None and not (1 <= trm <= 120):
            range_issues.append(f"{rid}.transitMinutes={trm}")
        dl = r.get("distanceLabel", "")
        if dl and not isinstance(dl, str):
            range_issues.append(f"{rid}.distanceLabel type={type(dl)}")
        wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
        if not (0 <= wait <= 180):
            range_issues.append(f"{rid}.estimatedWaitMinutes={wait}")

    hardcoded_refs = _scan_hardcoded_restaurant_refs()
    top_dominance = _compute_top_dominance(restaurants)
    allround_shops = _find_allround_shops(restaurants)
    dish_quality = _analyze_dish_quality(restaurants)
    restaurant_name_quality = _analyze_restaurant_name_quality(restaurants)
    review_quality = _analyze_review_text_quality(restaurants)
    wait_profile_quality = _analyze_wait_profile_quality(restaurants)
    source_leakage_quality = _analyze_source_leakage_quality(restaurants)
    modern_review_quality = _analyze_modern_review_quality(restaurants)

    return {
        "restaurant_count": len(restaurants),
        "review_count": len(reviews),
        "avg_reviews": round(mean(review_counts), 2) if review_counts else 0,
        "min_reviews": min(review_counts) if review_counts else 0,
        "max_reviews": max(review_counts) if review_counts else 0,
        "dish_count": len(dishes),
        "avg_dishes": round(mean(dish_counts), 2) if dish_counts else 0,
        "duplicate_review_ratio": round((len(contents) - len(set(contents))) / max(1, len(contents)), 4),
        "field_coverage": field_coverage,
        "aspect_dist": aspect_dist,
        "scenario_dist": scenario_dist,
        "risk_dist": risk_dist,
        "archetype_dist": archetype_dist,
        "spicy_dist": spicy_dist,
        "price_tier_dist": price_tier_dist,
        "cuisine_price_tier": cuisine_price_tier,
        "wait_cause_dist": wait_cause_dist,
        "wait_profile_queue_risk_dist": wait_profile_queue_risk_dist,
        "online_queue_coverage": round(sum(1 for w in wait_profiles if w.get("onlineQueueSupported")) / max(1, len(wait_profiles)) * 100, 1),
        "reservation_coverage": round(sum(1 for w in wait_profiles if w.get("reservationSupported")) / max(1, len(wait_profiles)) * 100, 1),
        "premium_tasty_count": _count_premium_tasty(restaurants),
        "premium_env_premium_count": _count_premium_env_premium(restaurants),
        "long_wait_taste_count": _count_long_wait_taste(restaurants),
        "long_wait_hype_count": _count_long_wait_hype(restaurants),
        "high_price_low_wait_stable_count": _count_high_price_low_wait_stable(restaurants),
        "core_cuisine_coverage": _core_cuisine_coverage(restaurants),
        "price_summary": _summary(prices),
        "wait_summary": _summary(waits),
        "bad_paths": bad_paths,
        "answer_fields": answer_fields,
        "range_issues": range_issues,
        "hardcoded_refs": hardcoded_refs,
        "top_dominance": top_dominance,
        "allround_shops": allround_shops,
        "dish_quality": dish_quality,
        "restaurant_name_quality": restaurant_name_quality,
        "review_quality": review_quality,
        "wait_profile_quality": wait_profile_quality,
        "source_leakage_quality": source_leakage_quality,
        "modern_review_quality": modern_review_quality,
    }


def _summary(values: List[float]) -> Dict[str, float]:
    if not values:
        return {"min": 0, "max": 0, "avg": 0}
    return {"min": min(values), "max": max(values), "avg": round(mean(values), 2)}


def _display_name(restaurant: Dict[str, Any]) -> str:
    return str(restaurant.get("restaurantName") or restaurant.get("name") or "").strip()


def _analyze_restaurant_name_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    names = [_display_name(r) for r in restaurants]
    counts = Counter(names)
    empty = []
    numeric_suffix = []
    residue = []
    label_terms = []
    mojibake = []
    length_issues = []
    for restaurant in restaurants:
        rid = restaurant.get("id", "")
        name = _display_name(restaurant)
        if not name:
            empty.append(rid)
        if NAME_NUMERIC_SUFFIX_RE.search(name):
            numeric_suffix.append(f"{rid}:{name}")
        if any(term in name for term in NAME_RESIDUE_TERMS):
            residue.append(f"{rid}:{name}")
        if any(term in name for term in NAME_LABEL_TERMS):
            label_terms.append(f"{rid}:{name}")
        if any(ch in name for ch in NAME_BAD_CHARS):
            mojibake.append(f"{rid}:{name}")
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", name)
        if len(chinese_chars) < 2 or len(name) > 14:
            length_issues.append(f"{rid}:{name}")
    duplicates = [f"{name}:{count}" for name, count in counts.items() if name and count > 1]
    residue_pattern_counts = Counter(
        term
        for name in names
        for term in NAME_RESIDUE_TERMS
        if term in name
    )
    hard_errors = (
        len(empty) + len(numeric_suffix) + len(residue) + len(label_terms)
        + len(mojibake) + len(length_issues) + len(duplicates)
    )
    return {
        "empty": empty,
        "numeric_suffix": numeric_suffix,
        "residue": residue,
        "label_terms": label_terms,
        "mojibake": mojibake,
        "length_issues": length_issues,
        "duplicates": duplicates,
        "pattern_top": counts.most_common(20),
        "residue_pattern_counts": residue_pattern_counts,
        "hard_errors": hard_errors,
    }


def _analyze_review_text_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    contents = []
    mojibake = []
    synthetic_mentions = []
    garbage_mentions = []
    old_name_mentions = []
    for restaurant in restaurants:
        current_name = _display_name(restaurant)
        for review in restaurant.get("reviews", []) or []:
            content = str(review.get("content", ""))
            contents.append(content)
            if any(ch in content for ch in NAME_BAD_CHARS):
                mojibake.append(f"{restaurant.get('id')}:{content[:30]}")
            if "这是一条合成评论" in content or "真实平台" in content:
                synthetic_mentions.append(f"{restaurant.get('id')}:{content[:30]}")
            if any(term in content for term in DISH_GENERIC_TERMS) or any(term in content for term in NAME_RESIDUE_TERMS):
                garbage_mentions.append(f"{restaurant.get('id')}:{content[:30]}")
            if current_name and content and current_name not in content and NAME_NUMERIC_SUFFIX_RE.search(content[:20]):
                old_name_mentions.append(f"{restaurant.get('id')}:{content[:30]}")
    duplicate_ratio = round((len(contents) - len(set(contents))) / max(1, len(contents)), 4)
    hard_errors = len(mojibake) + len(synthetic_mentions) + len(garbage_mentions)
    return {
        "duplicate_ratio": duplicate_ratio,
        "mojibake": mojibake,
        "synthetic_mentions": synthetic_mentions,
        "garbage_mentions": garbage_mentions,
        "old_name_mentions": old_name_mentions,
        "hard_errors": hard_errors,
    }


def _analyze_wait_profile_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    valid_causes = {"taste_demand", "influencer_hype", "limited_seats", "peak_hour", "service_slow", "unknown"}
    valid_risks = {"low", "medium", "high"}
    missing = []
    invalid = []
    for restaurant in restaurants:
        rid = restaurant.get("id", "")
        profile = restaurant.get("waitProfile")
        if not isinstance(profile, dict):
            missing.append(rid)
            continue
        if profile.get("waitCause") not in valid_causes:
            invalid.append(f"{rid}.waitCause={profile.get('waitCause')}")
        if profile.get("queueRisk") not in valid_risks:
            invalid.append(f"{rid}.queueRisk={profile.get('queueRisk')}")
        est = profile.get("estimatedWaitMinutes")
        off_peak = profile.get("offPeakWaitMinutes")
        if not isinstance(est, int) or not (0 <= est <= 180):
            invalid.append(f"{rid}.estimatedWaitMinutes={est}")
        if not isinstance(off_peak, int) or not (0 <= off_peak <= (est if isinstance(est, int) else 180)):
            invalid.append(f"{rid}.offPeakWaitMinutes={off_peak}")
    return {
        "missing": missing,
        "invalid": invalid,
        "coverage": round((len(restaurants) - len(missing)) / max(1, len(restaurants)) * 100, 1),
        "hard_errors": len(missing) + len(invalid),
    }


def _analyze_source_leakage_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    calibration_reviews = _load_calibration_reviews(DEFAULT_CALIBRATION)
    exact_review_copies = []
    phone_hits = []
    url_hits = []
    employee_name_hits = []
    real_user_key_hits = []
    for restaurant in restaurants:
        rid = restaurant.get("id", "")
        for review in restaurant.get("reviews", []) or []:
            content = str(review.get("content", "")).strip()
            if content and content in calibration_reviews:
                exact_review_copies.append(f"{rid}:{content[:30]}")
            if PHONE_RE.search(content):
                phone_hits.append(f"{rid}:{content[:30]}")
            if URL_RE.search(content):
                url_hits.append(f"{rid}:{content[:30]}")
            if EMPLOYEE_NAME_RE.search(content):
                employee_name_hits.append(f"{rid}:{content[:30]}")
            for key in review.keys():
                if REAL_USER_KEY_RE.search(str(key)):
                    real_user_key_hits.append(f"{rid}:{key}")
    hard_errors = (
        len(exact_review_copies)
        + len(phone_hits)
        + len(url_hits)
        + len(employee_name_hits)
        + len(real_user_key_hits)
    )
    return {
        "calibrationReviewCount": len(calibration_reviews),
        "exactReviewCopies": exact_review_copies,
        "phoneHits": phone_hits,
        "urlHits": url_hits,
        "employeeNameHits": employee_name_hits,
        "realUserKeyHits": real_user_key_hits,
        "hard_errors": hard_errors,
    }


def _load_calibration_reviews(path: Path) -> set[str]:
    if not path.exists():
        return set()
    reviews: set[str] = set()
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                review = str(row.get("review", "")).strip()
                if len(review) >= 30:
                    reviews.add(review)
    except UnicodeDecodeError:
        with path.open("r", encoding="gb18030", errors="ignore", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                review = str(row.get("review", "")).strip()
                if len(review) >= 30:
                    reviews.add(review)
    return reviews


def _analyze_modern_review_quality(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    reviews = [
        (restaurant, review, str(review.get("content", "")))
        for restaurant in restaurants
        for review in restaurant.get("reviews", []) or []
    ]
    total = len(reviews)
    value_hits = []
    modern_hits = []
    over_trendy_hits = []
    overloaded_modern_hits = []
    wait_cause_hits: Dict[str, Counter] = {cause: Counter() for cause in WAIT_CAUSE_TERMS}
    wait_reviews = 0
    for restaurant, review, content in reviews:
        rid = restaurant.get("id", "")
        matched_modern = [term for term in MODERN_TERMS if term in content]
        matched_value = [term for term in VALUE_TERMS if term in content]
        matched_trendy = [term for term in OVER_TRENDY_TERMS if term in content]
        if matched_modern:
            modern_hits.append(f"{rid}:{','.join(matched_modern)}")
        if matched_value:
            value_hits.append(f"{rid}:{','.join(matched_value)}")
        if matched_trendy:
            over_trendy_hits.append(f"{rid}:{','.join(matched_trendy)}")
        if len(set(matched_modern)) >= 4:
            overloaded_modern_hits.append(f"{rid}:{content[:40]}")
        if "wait" in (review.get("aspects") or []) or "排队" in content or "等位" in content:
            wait_reviews += 1
            cause = (restaurant.get("waitProfile") or {}).get("waitCause", "unknown")
            for term in WAIT_CAUSE_TERMS.get(cause, []):
                if term in content:
                    wait_cause_hits.setdefault(cause, Counter())[term] += 1
    value_ratio = round(len(value_hits) / max(1, total), 4)
    modern_ratio = round(len(modern_hits) / max(1, total), 4)
    hard_errors = len(over_trendy_hits) + len(overloaded_modern_hits)
    if value_ratio > 0.25:
        hard_errors += 1
    return {
        "modernTermRatio": modern_ratio,
        "valueTermRatio": value_ratio,
        "waitReviewCount": wait_reviews,
        "waitCauseTermDistribution": {
            cause: dict(counter)
            for cause, counter in wait_cause_hits.items()
            if counter
        },
        "overTrendyHits": over_trendy_hits,
        "overloadedModernHits": overloaded_modern_hits,
        "hard_errors": hard_errors,
    }


def _cuisine_price_tier(restaurants: List[Dict[str, Any]]) -> Dict[str, Counter]:
    result: Dict[str, Counter] = {}
    for r in restaurants:
        cuisine = r.get("cuisine", "unknown")
        if cuisine not in result:
            result[cuisine] = Counter()
        result[cuisine][r.get("priceTier", "missing")] += 1
    return result


def _count_premium_tasty(restaurants: List[Dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and r.get("tasteScore", 0) >= 4.5
        and r.get("ingredientScore", 0) >= 4.3
        and r.get("consistencyScore", 0) >= 4.3
    )


def _count_premium_env_premium(restaurants: List[Dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and r.get("environmentScore", 0) >= 4.4
        and r.get("photoSocialScore", r.get("photoScore", 0)) >= 4.2
        and r.get("tasteScore", 0) < 4.3
    )


def _count_long_wait_taste(restaurants: List[Dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") in {"taste_demand", "limited_seats"}
        and r.get("tasteScore", 0) >= 4.5
        and r.get("consistencyScore", 0) >= 4.2
        and r.get("influencerHypeRisk") in {"none", "low", "medium"}
    )


def _count_long_wait_hype(restaurants: List[Dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if (r.get("waitProfile") or {}).get("queueRisk") == "high"
        and (r.get("waitProfile") or {}).get("waitCause") == "influencer_hype"
    )


def _count_high_price_low_wait_stable(restaurants: List[Dict[str, Any]]) -> int:
    return sum(
        1 for r in restaurants
        if r.get("priceTier") in {"premium", "luxury"}
        and (r.get("waitProfile") or {}).get("estimatedWaitMinutes", 999) <= 15
        and (r.get("waitProfile") or {}).get("queueRisk") in {"low", "medium"}
        and r.get("tasteScore", 0) >= 4.3
        and r.get("environmentScore", 0) >= 4.3
        and r.get("serviceScore", 0) >= 4.2
        and r.get("consistencyScore", 0) >= 4.3
    )


def _core_cuisine_coverage(restaurants: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    core = {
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
    result: Dict[str, List[str]] = {}
    for cuisine, aliases in core.items():
        tiers = sorted({
            r.get("priceTier")
            for r in restaurants
            if r.get("cuisine") in aliases and r.get("priceTier")
        })
        result[cuisine] = tiers
    return result


def _scan_hardcoded_restaurant_refs() -> List[str]:
    hits = []
    for rel in ["services/scorer.py", "services/agent.py", "services/plan_b.py"]:
        path = ROOT / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"['\"]r\d{2,}['\"]", text):
            line = text[: match.start()].count("\n") + 1
            hits.append(f"{rel}:{line}:{match.group(0)}")
    return hits


def _infer_report_archetype(r: Dict[str, Any]) -> str:
    price = r.get("avgPrice", 0)
    wait = r.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    taste = r.get("tasteScore", 0)
    env = r.get("environmentScore", 0)
    service = r.get("serviceScore", 0)
    photo = r.get("photoSocialScore", 0)
    value = r.get("valueScore", 0)
    distance = r.get("distanceMinutes", 0)
    cuisine = r.get("cuisine", "")
    tags = set(r.get("tags", []))
    if r.get("platformRating", 0) >= 4.7 and wait >= 45:
        return "高分但排队久"
    if photo >= 4.5 and r.get("influencerHypeRisk") in {"medium", "high"}:
        return "高出片/网红溢价"
    if taste >= 4.4 and env <= 3.2:
        return "味道好但环境差"
    if env >= 4.3 and taste <= 3.8:
        return "环境好但菜一般"
    if price >= 220 and env >= 4.2:
        return "约会/商务但价格高"
    if value >= 4.4 and service <= 3.4:
        return "预算友好但服务一般"
    if distance <= 8 and taste <= 3.8:
        return "距离近但综合一般"
    if distance >= 28 and taste >= 4.4:
        return "距离远但值得去"
    if "素食" in cuisine or "素食友好" in tags:
        return "素食友好"
    if r.get("noSpicyOptions") == "high":
        return "不吃辣友好"
    if "套餐划算" in tags:
        return "套餐划算"
    if r.get("noiseLevel") == "high" and r.get("goodForGroup") == "high":
        return "适合多人但不适合约会"
    if service >= 4.4 and taste <= 3.9:
        return "服务好但味道中等"
    if env >= 4.0 and photo <= 3.0:
        return "安静但不出片"
    if wait <= 5 and taste <= 3.7:
        return "排队短但普通"
    return "均衡/其他"


def _find_allround_shops(restaurants: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result = []
    for r in restaurants:
        scores = [
            r.get("tasteScore", 0), r.get("environmentScore", 0),
            r.get("serviceScore", 0), r.get("valueScore", 0),
            r.get("photoSocialScore", 0), r.get("consistencyScore", 0),
        ]
        if (
            min(scores) >= 4.2
            and r.get("queueInfo", {}).get("queueRisk") == "low"
            and r.get("distanceMinutes", 99) <= 12
            and r.get("avgPrice", 999) <= 120
        ):
            result.append({"id": r.get("id"), "name": r.get("name")})
    return result


async def _dominance_async(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    os.environ["LLM_MODE"] = "rule_only"
    from services.agent import decide_meal

    rows = []
    counts = Counter()
    for text in DOMINANCE_INPUTS:
        result = await decide_meal(text, [], restaurants, decision_style="balanced")
        top = result.get("topRecommendation", {})
        top3 = [
            item.get("restaurant", {}).get("name", "")
            for item in result.get("decisionRanking", [])[:3]
        ]
        rid = top.get("restaurantId", "")
        name = top.get("restaurantName", "")
        counts[f"{rid}|{name}"] += 1
        rows.append({"input": text, "restaurantId": rid, "restaurantName": name, "top3": top3})
    return {"rows": rows, "counts": counts, "unique_top1": len(counts)}


def _compute_top_dominance(restaurants: List[Dict[str, Any]]) -> Dict[str, Any]:
    try:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_dominance_async(restaurants))
        finally:
            loop.close()
    except Exception as exc:
        return {"rows": [], "counts": Counter(), "unique_top1": 0, "error": str(exc)}


def write_report(metrics: Dict[str, Any], path: Path = DEFAULT_REPORT) -> None:
    lines = [
        "# 合成数据质量报告",
        "",
        "本报告由 `scripts/check_data_quality.py` 生成。当前数据为合成虚构餐厅数据，仅用于验证饭局决策 Copilot 的产品逻辑和接口结构，不代表真实消费建议，也不来自真实平台评论。",
        "",
        "## 总览",
        "",
        f"- 店铺数量：{metrics['restaurant_count']}",
        f"- 评论数量：{metrics['review_count']}",
        f"- 平均每店评论数：{metrics['avg_reviews']}（最少 {metrics['min_reviews']}，最多 {metrics['max_reviews']}）",
        f"- 菜品数量：{metrics['dish_count']}",
        f"- 平均每店菜品数：{metrics['avg_dishes']}",
        f"- 评论重复率：{metrics['duplicate_review_ratio']:.2%}",
        "",
        "## 字段完整率",
        "",
        "| 字段 | 覆盖率 |",
        "|---|---:|",
    ]
    for field, coverage in metrics["field_coverage"].items():
        lines.append(f"| `{field}` | {coverage}% |")

    lines.extend(["", "## 评论 Aspect 分布", "", "| Aspect | 数量 |", "|---|---:|"])
    for aspect, count in metrics["aspect_dist"].most_common():
        lines.append(f"| {aspect} | {count} |")

    lines.extend(["", "## 场景覆盖分布"])
    for field, counter in metrics["scenario_dist"].items():
        parts = ", ".join(f"{k}: {v}" for k, v in counter.items())
        lines.append(f"- `{field}`：{parts}")

    lines.extend(["", "## 风险信号分布"])
    for field, counter in metrics["risk_dist"].items():
        parts = ", ".join(f"{k}: {v}" for k, v in counter.items())
        lines.append(f"- `{field}`：{parts}")

    lines.extend(["", "## 餐厅原型分布", "", "| 原型 | 数量 |", "|---|---:|"])
    for label, count in metrics["archetype_dist"].most_common():
        lines.append(f"| {label} | {count} |")

    lines.extend(["", "## 菜品辣度分布", "", "| 辣度 | 数量 |", "|---|---:|"])
    for label, count in metrics["spicy_dist"].most_common():
        lines.append(f"| {label} | {count} |")

    dq = metrics.get("dish_quality", {})
    lines.extend(
        [
            "",
            "## 菜品名称质量",
            "",
            f"- 总菜品数：{metrics['dish_count']}",
            f"- 平均每店菜品数：{metrics['avg_dishes']}",
            f"- 菜名黑名单命中数：{len(dq.get('blacklist_hits', []))}",
            f"- 重复菜名数：{len(dq.get('duplicates', []))}",
            f"- 乱码菜名数：{len(dq.get('mojibake_hits', []))}",
            f"- 空菜名数：{len(dq.get('empty_hits', []))}",
            f"- 过短菜名数：{len(dq.get('short_hits', []))}",
            f"- 每店少于 5 个菜：{len(dq.get('shops_lt_five', []))}",
            f"- 缺少推荐菜的店：{len(dq.get('shops_without_recommended', []))}",
            f"- 缺少慎点菜的店：{len(dq.get('shops_without_risky', []))}",
            f"- 菜系弱匹配 warning：{len(dq.get('cuisine_mismatches', []))}",
            "",
            "### 菜品价格分布",
            "",
            "| 价格段 | 数量 |",
            "|---|---:|",
        ]
    )
    for label, count in dq.get("price_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")
    lines.extend(["", "### 推荐场景分布", "", "| recommendedFor | 数量 |", "|---|---:|"])
    for label, count in dq.get("recommended_for_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")
    lines.extend(["", "### 慎点人群分布", "", "| avoidFor | 数量 |", "|---|---:|"])
    for label, count in dq.get("avoid_for_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")
    if dq.get("examples"):
        lines.extend(["", "### 异常菜名示例", ""])
        for item in dq["examples"]:
            lines.append(f"- {item}")
    else:
        lines.extend(["", "### 异常菜名示例", "", "- 本次质量检查未发现仍残留的异常菜名。"])

    dominance = metrics.get("top_dominance", {})
    lines.extend(["", "## Top-Dominance 检查", ""])
    if dominance.get("error"):
        lines.append(f"- 检查失败：{dominance['error']}")
    else:
        lines.append(f"- 10 个典型输入覆盖的 Top1 店铺数：{dominance.get('unique_top1', 0)}")
        top_counts = dominance.get("counts", Counter())
        for key, count in top_counts.most_common():
            rid, name = key.split("|", 1)
            lines.append(f"- `{rid}` {name}：{count} 次")
        lines.extend(["", "| 输入 | Top1 | Top3 |", "|---|---|---|"])
        for row in dominance.get("rows", []):
            lines.append(f"| {row['input']} | {row['restaurantName']} | {' / '.join(row['top3'])} |")

    lines.extend(["", "## 全能店检查", ""])
    if metrics.get("allround_shops"):
        for item in metrics["allround_shops"]:
            lines.append(f"- `{item['id']}` {item['name']}")
    else:
        lines.append("- 未发现便宜、近、不排队、全维高分的明显全能店。")

    ps = metrics["price_summary"]
    ws = metrics["wait_summary"]
    lines.extend(
        [
            "",
            "## 价格与等待分布",
            "",
            f"- 人均价格：最低 {ps['min']}，最高 {ps['max']}，平均 {ps['avg']}",
            f"- 等待时间：最低 {ws['min']} 分钟，最高 {ws['max']} 分钟，平均 {ws['avg']} 分钟",
            "",
            "## 质量检查",
            "",
            f"- 乱码检查：{'通过' if not metrics['bad_paths'] else '发现 ' + str(len(metrics['bad_paths'])) + ' 处'}",
            f"- 答案标签检查：{'通过' if not metrics['answer_fields'] else '发现 ' + str(len(metrics['answer_fields'])) + ' 处'}",
            f"- 数值范围检查：{'通过' if not metrics['range_issues'] else '发现 ' + str(len(metrics['range_issues'])) + ' 处'}",
            f"- 核心推荐逻辑硬编码店铺检查：{'通过' if not metrics['hardcoded_refs'] else '发现 ' + str(len(metrics['hardcoded_refs'])) + ' 处'}",
            f"- Top-dominance 检查：{'通过' if metrics.get('top_dominance', {}).get('unique_top1', 0) >= 5 else '需关注'}",
            f"- 全能店检查：{'通过' if not metrics['allround_shops'] else '发现 ' + str(len(metrics['allround_shops'])) + ' 家'}",
            "",
            "## 数据边界声明",
            "",
            "这些数据是为了验证“饭局画像 -> 动态权重 -> 可解释排序 -> 行动建议”的链路而生成。它们不是平台真实评论，不用于判断真实商家好坏，也不代表真实等待、真实导航或真实消费建议。真实落地需要接入平台授权商家、评论、菜单、排队、位置和用户反馈数据。",
            "",
        ]
    )
    lines.extend(
        [
            "",
            "## P0 Data Diversity and waitProfile",
            "",
            f"- premium/luxury + high taste/ingredient/consistency: {metrics.get('premium_tasty_count', 0)}",
            f"- premium/luxury + environment/photo premium: {metrics.get('premium_env_premium_count', 0)}",
            f"- long wait + taste demand/limited seats: {metrics.get('long_wait_taste_count', 0)}",
            f"- long wait + influencer hype: {metrics.get('long_wait_hype_count', 0)}",
            f"- high price + low wait + stable experience: {metrics.get('high_price_low_wait_stable_count', 0)}",
            f"- onlineQueueSupported coverage: {metrics.get('online_queue_coverage', 0)}%",
            f"- reservationSupported coverage: {metrics.get('reservation_coverage', 0)}%",
            "",
            "### priceTier distribution",
            "",
            "| priceTier | count |",
            "|---|---:|",
        ]
    )
    for label, count in metrics.get("price_tier_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")

    lines.extend(
        [
            "",
            "### waitCause distribution",
            "",
            "| waitCause | count |",
            "|---|---:|",
        ]
    )
    for label, count in metrics.get("wait_cause_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")

    lines.extend(
        [
            "",
            "### waitProfile queueRisk distribution",
            "",
            "| queueRisk | count |",
            "|---|---:|",
        ]
    )
    for label, count in metrics.get("wait_profile_queue_risk_dist", Counter()).most_common():
        lines.append(f"| {label} | {count} |")

    lines.extend(
        [
            "",
            "### cuisine x priceTier",
            "",
            "| cuisine | budget | mid | premium | luxury |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for cuisine, counter in sorted(metrics.get("cuisine_price_tier", {}).items()):
        lines.append(
            f"| {cuisine} | {counter.get('budget', 0)} | {counter.get('mid', 0)} | "
            f"{counter.get('premium', 0)} | {counter.get('luxury', 0)} |"
        )

    lines.extend(
        [
            "",
            "### core cuisine price-tier coverage",
            "",
            "| cuisine | covered tiers |",
            "|---|---|",
        ]
    )
    for cuisine, tiers in metrics.get("core_cuisine_coverage", {}).items():
        lines.append(f"| {cuisine} | {', '.join(tiers) if tiers else 'missing'} |")

    nq = metrics.get("restaurant_name_quality", {})
    rq = metrics.get("review_quality", {})
    wq = metrics.get("wait_profile_quality", {})
    sq = metrics.get("source_leakage_quality", {})
    mq = metrics.get("modern_review_quality", {})
    lines.extend(
        [
            "",
            "## Restaurant Name Quality",
            "",
            f"- empty names: {len(nq.get('empty', []))}",
            f"- numeric suffix hits: {len(nq.get('numeric_suffix', []))}",
            f"- generator residue hits: {len(nq.get('residue', []))}",
            f"- label-like name hits: {len(nq.get('label_terms', []))}",
            f"- mojibake name hits: {len(nq.get('mojibake', []))}",
            f"- duplicate names: {len(nq.get('duplicates', []))}",
            f"- length issues: {len(nq.get('length_issues', []))}",
            "",
            "### high-frequency name patterns",
            "",
            "| name | count |",
            "|---|---:|",
        ]
    )
    for name, count in nq.get("pattern_top", [])[:20]:
        lines.append(f"| {name} | {count} |")

    lines.extend(
        [
            "",
            "## Review Text Quality",
            "",
            f"- review duplicate ratio: {rq.get('duplicate_ratio', 0):.2%}",
            f"- mojibake review hits: {len(rq.get('mojibake', []))}",
            f"- synthetic-source wording hits: {len(rq.get('synthetic_mentions', []))}",
            f"- garbage/residue wording hits: {len(rq.get('garbage_mentions', []))}",
            "",
            "## Source Leakage and Privacy Checks",
            "",
            f"- calibration reviews compared: {sq.get('calibrationReviewCount', 0)}",
            f"- exact calibration review copies: {len(sq.get('exactReviewCopies', []))}",
            f"- phone-like hits: {len(sq.get('phoneHits', []))}",
            f"- URL hits: {len(sq.get('urlHits', []))}",
            f"- employee-name-like hits: {len(sq.get('employeeNameHits', []))}",
            f"- real-user-key hits: {len(sq.get('realUserKeyHits', []))}",
            "",
            "## Modern Synthetic Review Style Checks",
            "",
            f"- modern expression ratio: {mq.get('modernTermRatio', 0):.2%}",
            f"- value/cost-effectiveness wording ratio: {mq.get('valueTermRatio', 0):.2%}",
            f"- wait-related review count: {mq.get('waitReviewCount', 0)}",
            f"- over-trendy wording hits: {len(mq.get('overTrendyHits', []))}",
            f"- overloaded modern-expression hits: {len(mq.get('overloadedModernHits', []))}",
            "",
            "## waitProfile Structure",
            "",
            f"- waitProfile coverage: {wq.get('coverage', 0)}%",
            f"- missing waitProfile: {len(wq.get('missing', []))}",
            f"- invalid waitProfile fields: {len(wq.get('invalid', []))}",
            "",
            "## Synthetic Data Boundary",
            "",
            "- Restaurant names, reviews, dishes, and waitProfile are fictional synthetic signals for demo validation.",
            "- They do not come from real platforms and do not represent real consumer advice.",
        ]
    )

    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check synthetic data quality.")
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()

    metrics = analyze(load_data(Path(args.data)))
    print(json.dumps({k: v for k, v in metrics.items() if k not in {"field_coverage", "aspect_dist", "scenario_dist", "risk_dist"}}, ensure_ascii=False, indent=2))
    if args.write_report:
        write_report(metrics, Path(args.report))
        print(f"wrote report -> {args.report}")
    dish_quality = metrics.get("dish_quality", {})
    restaurant_name_quality = metrics.get("restaurant_name_quality", {})
    review_quality = metrics.get("review_quality", {})
    wait_profile_quality = metrics.get("wait_profile_quality", {})
    source_leakage_quality = metrics.get("source_leakage_quality", {})
    modern_review_quality = metrics.get("modern_review_quality", {})
    if (
        metrics["answer_fields"]
        or metrics["bad_paths"]
        or metrics["range_issues"]
        or metrics["hardcoded_refs"]
        or dish_quality.get("hard_errors", 0)
        or restaurant_name_quality.get("hard_errors", 0)
        or review_quality.get("hard_errors", 0)
        or wait_profile_quality.get("hard_errors", 0)
        or source_leakage_quality.get("hard_errors", 0)
        or modern_review_quality.get("hard_errors", 0)
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
