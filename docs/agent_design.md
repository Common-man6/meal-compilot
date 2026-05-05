# 饭局决策 Copilot — Agent 设计文档

> **版本**: v2.1  
> **最后更新**: 2026-05-05  
> **定位**: 说明本项目为什么是 Agent，而不是简单 LLM API 调用

---

## 一、为什么本项目使用单主 Agent，而不是多 Agent

### 多 Agent 的问题

| 问题 | 说明 |
|------|------|
| 一致性风险 | 多 Agent 各自独立决策，可能产生矛盾推荐（如 Agent A 推荐川菜，Agent B 推荐日料，无法统一排序） |
| 调试困难 | 多 Agent 的交互链路难以追踪，出问题时不知道哪个 Agent 做了错误决策 |
| 排序不可控 | 多 Agent 可能各自产生排名，无法保证最终排序来自统一算法 |
| 延迟叠加 | 多 Agent 串行/并行调用增加延迟，影响用户体验 |

### 单主 Agent 的优势

| 优势 | 说明 |
|------|------|
| 统一上下文 | 所有工具共享 `AgentContext`，每一步的输出是下一步的输入，确保一致性 |
| 排序可控 | 最终排序必须来自 `ScoringTool + RankingTool` 的统一算法，LLM 不直接决定排名 |
| 可审计 | 通过 `agentTrace` 可以追踪每一步的输入/输出/耗时/回退，问题定位清晰 |
| 延迟可控 | 单主 Agent 串行执行，每步计时，总延迟可预测 |
| fallback 简单 | LLM 失败时直接回退到规则模式，不需要多 Agent 之间的协商 |

### 结论

本项目是一个**决策型 Agent**，不是**对话型多 Agent 系统**。决策型 Agent 需要的是：统一的输入 → 多步推理 → 确定性输出，而不是多个 Agent 的协作和协商。

---

## 二、Agent 的职责

`MealDecisionAgent` 的核心职责是**编排工具链**，而不是自己做决策。

```
用户输入 + 标签
    ↓
MealDecisionAgent.decide()
    ↓ 编排以下工具链：
    1. IntentParsingTool    → mealIntent（饭局画像）
    2. SignalExtractionTool → shop_signals（餐厅信号）
    3. WeightProfileTool    → weightProfile（动态权重）
    4. ScoringTool          → 每家餐厅的决策评分
    5. RankingTool          → platformRanking + decisionRanking
    6. ReviewTool           → decisionReview（硬约束复核）
    7. DishAdviceTool       → dishAdvice（点菜建议）
    8. PlanBTool            → planB（备选方案）
    9. ExplanationTool      → explanation + whyRankingChanged + topRecommendation
    ↓
结构化决策结果（JSON）
```

Agent 不自己计算评分、不自己决定排名、不自己编造推荐。它只负责：

1. **按顺序调用工具**
2. **传递上下文**（上一步的输出是下一步的输入）
3. **处理 LLM 增强和 fallback**
4. **记录 trace**（每一步的输入/输出/耗时/回退）
5. **组装最终结果**

---

## 三、每个工具模块的作用

| 工具名 | 模块 | 作用 | LLM 增强 |
|--------|------|------|----------|
| IntentParsingTool | `services.intent_parser` | 解析用户自然语言和标签，生成结构化饭局画像（mealIntent） | 是（intent_only/full 模式） |
| SignalExtractionTool | `services.signal_extractor` | 从餐厅数据中抽取结构化信号（口味/环境/风险/趋势等） | 是（full 模式，Top-K 评论信号增强） |
| WeightProfileTool | `services.weight_profile` | 根据 mealIntent 动态生成 15 维权重和调权解释 | 否 |
| ScoringTool | `services.scorer` | 统一算法评分：加权求和 + 优先维度放大 + 风险扣分 + 约束分级 | **否（LLM 不直接决定评分）** |
| RankingTool | `services.scorer` | 双榜排序：平台评分榜 + 饭局决策榜 | **否（LLM 不直接决定排名）** |
| ReviewTool | `services.reviewer` | 硬约束复核：检查首选是否违反用户明确约束 | 否 |
| DishAdviceTool | `services.dish_advisor` | 点菜建议：推荐菜/慎点菜/饮食约束提醒/预算组合/套餐/点菜策略 | 否 |
| PlanBTool | `services.plan_b` | 备选方案：硬约束过滤 + 差异化 + 个性化触发条件 | 否 |
| ExplanationTool | `services.explainer` | 解释生成：首选推荐理由 + 排序变化解释 + 全局建议 | 是（full 模式 LLM 增强解释） |

### 工具链数据流

```
IntentParsingTool ──→ mealIntent
                         ↓
SignalExtractionTool ──→ shop_signals    WeightProfileTool ──→ weightProfile
                         ↓                                        ↓
                    ScoringTool（评分：mealIntent + weightProfile + shop_signals）
                         ↓
                    RankingTool（排序：score_restaurant 输出 → 双榜）
                         ↓
                    ReviewTool（预审：decisionRanking + downgradedHighScoreShops）
                         ↓
                    DishAdviceTool（点菜：top_restaurant + mealIntent）
                         ↓
                    PlanBTool（备选：top_restaurant + candidates + mealIntent）
                         ↓
                    ExplanationTool（解释：top_recommendation + downgraded + plan_b + mealIntent）
                         ↓
                    ReviewTool（终审：含 planB）
                         ↓
                    build_response（组装最终结果）
```

关键点：每个工具的输入来自前面步骤的输出，而不是重新独立生成。这保证了工具链一致性。

---

## 四、LLM 在 Agent 中的边界

### LLM 可以做的事情

| 职责 | 工具 | 模式 | 说明 |
|------|------|------|------|
| 解析需求 | IntentParsingTool | intent_only / full | LLM 解析用户自然语言，生成结构化 mealIntent |
| 辅助抽取评论信号 | SignalExtractionTool | full | LLM 从评论中提取口味/服务/环境等语义信号 |
| 生成解释 | ExplanationTool | full | LLM 生成更自然的决策解释文本 |

### LLM 不可以做的事情

| 禁止行为 | 原因 |
|----------|------|
| 直接决定最终排名 | 排名必须来自 ScoringTool + RankingTool 的统一算法，保证可解释性和一致性 |
| 编造不存在的餐厅信息 | LLM 只能使用已有数据，不能凭空生成餐厅或评分 |
| 绕过硬约束复核 | 即使 LLM 参与了意图解析，最终排名仍需经过 ReviewTool 复核 |
| 直接修改评分权重 | 权重由 WeightProfileTool 基于 mealIntent 算法生成，不是 LLM 猜测 |

### 为什么 LLM 不直接决定排名

1. **可解释性**：排名来自 mealIntent + weightProfile + score_restaurant 的确定性算法，每个维度的权重和扣分可追溯
2. **稳定性**：LLM 输出具有随机性，直接决定排名会导致同一输入不同次调用结果差异大
3. **可测试性**：算法排名可以通过单元测试验证，LLM 排名难以自动化测试
4. **公平性**：算法排名对每家餐厅使用相同的评分逻辑，LLM 排名可能引入不可控的偏见

---

## 五、Fallback 机制

### 三层 Fallback

```
full 模式（LLM 参与所有步骤）
    ↓ LLM 失败/超时/输出异常
intent_only 模式（LLM 只解析意图，评分排序由规则完成）
    ↓ LLM 仍然失败
rule_only 模式（纯规则，零 LLM 依赖）
```

### 具体 Fallback 规则

| 场景 | Fallback 行为 | llmWarnings 记录 |
|------|---------------|------------------|
| LLM 意图解析超时 | fallback 到规则解析 `parse_meal_intent()` | "LLM 画像解析调用失败，已回退到规则模式" |
| LLM 意图输出严重异常 | fallback 到规则解析 | "LLM 画像解析输出严重异常，已回退到规则模式" |
| LLM 评论信号提取失败 | 跳过 LLM 信号增强，使用纯规则信号 | 不记录（不影响主流程） |
| LLM 解释生成失败 | fallback 到模板解释 | "LLM 解释生成失败，已回退到模板解释" |
| `LLM_ENABLE=false` 或无 API Key | 全程 rule_only 模式 | 无警告（用户主动配置） |

### Fallback 安全性

- Fallback 后的结果仍然包含所有冻结字段
- `aiMode` 会正确反映当前使用的模式
- `llmWarnings` 会记录所有 fallback 事件
- `agentTrace` 会记录每一步的 fallback 和持续时间

---

## 六、agentTrace 如何帮助解释决策过程

### agentTrace 结构

每个 trace 条目包含：

| 字段 | 类型 | 说明 |
|------|------|------|
| step | string | 步骤标识，如 "parse_intent"、"score_and_rank" 等 |
| detail | string | 人类可读的步骤详情 |
| timestamp | float | 时间戳 |
| usedTool | string | 使用的 Agent 工具名（新增） |
| inputSummary | string | 该步骤的输入摘要（新增） |
| outputSummary | string | 该步骤的输出摘要（新增） |
| fallback | string | 如果发生了 fallback，记录回退到什么（新增） |
| durationMs | int | 该步骤耗时（毫秒，新增） |

### agentTrace 的用途

1. **调试**：通过 trace 可以定位哪一步出问题、哪一步耗时过长
2. **审计**：trace 记录了每一步使用了什么工具、输入什么、输出什么
3. **解释**：前端可以将 trace 折叠展示，让用户了解决策过程
4. **验证**：测试可以检查 trace 是否包含所有必需步骤，确保 Agent 流程完整

### agentTrace 示例

```json
[
  { "step": "start", "detail": "开始决策，用户输入: 今晚约会，预算150", "inputSummary": "input='今晚约会，预算150', tags=3" },
  { "step": "parse_intent", "detail": "规则解析完成", "usedTool": "IntentParsingTool", "inputSummary": "input='今晚约会，预算150'", "outputSummary": "scene=date, priorities=['taste', 'environment']", "durationMs": 5 },
  { "step": "extract_signals", "detail": "已为 107 家餐厅抽取基础信号（规则）", "usedTool": "SignalExtractionTool", "inputSummary": "107 家餐厅", "outputSummary": "107 组信号", "durationMs": 12 },
  { "step": "build_weights", "detail": "动态权重生成完成", "usedTool": "WeightProfileTool", "inputSummary": "scene=date, priorities=['taste', 'environment']", "outputSummary": "top_weights=['taste_score', 'environment_score', ...]", "durationMs": 2 },
  { "step": "score_and_rank", "detail": "评分排序完成", "usedTool": "ScoringTool+RankingTool", "inputSummary": "107 家餐厅, scene=date", "outputSummary": "top_decision=翠园私房菜, downgraded=2", "durationMs": 45 },
  { "step": "review_decision", "detail": "预审完成，通过: True", "usedTool": "ReviewTool", "outputSummary": "passed=True, failed=0", "durationMs": 3 },
  { "step": "dish_advice", "detail": "点菜建议生成完成（融合饭局画像）", "usedTool": "DishAdviceTool", "outputSummary": "recommended=3, risky=1", "durationMs": 8 },
  { "step": "plan_b", "detail": "Plan B 生成: True", "usedTool": "PlanBTool", "outputSummary": "plan_b=老北京涮肉", "durationMs": 5 },
  { "step": "explanation", "detail": "解释生成完成", "usedTool": "ExplanationTool", "outputSummary": "whyChanged=350chars, llmExplanation=no", "durationMs": 10 },
  { "step": "final_review", "detail": "最终审查通过", "usedTool": "ReviewTool", "outputSummary": "passed=true", "durationMs": 2 }
]
```

---

## 七、为什么这不是简单 LLM API 调用

### 简单 LLM API 调用的特征

| 特征 | 说明 |
|------|------|
| 单次调用 | 用户输入 → LLM → 推荐结果 |
| 无中间状态 | 没有 mealIntent、weightProfile 等中间步骤 |
| 无工具链 | 不调用评分算法、复核、点菜建议等模块 |
| 排名由 LLM 决定 | LLM 直接输出推荐列表 |
| 不可审计 | 不知道 LLM 为什么推荐这家而不是那家 |
| 不稳定 | 同一输入可能产生不同推荐 |

### 本项目与简单 LLM API 调用的区别

| 维度 | 简单 LLM API 调用 | 本项目 |
|------|-------------------|--------|
| **调用次数** | 1 次 LLM 调用 | 9 个工具模块串行执行，LLM 最多参与 3 个步骤 |
| **中间状态** | 无 | AgentContext 保存 mealIntent / shop_signals / weightProfile / scored_restaurants 等 |
| **排名来源** | LLM 直接输出 | ScoringTool + RankingTool 统一算法 |
| **可审计性** | 黑盒 | agentTrace 记录每一步的输入/输出/工具/耗时/回退 |
| **稳定性** | 同一输入可能不同结果 | 算法部分确定性输出，LLM 部分有 fallback |
| **fallback** | LLM 失败则整体失败 | LLM 失败自动回退规则模式，结果仍然可用 |
| **工具链一致性** | 无 | DishAdviceTool / PlanBTool / ExplanationTool 使用前面步骤的上下文，不独立生成 |

### 核心论证

本项目采用**单主 Agent 编排多个工具模块**。LLM 只负责自然语言理解、信号抽取和解释增强，最终排序由可解释算法完成。Agent 通过 `AgentContext` 保存中间状态，并通过 `agentTrace` 暴露决策链路，因此不是简单的"用户输入 → LLM 直接推荐"。

具体证据：

1. **9 个工具模块**：IntentParsingTool、SignalExtractionTool、WeightProfileTool、ScoringTool、RankingTool、ReviewTool、DishAdviceTool、PlanBTool、ExplanationTool
2. **AgentContext 上下文传递**：每一步的输出是下一步的输入，确保一致性
3. **LLM 不决定排名**：排名来自 score_restaurant 统一算法，LLM 无法绕过
4. **agentTrace 可审计**：每一步的工具、输入、输出、耗时、回退都有记录
5. **Fallback 可靠**：LLM 失败时自动回退规则模式，结果仍然完整
