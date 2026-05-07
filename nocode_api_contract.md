# 饭局决策 Copilot — NoCode 前端对接文档

> **版本**: v2.0  
> **最后更新**: 2026-05-04  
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

## 六、NoCode 页面模块绑定建议

### 1. 顶部输入区

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 文本输入框 | `userInput` | 用户自然语言输入 |
| 标签选择区 | `selectedTags` | 用户选择的标签列表 |

### 2. 标签区

| 页面元素 | 数据来源 | 说明 |
|---------|---------|------|
| 标签分组多选 | `GET /api/tags` 的 `tagGroups` 或 `tag_config.json` | 按 group 分组渲染，每个 tag 显示 label，选中后以 `{group, value, label}` 传给 selectedTags |

### 3. 饭局画像卡

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 场景标签 | `mealIntent.scene` | 显示场景中文标签 |
| 预算范围 | `mealIntent.budgetMax` | 为 null 时不显示 |
| 优先维度 | `mealIntent.priorityAspects` | 列表展示 |
| 规避风险 | `mealIntent.avoidRisks` | 列表展示 |
| 饮食约束 | `mealIntent.dietConstraints` | 列表展示 |
| 冲突点 | `mealIntent.conflictPoints` | 高亮展示 |

### 4. 权重解释

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 权重条形图 | `weightProfile.weights` | 可视化各维度权重 |
| 调权说明 | `weightProfile.explanations` | 列表展示每条调权原因和方向 |

### 5. 双榜对比

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 平台评分榜 | `platformRanking` | 展示 Top 5 餐厅的平台排名 |
| 饭局决策榜 | `decisionRanking` | 展示 Top 5 餐厅的决策排名 |
| 排名变化标识 | 对比两榜中同一餐厅的 rank | 上升/下降/新上榜标识 |

### 6. 当前最推荐

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 餐厅名称 | `topRecommendation.restaurantName` | 首选推荐餐厅 |
| 一句话总结 | `topRecommendation.oneLiner` | 核心推荐语 |
| 匹配度 | `topRecommendation.intentMatchScore` | 百分制匹配度，可用进度条展示 |
| 推荐理由 | `topRecommendation.recommendationReasons` | 列表展示 |
| 风险警告 | `topRecommendation.riskWarnings` | 高亮/警告色展示 |
| 近期趋势 | `topRecommendation.recentTrendSummary` | 文本展示 |

### 7. 高分但被降权

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 降权店铺列表 | `downgradedHighScoreShops` | 每项展示餐厅名、平台排名 vs 决策排名 |
| 降权原因 | `downgradedHighScoreShops[].downgradeReasons` | 每项展开显示原因列表 |

### 8. 排序解释

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 排序变化解释 | `whyRankingChanged` | 完整文本展示，支持换行 |
| 排序逻辑摘要 | `explanation.rankingLogicSummary` | 文本展示 |
| 关键差异 | `explanation.keyDifferencesFromPlatform` | 列表展示 |
| 总体建议 | `explanation.overallAdvice` | 文本展示 |

### 9. 点菜建议

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 推荐菜品 | `dishAdvice.recommendedDishes` | 列表展示菜品名+理由+价格 |
| 慎点菜品 | `dishAdvice.riskyDishes` | 列表展示，警告色标识 |
| 饮食约束提醒 | `dishAdvice.dietWarnings` | 列表展示，提醒色标识 |
| 预算组合 | `dishAdvice.budgetCombo` | 卡片展示组合内容和总价 |
| 推荐套餐 | `dishAdvice.recommendedPackage` | 卡片展示套餐名+价格+理由 |
| 点菜策略 | `dishAdvice.orderingStrategy` | 文本展示 |

### 10. Plan B

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 备选餐厅 | `planB.restaurant` | 餐厅基本信息卡片 |
| 触发条件 | `planB.triggerConditions` | 列表展示"何时切换" |
| 权衡说明 | `planB.tradeOffSummary` | 文本展示 |
| 硬约束保障 | `planB.constraintGuarantees` | 列表展示 |

> 当 `planB` 为 `null` 时，显示"无合适备选"或隐藏该模块。

### 11. 决策复核

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 审查结果 | `decisionReview.passed` | 全部通过显示绿色✓，否则显示警告 |
| 检查项列表 | `decisionReview.checks` | 逐项展示名称、是否通过、详情 |
| 降级建议 | `downgradeSuggestions` | 列表展示，复核不通过时的建议 |

### 12. Agent 执行过程

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 执行步骤列表 | `agentTrace` | **默认折叠**，点击展开显示每步的 step、detail、timestamp、usedTool、inputSummary、outputSummary、durationMs |

### 13. LLM 状态

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| AI 模式标签 | `aiMode` | 显示"规则模式"/"LLM 意图增强"/"LLM 全面增强" |
| LLM 是否使用 | `llmUsed` | 布尔值，可显示图标标识 |
| LLM 参与步骤 | `llmUsedFor` | 列表展示 LLM 参与了哪些步骤 |
| LLM 增强解释 | `llmExplanation` | 如有值，显示 LLM 生成的解释文本 |
| LLM 警告 | `llmWarnings` | 如有值，显示警告信息 |

### 14. 数据合规声明

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 合规声明 | `dataDisclaimer` | 页面底部固定展示，不可省略 |

### 15. 反事实解释（新增）

|| 页面元素 | 绑定字段 | 说明 |
||---------|---------|------|
|| 反事实场景列表 | `counterfactualExplanations` | 可选展示，数组，每项代表一个"如果偏好变化"的场景 |
|| 场景标题 | `counterfactualExplanations[].scenario` | 场景名称，如"如果你更重视味道" |
|| 意图变化 | `counterfactualExplanations[].changedIntent` | 显示与原始意图的差异（新增的 priorityAspects、avoidRisks 等） |
|| 变化前首选 | `counterfactualExplanations[].topRestaurantBefore` | 原始排名第一的餐厅（id/name/score） |
|| 变化后首选 | `counterfactualExplanations[].topRestaurantAfter` | 反事实场景下排名第一的餐厅（id/name/score） |
|| 排名是否变化 | `counterfactualExplanations[].rankingChanged` | 布尔值，Top 3 是否变化 |
|| 摘要 | `counterfactualExplanations[].summary` | 基于权重/分数变化的自然语言摘要 |
|| 关键原因 | `counterfactualExplanations[].keyReason` | 排名变化的关键原因 |
|| 变化后 Top 3 | `counterfactualExplanations[].top3After` | 反事实场景下的前三名列表 |

> **NoCode 说明**：`counterfactualExplanations` 为新增字段，**不影响已有字段绑定**。前端可选择性展示此模块，建议放在推荐结果下方作为"推荐稳定性说明"。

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

完整文案：

> ⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，不爬取平台数据，不代表真实消费建议，也不声称能判断真实商家好坏。真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、用户授权反馈和真实时间序列数据。

### 16. 纠结终结器（新增）

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 首选餐厅 | `finalDecision.pick` | 含 restaurantId 和 restaurantName，与 topRecommendation 一致 |
| 拍板一句话 | `finalDecision.decision` | 如"如果你不想继续纠结，直接选「XX」就行" |
| 为什么选它 | `finalDecision.whyThisOne` | 推荐理由列表，来自 boostReasons / recommendationReasons / decisionReview / dishAdvice |
| 牺牲了什么 | `finalDecision.tradeOffs` | 取舍说明，如"不是最便宜的"、"服务方面可能不是最好的" |
| 什么时候换 | `finalDecision.whenToSwitchToPlanB` | 复用 planB.triggerConditions |

> **NoCode 说明**：`finalDecision` 为新增可选字段，**不影响已有字段绑定**。建议放在推荐结果最顶部，作为"帮你拍板"模块展示。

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

### 17. 值不值得等（新增）

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 是否值得等 | `waitWorthAdvice.worthWaiting` | 布尔值，true 表示值得等 |
| 建议最多等 | `waitWorthAdvice.maxSuggestedWaitMinutes` | 建议等待上限（分钟） |
| 原因 | `waitWorthAdvice.reason` | 等位建议原因文本 |
| 换 Plan B 条件 | `waitWorthAdvice.switchToPlanBIf` | 如"如果等位超过 15 分钟，建议直接去「XX」" |

> **NoCode 说明**：`waitWorthAdvice` 为新增可选字段，**不影响已有字段绑定**。建议放在推荐结果下方，作为"值不值得等"模块展示。用户未提等待时，reason 中不会出现"超出容忍"措辞。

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

### 18. 证据卡片（新增）

| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 推荐证据 | `evidenceCards.recommendationEvidence` | 来自 recommendationReasons / boostReasons，说明"为什么选它" |
| 风险证据 | `evidenceCards.riskEvidence` | 来自 riskWarnings / penaltyReasons / decisionReview，说明"要注意什么" |
| 点菜证据 | `evidenceCards.dishEvidence` | 来自 dishAdvice，说明"点什么不踩雷" |
| 等位证据 | `evidenceCards.waitingEvidence` | 来自 waitWorthAdvice / planB，说明"值不值得等" |
| 预算证据 | `evidenceCards.budgetEvidence` | 来自 budgetMax / avgPrice / budgetCombo，说明"花了多少钱" |

> **NoCode 说明**：`evidenceCards` 为新增可选字段，**不影响已有字段绑定**。每个列表均为字符串数组，每条证据为短句（≤ 60 字）。没有数据时返回空数组。建议按类别展示，推荐证据用绿色，风险证据用红色/橙色。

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

### 19. 决策风格应用说明（新增）

|| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
| 当前风格 | `decisionStyleApplied.label` | 风格中文标签，如"稳妥少踩雷" |
| 调权说明 | `decisionStyleApplied.weightAdjustments` | 列表展示当前风格调整了哪些权重 |

> **NoCode 说明**：`decisionStyleApplied` 为新增可选字段，**不影响已有字段绑定**。建议在权重解释区域或饭局画像卡旁边展示当前决策风格。balanced 风格的 weightAdjustments 为空数组，可不展示。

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

### 20. 多人折中推荐（新增）

||| 页面元素 | 绑定字段 | 说明 |
|---------|---------|------|
|| 是否启用 | `groupCompromise.enabled` | 布尔值，true 表示多人场景 |
|| 共同约束 | `groupCompromise.commonConstraints` | 所有人都必须满足的硬约束和强偏好 |
|| 冲突点 | `groupCompromise.conflicts` | 不同人可能存在的分歧 |
|| 折中策略 | `groupCompromise.strategy` | 在冲突存在时的“最大公约数”策略 |
|| 谁可能需要妥协 | `groupCompromise.whoMayCompromise` | 可能需要让步的需求方 |

> **NoCode 说明**：`groupCompromise` 为新增可选字段，**不影响已有字段绑定**。当 `enabled` 为 false 时，其他字段为空数组或简短说明，前端可不展示此模块。建议在多人场景下高亮展示冲突点和折中策略。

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
