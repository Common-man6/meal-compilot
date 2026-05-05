# -*- coding: utf-8 -*-
"""
LLM 增强接口模块 —— llm_interface.py

设计原则：
1. 使用 python-dotenv 读取 .env 配置
2. 没有 API Key 或 LLM_ENABLE=false 时，系统使用规则模式（fallback）
3. 有 API Key 且 LLM_ENABLE=true 时，LLM 负责自然语言理解和解释生成
4. LLM 不直接决定最终排名
5. 排名必须由 score_restaurant 统一算法完成
6. LLM 输出必须经过 JSON schema 校验和安全校验
7. LLM 失败时自动 fallback 到规则解析，不导致 /api/decide 崩溃
8. 严重异常的 LLM 输出应 fallback 到规则解析，并在 llmWarnings 中记录

LLM_MODE 控制：
- rule_only:      不调用 LLM，完全规则模式，aiMode="rule"
- intent_only:    只调用 LLM 解析 mealIntent，不分析评论不生成长解释，aiMode="llm_intent_only"
- full:           可调用 LLM 做 intent parsing / review signal / explanation（需缓存+超时 fallback），aiMode="llm_enhanced"
- 默认：intent_only（如果 .env 未配置 LLM_MODE）
"""
from __future__ import annotations

import os
import json
import hashlib
import time
import logging
import asyncio
from typing import Optional, Dict, Any, List

from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

logger = logging.getLogger(__name__)

# ============================================================
# 从环境变量读取配置
# ============================================================

_LLM_API_KEY: str = os.environ.get("LLM_API_KEY", "")
_LLM_BASE_URL: str = os.environ.get("LLM_BASE_URL", "")
_LLM_MODEL: str = os.environ.get("LLM_MODEL", "gpt-4o-mini")
_LLM_TIMEOUT: int = int(os.environ.get("LLM_TIMEOUT", "30"))
_LLM_ENABLE_RAW: str = os.environ.get("LLM_ENABLE", "false").lower()
_LLM_ENABLE: bool = _LLM_ENABLE_RAW in ("true", "1", "yes")

# LLM_MODE: rule_only | intent_only | full（默认 intent_only）
_LLM_MODE: str = os.environ.get("LLM_MODE", "intent_only").lower()
VALID_LLM_MODES = {"rule_only", "intent_only", "full"}
if _LLM_MODE not in VALID_LLM_MODES:
    logger.warning(f"LLM_MODE 值 '{_LLM_MODE}' 不合法，回退到 intent_only")
    _LLM_MODE = "intent_only"

# LLM 可用条件：启用 + 有 API Key + 非 rule_only 模式
LLM_AVAILABLE: bool = _LLM_ENABLE and bool(_LLM_API_KEY.strip()) and _LLM_MODE != "rule_only"

# 全局 LLM 客户端（懒初始化）
_llm_client: Optional[Any] = None

# Intent Cache：简单内存缓存
# key = hash(userInput + normalized selectedTags)，value = LLM 解析结果 + 时间戳
_intent_cache: Dict[str, dict] = {}
_INTENT_CACHE_MAX_SIZE = 100
_INTENT_CACHE_TTL = 600  # 10 分钟过期


# ============================================================
# 合法枚举值（用于 LLM 输出校验）
# ============================================================

VALID_SCENES = {
    "date", "friends", "family", "business", "solo",
    "casual", "celebration", "late_night",
}

VALID_PRIORITY_ASPECTS = {
    "taste", "environment", "service", "value", "photo",
    "ingredient", "consistency", "novelty",
}

VALID_AVOID_RISKS = {
    "long_queue", "influencer_hype", "prepared_food", "fake_reviews",
    "inconsistent", "hygiene", "price_trap",
}

VALID_RISK_TOLERANCES = {"very_low", "low", "medium", "high"}

VALID_PHOTO_NEEDS = {"none", "nice_to_have", "important", "must"}

VALID_DIET_CONSTRAINTS = {
    "no_spicy", "light", "halal", "vegetarian",
    "allergy_seafood", "no_raw",
}

VALID_TOLERATED_WEAKNESSES = {
    "environment", "service", "distance", "wait",
    "price", "consistency",
}


# ============================================================
# 公共接口函数
# ============================================================

def is_llm_enabled() -> bool:
    """
    检查 LLM 是否启用。

    Returns:
        True 表示 LLM 已启用且配置有效且模式非 rule_only
    """
    return LLM_AVAILABLE


def get_llm_mode() -> str:
    """
    获取当前 LLM 模式。

    Returns:
        'rule_only' | 'intent_only' | 'full'
    """
    return _LLM_MODE


def get_ai_mode_label(llm_actually_used: bool = False, llm_used_for: list = None) -> str:
    """
    根据 LLM_MODE 和实际使用情况返回 aiMode 标签。

    Args:
        llm_actually_used: LLM 是否真正被使用
        llm_used_for: LLM 参与了哪些步骤

    Returns:
        aiMode 字符串
    """
    if _LLM_MODE == "rule_only" or not llm_actually_used:
        return "rule"
    elif _LLM_MODE == "intent_only":
        return "llm_intent_only"
    elif _LLM_MODE == "full":
        return "llm_enhanced"
    return "rule"


def compute_intent_cache_key(user_input: str, selected_tags: list) -> str:
    """
    计算 intent cache 的 key。

    Args:
        user_input: 用户自然语言输入
        selected_tags: 用户选择的标签

    Returns:
        cache key 字符串
    """
    # Normalize tags for stable key
    tag_str = json.dumps(
        sorted([t.get("value", str(t)) if isinstance(t, dict) else str(t) for t in (selected_tags or [])]),
        ensure_ascii=False,
    )
    raw = f"{user_input}|{tag_str}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def get_cached_intent(cache_key: str) -> Optional[dict]:
    """
    从 intent cache 中获取缓存结果。

    Args:
        cache_key: cache key

    Returns:
        缓存的解析结果，或 None
    """
    entry = _intent_cache.get(cache_key)
    if entry is None:
        return None
    # 检查 TTL
    if time.time() - entry.get("timestamp", 0) > _INTENT_CACHE_TTL:
        del _intent_cache[cache_key]
        return None
    return entry.get("data")


def set_cached_intent(cache_key: str, data: dict) -> None:
    """
    将解析结果存入 intent cache。

    Args:
        cache_key: cache key
        data: 解析结果
    """
    global _intent_cache
    # 如果缓存超过上限，清除最早的 20%
    if len(_intent_cache) >= _INTENT_CACHE_MAX_SIZE:
        keys = sorted(_intent_cache.keys(), key=lambda k: _intent_cache[k].get("timestamp", 0))
        for k in keys[:max(1, _INTENT_CACHE_MAX_SIZE // 5)]:
            del _intent_cache[k]
    _intent_cache[cache_key] = {"data": data, "timestamp": time.time()}


def get_llm_client() -> Optional[Any]:
    """
    获取 LLM 客户端实例（懒初始化）。

    Returns:
        AsyncOpenAI 客户端，或 None（如果 LLM 不可用）
    """
    global _llm_client
    if not LLM_AVAILABLE:
        return None

    if _llm_client is None:
        try:
            from openai import AsyncOpenAI
            _llm_client = AsyncOpenAI(
                api_key=_LLM_API_KEY,
                base_url=_LLM_BASE_URL or None,
                timeout=float(_LLM_TIMEOUT),
            )
        except ImportError:
            logger.warning("openai 库未安装，LLM 不可用")
            return None
        except Exception as e:
            logger.warning(f"LLM 客户端初始化失败: {e}")
            return None

    return _llm_client


async def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    schema_hint: Optional[dict] = None,
) -> Optional[dict]:
    """
    调用 LLM 并要求返回 JSON。

    如果返回不是合法 JSON，抛出 ValueError。
    LLM 调用失败时抛出原始异常，由调用方捕获并 fallback。

    Args:
        system_prompt: 系统提示
        user_prompt: 用户输入
        schema_hint: JSON schema 提示（可选）

    Returns:
        解析后的 JSON 字典

    Raises:
        ValueError: LLM 返回内容不是合法 JSON
        Exception: LLM 调用失败
    """
    client = get_llm_client()
    if client is None:
        raise RuntimeError("LLM 不可用")

    # 构建系统提示
    sys_content = system_prompt
    if schema_hint:
        sys_content += f"\n\n输出格式（严格 JSON）：\n{json.dumps(schema_hint, ensure_ascii=False)}"

    sys_content += "\n\n重要：只输出 JSON，不要输出任何其他文字。不要用 markdown 代码块包裹。"

    response = await client.chat.completions.create(
        model=_LLM_MODEL,
        messages=[
            {"role": "system", "content": sys_content},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=800,
    )

    content = response.choices[0].message.content.strip()

    # 尝试提取 JSON（兼容 markdown 代码块）
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0].strip()
    elif "```" in content:
        content = content.split("```")[1].split("```")[0].strip()

    # 解析 JSON
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM 返回内容不是合法 JSON: {e}, 原文: {content[:200]}")

    if not isinstance(parsed, dict):
        raise ValueError(f"LLM 返回 JSON 不是对象: {type(parsed)}")

    return parsed


async def llm_parse_meal_intent(user_input: str, selected_tags: list = None) -> Optional[dict]:
    """
    使用 LLM 解析用户自然语言，生成结构化饭局画像。

    如果 LLM 不可用或失败，返回 None，调用方应 fallback 到规则解析。
    支持 intent_only 和 full 模式。
    支持缓存：对相同 userInput + selectedTags 的结果做内存缓存。
    支持超时：超时后自动 fallback，在 llmWarnings 中记录。

    Args:
        user_input: 用户自然语言输入
        selected_tags: 用户选择的标签

    Returns:
        结构化饭局画像字典（含 llmFromCache 标记），或 None
    """
    if not LLM_AVAILABLE:
        return None

    # rule_only 模式不允许调用 LLM
    if _LLM_MODE == "rule_only":
        return None

    # ---- Intent Cache 检查 ----
    cache_key = compute_intent_cache_key(user_input, selected_tags or [])
    cached = get_cached_intent(cache_key)
    if cached is not None:
        # 缓存命中，标记来源
        result = dict(cached)
        result["_llmFromCache"] = True
        return result

    try:
        schema = {
            "scene": f"string: one of {sorted(VALID_SCENES)}",
            "budgetMax": "integer or null: 人均预算上限（元），null 表示未提及",
            "partySize": "integer: 用餐人数，1-20",
            "cuisinePreference": "array of strings: 菜系偏好",
            "dietConstraints": f"array of strings: {sorted(VALID_DIET_CONSTRAINTS)}",
            "priorityAspects": f"array of strings: {sorted(VALID_PRIORITY_ASPECTS)}",
            "toleratedWeaknesses": f"array of strings: {sorted(VALID_TOLERATED_WEAKNESSES)}",
            "avoidRisks": f"array of strings: {sorted(VALID_AVOID_RISKS)}",
            "waitToleranceMinutes": "integer or null: 等位容忍时间（分钟），null 表示未提及",
            "distanceToleranceMinutes": "integer or null: 距离容忍时间（分钟），null 表示未提及",
            "photoNeed": f"string: one of {sorted(VALID_PHOTO_NEEDS)}",
            "riskTolerance": f"string: one of {sorted(VALID_RISK_TOLERANCES)}",
            "conflictPoints": "array of strings: 需求冲突点描述",
        }

        # 将标签信息加入 prompt
        tag_info = ""
        if selected_tags:
            tag_descriptions = []
            for t in selected_tags:
                if isinstance(t, dict):
                    tag_descriptions.append(f"- {t.get('label', t.get('value', ''))} (组: {t.get('group', '')}, 值: {t.get('value', '')})")
                else:
                    tag_descriptions.append(f"- {t}")
            tag_info = f"\n\n用户还选择了以下标签：\n" + "\n".join(tag_descriptions)

        # 超时控制：使用 asyncio.wait_for
        parsed = await asyncio.wait_for(
            call_llm_json(
                system_prompt="你是一个饭局需求解析助手。根据用户输入，输出结构化 JSON 画像。严格遵循 schema，不要添加 schema 外的字段。用户未提及的数值字段用 null。",
                user_prompt=user_input + tag_info,
                schema_hint=schema,
            ),
            timeout=float(_LLM_TIMEOUT),
        )

        # 基本校验
        if "scene" in parsed or "priorityAspects" in parsed:
            result = _normalize_llm_intent(parsed)
            # 存入缓存
            set_cached_intent(cache_key, result)
            result["_llmFromCache"] = False
            return result
        return None

    except asyncio.TimeoutError:
        logger.warning(f"LLM intent 解析超时（{_LLM_TIMEOUT}s），fallback 到规则")
        return None
    except ValueError as e:
        logger.warning(f"LLM 返回非法 JSON，fallback 到规则: {e}")
        return None
    except Exception as e:
        logger.warning(f"LLM 解析失败，fallback 到规则: {e}")
        return None


async def llm_extract_review_signals(reviews: list) -> Optional[dict]:
    """
    使用 LLM 从评论中提取结构化信号。

    仅在 full 模式下允许调用。
    intent_only 模式下禁止调用，直接返回 None。

    如果 LLM 不可用或失败，返回 None。

    Args:
        reviews: 评论列表

    Returns:
        结构化信号字典，或 None
    """
    if not LLM_AVAILABLE or not reviews:
        return None

    # intent_only 模式禁止调用评论信号提取
    if _LLM_MODE == "intent_only":
        return None

    # rule_only 模式也禁止
    if _LLM_MODE == "rule_only":
        return None

    try:
        reviews_text = "\n".join(
            f"- [{r.get('rating', '')}星] {r.get('content', '')}"
            for r in reviews[:10]
        )

        signal_schema = {
            "taste_signal": "float 0-1: 口味正面程度",
            "service_signal": "float 0-1: 服务正面程度",
            "environment_signal": "float 0-1: 环境正面程度",
            "waiting_signal": "float 0-1: 等位负担（0=无等位，1=极端等位）",
            "photo_signal": "float 0-1: 拍照适合度",
            "value_signal": "float 0-1: 性价比正面程度",
            "recent_trend_signal": "float -1 to 1: 近期趋势（-1=下降，1=上升）",
            "prepared_food_risk": "float 0-1: 预制菜风险",
            "influencer_hype_risk": "float 0-1: 网红溢价风险",
            "review_reliability_signal": "float 0-1: 评论可靠性（0=刷评嫌疑高，1=可靠）",
        }

        # 超时控制
        parsed = await asyncio.wait_for(
            call_llm_json(
                system_prompt="从餐厅评论中提取数值信号，输出严格 JSON。所有值为浮点数。",
                user_prompt=reviews_text,
                schema_hint=signal_schema,
            ),
            timeout=float(_LLM_TIMEOUT),
        )

        return _normalize_llm_review_signals(parsed)

    except asyncio.TimeoutError:
        logger.warning(f"LLM 评论信号提取超时（{_LLM_TIMEOUT}s），fallback")
        return None
    except ValueError as e:
        logger.warning(f"LLM 评论信号返回非法 JSON: {e}")
        return None
    except Exception as e:
        logger.warning(f"LLM 评论信号提取失败: {e}")
        return None


async def llm_generate_explanation(result: dict) -> Optional[str]:
    """
    使用 LLM 生成最终解释文本。

    仅在 full 模式下允许调用。
    intent_only 模式禁止调用，直接返回 None。

    如果 LLM 不可用或失败，返回 None，调用方应 fallback 到规则解释。

    重要：只使用 result 中已有字段，不允许编造 restaurants.json 中不存在的信息。

    Args:
        result: 完整决策结果

    Returns:
        解释文本，或 None
    """
    if not LLM_AVAILABLE:
        return None

    # intent_only 模式禁止 LLM 生成长解释
    if _LLM_MODE == "intent_only":
        return None

    # rule_only 模式也禁止
    if _LLM_MODE == "rule_only":
        return None

    try:
        # 精简 result 以避免过长，只使用已有字段
        summary = {
            "mealIntent": result.get("mealIntent"),
            "topRecommendation": result.get("topRecommendation", {}).get("restaurantName"),
            "topReasons": result.get("topRecommendation", {}).get("recommendationReasons", [])[:3],
            "downgraded": [
                {
                    "name": d.get("restaurant", {}).get("name"),
                    "reasons": [r.get("description") for r in d.get("downgradeReasons", [])[:2]]
                }
                for d in result.get("downgradedHighScoreShops", [])[:3]
            ],
        }

        client = get_llm_client()
        if client is None:
            return None

        # 超时控制
        response = await asyncio.wait_for(
            client.chat.completions.create(
                model=_LLM_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是饭局决策助手。根据决策结果，用自然语言解释为什么推荐这家餐厅，"
                            "以及为什么某些高分店被降权。简洁明了，不超过200字。"
                            "只使用提供的数据，不要编造餐厅信息。"
                        ),
                    },
                    {"role": "user", "content": json.dumps(summary, ensure_ascii=False)},
                ],
                temperature=0.3,
                max_tokens=300,
            ),
            timeout=float(_LLM_TIMEOUT),
        )

        return response.choices[0].message.content.strip()

    except asyncio.TimeoutError:
        logger.warning(f"LLM 解释生成超时（{_LLM_TIMEOUT}s），fallback")
        return None
    except Exception as e:
        logger.warning(f"LLM 解释生成失败: {e}")
        return None


# ============================================================
# LLM 输出安全校验
# ============================================================

def _normalize_llm_intent(parsed: dict) -> dict:
    """
    将 LLM 输出统一为内部格式，并进行严格安全校验。

    校验规则：
    - budgetMax: 必须 20-2000，否则回退 200
    - partySize: 必须 1-20，否则回退 2
    - scene: 必须在合法枚举内，否则回退 casual
    - priorityAspects: 过滤非法项
    - avoidRisks: 过滤非法项
    - riskTolerance: 必须在合法枚举内
    - photoNeed: 必须在合法枚举内
    - dietConstraints: 过滤非法项
    - toleratedWeaknesses: 过滤非法项
    - 严重异常时标记 llmWarnings

    Returns:
        校验后的标准化饭局画像，含 llmWarnings 字段
    """
    warnings: list[str] = []

    # ---- 字段名映射（LLM 可能输出 snake_case） ----
    field_map = {
        "budget_max": "budgetMax",
        "party_size": "partySize",
        "cuisine_preferences": "cuisinePreference",
        "diet_constraints": "dietConstraints",
        "priority_aspects": "priorityAspects",
        "tolerated_weaknesses": "toleratedWeaknesses",
        "avoid_risks": "avoidRisks",
        "wait_tolerance_minutes": "waitToleranceMinutes",
        "distance_tolerance_minutes": "distanceToleranceMinutes",
        "photo_need": "photoNeed",
        "risk_tolerance": "riskTolerance",
        "conflict_points": "conflictPoints",
    }

    result = {}
    for snake_key, camel_key in field_map.items():
        if snake_key in parsed:
            result[camel_key] = parsed[snake_key]
        elif camel_key in parsed:
            result[camel_key] = parsed[camel_key]

    # 确保 scene 字段
    result["scene"] = parsed.get("scene", "casual")

    # ---- budgetMax 校验 ----
    budget_max = result.get("budgetMax", 200)
    if not isinstance(budget_max, (int, float)):
        warnings.append(f"budgetMax 非数字: {budget_max}，回退 200")
        budget_max = 200
    elif budget_max < 20:
        warnings.append(f"budgetMax 过低: {budget_max}，截断到 20")
        budget_max = 20
    elif budget_max > 2000:
        warnings.append(f"budgetMax 过高: {budget_max}，截断到 2000")
        budget_max = 2000
    result["budgetMax"] = int(budget_max)

    # ---- partySize 校验 ----
    party_size = result.get("partySize", 2)
    if not isinstance(party_size, (int, float)):
        warnings.append(f"partySize 非数字: {party_size}，回退 2")
        party_size = 2
    elif party_size < 1:
        warnings.append(f"partySize 过低: {party_size}，截断到 1")
        party_size = 1
    elif party_size > 20:
        warnings.append(f"partySize 过高: {party_size}，截断到 20")
        party_size = 20
    result["partySize"] = int(party_size)

    # ---- scene 枚举校验 ----
    if result["scene"] not in VALID_SCENES:
        warnings.append(f"scene 非法: {result['scene']}，回退 casual")
        result["scene"] = "casual"

    # ---- priorityAspects 枚举校验 ----
    raw_priorities = result.get("priorityAspects", ["taste"])
    if not isinstance(raw_priorities, list):
        warnings.append(f"priorityAspects 非列表: {raw_priorities}，回退 ['taste']")
        raw_priorities = ["taste"]
    filtered_priorities = [p for p in raw_priorities if p in VALID_PRIORITY_ASPECTS]
    removed = set(raw_priorities) - set(filtered_priorities)
    if removed:
        warnings.append(f"priorityAspects 过滤非法项: {removed}")
    result["priorityAspects"] = filtered_priorities if filtered_priorities else ["taste"]

    # ---- avoidRisks 枚举校验 ----
    raw_avoid = result.get("avoidRisks", [])
    if not isinstance(raw_avoid, list):
        warnings.append(f"avoidRisks 非列表: {raw_avoid}，回退 []")
        raw_avoid = []
    filtered_avoid = [r for r in raw_avoid if r in VALID_AVOID_RISKS]
    removed_avoid = set(raw_avoid) - set(filtered_avoid)
    if removed_avoid:
        warnings.append(f"avoidRisks 过滤非法项: {removed_avoid}")
    result["avoidRisks"] = filtered_avoid

    # ---- riskTolerance 枚举校验 ----
    risk_tolerance = result.get("riskTolerance", "medium")
    if risk_tolerance not in VALID_RISK_TOLERANCES:
        warnings.append(f"riskTolerance 非法: {risk_tolerance}，回退 medium")
        risk_tolerance = "medium"
    result["riskTolerance"] = risk_tolerance

    # ---- photoNeed 枚举校验 ----
    photo_need = result.get("photoNeed", "none")
    if photo_need not in VALID_PHOTO_NEEDS:
        warnings.append(f"photoNeed 非法: {photo_need}，回退 none")
        photo_need = "none"
    result["photoNeed"] = photo_need

    # ---- dietConstraints 枚举校验 ----
    raw_diet = result.get("dietConstraints", [])
    if not isinstance(raw_diet, list):
        warnings.append(f"dietConstraints 非列表: {raw_diet}，回退 []")
        raw_diet = []
    filtered_diet = [d for d in raw_diet if d in VALID_DIET_CONSTRAINTS]
    removed_diet = set(raw_diet) - set(filtered_diet)
    if removed_diet:
        warnings.append(f"dietConstraints 过滤非法项: {removed_diet}")
    result["dietConstraints"] = filtered_diet

    # ---- toleratedWeaknesses 枚举校验 ----
    raw_tolerated = result.get("toleratedWeaknesses", [])
    if not isinstance(raw_tolerated, list):
        warnings.append(f"toleratedWeaknesses 非列表: {raw_tolerated}，回退 []")
        raw_tolerated = []
    filtered_tolerated = [t for t in raw_tolerated if t in VALID_TOLERATED_WEAKNESSES]
    removed_tolerated = set(raw_tolerated) - set(filtered_tolerated)
    if removed_tolerated:
        warnings.append(f"toleratedWeaknesses 过滤非法项: {removed_tolerated}")
    result["toleratedWeaknesses"] = filtered_tolerated

    # ---- waitToleranceMinutes 安全范围 ----
    # 核心变更：未提及时为 None（而非默认30），LLM 返回 0 等无意义值也视为 None
    wait_min = result.get("waitToleranceMinutes")
    if wait_min is None:
        pass  # 未提及，保持 None
    elif not isinstance(wait_min, (int, float)) or wait_min < 0 or wait_min > 300:
        warnings.append(f"waitToleranceMinutes 非法: {wait_min}，视为未提及")
        wait_min = None
    elif wait_min == 0:
        # 0 分钟容忍无实际意义，视为未提及
        wait_min = None
    result["waitToleranceMinutes"] = int(wait_min) if wait_min is not None else None

    # ---- distanceToleranceMinutes 安全范围 ----
    # 核心变更：未提及时为 None（而非默认25），LLM 返回 0 等无意义值也视为 None
    dist_min = result.get("distanceToleranceMinutes")
    if dist_min is None:
        pass  # 未提及，保持 None
    elif not isinstance(dist_min, (int, float)) or dist_min < 0 or dist_min > 300:
        warnings.append(f"distanceToleranceMinutes 非法: {dist_min}，视为未提及")
        dist_min = None
    elif dist_min == 0:
        # 0 分钟容忍无实际意义，视为未提及
        dist_min = None
    result["distanceToleranceMinutes"] = int(dist_min) if dist_min is not None else None

    # ---- 默认值 ----
    result.setdefault("cuisinePreference", [])
    result.setdefault("conflictPoints", [])
    result.setdefault("needsDishAdvice", True)
    result.setdefault("needsPlanB", True)
    result.setdefault("wantsLocal", False)
    result.setdefault("needsPackageAdvice", False)
    result.setdefault("locationPreference", None)
    result.setdefault("distanceConcerned", False)
    # budgetMax 未提及时应为 None
    if "budgetMax" not in result or result["budgetMax"] is None:
        result["budgetMax"] = None

    # ---- llmWarnings ----
    result["llmWarnings"] = warnings

    return result


def _normalize_llm_review_signals(parsed: dict) -> dict:
    """
    校验 LLM 评论信号输出。

    所有 0-1 信号应限制在 [0, 1] 范围。
    recent_trend_signal 限制在 [-1, 1]。

    Returns:
        校验后的信号字典
    """
    warnings: list[str] = []
    normalized = {}

    zero_one_fields = [
        "taste_signal", "service_signal", "environment_signal",
        "waiting_signal", "photo_signal", "value_signal",
        "prepared_food_risk", "influencer_hype_risk",
        "review_reliability_signal",
    ]

    for field in zero_one_fields:
        val = parsed.get(field, 0)
        if not isinstance(val, (int, float)):
            warnings.append(f"{field} 非数字: {val}，回退 0")
            val = 0
        val = max(0.0, min(1.0, float(val)))
        normalized[field] = round(val, 3)

    # recent_trend_signal 允许 -1 到 1
    trend = parsed.get("recent_trend_signal", 0)
    if not isinstance(trend, (int, float)):
        warnings.append(f"recent_trend_signal 非数字: {trend}，回退 0")
        trend = 0
    normalized["recent_trend_signal"] = round(max(-1.0, min(1.0, float(trend))), 3)

    if warnings:
        normalized["llmWarnings"] = warnings

    return normalized


def should_fallback_to_rule(llm_intent: dict) -> bool:
    """
    判断 LLM 输出是否严重异常，应该 fallback 到规则解析。

    严重异常定义：
    - llmWarnings 超过 5 条
    - scene 回退到 casual（说明 LLM 没理解场景）
    - priorityAspects 为空或全部被过滤
    - budgetMax 被截断

    Args:
        llm_intent: 经过 _normalize_llm_intent 校验后的输出

    Returns:
        True 表示应 fallback 到规则解析
    """
    warnings = llm_intent.get("llmWarnings", [])

    # 警告超过 5 条 → 严重异常
    if len(warnings) > 5:
        return True

    # scene 被回退到 casual → LLM 没理解场景
    if any("scene" in w and "回退 casual" in w for w in warnings):
        return True

    # priorityAspects 全部被过滤
    if not llm_intent.get("priorityAspects"):
        return True

    # budgetMax 被截断
    if any("budgetMax" in w and ("截断" in w or "回退" in w) for w in warnings):
        return True

    return False
