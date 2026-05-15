# -*- coding: utf-8 -*-
"""Repair synthetic restaurant naming quality.

The script keeps restaurant ids and business fields intact. It only replaces
unnatural synthetic names and old-name mentions inside synthetic review text.
No real merchant names are used.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "restaurants.json"
RANDOM = random.Random(20260512)

BAD_CHARS = ["ä", "å", "ç", "æ", "Ã", "�"]
RESIDUE_TERMS = ["味研所", "食验室", "研究所", "实验室", "料理局", "味觉工厂"]
LABEL_NAME_TERMS = [
    "高价餐厅", "低价小馆", "网红店", "宝藏店", "高端味道店", "排队味道店",
    "性价比餐厅", "约会餐厅", "商务餐厅", "川菜店",
]
NUMERIC_SUFFIX_RE = re.compile(r"[\u4e00-\u9fffA-Za-z·]+[0-9]{2,}$")

NAME_POOLS = {
    "川湘菜": {
        "prefix": ["山城", "巴渝", "锦里", "川巷", "辣府", "渝味", "小湘", "湘里", "辣堂", "椒香", "望湘", "青椒"],
        "suffix": ["小馆", "川菜馆", "家常菜", "江湖菜", "私房菜", "菜馆", "小炒", "食府"],
    },
    "粤菜": {
        "prefix": ["港湾", "粤景", "南园", "金记", "禧悦", "云记", "荔湾", "顺记", "南粤", "海记"],
        "suffix": ["茶餐厅", "烧味", "粥粉面", "粤菜馆", "小厨", "茶楼"],
    },
    "日料": {
        "prefix": ["青禾", "松月", "樱川", "竹里", "和风", "海岚", "晴川", "小町", "云隐", "山葵"],
        "suffix": ["食堂", "寿司", "居酒屋", "日料", "小馆", "割烹"],
    },
    "韩餐": {
        "prefix": ["首尔", "明洞", "韩屋", "釜山", "石锅", "梨花", "济州", "南山", "炭味", "青瓦"],
        "suffix": ["烤肉", "韩食", "小馆", "炸鸡", "部队锅", "料理"],
    },
    "西餐": {
        "prefix": ["麦田", "白橡", "南岸", "黑松", "蓝湾", "橄榄", "晨露", "橡木", "银匙", "海盐"],
        "suffix": ["西餐厅", "小馆", "牛排馆", "轻食", "Bistro", "餐吧"],
    },
    "火锅": {
        "prefix": ["红汤", "锦锅", "蜀锅", "巷口", "老灶", "沸炉", "锅边", "铜锅", "热辣", "云锅"],
        "suffix": ["火锅", "串串", "老火锅", "锅物", "涮肉", "锅坊"],
    },
    "烧烤": {
        "prefix": ["炭火", "夜巷", "炉边", "烤匠", "北巷", "火塘", "木炭", "烟火", "小炉", "串门"],
        "suffix": ["烧烤", "烤肉", "小串", "炭烤", "烤场", "烤坊"],
    },
    "江浙菜": {
        "prefix": ["江南", "南枝", "西湖", "桂雨", "沈园", "清溪", "月桥", "苏堤", "藕香", "吴越"],
        "suffix": ["小馆", "本帮菜", "江浙菜", "私房菜", "小厨", "菜馆"],
    },
    "甜品": {
        "prefix": ["花间", "云朵", "半糖", "蜜屿", "甜舍", "栗香", "小满", "奶油", "糖风", "莓园"],
        "suffix": ["甜品", "茶室", "烘焙", "下午茶", "甜点", "蛋糕店"],
    },
    "东南亚": {
        "prefix": ["南洋", "青柠", "椰林", "暹罗", "香茅", "海岛", "曼谷", "檬香", "星洲", "椰风"],
        "suffix": ["小馆", "餐室", "料理", "咖喱", "食堂", "餐厅"],
    },
    "轻食": {
        "prefix": ["青蔬", "麦芽", "晴野", "绿集", "春田", "植系", "轻禾", "谷雨", "鲜叶", "松果"],
        "suffix": ["轻食", "沙拉", "小馆", "餐室", "食堂", "健康餐"],
    },
    "家常": {
        "prefix": ["街坊", "巷尾", "灶边", "烟火", "老街", "邻里", "饭点", "小院", "南巷", "有味"],
        "suffix": ["小馆", "家常菜", "食堂", "小厨", "菜馆", "餐室"],
    },
}

STYLE_WORDS = {
    "budget": ["街坊", "巷口", "小院", "家常", "邻里"],
    "mid": ["小馆", "食堂", "餐室", "小厨", "馆"],
    "premium": ["私房", "雅集", "庭", "轩", "小宴"],
    "luxury": ["庭院", "宴庭", "雅庭", "上席", "云庭"],
}
BRANCH_WORDS = ["南馆", "北馆", "东馆", "西馆", "春馆", "秋馆", "里间", "外滩馆", "湖畔馆", "花园馆"]


def main() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    restaurants = data.get("restaurants", [])
    audit_before = audit_names(restaurants)
    old_to_new: dict[str, str] = {}
    used = {display_name(r) for r in restaurants if not is_bad_restaurant_name(display_name(r))}

    for restaurant in restaurants:
        old_name = display_name(restaurant)
        if is_bad_restaurant_name(old_name) or old_name in old_to_new:
            new_name = generate_natural_name(restaurant, used)
            restaurant["name"] = new_name
            restaurant["restaurantName"] = new_name
            old_to_new[old_name] = new_name
            used.add(new_name)

    replace_review_mentions(restaurants, old_to_new)
    audit_after = audit_names(restaurants)
    data["restaurants"] = restaurants
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "restaurant_count": len(restaurants),
        "fixed_names": len(old_to_new),
        "before": summarize_audit(audit_before),
        "after": summarize_audit(audit_after),
        "examples": list(old_to_new.items())[:20],
    }, ensure_ascii=False, indent=2))


def display_name(restaurant: dict[str, Any]) -> str:
    return str(restaurant.get("restaurantName") or restaurant.get("name") or "").strip()


def is_bad_restaurant_name(name: str) -> bool:
    if not name:
        return True
    chinese_chars = re.findall(r"[\u4e00-\u9fff]", name)
    if len(chinese_chars) < 2 or len(name) > 14:
        return True
    if NUMERIC_SUFFIX_RE.search(name):
        return True
    if any(ch in name for ch in BAD_CHARS):
        return True
    if any(term in name for term in LABEL_NAME_TERMS):
        return True
    if any(term in name for term in RESIDUE_TERMS):
        return True
    return False


def generate_natural_name(restaurant: dict[str, Any], used: set[str]) -> str:
    category = cuisine_category(str(restaurant.get("cuisine", "")))
    pool = NAME_POOLS.get(category, NAME_POOLS["家常"])
    tier = restaurant.get("priceTier") or infer_price_tier(restaurant.get("avgPrice", 0))
    positioning = restaurant.get("qualityPositioning", "")
    prefixes = pool["prefix"][:]
    suffixes = pool["suffix"][:]
    RANDOM.shuffle(prefixes)
    RANDOM.shuffle(suffixes)

    candidates: list[str] = []
    for prefix in prefixes:
        for suffix in suffixes:
            candidates.append(prefix + suffix)
            style = RANDOM.choice(STYLE_WORDS.get(tier, ["小馆"]))
            if style not in suffix:
                candidates.append(prefix + style)
    if positioning in {"business_friendly", "environment_driven"} or tier in {"premium", "luxury"}:
        candidates.extend([RANDOM.choice(prefixes) + word for word in ["雅庭", "私房菜", "小宴", "上席", "庭院"]])
    if positioning == "hidden_gem":
        candidates.extend([RANDOM.choice(prefixes) + word for word in ["巷口小馆", "街坊菜馆", "家常菜"]])

    for candidate in candidates:
        if candidate not in used and not is_bad_restaurant_name(candidate):
            return candidate
    base = prefixes[0] + suffixes[0]
    for branch in BRANCH_WORDS:
        candidate = base + branch
        if candidate not in used and not is_bad_restaurant_name(candidate):
            return candidate
    raise RuntimeError(f"无法生成唯一自然店名: {restaurant.get('id')}")


def cuisine_category(cuisine: str) -> str:
    if "川" in cuisine or "湘" in cuisine:
        return "川湘菜"
    if "粤" in cuisine:
        return "粤菜"
    if "日" in cuisine:
        return "日料"
    if "韩" in cuisine:
        return "韩餐"
    if "西餐" in cuisine:
        return "西餐"
    if "火锅" in cuisine:
        return "火锅"
    if "烧烤" in cuisine:
        return "烧烤"
    if "江浙" in cuisine or "本帮" in cuisine:
        return "江浙菜"
    if "甜" in cuisine or "咖啡" in cuisine:
        return "甜品"
    if "东南亚" in cuisine:
        return "东南亚"
    if "轻食" in cuisine or "素食" in cuisine or "沙拉" in cuisine:
        return "轻食"
    return "家常"


def infer_price_tier(price: Any) -> str:
    try:
        value = float(price or 0)
    except (TypeError, ValueError):
        return "mid"
    if value <= 90:
        return "budget"
    if value <= 160:
        return "mid"
    if value <= 280:
        return "premium"
    return "luxury"


def replace_review_mentions(restaurants: list[dict[str, Any]], old_to_new: dict[str, str]) -> None:
    for restaurant in restaurants:
        for review in restaurant.get("reviews", []) or []:
            content = str(review.get("content", ""))
            for old, new in old_to_new.items():
                if old and old in content:
                    content = content.replace(old, new)
            review["content"] = content


def audit_names(restaurants: list[dict[str, Any]]) -> dict[str, Any]:
    names = [display_name(r) for r in restaurants]
    counts = Counter(names)
    numeric = []
    residue = []
    labels = []
    mojibake = []
    too_short_or_long = []
    for restaurant in restaurants:
        rid = restaurant.get("id")
        name = display_name(restaurant)
        if NUMERIC_SUFFIX_RE.search(name):
            numeric.append((rid, name))
        if any(term in name for term in RESIDUE_TERMS):
            residue.append((rid, name))
        if any(term in name for term in LABEL_NAME_TERMS):
            labels.append((rid, name))
        if any(ch in name for ch in BAD_CHARS):
            mojibake.append((rid, name))
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", name)
        if len(chinese_chars) < 2 or len(name) > 14:
            too_short_or_long.append((rid, name))
    duplicates = [(name, count) for name, count in counts.items() if count > 1]
    return {
        "numeric_suffix": numeric,
        "residue": residue,
        "labels": labels,
        "mojibake": mojibake,
        "too_short_or_long": too_short_or_long,
        "duplicates": duplicates,
        "pattern_top": counts.most_common(20),
    }


def summarize_audit(audit: dict[str, Any]) -> dict[str, int]:
    return {
        "numeric_suffix": len(audit["numeric_suffix"]),
        "residue": len(audit["residue"]),
        "labels": len(audit["labels"]),
        "mojibake": len(audit["mojibake"]),
        "too_short_or_long": len(audit["too_short_or_long"]),
        "duplicates": len(audit["duplicates"]),
    }


if __name__ == "__main__":
    main()
