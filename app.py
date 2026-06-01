# -*- coding: utf-8 -*-
"""
饭局决策 Copilot — FastAPI 主应用

饭局决策 Copilot 不是替代平台评分，也不是判断真实商家好坏，
而是在平台评分之上增加一层 AI 决策解释能力。

所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。

前端正式页面由 NoCode 实现，本 API 只负责后端核心逻辑和结构化 JSON 输出。
static/index.html 仅作为本地调试页面和备用演示页面。
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from services.agent import decide_meal
from services.tag_registry import get_nocode_tag_config, normalize_selected_tags
from services.diagnose import diagnose_restaurant
from services.replan import replan_decide_async

load_dotenv()


# ============================================================
# 加载餐厅数据
# ============================================================
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
RESTAURANTS_PATH = os.path.join(DATA_DIR, "restaurants.json")

with open(RESTAURANTS_PATH, "r", encoding="utf-8") as f:
    _data = json.load(f)
    RESTAURANTS = _data.get("restaurants", [])

# 数据合规声明
DATA_DISCLAIMER = (
    "⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，"
    "不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。"
    "真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、"
    "用户授权反馈和真实时间序列数据。"
)


# ============================================================
# 餐厅对象精简 — 只保留前端展示必要字段，去除评论等大体积数据
# ============================================================
RESTAURANT_SUMMARY_FIELDS = [
    "id", "name", "cuisine", "area", "avgPrice", "distanceMinutes",
    "distanceKm", "walkMinutes", "taxiMinutes", "transitMinutes", "distanceLabel",
    "platformRating", "reviewCount", "tags",
    "tasteScore", "ingredientScore", "consistencyScore",
    "environmentScore", "serviceScore", "valueScore", "photoSocialScore",
    "waitingRisk", "fakeReviewRisk", "influencerHypeRisk",
    "preparedFoodRisk", "recentTrend",
]


def _slim_restaurant(r: dict) -> dict:
    """精简餐厅对象，只保留前端展示必要的字段。"""
    return {k: r.get(k) for k in RESTAURANT_SUMMARY_FIELDS if k in r}


def _slim_ranking_item(item: dict) -> dict:
    """精简排序项中的 restaurant 字段。"""
    result = dict(item)
    if "restaurant" in result and isinstance(result["restaurant"], dict):
        result["restaurant"] = _slim_restaurant(result["restaurant"])
    return result


def _slim_api_response(raw: dict) -> dict:
    """
    将 Agent 返回的完整结果精简为 API 响应格式。

    核心变化：
    - restaurant 对象去除 reviews / recommendedDishes / riskyDishes / packages / queueInfo 等大体积字段
    - 去除 allScored（仅供内部使用）
    - 添加 dataDisclaimer
    """
    result: dict = {}

    # 1. mealIntent — 原样返回
    result["mealIntent"] = raw.get("mealIntent", {})
    result["mealIntentDisplay"] = raw.get("mealIntentDisplay", {})

    # 2. weightProfile — 原样返回
    result["weightProfile"] = raw.get("weightProfile", {})

    # 3. platformRanking — 精简 restaurant
    result["platformRanking"] = [
        _slim_ranking_item(item) for item in raw.get("platformRanking", [])
    ]

    # 4. decisionRanking — 精简 restaurant
    result["decisionRanking"] = [
        _slim_ranking_item(item) for item in raw.get("decisionRanking", [])
    ]

    # 5. topRecommendation — 合并餐厅摘要字段（距离、价格等），确保前端不需要从 decisionRanking 兜底
    top_rec = raw.get("topRecommendation") or {}
    top_rec_rest_id = top_rec.get("restaurantId") or ""
    # 从 decisionRanking[0].restaurant 或 allScored 中补全摘要字段
    if top_rec_rest_id:
        # 优先从 decisionRanking 找对应餐厅的完整摘要
        for item in raw.get("decisionRanking", []):
            rest = item.get("restaurant") or {}
            if rest.get("id") == top_rec_rest_id:
                slim_rest = _slim_restaurant(rest)
                # 保留 topRecommendation 已有的字段（如 recommendationReasons），用摘要字段补全缺失的
                enriched = dict(slim_rest)
                enriched.update(top_rec)
                top_rec = enriched
                break
    result["topRecommendation"] = top_rec

    # 6. downgradedHighScoreShops — 精简 restaurant
    result["downgradedHighScoreShops"] = [
        _slim_ranking_item(item) for item in raw.get("downgradedHighScoreShops", [])
    ]

    # 7. whyRankingChanged — 原样返回
    result["whyRankingChanged"] = raw.get("whyRankingChanged", "")

    # 8. dishAdvice — 原样返回
    result["dishAdvice"] = raw.get("dishAdvice", {})

    # 9. planB — 精简 restaurant
    plan_b = raw.get("planB")
    if plan_b and isinstance(plan_b, dict):
        slim_plan_b = dict(plan_b)
        if "restaurant" in slim_plan_b and isinstance(slim_plan_b["restaurant"], dict):
            slim_plan_b["restaurant"] = _slim_restaurant(slim_plan_b["restaurant"])
        result["planB"] = slim_plan_b
    else:
        result["planB"] = None

    # 10. decisionReview — 原样返回
    result["decisionReview"] = raw.get("decisionReview", {})

    # 11. explanation — 原样返回
    result["explanation"] = raw.get("explanation", {})

    # 12. agentTrace — Agent 执行 trace
    result["agentTrace"] = raw.get("agentTrace", [])

    # 13. downgradeSuggestions — 复核降级建议
    result["downgradeSuggestions"] = raw.get("downgradeSuggestions", [])

    # 14. LLM 状态字段
    result["llmUsed"] = raw.get("llmUsed", False)
    result["llmParsed"] = raw.get("llmParsed", False)
    result["aiMode"] = raw.get("aiMode", "rule")
    result["llmUsedFor"] = raw.get("llmUsedFor", [])
    result["llmWarnings"] = raw.get("llmWarnings", [])
    result["llmExplanation"] = raw.get("llmExplanation")

    # 14.5 LLM 调试字段 — 仅 LLM_DEBUG=true 时出现
    if raw.get("llmRawPreview"):
        result["llmRawPreview"] = raw["llmRawPreview"][:500]

    # 15. Timing
    # (preserve existing)
    result["timing"] = raw.get("timing", {
        "totalMs": 0,
        "intentParsingMs": 0,
        "rankingMs": 0,
    })

    # 16. dataDisclaimer — 合规声明
    result["dataDisclaimer"] = DATA_DISCLAIMER

    # 17. counterfactualExplanations — 反事实解释
    result["counterfactualExplanations"] = raw.get("counterfactualExplanations", [])

    # 18. finalDecision — 纠结终结器（新增可选字段）
    result["finalDecision"] = raw.get("finalDecision", {
        "pick": {"restaurantId": "", "restaurantName": ""},
        "decision": "",
        "whyThisOne": [],
        "tradeOffs": [],
        "whenToSwitchToPlanB": [],
    })
    result["finalDecisionText"] = raw.get("finalDecisionText", "")

    # 19. waitWorthAdvice — 值不值得等（新增可选字段）
    result["waitWorthAdvice"] = raw.get("waitWorthAdvice", {
        "worthWaiting": True,
        "maxSuggestedWaitMinutes": 0,
        "reason": "",
        "switchToPlanBIf": "",
    })

    result["waitStrategyAdvice"] = raw.get("waitStrategyAdvice", {
        "decision": "unknown",
        "waitCause": "unknown",
        "reason": "",
        "action": "",
        "fallbackTrigger": "",
        "dataNote": "基于 demo 合成等待字段，不代表真实排队预测。",
    })

    # 20. evidenceCards — 证据卡片（新增可选字段）
    result["evidenceCards"] = raw.get("evidenceCards", {
        "recommendationEvidence": [],
        "riskEvidence": [],
        "dishEvidence": [],
        "waitingEvidence": [],
        "budgetEvidence": [],
    })

    # 21. decisionStyleApplied — 决策风格应用说明（新增可选字段）
    result["decisionStyleApplied"] = raw.get("decisionStyleApplied", {
        "style": "balanced",
        "label": "均衡",
        "weightAdjustments": [],
    })

    # 22. groupCompromise — 多人折中推荐（新增可选字段）
    result["groupCompromise"] = raw.get("groupCompromise", {
        "enabled": False,
        "commonConstraints": [],
        "conflicts": [],
        "strategy": "",
        "whoMayCompromise": [],
    })

    # 23. decisionRoute — A/B/C 备选路线（新增可选字段）
    result["decisionRoute"] = raw.get("decisionRoute", {
        "primary": {"restaurantId": "", "restaurantName": "", "reason": ""},
        "fallbacks": [],
        "routeSummary": "",
        "dataNote": "基于 demo 合成数据生成，仅用于产品逻辑验证。",
    })

    # 24. groupFairnessLedger — 多人妥协账本（新增可选字段）
    result["groupFairnessLedger"] = raw.get("groupFairnessLedger", {
        "enabled": False,
        "summary": "",
        "stakeholders": [],
        "fairnessNote": "",
    })

    # 25. actionTimeline — 行动时间线（新增可选字段）
    result["actionTimeline"] = raw.get("actionTimeline", {
        "summary": "",
        "steps": [],
        "cta": "",
        "dataNote": "基于 demo 合成距离和等待风险估算，不代表真实排队时间。",
    })

    # 26. constraintConflictAnalysis — 多约束冲突解释（新增可选字段）
    result["constraintConflictAnalysis"] = raw.get("constraintConflictAnalysis", {
        "hasConflict": False,
        "summary": "当前需求冲突较少，首选方案能较好兼顾主要约束。",
        "conflicts": [],
    })

    result["constraintSatisfaction"] = raw.get("constraintSatisfaction", {
        "summary": "",
        "satisfied": [],
        "violated": [],
        "warnings": [],
    })
    result["candidateSetScope"] = raw.get("candidateSetScope", {
        "scopeDescription": "",
        "appliedHardConstraints": [],
        "eligibleCount": 0,
        "riskyCount": 0,
        "infeasibleCount": 0,
        "fallbackUsed": False,
        "fallbackReason": "",
    })

    return result


# ============================================================
# FastAPI 应用
# ============================================================
API_DESCRIPTION = """
## 饭局决策 Copilot API

**核心定位**：饭局决策 Copilot 不是替代平台评分，而是在平台评分之上增加一层 AI 决策解释能力。

平台评分回答"大家总体觉得怎么样"，饭局决策 Copilot 回答"这顿饭适不适合我"。

### 工作流程

1. **parse_meal_intent** — 解析用户自然语言，生成饭局画像
2. **build_weight_profile** — 根据画像动态生成多维权重
3. **score_restaurant** — 统一算法计算每家餐厅的当前饭局适配度
4. **rank_restaurants** — 生成平台评分榜 + 饭局决策榜
5. **generate_explanation** — 解释排序变化和适配度差异
6. **generate_dish_advice** — 根据画像生成点菜建议
7. **generate_plan_b** — 根据首选风险提示生成备选方案
8. **review_decision** — 检查推荐是否违反硬约束

### 前端对接说明

- NoCode 前端调用 `POST /api/decide` 获取完整决策结果
- 响应 JSON 结构稳定，所有字段均有文档说明
- 餐厅对象已精简，仅含展示必要字段（不含评论等大体积数据）
- 如需获取餐厅完整数据（评论、菜品、套餐），可扩展新接口

### 数据合规

所有数据均为合成虚构数据，不使用真实美团/大众点评评论，不爬取平台数据，不代表真实消费建议。
"""

class Utf8JSONResponse(JSONResponse):
    """确保 JSON 响应 Content-Type 包含 charset=utf-8 的自定义响应类。

    Starlette 默认 JSONResponse 的 media_type 为 'application/json'，
    不含 charset。在某些 Windows 环境（cp936 系统编码）下，
    Swagger UI / 浏览器可能以非 UTF-8 解读响应体，导致中文乱码。
    此类将 media_type 设为 'application/json; charset=utf-8'，
    显式告知客户端响应体为 UTF-8 编码。
    """
    media_type = "application/json; charset=utf-8"


app = FastAPI(
    title="饭局决策 Copilot",
    description=API_DESCRIPTION,
    version="2.0.0",
    default_response_class=Utf8JSONResponse,
    contact={
        "name": "Meal Decision Copilot",
    },
)

# ============================================================
# CORS 配置 — 允许 NoCode 前端跨域调用
# ============================================================
def _get_cors_origins() -> list[str]:
    configured = os.environ.get("FRONTEND_ORIGINS", "").strip()
    if configured:
        return [origin.strip() for origin in configured.split(",") if origin.strip()]
    hosts = ("localhost", "127.0.0.1")
    ports = (os.environ.get("LOCAL_DEV_PORT", "8001"), "8000")
    return [f"http://{host}:{port}" for port in ports for host in hosts]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# 请求/响应 Pydantic 模型
# ============================================================

class DecideRequest(BaseModel):
    """决策请求模型"""
    userInput: str = Field(
        default="",
        description="用户自然语言输入，如：'今晚约会，预算150，不想排队，味道不能翻车'",
        examples=["今晚约会，预算150，不想排队，味道不能翻车"],
    )
    selectedTags: List[Any] = Field(
        default=[],
        description=(
            "用户选择的标签列表，支持两种格式：\n"
            "旧格式（纯字符串）：['约会推荐', '不想排队', '不能难吃']\n"
            "新格式（结构化对象）：[{\"group\": \"scene\", \"value\": \"date\", \"label\": \"约会\"}]\n"
            "两种格式可混用，后端会自动 normalize"
        ),
        examples=[
            ["约会推荐", "不想排队", "不能难吃"],
            [{"group": "scene", "value": "date", "label": "约会"}, {"group": "taste", "value": "taste_first", "label": "味道优先"}],
        ],
    )
    decisionStyle: Optional[str] = Field(
        default=None,
        description=(
            "决策风格，可选值：\n"
            "- balanced（默认，均衡不调权）\n"
            "- safe（稳妥少踩雷）\n"
            "- taste_first（味道优先）\n"
            "- photo_first（出片优先）\n"
            "- budget_first（性价比优先）\n"
            "- time_saving（省时间）\n"
            "- group_compromise（多人折中）\n"
            "不传时默认 balanced，也可从自然语言/标签自动推断"
        ),
        examples=["safe", "taste_first", "budget_first"],
    )


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str = Field(description="服务状态")
    message: str = Field(description="状态消息")


# ============================================================
# API 路由
# ============================================================

@app.get("/health", tags=["健康检查"])
async def health_simple():
    """Render 健康检查接口（简化版）"""
    return {"status": "ok"}


@app.get("/api/health", response_model=HealthResponse, tags=["健康检查"])
async def health_check():
    """健康检查接口（详细版）"""
    return HealthResponse(
        status="ok",
        message="饭局决策 Copilot API is running (v2.0)",
    )


@app.get("/api/tags", tags=["标签"])
async def get_tags():
    """
    获取标签配置。

    返回 NoCode 前端需要的标准标签组配置，包含所有可用标签的 group / value / label。

    前端应按标签组渲染多选组件，用户选择的标签以 selectedTags 传给 /api/decide。
    """
    return get_nocode_tag_config()


@app.post("/api/decide", tags=["决策"])
async def decide(request: DecideRequest):
    """
    饭局决策主接口。

    接收用户自然语言输入和选择标签，返回完整的饭局决策结果。

    ## 请求参数

    | 字段 | 类型 | 必填 | 说明 |
    |------|------|------|------|
    | userInput | string | 否 | 用户自然语言输入 |
    | selectedTags | string[] | 否 | 用户选择的标签列表 |

    ## 响应字段说明

    | 字段 | 类型 | 说明 |
    |------|------|------|
    | mealIntent | object | 饭局画像，包含场景/预算/优先维度/规避风险等 |
    | weightProfile | object | 动态权重，含 weights 和 explanations |
    | platformRanking | array | 平台评分榜 Top5，含 restaurant/rank/score |
    | decisionRanking | array | 饭局决策榜 Top5，含 scoreBreakdown/boostReasons/penaltyReasons |
    | topRecommendation | object | 首选推荐详情，含推荐理由/风险警告/匹配度 |
    | downgradedHighScoreShops | array | 被降级的高分店，含降级原因 |
    | whyRankingChanged | string | 排序变化解释文本 |
    | dishAdvice | object | 点菜建议，含推荐菜/慎点菜/预算组合/套餐 |
    | planB | object/null | 备选方案，含触发条件和权衡说明 |
    | decisionReview | object | 决策审查，含 passed/checks/suggestions |
    | explanation | object | 全局解释，含排序逻辑摘要/关键差异/总体建议 |
    | dataDisclaimer | string | 数据合规声明 |

    ## mealIntent 字段详情

    | 字段 | 类型 | 说明 | 示例 |
    |------|------|------|------|
    | scene | string | 饭局场景 | "date" / "friends" / "solo" / "business" / "family" / "celebration" / "casual" / "late_night" |
    | budgetMax | int | 人均预算上限（元） | 150 |
    | partySize | int | 用餐人数 | 2 |
    | cuisinePreference | string[] | 菜系偏好 | ["中餐-川菜"] |
    | dietConstraints | string[] | 饮食约束 | ["no_spicy"] |
    | priorityAspects | string[] | 优先维度 | ["taste", "environment"] |
    | toleratedWeaknesses | string[] | 容忍短板 | ["service"] |
    | avoidRisks | string[] | 规避风险 | ["long_queue", "influencer_hype"] |
    | waitToleranceMinutes | int | 等位容忍时间 | 15 |
    | distanceToleranceMinutes | int | 距离容忍时间 | 25 |
    | photoNeed | string | 拍照需求 | "none" / "nice_to_have" / "important" / "must" |
    | riskTolerance | string | 风险容忍度 | "very_low" / "low" / "medium" / "high" |
    | needsPlanB | bool | 是否需要备选 | true |
    | wantsLocal | bool | 是否偏好本地小馆 | false |
    | conflictPoints | string[] | 需求冲突点 | [] |

    ## restaurant 精简对象字段（排序榜中使用）

    | 字段 | 类型 | 说明 |
    |------|------|------|
    | id | string | 餐厅ID |
    | name | string | 餐厅名称 |
    | cuisine | string | 菜系 |
    | area | string | 商圈/位置 |
    | avgPrice | int | 人均价格（元） |
    | distanceMinutes | int | 距离（分钟） |
    | platformRating | float | 平台评分 |
    | reviewCount | int | 评论数 |
    | tags | string[] | 标签 |
    | tasteScore | float | 口味评分 |
    | ingredientScore | float | 食材评分 |
    | consistencyScore | float | 稳定性评分 |
    | environmentScore | float | 环境评分 |
    | serviceScore | float | 服务评分 |
    | valueScore | float | 性价比评分 |
    | photoSocialScore | float | 拍照社交评分 |
    | waitingRisk | string | 等位风险等级 |
    | fakeReviewRisk | string | 刷评风险等级 |
    | influencerHypeRisk | string | 网红溢价风险等级 |
    | preparedFoodRisk | string | 预制菜风险等级 |
    | recentTrend | string | 近期趋势 |
    """
    # 将 selectedTags 统一 normalize
    normalized_tags = normalize_selected_tags(request.selectedTags) if request.selectedTags else []

    # 确定 decisionStyle：请求体显式值优先
    decision_style = request.decisionStyle or "balanced"

    result = await decide_meal(
        user_input=request.userInput,
        selected_tags=normalized_tags if normalized_tags else request.selectedTags,
        restaurants=RESTAURANTS,
        decision_style=decision_style,
    )

    return _slim_api_response(result)


# ============================================================
# 重规划接口
# ============================================================

class ReplanRequest(BaseModel):
    """重规划请求模型"""
    baseUserInput: str = Field(
        default="",
        description="第一次饭局需求，如：'约会，不想排队，环境安静点，味道不能翻车'",
        examples=["约会，不想排队，环境安静点，味道不能翻车"],
    )
    selectedTags: List[Any] = Field(
        default=[],
        description=(
            "第一次选择的标签列表，格式与 /api/decide 相同"
        ),
        examples=[
            [{"group": "scene", "value": "date", "label": "约会"}],
        ],
    )
    decisionStyle: Optional[str] = Field(
        default=None,
        description=(
            "决策风格，可选值与 /api/decide 相同：\n"
            "- balanced（默认）\n"
            "- safe（稳妥少踩雷）\n"
            "- taste_first（味道优先）\n"
            "- photo_first（出片优先）\n"
            "- budget_first（性价比优先）\n"
            "- time_saving（省时间）\n"
            "- group_compromise（多人折中）"
        ),
        examples=["safe", "taste_first"],
    )
    changeInput: str = Field(
        description=(
            "用户补充的临场变化或 what-if 问题，如：\n"
            "- '到了发现要排 50 分钟'\n"
            "- '如果预算提高到 200 呢？'\n"
            "- '多了一个不吃辣的人'"
        ),
        examples=["到了发现要排 50 分钟"],
    )
    baseMealIntent: Optional[dict] = Field(
        default=None,
        description=(
            "可选，前端已有上次 /api/decide 返回的 mealIntent，可直接传入；\n"
            "如果不传，后端重新解析 baseUserInput + selectedTags"
        ),
    )
    baseDecisionResult: Optional[dict] = Field(
        default=None,
        description="可选，上次 /api/decide 的完整返回，用于识别当前首选、Plan B 和具体备选。",
    )
    currentRestaurantId: Optional[str] = Field(
        default=None,
        description="可选，当前正在考虑的餐厅 id。",
    )


@app.post("/api/replan", tags=["重规划"])
async def replan(request: ReplanRequest):
    """
    追问式重规划 / 二次决策接口。

    让用户在第一次获得决策结果后，可以继续补一句变化或 what-if 问题，
    系统将这句话解析成 intentDelta，合并到原 mealIntent，
    再复用现有评分和拍板链路重新决策。

    **不是开放式聊天机器人**，而是轻量的二次决策能力。
    LLM 只负责理解变化，最终排序仍由可解释算法完成。

    ## 请求参数

    | 字段 | 类型 | 必填 | 说明 |
    |------|------|------|------|
    | baseUserInput | string | 否 | 第一次饭局需求 |
    | selectedTags | array | 否 | 第一次选择的标签列表 |
    | decisionStyle | string | 否 | 决策风格，默认 balanced |
    | changeInput | string | 是 | 用户补充的临场变化或 what-if 问题 |
    | baseMealIntent | object | 否 | 上次 /api/decide 返回的 mealIntent |

    ## 响应字段说明

    | 字段 | 类型 | 说明 |
    |------|------|------|
    | replanType | string | 重规划类型："live_replan" / "what_if" |
    | baseMealIntent | object | 原始饭局画像 |
    | intentDelta | object | 解析出的意图变化 |
    | mergedMealIntent | object | 合并后的饭局画像 |
    | replanSummary | object | 重规划摘要（推荐是否变化 + 行动建议） |
    | decisionResult | object | 重新决策结果（复用 /api/decide 核心结构） |
    | dataDisclaimer | string | 数据合规声明 |

    **注意**：本接口基于合成数据，不声称真实判断真实商家。
    """
    # 将 selectedTags 统一 normalize
    normalized_tags = normalize_selected_tags(request.selectedTags) if request.selectedTags else []

    # 确定 decisionStyle
    decision_style = request.decisionStyle or "balanced"

    result = await replan_decide_async(
        base_user_input=request.baseUserInput,
        selected_tags=normalized_tags if normalized_tags else request.selectedTags,
        decision_style=decision_style,
        change_input=request.changeInput,
        base_meal_intent=request.baseMealIntent,
        restaurants=RESTAURANTS,
        base_decision_result=request.baseDecisionResult,
        current_restaurant_id=request.currentRestaurantId,
    )

    return result


# ============================================================
# 体检单店接口
# ============================================================

class DiagnoseRequest(BaseModel):
    """体检请求模型"""
    restaurantId: str = Field(
        description="餐厅ID，如 'r03'",
        examples=["r03"],
    )
    userInput: str = Field(
        default="",
        description="用户自然语言输入，如：'约会，不想排队，环境安静点'",
        examples=["约会，不想排队，环境安静点"],
    )
    selectedTags: List[Any] = Field(
        default=[],
        description=(
            "用户选择的标签列表，支持两种格式：\n"
            "旧格式（纯字符串）：['约会推荐', '不想排队']\n"
            "新格式（结构化对象）：[{\"group\": \"scene\", \"value\": \"date\", \"label\": \"约会\"}]"
        ),
        examples=[
            [{"group": "scene", "value": "date", "label": "约会"}],
        ],
    )


@app.post("/api/diagnose", tags=["体检"])
async def diagnose(request: DiagnoseRequest):
    """
    体检单店接口 — 分析指定餐厅与当前饭局的适配度。

    接收餐厅ID和用户需求，返回该餐厅的适配分析，包括：
    - fitScore：适配度评分（0-5，由 score_restaurant 计算）
    - suitableFor：适配维度列表
    - notSuitableFor：不适配维度列表
    - strengths：优势列表
    - risks：风险列表
    - waitAdvice：等位建议
    - dishAdvice：点菜建议
    - packageAdvice：套餐建议
    - finalAdvice：综合建议

    **注意**：本接口基于合成数据，不声称真实体检真实商家。
    """
    from services.intent_parser import parse_meal_intent

    # 查找餐厅
    restaurant = next((r for r in RESTAURANTS if r.get("id") == request.restaurantId), None)
    if not restaurant:
        return {"error": f"未找到ID为 '{request.restaurantId}' 的餐厅", "restaurantId": request.restaurantId}

    # 将 selectedTags 统一 normalize
    normalized_tags = normalize_selected_tags(request.selectedTags) if request.selectedTags else []

    # 解析饭局画像（复用 parse_meal_intent）
    meal_intent = parse_meal_intent(
        request.userInput,
        normalized_tags if normalized_tags else request.selectedTags,
    )

    # 体检（复用 score_restaurant + dish_advisor + reviewer）
    result = diagnose_restaurant(restaurant, meal_intent)

    return result


# ============================================================
# 静态文件服务（本地调试页面，非正式前端）
# ============================================================
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", tags=["页面"], include_in_schema=False)
async def root():
    """返回本地调试首页（正式前端由 NoCode 实现）"""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "API is running"}


@app.get("/debug", tags=["页面"], include_in_schema=False)
async def debug_page():
    """返回本地调试首页（正式前端由 NoCode 实现）"""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "API is running"}


# ============================================================
# 启动入口
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=int(os.environ.get("LOCAL_DEV_PORT", "8001")),
        reload=True,
    )
