# -*- coding: utf-8 -*-
"""
统一标签注册表 —— tag_registry.py

核心原则：
1. 标签不是故事按钮，而是结构化约束输入
2. 标签参与硬约束、动态权重、解释生成，而非直接对应固定推荐结果
3. 每个标签映射到 mealIntent 的结构化字段
4. 标签不是筛选终点，而是权重和约束输入

设计：
- TAG_GROUPS 定义所有标准标签组
- TAG_REGISTRY 建立标签 value → 映射规则的索引
- normalize_selected_tags() 统一旧格式（纯字符串）和新格式（{group, value, label}）
- apply_tags_to_meal_intent() 将标准化标签应用到 mealIntent
"""
from __future__ import annotations

from typing import Any, Optional, Union


# ============================================================
# 标签组定义
# ============================================================

TAG_GROUPS: list[dict] = [
    {
        "group": "scene",
        "title": "场景目的",
        "tags": [
            {"value": "solo",       "label": "一个人吃"},
            {"value": "friends",    "label": "朋友聚餐"},
            {"value": "date",       "label": "约会"},
            {"value": "family",     "label": "家庭聚餐"},
            {"value": "business",   "label": "商务请客"},
            {"value": "celebration","label": "生日纪念"},
            {"value": "novelty",    "label": "探店尝鲜"},
            {"value": "casual",     "label": "快速解决一餐"},
        ],
    },
    {
        "group": "cuisine",
        "title": "菜系",
        "tags": [
            {"value": "中餐-川菜",  "label": "川菜"},
            {"value": "中餐-湘菜",  "label": "湘菜"},
            {"value": "火锅",       "label": "火锅"},
            {"value": "烧烤",       "label": "烤肉"},
            {"value": "日料",       "label": "日料"},
            {"value": "韩餐",       "label": "韩餐"},
            {"value": "西餐",       "label": "西餐"},
            {"value": "中餐-江浙菜","label": "江浙菜"},
            {"value": "中餐-粤菜",  "label": "粤菜"},
            {"value": "小吃快餐",   "label": "小吃快餐"},
            {"value": "甜品咖啡",   "label": "甜品咖啡"},
            {"value": "素食轻食",   "label": "素食轻食"},
            {"value": "any",        "label": "不限菜系"},
        ],
    },
    {
        "group": "taste",
        "title": "味道",
        "tags": [
            {"value": "taste_first",      "label": "味道优先"},
            {"value": "fresh_ingredient",  "label": "食材新鲜"},
            {"value": "consistency",       "label": "菜品稳定"},
            {"value": "signature_strong",  "label": "招牌菜强"},
            {"value": "local_frequent",    "label": "本地人常去"},
            {"value": "no_prepared_food",  "label": "不要预制菜感"},
            {"value": "taste_baseline",    "label": "不能难吃"},
        ],
    },
    {
        "group": "environment",
        "title": "环境",
        "tags": [
            {"value": "env_comfortable",  "label": "环境舒服"},
            {"value": "quiet_chat",       "label": "安静好聊天"},
            {"value": "photo_friendly",   "label": "适合拍照"},
            {"value": "atmosphere",       "label": "氛围感强"},
            {"value": "elderly_friendly", "label": "适合带长辈"},
            {"value": "kid_friendly",     "label": "适合带小孩"},
            {"value": "need_private_room","label": "需要包间"},
            {"value": "no_noisy",         "label": "不要太吵"},
        ],
    },
    {
        "group": "service",
        "title": "服务",
        "tags": [
            {"value": "service_good",         "label": "服务好"},
            {"value": "fast_serving",         "label": "上菜快"},
            {"value": "tolerate_service",     "label": "不介意服务一般"},
            {"value": "no_bad_service",       "label": "不接受服务差"},
        ],
    },
    {
        "group": "price",
        "title": "价格",
        "tags": [
            {"value": "value_for_money",  "label": "性价比高"},
            {"value": "budget_50",        "label": "人均50以内"},
            {"value": "budget_100",       "label": "人均100以内"},
            {"value": "budget_150",       "label": "人均150以内"},
            {"value": "budget_200",       "label": "人均200以内"},
            {"value": "can_price_high",   "label": "可以贵一点"},
            {"value": "not_too_expensive","label": "不要太贵"},
        ],
    },
    {
        "group": "convenience",
        "title": "距离与等待",
        "tags": [
            {"value": "nearby",           "label": "附近优先"},
            {"value": "can_far",          "label": "可以远一点"},
            {"value": "no_queue",         "label": "不想排队"},
            {"value": "wait_30",          "label": "可以等30分钟"},
            {"value": "wait_60",          "label": "可以等60分钟"},
            {"value": "in_hurry",         "label": "赶时间"},
            {"value": "online_queue",     "label": "需要线上拿号"},
        ],
    },
    {
        "group": "risk",
        "title": "风险规避",
        "tags": [
            {"value": "no_influencer",     "label": "不要网红溢价"},
            {"value": "no_photo_trap",     "label": "不要照骗"},
            {"value": "no_fake_reviews",   "label": "不要刷评感"},
            {"value": "no_fail",           "label": "不要踩雷"},
            {"value": "no_hygiene_risk",   "label": "不要卫生风险"},
            {"value": "no_long_queue",     "label": "不要排队太久"},
            {"value": "no_declining",      "label": "不要近期口碑下滑"},
        ],
    },
    {
        "group": "diet",
        "title": "饮食限制",
        "tags": [
            {"value": "no_spicy",        "label": "不吃辣"},
            {"value": "light",           "label": "清淡一点"},
            {"value": "vegetarian",      "label": "素食"},
            {"value": "no_raw",          "label": "不吃生食"},
            {"value": "allergy_seafood", "label": "海鲜过敏"},
            {"value": "no_alcohol",      "label": "不喝酒"},
        ],
    },
    {
        "group": "feature",
        "title": "额外需求",
        "tags": [
            {"value": "need_dish_advice",      "label": "想知道点什么"},
            {"value": "need_plan_b",           "label": "需要Plan B"},
            {"value": "follow_trend",          "label": "关注近期口碑"},
            {"value": "see_ranking_reason",    "label": "想看排序原因"},
            {"value": "see_dish_trap",         "label": "想看点菜避坑"},
            {"value": "see_package_value",     "label": "想看套餐是否划算"},
        ],
    },
    {
        "group": "style",
        "title": "决策风格",
        "tags": [
            {"value": "style_safe",             "label": "稳妥少踩雷"},
            {"value": "style_taste_first",      "label": "味道优先"},
            {"value": "style_photo_first",      "label": "出片优先"},
            {"value": "style_budget_first",     "label": "性价比优先"},
            {"value": "style_time_saving",      "label": "省时间"},
            {"value": "style_group_compromise", "label": "多人折中"},
        ],
    },
]


# ============================================================
# 标签映射规则
# ============================================================

# 每个 tag value 映射到 mealIntent 的修改规则
# type:
#   "set"      — 直接设置字段值
#   "append"   — 追加到列表字段
#   "override" — 覆盖字段值（标签优先级高于 NLU 猜测）
#   "flag"     — 设置布尔标记
TAG_MAPPING: dict[str, list[dict]] = {
    # ---- scene 组 ----
    "solo":       [{"type": "override", "field": "scene", "value": "solo"}],
    "friends":    [{"type": "override", "field": "scene", "value": "friends"}],
    "date":       [{"type": "override", "field": "scene", "value": "date"}],
    "family":     [{"type": "override", "field": "scene", "value": "family"}],
    "business":   [{"type": "override", "field": "scene", "value": "business"}],
    "celebration":[{"type": "override", "field": "scene", "value": "celebration"}],
    "novelty":    [
        {"type": "override", "field": "scene", "value": "casual"},
        {"type": "append", "field": "priorityAspects", "value": "novelty"},
    ],
    "casual":     [{"type": "override", "field": "scene", "value": "casual"}],

    # ---- cuisine 组 ----
    "中餐-川菜":   [{"type": "append", "field": "cuisinePreference", "value": "中餐-川菜"}],
    "中餐-湘菜":   [{"type": "append", "field": "cuisinePreference", "value": "中餐-湘菜"}],
    "火锅":       [{"type": "append", "field": "cuisinePreference", "value": "火锅"}],
    "烧烤":       [{"type": "append", "field": "cuisinePreference", "value": "烧烤"}],
    "日料":       [{"type": "append", "field": "cuisinePreference", "value": "日料"}],
    "韩餐":       [{"type": "append", "field": "cuisinePreference", "value": "韩餐"}],
    "西餐":       [{"type": "append", "field": "cuisinePreference", "value": "西餐"}],
    "中餐-江浙菜":[{"type": "append", "field": "cuisinePreference", "value": "中餐-江浙菜"}],
    "中餐-粤菜":  [{"type": "append", "field": "cuisinePreference", "value": "中餐-粤菜"}],
    "小吃快餐":    [{"type": "append", "field": "cuisinePreference", "value": "小吃快餐"}],
    "甜品咖啡":    [{"type": "append", "field": "cuisinePreference", "value": "甜品咖啡"}],
    "素食轻食":    [{"type": "append", "field": "cuisinePreference", "value": "素食轻食"}],
    "any":        [],  # 不限菜系，不设置约束

    # ---- taste 组 ----
    "taste_first":     [{"type": "append", "field": "priorityAspects", "value": "taste"}],
    "fresh_ingredient":[{"type": "append", "field": "priorityAspects", "value": "ingredient"}],
    "consistency":     [{"type": "append", "field": "priorityAspects", "value": "consistency"}],
    "signature_strong":[{"type": "append", "field": "priorityAspects", "value": "taste"}],
    "local_frequent":  [
        {"type": "flag", "field": "wantsLocal", "value": True},
        {"type": "append", "field": "priorityAspects", "value": "consistency"},
    ],
    "no_prepared_food":[
        {"type": "append", "field": "avoidRisks", "value": "prepared_food"},
        {"type": "append", "field": "priorityAspects", "value": "ingredient"},
    ],
    "taste_baseline":  [{"type": "append", "field": "priorityAspects", "value": "taste"}],

    # ---- environment 组 ----
    "env_comfortable":  [{"type": "append", "field": "priorityAspects", "value": "environment"}],
    "quiet_chat":       [
        {"type": "append", "field": "priorityAspects", "value": "environment"},
        {"type": "append", "field": "avoidRisks", "value": "long_queue"},  # 安静暗示不排长队
    ],
    "photo_friendly":   [
        {"type": "override", "field": "photoNeed", "value": "important"},
        {"type": "append", "field": "priorityAspects", "value": "photo"},
    ],
    "atmosphere":       [{"type": "append", "field": "priorityAspects", "value": "environment"}],
    "elderly_friendly": [
        {"type": "override", "field": "scene", "value": "family"},
        {"type": "append", "field": "toleratedWeaknesses", "value": "wait"},
    ],
    "kid_friendly":     [
        {"type": "override", "field": "scene", "value": "family"},
        {"type": "append", "field": "priorityAspects", "value": "environment"},
    ],
    "need_private_room":[
        {"type": "append", "field": "priorityAspects", "value": "environment"},
        {"type": "append", "field": "priorityAspects", "value": "service"},
    ],
    "no_noisy":         [{"type": "append", "field": "priorityAspects", "value": "environment"}],

    # ---- service 组 ----
    "service_good":        [{"type": "append", "field": "priorityAspects", "value": "service"}],
    "fast_serving":        [
        {"type": "append", "field": "priorityAspects", "value": "service"},
        {"type": "override", "field": "waitToleranceMinutes", "value": 15},
    ],
    "tolerate_service":    [{"type": "append", "field": "toleratedWeaknesses", "value": "service"}],
    "no_bad_service":      [{"type": "append", "field": "priorityAspects", "value": "service"}],

    # ---- price 组 ----
    "value_for_money":   [{"type": "append", "field": "priorityAspects", "value": "value"}],
    "budget_50":         [{"type": "override", "field": "budgetMax", "value": 50}],
    "budget_100":        [{"type": "override", "field": "budgetMax", "value": 100}],
    "budget_150":        [{"type": "override", "field": "budgetMax", "value": 150}],
    "budget_200":        [{"type": "override", "field": "budgetMax", "value": 200}],
    "can_price_high":    [
        {"type": "override", "field": "budgetMax", "value": 500},
        {"type": "append", "field": "toleratedWeaknesses", "value": "price"},
    ],
    "not_too_expensive": [{"type": "append", "field": "priorityAspects", "value": "value"}],

    # ---- convenience 组 ----
    "nearby":       [
        {"type": "override", "field": "distanceToleranceMinutes", "value": 15},
        {"type": "override", "field": "distanceConcerned", "value": True},
        {"type": "override", "field": "locationPreference", "value": "nearby"},
    ],
    "can_far":      [
        {"type": "override", "field": "distanceToleranceMinutes", "value": 45},
        {"type": "override", "field": "distanceConcerned", "value": False},
        {"type": "append", "field": "toleratedWeaknesses", "value": "distance"},
    ],
    "no_queue":     [
        {"type": "override", "field": "waitToleranceMinutes", "value": 15},
        {"type": "append", "field": "avoidRisks", "value": "long_queue"},
    ],
    "wait_30":      [{"type": "override", "field": "waitToleranceMinutes", "value": 30}],
    "wait_60":      [
        {"type": "override", "field": "waitToleranceMinutes", "value": 60},
        {"type": "append", "field": "toleratedWeaknesses", "value": "wait"},
    ],
    "in_hurry":     [
        {"type": "override", "field": "waitToleranceMinutes", "value": 10},
        {"type": "override", "field": "distanceToleranceMinutes", "value": 15},
        {"type": "override", "field": "distanceConcerned", "value": True},
        {"type": "append", "field": "avoidRisks", "value": "long_queue"},
    ],
    "online_queue": [],  # 仅标记，暂不影响 mealIntent

    # ---- risk 组 ----
    "no_influencer":   [{"type": "append", "field": "avoidRisks", "value": "influencer_hype"}],
    "no_photo_trap":   [
        {"type": "append", "field": "avoidRisks", "value": "influencer_hype"},
        {"type": "append", "field": "avoidRisks", "value": "fake_reviews"},
    ],
    "no_fake_reviews":[{"type": "append", "field": "avoidRisks", "value": "fake_reviews"}],
    "no_fail":         [
        {"type": "append", "field": "avoidRisks", "value": "inconsistent"},
        {"type": "append", "field": "avoidRisks", "value": "price_trap"},
        {"type": "override", "field": "riskTolerance", "value": "very_low"},
    ],
    "no_hygiene_risk": [{"type": "append", "field": "avoidRisks", "value": "hygiene"}],
    "no_long_queue":   [
        {"type": "append", "field": "avoidRisks", "value": "long_queue"},
        {"type": "override", "field": "waitToleranceMinutes", "value": 15},
    ],
    "no_declining":    [
        {"type": "append", "field": "avoidRisks", "value": "inconsistent"},
        {"type": "append", "field": "priorityAspects", "value": "consistency"},
    ],

    # ---- diet 组 ----
    "no_spicy":        [{"type": "append", "field": "dietConstraints", "value": "no_spicy"}],
    "light":           [{"type": "append", "field": "dietConstraints", "value": "light"}],
    "vegetarian":      [{"type": "append", "field": "dietConstraints", "value": "vegetarian"}],
    "no_raw":          [{"type": "append", "field": "dietConstraints", "value": "no_raw"}],
    "allergy_seafood":[{"type": "append", "field": "dietConstraints", "value": "allergy_seafood"}],
    "no_alcohol":      [],  # 暂不映射到 mealIntent 标准字段，记录在 conflictPoints

    # ---- feature 组 ----
    "need_dish_advice":     [{"type": "flag", "field": "needsDishAdvice", "value": True}],
    "need_plan_b":          [{"type": "flag", "field": "needsPlanB", "value": True}],
    "follow_trend":         [{"type": "append", "field": "priorityAspects", "value": "consistency"}],
    "see_ranking_reason":   [],  # 前端控制字段
    "see_dish_trap":        [{"type": "flag", "field": "needsDishAdvice", "value": True}],
    "see_package_value":    [
        {"type": "flag", "field": "needsDishAdvice", "value": True},
        {"type": "flag", "field": "needsPackageAdvice", "value": True},
    ],

    # ---- style 组 ----
    # 风格标签不直接修改 mealIntent，由 decision_style.py 的推断逻辑处理
    "style_safe":             [],
    "style_taste_first":      [],
    "style_photo_first":      [],
    "style_budget_first":     [],
    "style_time_saving":      [],
    "style_group_compromise": [],
}


# ============================================================
# 旧格式标签兼容映射（纯字符串标签 → tag value）
# ============================================================

LEGACY_TAG_MAP: dict[str, str] = {
    # 旧场景标签
    "约会推荐": "date",
    "家庭聚餐": "family",
    "朋友聚会": "friends",
    "商务宴请": "business",
    "一人食":   "solo",
    # 旧偏好标签
    "口味优先": "taste_first",
    "环境优先": "env_comfortable",
    "环境舒服": "env_comfortable",
    "服务优先": "service_good",
    "性价比":   "value_for_money",
    "拍照出片": "photo_friendly",
    # 旧规避标签
    "规避排队":   "no_queue",
    "规避预制菜": "no_prepared_food",
    "规避刷评":   "no_fake_reviews",
    "不想排队":   "no_queue",
    "不能难吃":   "taste_baseline",
    "需要Plan B":"need_plan_b",
}


# ============================================================
# 辅助函数
# ============================================================

def _build_registry() -> dict[str, dict]:
    """构建 tag value → {group, label, mapping} 的索引"""
    registry = {}
    for group_def in TAG_GROUPS:
        group_name = group_def["group"]
        for tag in group_def["tags"]:
            value = tag["value"]
            label = tag["label"]
            registry[value] = {
                "group": group_name,
                "label": label,
                "mapping": TAG_MAPPING.get(value, []),
            }
    # 旧格式标签也加入索引
    for legacy, modern in LEGACY_TAG_MAP.items():
        if modern in registry and legacy not in registry:
            registry[legacy] = registry[modern]
    return registry


TAG_REGISTRY: dict[str, dict] = _build_registry()


def normalize_selected_tags(
    selected_tags: list[Union[str, dict]],
) -> list[dict]:
    """
    将 selectedTags 统一 normalize 成内部 Tag 对象列表。

    支持两种输入格式：
    1. 旧格式（纯字符串）：
       ["约会", "不想排队", "味道优先"]

    2. 新格式（结构化对象）：
       [{"group": "scene", "value": "date", "label": "约会"},
        {"group": "taste", "value": "taste_first", "label": "味道优先"}]

    返回统一格式：
    [{"group": "scene", "value": "date", "label": "约会"}, ...]

    Args:
        selected_tags: 原始标签列表

    Returns:
        标准化后的标签对象列表
    """
    normalized = []

    for tag in selected_tags:
        if isinstance(tag, dict):
            # 新格式：直接使用
            value = tag.get("value", "")
            if value in TAG_REGISTRY:
                info = TAG_REGISTRY[value]
                normalized.append({
                    "group": tag.get("group", info["group"]),
                    "value": value,
                    "label": tag.get("label", info["label"]),
                })
            else:
                # 未知标签，原样保留
                normalized.append({
                    "group": tag.get("group", "unknown"),
                    "value": value,
                    "label": tag.get("label", value),
                })
        elif isinstance(tag, str):
            # 旧格式：查映射表
            tag_str = tag.strip()
            # 优先检查旧标签映射：如果有旧→新映射，先转换
            if tag_str in LEGACY_TAG_MAP:
                modern = LEGACY_TAG_MAP[tag_str]
                info = TAG_REGISTRY.get(modern, {})
                normalized.append({
                    "group": info.get("group", "unknown"),
                    "value": modern,
                    "label": info.get("label", tag_str),
                })
            elif tag_str in TAG_REGISTRY:
                info = TAG_REGISTRY[tag_str]
                normalized.append({
                    "group": info["group"],
                    "value": tag_str,
                    "label": info["label"],
                })
            else:
                # 完全未知标签，尝试作为 value 保留
                normalized.append({
                    "group": "unknown",
                    "value": tag_str,
                    "label": tag_str,
                })

    return normalized


def apply_tags_to_meal_intent(
    meal_intent: dict,
    normalized_tags: list[dict],
) -> dict:
    """
    将标准化标签应用到 mealIntent。

    核心原则：
    - 标签中的明确约束优先级高于 LLM 猜测
    - override 类型：标签值直接覆盖（不论 NLU 猜了什么）
    - append 类型：追加到列表（去重）
    - flag 类型：设置布尔标记

    Args:
        meal_intent: 已有的饭局画像（可能来自 NLU 解析）
        normalized_tags: 标准化标签列表

    Returns:
        应用标签后的 mealIntent
    """
    intent = dict(meal_intent)

    for tag_obj in normalized_tags:
        value = tag_obj.get("value", "")
        info = TAG_REGISTRY.get(value)
        if not info:
            continue

        mapping_rules = info.get("mapping", [])
        for rule in mapping_rules:
            rule_type = rule["type"]
            field = rule["field"]
            rule_value = rule["value"]

            if rule_type == "override":
                # 标签优先级最高，直接覆盖
                intent[field] = rule_value

            elif rule_type == "append":
                # 追加到列表，去重
                current = intent.get(field, [])
                if not isinstance(current, list):
                    current = []
                if rule_value not in current:
                    current.append(rule_value)
                intent[field] = current

            elif rule_type == "set":
                # 直接设置
                intent[field] = rule_value

            elif rule_type == "flag":
                # 布尔标记
                intent[field] = rule_value

    # ---- 冲突点检测 ----
    _detect_tag_conflicts(intent, normalized_tags)

    return intent


def _detect_tag_conflicts(intent: dict, normalized_tags: list[dict]) -> None:
    """
    检测标签组合中的冲突点，追加到 conflictPoints。

    冲突规则：
    1. 想吃川菜但有人不吃辣
    2. 想吃日料但海鲜过敏
    3. 不吃辣 + 不吃生 + 素食等组合限制太多
    """
    conflicts = list(intent.get("conflictPoints", []))
    tag_values = {t.get("value", "") for t in normalized_tags}

    cuisine_prefs = intent.get("cuisinePreference", [])
    diet_constraints = intent.get("dietConstraints", [])

    # 川菜 + 不吃辣
    if "中餐-川菜" in cuisine_prefs and "no_spicy" in diet_constraints:
        conflicts.append("想吃川菜但有人不吃辣，建议选不辣的菜品或换菜系")

    # 湘菜 + 不吃辣
    if "中餐-湘菜" in cuisine_prefs and "no_spicy" in diet_constraints:
        conflicts.append("想吃湘菜但有人不吃辣，湘菜大部分偏辣")

    # 日料 + 海鲜过敏
    if "日料" in cuisine_prefs and "allergy_seafood" in diet_constraints:
        conflicts.append("想吃日料但有人海鲜过敏，日料海鲜较多请特别注意")

    # 日料 + 不吃生食
    if "日料" in cuisine_prefs and "no_raw" in diet_constraints:
        conflicts.append("想吃日料但不吃生食，建议避开刺身类")

    # 多重饮食约束
    if len(diet_constraints) >= 3:
        labels = []
        for c in diet_constraints:
            info = TAG_REGISTRY.get(c)
            labels.append(info["label"] if info else c)
        conflicts.append(f"多重饮食约束（{'、'.join(labels)}），选择范围可能受限")

    # 去重
    seen = set()
    unique = []
    for c in conflicts:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    intent["conflictPoints"] = unique


def get_nocode_tag_config() -> dict:
    """
    生成 NoCode 前端需要的标签配置 JSON。

    Returns:
        标签配置字典，可直接序列化为 JSON 给前端
    """
    return {
        "tagGroups": TAG_GROUPS,
    }


def get_all_tag_values() -> set[str]:
    """返回所有合法的标签 value 集合"""
    return set(TAG_REGISTRY.keys())


def is_valid_tag(value: str) -> bool:
    """检查标签 value 是否合法"""
    return value in TAG_REGISTRY
