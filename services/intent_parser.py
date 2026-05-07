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
}

# 饮食约束关键词映射
DIET_CONSTRAINT_KEYWORDS: dict[str, list[str]] = {
    "no_spicy": ["不吃辣", "不要辣", "怕辣", "不能吃辣", "别太辣", "不要辣的", "忌辣", "不能辣"],
    "light": ["清淡", "养生", "健康", "低油", "不油腻"],
    "halal": ["清真"],
    "vegetarian": ["素食", "素菜", "吃素"],
    "allergy_seafood": ["海鲜过敏", "不吃海鲜"],
    "no_raw": ["不吃生", "怕生食"],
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
}

# 本地人/常客关键词
LOCAL_KEYWORDS: list[str] = ["本地人", "常去", "小馆", "老店", "老字号", "巷子", "宝藏", "本地", "地道的"]

# 值得跑远关键词
WORTH_DISTANCE_KEYWORDS: list[str] = ["值得", "值得跑", "值得去", "值得远"]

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
    "solo": ["taste", "value"],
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
VALID_DIET_CONSTRAINTS = {"no_spicy", "light", "halal", "vegetarian", "allergy_seafood", "no_raw"}
VALID_TOLERATED_WEAKNESSES = {"environment", "service", "distance", "wait", "price", "consistency"}


def validate_meal_intent(intent: dict) -> dict:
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

    # 确保必要字段存在
    validated.setdefault("cuisinePreference", [])
    validated.setdefault("conflictPoints", [])
    validated.setdefault("needsPlanB", True)
    validated.setdefault("needsDishAdvice", True)
    validated.setdefault("needsPackageAdvice", False)
    validated.setdefault("wantsLocal", False)
    validated.setdefault("locationPreference", None)
    validated.setdefault("distanceConcerned", False)

    # ---- 新增关注状态字段 ----
    # 根据用户输入/标签自动推断哪些要素是明确约束、软偏好、未提及
    validated.setdefault("explicitConstraints", [])
    validated.setdefault("softPreferences", [])
    validated.setdefault("unspecifiedAspects", [])
    validated["explicitConstraints"] = _infer_explicit_constraints(validated)
    validated["softPreferences"] = _infer_soft_preferences(validated)
    validated["unspecifiedAspects"] = _infer_unspecified_aspects(validated)

    return validated


def _infer_explicit_constraints(intent: dict) -> list[str]:
    """
    推断用户明确提出的硬约束。
    
    只有用户明确提到或标签明确选择的要素，才计入硬约束。
    """
    constraints = []
    # 预算：明确提到预算值
    if intent.get("budgetMax") is not None:
        constraints.append("budget")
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
    # 预算未提及
    if "budget" not in explicit:
        unspecified.append("budget")
    # 等位未提及
    if "wait" not in explicit and "no_queue" not in explicit:
        unspecified.append("wait")
    # 距离未提及
    if "distance" not in explicit:
        unspecified.append("distance")
    return unspecified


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
    # 核心变更：用户未提预算时 budgetMax = None（而非默认200）
    budget_max = None
    budget_match = re.search(r"预算\s*(\d+)|(\d+)\s*元|人均\s*(\d+)|(\d+)\s*左右|(\d+)\s*以内", user_input)
    if budget_match:
        for i in range(1, 7):
            val = budget_match.group(i)
            if val:
                budget_max = int(val)
                break

    # ---- 3. 人数推断 ----
    party_size = 2
    chinese_num_map = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5,
                       "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    num_match = re.search(r"(\d+)\s*个人|(\d+)\s*人", input_lower)
    if num_match:
        for i in range(1, 3):
            val = num_match.group(i)
            if val:
                party_size = int(val)
                break
    else:
        cn_match = re.search(r"([一两二三四五六七八九十])\s*个?人", user_input)
        if cn_match:
            cn_char = cn_match.group(1)
            party_size = chinese_num_map.get(cn_char, 2)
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

    # ---- 7. 等位容忍 ----
    # 核心变更：用户未提等位时 waitToleranceMinutes = None（而非默认30）
    wait_tolerance_minutes = None
    if "不想" in input_lower and ("排队" in input_lower or "等" in input_lower):
        wait_tolerance_minutes = 15
    if "别等位" in input_lower or "别排队" in input_lower:
        wait_tolerance_minutes = 15
    if "可以等" in input_lower or "排队也行" in input_lower:
        wait_tolerance_minutes = 60
    if "快一点" in input_lower or "快点" in input_lower or "赶时间" in input_lower:
        wait_tolerance_minutes = 10

    # ---- 8. 距离容忍 ----
    # 核心变更：用户未提距离时 distanceToleranceMinutes = None（而非默认25）
    distance_tolerance_minutes = None
    distance_concerned = False
    location_preference = None
    if any(kw in input_lower for kw in NEARBY_KEYWORDS):
        distance_tolerance_minutes = 15
        distance_concerned = True
        location_preference = "nearby"
    if any(kw in input_lower for kw in MALL_KEYWORDS):
        location_preference = "mall"
        distance_concerned = True
        if distance_tolerance_minutes is None:
            distance_tolerance_minutes = 20
    if any(kw in input_lower for kw in SUBWAY_KEYWORDS):
        location_preference = "subway_nearby"
        distance_concerned = True
        if distance_tolerance_minutes is None:
            distance_tolerance_minutes = 20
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
    if any(kw in input_lower for kw in WORTH_DISTANCE_KEYWORDS):
        distance_tolerance_minutes = 40
        distance_concerned = False

    # ---- 9. 拍照需求 ----
    photo_need = "none"
    if "拍照" in input_lower or "出片" in input_lower or "打卡" in input_lower:
        photo_need = "important"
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

    # ---- 11. 饮食约束 ----
    diet_constraints: list[str] = []
    for constraint, keywords in DIET_CONSTRAINT_KEYWORDS.items():
        if any(kw in input_lower for kw in keywords):
            diet_constraints.append(constraint)

    # ---- 12. 菜系偏好 ----
    cuisine_preference: list[str] = []
    for kw, cuisine in CUISINE_MAP.items():
        if kw in input_lower:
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
    if "不能翻车" in input_lower or "不翻车" in input_lower:
        needs_plan_b = True

    needs_dish_advice = True

    return {
        "scene": scene,
        "budgetMax": budget_max,
        "partySize": party_size,
        "cuisinePreference": cuisine_preference,
        "dietConstraints": diet_constraints,
        "priorityAspects": priority_aspects,
        "toleratedWeaknesses": tolerated_weaknesses,
        "avoidRisks": avoid_risks,
        "waitToleranceMinutes": wait_tolerance_minutes,
        "distanceToleranceMinutes": distance_tolerance_minutes,
        "distanceConcerned": distance_concerned,
        "locationPreference": location_preference,
        "photoNeed": photo_need,
        "riskTolerance": risk_tolerance,
        "needsDishAdvice": needs_dish_advice,
        "needsPlanB": needs_plan_b,
        "needsPackageAdvice": False,
        "wantsLocal": wants_local,
        "conflictPoints": conflict_points,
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
    return validate_meal_intent(intent)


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
    "casual": "随便吃吃",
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
