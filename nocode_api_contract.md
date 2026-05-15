# 饭局决策 Copilot — NoCode 前端对接文档

> **版本**: v2.1  
> **最后更新**: 2026-05-09  
> **适用对象**: 美团 NoCode 前端开发团队  
> **定位**: 本文档为 NoCode 前端提供完整的接口契约，前端可直接基于此文档开始开发，无需等待后端变更。

---

## 一、接口列表

| 接口 | 方法 | 路径 | 说明 |
|------|------|------|------|
| 健康检查 | GET | `/api/health` | 检查后端服务是否运行 |
| 标签配置 | GET | `/api/tags` | 获取标签组配置，用于渲染多选标签 |
| 饭局决策 | POST | `/api/decide` | 主接口，提交用户输入和标签，返回完整决策结果 |
| 体检单店 | POST | `/api/diagnose` | 分析指定餐厅与当前饭局的适配度 |

**本地调试 Base URL**: `http://localhost:8001`

**正式对接 Base URL**:

```text
API_BASE_URL=https://your-api-domain.com
```

NoCode 在线页面不能直接访问 `localhost`，必须使用公网可访问的 HTTPS 后端地址。部署后请将 `API_BASE_URL` 替换为实际域名，并确保后端 CORS 允许 NoCode 页面所在域名。

接口地址统一写法：

```text
GET {API_BASE_URL}/api/health
GET {API_BASE_URL}/api/tags
POST {API_BASE_URL}/api/decide
```

---

## 二、GET /api/health

### 请求

无参数。

### 响应

```json
{
  "status": "ok",
  "message": "饭局决策 Copilot API is running (v2.0)"
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| status | string | 服务状态，"ok" 表示正常 |
| message | string | 状态消息，含版本号 |

---

## 三、GET /api/tags

### 请求

无参数。

### 响应

```json
{
  "tagGroups": [
    {
      "group": "scene",
      "title": "场景目的",
      "tags": [
        { "value": "solo", "label": "一个人吃" },
        { "value": "friends", "label": "朋友聚餐" },
        ...
      ]
    },
    ...
  ]
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| tagGroups | array | 标签组列表 |
| tagGroups[].group | string | 标签组标识，如 "scene"、"cuisine"、"taste" |
| tagGroups[].title | string | 标签组中文名，如 "场景目的"、"菜系"、"味道" |
| tagGroups[].tags | array | 标签列表 |
| tagGroups[].tags[].value | string | 标签值，传给 `/api/decide` 的 `selectedTags` 中使用 |
| tagGroups[].tags[].label | string | 标签中文显示名 |

### 前端使用方式

1. 调用此接口获取完整标签配置
2. 按 `tagGroups` 分组渲染多选标签组件
3. 用户选中的标签以 `selectedTags` 传给 `POST /api/decide`
4. 也可直接使用 `tag_config.json` 静态文件（内容与此接口一致）

---

## 四、POST /api/decide

### 请求体

```json
{
  "userInput": "今晚约会，预算150，不想排队，味道不能翻车",
  "selectedTags": [
    { "group": "scene", "value": "date", "label": "约会" },
    { "group": "price", "value": "budget_150", "label": "人均150以内" },
    { "group": "convenience", "value": "no_queue", "label": "不想排队" },
    { "group": "taste", "value": "taste_first", "label": "味道优先" }
  ],
  "decisionStyle": "safe"
}
```

### 请求字段说明

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| userInput | string | 否 | "" | 用户自然语言输入，如："今晚约会，预算150" |
| selectedTags | array | 否 | [] | 用户选择的标签列表，支持两种格式（见下文） |
| decisionStyle | string \| null | 否 | null | 决策风格，可选值：balanced / safe / taste_first / photo_first / budget_first / time_saving / group_compromise。不传时默认 balanced，也可从自然语言/标签自动推断 |

### selectedTags 支持的格式

**新格式（推荐，结构化对象）**：

```json
[
  { "group": "scene", "value": "date", "label": "约会" },
  { "group": "taste", "value": "taste_first", "label": "味道优先" }
]
```

**旧格式（兼容，纯字符串）**：

```json
["约会推荐", "不想排队", "不能难吃"]
```

**两种格式可混用**，后端会自动 normalize。NoCode 前端建议统一使用新格式。

旧格式映射关系示例：

| 旧标签 | 映射到 |
|--------|--------|
| "约会推荐" | `{ group: "scene", value: "date", label: "约会" }` |
| "不想排队" | `{ group: "convenience", value: "no_queue", label: "不想排队" }` |
| "不能难吃" | `{ group: "taste", value: "taste_baseline", label: "不能难吃" }` |
| "口味优先" | `{ group: "taste", value: "taste_first", label: "味道优先" }` |
| "性价比" | `{ group: "price", value: "value_for_money", label: "性价比高" }` |
| "拍照出片" | `{ group: "environment", value: "photo_friendly", label: "适合拍照" }` |

---

## 五、响应体完整字段说明

### 顶层字段

| 字段 | 类型 | 说明 |
|------|------|------|
| mealIntent | object | 饭局画像，解析用户输入后的结构化需求 |
| weightProfile | object | 动态权重，含 weights 和 explanations |
| platformRanking | array | 平台评分榜 Top 5 |
| decisionRanking | array | 饭局决策榜 Top 5 |
| topRecommendation | object | 首选推荐详情 |
| downgradedHighScoreShops | array | 被降级的高分店铺列表 |
| whyRankingChanged | string | 排序变化解释文本 |
| dishAdvice | object | 点菜建议 |
| planB | object \| null | 备选方案，无合适备选时为 null |
| decisionReview | object | 决策审查结果 |
| explanation | object | 全局决策解释 |
| llmExplanation | string \| null | LLM 增强解释文本（仅 full 模式，未使用时为 null） |
| llmUsed | boolean | LLM 是否真正被使用 |
| llmParsed | boolean | LLM 是否成功解析意图（llmUsed=true 且 llmUsedFor 包含 intent_parsing 时为 true） |
| aiMode | string | AI 模式标签："rule"、"llm_intent_only"、"llm_enhanced" |
| llmUsedFor | array | LLM 参与的步骤列表，如 ["intent_parsing", "review_signal_extraction"] |
| llmWarnings | array | LLM 产生的警告信息列表 |
| agentTrace | array | Agent 执行 trace，记录每一步中间结果 |
| downgradeSuggestions | array | 复核降级建议列表 |
| timing | object | 耗时统计 |
| dataDisclaimer | string | 数据合规声明 |
| counterfactualExplanations | array | 反事实解释列表，展示"如果偏好变化，推荐是否变化" |
| finalDecision | object | 纠结终结器：帮你拍板，含取舍分析和切换条件 |
| waitWorthAdvice | object | 等位建议：值不值得等，含建议等待上限 |
| evidenceCards | object | 证据卡片：结构化证据，提升推荐可信度 |
| decisionStyleApplied | object | 决策风格应用说明：当前风格调整了哪些权重 |
| groupCompromise | object | 多人折中推荐：多人饭局的共同约束、冲突点和折中策略 |
| decisionRoute | object | 备选路线：A/B/C 可执行路线，首选不可行时按触发条件切换 |
| groupFairnessLedger | object | 多人妥协账本：说明每类需求被保障了什么、妥协了什么 |
| actionTimeline | object | 行动时间线：把"选哪家、最多等多久、什么时候换"转成行动步骤 |
| constraintConflictAnalysis | object | 多约束冲突解释：说明哪些需求不可兼得、当前方案守住了什么、牺牲了什么 |

### mealIntent 饭局画像

| 字段 | 类型 | 说明 | 示例值 |
|------|------|------|--------|
| scene | string | 饭局场景 | "date" / "friends" / "solo" / "business" / "family" / "celebration" / "casual" / "late_night" |
| budgetMax | int \| null | 人均预算上限（元），未提预算时为 null | 150 |
| partySize | int | 用餐人数 | 2 |
| cuisinePreference | string[] | 菜系偏好 | ["中餐-川菜"] |
| dietConstraints | string[] | 饮食约束 | ["no_spicy"] |
| priorityAspects | string[] | 优先维度 | ["taste", "environment"] |
| toleratedWeaknesses | string[] | 容忍短板 | ["service"] |
| avoidRisks | string[] | 规避风险 | ["long_queue", "influencer_hype"] |
| waitToleranceMinutes | int \| null | 等位容忍时间（分钟），未提时为 null | 15 |
| distanceToleranceMinutes | int \| null | 距离容忍时间（分钟），未提时为 null | 25 |
| photoNeed | string | 拍照需求 | "none" / "nice_to_have" / "important" / "must" |
| riskTolerance | string | 风险容忍度 | "very_low" / "low" / "medium" / "high" |
| needsPlanB | boolean | 是否需要备选 | true |
| wantsLocal | boolean | 是否偏好本地小馆 | false |
| conflictPoints | string[] | 需求冲突点 | ["想吃川菜但有人不吃辣，建议选不辣的菜品或换菜系"] |
| distanceConcerned | boolean | 是否关心距离 | false |

### weightProfile 动态权重

| 字段 | 类型 | 说明 |
|------|------|------|
| weights | object | 各维度权重值，key 为维度标识，value 为权重数值 |
| explanations | array | 权重调整解释列表 |

**weights 对象的 key**：

| key | 中文含义 |
|-----|---------|
| platform_rating | 平台评分 |
| taste_score | 口味评分 |
| ingredient_score | 食材评分 |
| consistency_score | 稳定性评分 |
| environment_score | 环境评分 |
| service_score | 服务评分 |
| value_score | 性价比评分 |
| photo_social_score | 拍照社交评分 |
| waiting_risk | 等位风险 |
| distance_minutes | 距离远近 |
| influencer_hype_risk | 网红溢价风险 |
| prepared_food_risk | 预制菜风险 |
| recent_trend | 近期趋势 |
| budget_match | 预算匹配 |
| diet_constraint_match | 饮食约束匹配 |

**explanations 元素结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| reason | string | 调权原因，如 "您优先「味道」" |
| affected_weights | string[] | 受影响的权重维度中文名 |
| direction | string | 调整方向："boost" / "reduce" / "adjust" |

### restaurant 精简对象（排序榜中使用）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | string | 餐厅 ID |
| name | string | 餐厅名称 |
| cuisine | string | 菜系 |
| area | string | 商圈/位置 |
| avgPrice | int | 人均价格（元） |
| distanceMinutes | int | 距离（分钟） |
| platformRating | float | 平台评分 |
| reviewCount | int | 评论数 |
| tags | string[] | 标签列表 |
| tasteScore | float | 口味评分 |
| ingredientScore | float | 食材评分 |
| consistencyScore | float | 稳定性评分 |
| environmentScore | float | 环境评分 |
| serviceScore | float | 服务评分 |
| valueScore | float | 性价比评分 |
| photoSocialScore | float | 拍照社交评分 |
| waitingRisk | string | 等位风险等级："none" / "low" / "medium" / "high" / "extreme" |
| fakeReviewRisk | string | 刷评风险等级："none" / "low" / "medium" / "high" |
| influencerHypeRisk | string | 网红溢价风险等级："none" / "low" / "medium" / "high" |
| preparedFoodRisk | string | 预制菜风险等级："none" / "low" / "medium" / "high" |
| recentTrend | string | 近期趋势："rising" / "stable" / "declining" / "volatile" |

> **注意**：API 返回的 restaurant 对象已精简，不含 reviews、recommendedDishes、riskyDishes、packages、queueInfo 等大体积字段。如需这些字段，需扩展新接口。

### platformRanking / decisionRanking 排序项

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 精简后的餐厅对象 |
| rank | int | 排名 |
| score | float | 评分（平台分 / 决策分） |
| decisionScore | float | 决策分（仅 decisionRanking 包含） |
| scoreBreakdown | object | 各维度得分明细（仅 decisionRanking 包含） |
| boostReasons | array | 加分原因列表（仅 decisionRanking 包含） |
| penaltyReasons | array | 扣分原因列表（仅 decisionRanking 包含） |

**scoreBreakdown 示例**：

```json
{
  "base": 2.8,
  "taste": 0.5,
  "environment": 0.3,
  "service": 0.1,
  "value": 0.2,
  "budget_match": 0.3,
  "waiting": -0.1,
  "risk": -0.2
}
```

**boostReasons / penaltyReasons 元素结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| dimension | string | 维度标识 |
| description | string | 中文描述 |
| category | string | 分类："priority_boost" / "risk_penalty" / "budget_penalty" / "neutralInfo" / ... |
| constraint_level | string | 约束级别："hard" / "soft" / "info" |

### topRecommendation 首选推荐

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurantId | string | 餐厅 ID |
| restaurantName | string | 餐厅名称 |
| recommendationReasons | string[] | 推荐理由列表 |
| riskWarnings | string[] | 风险警告列表 |
| recentTrendSummary | string | 近期趋势摘要 |
| dishAdviceSummary | string | 点菜建议摘要 |
| intentMatchScore | int | 匹配度评分（百分制，0-100） |
| oneLiner | string | 一句话总结 |

### downgradedHighScoreShops 降级高分店

数组，每个元素结构：

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 精简后的餐厅对象 |
| platformRank | int | 平台评分榜排名 |
| decisionRank | int \| null | 决策榜排名（null 表示跌出 Top 5） |
| platformScore | float | 平台评分 |
| decisionScore | float | 决策分 |
| downgradeReasons | array | 降级原因列表 |

**downgradeReasons 元素结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| dimension | string | 维度标识 |
| description | string | 中文描述 |
| category | string | 分类 |

### dishAdvice 点菜建议

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurantId | string | 餐厅 ID |
| restaurantName | string | 餐厅名称 |
| recommendedDishes | array | 推荐菜品列表 |
| riskyDishes | array | 慎点菜品列表 |
| dietWarnings | string[] | 饮食约束风险提醒 |
| budgetCombo | object \| null | 预算内组合，无法组合时为 null |
| recommendedPackage | object \| null | 推荐套餐，无合适套餐时为 null |
| orderingStrategy | string | 点菜策略建议文本 |

**recommendedDishes / riskyDishes 元素结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| name | string | 菜品名称 |
| reason | string | 推荐理由 / 慎点原因 |
| referencePrice | int | 参考价格（元） |

**budgetCombo 结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| totalPrice | int | 组合总价（元） |
| dishes | string[] | 菜品名称列表 |
| suitPartySize | int | 适合用餐人数 |
| comment | string | 组合说明 |

**recommendedPackage 结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| name | string | 套餐名称 |
| price | int | 套餐价格（元） |
| reason | string | 推荐理由 |

### planB 备选方案

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 精简后的备选餐厅对象 |
| triggerConditions | string[] | 切换触发条件列表 |
| tradeOffSummary | string | 权衡说明 |
| constraintGuarantees | string[] | 硬约束保障说明 |

> 无合适备选时，`planB` 为 `null`。

### decisionReview 决策审查

| 字段 | 类型 | 说明 |
|------|------|------|
| passed | boolean | 审查是否全部通过 |
| checks | array | 检查项列表 |
| suggestions | string[] | 建议列表 |

**checks 元素结构**：

| 字段 | 类型 | 说明 |
|------|------|------|
| name | string | 检查项名称，如 "预算硬约束"、"等位硬约束"、"口味底线" 等 |
| passed | boolean | 是否通过 |
| detail | string | 检查详情描述 |

### explanation 全局决策解释

| 字段 | 类型 | 说明 |
|------|------|------|
| rankingLogicSummary | string | 排序逻辑摘要 |
| keyDifferencesFromPlatform | string[] | 与平台评分的关键差异列表 |
| overallAdvice | string | 总体建议 |

### agentTrace Agent 执行过程

数组，每个元素结构：

| 字段 | 类型 | 说明 |
|------|------|------|
| step | string | 步骤标识，如 "start"、"parse_intent"、"extract_signals"、"build_weights"、"score_and_rank"、"review_decision"、"dish_advice"、"plan_b"、"explanation"、"final_review" 等 |
| detail | string | 步骤详情描述 |
| timestamp | float | 时间戳 |
| usedTool | string | （新增）使用的 Agent 工具名，如 "IntentParsingTool"、"ScoringTool+RankingTool"、"ReviewTool" 等 |
| inputSummary | string | （新增）该步骤的输入摘要 |
| outputSummary | string | （新增）该步骤的输出摘要 |
| fallback | string | （新增）如果发生了 fallback，记录回退到什么（如 "rule"） |
| durationMs | int | （新增）该步骤耗时（毫秒），仅有 usedTool 的步骤才包含 |

> **向后兼容说明**：`usedTool`、`inputSummary`、`outputSummary`、`fallback`、`durationMs` 为新增字段，旧字段 `step`、`detail`、`timestamp` 保持不变。前端如已绑定旧字段无需修改。

可能还包含其他动态字段（如 source、scene、top_decision 等），用于调试。

### timing 耗时统计

| 字段 | 类型 | 说明 |
|------|------|------|
| totalMs | int | 总耗时（毫秒） |
| intentParsingMs | int | 画像解析耗时（毫秒） |
| rankingMs | int | 排序耗时（毫秒） |

---

## 六、NoCode 页面展示顺序

> **核心原则**：页面不是字段展示面板，而是用户决策流程。标题用用户语言，不用字段名。核心决策放第一屏，技术细节默认折叠。

### 展示顺序总览

| 序号 | 模块标题 | 绑定字段 | 默认状态 | 显示条件 |
|------|---------|---------|---------|---------|
| 1 | 输入需求 | `userInput` / `selectedTags` / `decisionStyle` | 展开 | 始终显示 |
| 2 | AI 理解了什么 | `mealIntent` / `llmUsedFor` / `llmParsed` | 展开 | 始终显示 |
| 3 | 帮你拍板 | `finalDecision` | 展开 | 始终显示 |
| 4 | 值不值得等 | `waitWorthAdvice` | 展开 | 有等位相关数据时 |
| 5 | 为什么选它 | `evidenceCards` | 展开 | 始终显示 |
| 6 | 点什么不踩雷 | `dishAdvice` | 展开 | 始终显示 |
| 7 | 不行就换这家 | `planB` | 展开 | `planB` 非 null 时 |
| 7.5 | 今晚路线 | `decisionRoute` | 展开 | `decisionRoute.primary.restaurantName` 非空时 |
| 7.6 | 接下来怎么做 | `actionTimeline` | 展开 | `actionTimeline.steps` 非空时 |
| 8 | 平台榜 vs 饭局榜 | `platformRanking` / `decisionRanking` | 展开 | 核心决策之后，不抢第一屏 |
| 9 | 如果偏好变了 | `counterfactualExplanations` | **默认折叠** | 有数据时 |
| 10 | 多人怎么折中 | `groupCompromise` | 展开 | `groupCompromise.enabled = true` 时，否则隐藏 |
| 10.5 | 大家各自让了什么 | `groupFairnessLedger` | 展开 | `groupFairnessLedger.enabled = true` 时，否则隐藏 |
| 11 | 高级解释 | `weightProfile` / `decisionReview` / `agentTrace` / raw JSON | **默认折叠** | 始终显示（折叠态） |
| 12 | 数据合规声明 | `dataDisclaimer` | 展开 | 始终显示（页面底部固定） |

---

### 1. 输入需求

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 文本输入框 | `userInput` | 用户自然语言输入 |
| 标签选择区 | `selectedTags` | 用户选择的标签列表，数据来源 `GET /api/tags` 的 `tagGroups` |
| 决策风格 | `decisionStyle` | 可选，下拉选择或标签切换 |

### 2. AI 理解了什么

> 展示系统对用户需求的理解结果，让用户确认"AI 听懂了"。

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 场景 | `mealIntent.scene` | 显示场景中文标签 |
| 最在意 | `mealIntent.priorityAspects` | 列表展示，如"口味、环境" |
| 不想遇到 | `mealIntent.avoidRisks` | 列表展示，如"排队、网红溢价" |
| 预算 | `mealIntent.budgetMax` | 为 null 时不显示或显示"未提" |
| 最多等 | `mealIntent.waitToleranceMinutes` | 为 null 时不显示或显示"未提" |
| 饮食限制 | `mealIntent.dietConstraints` | 列表展示，无则不显示 |
| AI 参与标识 | `llmUsedFor` / `llmParsed` | 包含 `intent_parsing` 或 `llmParsed = true` 时显示"✨ AI 已参与需求理解" |

### 3. 帮你拍板

> 这是整个页面最核心的模块，放在结果区第一屏最显眼位置。

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 首选餐厅 | `finalDecision.pick` | 含 restaurantId 和 restaurantName |
| 拍板一句话 | `finalDecision.decision` | 如"如果你不想继续纠结，直接选「XX」就行" |
| 为什么选它 | `finalDecision.whyThisOne` | 推荐理由列表 |
| 牺牲了什么 | `finalDecision.tradeOffs` | 取舍说明 |

### 4. 值不值得等

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 是否值得等 | `waitWorthAdvice.worthWaiting` | 布尔值，true 表示值得等 |
| 建议最多等 | `waitWorthAdvice.maxSuggestedWaitMinutes` | 建议等待上限（分钟） |
| 原因 | `waitWorthAdvice.reason` | 等位建议原因文本 |
| 换 Plan B 条件 | `waitWorthAdvice.switchToPlanBIf` | 如"如果等位超过 15 分钟，建议直接去「XX」" |

> 无等位相关数据时隐藏此模块。用户未提等待时，reason 中不会出现"超出容忍"措辞。

### 5. 为什么选它

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 推荐证据 | `evidenceCards.recommendationEvidence` | 绿色，说明"选它的理由" |
| 风险证据 | `evidenceCards.riskEvidence` | 红色/橙色，说明"要注意什么" |
| 等位证据 | `evidenceCards.waitingEvidence` | 说明"等位情况" |
| 预算证据 | `evidenceCards.budgetEvidence` | 说明"花了多少钱" |

> 每条证据为短句（≤ 60 字），空数组时不显示该类证据。推荐证据用绿色，风险证据用红色/橙色。

### 6. 点什么不踩雷

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 推荐菜品 | `dishAdvice.recommendedDishes` | 列表展示菜品名+理由+价格 |
| 慎点菜品 | `dishAdvice.riskyDishes` | 列表展示，警告色标识 |
| 点菜策略 | `dishAdvice.orderingStrategy` | 文本展示 |
| 推荐套餐 | `dishAdvice.recommendedPackage` | 卡片展示套餐名+价格+理由 |

### 7. 不行就换这家

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 备选餐厅 | `planB.restaurant` | 餐厅基本信息卡片 |
| 触发条件 | `planB.triggerConditions` | 列表展示"何时切换" |
| 权衡说明 | `planB.tradeOffSummary` | 文本展示 |
| 硬约束保障 | `planB.constraintGuarantees` | 列表展示 |

> 当 `planB` 为 `null` 时，隐藏该模块。

### 8. 平台榜 vs 饭局榜

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 平台评分榜 | `platformRanking` | 展示 Top 5 餐厅的平台排名 |
| 饭局决策榜 | `decisionRanking` | 展示 Top 5 餐厅的决策排名 |
| 排名变化标识 | 对比两榜中同一餐厅的 rank | 上升/下降/新上榜标识 |

> **位置**：放在核心决策模块之后，不抢第一屏。让用户先看"帮你拍板"，再看"为什么排名不一样"。

### 9. 如果偏好变了（默认折叠 🔽）

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 反事实场景列表 | `counterfactualExplanations` | 数组，每项代表一个"如果偏好变化"的场景 |
| 场景标题 | `counterfactualExplanations[].scenario` | 场景名称，如"如果你更重视味道" |
| 排名是否变化 | `counterfactualExplanations[].rankingChanged` | 布尔值 |
| 摘要 | `counterfactualExplanations[].summary` | 自然语言摘要 |

> **默认折叠**，点击展开。非核心决策模块，供感兴趣的用户探索。

### 10. 多人怎么折中

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 共同约束 | `groupCompromise.commonConstraints` | 所有人都必须满足的硬约束和强偏好 |
| 冲突点 | `groupCompromise.conflicts` | 不同人可能存在的分歧 |
| 折中策略 | `groupCompromise.strategy` | 在冲突存在时的"最大公约数"策略 |
| 谁可能需要妥协 | `groupCompromise.whoMayCompromise` | 可能需要让步的需求方 |

> **显示条件**：仅当 `groupCompromise.enabled = true` 时展示，否则完全隐藏。

### 11. 高级解释（默认折叠 🔽）

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 权重条形图 | `weightProfile.weights` | 可视化各维度权重 |
| 调权说明 | `weightProfile.explanations` | 列表展示每条调权原因和方向 |
| 决策风格 | `decisionStyleApplied.label` | 风格中文标签 |
| 风格调权 | `decisionStyleApplied.weightAdjustments` | 当前风格调整了哪些权重 |
| 审查结果 | `decisionReview.passed` | 全部通过显示绿色✓，否则显示警告 |
| 检查项列表 | `decisionReview.checks` | 逐项展示名称、是否通过、详情 |
| 降级建议 | `downgradeSuggestions` | 复核不通过时的建议 |
| 高分被降权 | `downgradedHighScoreShops` | 每项展示餐厅名、平台排名 vs 决策排名 |
| 排序变化解释 | `whyRankingChanged` | 完整文本展示 |
| AI 模式标签 | `aiMode` | "规则模式"/"LLM 意图增强"/"LLM 全面增强" |
| LLM 参与步骤 | `llmUsedFor` | 列表展示 LLM 参与了哪些步骤 |
| LLM 增强解释 | `llmExplanation` | 如有值，显示 LLM 生成的解释文本 |
| LLM 警告 | `llmWarnings` | 如有值，显示警告信息 |
| Agent 执行过程 | `agentTrace` | 步骤列表，含 usedTool / durationMs / fallback |
| 原始 JSON | — | 完整响应体 JSON |

> **全部默认折叠**，点击展开。避免第一屏出现大段 JSON 或技术细节。

---

### 数据合规声明

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 合规声明 | `dataDisclaimer` | 页面底部固定展示，不可省略 |

完整文案：

> ⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、用户授权反馈和真实时间序列数据。

### 子结构参考（供前端开发查阅）

> 以下为各模块的 JSON 子结构定义，与第五节字段说明一致，仅供前端开发参考。

#### counterfactualExplanations 子结构

```json
{
  "counterfactualExplanations": [
    {
      "scenario": "如果你更重视味道",
      "changedIntent": {
        "priorityAspectsAdded": ["consistency", "ingredient", "taste"]
      },
      "topRestaurantBefore": { "id": "", "name": "", "score": 0 },
      "topRestaurantAfter": { "id": "", "name": "", "score": 0 },
      "rankingChanged": true,
      "summary": "如果你更重视味道，权重最高的维度变为...",
      "keyReason": "因为口味和食材权重上升，评分体系重新计算后排名发生了变化",
      "top3After": [
        { "id": "", "name": "", "score": 0 }
      ]
    }
  ]
}
```

#### finalDecision 子结构

```json
{
  "finalDecision": {
    "pick": {
      "restaurantId": "r03",
      "restaurantName": "老院子私房菜"
    },
    "decision": "如果你不想继续纠结，这顿约会直接选「老院子私房菜」就行。",
    "whyThisOne": [
      "环境评分突出",
      "口味在您优先维度表现好"
    ],
    "tradeOffs": [
      "不在意性价比，所以性价比方面可能不是最好的"
    ],
    "whenToSwitchToPlanB": [
      "如果 老院子私房菜 现场等待超过 15 分钟"
    ]
  }
}
```

#### waitWorthAdvice 子结构

```json
{
  "waitWorthAdvice": {
    "worthWaiting": true,
    "maxSuggestedWaitMinutes": 15,
    "reason": "这家在你最在意的环境方面表现突出，值得等",
    "switchToPlanBIf": "如果等位超过 15 分钟，建议直接去「川味观」"
  }
}
```

#### evidenceCards 子结构

```json
{
  "evidenceCards": {
    "recommendationEvidence": [
      "环境评分突出，适合约会场景",
      "人均在您预算范围内"
    ],
    "riskEvidence": [
      "等位风险较高"
    ],
    "dishEvidence": [
      "推荐「老院子招牌鸡」",
      "慎点「酸辣土豆丝」"
    ],
    "waitingEvidence": [
      "建议最多等 15 分钟",
      "如果现场等待超过 15 分钟"
    ],
    "budgetEvidence": [
      "人均 128 元，在你的 150 元预算内"
    ]
  }
}
```

#### decisionStyleApplied 子结构

```json
{
  "decisionStyleApplied": {
    "style": "safe",
    "label": "稳妥少踩雷",
    "weightAdjustments": [
      "提高菜品稳定性",
      "提高低等待权重",
      "降低网红溢价风险"
    ]
  }
}
```

#### decisionStyle 请求字段说明

| 值 | 标签 | 说明 |
|------|------|------|
| balanced | 均衡 | 默认，不调权 |
| safe | 稳妥少踩雷 | 提高稳定性/低等待，降低网红溢价风险 |
| taste_first | 味道优先 | 提高口味/食材，降低环境/拍照 |
| photo_first | 出片优先 | 提高拍照/环境，降低性价比 |
| budget_first | 性价比优先 | 提高性价比/预算匹配，降低环境/拍照 |
| time_saving | 省时间 | 提高低等待/近距离，降低环境/拍照 |
| group_compromise | 多人折中 | 提高预算匹配/饮食约束/稳定性 |

> **优先级说明**：请求体中显式传入的 `decisionStyle` 优先级最高；如果未传，系统会从自然语言和 selectedTags 中的 style 组标签自动推断；如果都无明确风格表达，默认 balanced。

#### groupCompromise 子结构

```json
{
  "groupCompromise": {
    "enabled": true,
    "commonConstraints": [
      "全员不吃辣",
      "人均不超过100元",
      "避免排队"
    ],
    "conflicts": [
      "有人不吃辣但选了辣味菜系，需要兼顾",
      "拍照出片需求和较低预算可能难以同时满足"
    ],
    "strategy": "先确保不吃辣的硬约束满足；预算较紧，优先选性价比高的；点菜时分开点辣和不辣的菜，照顾不同口味",
    "whoMayCompromise": [
      "不吃辣的人：需要在辣味菜系中选不辣的菜品",
      "想拍照的人：在低预算下可能需要降低对出片效果的期待"
    ]
  }
}
```

> **触发条件**：当 `mealIntent.partySize > 2`，或场景为 `family`/`friends`，或 `conflictPoints` 中包含多人相关关键词时，`enabled` 自动设为 true。非多人场景下 `enabled` 为 false。


---

## 七、Loading 状态展示

### 调用 `/api/decide` 期间

1. **主区域**：显示骨架屏或加载动画
2. **输入区**：禁用提交按钮，防止重复提交
3. **建议文案**："正在为您分析饭局需求..."
4. **超时处理**：如请求超过 30 秒，显示"决策耗时较长，请稍候"提示

### 调用 `/api/tags` 期间

标签区显示骨架屏，标签未加载完成时提交按钮禁用

---

## 八、Error 状态展示

### 网络错误

```
❌ 网络连接失败，请检查网络后重试
[重试按钮]
```

### 后端 4xx 错误

```
❌ 请求参数有误：{error message}
```

### 后端 5xx 错误

```
❌ 服务暂时不可用，请稍后重试
[重试按钮]
```

### 空结果

当 `decisionRanking` 为空数组时：

```
😅 未找到符合您需求的餐厅，请尝试调整标签或输入
```

---

## 九、LLM Fallback 展示

### 规则模式（llmUsed = false, aiMode = "rule"）

- `aiMode` 显示 "规则模式"
- 无需展示 LLM 相关信息
- `llmExplanation` 为 null，不展示

### LLM 意图增强模式（llmUsed = true, aiMode = "llm_intent_only"）

- `aiMode` 显示 "LLM 意图增强"
- `llmUsedFor` 显示 LLM 参与的步骤，如 ["intent_parsing"]
- `llmExplanation` 为 null（intent_only 模式不生成 LLM 解释）
- 如 `llmWarnings` 非空，显示警告信息

### LLM 全面增强模式（llmUsed = true, aiMode = "llm_enhanced"）

- `aiMode` 显示 "LLM 全面增强"
- `llmUsedFor` 显示 LLM 参与的步骤，如 ["intent_parsing", "review_signal_extraction", "explanation_generation"]
- `llmExplanation` 可能有值（LLM 生成的补充解释），如为 null 则不展示
- 如 `llmWarnings` 非空，显示警告信息

### LLM 降级场景

当 LLM 调用失败回退到规则时，`llmWarnings` 会包含降级原因。前端可显示：

```
⚠️ AI 增强服务暂不可用，已回退到规则模式，结果仍然可靠
```

### LLM 增强解释

当 `llmExplanation` 有值时，可在排序解释区域额外展示：

```
🤖 AI 补充分析：{llmExplanation}
```

---

## 十、数据合规声明展示

### 位置

页面底部固定区域，每个结果页面都必须展示。

### 样式建议

- 浅灰色背景
- 小号字体
- ⚠️ 图标 + 完整文案
- 不可关闭、不可省略

### 文案（来自 `dataDisclaimer` 字段）

> ⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、用户授权反馈和真实时间序列数据。

---

## 十一、字段稳定性承诺

以下字段名已稳定，**未来不会再改名**，NoCode 前端可放心绑定：

| 字段 | 说明 |
|------|------|
| mealIntent | 饭局画像 |
| weightProfile | 动态权重 |
| platformRanking | 平台评分榜 |
| decisionRanking | 饭局决策榜 |
| topRecommendation | 首选推荐 |
| downgradedHighScoreShops | 降级高分店 |
| whyRankingChanged | 排序变化解释 |
| dishAdvice | 点菜建议 |
| planB | 备选方案 |
| decisionReview | 决策审查 |
| explanation | 全局解释 |
| llmExplanation | LLM 增强解释 |
| llmUsed | LLM 是否使用 |
| llmParsed | LLM 是否成功解析意图 |
| aiMode | AI 模式标签 |
| llmUsedFor | LLM 参与步骤 |
| llmWarnings | LLM 警告 |
| agentTrace | Agent 执行过程 |
| downgradeSuggestions | 降级建议 |
| dataDisclaimer | 合规声明 |
| timing | 耗时统计 |
| counterfactualExplanations | 反事实解释 |
| finalDecision | 纠结终结器 |
| waitWorthAdvice | 等位建议 |
| evidenceCards | 证据卡片 |
| decisionStyleApplied | 决策风格应用说明 |
| groupCompromise | 多人折中推荐 |
| decisionRoute | 备选路线 |
| groupFairnessLedger | 多人妥协账本 |
| actionTimeline | 行动时间线 |

---

## 十二、注意事项

1. **所有数据为合成虚构数据**，不代表真实消费建议
2. **restaurant 对象已精简**，不含 reviews、recommendedDishes、riskyDishes、packages、queueInfo 等大体积字段
3. **selectedTags 新旧格式兼容**，但 NoCode 前端建议统一使用新格式 `{group, value, label}`
4. **planB 可为 null**，前端需做 null 判断
5. **llmExplanation 可为 null**，仅在 full 模式下有值
6. **agentTrace 默认折叠**，避免信息过载。新增的 usedTool/inputSummary/outputSummary/fallback/durationMs 字段仅在展开时显示
7. **dataDisclaimer 必须展示**，不可省略
8. **restaurant 各风险字段**取值范围为："none" / "low" / "medium" / "high" / "extreme"（仅 waitingRisk 有 extreme）
9. **recentTrend 取值范围**："rising" / "stable" / "declining" / "volatile"
10. **intentMatchScore 为百分制**（0-100），由 decisionScore 映射而来

---

## 十三、POST /api/diagnose — 体检单店

> **新增接口**：与 `/api/decide` 完全独立，不影响已有接口和字段。

### 定位

针对指定餐厅，基于用户饭局画像生成适配分析。回答"这家店适不适合我这次饭局"。

**注意**：本接口基于合成数据，不声称真实体检真实商家。

### 请求

```json
{
  "restaurantId": "r03",
  "userInput": "约会，不想排队，环境安静点",
  "selectedTags": []
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| restaurantId | string | 是 | 餐厅ID，来自 restaurants.json 的 id 字段 |
| userInput | string | 否 | 用户自然语言输入 |
| selectedTags | array | 否 | 用户选择的标签列表，格式与 /api/decide 相同 |

### 响应

```json
{
  "restaurant": {},
  "mealIntent": {},
  "fitScore": 3.45,
  "suitableFor": [],
  "notSuitableFor": [],
  "strengths": [],
  "risks": [],
  "waitAdvice": "",
  "dishAdvice": {},
  "packageAdvice": {},
  "finalAdvice": "",
  "dataDisclaimer": ""
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 精简后的餐厅信息（不含 reviews 等大体积字段） |
| mealIntent | object | 饭局画像（由 parse_meal_intent 生成） |
| fitScore | float | 适配度评分（0-5，由 score_restaurant 统一算法计算） |
| suitableFor | string[] | 适配维度列表，基于评分和权重变化 |
| notSuitableFor | string[] | 不适配维度列表，基于评分和约束检查 |
| strengths | string[] | 优势列表（全维度高分项） |
| risks | string[] | 风险列表（等位/网红溢价/预制菜/刷评风险） |
| waitAdvice | string | 等位建议（基于餐厅 waitingRisk 和用户 waitToleranceMinutes） |
| dishAdvice | object | 点菜建议（复用 dish_advisor，含推荐菜/慎点菜/饮食提醒/点菜策略） |
| packageAdvice | object | 套餐推荐（来自 dish_advisor 的 recommendedPackage） |
| finalAdvice | string | 综合建议（基于适配度/硬约束/风险/优势生成，非固定文案） |
| dataDisclaimer | string | 数据合规声明 |

### dishAdvice 子结构

```json
{
  "recommendedDishes": [{"name": "", "reason": ""}],
  "riskyDishes": [{"name": "", "reason": ""}],
  "dietWarnings": [],
  "orderingStrategy": ""
}
```

### NoCode 展示建议

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 餐厅名 | `restaurant.name` | 标题 |
| 适配度评分 | `fitScore` | 可转为百分制显示（fitScore / 5 * 100） |
| 适配标签 | `suitableFor` | 绿色标签列表 |
| 不适配标签 | `notSuitableFor` | 红色标签列表 |
| 优势 | `strengths` | 蓝色标签列表 |
| 风险 | `risks` | 橙色警告列表 |
| 等位建议 | `waitAdvice` | 文本展示 |
| 推荐菜 | `dishAdvice.recommendedDishes` | 列表，展示 name + reason |
| 慎点菜 | `dishAdvice.riskyDishes` | 列表，展示 name + reason |
| 综合建议 | `finalAdvice` | 文本展示，可高亮关键信息 |
| 合规声明 | `dataDisclaimer` | 页面底部固定展示 |

---

## 十四、POST /api/replan — 二次决策 / 重新判断

> **新增接口**：与 `/api/decide` 完全独立，不影响已有接口和字段。

### 定位

让用户在第一次获得决策结果后，可以继续补一句变化或 what-if 问题，系统将这句话解析成 intentDelta，合并到原 mealIntent，再复用现有评分和拍板链路重新决策。

**这不是开放式聊天机器人**，而是轻量的二次决策能力。LLM 只负责理解变化，最终排序仍由可解释算法完成。

### 请求

```json
{
  "baseUserInput": "约会，不想排队，环境安静点，味道不能翻车",
  "selectedTags": [],
  "decisionStyle": "balanced",
  "changeInput": "到了发现要排 50 分钟",
  "baseMealIntent": null
}
```

|| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| baseUserInput | string | 否 | 第一次饭局需求 |
| selectedTags | array | 否 | 第一次选择的标签列表，格式与 `/api/decide` 相同 |
| decisionStyle | string \| null | 否 | 决策风格，默认 balanced，可选值同 `/api/decide` |
| changeInput | string | 是 | 用户补充的临场变化或 what-if 问题 |
| baseMealIntent | object \| null | 否 | 上次 `/api/decide` 返回的 mealIntent，不传则后端重新解析 |

### 响应

```json
{
  "replanType": "live_replan",
  "baseMealIntent": {},
  "intentDelta": {},
  "mergedMealIntent": {},
  "replanSummary": {
    "rankingChanged": true,
    "beforePick": { "restaurantId": "", "restaurantName": "" },
    "afterPick": { "restaurantId": "", "restaurantName": "" },
    "whyChanged": [],
    "actionAdvice": ""
  },
  "decisionResult": {},
  "dataDisclaimer": ""
}
```

### 响应字段说明

|| 字段 | 类型 | 说明 |
|------|------|------|
| replanType | string | 重规划类型："live_replan" / "what_if" |
| baseMealIntent | object | 原始饭局画像 |
| intentDelta | object | 解析出的意图变化（详见下方子结构） |
| mergedMealIntent | object | 合并后的饭局画像（与 mealIntent schema 一致） |
| replanSummary | object | 重规划摘要（推荐是否变化 + 行动建议） |
| decisionResult | object | 重新决策结果（复用 `/api/decide` 核心结构） |
| dataDisclaimer | string | 数据合规声明 |

### replanType 说明

| 值 | 含义 | 示例 |
|------|------|------|
| live_replan | 真实情况变化 | "到了发现要排50分钟" "朋友临时说不吃辣" "下雨了不想走远" |
| what_if | 假设追问 | "如果预算提高到200呢" "如果不考虑拍照呢" "如果愿意多等20分钟呢" |

**区分原则**：含"到了发现""现在""临时""突然""排了/等了"等 → live_replan；含"如果""假如""要是""能不能"等 → what_if。

### intentDelta 子结构

```json
{
  "type": "live_replan",
  "changedFields": {
    "waitToleranceMinutes": 15,
    "_addAvoidRisks": ["long_queue"]
  },
  "addedConstraints": ["现场等待过长"],
  "relaxedConstraints": [],
  "explanation": "现场等待约 50 分钟，已强化等位风险规避"
}
```

|| 字段 | 类型 | 说明 |
|------|------|------|
| type | string | "live_replan" / "what_if" |
| changedFields | object | 变化的字段，key 为 mealIntent 字段名，value 为新值；以 `_add` / `_remove` 前缀表示列表追加/移除 |
| addedConstraints | string[] | 新增的约束说明（人类可读） |
| relaxedConstraints | string[] | 放宽的约束说明（人类可读） |
| explanation | string | 变化解释（人类可读） |

### replanSummary 子结构

```json
{
  "rankingChanged": true,
  "beforePick": { "restaurantId": "R001", "restaurantName": "翠园私房菜" },
  "afterPick": { "restaurantId": "R005", "restaurantName": "老北京涮肉" },
  "whyChanged": [
    "现场等待约 50 分钟，已强化等位风险规避",
    "推荐从「翠园私房菜」变为「老北京涮肉」"
  ],
  "actionAdvice": "建议改选「老北京涮肉」；建议最多等 15 分钟；如果情况再变，备选「隐泉日式料理」"
}
```

|| 字段 | 类型 | 说明 |
|------|------|------|
| rankingChanged | boolean | 首选推荐是否发生变化 |
| beforePick | object | 变化前的首选餐厅，含 restaurantId 和 restaurantName |
| afterPick | object | 变化后的首选餐厅，含 restaurantId 和 restaurantName |
| whyChanged | string[] | 变化原因列表 |
| actionAdvice | string | 行动建议（必须是用户可执行的，不是技术说明） |

### decisionResult 结构

复用 `/api/decide` 的核心返回结构，至少包含：

| 字段 | 说明 |
|------|------|
| mealIntent | 合并后的饭局画像 |
| finalDecision | 新的拍板建议 |
| waitWorthAdvice | 新的等待建议 |
| evidenceCards | 新的证据卡片 |
| dishAdvice | 新的点菜建议 |
| planB | 新的备选方案 |
| decisionRanking | 新的决策榜 |
| topRecommendation | 新的首选推荐 |
| groupCompromise | 新的多人折中（如适用） |
| dataDisclaimer | 合规声明 |

### NoCode 展示建议

页面建议在主结果页下方增加一个轻量输入区：

**模块标题**："计划有变？我重新帮你判断"

**副标题**："排队变久、预算变化、朋友临时加需求，都可以补一句，系统会重新生成饭局画像并给出新的拍板建议。"

**输入框 placeholder**："比如：到了发现要排50分钟 / 如果预算提高到200呢 / 多了一个不吃辣的人"

**按钮文案**："重新判断"

**示例按钮**：
- 排队要50分钟
- 预算提高到200
- 只看味道不看拍照
- 多了一个不吃辣的人

**结果区标题**："重新判断结果"

**展示结果**：

| 序号 | 展示内容 | 绑定字段 |
|------|---------|---------|
| 1 | 系统理解的变化 | `intentDelta.explanation` / `intentDelta.addedConstraints` |
| 2 | 推荐是否改变 | `replanSummary.rankingChanged` + `beforePick` / `afterPick` |
| 3 | 新的拍板建议 | `decisionResult.finalDecision.decision` |
| 4 | 为什么变了 | `replanSummary.whyChanged` |
| 5 | 新的等待建议 | `decisionResult.waitWorthAdvice` |
| 6 | 新的 Plan B | `decisionResult.planB` |

**注意**：
- 不要替代主决策结果，这是主决策之后的增强模块
- NoCode 可以先用 `mock_replan_response.json` 静态文件展示，后续再接 `/api/replan`
- 不影响已有 `/api/decide` 页面绑定


---

## 十五、行动闭环增强字段说明

> **v2.1 新增**：以下三个字段让饭局决策 Copilot 不只给推荐结果，而是给用户一条可执行的饭局行动路径。

### decisionRoute — 今晚路线

> 展示位置：放在"不行就换这家"（planB）之后。标题用"今晚路线"。

#### 子结构

```json
{
  "decisionRoute": {
    "primary": {
      "restaurantId": "r03",
      "restaurantName": "老院子私房菜",
      "reason": "综合适配度最高"
    },
    "fallbacks": [
      {
        "level": "B",
        "restaurant": {
          "id": "r05",
          "name": "川味观",
          "cuisine": "中餐-川菜",
          "avgPrice": 98,
          "distanceMinutes": 15
        },
        "trigger": "首选等待超过 15 分钟",
        "tradeOff": "综合评分略低，但硬约束风险更小",
        "bestFor": "适合「等位时间短、距离近」的情况"
      },
      {
        "level": "C",
        "restaurant": {
          "id": "r08",
          "name": "隐泉日式料理",
          "cuisine": "日料",
          "avgPrice": 168,
          "distanceMinutes": 25
        },
        "trigger": "B 店也满座或距离过远",
        "tradeOff": "排名靠后，综合适配度不如首选",
        "bestFor": "适合「几乎不用等」的情况"
      }
    ],
    "routeSummary": "首选「老院子私房菜」→ 首选等位过长或不满足约束时去「川味观」→ B 店也不行时去「隐泉日式料理」",
    "dataNote": "基于 demo 合成数据生成，仅用于产品逻辑验证。"
  }
}
```

#### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| primary | object | 首选路线 A，含 restaurantId、restaurantName、reason |
| fallbacks | array | 备选路线列表（B、C），每项含 level、restaurant、trigger、tradeOff、bestFor |
| fallbacks[].level | string | 备选级别："B" / "C" |
| fallbacks[].restaurant | object | 精简后的餐厅对象（id、name、cuisine、avgPrice、distanceMinutes） |
| fallbacks[].trigger | string | 触发切换到该备选的具体条件 |
| fallbacks[].tradeOff | string | 该备选相对于首选的取舍说明 |
| fallbacks[].bestFor | string | 该备选最适合的场景 |
| routeSummary | string | 路线摘要文本 |
| dataNote | string | 数据合规说明 |

#### NoCode 展示建议

- **标题**："今晚路线"
- **展示方式**：纵向流程图，A → B → C，每级之间用箭头+触发条件连接
- **A 首选**：蓝色标签 + 餐厅名 + 推荐原因
- **B 备选**：灰色标签 + 餐厅名 + 触发条件 + 取舍说明
- **C 备选**：黄色标签 + 餐厅名 + 触发条件 + 取舍说明
- **不要放到 raw JSON 区域**

---

### groupFairnessLedger — 大家各自让了什么

> 展示位置：放在"多人怎么折中"（groupCompromise）之后。标题用"大家各自让了什么"。
> **显示条件**：仅当 `groupFairnessLedger.enabled = true` 时展示，否则完全隐藏。

#### 子结构

```json
{
  "groupFairnessLedger": {
    "enabled": true,
    "summary": "1 类需求有中等程度让步；共保障 3 项核心需求，2 项偏好需要让步",
    "stakeholders": [
      {
        "role": "不吃辣的人",
        "protectedNeeds": ["不吃辣的菜品选择"],
        "compromises": ["菜系选择范围受限，可能无法去最想吃的店"],
        "impactLevel": "medium",
        "explanation": "硬约束已被优先保障，但在菜系选择上可能需要让步"
      },
      {
        "role": "想拍照的人",
        "protectedNeeds": ["出片效果基本满足"],
        "compromises": ["低预算下拍照体验可能打折扣"],
        "impactLevel": "medium",
        "explanation": "拍照需求作为软偏好，在硬约束和核心维度之后考虑"
      }
    ],
    "fairnessNote": "折中原则：硬约束（饮食安全、预算上限）优先保障，软偏好（口味、拍照、环境）之间做折中。"
  }
}
```

#### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| enabled | boolean | 是否启用（仅多人场景为 true） |
| summary | string | 摘要文本 |
| stakeholders | array | 利益相关方列表 |
| stakeholders[].role | string | 角色名称，如"不吃辣的人""想拍照的人" |
| stakeholders[].protectedNeeds | string[] | 被保障的需求列表 |
| stakeholders[].compromises | string[] | 需要让步的列表 |
| stakeholders[].impactLevel | string | 影响等级："low" / "medium" / "high" |
| stakeholders[].explanation | string | 该角色的解释说明 |
| fairnessNote | string | 公平原则说明 |

#### NoCode 展示建议

- **标题**："大家各自让了什么"
- **展示方式**：卡片列表，每类角色一张卡片
- **角色名** + **影响等级徽章**（轻微=绿色，中等=黄色，明显=红色）
- **保障了**：绿色列表
- **让步了**：黄色/橙色列表
- **公平说明**：底部蓝色提示框
- **非多人场景不展示此模块**
- **不要放到 raw JSON 区域**

---

### actionTimeline — 接下来怎么做

> 展示位置：放在"帮你拍板"（finalDecision）之后。标题用"接下来怎么做"。

#### 子结构

```json
{
  "actionTimeline": {
    "summary": "约 20 分钟到「老院子私房菜」 → 最多等 15 分钟 → 超限则切换「川味观」",
    "steps": [
      {
        "label": "现在出发",
        "timeOffsetMinutes": 0,
        "action": "出发去「老院子私房菜」",
        "target": "老院子私房菜"
      },
      {
        "label": "预计到店",
        "timeOffsetMinutes": 20,
        "action": "约 20 分钟后到店，确认等位",
        "target": "老院子私房菜"
      },
      {
        "label": "等待上限",
        "timeOffsetMinutes": 15,
        "action": "最多等 15 分钟，超过则切换到「川味观」",
        "target": "川味观"
      },
      {
        "label": "切换备选",
        "timeOffsetMinutes": 20,
        "action": "切换到「川味观」（已超过 15 分钟等待上限）",
        "target": "川味观"
      }
    ],
    "cta": "建议出发前先查看排队/取号状态；到店后如果等待超过上限，直接切换备选路线",
    "dataNote": "基于 demo 合成距离和等待风险估算，不代表真实排队时间。"
  }
}
```

#### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| summary | string | 时间线摘要 |
| steps | array | 行动步骤列表 |
| steps[].label | string | 步骤标签，如"现在出发""预计到店""等待上限" |
| steps[].timeOffsetMinutes | int | 相对时间偏移（分钟），0 表示"现在" |
| steps[].action | string | 具体行动描述 |
| steps[].target | string | 目标餐厅名（可为空） |
| cta | string | 行动号召建议 |
| dataNote | string | 数据合规说明 |

#### NoCode 展示建议

- **标题**："接下来怎么做"
- **展示方式**：纵向时间线，圆点+连线+文字
- **时间偏移**：显示"现在"或"约 X 分钟后"，不要显示具体时钟时间
- **CTA**：底部黄色提示框
- **dataNote**：底部灰色小字
- **不要放到 raw JSON 区域**

---

### replan decisionResult 新增字段

`/api/replan` 的 `decisionResult` 中也包含上述三个字段：

- `decisionRoute`：今晚路线
- `groupFairnessLedger`：大家各自让了什么
- `actionTimeline`：接下来怎么做

NoCode 在 replan 结果区也应展示这三个字段，展示方式与主决策相同。
## /api/replan 二次决策接口

`/api/replan` 用于用户第一次拿到 `/api/decide` 结果后补充现场变化或 what-if 假设。它不是开放式聊天接口，而是结构化二次决策接口。

后端会优先使用 LLM 解析“第二轮变化”相对于上一轮 `baseMealIntent` 的 delta operations，例如 `remove_constraint dietConstraints no_spicy`、`replace_value budgetMax 200`、`mark_unavailable plan_b`。LLM 只负责解析变化，不直接输出推荐餐厅，也不决定 ranking。

### 请求体

```json
{
  "baseUserInput": "约会，不想排队，环境安静点",
  "selectedTags": [],
  "decisionStyle": "balanced",
  "changeInput": "排队要五十分钟",
  "baseMealIntent": {},
  "baseDecisionResult": {},
  "currentRestaurantId": null
}
```

NoCode 页面必须在第一次调用 `/api/decide` 后保存完整响应，并在调用 `/api/replan` 时传入 `baseMealIntent` 和 `baseDecisionResult`。这样后端才能理解“可以吃辣了”“这家满了”“Plan B 也满了”这类依赖上下文的表达。

字段说明：

| 字段 | 是否必填 | 说明 |
|------|----------|------|
| baseUserInput | 建议传 | 第一轮用户输入，用于缺少 baseMealIntent 时兜底 |
| selectedTags | 建议传 | 第一轮标签，格式保持 `/api/decide` 的 selectedTags 不变 |
| changeInput | 必填 | 用户第二轮补充变化 |
| baseMealIntent | 强烈建议 | 第一轮 `/api/decide.mealIntent`，用于识别相对变化 |
| baseDecisionResult | 强烈建议 | 第一轮 `/api/decide` 完整响应，用于识别当前首选、Plan B、C 备选 |
| currentRestaurantId | 可选 | 前端明确知道用户当前正在看的餐厅时传入 |

### 响应体

```json
{
  "replanType": "live_replan",
  "event": {},
  "affectedTarget": {},
  "intentDelta": {
    "replanType": "constraint_update",
    "confidence": 0.85,
    "operations": [
      {
        "op": "remove_constraint",
        "field": "dietConstraints",
        "value": "no_spicy",
        "oldValue": "no_spicy",
        "reason": "用户表示现在可以吃辣，说明上一轮的不吃辣约束被放宽"
      }
    ],
    "affectedTarget": {
      "targetType": "user_preferences",
      "restaurantId": null,
      "restaurantName": null,
      "reason": "该变化影响用户饮食约束，而不是某个具体餐厅"
    },
    "explanation": "用户放宽了不吃辣约束，应重新评估可选餐厅和菜品。"
  },
  "operations": [],
  "appliedOperations": [],
  "temporaryAdjustments": {},
  "baseMealIntent": {},
  "mergedMealIntent": {},
  "replanSummary": {},
  "decisionResult": {},
  "llmUsed": true,
  "llmUsedFor": ["replan_delta_parsing"],
  "llmWarnings": [],
  "dataDisclaimer": ""
}
```

### NoCode 展示建议

- 展示 `event.normalizedMeaning`：系统理解的变化。
- 展示 `intentDelta.operations`：用户到底新增、移除、放宽或替换了什么。
- 展示 `affectedTarget.restaurantName` 或 `affectedTarget.targetType`：变化影响谁。
- 展示 `replanSummary.rankingChanged`、`beforePick`、`afterPick`：推荐是否改变。
- 展示 `replanSummary.actionAdvice`：新的行动建议。
- 展示 `decisionResult.finalDecision`、`decisionRoute`、`planB`、`actionTimeline`：新的拍板、路线和备选。

注意：本接口不代表真实排队预测，不接真实导航，不判断真实商家好坏；所有结论基于 demo 合成数据和产品逻辑验证。
## constraintConflictAnalysis — 哪些需求不可兼得

展示建议：放在“为什么选它”或“这次主要取舍”之后，默认可展开，不要把完整 JSON 直接铺给用户。

字段结构：

```json
{
  "constraintConflictAnalysis": {
    "hasConflict": true,
    "summary": "",
    "conflicts": [
      {
        "conflictType": "budget_vs_environment",
        "userConflict": "",
        "whyConflictExists": "",
        "chosenStrategy": "",
        "chosenReason": "",
        "options": [
          {
            "strategy": "",
            "restaurant": {},
            "keeps": [],
            "sacrifices": [],
            "suitableWhen": ""
          }
        ],
        "suggestedRelaxations": []
      }
    ]
  }
}
```

NoCode 展示顺序建议：

1. 冲突一句话：`conflicts[0].userConflict`
2. 当前系统选择的策略：`conflicts[0].chosenReason`
3. 另一个可选策略：`conflicts[0].options[1]`
4. 这次守住了什么：`options[].keeps`
5. 这次牺牲了什么：`options[].sacrifices`

如果 `hasConflict=false`，展示 `summary` 或直接隐藏该模块。

## mealIntentDisplay 画像摘要字段

`mealIntentDisplay` 是 `/api/decide` 新增的可选展示字段，不替代 `mealIntent`，也不改变旧字段绑定。建议 NoCode 在“AI 理解了什么”模块优先展示：

- `sceneLabel`：用户可读场景，例如“一人食”“约会”“日常吃饭”；
- `budgetLabel`：预算语义，例如“预算弹性高 / 价格不敏感”；
- `tasteLabel`：味道优先级，例如“味道绝对优先”；
- `waitLabel`：等待态度，例如“不想排队”；
- `summary`：一句话饭局画像摘要。

原始 `mealIntent` 仍用于调试和旧页面绑定。`budgetMax = null` 只表示没有具体预算上限；如 `budgetIntent = no_limit`、`priceSensitivity = low`，表示用户明确价格不敏感，不应展示为“未提预算”。
