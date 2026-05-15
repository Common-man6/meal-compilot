# -*- coding: utf-8 -*-
"""
点菜建议模块 —— dish_advisor.py

根据饭局画像和餐厅数据，生成推荐菜品、慎点菜品、预算组合和套餐推荐。
所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。

P1-1 改造：融合饭局画像
- 推荐菜品按 dietConstraints 过滤 + 按 priorityAspects 排序
- 慎点菜品结合 dietConstraints 和用户画像动态扩展
- 预算组合按场景+优先维度智能选菜
- 套餐推荐结合场景偏好
- 新增 dietWarnings（饮食约束风险提醒）
- 新增 orderingStrategy（点菜策略建议）
"""
from __future__ import annotations

from typing import Dict, Any, Optional, List


# ============================================================
# 饮食约束与菜品标签映射
# ============================================================

# 菜品关键词到饮食约束冲突的映射
DISH_DIET_CONFLICT_KEYWORDS: dict[str, list[str]] = {
    "no_spicy": ["辣", "麻辣", "酸辣", "香辣", "红油", "椒麻", "干锅", "水煮", "火爆"],
    "allergy_seafood": ["海鲜", "虾", "蟹", "贝", "鱼", "三文鱼", "扇贝", "鲍鱼", "海参", "龙虾"],
    "vegetarian": ["肉", "鸡", "鸭", "鱼", "牛", "羊", "猪", "排骨", "肥肠", "腰花"],
    "halal": ["猪", "排骨", "肥肠", "红烧肉", "东坡肉", "扣肉"],
    "halal_preferred": ["猪", "排骨", "肥肠", "红烧肉", "东坡肉", "扣肉"],
    "no_beef_lamb": ["牛", "羊", "牛肉", "羊肉", "牛排", "肥牛"],
    "no_beef": ["牛", "牛肉", "牛排", "肥牛"],
    "no_lamb": ["羊", "羊肉"],
    "no_pork": ["猪", "猪肉", "排骨", "肥肠", "红烧肉", "东坡肉", "扣肉", "五花肉"],
    "no_seafood": ["海鲜", "虾", "蟹", "贝", "鱼", "三文鱼", "鳗鱼", "生蚝"],
    "no_raw": ["生", "刺身", "寿司", "生蚝", "生鱼片", "三文鱼"],
    "no_raw_cold": ["生冷", "刺身", "生蚝", "生鱼片", "冰", "凉拌", "冷盘"],
    "kid_friendly": ["重辣", "麻辣", "烈酒", "生冷"],
    "light": ["辣", "麻辣", "油炸", "红烧", "干锅", "爆炒", "重油"],
}

# 优先维度到菜品关键词的映射（用于排序权重）
PRIORITY_DISH_KEYWORDS: dict[str, list[str]] = {
    "taste": ["招牌", "必点", "经典", "回访", "推荐", "好评", "入味"],
    "environment": ["摆盘", "精美", "颜值", "出品", "精致"],
    "photo": ["摆盘", "精美", "颜值", "出片", "好看", "甜品", "拼盘"],
    "value": ["实惠", "大份", "够吃", "划算", "超值"],
    "ingredient": ["新鲜", "现做", "手作", "鲜嫩", "食材", "有机"],
    "consistency": ["招牌", "必点", "经典", "稳定", "每次"],
    "service": [],  # 菜品层面与服务关系不大
    "novelty": ["新", "限定", "季节", "创意", "主厨"],
}

# 场景到点菜策略的映射
SCENE_ORDERING_STRATEGY: dict[str, dict] = {
    "date": {
        "strategy": "约会推荐少而精，注重颜值和口味平衡",
        "target_dish_count": 3,
        "prefer_keywords": ["精致", "摆盘", "甜品", "分享"],
        "avoid_keywords": ["大份", "粗犷"],
        "combo_style": "精致双人组合",
    },
    "business": {
        "strategy": "商务宴请推荐有排面的招牌菜，注意分量和多样性",
        "target_dish_count": 4,
        "prefer_keywords": ["招牌", "精品", "特色", "高端"],
        "avoid_keywords": ["路边", "小吃", "简陋"],
        "combo_style": "商务精选组合",
    },
    "family": {
        "strategy": "家庭聚餐推荐老少咸宜的菜品，注意分量和性价比",
        "target_dish_count": 4,
        "prefer_keywords": ["大份", "全家", "老少", "不辣", "温和"],
        "avoid_keywords": ["辛辣", "生冷"],
        "combo_style": "家庭温馨组合",
    },
    "friends": {
        "strategy": "朋友聚会推荐下饭菜和分享型菜品，注重口味和氛围",
        "target_dish_count": 4,
        "prefer_keywords": ["下饭", "分享", "过瘾", "畅吃"],
        "avoid_keywords": [],
        "combo_style": "朋友欢聚组合",
    },
    "solo": {
        "strategy": "一人食推荐招牌单品，注重效率和性价比",
        "target_dish_count": 2,
        "prefer_keywords": ["套餐", "简餐", "一人", "招牌"],
        "avoid_keywords": ["大份", "多人"],
        "combo_style": "一人精选组合",
    },
    "celebration": {
        "strategy": "庆祝场景推荐有仪式感的菜品，注重颜值和氛围",
        "target_dish_count": 4,
        "prefer_keywords": ["仪式", "精致", "特色", "限定"],
        "avoid_keywords": [],
        "combo_style": "庆祝精选组合",
    },
    "late_night": {
        "strategy": "深夜食堂推荐暖胃和重口味的菜品",
        "target_dish_count": 2,
        "prefer_keywords": ["暖胃", "砂锅", "烧烤", "夜宵"],
        "avoid_keywords": ["清淡", "甜品"],
        "combo_style": "深夜暖胃组合",
    },
    "casual": {
        "strategy": "随便吃吃推荐性价比高的招牌菜",
        "target_dish_count": 3,
        "prefer_keywords": ["招牌", "实惠", "性价比"],
        "avoid_keywords": [],
        "combo_style": "超值组合",
    },
}


def generate_dish_advice(restaurant: dict, meal_intent: dict) -> dict:
    """
    生成点菜建议 —— 融合饭局画像。

    核心改造：
    1. 推荐菜品按 dietConstraints 过滤 + 按 priorityAspects 加权排序
    2. 慎点菜品结合 dietConstraints 动态扩展
    3. 预算组合按场景+优先维度智能选菜
    4. 套餐推荐结合场景偏好
    5. 新增 dietWarnings 和 orderingStrategy

    Args:
        restaurant: 餐厅数据
        meal_intent: 饭局画像

    Returns:
        点菜建议字典
    """
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    party_size = meal_intent.get("partySize", 2)
    total_budget = budget_max * party_size if budget_max is not None else None  # 无预算时不做总额限制
    diet_constraints = meal_intent.get("dietConstraints", [])
    priority_aspects = meal_intent.get("priorityAspects", [])
    scene = meal_intent.get("scene", "casual")

    # ---- 1. 推荐菜品：按 dietConstraints 过滤 + 按 priorityAspects 排序 ----
    all_dishes = list(restaurant.get("recommendedDishes", []))
    filtered_dishes = _filter_dishes_by_diet(all_dishes, diet_constraints)
    safe_dishes = [d for d in filtered_dishes if not d.get("_diet_conflict", False)]
    scored_dishes = _score_dishes_by_priority(safe_dishes or filtered_dishes, priority_aspects, scene, budget_max)
    recommended_dishes = scored_dishes[:_target_dish_count(scene)]

    # ---- 2. 慎点菜品：原 riskyDishes + 饮食约束冲突菜品 ----
    base_risky = list(restaurant.get("riskyDishes", []))
    diet_conflict_dishes = _find_diet_conflict_dishes(all_dishes + base_risky, diet_constraints)
    all_risky = _merge_risky_dishes(base_risky, diet_conflict_dishes)
    risky_dishes = all_risky[:5]

    # ---- 3. 饮食约束风险提醒 ----
    diet_warnings = _generate_diet_warnings(restaurant, diet_constraints)

    # ---- 4. 预算内组合：按场景+优先维度智能选菜 ----
    budget_combo = _build_smart_budget_combo(
        recommended_dishes, meal_intent, restaurant
    )

    # ---- 5. 套餐推荐：结合场景偏好 ----
    recommended_package = _select_package_by_scene(
        restaurant.get("packages", []), meal_intent
    )

    # ---- 6. 点菜策略建议 ----
    ordering_strategy = _generate_ordering_strategy(meal_intent, restaurant)

    return {
        "restaurantId": restaurant.get("id", ""),
        "restaurantName": restaurant.get("name", ""),
        "recommendedDishes": recommended_dishes,
        "riskyDishes": risky_dishes,
        "dietWarnings": diet_warnings,
        "budgetCombo": budget_combo,
        "recommendedPackage": recommended_package,
        "orderingStrategy": ordering_strategy,
    }


# ============================================================
# 内部函数
# ============================================================

def _filter_dishes_by_diet(dishes: list[dict], diet_constraints: list[str]) -> list[dict]:
    """
    按饮食约束过滤菜品。
    如果某道菜与用户的饮食约束冲突，将其标记而非直接移除，
    以便后续排序时降权而非丢失。

    Args:
        dishes: 菜品列表
        diet_constraints: 饮食约束列表

    Returns:
        过滤后的菜品列表（冲突菜品被标记 _diet_conflict=True）
    """
    if not diet_constraints:
        return [dict(d, _diet_conflict=False) for d in dishes]

    filtered = []
    for dish in dishes:
        conflict = _check_dish_diet_conflict(dish, diet_constraints)
        filtered.append(dict(dish, _diet_conflict=conflict))

    return filtered


def _check_dish_diet_conflict(dish: dict, diet_constraints: list[str]) -> bool:
    """
    检查单道菜品是否与饮食约束冲突。

    通过菜品名称和推荐理由中的关键词判断。
    """
    name = dish.get("name", "")
    reason = dish.get("reason", "")
    check_text = f"{name} {reason}"
    spicy_level = str(dish.get("spicyLevel") or "").lower()
    avoid_for = dish.get("avoidFor") or []
    recommended_for = dish.get("recommendedFor") or []
    tags = dish.get("tags") or []

    for constraint in diet_constraints:
        if constraint == "no_spicy":
            if spicy_level in {"medium", "hot"}:
                return True
            if "no_spicy" in avoid_for:
                return True
        elif constraint == "vegetarian":
            if "vegetarian" in avoid_for:
                return True
            if recommended_for and "vegetarian" not in recommended_for and any(k in check_text for k in ["牛", "羊", "鸡", "鱼", "虾", "肉", "鸭"]):
                return True
        elif constraint == "allergy_seafood":
            if "seafood_allergy" in avoid_for or "seafood" in tags:
                return True
            if any(k in check_text for k in ["虾", "蟹", "鱼", "贝", "蚝", "海鲜", "三文鱼", "鳗鱼", "黄鱼"]):
                return True
        conflict_keywords = DISH_DIET_CONFLICT_KEYWORDS.get(constraint, [])
        if any(kw in check_text for kw in conflict_keywords):
            return True

    return False


def _score_dishes_by_priority(
    dishes: list[dict],
    priority_aspects: list[str],
    scene: str,
    budget_max: Optional[float] = None,
) -> list[dict]:
    """
    按优先维度对菜品评分排序。

    评分策略：
    1. 饮食约束冲突的菜品大幅降权（-100分）
    2. 匹配优先维度关键词的菜品加分
    3. 匹配场景偏好关键词的菜品加分
    4. 价格合理性加分（在人均 30%-80% 范围内）—— 仅当用户提了预算时
    """
    scene_info = SCENE_ORDERING_STRATEGY.get(scene, SCENE_ORDERING_STRATEGY["casual"])
    scored = []

    for dish in dishes:
        score = 0.0
        name = dish.get("name", "")
        reason = dish.get("reason", "")
        price = dish.get("referencePrice", 0)
        check_text = f"{name} {reason}"

        # 饮食约束冲突 → 大幅降权
        if dish.get("_diet_conflict", False):
            score -= 100

        # 优先维度匹配加分
        for aspect in priority_aspects:
            keywords = PRIORITY_DISH_KEYWORDS.get(aspect, [])
            matches = sum(1 for kw in keywords if kw in check_text)
            score += matches * 2.0

        # 场景偏好加分
        scene_prefer = scene_info.get("prefer_keywords", [])
        scene_avoid = scene_info.get("avoid_keywords", [])
        matches_prefer = sum(1 for kw in scene_prefer if kw in check_text)
        matches_avoid = sum(1 for kw in scene_avoid if kw in check_text)
        score += matches_prefer * 1.5
        score -= matches_avoid * 1.0

        # 推荐理由中的正面描述加分
        positive_words = ["招牌", "必点", "经典", "好评", "推荐", "回访率", "口碑"]
        matches_positive = sum(1 for kw in positive_words if kw in check_text)
        score += matches_positive * 1.0

        # 价格合理性：仅当用户明确提了预算时才对比
        if price > 0 and budget_max is not None and budget_max > 0:
            price_ratio = price / budget_max
            if 0.2 <= price_ratio <= 0.6:
                score += 1.5  # 价格适中
            elif price_ratio > 1.0:
                score -= 1.0  # 超人均预算

        scored.append((score, dish))

    # 按分数降序排序
    scored.sort(key=lambda x: x[0], reverse=True)

    # 移除内部标记，返回原始菜品数据
    result = []
    for score, dish in scored:
        clean_dish = {k: v for k, v in dish.items() if not k.startswith("_")}
        result.append(clean_dish)

    return result


def _target_dish_count(scene: str) -> int:
    """根据场景返回目标推荐菜品数"""
    scene_info = SCENE_ORDERING_STRATEGY.get(scene, SCENE_ORDERING_STRATEGY["casual"])
    return scene_info.get("target_dish_count", 3)


def _find_diet_conflict_dishes(dishes: list[dict], diet_constraints: list[str]) -> list[dict]:
    """
    从菜品中找出与饮食约束冲突的菜品，标记为慎点。
    """
    if not diet_constraints:
        return []

    conflicts = []
    seen_names = set()
    for dish in dishes:
        name = dish.get("name", "")
        if name in seen_names:
            continue
        if _check_dish_diet_conflict(dish, diet_constraints):
            # 构造慎点信息
            conflict_reasons = []
            reason = dish.get("reason", "")
            check_text = f"{name} {reason}"
            for constraint in diet_constraints:
                keywords = DISH_DIET_CONFLICT_KEYWORDS.get(constraint, [])
                matched = [kw for kw in keywords if kw in check_text]
                if matched:
                    constraint_label = {
                        "no_spicy": "不吃辣",
                        "allergy_seafood": "海鲜过敏",
                        "vegetarian": "素食",
                        "halal": "清真",
                        "no_raw": "不吃生食",
                        "light": "清淡饮食",
                    }.get(constraint, constraint)
                    conflict_reasons.append(f"含{matched[0]}，与您的「{constraint_label}」约束冲突")

            if conflict_reasons:
                conflicts.append({
                    "name": name,
                    "reason": "；".join(conflict_reasons),
                    "referencePrice": dish.get("referencePrice", 0),
                    "_from_diet_conflict": True,
                })
                seen_names.add(name)

    return conflicts


def _merge_risky_dishes(base_risky: list[dict], diet_conflict_dishes: list[dict]) -> list[dict]:
    """
    合并原有慎点菜品和饮食约束冲突菜品，去重。
    """
    seen_names = set()
    merged = []

    for dish in base_risky:
        name = dish.get("name", "")
        if name not in seen_names:
            merged.append(dish)
            seen_names.add(name)

    for dish in diet_conflict_dishes:
        name = dish.get("name", "")
        if name not in seen_names:
            # 移除内部标记
            clean = {k: v for k, v in dish.items() if not k.startswith("_")}
            merged.append(clean)
            seen_names.add(name)

    return merged


def _generate_diet_warnings(restaurant: dict, diet_constraints: list[str]) -> list[str]:
    """
    生成饮食约束相关的全局风险提醒。

    基于餐厅菜系和饮食约束，给出整体性建议。
    """
    if not diet_constraints:
        return []

    warnings = []
    cuisine = restaurant.get("cuisine", "")

    constraint_cuisine_map = {
        "no_spicy": {
            "中餐-川菜": "该店为川菜馆，大部分菜品偏辣，点菜时务必说明不要辣",
            "中餐-湘菜": "该店为湘菜馆，大部分菜品偏辣，点菜时务必说明不要辣",
            "火锅": "火锅底料通常偏辣，建议选择清汤/番茄锅底",
            "韩餐": "韩餐部分菜品含辣，点菜时可要求少辣",
        },
        "allergy_seafood": {
            "日料": "日料店海鲜菜品较多，如有严重过敏请提前告知店家",
            "中餐-粤菜": "粤菜部分菜品含海鲜，点菜时注意确认食材",
        },
        "halal": {
            "火锅": "火锅店部分食材可能含猪肉制品，请提前确认",
            "中餐-川菜": "川菜馆部分菜品含猪肉，请提前确认食材",
        },
        "vegetarian": {
            "火锅": "火锅店素食选择有限，建议确认汤底是否为骨汤",
        },
        "light": {
            "中餐-川菜": "川菜馆口味偏重，可要求少油少辣",
            "中餐-湘菜": "湘菜馆口味偏重，可要求少油少辣",
            "烧烤": "烧烤类菜品偏油腻，建议搭配蔬菜",
        },
        "no_raw": {
            "日料": "日料店部分菜品为生食，请点菜时注意避开刺身类",
        },
    }

    for constraint in diet_constraints:
        cuisine_warnings = constraint_cuisine_map.get(constraint, {})
        if cuisine in cuisine_warnings:
            warnings.append(cuisine_warnings[cuisine])
        elif constraint == "no_spicy" and any(kw in cuisine for kw in ["川", "湘", "辣", "火锅"]):
            warnings.append("该店菜系偏辣，点菜时务必说明不要辣")
        elif constraint == "allergy_seafood" and cuisine in ("日料", "中餐-粤菜"):
            # 基于菜系判断海鲜特征，而非答案型 tag
            warnings.append("该店以海鲜菜品较多，如有海鲜过敏请特别注意")

    return warnings


def _build_smart_budget_combo(
    recommended_dishes: list[dict],
    meal_intent: dict,
    restaurant: dict,
) -> Optional[dict]:
    """
    按场景和优先维度智能构建预算内组合。

    策略：
    1. 根据场景确定目标菜品数
    2. 优先选择已过滤排序的推荐菜品
    3. 补充性选菜：确保荤素搭配、价格合理
    4. 总价不超过 total_budget（如果用户提了预算）
    """
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    party_size = meal_intent.get("partySize", 2)
    total_budget = budget_max * party_size if budget_max is not None else None  # 无预算时不做总额限制
    scene = meal_intent.get("scene", "casual")
    diet_constraints = meal_intent.get("dietConstraints", [])

    scene_info = SCENE_ORDERING_STRATEGY.get(scene, SCENE_ORDERING_STRATEGY["casual"])
    target_count = min(scene_info.get("target_dish_count", 3), party_size + 1)

    # 从已过滤排序的推荐菜品中选取
    available_dishes = [
        d for d in recommended_dishes
        if not _check_dish_diet_conflict(d, diet_constraints)
    ]

    # 贪心选菜：在预算内尽量凑齐目标数量
    combo_dishes = []
    combo_price = 0.0

    for dish in available_dishes:
        price = dish.get("referencePrice", 0)
        if (total_budget is None or combo_price + price <= total_budget) and len(combo_dishes) < target_count:
            combo_dishes.append(dish)
            combo_price += price

    # 如果推荐菜品不够，从餐厅所有菜品中补充
    if len(combo_dishes) < min(2, target_count):
        all_dishes = list(restaurant.get("recommendedDishes", []))
        for dish in all_dishes:
            if dish.get("name", "") in [d.get("name", "") for d in combo_dishes]:
                continue
            if _check_dish_diet_conflict(dish, diet_constraints):
                continue
            price = dish.get("referencePrice", 0)
            if (total_budget is None or combo_price + price <= total_budget) and len(combo_dishes) < target_count:
                combo_dishes.append(dish)
                combo_price += price

    if len(combo_dishes) < 2:
        return None

    # 生成组合说明
    combo_style = scene_info.get("combo_style", "推荐组合")
    dish_names = [d.get("name", "") for d in combo_dishes]
    comment = f"{combo_style}：{' + '.join(dish_names)}，总价 {int(combo_price)} 元"

    # 附加场景化建议
    if scene == "date":
        comment += "，适合两人分享"
    elif scene == "family":
        comment += f"，{party_size} 人份量合适"
    elif scene == "solo":
        comment += "，一人正好"
    elif scene == "friends":
        comment += "，够大家分"
    elif scene == "business":
        comment += "，有排面"

    return {
        "totalPrice": int(combo_price),
        "dishes": dish_names,
        "suitPartySize": party_size,
        "comment": comment,
    }


def _select_package_by_scene(packages: list[dict], meal_intent: dict) -> Optional[dict]:
    """
    结合场景偏好选择套餐。

    在原有的预算+人数匹配基础上，增加场景偏好评分。
    """
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    party_size = meal_intent.get("partySize", 2)
    total_budget = budget_max * party_size if budget_max is not None else None  # 无预算时不做总额限制
    scene = meal_intent.get("scene", "casual")
    diet_constraints = meal_intent.get("dietConstraints", [])

    # 先筛选符合预算和人数的套餐
    eligible = []
    for pkg in packages:
        suit_min = pkg.get("suitMinPeople", 0)
        suit_max = pkg.get("suitMaxPeople", 0)
        price = pkg.get("price", 0)

        if suit_min <= party_size and suit_max >= party_size and (total_budget is None or price <= total_budget):
            eligible.append(pkg)

    if not eligible:
        return None

    # 如果只有一个符合，直接返回
    if len(eligible) == 1:
        pkg = eligible[0]
        return _format_package(pkg, meal_intent)

    # 多个符合时，按场景偏好打分
    scene_info = SCENE_ORDERING_STRATEGY.get(scene, {})
    scene_prefer = scene_info.get("prefer_keywords", [])

    best_pkg = None
    best_score = -1

    for pkg in eligible:
        score = 0
        # 套餐名称和菜品匹配场景偏好
        pkg_text = f"{pkg.get('name', '')} {' '.join(pkg.get('includedDishes', []))}"
        for kw in scene_prefer:
            if kw in pkg_text:
                score += 2

        # 饮食约束检查：套餐菜品中是否有冲突
        pkg_dishes_text = " ".join(pkg.get("includedDishes", []))
        has_diet_conflict = False
        for constraint in diet_constraints:
            conflict_keywords = DISH_DIET_CONFLICT_KEYWORDS.get(constraint, [])
            if any(kw in pkg_dishes_text for kw in conflict_keywords):
                has_diet_conflict = True
                break

        if has_diet_conflict:
            score -= 10  # 有饮食冲突大幅降分

        # 性价比：套餐价格越低越好（在预算内）—— 仅当用户提了预算
        price = pkg.get("price", 0)
        if total_budget is not None and price <= total_budget * 0.8:
            score += 1  # 价格更优

        # 套餐类型匹配场景
        pkg_type = pkg.get("type", "")
        type_scene_match = {
            "double": {"date", "casual"},
            "single": {"solo", "casual"},
            "family": {"family", "friends"},
            "group": {"friends", "business", "celebration"},
        }
        matched_scenes = type_scene_match.get(pkg_type, set())
        if scene in matched_scenes:
            score += 3

        if score > best_score:
            best_score = score
            best_pkg = pkg

    if best_pkg:
        return _format_package(best_pkg, meal_intent)

    # fallback：选最便宜的
    cheapest = min(eligible, key=lambda p: p.get("price", float("inf")))
    return _format_package(cheapest, meal_intent)


def _format_package(pkg: dict, meal_intent: dict) -> dict:
    """格式化套餐推荐结果，附加场景化推荐理由。"""
    scene = meal_intent.get("scene", "casual")
    reason = pkg.get("valueComment", "")

    # 附加场景化理由
    scene_bonus = {
        "date": "适合约会分享",
        "business": "适合商务宴请",
        "family": "适合家庭聚餐",
        "friends": "适合朋友聚会",
        "solo": "适合一人食",
        "celebration": "适合庆祝场景",
        "late_night": "适合深夜食堂",
        "casual": "性价比之选",
    }
    scene_reason = scene_bonus.get(scene, "")
    if scene_reason and scene_reason not in reason:
        reason = f"{reason}，{scene_reason}" if reason else scene_reason

    return {
        "name": pkg.get("name", ""),
        "price": pkg.get("price", 0),
        "reason": reason,
    }


def _generate_ordering_strategy(meal_intent: dict, restaurant: dict) -> str:
    """
    根据饭局画像生成点菜策略建议。

    综合考虑场景、人数、饮食约束、优先维度等。
    """
    scene = meal_intent.get("scene", "casual")
    party_size = meal_intent.get("partySize", 2)
    budget_max = meal_intent.get("budgetMax")  # None = 用户未提预算
    diet_constraints = meal_intent.get("dietConstraints", [])
    priority_aspects = meal_intent.get("priorityAspects", [])
    cuisine = restaurant.get("cuisine", "")

    parts = []

    # 场景基础策略
    scene_info = SCENE_ORDERING_STRATEGY.get(scene, SCENE_ORDERING_STRATEGY["casual"])
    parts.append(scene_info["strategy"])

    # 人数相关建议
    if party_size == 1:
        parts.append("一人食推荐点套餐或2-3个菜即可")
    elif party_size == 2:
        parts.append("两人用餐推荐2-3个菜加主食")
    elif party_size <= 4:
        parts.append(f"{party_size}人用餐推荐3-4个菜加主食，注意荤素搭配")
    else:
        parts.append(f"{party_size}人聚餐推荐4-6个菜加主食，建议点套餐更划算")

    # 饮食约束建议
    if diet_constraints:
        constraint_tips = {
            "no_spicy": "点菜时务必说明不要辣或微辣",
            "allergy_seafood": "点菜前务必告知服务员海鲜过敏",
            "vegetarian": "注意确认汤底和调料是否含荤",
            "halal": "点菜前确认食材是否清真",
            "halal_preferred": "点菜前确认食材是否清真",
            "no_raw": "避开生食类菜品",
            "no_raw_cold": "优先点热菜热汤，避开刺身、冷盘和冰饮",
            "no_beef_lamb": "避开牛肉和羊肉菜品，点菜前确认肉类食材",
            "no_beef": "避开牛肉菜品，点菜前确认肉类食材",
            "no_lamb": "避开羊肉菜品，点菜前确认肉类食材",
            "no_pork": "避开猪肉菜品，点菜前确认肉类食材",
            "no_seafood": "避开海鲜菜品，点菜前确认是否有鱼虾贝类",
            "kid_friendly": "带小孩时优先点不辣、热乎、好分食的菜",
            "light": "可要求少油少盐",
        }
        for constraint in diet_constraints:
            tip = constraint_tips.get(constraint)
            if tip:
                parts.append(tip)

    # 预算建议：仅当用户明确提了预算时才对比
    avg_price = restaurant.get("avgPrice", 0)
    if budget_max is not None:
        if avg_price > budget_max * 1.2:
            parts.append(f"该店人均 {avg_price} 元略超您预算，建议优先点套餐")
        elif avg_price <= budget_max * 0.7:
            parts.append("该店价格在您预算内偏亲民，可以适当多点尝试")
    else:
        # 用户未提预算：只陈述客观信息
        if avg_price <= 80:
            parts.append("该店价格亲民，可以适当多点尝试")
        elif avg_price >= 200:
            parts.append(f"该店人均 {avg_price} 元偏高端，建议优先点套餐")

    # 优先维度建议
    if "taste" in priority_aspects:
        parts.append("优先点招牌菜，口味最有保障")
    if "photo" in priority_aspects:
        parts.append("推荐颜值高的菜品，出片效果更好")
    if "value" in priority_aspects:
        parts.append("推荐点套餐或大份菜，性价比更高")
    if "ingredient" in priority_aspects:
        parts.append("可询问服务员当日新鲜食材再决定")

    return "；".join(parts)
