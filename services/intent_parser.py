# -*- coding: utf-8 -*-
"""
饭局画像解析模块 —— intent_parser.py

根据用户自然语言输入和选择标签，解析出结构化的饭局画像 MealIntent。

设计原则：
- 不针对固定示例写死结果
- 支持自由表达，通过关键词映射 + 语义推断生成画像
- 不同输入产生不同画像
- 标签优先级高于 NLU 猜测
- 自然语言输入可以为空（仅标签也可生成 mealIntent）
- 标签输入可以为空（仅自然语言也可生成 mealIntent）
- 两者都有时融合，标签约束优先

解析流程：
1. 先用规则从自然语言中提取结构化约束
2. 用 tag_registry 将 selectedTags 标准化
3. 将标签结果覆盖/补充到自然语言解析结果
4. 标签中的明确约束优先级高于规则猜测
"""
from __future__ import annotations

import re
from typing import List, Optional, Union

from .tag_registry import normalize_selected_tags, apply_tags_to_meal_intent


# ============================================================
# 场景关键词映射（自然语言 → scene 枚举）
# ============================================================
SCENE_KEYWORDS: dict[str, list[str]] = {
    "date": ["约会", "女朋友", "男朋友", "对象", "情侣", "纪念日", "浪漫", "两个人约饭", "带她", "带他"],
    "family": ["家庭", "父母", "爸妈", "带孩子", "小孩", "老人", "全家", "一家人"],
    "friends": ["朋友", "同学", "聚会", "聚餐", "兄弟", "闺蜜", "几个人", "大家"],
    "business": ["商务", "客户", "领导", "宴请", "应酬", "谈事"],
    "solo": ["一个人", "自己", "独处", "一人食", "单独"],
    "celebration": ["庆祝", "生日", "升职", "毕业", "喜事"],
    "casual": ["随便", "凑合", "不太讲究", "填饱肚子"],
    "late_night": ["深夜", "夜宵", "凌晨", "晚上十点"],
}

# 优先维度关键词映射
PRIORITY_KEYWORDS: dict[str, list[str]] = {
    "taste": [
        "味道", "口味", "好吃", "不能翻车", "口味不能差", "嘴刁",
        "不能难吃", "别翻车", "好吃就行", "太难吃", "难吃",
        "不能太难吃", "不能差", "别踩雷", "不踩雷", "踩雷",
        "不能踩雷", "别踩坑", "不踩坑", "别坑", "太坑",
        "别翻车", "不翻车", "菜不能差", "菜不好", "味道不能差",
        "别太难吃", "好吃点", "味道好", "口味好", "嘴馋",
    ],
    "environment": [
        "环境", "氛围", "安静", "浪漫", "氛围感", "情调", "舒服",
        "别太吵", "不吵", "安静点", "不太吵", "不能太吵",
        "环境好", "氛围好", "有气氛", "氛围不错", "环境舒服",
        "环境差点", "环境差点没关系",
    ],
    "service": ["服务", "态度", "贴心", "周到", "服务好", "服务差"],
    "value": [
        "性价比", "划算", "实惠", "便宜", "不贵", "别太贵",
        "不贵就行", "人均", "太贵", "不能太贵", "实惠点",
        "便宜点", "别太贵", "别坑钱",
    ],
    "photo": ["拍照", "出片", "打卡", "好看", "颜值", "拍照出片", "适合拍照", "出片率"],
    "ingredient": ["食材", "新鲜", "品质", "真材实料", "食材好"],
    "consistency": ["稳定", "靠谱", "不翻车", "不会翻车", "踩雷", "不能翻车", "别翻车"],
    "novelty": ["新店", "没吃过", "猎奇", "新鲜感"],
}

# 规避风险关键词映射
AVOID_RISK_KEYWORDS: dict[str, list[str]] = {
    "fake_reviews": ["刷评", "假评", "水军", "假评分"],
    "influencer_hype": [
        "网红", "炒作", "溢价", "名不副实", "不要网红溢价",
        "网红溢价", "网红店", "网红坑", "照骗",
    ],
    "prepared_food": ["预制菜", "预制", "加热菜", "不是现做", "不是现做的"],
    "long_queue": [
        "排队", "等位", "不想等", "不想排", "等太久",
        "别等位", "不想排队", "别排队", "排队太久",
    ],
    "inconsistent": ["不稳定", "时好时坏", "看运气", "翻车", "踩雷", "踩坑"],
    "hygiene": ["卫生", "干净", "脏", "不干净", "卫生差"],
    "price_trap": ["宰客", "刺客", "坑", "高价低质", "坑人", "太坑了", "坑钱"],
}

# 容忍短板关键词映射
TOLERATED_KEYWORDS: dict[str, list[str]] = {
    "environment": [
        "环境无所谓", "不在乎环境", "环境不重要", "环境差点没关系",
        "环境不讲究", "环境差无所谓",
    ],
    "service": [
        "服务无所谓", "不在乎服务", "服务不重要", "服务差点没关系",
        "服务无所谓", "服务差无所谓", "不在乎态度", "态度无所谓",
    ],
    "distance": ["远一点也行", "不怕远", "距离无所谓", "可以远", "远点没事", "可以远一点"],
    "wait": ["可以等", "等一会没关系", "排队也行", "等位没关系"],
    "price": ["贵一点也行", "不在乎价格", "预算灵活", "贵点没事", "不在乎多少钱"],
    "consistency": ["偶尔翻车没事", "可以冒险"],
    "photo": ["不考虑拍照", "拍照不重要", "不在乎拍照", "出片不重要"],
}

# 饮食约束关键词映射
DIET_CONSTRAINT_KEYWORDS: dict[str, list[str]] = {
    "no_spicy": ["不吃辣", "不要辣", "怕辣", "不能吃辣", "别太辣", "不要辣的", "忌辣", "不能辣"],
    "light": ["清淡", "养生", "健康", "低油", "不油腻"],
    "halal": ["清真"],
    "halal_preferred": ["清真优先", "最好清真"],
    "vegetarian": ["素食", "素菜", "吃素"],
    "allergy_seafood": ["海鲜过敏"],
    "no_seafood": ["不吃海鲜", "不要海鲜"],
    "no_beef_lamb": ["不吃牛羊肉", "不吃牛肉羊肉"],
    "no_beef": ["不吃牛肉", "不要牛肉"],
    "no_lamb": ["不吃羊肉", "不要羊肉"],
    "no_pork": ["不吃猪肉", "不要猪肉"],
    "no_raw": ["不吃生", "怕生食"],
    "no_raw_cold": ["不能吃生冷", "不吃生冷", "不要生冷", "想吃热乎", "热乎一点"],
    "kid_friendly": ["带小孩", "带孩子", "小孩不能"],
}

# 冲突点关键词
CONFLICT_PATTERNS: list[tuple[list[str], list[str], str]] = [
    (["拍照", "出片"], ["不在乎环境", "环境无所谓"], "拍照需要好环境，但又不在乎环境"),
    (["预算"], ["贵一点也行", "不在乎价格"], "提到预算但又不介意价格"),
    (["不想排队", "不想等"], ["可以等", "排队也行"], "既不想排队又可以等"),
]

# 菜系关键词映射
CUISINE_MAP: dict[str, str] = {
    "川菜": "中餐-川菜", "火锅": "火锅", "日料": "日料", "韩餐": "韩餐",
    "粤菜": "中餐-粤菜", "湘菜": "中餐-湘菜", "西餐": "西餐", "烧烤": "烧烤",
    "云南菜": "中餐-云南菜", "东北菜": "中餐-东北菜", "鲁菜": "中餐-鲁菜",
    "轻食": "轻食沙拉", "沙拉": "轻食沙拉", "江浙菜": "中餐-江浙菜",
    "湖南菜": "中餐-湘菜", "湘味": "中餐-湘菜", "小炒": "中餐-湘菜",
    "四川菜": "中餐-川菜", "川味": "中餐-川菜",
    "广东菜": "中餐-粤菜", "茶餐厅": "中餐-粤菜", "烧味": "中餐-粤菜",
    "本帮菜": "中餐-江浙菜", "杭帮菜": "中餐-江浙菜", "淮扬菜": "中餐-江浙菜",
    "日本料理": "日料", "寿司": "日料", "居酒屋": "日料",
    "韩国料理": "韩餐", "烤肉": "韩餐", "部队锅": "韩餐",
    "老火锅": "火锅", "串串": "火锅", "锅物": "火锅",
    "烤串": "烧烤", "炭烤": "烧烤",
    "牛排": "西餐", "意面": "西餐", "Bistro": "西餐", "bistro": "西餐",
    "健康餐": "轻食沙拉", "甜品": "咖啡甜点", "下午茶": "咖啡甜点", "烘焙": "咖啡甜点",
}

# 本地人/常客关键词
LOCAL_KEYWORDS: list[str] = ["本地人", "常去", "小馆", "老店", "老字号", "巷子", "宝藏", "本地", "地道的"]

# 值得跑远关键词
WORTH_DISTANCE_KEYWORDS: list[str] = ["值得跑", "值得去", "值得远", "值得专门去", "值得跑远"]

# 附近/距离关键词
NEARBY_KEYWORDS: list[str] = ["附近", "离我近", "别太远", "近一点", "附近优先", "不要太远", "不想走远", "离得近"]
MALL_KEYWORDS: list[str] = ["商场里", "方便停车", "商场", "购物中心"]
SUBWAY_KEYWORDS: list[str] = ["地铁附近", "地铁旁", "地铁口", "地铁站"]
SCHOOL_KEYWORDS: list[str] = ["学校附近", "学校旁边", "大学旁边"]
OFFICE_KEYWORDS: list[str] = ["写字楼附近", "公司附近", "办公室附近"]
DATE_AREA_KEYWORDS: list[str] = ["约会地点", "情调区", "约会区域"]

# 场景默认优先维度
SCENE_DEFAULTS: dict[str, list[str]] = {
    "date": ["environment", "taste"],
    "business": ["environment", "service"],
    "family": ["value", "taste"],
    "friends": ["taste", "value"],
    "solo": ["taste"],
    "celebration": ["environment", "taste"],
    "casual": ["value"],
    "late_night": ["taste"],
}

# 合法枚举值
VALID_SCENES = {"date", "family", "friends", "business", "solo", "celebration", "casual", "late_night"}
VALID_PHOTO_NEEDS = {"none", "nice_to_have", "important", "must"}
VALID_RISK_TOLERANCES = {"very_low", "low", "medium", "high"}
VALID_PRIORITY_ASPECTS = {"taste", "environment", "service", "value", "photo", "ingredient", "consistency", "novelty"}
VALID_AVOID_RISKS = {"fake_reviews", "influencer_hype", "prepared_food", "long_queue", "inconsistent", "hygiene", "price_trap"}
VALID_DIET_CONSTRAINTS = {
    "no_spicy", "light", "halal", "vegetarian", "allergy_seafood", "no_raw",
    "no_beef", "no_lamb", "no_beef_lamb", "no_pork", "no_seafood",
    "no_raw_cold", "halal_preferred", "kid_friendly",
}
VALID_TOLERATED_WEAKNESSES = {"environment", "service", "distance", "wait", "price", "consistency", "photo"}
VALID_BUDGET_FLEXIBILITY = {"high", "medium", "low", "unknown"}
VALID_PRICE_SENSITIVITY = {"low", "medium", "high"}
VALID_BUDGET_INTENTS = {
    "strict_limit",
    "lower_bound",
    "target_around",
    "range",
    "flexible",
    "no_limit",
    "value_first",
    "premium_preferred",
    "unknown",
}
VALID_TASTE_PRIORITY_LEVELS = {"dominant", "high", "medium", "unknown"}
VALID_MOOD_CONTEXTS = {"comfort", "low_energy", "celebration", "business", "normal", "unknown"}
VALID_DECISION_BURDENS = {"low_friction", "normal", "exploratory"}
VALID_DINING_TIMING_INTENTS = {"eat_now", "later_today", "planned", "flexible", "unknown"}
VALID_TIME_FLEXIBILITY = {"low", "medium", "high", "unknown"}


def _append_unique(items: list[str], value: str) -> None:
    """Append value to a list if it is non-empty and not already present."""
    if value and value not in items:
        items.append(value)


def _contains_any(text: str, phrases: list[str]) -> bool:
    return any(p in text for p in phrases)


def _parse_small_cn_number(text: str) -> Optional[int]:
    """Parse small Chinese numerals used in distance/wait expressions."""
    if not text:
        return None
    if text.isdigit():
        return int(text)
    digits = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9}
    if text == "十":
        return 10
    if text.startswith("十") and len(text) == 2:
        return 10 + digits.get(text[1], 0)
    if text.endswith("十") and len(text) == 2:
        return digits.get(text[0], 0) * 10
    if "十" in text and len(text) == 3:
        high, low = text.split("十", 1)
        return digits.get(high, 0) * 10 + digits.get(low, 0)
    return digits.get(text)


def _parse_walking_distance_minutes(raw_user_input: str | None) -> Optional[int]:
    """Extract walking distance tolerance such as '走路10分钟以内'."""
    compact = re.sub(r"\s+", "", raw_user_input or "")
    patterns = [
        r"(?:走路|步行)([一二两三四五六七八九十\d]{1,3})分钟(?:以内|内|之内|左右)?",
        r"([一二两三四五六七八九十\d]{1,3})分钟(?:以内|内|之内|左右)?(?:走路|步行)(?:能到|到|可到)?",
        r"(?:走路|步行)(?:别超过|不超过|最多)([一二两三四五六七八九十\d]{1,3})分钟",
        r"(?:离我近点|近点|不想走太远).*?([一二两三四五六七八九十\d]{1,3})分钟(?:以内|内|之内)?",
        r"(?:到店|路程|距离).*?([一二两三四五六七八九十\d]{1,3})分钟(?:以内|内|之内|左右)?",
        r"([一二两三四五六七八九十\d]{1,3})分钟(?:以内|内|之内|左右)?(?:到店|能到)",
    ]
    for pattern in patterns:
        match = re.search(pattern, compact)
        if match:
            value = _parse_small_cn_number(match.group(1))
            if value is not None and 1 <= value <= 60:
                return value
    return None


_CN_NUMBERS: dict[str, int] = {
    "一": 1,
    "两": 2,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


def _parse_count_token(token: str | None) -> Optional[int]:
    if not token:
        return None
    token = token.strip()
    if token.isdigit():
        return int(token)
    return _parse_small_cn_number(token) or _CN_NUMBERS.get(token)


def _extract_total_party_size(raw_user_input: str | None) -> Optional[int]:
    """Extract the whole-party size before looking at subgroup mentions."""
    compact = re.sub(r"\s+", "", raw_user_input or "")
    if not compact:
        return None
    count_token = r"(\d{1,2}|[一两二三四五六七八九十])"
    total_patterns = [
        rf"{count_token}(?:个)?(?:人|位)(?:吃|聚餐|一起|同行|用餐|吃饭)",
        rf"{count_token}(?:个)?(?:人|位)(?:都|大家|全部|一起)",
        rf"(?:我们|咱们|一共|总共|总计|这次){count_token}(?:个)?(?:人|位)",
    ]
    for pattern in total_patterns:
        match = re.search(pattern, compact)
        if match:
            return _parse_count_token(match.group(1))

    # Fallback: use the first count only if it is not clearly a subgroup clause.
    match = re.search(rf"{count_token}(?:个)?(?:人|位)", compact)
    if match:
        after = compact[match.end(): match.end() + 4]
        before = compact[max(0, match.start() - 3): match.start()]
        subgroup_after = ("想", "要", "要求", "不吃", "不能", "负责", "爱", "喜欢")
        subgroup_before = ("另", "其中", "有", "剩下", "其他")
        if not after.startswith(subgroup_after) and not any(before.endswith(item) for item in subgroup_before):
            return _parse_count_token(match.group(1))
    return None


def _extract_wait_tolerance_minutes(raw_user_input: str | None) -> Optional[int]:
    """Extract common wait tolerance such as '排队半小时以内' or '最多等20分钟'."""
    compact = re.sub(r"\s+", "", raw_user_input or "")
    if not compact:
        return None
    count_token = r"(\d{1,3}|[一两二三四五六七八九十]{1,3})"
    distance_time_patterns = [
        rf"(?:走路|步行).*?{count_token}分钟",
        rf"{count_token}分钟(?:以内|内|左右)?(?:走路|步行|到店|能到)",
        rf"(?:到店|路程|距离).*?{count_token}分钟",
    ]
    if any(re.search(pattern, compact) for pattern in distance_time_patterns):
        return None
    if re.search(r"(?:排队|等|等位)?半(?:个)?小时(?:以内|内|左右)?", compact):
        return 30
    patterns = [
        rf"(?:能接受|可以接受|接受|最多|不超过|别超过|控制在)?(?:排队|等位|等)?{count_token}分钟(?:以内|内|左右)?",
        rf"(?:超过){count_token}分钟(?:就换|就不等|不等)",
    ]
    for pattern in patterns:
        match = re.search(pattern, compact)
        if match:
            value = _parse_count_token(match.group(1))
            if value is not None and 0 <= value <= 300:
                return value
    return None


def _preferences_from_text(text: str) -> tuple[dict, dict]:
    """Return subgroup-level preferences and constraints from a short clause."""
    preferences: dict = {}
    constraints: dict = {}
    aspects: list[str] = []

    photo_negative = _contains_any(text, ["不考虑拍照", "拍照不重要", "不在乎拍照", "出片不重要"])
    if not photo_negative and _contains_any(text, ["拍照", "出片", "打卡"]):
        preferences["photoNeed"] = "important"
        _append_unique(aspects, "photo")

    if _contains_any(text, ["味道好", "味道要好", "好吃", "美味", "口味好", "不能难吃"]):
        _append_unique(aspects, "taste")

    if _contains_any(text, ["环境好", "安静", "氛围"]):
        _append_unique(aspects, "environment")

    if _contains_any(text, ["性价比", "便宜", "划算", "别太贵"]):
        _append_unique(aspects, "value")

    if aspects:
        preferences["priorityAspects"] = aspects

    diet_constraints: list[str] = []
    if _is_hard_no_spicy_text(text):
        _append_unique(diet_constraints, "no_spicy")
    if _contains_any(text, ["吃素", "素食"]):
        _append_unique(diet_constraints, "vegetarian")
    if _contains_any(text, ["海鲜过敏"]):
        _append_unique(diet_constraints, "allergy_seafood")
    if diet_constraints:
        constraints["dietConstraints"] = diet_constraints

    return preferences, constraints


def _parse_group_preferences(raw_user_input: str | None, party_size: int | None = None) -> list[dict]:
    """Extract subgroup preferences without letting subgroup counts overwrite partySize."""
    compact = re.sub(r"\s+", "", raw_user_input or "")
    if not compact:
        return []

    results: list[dict] = []

    def add_group(count: Optional[int], text: str) -> None:
        preferences, constraints = _preferences_from_text(text)
        if not preferences and not constraints:
            return
        group = {"count": count, "preferences": preferences, "constraints": constraints}
        if group not in results:
            results.append(group)

    count_token = r"(\d{1,2}|[一两二三四五六七八九十])"
    for match in re.finditer(rf"{count_token}(?:个)?人(?:想|要|要求|喜欢|希望)([^，。；;、]+)", compact):
        add_group(_parse_count_token(match.group(1)), match.group(2))

    for match in re.finditer(r"有人(?:想|要|要求|喜欢|希望)([^，。；;、]+)", compact):
        add_group(None, match.group(1))

    if "其他人" in compact:
        for match in re.finditer(r"其他人(?:想|要|要求|喜欢|希望)([^，。；;、]+)", compact):
            explicit_count = sum(group["count"] or 0 for group in results)
            remaining = None
            if party_size and explicit_count < party_size:
                remaining = party_size - explicit_count
            add_group(remaining, match.group(1))

    person_patterns = [
        (r"不吃辣的人", "不吃辣"),
        (r"想拍照的人", "拍照"),
        (r"想出片的人", "出片"),
        (r"吃素的人", "吃素"),
    ]
    for pattern, meaning in person_patterns:
        if re.search(pattern, compact):
            add_group(None, meaning)

    return results


def _is_optional_cuisine_context(text: str, kw: str) -> bool:
    optional_phrases = [
        f"不是非要{kw}", f"不一定要{kw}", f"不强求{kw}",
        f"{kw}也行", f"{kw}可以", "不限定菜系", "没有特别想吃的菜系",
    ]
    if any(phrase in text for phrase in optional_phrases):
        return True
    return False


def _is_excluded_cuisine_context(text: str, kw: str) -> bool:
    excluded_phrases = [f"不要{kw}", f"不想吃{kw}", f"今天不吃{kw}", f"不吃{kw}", f"除了{kw}都行"]
    return any(phrase in text for phrase in excluded_phrases)


def _is_hard_no_spicy_text(text: str) -> bool:
    hard_phrases = [
        "不吃辣", "不能吃辣", "一点辣都不行", "有不吃辣", "有人不吃辣",
        "多了一个不吃辣", "忌辣", "完全不能吃辣", "不要辣的",
    ]
    weak_or_negated = [
        "不是不能吃辣", "不是不吃辣", "能吃一点辣", "可以吃辣",
        "只是不要太辣", "只是不想太辣", "别太辣", "不要太辣", "微辣就行",
        "辣度低一点", "可以吃辣但别重辣", "不是不能吃辣只是不想太辣",
    ]
    if any(phrase in text for phrase in weak_or_negated):
        return False
    return any(phrase in text for phrase in hard_phrases)


def _is_mild_spicy_preference(text: str) -> bool:
    mild_phrases = [
        "不是不能吃辣", "不是不吃辣", "只是不想太辣", "不要太辣", "别太辣",
        "微辣就行", "辣度低一点", "能吃一点辣", "可以吃辣但别重辣",
    ]
    return any(phrase in text for phrase in mild_phrases)


def _has_spicy_conflict(text: str) -> bool:
    avoid_spicy = any(phrase in text for phrase in ["不想吃辣", "不要太辣", "别太辣", "不吃辣", "不能吃辣"])
    wants_heavy_spicy = any(phrase in text for phrase in ["重辣", "越辣越好", "很辣", "辣一点"])
    return avoid_spicy and wants_heavy_spicy


def _normalize_cuisine_preferences(values: list[str]) -> list[str]:
    try:
        from .constraint_engine import normalize_cuisine_preferences
        return normalize_cuisine_preferences(values)
    except Exception:
        normalized: list[str] = []
        for value in values or []:
            cuisine = CUISINE_MAP.get(str(value).strip(), str(value).strip())
            if cuisine and cuisine not in normalized:
                normalized.append(cuisine)
        return normalized


def infer_timing_intent_from_text(raw_user_input: str | None) -> dict:
    """Infer lightweight timing context from user text; no real booking/queue ability implied."""
    raw = (raw_user_input or "").lower().replace(" ", "")
    eat_now_terms = ["现在就吃", "马上吃", "立刻吃", "快点吃上", "赶紧吃", "饿了", "现在吃", "马上去"]
    later_today_terms = ["今晚", "今天晚上", "下班后", "晚点", "一会儿", "等会儿", "稍后"]
    planned_terms = ["周末", "提前安排", "约个时间", "约时间", "下次去", "计划一下", "提前规划", "改天去"]
    flexible_terms = ["先看看", "收藏", "有空去", "不急", "值得去", "找一家值得", "以后去", "不着急", "值得等", "不着急等"]
    mitigation_terms = ["提前安排", "提前取号", "可以取号", "先取号", "预约", "可以预约", "错峰", "避开高峰"]
    no_wait_terms = ["不排队", "不想等", "不想排队", "别等太久", "不想排队等太久", "不用等"]

    timing = "unknown"
    flexibility = "unknown"
    mitigation: bool | None = None
    if _contains_any(raw, eat_now_terms):
        timing = "eat_now"
        flexibility = "low"
        mitigation = False
    if _contains_any(raw, later_today_terms):
        timing = "later_today"
        flexibility = "medium"
    if _contains_any(raw, planned_terms):
        timing = "planned"
        flexibility = "high"
        mitigation = True
    if _contains_any(raw, flexible_terms):
        timing = "flexible"
        flexibility = "high"
        mitigation = True
    if _contains_any(raw, mitigation_terms):
        mitigation = True
        if timing == "unknown":
            timing = "planned"
            flexibility = "high"
        elif timing == "eat_now":
            flexibility = "medium"
    if _contains_any(raw, no_wait_terms) and mitigation is not True:
        flexibility = "low"
        mitigation = False
    return {
        "diningTimingIntent": timing,
        "timeFlexibility": flexibility,
        "queueMitigationAccepted": mitigation,
    }


def parse_budget_semantics(raw_user_input: str | None) -> dict:
    """Parse price semantics without treating every number as a budget ceiling."""
    text = (raw_user_input or "").lower()
    compact = re.sub(r"\s+", "", text)
    result = {
        "budgetMax": None,
        "budgetMin": None,
        "budgetTarget": None,
        "budgetRange": {"min": None, "max": None},
        "budgetIntent": "unknown",
        "budgetFlexibility": "unknown",
        "priceSensitivity": "medium",
        "semanticWarnings": [],
    }

    def set_range(low: int, high: int) -> dict:
        if low > high:
            low, high = high, low
        result.update({
            "budgetMin": low,
            "budgetMax": high,
            "budgetTarget": None,
            "budgetRange": {"min": low, "max": high},
            "budgetIntent": "range",
            "budgetFlexibility": "medium",
            "priceSensitivity": "medium",
        })
        return result

    # 1. Range semantics: "100到150", "100-150之间".
    range_match = re.search(
        r"(?:人均|预算)?(?:约|大概)?(\d{2,4})(?:元)?(?:到|至|\-|~|—)(\d{2,4})(?:元)?(?:之间|都可以|左右|上下)?",
        compact,
    )
    if range_match:
        return set_range(int(range_match.group(1)), int(range_match.group(2)))

    # 2. Lower bound semantics: never write these into budgetMax.
    lower_patterns = [
        r"(?:人均|预算)?(?:至少|不低于)(\d{2,4})",
        r"(?:人均|预算)?(\d{2,4})(?:元)?(?:以上|往上|起)",
        r"不想太便宜.*?(?:人均|预算)?(\d{2,4})(?:元)?(?:以上|往上|起)?",
    ]
    for pattern in lower_patterns:
        match = re.search(pattern, compact)
        if match:
            value = int(match.group(1))
            result.update({
                "budgetMin": value,
                "budgetMax": None,
                "budgetTarget": None,
                "budgetRange": {"min": value, "max": None},
                "budgetIntent": "premium_preferred" if "寒酸" in compact or "不想太便宜" in compact else "lower_bound",
                "budgetFlexibility": "high" if "也行" in compact else "medium",
                "priceSensitivity": "low" if "也行" in compact or "不想太便宜" in compact else "medium",
            })
            return result

    # 3. Target-around semantics.
    target_patterns = [
        r"(?:人均|预算)?(\d{2,4})(?:元)?(?:左右|上下|附近)",
        r"(?:大概|差不多|约|大约)(?:人均|预算)?(\d{2,4})(?:元)?",
    ]
    for pattern in target_patterns:
        match = re.search(pattern, compact)
        if match:
            value = int(match.group(1))
            result.update({
                "budgetMax": None,
                "budgetMin": None,
                "budgetTarget": value,
                "budgetRange": {"min": max(0, int(value * 0.8)), "max": int(value * 1.2)},
                "budgetIntent": "target_around",
                "budgetFlexibility": "medium",
                "priceSensitivity": "medium",
            })
            return result

    # 3. Upper bound semantics.
    upper_patterns = [
        r"(?:人均|预算)?(?:不超过|别超过|最多|控制在)(\d{2,4})(?:元)?(?:以内)?",
        r"(?:人均|预算)?(\d{2,4})(?:元)?以内",
        r"预算(\d{2,4})(?:元)?",
        r"人均(\d{2,4})(?:元)?",
    ]
    for pattern in upper_patterns:
        match = re.search(pattern, compact)
        if match:
            value = int(match.group(1))
            result.update({
                "budgetMax": value,
                "budgetMin": None,
                "budgetTarget": None,
                "budgetRange": {"min": None, "max": value},
                "budgetIntent": "strict_limit",
                "budgetFlexibility": "low",
                "priceSensitivity": "high",
            })
            return result

    # 5. Price attitude without a numeric ceiling.
    no_limit_budget_phrases = [
        "多贵都没关系", "多贵都行", "预算不是问题", "预算没问题", "预算不限",
        "不差钱", "价格无所谓", "价钱无所谓", "不用考虑价格", "不考虑价格",
        "吃多贵的都没事", "吃多贵都没事", "吃多贵的都没关系", "吃多贵都没关系",
        "价格不用管", "预算不用考虑",
    ]
    flexible_budget_phrases = [
        "贵点没关系", "贵一点没关系", "贵点也行", "贵一点也行", "贵也可以",
        "贵点可以", "稍微贵点也行", "预算可以放宽", "预算弹性", "价格可以接受",
        "只要好吃贵点也行", "只要好吃贵点没关系", "吃贵点没事", "吃贵点也行",
    ]
    value_first_phrases = ["性价比", "便宜点", "便宜一点", "别太贵", "不要太贵", "划算", "省钱", "实惠"]
    fuzzy_value_phrases = [
        "预算有限", "手头紧", "省一点", "控制一下预算", "不想花太多",
        "便宜点但别太差", "价格别离谱", "价格不要离谱",
    ]
    if _contains_any(compact, no_limit_budget_phrases):
        result.update({"budgetIntent": "no_limit", "budgetFlexibility": "high", "priceSensitivity": "low"})
    elif _contains_any(compact, flexible_budget_phrases):
        result.update({"budgetIntent": "flexible", "budgetFlexibility": "high", "priceSensitivity": "low"})
    elif _contains_any(compact, value_first_phrases + fuzzy_value_phrases):
        result.update({"budgetIntent": "value_first", "budgetFlexibility": "low", "priceSensitivity": "high"})
        if _contains_any(compact, fuzzy_value_phrases):
            result["semanticWarnings"].append("预算表达偏模糊，系统会按价格敏感处理，但不会假设具体预算上限。")
    if result["budgetIntent"] == "value_first" and _contains_any(compact, ["特别高端", "必须高端", "很高端", "米其林"]):
        result["semanticWarnings"].append("预算有限和高端要求存在取舍，系统会优先寻找价格友好但不明显降质的选择。")

    return result


def normalize_semantic_consistency(meal_intent: dict, raw_user_input: str | None = None) -> dict:
    """Keep mealIntent fields semantically consistent without changing API shape."""
    intent = dict(meal_intent)
    raw = (raw_user_input or "").lower()

    for key in ["priorityAspects", "avoidRisks", "dietConstraints", "toleratedWeaknesses", "conflictPoints"]:
        value = intent.get(key)
        intent[key] = list(value) if isinstance(value, list) else []

    intent.setdefault("budgetMin", None)
    intent.setdefault("budgetTarget", None)
    budget_range = intent.get("budgetRange")
    if not isinstance(budget_range, dict):
        budget_range = {"min": intent.get("budgetMin"), "max": intent.get("budgetMax")}
    budget_range.setdefault("min", intent.get("budgetMin"))
    budget_range.setdefault("max", intent.get("budgetMax"))
    intent["budgetRange"] = budget_range

    if intent.get("scene") == "solo" and not intent.get("groupPreferences") and (intent.get("partySize") in (None, 2)):
        intent["partySize"] = 1
    elif intent.get("scene") == "solo" and intent.get("partySize", 1) > 1:
        intent["scene"] = "friends" if intent.get("partySize", 0) >= 3 else "casual"

    intent["cuisinePreference"] = _normalize_cuisine_preferences(intent.get("cuisinePreference") or [])
    if raw_user_input:
        optional_cuisines: list[str] = []
        kept_cuisines: list[str] = []
        compact_raw = re.sub(r"\s+", "", raw_user_input)
        for kw, cuisine in CUISINE_MAP.items():
            if kw in compact_raw and _is_optional_cuisine_context(compact_raw, kw):
                _append_unique(optional_cuisines, cuisine)
        if optional_cuisines:
            for cuisine in intent["cuisinePreference"]:
                if cuisine not in optional_cuisines:
                    kept_cuisines.append(cuisine)
            intent["cuisinePreference"] = kept_cuisines
            intent["cuisineOptional"] = list(dict.fromkeys(optional_cuisines))
            intent.setdefault("semanticWarnings", [])
            _append_unique(intent["semanticWarnings"], "菜系不是硬性要求，系统不会把它作为候选池硬约束。")

    if _is_mild_spicy_preference(raw):
        intent["dietConstraints"] = [d for d in intent["dietConstraints"] if d != "no_spicy"]
        intent["spicyTolerance"] = "mild"
        intent.setdefault("semanticWarnings", [])
        _append_unique(intent["semanticWarnings"], "你表达的是降低辣度偏好，不是完全不能吃辣。")

    if _has_spicy_conflict(raw):
        hard_spicy_inability = _contains_any(raw, ["不能吃辣", "一点辣都不行", "完全不能吃辣", "忌辣"])
        if not hard_spicy_inability:
            intent["dietConstraints"] = [d for d in intent["dietConstraints"] if d != "no_spicy"]
        intent["spicyTolerance"] = "mild"
        _append_unique(intent["conflictPoints"], "spicy_conflict")
        intent.setdefault("semanticWarnings", [])
        if hard_spicy_inability:
            _append_unique(intent["semanticWarnings"], "你同时表达了不能吃辣和重辣偏好，系统会优先保障不吃辣硬约束，并建议确认辣度。")
        else:
            _append_unique(intent["semanticWarnings"], "你同时表达了不想吃辣和重辣偏好，系统会优先避免过辣，同时保留口味/菜系偏好。")

    price_insensitive = (
        intent.get("budgetIntent") in ("no_limit", "flexible")
        or intent.get("priceSensitivity") == "low"
        or intent.get("budgetFlexibility") == "high"
    )
    budget_sensitive = (
        intent.get("budgetMax") is not None
        or intent.get("budgetIntent") in ("strict_limit", "value_first", "range")
        or intent.get("priceSensitivity") == "high"
    )
    if intent.get("budgetIntent") in ("lower_bound", "premium_preferred"):
        intent["budgetMax"] = None
        intent["budgetRange"]["max"] = None
        if intent.get("budgetFlexibility") == "unknown":
            intent["budgetFlexibility"] = "medium"
        if intent.get("priceSensitivity") == "high":
            intent["priceSensitivity"] = "medium"
        intent["priorityAspects"] = [a for a in intent["priorityAspects"] if a != "value"]
    elif price_insensitive and intent.get("budgetIntent") != "value_first":
        if intent.get("budgetIntent") == "unknown":
            intent["budgetIntent"] = "no_limit"
        intent["budgetFlexibility"] = "high"
        intent["priceSensitivity"] = "low"
        if intent.get("budgetIntent") in ("no_limit", "flexible"):
            intent["budgetMax"] = None
            intent["budgetRange"]["max"] = None
        intent["priorityAspects"] = [a for a in intent["priorityAspects"] if a != "value"]
    elif budget_sensitive:
        if intent.get("budgetMax") is not None and intent.get("budgetIntent") == "unknown":
            intent["budgetIntent"] = "strict_limit"
        if intent.get("budgetIntent") in ("strict_limit", "value_first"):
            intent["budgetFlexibility"] = "low"
            intent["priceSensitivity"] = "high"
    if intent.get("budgetIntent") == "target_around":
        intent["priceSensitivity"] = "medium"
        intent["budgetFlexibility"] = "medium"
    if intent.get("budgetIntent") == "value_first":
        _append_unique(intent["priorityAspects"], "value")
    if intent.get("budgetIntent") == "range":
        if intent["budgetRange"].get("min") is None:
            intent["budgetRange"]["min"] = intent.get("budgetMin")
        if intent["budgetRange"].get("max") is None:
            intent["budgetRange"]["max"] = intent.get("budgetMax")

    dominant_taste_phrases = ["好吃就行", "只关心味道", "只要好吃", "只看味道", "味道第一", "味道最重要"]
    high_taste_phrases = ["味道要好", "菜不能难吃", "菜不难吃", "口味稳定", "好吃稳定", "特别好吃", "好吃一点", "想吃好一点", "不能难吃", "不能翻车"]
    if _contains_any(raw, dominant_taste_phrases):
        intent["tastePriorityLevel"] = "dominant"
    elif _contains_any(raw, high_taste_phrases):
        intent["tastePriorityLevel"] = "high"
    elif "taste" in intent["priorityAspects"] and intent.get("tastePriorityLevel") == "unknown":
        intent["tastePriorityLevel"] = "medium"

    if intent.get("tastePriorityLevel") in ("dominant", "high"):
        for aspect in ["taste", "ingredient", "consistency"]:
            _append_unique(intent["priorityAspects"], aspect)
    elif intent.get("tastePriorityLevel") == "medium":
        _append_unique(intent["priorityAspects"], "taste")

    wait_tolerance = intent.get("waitToleranceMinutes")
    patient_wait = (
        isinstance(wait_tolerance, (int, float))
        and wait_tolerance > 20
        and _contains_any(raw, ["可以等", "可以多等", "多等", "愿意等", "能等", "等位可以等", "能接受", "可以接受", "接受排队"])
        and not _contains_any(raw, ["不想等", "别等", "不排队", "不想排队", "别排队"])
    )
    if patient_wait:
        intent["avoidRisks"] = [r for r in intent["avoidRisks"] if r != "long_queue"]
    has_wait_constraint = "long_queue" in intent["avoidRisks"] or (
        isinstance(wait_tolerance, (int, float)) and wait_tolerance <= 20
    ) or _contains_any(raw, ["不排队", "不想等", "别等太久", "不想排队等太久", "不想排队"])
    if has_wait_constraint and not patient_wait:
        _append_unique(intent["avoidRisks"], "long_queue")
        if wait_tolerance is None or wait_tolerance > 20:
            intent["waitToleranceMinutes"] = 15
        intent["needsPlanB"] = True

    if intent.get("decisionBurden") == "low_friction":
        if intent.get("moodContext") in (None, "normal", "unknown"):
            intent["moodContext"] = "low_energy" if _contains_any(raw, ["累了", "很累", "心情不好"]) else "comfort"
        _append_unique(intent["priorityAspects"], "consistency")
        _append_unique(intent["avoidRisks"], "inconsistent")
        if intent.get("riskTolerance") not in ("very_low",):
            intent["riskTolerance"] = "low"
        intent["needsPlanB"] = True

    timing_hint = infer_timing_intent_from_text(raw_user_input)
    timing = intent.get("diningTimingIntent", "unknown")
    flexibility = intent.get("timeFlexibility", "unknown")
    mitigation = intent.get("queueMitigationAccepted", None)
    if timing not in VALID_DINING_TIMING_INTENTS:
        timing = "unknown"
    if flexibility not in VALID_TIME_FLEXIBILITY:
        flexibility = "unknown"
    if timing == "unknown" and timing_hint["diningTimingIntent"] != "unknown":
        timing = timing_hint["diningTimingIntent"]
    if flexibility == "unknown" and timing_hint["timeFlexibility"] != "unknown":
        flexibility = timing_hint["timeFlexibility"]
    if mitigation is None and timing_hint["queueMitigationAccepted"] is not None:
        mitigation = timing_hint["queueMitigationAccepted"]

    if timing in {"planned", "flexible"}:
        flexibility = "high"
        if mitigation is None:
            mitigation = True
    elif timing == "later_today":
        flexibility = "medium" if flexibility == "unknown" else flexibility
    elif timing == "eat_now":
        if mitigation is not True:
            flexibility = "low"
            mitigation = False

    if "long_queue" in intent["avoidRisks"] and flexibility == "unknown":
        flexibility = "low"
    if "long_queue" in intent["avoidRisks"] and mitigation is not True:
        if intent.get("waitToleranceMinutes") is None or intent.get("waitToleranceMinutes", 999) > 20:
            intent["waitToleranceMinutes"] = 15
        intent["needsPlanB"] = True
    intent["diningTimingIntent"] = timing
    intent["timeFlexibility"] = flexibility
    intent["queueMitigationAccepted"] = mitigation

    transport_pref = intent.get("transportPreference")
    if not isinstance(transport_pref, dict):
        transport_pref = {}
    if any(transport_pref.get(key) for key in ("transportConvenient", "nearSubway", "parkingFriendly", "mallPreferred", "onTheWay")):
        intent.setdefault("semanticWarnings", [])
        _append_unique(intent["semanticWarnings"], "当前 demo 数据对交通便利支持有限，系统仅作为弱偏好处理。")

    # Stable de-duplication after all consistency rules.
    for key in ["priorityAspects", "avoidRisks", "dietConstraints", "toleratedWeaknesses", "conflictPoints", "cuisinePreference"]:
        intent[key] = list(dict.fromkeys(intent.get(key, [])))
    return intent


def validate_meal_intent(intent: dict, raw_user_input: str | None = None) -> dict:
    """
    校验 meal_intent 字段的合法性，裁剪不合法值。

    这是防止 LLM 幻觉和非法输入的最后一道防线。

    核心变更：
    - budgetMax / waitToleranceMinutes / distanceToleranceMinutes 允许 None
    - None 表示用户未提及该要素，不应作为硬约束
    - 新增 explicitConstraints / softPreferences / unspecifiedAspects 字段
    """
    validated = dict(intent)

    # scene 校验
    if validated.get("scene") not in VALID_SCENES:
        validated["scene"] = "casual"

    # photoNeed 校验
    if validated.get("photoNeed") not in VALID_PHOTO_NEEDS:
        validated["photoNeed"] = "none"

    # riskTolerance 校验
    if validated.get("riskTolerance") not in VALID_RISK_TOLERANCES:
        validated["riskTolerance"] = "medium"

    # 数值字段安全范围：允许 None（表示用户未提及）
    # budgetMax: None = 未提预算，int = 明确预算
    _budget = validated.get("budgetMax")
    if _budget is not None:
        if not isinstance(_budget, (int, float)) or not (10 <= _budget <= 5000):
            validated["budgetMax"] = None  # 不合法值视为未提及
    for numeric_key in ("budgetMin", "budgetTarget"):
        value = validated.get(numeric_key)
        if value is not None:
            if not isinstance(value, (int, float)) or not (10 <= value <= 5000):
                validated[numeric_key] = None
    budget_range = validated.get("budgetRange")
    if not isinstance(budget_range, dict):
        budget_range = {"min": validated.get("budgetMin"), "max": validated.get("budgetMax")}
    for key in ("min", "max"):
        value = budget_range.get(key)
        if value is not None and (not isinstance(value, (int, float)) or not (10 <= value <= 5000)):
            value = None
        budget_range[key] = value
    if budget_range.get("min") is not None and budget_range.get("max") is not None and budget_range["min"] > budget_range["max"]:
        budget_range["min"], budget_range["max"] = budget_range["max"], budget_range["min"]
    validated["budgetRange"] = budget_range
    # partySize 不允许 None，默认 2
    if not isinstance(validated.get("partySize"), (int, float)) or not (1 <= validated["partySize"] <= 50):
        validated["partySize"] = 2
    # waitToleranceMinutes: None = 未提等位，int = 明确容忍
    _wait = validated.get("waitToleranceMinutes")
    if _wait is not None:
        if not isinstance(_wait, (int, float)) or not (0 <= _wait <= 300):
            validated["waitToleranceMinutes"] = None
    # distanceToleranceMinutes: None = 未提距离，int = 明确容忍
    _dist = validated.get("distanceToleranceMinutes")
    if _dist is not None:
        if not isinstance(_dist, (int, float)) or not (0 <= _dist <= 300):
            validated["distanceToleranceMinutes"] = None

    # 列表字段校验：只保留合法枚举值
    validated["priorityAspects"] = [a for a in validated.get("priorityAspects", []) if a in VALID_PRIORITY_ASPECTS]
    validated["avoidRisks"] = [r for r in validated.get("avoidRisks", []) if r in VALID_AVOID_RISKS]
    validated["dietConstraints"] = [d for d in validated.get("dietConstraints", []) if d in VALID_DIET_CONSTRAINTS]
    validated["toleratedWeaknesses"] = [t for t in validated.get("toleratedWeaknesses", []) if t in VALID_TOLERATED_WEAKNESSES]

    # 预算语义字段：区分“未提预算”和“预算不限/价格不敏感”。
    if validated.get("budgetFlexibility") not in VALID_BUDGET_FLEXIBILITY:
        validated["budgetFlexibility"] = "unknown"
    if validated.get("priceSensitivity") not in VALID_PRICE_SENSITIVITY:
        validated["priceSensitivity"] = "medium"
    if validated.get("budgetIntent") not in VALID_BUDGET_INTENTS:
        validated["budgetIntent"] = "unknown"
    if validated.get("tastePriorityLevel") not in VALID_TASTE_PRIORITY_LEVELS:
        validated["tastePriorityLevel"] = "unknown"
    if validated.get("moodContext") not in VALID_MOOD_CONTEXTS:
        validated["moodContext"] = "normal"
    if validated.get("decisionBurden") not in VALID_DECISION_BURDENS:
        validated["decisionBurden"] = "normal"
    if validated.get("diningTimingIntent") not in VALID_DINING_TIMING_INTENTS:
        validated["diningTimingIntent"] = "unknown"
    if validated.get("timeFlexibility") not in VALID_TIME_FLEXIBILITY:
        validated["timeFlexibility"] = "unknown"
    if validated.get("queueMitigationAccepted") not in (True, False, None):
        validated["queueMitigationAccepted"] = None

    if validated.get("budgetMax") is not None and validated.get("budgetIntent") in {"unknown", "strict_limit", "value_first"}:
        if validated.get("budgetIntent") == "unknown":
            validated["budgetIntent"] = "strict_limit"
        if validated.get("budgetFlexibility") == "unknown":
            validated["budgetFlexibility"] = "low"
        if validated.get("priceSensitivity") == "medium":
            validated["priceSensitivity"] = "high"
    elif validated.get("budgetIntent") in ("no_limit", "flexible"):
        validated["budgetMax"] = None
        validated["budgetRange"]["max"] = None
        validated["budgetFlexibility"] = "high"
        validated["priceSensitivity"] = "low"
    elif validated.get("budgetIntent") == "value_first":
        validated["budgetFlexibility"] = "low"
        validated["priceSensitivity"] = "high"
    elif validated.get("budgetIntent") in ("lower_bound", "premium_preferred"):
        validated["budgetMax"] = None
        validated["budgetRange"]["max"] = None
        if validated.get("budgetFlexibility") == "unknown":
            validated["budgetFlexibility"] = "medium"
        if validated.get("priceSensitivity") == "high":
            validated["priceSensitivity"] = "medium"
    elif validated.get("budgetIntent") == "target_around":
        validated["priceSensitivity"] = "medium"
        validated["budgetFlexibility"] = "medium"
    elif validated.get("budgetIntent") == "range":
        if validated["budgetRange"].get("min") is not None:
            validated["budgetMin"] = validated["budgetRange"]["min"]
        if validated["budgetRange"].get("max") is not None:
            validated["budgetMax"] = validated["budgetRange"]["max"]
    if (
        validated.get("budgetIntent") in ("no_limit", "flexible")
        or validated.get("priceSensitivity") == "low"
    ) and validated.get("budgetIntent") != "value_first":
        validated["priorityAspects"] = [p for p in validated["priorityAspects"] if p != "value"]

    if validated.get("tastePriorityLevel") in ("dominant", "high"):
        for aspect in ["taste", "ingredient", "consistency"]:
            _append_unique(validated["priorityAspects"], aspect)
    # If the user explicitly says an aspect can be sacrificed, do not keep it as a priority
    # just because the same word appeared in the sentence.
    tolerated_to_priority = {
        "environment": "environment",
        "service": "service",
        "photo": "photo",
        "price": "value",
    }
    for weakness, priority in tolerated_to_priority.items():
        if weakness in validated.get("toleratedWeaknesses", []) and priority in validated.get("priorityAspects", []):
            validated["priorityAspects"] = [p for p in validated["priorityAspects"] if p != priority]

    # 确保必要字段存在
    validated.setdefault("cuisinePreference", [])
    validated["cuisinePreference"] = _normalize_cuisine_preferences(validated.get("cuisinePreference") or [])
    validated.setdefault("conflictPoints", [])
    validated.setdefault("needsPlanB", True)
    validated.setdefault("needsDishAdvice", True)
    validated.setdefault("needsPackageAdvice", False)
    validated.setdefault("wantsLocal", False)
    validated.setdefault("locationPreference", None)
    if not isinstance(validated.get("groupPreferences"), list):
        validated["groupPreferences"] = []
    if not isinstance(validated.get("commonConstraints"), dict):
        validated["commonConstraints"] = {}
    if not isinstance(validated.get("transportPreference"), dict):
        validated["transportPreference"] = {
            "transportConvenient": False,
            "nearSubway": False,
            "parkingFriendly": False,
            "mallPreferred": False,
            "onTheWay": False,
        }
    validated.setdefault("distanceConcerned", False)
    validated = normalize_semantic_consistency(validated, raw_user_input)

    # ---- 新增关注状态字段 ----
    # 根据用户输入/标签自动推断哪些要素是明确约束、软偏好、未提及
    validated.setdefault("explicitConstraints", [])
    validated.setdefault("softPreferences", [])
    validated.setdefault("unspecifiedAspects", [])
    validated["explicitConstraints"] = _infer_explicit_constraints(validated)
    validated["softPreferences"] = _infer_soft_preferences(validated)
    validated["unspecifiedAspects"] = _infer_unspecified_aspects(validated)
    validated.setdefault("semanticWarnings", [])
    validated["semanticWarnings"] = _infer_semantic_warnings(validated, raw_user_input)
    validated["clarificationHint"] = _infer_clarification_hint(validated)
    validated["sceneLabel"] = _scene_label(validated)
    validated["priceAttitudeLabel"] = _price_attitude_label(validated)
    validated["mealIntentDisplay"] = build_meal_intent_display(validated)
    validated["mealIntentSummary"] = validated["mealIntentDisplay"]["summary"]

    return validated


def _infer_explicit_constraints(intent: dict) -> list[str]:
    """
    推断用户明确提出的硬约束。
    
    只有用户明确提到或标签明确选择的要素，才计入硬约束。
    """
    constraints = []
    # 预算：只有严格上限/性价比优先才是硬约束；价格不敏感不是预算硬约束。
    price_insensitive = (
        intent.get("budgetIntent") in ("no_limit", "flexible")
        or intent.get("priceSensitivity") == "low"
        or intent.get("budgetFlexibility") == "high"
    )
    if not price_insensitive and (
        intent.get("budgetMax") is not None
        or intent.get("budgetIntent") in ("strict_limit", "range")
    ):
        constraints.append("budget")
    elif not price_insensitive and (
        intent.get("budgetIntent") == "value_first"
        or intent.get("priceSensitivity") == "high"
    ):
        constraints.append("price_sensitive")
    # 等位：明确提到不想排队/赶时间
    if intent.get("waitToleranceMinutes") is not None:
        constraints.append("wait")
    # 距离：明确提到附近/近一点
    if intent.get("distanceToleranceMinutes") is not None:
        constraints.append("distance")
    # 距离偏好：明确关心距离
    if intent.get("distanceConcerned") is True:
        if "distance" not in constraints:
            constraints.append("distance")
    # 饮食约束：明确选择了饮食限制
    if intent.get("dietConstraints"):
        constraints.append("diet")
    # 菜系：用户明确指定菜系时是候选可行性约束，不只是加分项
    if intent.get("cuisinePreference"):
        constraints.append("cuisine")
    # 排队风险规避：明确提到不想排队
    if "long_queue" in intent.get("avoidRisks", []):
        constraints.append("no_queue")
    # 网红溢价规避
    if "influencer_hype" in intent.get("avoidRisks", []):
        constraints.append("no_influencer")
    # 预制菜规避
    if "prepared_food" in intent.get("avoidRisks", []):
        constraints.append("no_prepared_food")
    return constraints


def _infer_soft_preferences(intent: dict) -> list[str]:
    """
    推断用户提出的软偏好（不是硬约束但希望满足）。
    """
    preferences = []
    for aspect in intent.get("priorityAspects", []):
        preferences.append(aspect)
    # 拍照需求
    if intent.get("photoNeed") in ("important", "must"):
        preferences.append("photo")
    # 本地偏好
    if intent.get("wantsLocal"):
        preferences.append("local")
    # 菜系偏好
    if intent.get("cuisinePreference"):
        preferences.append("cuisine")
    return list(dict.fromkeys(preferences))


def _infer_unspecified_aspects(intent: dict) -> list[str]:
    """
    推断用户未提及的要素。
    
    这些要素不应作为硬约束，只作为轻量参考。
    """
    unspecified = []
    explicit = set(intent.get("explicitConstraints", []))
    # 预算未提及：价格不敏感是明确语义，不应标为未提。
    price_insensitive = (
        intent.get("budgetIntent") in ("no_limit", "flexible")
        or intent.get("priceSensitivity") == "low"
        or intent.get("budgetFlexibility") == "high"
    )
    if not {"budget", "price_sensitive", "value_preference"} & explicit and not price_insensitive:
        unspecified.append("budget")
    # 等位未提及
    if "wait" not in explicit and "no_queue" not in explicit:
        unspecified.append("wait")
    # 距离未提及
    if "distance" not in explicit:
        unspecified.append("distance")
    return unspecified


def _infer_semantic_warnings(intent: dict, raw_user_input: str | None = None) -> list[str]:
    raw = (raw_user_input or "").lower()
    warnings: list[str] = []
    if intent.get("budgetIntent") in {"strict_limit", "range"} and _contains_any(raw, ["贵点也行", "贵点没关系", "预算不是问题", "价格无所谓"]):
        warnings.append("预算表达存在上限和弹性并存，系统优先按明确数字约束处理。")
    if "long_queue" in intent.get("avoidRisks", []) and intent.get("queueMitigationAccepted") is True:
        warnings.append("用户既不想等待又接受提前安排，系统会把等待作为可管理成本处理。")
    if intent.get("scene") == "casual" and "environment" in intent.get("priorityAspects", []) and _contains_any(raw, ["必须", "特别好"]):
        warnings.append("需求看似随意但存在较强环境要求，系统会优先保留明确约束。")
    return list(dict.fromkeys(warnings + list(intent.get("semanticWarnings") or [])))


def _infer_clarification_hint(intent: dict) -> str:
    warnings = intent.get("semanticWarnings") or []
    if not warnings:
        return ""
    if any("菜系不是硬性要求" in warning for warning in warnings):
        if (
            intent.get("budgetIntent") == "value_first"
            or intent.get("priceSensitivity") == "high"
            or "value" in intent.get("priorityAspects", [])
        ):
            return "湘菜不是硬性要求，系统本次主要按价格友好和性价比拍板。"
        return "菜系不是硬性要求，系统会把它作为可选偏好，而不是候选池硬约束。"
    return "当前需求里有轻微冲突，系统已按更明确的约束优先处理。"


def _scene_label(intent: dict) -> str:
    scene = intent.get("scene", "casual")
    if scene == "solo":
        return "一人食"
    if scene == "casual":
        return "日常吃饭"
    return SCENE_LABELS.get(scene, "日常吃饭")


def _price_attitude_label(intent: dict) -> str:
    budget_intent = intent.get("budgetIntent", "unknown")
    if budget_intent == "strict_limit":
        return "明确预算上限"
    if budget_intent in {"lower_bound", "premium_preferred"}:
        return "不追求低价"
    if budget_intent == "target_around":
        return "目标价位附近"
    if budget_intent == "range":
        return "预算区间"
    if budget_intent in {"no_limit", "flexible"}:
        return "价格不敏感"
    if budget_intent == "value_first":
        return "性价比优先"
    return "未明确价格态度"


def _parse_from_natural_language(user_input: str) -> dict:
    """
    从自然语言中解析饭局画像（纯规则方法）。

    Args:
        user_input: 用户自然语言输入（可以为空字符串）

    Returns:
        饭局画像字典
    """
    input_lower = user_input.lower()

    # ---- 1. 场景识别 ----
    scene = "casual"
    if user_input.strip():
        max_hits = 0
        for s, keywords in SCENE_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in input_lower)
            if hits > max_hits:
                max_hits = hits
                scene = s

    # ---- 2. 预算抽取 ----
    budget_semantics = parse_budget_semantics(user_input)
    budget_max = budget_semantics["budgetMax"]
    budget_min = budget_semantics["budgetMin"]
    budget_target = budget_semantics["budgetTarget"]
    budget_range = budget_semantics["budgetRange"]
    budget_intent = budget_semantics["budgetIntent"]
    budget_flexibility = budget_semantics["budgetFlexibility"]
    price_sensitivity = budget_semantics["priceSensitivity"]
    semantic_warnings = budget_semantics.get("semanticWarnings", [])

    # ---- 3. 人数推断 ----
    # 总人数优先：先提取“三个人吃/四人聚餐”这类全局人数，再解析“一个人想出片”子群体。
    party_size = _extract_total_party_size(user_input) or 2
    group_preferences = _parse_group_preferences(user_input, party_size)
    if party_size == 2:
        if scene == "solo":
            party_size = 1
        elif scene == "family":
            party_size = 4
        elif scene == "friends":
            party_size = 3

    # ---- 4. 优先维度 ----
    priority_aspects: list[str] = []
    for aspect, keywords in PRIORITY_KEYWORDS.items():
        if any(kw in input_lower for kw in keywords):
            priority_aspects.append(aspect)
    taste_priority_level = "unknown"
    dominant_taste_phrases = [
        "好吃就行", "只要好吃", "只关心味道", "我只关心味道", "只看味道",
        "别的无所谓好吃就行", "其他无所谓好吃就行", "味道第一",
        "味道最重要", "口味最重要",
    ]
    high_taste_phrases = ["味道要好", "好吃一点", "口味要好", "菜要好吃", "想吃好吃的", "想吃好一点", "特别好吃", "好吃稳定就行", "好吃稳定"]
    medium_taste_phrases = ["不能难吃", "味道别太差", "菜不能难吃", "味道不能太差", "不能翻车", "不翻车"]
    if _contains_any(input_lower, dominant_taste_phrases):
        taste_priority_level = "dominant"
        for aspect in ["taste", "ingredient", "consistency"]:
            _append_unique(priority_aspects, aspect)
    elif _contains_any(input_lower, high_taste_phrases):
        taste_priority_level = "high"
        for aspect in ["taste", "ingredient", "consistency"]:
            _append_unique(priority_aspects, aspect)
    elif _contains_any(input_lower, medium_taste_phrases):
        taste_priority_level = "medium"
        _append_unique(priority_aspects, "taste")

    for group in group_preferences:
        prefs = group.get("preferences") or {}
        subgroup_aspects = prefs.get("priorityAspects") or []
        for aspect in subgroup_aspects:
            _append_unique(priority_aspects, aspect)
        if prefs.get("photoNeed") in ("important", "must"):
            _append_unique(priority_aspects, "photo")
        if "taste" in subgroup_aspects and taste_priority_level == "unknown":
            taste_priority_level = "high"

    # 场景默认优先（仅当自然语言没有明确优先维度时）
    if not priority_aspects and user_input.strip():
        priority_aspects.extend(SCENE_DEFAULTS.get(scene, ["taste"]))

    # 去重但保持顺序
    seen = set()
    deduped = []
    for a in priority_aspects:
        if a not in seen:
            seen.add(a)
            deduped.append(a)
    priority_aspects = deduped

    # ---- 5. 规避风险 ----
    avoid_risks: list[str] = []
    for risk, keywords in AVOID_RISK_KEYWORDS.items():
        if any(kw in input_lower for kw in keywords):
            avoid_risks.append(risk)

    # ---- 6. 容忍短板 ----
    tolerated_weaknesses: list[str] = []
    for weakness, keywords in TOLERATED_KEYWORDS.items():
        if any(kw in input_lower for kw in keywords):
            tolerated_weaknesses.append(weakness)
    if taste_priority_level == "dominant" and (
        "好吃就行" in input_lower
        or "只要好吃" in input_lower
        or "别的无所谓" in input_lower
        or "其他无所谓" in input_lower
    ):
        for weakness in ["environment", "service", "photo"]:
            _append_unique(tolerated_weaknesses, weakness)
        if price_sensitivity == "low":
            _append_unique(tolerated_weaknesses, "price")

    # ---- 7. 等位容忍 ----
    # 核心变更：用户未提等位时 waitToleranceMinutes = None（而非默认30）
    wait_tolerance_minutes = _extract_wait_tolerance_minutes(user_input)
    no_queue_phrases = ["不排队", "不用排队", "不要排队", "不想排队", "别排队", "不等位", "别等位"]
    low_wait_phrases = ["不想等太久", "等太久不行", "别等太久", "少等"]
    relaxed_wait_phrases = ["可以等一会儿", "能等一会儿", "愿意等一会儿"]
    if _contains_any(input_lower, no_queue_phrases):
        wait_tolerance_minutes = 10
        _append_unique(avoid_risks, "long_queue")
    elif _contains_any(input_lower, low_wait_phrases):
        wait_tolerance_minutes = 20
        _append_unique(avoid_risks, "long_queue")
    if "不想" in input_lower and ("排队" in input_lower or "等" in input_lower):
        wait_tolerance_minutes = 15
    if "别等位" in input_lower or "别排队" in input_lower:
        wait_tolerance_minutes = 15
    if _contains_any(input_lower, relaxed_wait_phrases):
        wait_tolerance_minutes = 30
    patient_wait_match = re.search(r"(?:等位)?(?:可以|能|愿意)\s*等\s*(\d+)\s*分钟|等位可以等\s*(\d+)\s*分钟", input_lower)
    if patient_wait_match:
        wait_tolerance_minutes = int(next(g for g in patient_wait_match.groups() if g))
        avoid_risks = [r for r in avoid_risks if r != "long_queue"]
    if wait_tolerance_minutes is None and ("可以等" in input_lower or "排队也行" in input_lower):
        wait_tolerance_minutes = 60
    # "值得等" explicitly means patient/high wait tolerance
    if re.search(r"值得(?:等|排队|等位)", input_lower):
        wait_tolerance_minutes = 60
        avoid_risks = [r for r in avoid_risks if r != "long_queue"]
    if "快一点" in input_lower or "快点" in input_lower or "赶时间" in input_lower:
        wait_tolerance_minutes = 10

    # ---- 7.5. 决策负担 ----
    decision_burden = "normal"
    mood_context = "normal"
    low_friction_phrases = [
        "心情不好", "今天很累", "很累", "累了", "不想纠结", "别纠结",
        "别折腾", "不想折腾", "别让我踩雷", "帮我定", "帮我直接定", "帮我拍板",
        "你帮我拍板", "不想翻评论", "不想翻评论了", "省心一点", "稳妥一点", "不想做选择",
    ]
    exploratory_phrases = ["想尝鲜", "想探索", "想找特别的", "想试试新店", "新鲜感"]
    risk_tolerance_hint = None
    if _contains_any(input_lower, low_friction_phrases):
        decision_burden = "low_friction"
        mood_context = "low_energy" if _contains_any(input_lower, ["心情不好", "今天很累", "很累", "累了"]) else "comfort"
        _append_unique(priority_aspects, "consistency")
        _append_unique(avoid_risks, "inconsistent")
        needs_plan_b_hint = True
        if wait_tolerance_minutes is not None:
            wait_tolerance_minutes = min(wait_tolerance_minutes, 15)
        risk_tolerance_hint = "low"
    elif _contains_any(input_lower, exploratory_phrases):
        decision_burden = "exploratory"
        mood_context = "unknown"
        _append_unique(priority_aspects, "novelty")

    # ---- 8. 距离容忍 ----
    # 核心变更：用户未提距离时 distanceToleranceMinutes = None（而非默认25）
    distance_tolerance_minutes = None
    distance_concerned = False
    location_preference = None
    transport_preference = {
        "transportConvenient": False,
        "nearSubway": False,
        "parkingFriendly": False,
        "mallPreferred": False,
        "onTheWay": False,
    }
    walking_distance = _parse_walking_distance_minutes(user_input)
    if walking_distance is not None:
        distance_tolerance_minutes = walking_distance
        distance_concerned = True
        location_preference = "walking"
    if any(kw in input_lower for kw in NEARBY_KEYWORDS):
        if distance_tolerance_minutes is None:
            distance_tolerance_minutes = 15
        distance_concerned = True
        location_preference = location_preference or "nearby"
    if any(kw in input_lower for kw in MALL_KEYWORDS):
        location_preference = "mall"
        transport_preference["mallPreferred"] = True
    if any(kw in input_lower for kw in SUBWAY_KEYWORDS):
        location_preference = "subway_nearby"
        transport_preference["nearSubway"] = True
        transport_preference["transportConvenient"] = True
        semantic_warnings.append("当前 demo 数据对交通便利支持有限，系统仅作为弱偏好处理。")
    if any(kw in input_lower for kw in ["地铁方便", "交通方便", "好打车", "停车方便", "不想绕路", "下班路上顺路"]):
        if "地铁" in input_lower:
            transport_preference["nearSubway"] = True
            location_preference = location_preference or "subway_nearby"
        if "停车" in input_lower:
            transport_preference["parkingFriendly"] = True
            location_preference = location_preference or "parking_friendly"
        if "商场" in input_lower:
            transport_preference["mallPreferred"] = True
            location_preference = location_preference or "mall"
        if "顺路" in input_lower or "绕路" in input_lower or "下班路上" in input_lower:
            transport_preference["onTheWay"] = True
            location_preference = location_preference or "on_the_way"
        transport_preference["transportConvenient"] = True
        semantic_warnings.append("当前 demo 数据对交通便利支持有限，系统仅作为弱偏好处理。")
    if any(kw in input_lower for kw in SCHOOL_KEYWORDS):
        location_preference = "school_nearby"
        distance_concerned = True
    if any(kw in input_lower for kw in OFFICE_KEYWORDS):
        location_preference = "office_nearby"
        distance_concerned = True
    if any(kw in input_lower for kw in DATE_AREA_KEYWORDS):
        location_preference = "date_area"
    if any(kw in input_lower for kw in ["远一点也行", "不怕远", "距离无所谓", "可以远"]):
        distance_tolerance_minutes = 45
        distance_concerned = False
        location_preference = "no_preference"
    # "值得等" means patient waiting, not distance tolerance.
    # Only match distance keywords if NOT followed by 等/排队/等位.
    worth_distance_hit = any(kw in input_lower for kw in WORTH_DISTANCE_KEYWORDS)
    if worth_distance_hit and not re.search(r"值得(?:等|排队|等位)", input_lower):
        distance_tolerance_minutes = 40
        distance_concerned = False
        _append_unique(priority_aspects, "taste")
        if taste_priority_level == "unknown":
            taste_priority_level = "high"

    # ---- 9. 拍照需求 ----
    timing_fields = infer_timing_intent_from_text(user_input)
    dining_timing_intent = timing_fields["diningTimingIntent"]
    time_flexibility = timing_fields["timeFlexibility"]
    queue_mitigation_accepted = timing_fields["queueMitigationAccepted"]

    photo_need = "none"
    photo_negative = _contains_any(input_lower, ["不考虑拍照", "拍照不重要", "不在乎拍照", "出片不重要"])
    if not photo_negative and ("拍照" in input_lower or "出片" in input_lower or "打卡" in input_lower):
        photo_need = "important"
        _append_unique(priority_aspects, "photo")
    if not photo_negative and any((group.get("preferences") or {}).get("photoNeed") in ("important", "must") for group in group_preferences):
        photo_need = "important"
        _append_unique(priority_aspects, "photo")
    if photo_need == "none" and scene == "date":
        photo_need = "nice_to_have"

    # ---- 10. 风险容忍 ----
    risk_tolerance = "medium"
    if scene in ("date", "business"):
        risk_tolerance = "low"
    if len(avoid_risks) >= 3:
        risk_tolerance = "very_low"
    if "不在乎" in input_lower or "无所谓" in input_lower:
        risk_tolerance = "high"
    if "不能翻车" in input_lower or "不翻车" in input_lower:
        risk_tolerance = "very_low"
    if any(kw in input_lower for kw in ["别踩雷", "不踩雷", "不能踩雷", "别踩坑", "不踩坑", "不能踩坑"]):
        if risk_tolerance not in ("very_low",):
            risk_tolerance = "low"
    if risk_tolerance_hint == "low" and risk_tolerance not in ("very_low",):
        risk_tolerance = "low"

    # ---- 11. 饮食约束 ----
    diet_constraints: list[str] = []
    for constraint, keywords in DIET_CONSTRAINT_KEYWORDS.items():
        if constraint == "no_spicy":
            if _is_hard_no_spicy_text(input_lower):
                diet_constraints.append(constraint)
            continue
        if any(kw in input_lower for kw in keywords):
            diet_constraints.append(constraint)
    spicy_tolerance = "unknown"
    if _is_mild_spicy_preference(input_lower):
        spicy_tolerance = "mild"
        semantic_warnings.append("你表达的是降低辣度偏好，不是完全不能吃辣。")
    if _has_spicy_conflict(input_lower):
        spicy_tolerance = "mild"
        semantic_warnings.append("你同时表达了不想吃辣和重辣偏好，系统会优先避免过辣，同时保留口味/菜系偏好。")
    for group in group_preferences:
        constraints = group.get("constraints") or {}
        for constraint in constraints.get("dietConstraints") or []:
            _append_unique(diet_constraints, constraint)

    # ---- 12. 菜系偏好 ----
    cuisine_preference: list[str] = []
    cuisine_optional: list[str] = []
    compact_input = re.sub(r"\s+", "", user_input)
    for kw, cuisine in CUISINE_MAP.items():
        if kw in input_lower:
            if _is_optional_cuisine_context(compact_input, kw):
                _append_unique(cuisine_optional, cuisine)
                semantic_warnings.append("菜系不是硬性要求，系统不会把它作为候选池硬约束。")
                continue
            if _is_excluded_cuisine_context(compact_input, kw):
                semantic_warnings.append(f"用户排除了{kw}，不会把它当成目标菜系。")
                continue
            cuisine_preference.append(cuisine)

    # ---- 13. 本地人/小馆偏好 ----
    wants_local = any(kw in input_lower for kw in LOCAL_KEYWORDS)

    # ---- 14. 冲突点检测 ----
    conflict_points: list[str] = []
    for keywords_a, keywords_b, desc in CONFLICT_PATTERNS:
        has_a = any(kw in input_lower for kw in keywords_a)
        has_b = any(kw in input_lower for kw in keywords_b)
        if has_a and has_b:
            conflict_points.append(desc)

    # 拍照 + 口味底线冲突
    if photo_need in ("important", "must") and any(
        kw in input_lower for kw in ["不能难吃", "不能太差", "不能差", "不能踩雷", "别踩雷", "不能翻车", "菜不能差", "踩雷"]
    ):
        conflict_points.append("想拍照出片，但口味有底线，需要同时满足")

    # 多人不同需求
    if party_size >= 3:
        if "不吃辣" in input_lower and "拍照" in input_lower:
            conflict_points.append("多人不同需求：有人不吃辣，有人想拍照")

    # ---- 15. needs_plan_b ----
    needs_plan_b = False
    if risk_tolerance in ("very_low", "low") and scene in ("date", "business", "celebration"):
        needs_plan_b = True
    if 'needs_plan_b_hint' in locals() and needs_plan_b_hint:
        needs_plan_b = True
    if "不能翻车" in input_lower or "不翻车" in input_lower:
        needs_plan_b = True

    needs_dish_advice = True
    common_constraints = {}
    if wait_tolerance_minutes is not None:
        common_constraints["waitToleranceMinutes"] = wait_tolerance_minutes

    return {
        "scene": scene,
        "budgetMax": budget_max,
        "budgetMin": budget_min,
        "budgetTarget": budget_target,
        "budgetRange": budget_range,
        "budgetFlexibility": budget_flexibility,
        "priceSensitivity": price_sensitivity,
        "budgetIntent": budget_intent,
        "partySize": party_size,
        "groupPreferences": group_preferences,
        "commonConstraints": common_constraints,
        "cuisinePreference": cuisine_preference,
        "cuisineOptional": cuisine_optional,
        "dietConstraints": diet_constraints,
        "spicyTolerance": spicy_tolerance,
        "priorityAspects": priority_aspects,
        "tastePriorityLevel": taste_priority_level,
        "moodContext": mood_context,
        "decisionBurden": decision_burden,
        "toleratedWeaknesses": tolerated_weaknesses,
        "avoidRisks": avoid_risks,
        "waitToleranceMinutes": wait_tolerance_minutes,
        "diningTimingIntent": dining_timing_intent,
        "timeFlexibility": time_flexibility,
        "queueMitigationAccepted": queue_mitigation_accepted,
        "distanceToleranceMinutes": distance_tolerance_minutes,
        "distanceConcerned": distance_concerned,
        "locationPreference": location_preference,
        "transportPreference": transport_preference,
        "photoNeed": photo_need,
        "riskTolerance": risk_tolerance,
        "needsDishAdvice": needs_dish_advice,
        "needsPlanB": needs_plan_b,
        "needsPackageAdvice": False,
        "wantsLocal": wants_local,
        "conflictPoints": conflict_points,
        "semanticWarnings": semantic_warnings,
    }


def parse_meal_intent(
    user_input: str,
    selected_tags: Optional[List[Union[str, dict]]] = None,
) -> dict:
    """
    解析用户输入和标签，生成饭局画像。

    新解析逻辑：
    1. 先用规则从自然语言中提取结构化约束
    2. 用 tag_registry 将 selectedTags 标准化
    3. 将标签结果覆盖/补充到自然语言解析结果
    4. 标签中的明确约束优先级高于规则猜测
    5. 最终校验
    6. 推断 decisionStyle（辅助信息，可被请求体显式值覆盖）

    Args:
        user_input: 用户自然语言输入（可以为空）
        selected_tags: 用户选择的标签列表（旧格式纯字符串 或 新格式对象）

    Returns:
        饭局画像字典（含 inferredDecisionStyle 字段）
    """
    if selected_tags is None:
        selected_tags = []

    # ---- Step 1: 从自然语言中解析 ----
    intent = _parse_from_natural_language(user_input)

    # ---- Step 2: 标准化标签 ----
    normalized_tags = normalize_selected_tags(selected_tags)

    # ---- Step 3: 标签覆盖/补充到意图 ----
    if normalized_tags:
        intent = apply_tags_to_meal_intent(intent, normalized_tags)

    # ---- Step 4: 如果两者都为空，设置默认 ----
    if not user_input.strip() and not normalized_tags:
        intent["scene"] = "casual"
        intent["priorityAspects"] = ["taste"]

    # ---- Step 5: 如果没有优先维度，从场景推断默认 ----
    if not intent.get("priorityAspects"):
        intent["priorityAspects"] = SCENE_DEFAULTS.get(intent.get("scene", "casual"), ["taste"])

    # ---- Step 6: 推断 decisionStyle ----
    from .decision_style import infer_decision_style_from_input, infer_decision_style_from_tags
    inferred_style = infer_decision_style_from_tags(normalized_tags)
    if inferred_style is None:
        inferred_style = infer_decision_style_from_input(user_input)
    intent["inferredDecisionStyle"] = inferred_style  # None 表示无明确风格表达

    # ---- Step 7: 最终校验 ----
    validated = validate_meal_intent(intent, user_input)
    try:
        from .constraint_engine import build_constraint_profile
        validated["constraintProfile"] = build_constraint_profile(validated)
    except Exception:
        validated.setdefault("constraintProfile", {"hardConstraints": [], "strongPreferences": [], "softPreferences": []})
    return validated


# ============================================================
# 标签映射（保留导出，供其他模块兼容使用）
# ============================================================

# 场景中文标签
SCENE_LABELS: dict[str, str] = {
    "date": "约会",
    "family": "家庭聚餐",
    "friends": "朋友聚会",
    "business": "商务宴请",
    "solo": "一人食",
    "celebration": "庆祝",
    "casual": "日常吃饭",
    "late_night": "深夜",
}

# 优先维度中文标签
ASPECT_LABELS: dict[str, str] = {
    "taste": "口味",
    "environment": "环境",
    "service": "服务",
    "value": "性价比",
    "photo": "拍照出片",
    "ingredient": "食材",
    "consistency": "稳定性",
    "novelty": "新奇度",
}

# 饮食约束中文标签
DIET_LABELS: dict[str, str] = {
    "no_spicy": "不吃辣",
    "light": "清淡",
    "halal": "清真",
    "vegetarian": "素食",
    "allergy_seafood": "海鲜过敏",
    "no_raw": "不吃生食",
}


def build_meal_intent_display(meal_intent: dict) -> dict:
    """Build a user-facing summary for mealIntent without changing old fields."""
    scene = meal_intent.get("scene", "casual")
    scene_label = SCENE_LABELS.get(scene, "日常吃饭")
    if scene == "solo":
        scene_label = "一人食"

    budget_intent = meal_intent.get("budgetIntent", "unknown")
    price_sensitivity = meal_intent.get("priceSensitivity", "medium")
    budget_max = meal_intent.get("budgetMax")
    budget_min = meal_intent.get("budgetMin")
    budget_target = meal_intent.get("budgetTarget")
    budget_range = meal_intent.get("budgetRange") or {}
    if budget_intent in ("lower_bound", "premium_preferred") and budget_min is not None:
        budget_label = f"人均 {int(budget_min)} 元以上也可以"
    elif budget_intent == "target_around" and budget_target is not None:
        budget_label = f"人均约 {int(budget_target)} 元"
    elif budget_intent == "range" and budget_range.get("min") is not None and budget_range.get("max") is not None:
        budget_label = f"人均 {int(budget_range['min'])}-{int(budget_range['max'])} 元"
    elif budget_intent in ("no_limit", "flexible") or price_sensitivity == "low":
        budget_label = "预算弹性高 / 价格不敏感"
    elif budget_max is not None:
        budget_label = f"人均 {int(budget_max)} 元以内"
    elif budget_intent == "value_first" or price_sensitivity == "high":
        budget_label = "偏重性价比"
    else:
        budget_label = "未明确预算"

    taste_level = meal_intent.get("tastePriorityLevel", "unknown")
    if taste_level == "dominant":
        taste_label = "味道绝对优先"
    elif taste_level == "high":
        taste_label = "味道优先"
    elif taste_level == "medium" or "taste" in meal_intent.get("priorityAspects", []):
        taste_label = "味道有要求"
    else:
        taste_label = "味道不是唯一重点"

    photo_need = meal_intent.get("photoNeed", "none")
    if photo_need == "must":
        photo_label = "必须拍照出片"
    elif photo_need == "important" or "photo" in meal_intent.get("priorityAspects", []):
        photo_label = "拍照出片重要"
    elif photo_need == "nice_to_have":
        photo_label = "拍照是加分项"
    else:
        photo_label = "未强调拍照"

    wait_tolerance = meal_intent.get("waitToleranceMinutes")
    if "long_queue" in meal_intent.get("avoidRisks", []) and wait_tolerance is not None and wait_tolerance <= 15:
        wait_label = "不想等太久"
    elif wait_tolerance is not None:
        wait_label = f"最多愿意等约 {int(wait_tolerance)} 分钟"
    else:
        wait_label = "未明确等待容忍"

    parts = [f"这次更像是一顿{scene_label}"]
    if taste_level in ("dominant", "high"):
        parts.append("味道优先")
    elif "taste" in meal_intent.get("priorityAspects", []):
        parts.append("味道有要求")
    if photo_need in ("important", "must") or "photo" in meal_intent.get("priorityAspects", []):
        parts.append("拍照出片是重要偏好")
    if budget_intent in ("no_limit", "flexible") or price_sensitivity == "low":
        parts.append("价格不是主要限制")
    elif budget_label not in ("未明确预算", ""):
        parts.append(budget_label)
    if "long_queue" in meal_intent.get("avoidRisks", []):
        parts.append("等待时间是硬约束")
    decision_burden = meal_intent.get("decisionBurden", "normal")
    if decision_burden == "low_friction":
        mood_label = "想省心、少踩雷"
        parts.append("更需要省心少踩雷")
    elif decision_burden == "exploratory":
        mood_label = "想探索新鲜选择"
    else:
        mood_label = "普通决策负担"

    timing = meal_intent.get("diningTimingIntent", "unknown")
    timing_label = {
        "eat_now": "现在就吃",
        "later_today": "今晚/稍后",
        "planned": "提前规划",
        "flexible": "先看看/可收藏",
        "unknown": "未明确时间",
    }.get(timing, "未明确时间")
    if timing == "eat_now":
        parts.append("现在吃，所以等待成本更高")
    elif timing in {"planned", "flexible"}:
        parts.append("可以通过提前取号、预约或错峰降低等待成本")
    elif timing == "later_today":
        parts.append("稍后用餐，可以先确认取号或预约")

    return {
        "sceneLabel": scene_label,
        "budgetLabel": budget_label,
        "tasteLabel": taste_label,
        "photoLabel": photo_label,
        "waitLabel": wait_label,
        "moodLabel": mood_label,
        "timingLabel": timing_label,
        "summary": "：".join([parts[0], "，".join(parts[1:])]) + "。" if len(parts) > 1 else parts[0] + "。",
    }
