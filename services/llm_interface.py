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
9. normalize 宽容补默认值，中文枚举自动映射，不因轻微问题直接 fallback
10. LLM_DEBUG=true 时在 agentTrace 中记录调试信息（原始输出前 500 字、解析阶段、耗时）

LLM_MODE 控制：
- rule_only:      不调用 LLM，完全规则模式，aiMode="rule"
- intent_only:    只调用 LLM 解析 mealIntent，不分析评论不生成长解释，aiMode="llm_intent_only"
- full:           可调用 LLM 做 intent parsing / review signal / explanation（需缓存+超时 fallback），aiMode="llm_enhanced"
- 默认：intent_only（如果 .env 未配置 LLM_MODE）
"""
from __future__ import annotations

import os
import re
import json
import hashlib
import time
import logging
import asyncio
from typing import Optional, Dict, Any, List, Tuple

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

# LLM_DEBUG: true 时在 agentTrace / 日志中记录 LLM 调试信息
_LLM_DEBUG_RAW: str = os.environ.get("LLM_DEBUG", "false").lower()
LLM_DEBUG: bool = _LLM_DEBUG_RAW in ("true", "1", "yes")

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
    "no_beef", "no_lamb", "no_beef_lamb", "no_pork", "no_seafood",
    "no_raw_cold", "halal_preferred", "kid_friendly",
}

VALID_TOLERATED_WEAKNESSES = {
    "environment", "service", "distance", "wait",
    "price", "consistency", "photo",
}
VALID_BUDGET_FLEXIBILITY = {"high", "medium", "low", "unknown"}
VALID_PRICE_SENSITIVITY = {"low", "medium", "high"}
VALID_BUDGET_INTENTS = {
    "strict_limit", "lower_bound", "target_around", "range",
    "flexible", "no_limit", "value_first", "premium_preferred", "unknown",
}
VALID_TASTE_PRIORITY_LEVELS = {"dominant", "high", "medium", "unknown"}
VALID_DECISION_BURDENS = {"low_friction", "normal", "exploratory"}


# ============================================================
# 中文枚举映射 — 允许 LLM 返回中文值，自动映射为内部英文枚举
# ============================================================

SCENE_CN_MAP: dict[str, str] = {
    "约会": "date",
    "朋友聚餐": "friends",
    "家庭聚餐": "family",
    "商务请客": "business",
    "一个人吃": "solo",
    "生日纪念": "celebration",
    "快速解决一餐": "casual",
    "随便": "casual",
    "约会吃饭": "date",
    "情侣": "date",
    "聚餐": "friends",
    "家庭": "family",
    "商务": "business",
    "一人食": "solo",
    "独自用餐": "solo",
    "自己吃": "solo",
    "我一个人": "solo",
    "庆祝": "celebration",
}

PRIORITY_ASPECTS_CN_MAP: dict[str, str] = {
    "味道": "taste",
    "口味": "taste",
    "好吃": "taste",
    "环境": "environment",
    "安静": "environment",
    "氛围": "environment",
    "服务": "service",
    "性价比": "value",
    "便宜": "value",
    "预算": "value",
    "拍照": "photo",
    "出片": "photo",
    "打卡": "photo",
    "食材": "ingredient",
    "稳定": "consistency",
    "不翻车": "consistency",
}

AVOID_RISKS_CN_MAP: dict[str, str] = {
    "排队": "long_queue",
    "等位久": "long_queue",
    "网红溢价": "influencer_hype",
    "刷评": "fake_reviews",
    "预制菜": "prepared_food",
    "不稳定": "inconsistent",
    "翻车": "inconsistent",
    "卫生": "hygiene",
    "太贵": "price_trap",
}

BUDGET_INTENT_CN_MAP: dict[str, str] = {
    "严格预算": "strict_limit",
    "预算上限": "strict_limit",
    "预算下限": "lower_bound",
    "价格下限": "lower_bound",
    "目标价位": "target_around",
    "预算区间": "range",
    "预算弹性": "flexible",
    "预算不限": "no_limit",
    "价格无所谓": "no_limit",
    "预算不是问题": "no_limit",
    "性价比优先": "value_first",
    "便宜优先": "value_first",
    "偏高价": "premium_preferred",
    "品质优先": "premium_preferred",
    "未知": "unknown",
}

BUDGET_FLEXIBILITY_CN_MAP: dict[str, str] = {
    "高": "high",
    "预算弹性高": "high",
    "中": "medium",
    "低": "low",
    "严格": "low",
    "未知": "unknown",
}

PRICE_SENSITIVITY_CN_MAP: dict[str, str] = {
    "低": "low",
    "价格不敏感": "low",
    "不敏感": "low",
    "中": "medium",
    "高": "high",
    "价格敏感": "high",
}

TASTE_PRIORITY_CN_MAP: dict[str, str] = {
    "压倒性优先": "dominant",
    "味道绝对优先": "dominant",
    "绝对优先": "dominant",
    "高": "high",
    "味道优先": "high",
    "中": "medium",
    "有要求": "medium",
    "未知": "unknown",
}

PHOTO_NEED_CN_MAP: dict[str, str] = {
    "无": "none",
    "不需要": "none",
    "可以有": "nice_to_have",
    "重要": "important",
    "想拍照": "important",
    "必须": "must",
    "就是为了拍照": "must",
}

RISK_TOLERANCE_CN_MAP: dict[str, str] = {
    "低": "low",
    "不想踩雷": "low",
    "中": "medium",
    "一般": "medium",
    "高": "high",
    "愿意尝试": "high",
}


def _map_cn_enum(value: str, cn_map: dict[str, str], valid_set: set[str]) -> str:
    """
    将中文枚举值映射为内部英文枚举。

    如果值已在 valid_set 中，直接返回；
    如果值在 cn_map 中，返回映射结果；
    否则返回原值（后续由 normalize 校验处理）。
    """
    if value in valid_set:
        return value
    mapped = cn_map.get(value)
    if mapped:
        return mapped
    # 尝试模糊匹配：值包含中文 key 或中文 key 包含值
    for cn_key, en_val in cn_map.items():
        if cn_key in value or value in cn_key:
            return en_val
    return value


def _map_cn_enum_list(values: list, cn_map: dict[str, str], valid_set: set[str]) -> list[str]:
    """对列表中的每个值应用中文枚举映射。"""
    return [_map_cn_enum(str(v), cn_map, valid_set) for v in values]


# ============================================================
# 默认值定义
# ============================================================

INTENT_DEFAULTS: dict = {
    "scene": "casual",
    "budgetMax": None,
    "budgetMin": None,
    "budgetTarget": None,
    "budgetRange": {"min": None, "max": None},
    "budgetFlexibility": "unknown",
    "priceSensitivity": "medium",
    "budgetIntent": "unknown",
    "partySize": 2,
    "cuisinePreference": [],
    "dietConstraints": [],
    "priorityAspects": [],
    "tastePriorityLevel": "unknown",
    "decisionBurden": "normal",
    "toleratedWeaknesses": [],
    "avoidRisks": [],
    "waitToleranceMinutes": None,
    "diningTimingIntent": "unknown",
    "timeFlexibility": "unknown",
    "queueMitigationAccepted": None,
    "distanceToleranceMinutes": None,
    "photoNeed": "none",
    "riskTolerance": "medium",
    "needsDishAdvice": True,
    "needsPlanB": True,
    "needsPackageAdvice": False,
    "wantsLocal": False,
    "locationPreference": None,
    "distanceConcerned": False,
    "conflictPoints": [],
}


# ============================================================
# extract_json_object — 增强的 JSON 提取函数
# ============================================================

def extract_json_object(text: str) -> Tuple[Optional[dict], Optional[str]]:
    """
    从 LLM 输出中鲁棒地提取第一个 JSON object。

    支持以下情况：
    1. 纯 JSON：{"scene":"date"}
    2. Markdown 包裹：```json\n{"scene":"date"}\n```
    3. 前后有解释文字：好的，以下是结果：\n{"scene":"date"}\n请参考。
    4. 返回数组或多段文本时，只提取第一个 JSON object。
    5. 包含行尾注释 (// ...)、尾部逗号等常见问题自动修复。

    Args:
        text: LLM 返回的原始文本

    Returns:
        (parsed_dict, error_message)
        - 解析成功: (dict, None)
        - 解析失败: (None, error_description)
    """
    if not text or not text.strip():
        return None, "LLM 输出为空"

    content = text.strip()

    # 策略 1：直接解析
    try:
        result = json.loads(content)
        if isinstance(result, dict):
            return result, None
        if isinstance(result, list) and len(result) > 0 and isinstance(result[0], dict):
            return result[0], None
        # 不是 dict 也不是 list[dict]，继续尝试
    except (json.JSONDecodeError, ValueError):
        pass

    # 策略 2：从 ```json ... ``` 提取
    json_block_match = re.search(r'```json\s*\n?(.*?)\n?\s*```', content, re.DOTALL)
    if json_block_match:
        try:
            result = json.loads(json_block_match.group(1).strip())
            if isinstance(result, dict):
                return result, None
            if isinstance(result, list) and len(result) > 0 and isinstance(result[0], dict):
                return result[0], None
        except (json.JSONDecodeError, ValueError):
            pass

    # 策略 3：从 ``` ... ``` 提取（无语言标记的代码块）
    code_block_match = re.search(r'```\s*\n?(.*?)\n?\s*```', content, re.DOTALL)
    if code_block_match:
        try:
            result = json.loads(code_block_match.group(1).strip())
            if isinstance(result, dict):
                return result, None
            if isinstance(result, list) and len(result) > 0 and isinstance(result[0], dict):
                return result[0], None
        except (json.JSONDecodeError, ValueError):
            pass

    # 策略 4：找第一个 { 到最后一个 } 之间的内容
    first_brace = content.find('{')
    last_brace = content.rfind('}')
    if first_brace >= 0 and last_brace > first_brace:
        substring = content[first_brace:last_brace + 1]
        try:
            result = json.loads(substring)
            if isinstance(result, dict):
                return result, None
        except (json.JSONDecodeError, ValueError):
            pass

        # 策略 5：修复常见问题
        # 5a. 移除行尾注释 (// ...)
        cleaned = re.sub(r'//[^\n]*', '', substring)
        try:
            result = json.loads(cleaned)
            if isinstance(result, dict):
                return result, None
        except (json.JSONDecodeError, ValueError):
            pass

        # 5b. 移除尾部逗号（JSON 标准不允许）
        cleaned = re.sub(r',\s*([}\]])', r'\1', cleaned)
        try:
            result = json.loads(cleaned)
            if isinstance(result, dict):
                return result, None
        except (json.JSONDecodeError, ValueError):
            pass

        # 5c. 移除多行注释 /* ... */
        cleaned = re.sub(r'/\*.*?\*/', '', substring, flags=re.DOTALL)
        cleaned = re.sub(r',\s*([}\]])', r'\1', cleaned)
        try:
            result = json.loads(cleaned)
            if isinstance(result, dict):
                return result, None
        except (json.JSONDecodeError, ValueError):
            pass

    return None, f"无法从 LLM 输出中提取 JSON object（前 100 字符: {content[:100]}）"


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


def _intent_fallback_result(debug_info: dict) -> dict:
    """Return a sentinel object so the agent can expose the real fallback reason."""
    return {
        "_llmParseFailed": True,
        "_llmDebug": debug_info,
    }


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

    改进：
    - 首先尝试带 response_format={"type":"json_object"} 调用
    - 如果接口报错，自动降级为不带 response_format
    - 通过 prompt 强约束只输出 JSON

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
        sys_content += f"\n\n输出格式（严格 JSON，不要用 markdown 代码块包裹）：\n{json.dumps(schema_hint, ensure_ascii=False)}"

    sys_content += (
        "\n\n严格规则："
        "\n1. 只输出合法 JSON 对象，不要输出任何其他文字。"
        "\n2. 不要用 ```json 或 ``` 代码块包裹。"
        "\n3. 不要输出解释、注释或额外文字。"
        "\n4. 不要输出 Markdown 格式。"
        "\n5. 所有字段必须使用上面 schema 中的键名。"
        "\n6. 缺失信息用 null 或空数组 []。"
        "\n7. 不要编造极端值。"
    )

    messages = [
        {"role": "system", "content": sys_content},
        {"role": "user", "content": user_prompt},
    ]

    # 首先尝试带 response_format 调用；如果失败，降级为不带
    content = None
    try:
        response = await client.chat.completions.create(
            model=_LLM_MODEL,
            messages=messages,
            temperature=0.1,
            max_tokens=800,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
    except (TypeError, Exception) as e:
        # response_format 不兼容时降级
        err_str = str(e).lower()
        if "response_format" in err_str or "json_object" in err_str or "json_schema" in err_str or "unsupported" in err_str:
            logger.info(f"response_format 不兼容，降级为普通调用: {e}")
            response = await client.chat.completions.create(
                model=_LLM_MODEL,
                messages=messages,
                temperature=0.1,
                max_tokens=800,
            )
            content = response.choices[0].message.content
        else:
            raise

    if content is None:
        raise ValueError("LLM 返回内容为空")

    content = content.strip()

    # 使用增强的 JSON 提取函数
    extracted, parse_error = extract_json_object(content)

    if extracted is None:
        raise ValueError(f"LLM 返回内容无法解析为 JSON: {parse_error}，原文前 300 字: {content[:300]}")

    if not isinstance(extracted, dict):
        raise ValueError(f"LLM 返回 JSON 不是对象: {type(extracted)}, 原文前 200 字: {content[:200]}")

    return extracted


async def llm_parse_meal_intent(user_input: str, selected_tags: list = None) -> Optional[dict]:
    """
    使用 LLM 解析用户自然语言，生成结构化饭局画像。

    如果 LLM 不可用或失败，返回 None，调用方应 fallback 到规则解析。
    支持 intent_only 和 full 模式。
    支持缓存：对相同 userInput + selectedTags 的结果做内存缓存。
    支持超时：超时后自动 fallback，在 llmWarnings 中记录。

    返回结果中新增 _llmDebug 字段（仅在 LLM_DEBUG=true 时有值）：
    - llmCalled: bool
    - rawPreview: str（前 500 字）
    - jsonExtracted: bool
    - normalizeOk: bool
    - fallbackReason: str or None
    - durationMs: int

    Args:
        user_input: 用户自然语言输入
        selected_tags: 用户选择的标签

    Returns:
        结构化饭局画像字典（含 _llmFromCache / _llmDebug 标记），或 None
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
        if LLM_DEBUG:
            result["_llmDebug"] = {
                "llmCalled": True,
                "rawPreview": "(cache hit)",
                "jsonExtracted": True,
                "normalizeOk": True,
                "fallbackReason": None,
                "durationMs": 0,
            }
        return result

    t_start = time.time()
    debug_info = {
        "llmCalled": False,
        "rawPreview": "",
        "jsonExtracted": False,
        "normalizeOk": False,
        "fallbackReason": None,
        "durationMs": 0,
    }

    try:
        schema = {
            "scene": "string (required)",
            "budgetMax": "integer or null",
            "partySize": "integer",
            "cuisinePreference": "array of strings",
            "dietConstraints": "array of strings",
            "priorityAspects": "array of strings",
            "toleratedWeaknesses": "array of strings",
            "avoidRisks": "array of strings",
            "waitToleranceMinutes": "integer or null",
            "distanceToleranceMinutes": "integer or null",
            "photoNeed": "string: none / nice_to_have / important / must",
            "riskTolerance": "string: low / medium / high",
            "conflictPoints": "array of strings",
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

        debug_info["llmCalled"] = True

        # 超时控制：使用 asyncio.wait_for
        parsed = await asyncio.wait_for(
            call_llm_json(
                system_prompt=INTENT_SYSTEM_PROMPT,
                user_prompt=user_input + tag_info,
                schema_hint=schema,
            ),
            timeout=float(_LLM_TIMEOUT),
        )

        # 记录调试信息
        duration_ms = int((time.time() - t_start) * 1000)
        debug_info["durationMs"] = duration_ms
        if LLM_DEBUG and parsed:
            debug_info["rawPreview"] = json.dumps(parsed, ensure_ascii=False)[:500]
        debug_info["jsonExtracted"] = True

        # 宽松校验：只要提取到 dict，就交给 normalize 处理
        if parsed and isinstance(parsed, dict):
            result = _normalize_llm_intent(parsed)
            debug_info["normalizeOk"] = True

            # 检查 normalize 后是否仍有有效内容
            # 只要有 scene 或 priorityAspects 或 budgetMax 之一即可
            has_content = (
                result.get("scene") is not None
                or result.get("priorityAspects")
                or result.get("budgetMax") is not None
            )

            if has_content:
                # 存入缓存
                set_cached_intent(cache_key, result)
                result["_llmFromCache"] = False
                if LLM_DEBUG:
                    result["_llmDebug"] = debug_info
                return result
            else:
                debug_info["fallbackReason"] = "normalize 后无有效内容（scene/priorityAspects/budgetMax 均缺失）"
                return _intent_fallback_result(debug_info)

        debug_info["fallbackReason"] = "LLM 返回内容不是 dict 或为空"
        return _intent_fallback_result(debug_info)

    except asyncio.TimeoutError:
        duration_ms = int((time.time() - t_start) * 1000)
        debug_info["durationMs"] = duration_ms
        debug_info["fallbackReason"] = f"LLM 超时（{_LLM_TIMEOUT}s）"
        logger.warning(f"LLM intent 解析超时（{_LLM_TIMEOUT}s），fallback 到规则")
        return _intent_fallback_result(debug_info)
    except ValueError as e:
        duration_ms = int((time.time() - t_start) * 1000)
        debug_info["durationMs"] = duration_ms
        debug_info["fallbackReason"] = f"JSON 解析失败: {str(e)[:200]}"
        logger.warning(f"LLM 返回非法 JSON，fallback 到规则: {e}")
        return _intent_fallback_result(debug_info)
    except Exception as e:
        duration_ms = int((time.time() - t_start) * 1000)
        debug_info["durationMs"] = duration_ms
        debug_info["fallbackReason"] = f"LLM 调用异常: {str(e)[:200]}"
        logger.warning(f"LLM 解析失败，fallback 到规则: {e}")
        return _intent_fallback_result(debug_info)


# ============================================================
# Intent 系统 prompt — 强化版
# ============================================================

INTENT_SYSTEM_PROMPT = """你是饭局需求解析器。
只输出 JSON object。
不要输出 Markdown。
不要输出代码块。
不要输出解释文字。
不要输出中文字段名。
字段缺失时使用 null、false 或空数组。
不要编造极端值。
不要直接推荐餐厅。
不要输出 ranking。

必须返回以下 schema：
{
  "scene": "casual",
  "budgetMax": null,
  "budgetFlexibility": "unknown",
  "priceSensitivity": "medium",
  "budgetIntent": "unknown",
  "partySize": 2,
  "cuisinePreference": [],
  "dietConstraints": [],
  "priorityAspects": [],
  "tastePriorityLevel": "unknown",
  "decisionBurden": "normal",
  "toleratedWeaknesses": [],
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "distanceToleranceMinutes": null,
  "photoNeed": "none",
  "riskTolerance": "medium",
  "needsDishAdvice": true,
  "needsPlanB": true,
  "needsPackageAdvice": false,
  "wantsLocal": false,
  "locationPreference": null,
  "distanceConcerned": false,
  "conflictPoints": []
}

scene 枚举：date / friends / family / business / solo / celebration / casual / late_night
priorityAspects 枚举：taste / environment / service / value / photo / ingredient / consistency / novelty
avoidRisks 枚举：long_queue / influencer_hype / prepared_food / fake_reviews / inconsistent / hygiene / price_trap
photoNeed 枚举：none / nice_to_have / important / must
riskTolerance 枚举：low / medium / high
dietConstraints 枚举：no_spicy / light / halal / vegetarian / allergy_seafood / no_raw / no_beef / no_lamb / no_beef_lamb / no_pork / no_seafood / no_raw_cold / halal_preferred / kid_friendly
toleratedWeaknesses 枚举：environment / service / distance / wait / price / consistency / photo
budgetFlexibility 枚举：high / medium / low / unknown
priceSensitivity 枚举：low / medium / high
budgetIntent 枚举：strict_limit / flexible / no_limit / value_first / unknown
tastePriorityLevel 枚举：dominant / high / medium / unknown
decisionBurden 枚举：low_friction / normal / exploratory

你不是做关键词分类，而是在理解第二层饭局语义：
- “一个人吃 / 自己吃 / 一人食” = scene=solo，不等于 casual。
- “吃多贵的都没事 / 多贵都没关系 / 预算不是问题 / 价格无所谓 / 价格不用管 / 预算不用考虑” = budgetMax=null, budgetFlexibility=high, priceSensitivity=low, budgetIntent=no_limit；这不是“没提预算”。
- “贵点没关系 / 贵点也行 / 贵一点可以” = budgetMax=null, budgetFlexibility=high 或 medium, priceSensitivity=low 或 medium, budgetIntent=flexible。
- “便宜点 / 性价比 / 划算 / 别太贵” = budgetIntent=value_first, priceSensitivity=high；只有用户明确表达这类意思时才把 value 加入 priorityAspects。
- “预算有限 / 手头紧 / 不想花太多 / 价格别离谱” = 模糊价格敏感，budgetMax=null，不要编造具体预算上限。
- “好吃就行 / 只要好吃 / 我只关心味道” = tastePriorityLevel=dominant，priorityAspects 至少包含 taste、ingredient、consistency，可把 environment/service/photo/value 作为 toleratedWeaknesses。
- “不排队 / 别排队 / 不想等” = avoidRisks 包含 long_queue，waitToleranceMinutes 设置为 10 或 15。
- “心情不好 / 今天很累 / 不想纠结 / 不想翻评论 / 帮我直接定 / 省心一点 / 稳妥一点 / 别让我踩雷” = decisionBurden=low_friction，priorityAspects 包含 consistency，avoidRisks 可包含 inconsistent。
- “地铁方便 / 交通方便 / 停车方便 / 商场里 / 下班路上顺路” = 交通便利弱偏好，不等于 distanceToleranceMinutes；走路X分钟以内才是距离分钟约束。
- “想尝鲜 / 想探索 / 想试试新店” = decisionBurden=exploratory，priorityAspects 可包含 novelty。
- “服务差点也行” = toleratedWeaknesses 包含 service。
- “环境无所谓” = toleratedWeaknesses 包含 environment。
- “拍照不重要” = toleratedWeaknesses 包含 photo，photoNeed=none。
- “不吃辣” = dietConstraints 包含 no_spicy。
- 如果这是 replan 场景，“可以吃辣了 / 那个不吃辣的人不来了”表示移除 no_spicy 约束，不表示必须吃辣。

根据用户自然语言输入，填充以上字段。未提及的字段保持默认值。"""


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
# LLM 输出安全校验 — 宽容版 normalize
# ============================================================

def _normalize_llm_intent(parsed: dict) -> dict:
    """
    将 LLM 输出统一为内部格式，进行宽容安全校验。

    改进：
    - 中文枚举值自动映射为英文内部枚举
    - 字段缺失时补默认值（INTENT_DEFAULTS）
    - budgetMax 为 null 时不强制设为 200，保留 None
    - 只有真正严重的异常才生成 warning
    - 不因轻微字段缺失或中文枚举就直接失败

    Returns:
        校验后的标准化饭局画像，含 llmWarnings 字段
    """
    warnings: list[str] = []

    # ---- 字段名映射（LLM 可能输出 snake_case） ----
    field_map = {
        "budget_max": "budgetMax",
        "budget_min": "budgetMin",
        "budget_target": "budgetTarget",
        "budget_range": "budgetRange",
        "budget_flexibility": "budgetFlexibility",
        "price_sensitivity": "priceSensitivity",
        "budget_intent": "budgetIntent",
        "party_size": "partySize",
        "cuisine_preferences": "cuisinePreference",
        "diet_constraints": "dietConstraints",
        "priority_aspects": "priorityAspects",
        "taste_priority_level": "tastePriorityLevel",
        "decision_burden": "decisionBurden",
        "tolerated_weaknesses": "toleratedWeaknesses",
        "avoid_risks": "avoidRisks",
        "wait_tolerance_minutes": "waitToleranceMinutes",
        "dining_timing_intent": "diningTimingIntent",
        "time_flexibility": "timeFlexibility",
        "queue_mitigation_accepted": "queueMitigationAccepted",
        "distance_tolerance_minutes": "distanceToleranceMinutes",
        "photo_need": "photoNeed",
        "risk_tolerance": "riskTolerance",
        "conflict_points": "conflictPoints",
        "needs_dish_advice": "needsDishAdvice",
        "needs_plan_b": "needsPlanB",
        "needs_package_advice": "needsPackageAdvice",
        "wants_local": "wantsLocal",
        "location_preference": "locationPreference",
        "distance_concerned": "distanceConcerned",
    }

    result = {}
    for snake_key, camel_key in field_map.items():
        if snake_key in parsed:
            result[camel_key] = parsed[snake_key]
        elif camel_key in parsed:
            result[camel_key] = parsed[camel_key]

    # 确保 scene 字段
    result["scene"] = parsed.get("scene", INTENT_DEFAULTS["scene"])

    # ---- 中文枚举映射 ----
    # scene：None 时用默认值，不调用 str() 避免 "None" 误判
    scene_val = result["scene"]
    if scene_val is None or (isinstance(scene_val, str) and scene_val.strip() == ""):
        scene_val = INTENT_DEFAULTS["scene"]
    result["scene"] = _map_cn_enum(str(scene_val), SCENE_CN_MAP, VALID_SCENES)

    # priorityAspects — None 时用默认值；先映射中文，再过滤
    raw_priorities = result.get("priorityAspects")
    if raw_priorities is None:
        raw_priorities = []
    if not isinstance(raw_priorities, list):
        raw_priorities = []
    raw_priorities = _map_cn_enum_list(raw_priorities, PRIORITY_ASPECTS_CN_MAP, VALID_PRIORITY_ASPECTS)
    filtered_priorities = [p for p in raw_priorities if p in VALID_PRIORITY_ASPECTS]
    removed = set(str(x) for x in raw_priorities) - set(filtered_priorities)
    if removed:
        warnings.append(f"priorityAspects 过滤非法项: {removed}")
    result["priorityAspects"] = filtered_priorities if filtered_priorities else ["taste"]

    # avoidRisks — None 时用默认值；先映射中文，再过滤
    raw_avoid = result.get("avoidRisks")
    if raw_avoid is None:
        raw_avoid = []
    if not isinstance(raw_avoid, list):
        raw_avoid = []
    raw_avoid = _map_cn_enum_list(raw_avoid, AVOID_RISKS_CN_MAP, VALID_AVOID_RISKS)
    filtered_avoid = [r for r in raw_avoid if r in VALID_AVOID_RISKS]
    removed_avoid = set(str(x) for x in raw_avoid) - set(filtered_avoid)
    if removed_avoid:
        warnings.append(f"avoidRisks 过滤非法项: {removed_avoid}")
    result["avoidRisks"] = filtered_avoid

    # riskTolerance — 先映射中文；None 时用默认值
    risk_tolerance = result.get("riskTolerance")
    if risk_tolerance is None or (isinstance(risk_tolerance, str) and risk_tolerance.strip() == ""):
        risk_tolerance = INTENT_DEFAULTS["riskTolerance"]
    else:
        risk_tolerance = _map_cn_enum(str(risk_tolerance), RISK_TOLERANCE_CN_MAP, VALID_RISK_TOLERANCES)
    if risk_tolerance not in VALID_RISK_TOLERANCES:
        warnings.append(f"riskTolerance 值不在合法范围，已按默认处理")
        risk_tolerance = "medium"
    result["riskTolerance"] = risk_tolerance

    # photoNeed — 先映射中文；None 时用默认值
    photo_need = result.get("photoNeed")
    if photo_need is None or (isinstance(photo_need, str) and photo_need.strip() == ""):
        photo_need = INTENT_DEFAULTS["photoNeed"]
    else:
        photo_need = _map_cn_enum(str(photo_need), PHOTO_NEED_CN_MAP, VALID_PHOTO_NEEDS)
    if photo_need not in VALID_PHOTO_NEEDS:
        warnings.append(f"photoNeed 值不在合法范围，已按默认处理")
        photo_need = "none"
    result["photoNeed"] = photo_need

    # dietConstraints — None 时用默认值；先映射中文，再过滤
    raw_diet = result.get("dietConstraints")
    if raw_diet is None:
        raw_diet = []
    if not isinstance(raw_diet, list):
        raw_diet = []
    raw_diet = _map_cn_enum_list(raw_diet, {
        "不吃辣": "no_spicy", "清淡": "light", "清真": "halal",
        "素食": "vegetarian", "海鲜过敏": "allergy_seafood", "不吃生食": "no_raw",
        "不吃牛羊肉": "no_beef_lamb", "不吃牛肉": "no_beef", "不吃羊肉": "no_lamb",
        "不吃猪肉": "no_pork", "不吃海鲜": "no_seafood", "不能吃生冷": "no_raw_cold",
        "不吃生冷": "no_raw_cold", "清真优先": "halal_preferred", "带小孩": "kid_friendly",
    }, VALID_DIET_CONSTRAINTS)
    filtered_diet = [d for d in raw_diet if d in VALID_DIET_CONSTRAINTS]
    removed_diet = set(str(x) for x in raw_diet) - set(filtered_diet)
    if removed_diet:
        warnings.append(f"dietConstraints 过滤非法项: {removed_diet}")
    result["dietConstraints"] = filtered_diet

    raw_cuisine = result.get("cuisinePreference")
    if raw_cuisine is None:
        raw_cuisine = []
    if not isinstance(raw_cuisine, list):
        raw_cuisine = [raw_cuisine]
    try:
        from .constraint_engine import normalize_cuisine_preferences
        result["cuisinePreference"] = normalize_cuisine_preferences(raw_cuisine)
    except Exception:
        result["cuisinePreference"] = [str(c).strip() for c in raw_cuisine if str(c).strip()]

    # toleratedWeaknesses — None 时用默认值；先映射中文，再过滤
    raw_tolerated = result.get("toleratedWeaknesses")
    if raw_tolerated is None:
        raw_tolerated = []
    if not isinstance(raw_tolerated, list):
        raw_tolerated = []
    raw_tolerated = _map_cn_enum_list(raw_tolerated, {
        "环境": "environment", "服务": "service", "距离": "distance",
        "等待": "wait", "排队": "wait", "价格": "price", "性价比": "price",
        "稳定性": "consistency", "出片": "photo", "拍照": "photo",
    }, VALID_TOLERATED_WEAKNESSES)
    filtered_tolerated = [t for t in raw_tolerated if t in VALID_TOLERATED_WEAKNESSES]
    removed_tolerated = set(str(x) for x in raw_tolerated) - set(filtered_tolerated)
    if removed_tolerated:
        warnings.append(f"toleratedWeaknesses 过滤非法项: {removed_tolerated}")
    result["toleratedWeaknesses"] = filtered_tolerated

    # ---- budgetMax 校验 ----
    # None 表示用户未提预算，保持 None，不产生 warning，不回退 200
    # 数字字符串尝试转换
    # 极端值设为 None（而非截断），表示信息不可靠
    budget_max = result.get("budgetMax")
    if budget_max is None:
        pass  # 未提及，保持 None，无 warning
    elif isinstance(budget_max, bool):
        # bool 是 int 子类，需要单独排除
        warnings.append(f"budgetMax 类型异常，已按未提预算处理")
        budget_max = None
    elif isinstance(budget_max, (int, float)):
        if budget_max < 20 or budget_max > 2000:
            warnings.append(f"budgetMax 超出合理范围，已按未提预算处理")
            budget_max = None
    elif isinstance(budget_max, str):
        # 尝试从字符串中提取数字
        num_match = re.search(r'(\d+(?:\.\d+)?)', budget_max)
        if num_match:
            try:
                budget_max = int(float(num_match.group(1)))
                if budget_max < 20 or budget_max > 2000:
                    warnings.append(f"budgetMax 超出合理范围，已按未提预算处理")
                    budget_max = None
            except (ValueError, OverflowError):
                warnings.append(f"budgetMax 非法，已按未提预算处理")
                budget_max = None
        else:
            # 字符串无法提取数字，如 "随便"
            warnings.append(f"budgetMax 非法，已按未提预算处理")
            budget_max = None
    else:
        warnings.append(f"budgetMax 类型异常，已按未提预算处理")
        budget_max = None
    result["budgetMax"] = budget_max

    def _normalize_optional_budget_number(key: str) -> None:
        value = result.get(key)
        if value is None:
            result[key] = None
            return
        if isinstance(value, bool):
            result[key] = None
            return
        if isinstance(value, (int, float)):
            result[key] = int(value) if 20 <= value <= 2000 else None
            return
        if isinstance(value, str):
            match = re.search(r"(\d+(?:\.\d+)?)", value)
            result[key] = int(float(match.group(1))) if match else None
            if result[key] is not None and not (20 <= result[key] <= 2000):
                result[key] = None
            return
        result[key] = None

    _normalize_optional_budget_number("budgetMin")
    _normalize_optional_budget_number("budgetTarget")
    budget_range = result.get("budgetRange")
    if not isinstance(budget_range, dict):
        budget_range = {"min": result.get("budgetMin"), "max": result.get("budgetMax")}
    result["budgetRange"] = {
        "min": budget_range.get("min") if isinstance(budget_range.get("min"), (int, float)) else result.get("budgetMin"),
        "max": budget_range.get("max") if isinstance(budget_range.get("max"), (int, float)) else result.get("budgetMax"),
    }

    # ---- 新预算语义字段 ----
    budget_flexibility = result.get("budgetFlexibility", INTENT_DEFAULTS["budgetFlexibility"])
    budget_flexibility = _map_cn_enum(str(budget_flexibility), BUDGET_FLEXIBILITY_CN_MAP, VALID_BUDGET_FLEXIBILITY)
    if budget_flexibility not in VALID_BUDGET_FLEXIBILITY:
        budget_flexibility = "unknown"
    result["budgetFlexibility"] = budget_flexibility

    price_sensitivity = result.get("priceSensitivity", INTENT_DEFAULTS["priceSensitivity"])
    price_sensitivity = _map_cn_enum(str(price_sensitivity), PRICE_SENSITIVITY_CN_MAP, VALID_PRICE_SENSITIVITY)
    if price_sensitivity not in VALID_PRICE_SENSITIVITY:
        price_sensitivity = "medium"
    result["priceSensitivity"] = price_sensitivity

    budget_intent = result.get("budgetIntent", INTENT_DEFAULTS["budgetIntent"])
    budget_intent = _map_cn_enum(str(budget_intent), BUDGET_INTENT_CN_MAP, VALID_BUDGET_INTENTS)
    if budget_intent not in VALID_BUDGET_INTENTS:
        budget_intent = "unknown"
    result["budgetIntent"] = budget_intent

    taste_priority_level = result.get("tastePriorityLevel", INTENT_DEFAULTS["tastePriorityLevel"])
    taste_priority_level = _map_cn_enum(str(taste_priority_level), TASTE_PRIORITY_CN_MAP, VALID_TASTE_PRIORITY_LEVELS)
    if taste_priority_level not in VALID_TASTE_PRIORITY_LEVELS:
        taste_priority_level = "unknown"
    result["tastePriorityLevel"] = taste_priority_level

    decision_burden = result.get("decisionBurden", INTENT_DEFAULTS["decisionBurden"])
    if decision_burden is None or (isinstance(decision_burden, str) and decision_burden.strip() == ""):
        decision_burden = INTENT_DEFAULTS["decisionBurden"]
    decision_burden = str(decision_burden)
    if decision_burden in {"低负担", "省心", "不想纠结", "低摩擦"}:
        decision_burden = "low_friction"
    elif decision_burden in {"探索", "尝鲜", "想尝鲜"}:
        decision_burden = "exploratory"
    if decision_burden not in VALID_DECISION_BURDENS:
        decision_burden = "normal"
    result["decisionBurden"] = decision_burden

    timing = str(result.get("diningTimingIntent", INTENT_DEFAULTS["diningTimingIntent"]) or "unknown")
    if timing not in {"eat_now", "later_today", "planned", "flexible", "unknown"}:
        timing = "unknown"
    result["diningTimingIntent"] = timing

    time_flexibility = str(result.get("timeFlexibility", INTENT_DEFAULTS["timeFlexibility"]) or "unknown")
    if time_flexibility not in {"low", "medium", "high", "unknown"}:
        time_flexibility = "unknown"
    result["timeFlexibility"] = time_flexibility

    mitigation = result.get("queueMitigationAccepted", INTENT_DEFAULTS["queueMitigationAccepted"])
    if mitigation not in (True, False, None):
        mitigation = None
    result["queueMitigationAccepted"] = mitigation

    if budget_max is not None and result["budgetIntent"] == "unknown":
        result["budgetIntent"] = "strict_limit"
        result["budgetFlexibility"] = "low"
        result["priceSensitivity"] = "high"
    elif result["budgetIntent"] in ("no_limit", "flexible"):
        result["budgetMax"] = None
        result["budgetRange"]["max"] = None
        result["budgetFlexibility"] = "high"
        result["priceSensitivity"] = "low"
    elif result["budgetIntent"] == "value_first":
        result["budgetFlexibility"] = "low"
        result["priceSensitivity"] = "high"
        if "value" not in result["priorityAspects"]:
            result["priorityAspects"].append("value")
    elif result["budgetIntent"] in ("lower_bound", "premium_preferred"):
        result["budgetMax"] = None
        result["budgetRange"]["max"] = None
        result["budgetFlexibility"] = "medium" if result["budgetFlexibility"] == "unknown" else result["budgetFlexibility"]
        if result["priceSensitivity"] == "high":
            result["priceSensitivity"] = "medium"
    elif result["budgetIntent"] == "target_around":
        result["budgetFlexibility"] = "medium"
        result["priceSensitivity"] = "medium"
    elif result["budgetIntent"] == "range":
        result["budgetMin"] = result["budgetRange"].get("min")
        result["budgetMax"] = result["budgetRange"].get("max")
    if (
        result["budgetIntent"] in ("no_limit", "flexible")
        or result["priceSensitivity"] == "low"
    ) and result["budgetIntent"] != "value_first":
        result["priorityAspects"] = [p for p in result["priorityAspects"] if p != "value"]

    if result["tastePriorityLevel"] in ("dominant", "high"):
        for aspect in ("taste", "ingredient", "consistency"):
            if aspect not in result["priorityAspects"]:
                result["priorityAspects"].append(aspect)
    if result["tastePriorityLevel"] == "dominant":
        for weakness in ("environment", "service", "photo", "price"):
            if weakness not in result["toleratedWeaknesses"]:
                result["toleratedWeaknesses"].append(weakness)
    if result["decisionBurden"] == "low_friction":
        if "consistency" not in result["priorityAspects"]:
            result["priorityAspects"].append("consistency")
        if "inconsistent" not in result["avoidRisks"]:
            result["avoidRisks"].append("inconsistent")
        if result.get("riskTolerance") not in ("very_low",):
            result["riskTolerance"] = "low"
    elif result["decisionBurden"] == "exploratory":
        if "novelty" not in result["priorityAspects"]:
            result["priorityAspects"].append("novelty")

    # ---- partySize 校验 ----
    tolerated_to_priority = {
        "environment": "environment",
        "service": "service",
        "photo": "photo",
        "price": "value",
    }
    for weakness, priority in tolerated_to_priority.items():
        if weakness in result["toleratedWeaknesses"] and priority in result["priorityAspects"]:
            result["priorityAspects"] = [p for p in result["priorityAspects"] if p != priority]

    party_size = result.get("partySize", INTENT_DEFAULTS["partySize"])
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

    # ---- scene 枚举校验（映射后再次校验） ----
    if result["scene"] not in VALID_SCENES:
        warnings.append(f"scene 值不在合法范围，已按默认处理")
        result["scene"] = "casual"

    # ---- waitToleranceMinutes 安全范围 ----
    # None 表示用户未提等位，保持 None，不产生 warning
    wait_min = result.get("waitToleranceMinutes")
    if wait_min is None:
        pass  # 未提及，保持 None
    elif isinstance(wait_min, bool):
        wait_min = None
    elif isinstance(wait_min, (int, float)):
        if wait_min < 0 or wait_min > 300 or wait_min == 0:
            wait_min = None
    elif isinstance(wait_min, str):
        num_match = re.search(r'(\d+)', wait_min)
        if num_match:
            try:
                wait_min = int(num_match.group(1))
                if wait_min < 0 or wait_min > 300 or wait_min == 0:
                    wait_min = None
            except (ValueError, OverflowError):
                wait_min = None
        else:
            wait_min = None
    else:
        wait_min = None
    result["waitToleranceMinutes"] = int(wait_min) if wait_min is not None else None

    # ---- distanceToleranceMinutes 安全范围 ----
    # None 表示用户未提距离，保持 None，不产生 warning
    dist_min = result.get("distanceToleranceMinutes")
    if dist_min is None:
        pass  # 未提及，保持 None
    elif isinstance(dist_min, bool):
        dist_min = None
    elif isinstance(dist_min, (int, float)):
        if dist_min < 0 or dist_min > 300 or dist_min == 0:
            dist_min = None
    elif isinstance(dist_min, str):
        num_match = re.search(r'(\d+)', dist_min)
        if num_match:
            try:
                dist_min = int(num_match.group(1))
                if dist_min < 0 or dist_min > 300 or dist_min == 0:
                    dist_min = None
            except (ValueError, OverflowError):
                dist_min = None
        else:
            dist_min = None
    else:
        dist_min = None
    result["distanceToleranceMinutes"] = int(dist_min) if dist_min is not None else None

    # ---- 补默认值 ----
    for key, default_val in INTENT_DEFAULTS.items():
        if key not in result:
            result[key] = default_val
        # 布尔字段：确保类型正确
        if key in ("needsDishAdvice", "needsPlanB", "needsPackageAdvice", "wantsLocal", "distanceConcerned"):
            val = result.get(key)
            if not isinstance(val, bool):
                result[key] = default_val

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

    只有真正严重异常才 fallback：
    - 完全无法提取 JSON（在 llm_parse_meal_intent 中已处理，返回 None）
    - 提取结果不是 dict/object（同上）
    - 大部分字段类型严重错误且无法修复

    以下情况不构成严重异常：
    - budgetMax = None（用户未提预算）
    - waitToleranceMinutes = None（用户未提等位）
    - distanceToleranceMinutes = None（用户未提距离）
    - 单个字段非法（已按默认处理）
    - 中文枚举映射（已自动转换）

    Args:
        llm_intent: 经过 _normalize_llm_intent 校验后的输出

    Returns:
        True 表示应 fallback 到规则解析
    """
    warnings = llm_intent.get("llmWarnings", [])

    # 警告超过 15 条 → 整体不可靠（阈值很高，因为大部分 warning 是轻微的）
    if len(warnings) > 15:
        return True

    return False
