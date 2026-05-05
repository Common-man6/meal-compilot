# API 契约版本管理 — api_contract_version.md

> **当前版本**: v1.0  
> **冻结日期**: 2026-05-05  
> **适用接口**: `POST /api/decide`、`GET /api/tags`、`GET /api/health`

---

## 一、版本号规则

采用语义化版本 `MAJOR.MINOR`：

- **MAJOR**: 存在 breaking change 时递增（如删除字段、改名、改变类型）
- **MINOR**: 新增非破坏性字段时递增（如新增可选字段、新增标签组）

当前版本 **v1.0**，所有 NoCode 前端绑定基于此版本。

---

## 二、冻结字段列表

以下字段为 **冻结字段**，NoCode 前端已绑定，**禁止改名、删除、改变类型**：

### POST /api/decide 顶层冻结字段（17 个）

| # | 字段名 | 类型 | 说明 |
|---|--------|------|------|
| 1 | `mealIntent` | object | 饭局画像 |
| 2 | `weightProfile` | object | 动态权重 |
| 3 | `platformRanking` | array | 平台评分榜 |
| 4 | `decisionRanking` | array | 饭局决策榜 |
| 5 | `topRecommendation` | object | 首选推荐 |
| 6 | `downgradedHighScoreShops` | array | 降级高分店 |
| 7 | `whyRankingChanged` | string | 排序变化解释 |
| 8 | `dishAdvice` | object | 点菜建议 |
| 9 | `planB` | object \| null | 备选方案 |
| 10 | `decisionReview` | object | 决策审查 |
| 11 | `explanation` | object | 全局解释 |
| 12 | `llmUsed` | boolean | LLM 是否使用 |
| 13 | `aiMode` | string | AI 模式标签 |
| 14 | `llmUsedFor` | array | LLM 参与步骤 |
| 15 | `llmWarnings` | array | LLM 警告 |
| 16 | `agentTrace` | array | Agent 执行过程 |
| 17 | `dataDisclaimer` | string | 合规声明 |

### POST /api/decide 扩展冻结字段（3 个）

| # | 字段名 | 类型 | 说明 |
|---|--------|------|------|
| 18 | `llmExplanation` | string \| null | LLM 增强解释 |
| 19 | `downgradeSuggestions` | array | 降级建议 |
| 20 | `timing` | object | 耗时统计 |

### mealIntent 冻结字段

| 字段名 | 类型 |
|--------|------|
| `scene` | string |
| `budgetMax` | int \| null |
| `partySize` | int |
| `cuisinePreference` | string[] |
| `dietConstraints` | string[] |
| `priorityAspects` | string[] |
| `toleratedWeaknesses` | string[] |
| `avoidRisks` | string[] |
| `waitToleranceMinutes` | int \| null |
| `distanceToleranceMinutes` | int \| null |
| `photoNeed` | string |
| `riskTolerance` | string |
| `needsPlanB` | boolean |
| `wantsLocal` | boolean |
| `conflictPoints` | string[] |
| `distanceConcerned` | boolean |

### restaurant 精简对象冻结字段

| 字段名 | 类型 |
|--------|------|
| `id` | string |
| `name` | string |
| `cuisine` | string |
| `area` | string |
| `avgPrice` | int |
| `distanceMinutes` | int |
| `platformRating` | float |
| `reviewCount` | int |
| `tags` | string[] |
| `tasteScore` | float |
| `ingredientScore` | float |
| `consistencyScore` | float |
| `environmentScore` | float |
| `serviceScore` | float |
| `valueScore` | float |
| `photoSocialScore` | float |
| `waitingRisk` | string |
| `fakeReviewRisk` | string |
| `influencerHypeRisk` | string |
| `preparedFoodRisk` | string |
| `recentTrend` | string |

### topRecommendation 冻结字段

| 字段名 | 类型 |
|--------|------|
| `restaurantId` | string |
| `restaurantName` | string |
| `recommendationReasons` | string[] |
| `riskWarnings` | string[] |
| `recentTrendSummary` | string |
| `dishAdviceSummary` | string |
| `intentMatchScore` | int |
| `oneLiner` | string |

### decisionReview 冻结字段

| 字段名 | 类型 |
|--------|------|
| `passed` | boolean |
| `checks` | array |
| `suggestions` | string[] |

### explanation 冻结字段

| 字段名 | 类型 |
|--------|------|
| `rankingLogicSummary` | string |
| `keyDifferencesFromPlatform` | string[] |
| `overallAdvice` | string |

### GET /api/tags 冻结字段

| 字段名 | 类型 |
|--------|------|
| `tagGroups` | array |
| `tagGroups[].group` | string |
| `tagGroups[].title` | string |
| `tagGroups[].tags` | array |
| `tagGroups[].tags[].value` | string |
| `tagGroups[].tags[].label` | string |

---

## 三、可扩展字段规则

### 允许的变更（非 breaking change）

| 变更类型 | 示例 | 版本号变化 |
|---------|------|-----------|
| **新增顶层可选字段** | 新增 `nutritionAdvice` 字段 | MINOR +1 |
| **新增 restaurant 子字段** | restaurant 新增 `micScore` 字段 | MINOR +1 |
| **新增标签组** | tagGroups 新增 "season" 组 | MINOR +1 |
| **新增标签** | 已有标签组中新增 tag | MINOR +1 |
| **新增枚举值** | `scene` 新增 "brunch" 枚举 | MINOR +1 |
| **字段值范围扩大** | `intentMatchScore` 从 0-100 扩展到 0-200 | MINOR +1 |
| **新增 decisionRanking 子字段** | 排序项新增 `confidenceScore` | MINOR +1 |
| **字符串内容优化** | `whyRankingChanged` 输出格式微调 | 无需变更 |

### 新增字段的强制要求

1. 新增字段必须为 **可选字段**，缺失时前端不应报错
2. 新增字段必须在 `nocode_api_contract.md` 中补充文档
3. 新增字段必须在 `mock_response.json` 中提供示例值
4. 新增标签组/标签必须在 `tag_config.json` 中同步更新

---

## 四、Breaking Change 定义

以下变更属于 **breaking change**，**禁止执行**，除非经过审批并同步更新所有对接文件：

| # | 变更类型 | 示例 | 影响 |
|---|---------|------|------|
| 1 | **删除冻结字段** | 删除 `whyRankingChanged` | 前端绑定失效 |
| 2 | **重命名字段** | `planB` → `backupPlan` | 前端绑定失效 |
| 3 | **改变字段类型** | `intentMatchScore` 从 int 改为 string | 前端解析崩溃 |
| 4 | **改变字段语义** | `avgPrice` 从人均改为总价 | 前端展示错误 |
| 5 | **删除枚举值** | `scene` 移除 "date" | 前端条件分支失效 |
| 6 | **改变数组元素结构** | `checks` 元素去掉 `passed` 字段 | 前端逻辑崩溃 |
| 7 | **改变响应码** | 200 → 201 | 前端请求处理失效 |
| 8 | **改变请求体必填项** | `userInput` 从可选改为必填 | 前端请求失败 |
| 9 | **删除标签组** | 移除 "risk" 标签组 | 前端标签渲染缺失 |
| 10 | **删除已有标签** | 移除 "no_queue" 标签 | 前端选中项失效 |

### 如果必须做 Breaking Change

1. **必须提前通知** NoCode 前端团队
2. **必须同步更新** 以下 4 个文件：
   - `nocode_api_contract.md` — 更新接口文档
   - `mock_response.json` — 更新 Mock 数据
   - `tag_config.json` — 更新标签配置（如涉及标签变更）
   - `README.md` — 更新版本说明
3. **必须递增 MAJOR 版本号**，如 v1.0 → v2.0
4. **必须保留至少一个版本的兼容期**，旧字段标记为 deprecated 但不立即删除
5. **必须通过 API contract test** 验证

---

## 五、不影响 NoCode 前端的变更

| 变更类型 | 示例 | 原因 |
|---------|------|------|
| 内部算法优化 | 评分公式调整 | 输出结构不变 |
| LLM prompt 调整 | 更换 LLM 提示词 | 不影响字段结构 |
| 性能优化 | 排序速度提升 | 响应格式不变 |
| 数据扩充 | 新增餐厅数据 | 结构不变 |
| `agentTrace` 内容变化 | trace 步骤名称调整 | 前端默认折叠，不绑定具体字段 |
| `timing` 值变化 | 耗时减少 | 前端仅展示数值 |
| 错误消息文本优化 | 4xx/5xx 响应消息调整 | 前端统一展示错误，不解析消息内容 |
| `llmWarnings` 内容变化 | 警告文本调整 | 前端直接展示文本 |
| `weightProfile.weights` 值变化 | 权重数值微调 | 前端按数值渲染，不硬编码阈值 |

---

## 六、契约保护机制

### 自动化测试

- `tests/test_api_contract.py` — 验证 `/api/decide` 响应必须包含全部 17 个冻结字段
- 该测试在 CI 中运行，任何 breaking change 都会被拦截

### 文件联动

当接口发生变更时，以下文件 **必须同步更新**：

```
app.py (接口定义)
  ↕ 同步
nocode_api_contract.md (接口文档)
  ↕ 同步
mock_response.json (Mock 数据)
  ↕ 同步
tag_config.json (标签配置)
  ↕ 同步
docs/api_contract_version.md (版本记录)
  ↕ 同步
README.md (项目说明)
```

---

## 七、版本历史

| 版本 | 日期 | 变更说明 |
|------|------|---------|
| v1.0 | 2026-05-05 | 初始冻结，17 个核心字段 + 3 个扩展字段，10 个标签组 73 个标签 |
