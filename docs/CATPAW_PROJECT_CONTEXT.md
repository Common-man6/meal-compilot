# Meal Decision Copilot — 项目上下文记忆文档

> 本文档是 CatPaw 开发协作的核心上下文文件，用于在开发会话间传递项目状态，避免每次重新阅读整个代码库。
> 最后更新：2026-05-21（第三轮更新——反映前端视觉重构后的最新状态）

---

## 1. 项目定位

**一个面向本地生活吃饭场景的 AI 决策 Copilot**——把用户自然语言需求转成饭局画像、约束和取舍，在候选餐厅中给出"选哪家、为什么、最多等多久、不行换哪家、点什么更稳"的行动建议。

核心区分：平台评分告诉你"大家觉得怎样"；Meal Decision Copilot 回答"这顿饭该不该选、最多等多久、什么时候换"。

核心原则：**少讲分数，多讲取舍；少讲推荐，多讲拍板；少讲功能，多讲行动建议。**

项目性质：Hackathon 原型。后端使用 FastAPI，本地 `static/` 提供杂志风格产品演示前端（温暖橄榄绿+奶油色视觉系统），正式前端由 NoCode / CatPaw 实现。数据为虚构合成餐厅数据，用于验证产品逻辑、Agent 决策链路、接口结构和前端交互，不代表真实消费建议。

---

## 2. 核心卖点

| 卖点 | 说明 |
|---|---|
| **帮我拍板** finalDecision | 不再纠结，直接告诉你要不要选这家、牺牲了什么 |
| **值不值得等** waitWorthAdvice | 最多等多久、超了就换 Plan B |
| **为什么选它** evidenceCards | 不靠信任，靠证据——推荐理由 + 风险 + 近期趋势 |
| **点什么不踩雷** dishAdvice | 推荐菜 + 慎点菜 + 预算组合 + 套餐 |
| **不行就换** planB | 触发条件 + 保底承诺 + 权衡说明 |
| **为什么不是评分第一** 双榜对比 | platformRanking vs decisionRanking，解释排序差异 |
| **偏好变了** counterfactualExplanations | 假如你更重视味道/环境，排名会变吗？ |
| **多人冲突** groupCompromise + groupFairnessLedger | 识别冲突点、折中策略、谁让了什么 |
| **临场变化** replan | 不是开放式聊天，而是结构化二次决策 |

---

## 3. 技术架构

### 3.1 技术栈

| 层 | 技术 |
|---|---|
| 后端框架 | FastAPI 0.115.0 + Uvicorn 0.30.6 |
| 数据校验 | Pydantic 2.9.2 |
| LLM | OpenAI 兼容接口（openai>=1.0.0），通过 python-dotenv 配置 |
| 前端调试页 | 原生 HTML + Tailwind CSS + Vanilla JS（杂志风，橄榄绿+奶油色+番茄红+深墨绿） |
| 数据存储 | 本地 JSON 文件（data/restaurants.json） |
| 测试 | pytest（53 个测试文件） |

### 3.2 架构设计决策

- **单主 Agent 编排**，不是多 Agent 协作。原因：一致性可控、排序可控、调试容易、延迟可预测
- **LLM 不直接决定排名**，排名必须来自 ScoringTool + RankingTool 的统一算法
- **三层 fallback**：LLM缓存 → 规则解析 → 降级建议
- **约束引擎**：hard/strong/soft 三层约束，硬约束不可被评分压过

### 3.3 目录结构

```
meal-decision-copilot/
├── app.py                    # FastAPI 主应用，API 路由，请求/响应模型，数据加载
├── .env                      # LLM 配置
├── requirements.txt          # 5 个依赖
├── data/
│   ├── restaurants.json      # 合成餐厅数据（~235家）
│   ├── calibration/          # 评分校准配置
│   └── style_profiles/       # 风格画像配置（3个文件）
├── services/                 # 核心业务模块（28个 .py，含 __init__.py）
│   ├── agent.py              # 主流程编排，AgentContext，工具注册表
│   ├── llm_interface.py      # LLM 增强接口（3种模式，fallback，缓存，超时，JSON 提取）
│   ├── intent_parser.py      # 自然语言解析 + 语义归一 → mealIntent
│   ├── constraint_engine.py  # 约束分层，可行性检查，候选池构建
│   ├── weight_profile.py     # 动态权重生成（15维）
│   ├── scorer.py             # 统一评分 + 双榜排序
│   ├── decision_maker.py     # 纠结终结器（finalDecision + finalDecisionText）
│   ├── evidence_cards.py     # 证据卡片生成
│   ├── explainer.py          # 排序变化解释 + 全局解释 + 首选推荐解释
│   ├── dish_advisor.py       # 点菜建议
│   ├── plan_b.py             # 备选方案
│   ├── wait_advisor.py       # 等位建议
│   ├── wait_strategy.py      # 等待策略行动建议
│   ├── reviewer.py           # 硬约束复核
│   ├── replan.py             # 二次决策 / 重规划（LLM-first语义delta引擎）
│   ├── diagnose.py           # 单店适配体检
│   ├── signal_extractor.py   # 餐厅信号抽取
│   ├── counterfactual.py     # 反事实解释
│   ├── decision_style.py     # 决策风格调权
│   ├── group_compromise.py   # 多人折中推荐
│   ├── group_fairness.py     # 多人妥协账本
│   ├── decision_route.py     # A/B/C 备选路线
│   ├── action_timeline.py    # 行动时间线
│   ├── constraint_conflict.py# 多约束冲突解释
│   ├── tag_registry.py       # 标签配置注册
│   ├── constants.py          # 评分阈值和系数
│   ├── reason_filter.py      # 理由过滤
│   └── __init__.py
├── static/                   # 本地调试前端
│   ├── index.html            # 单文件 HTML 页面（含 Tailwind 内联配置）
│   ├── app.js                # Vanilla JS 交互逻辑
│   └── style.css             # 自定义 CSS（含 Tailwind 扩展变量、组件样式）
├── tests/                    # 53 个测试文件
├── scripts/                  # 数据校验/语义审计/校准脚本（8个）
├── docs/                     # 项目文档（13个）
├── outputs/                  # 审计输出报告
├── nocode_api_contract.md    # NoCode 前端 API 契约
├── mock_response.json        # /api/decide 示例响应
└── mock_replan_response.json # /api/replan 示例响应
```

---

## 4. 后端 API

### 4.1 端点一览

| Method | Path | 说明 |
|---|---|---|
| GET | `/health` | Render 健康检查（简化版，返回 `{"status":"ok"}`） |
| GET | `/api/health` | API 健康检查（详细版） |
| GET | `/api/tags` | 标签配置（tagGroups → NoCode前端渲染多选标签） |
| POST | `/api/decide` | 主决策接口 |
| POST | `/api/replan` | 二次决策 / 重规划 |
| POST | `/api/diagnose` | 单店适配体检 |

### 4.2 主决策接口请求

```json
{
  "userInput": "一个人吃，多贵都没关系，好吃就行，不排队。",
  "selectedTags": [],
  "decisionStyle": "balanced"
}
```

### 4.3 主决策接口响应核心字段（26个顶层字段）

| 字段 | 类型 | 说明 |
|---|---|---|
| mealIntent | object | 饭局画像 |
| mealIntentDisplay | object | 饭局画像显示用 |
| weightProfile | object | 动态权重（15维+explanations） |
| platformRanking | array | 平台评分榜 Top5 |
| decisionRanking | array | 饭局决策榜 Top5（含scoreBreakdown/boostReasons/penaltyReasons） |
| topRecommendation | object | 首选推荐详情 |
| downgradedHighScoreShops | array | 被降级的高分店 |
| whyRankingChanged | string | 排序变化解释文本 |
| dishAdvice | object | 点菜建议 |
| planB | object/null | 备选方案 |
| decisionReview | object | 硬约束复核 |
| explanation | object | 全局解释 |
| finalDecision | object | 纠结终结器（pick/decision/whyThisOne/tradeOffs/whenToSwitchToPlanB） |
| finalDecisionText | string | 一句话拍板文本 |
| waitWorthAdvice | object | 值不值得等 |
| waitStrategyAdvice | object | 等待策略行动建议 |
| evidenceCards | object | 证据卡片（5类证据） |
| groupCompromise | object | 多人折中推荐 |
| decisionRoute | object | A/B/C备选路线 |
| groupFairnessLedger | object | 多人妥协账本 |
| actionTimeline | object | 行动时间线 |
| constraintConflictAnalysis | object | 多约束冲突解释 |
| constraintSatisfaction | object | 约束满足情况 |
| candidateSetScope | object | 候选集范围 |
| agentTrace | array | Agent执行trace（可审计） |
| dataDisclaimer | string | 数据合规声明 |

### 4.4 Replan 接口请求

```json
{
  "baseUserInput": "约会，不想排队",
  "selectedTags": [],
  "changeInput": "到店发现要排50分钟",
  "baseMealIntent": null,
  "baseDecisionResult": null,
  "currentRestaurantId": null
}
```

### 4.5 Diagnose 接口请求

```json
{
  "restaurantId": "r_001",
  "userInput": "今晚约会，安静，人均200以内",
  "selectedTags": []
}
```

### 4.6 API 契约文档

- `nocode_api_contract.md`：NoCode 前端 API 契约，定义请求体和响应体结构，有 20 个冻结字段
- `docs/api_contract_version.md`：API 契约版本管理
- `docs/intent_semantic_contract.md`：意图语义契约

---

## 5. 前端页面结构

`static/index.html` + `app.js` + `style.css`，纯原生 HTML + Tailwind CSS + Vanilla JS，无框架依赖。

### 5.1 页面整体布局

```
┌─────────────────────────────────────────────────┐
│  品牌标题锚点（header）                            │
│  max-w-7xl mx-auto 居中                          │
│  "饭局决策 Copilot" + 副标题 + 装饰线              │
├──────────────┬──────────────────────────────────┤
│  左侧 380px  │  右侧 1fr                         │
│  (aside)     │  (section)                         │
│  sticky      │                                    │
│              │                                    │
│  ① 输入区     │  空状态：实体高级产品承诺卡片         │
│  ② 快速场景   │  (promise-card)                    │
│  ③ 画像看板   │                                    │
│  ④ 出发方式   │  ──或──                            │
│  ⑤ Replan舱  │                                    │
│  ⑥ 高级筛选   │  结果区：决策拍板画布 / VS天平 /      │
│              │  行动链路 / 点菜小票 / 证据 / 评委模式 │
└──────────────┴──────────────────────────────────┘
```

- 主容器：`max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-[380px_1fr] gap-7 items-stretch`
- 中小屏自动变单列
- 视觉风格：奶油色背景 + 橄榄绿主色 + 深墨绿标题 + 番茄红强调 + 复古杂志感

### 5.2 前端核心区域

| 区域 | DOM ID / Class | 说明 |
|---|---|---|
| **品牌标题锚点** | `<header>` | 主标题"饭局决策 Copilot"（text-4xl / lg:text-[44px] / font-black / text-[#1A3A2B]）+ 副标题 + 英文标签 |
| **左侧：输入区** | `#userInput`, `#decideBtn` | 步骤编号①"这顿饭什么情况？" + textarea + "🧭 让 Copilot 拍板"按钮 |
| **左侧：快速场景** | `.demo-dock-card` | 步骤编号②"快速试一个典型饭局"，3 个场景按钮（高分避坑/家庭聚餐/赶时间吃饭） |
| **左侧：画像看板** | `#profilePanel`, `#profileBadges` | AI 提取的饭局画像 badge，初始隐藏，拍板后显示 |
| **左侧：出发方式** | `#locationPills`, `#transportPills` | 模拟位置（当前/学校/公司/商圈）+ 交通方式（综合/步行/打车/地铁） |
| **左侧：Replan舱** | `#replanCard`, `#changeInput`, `#replanBtn` | 4 个快捷变动 Chip + 自由输入 + 重新拍板按钮，初始隐藏 |
| **左侧：高级筛选** | `#tagGroupsContainer` | 折叠的标签筛选面板 |
| **右侧：空状态卡片** | `#emptyState` | `.promise-card` 实体卡片：AI 决策引擎已就绪 + 五步能力承诺 |
| **右侧：加载态** | `#loading` | 加载动画，初始隐藏 |
| **右侧：错误态** | `#errorCard`, `#errorMsg` | 连不上后端提示，初始隐藏 |
| **右侧：决策结果** | `#results` | 包含以下子区域，初始隐藏 |
| └ 拍板主卡 | `#verdictCard`, `#verdictBadge`, `#verdictContent` | 🎯 Copilot 强力拍板 |
| └ VS 天平对撞 | `#contrastCard`, `#contrastPlatform`, `#contrastCopilot`, `#contrastExpandBody` | 平台第一 vs 决策第一 |
| └ 行动执行链路 | `#flowCard`, `#flowContent` | If/Then 行动步骤 |
| └ 点菜小票 | `#dishCard`, `#dishContent` | 放心点 vs 慎重点 + 预算组合 |
| └ 证据折叠区 | `#evidenceSection`, `#evidenceBody`, `#rankingContrast` | 审计铁证 |
| └ 评委模式 | `#judgeToggle`, `#judgeBody`, `#rawJson` | agentTrace + 原始 JSON |
| └ 数据声明 | `#dataDisclaimer` | 合成数据声明 |
| **右侧：Replan结果** | `#replanResults`, `#replanResultCard` | 独立 replan 结果区 |

### 5.3 前端 JS 关键逻辑

- `handleDecide()`：调用 `/api/decide`，切换空状态→结果区
- `handleReplan()`：调用 `/api/replan`，切换到 replan 结果
- `fireDemo(el)`：快速场景按钮填充输入框
- `fireReplanChip(el)`：Replan 快捷 Chip 填充变动输入
- `clearAll()`：清空所有状态
- `toggleContrastExpand()`：展开/折叠 Top5 证据
- `toggleEvidence()`：展开/折叠审计铁证
- `toggleJudgeMode()`：展开/折叠评委模式
- `GARBAGE_MAP`：文本清洗规则，拦截 LLM/模板幻觉乱码
- `sanitizeData()`：递归清洗所有文本字段
- DOM 切换逻辑：`emptyState` 显隐 ↔ `results` 显隐，`replanCard` 显隐

### 5.4 关键 DOM ID 清单（JS 依赖，不可改名）

`userInput`, `decideBtn`, `emptyState`, `results`, `loading`, `errorCard`, `errorMsg`, `profilePanel`, `profileBadges`, `locationPills`, `transportPills`, `replanCard`, `changeInput`, `replanBtn`, `replanLoading`, `replanResults`, `replanResultCard`, `verdictCard`, `verdictBadge`, `verdictContent`, `contrastCard`, `contrastPlatform`, `contrastCopilot`, `contrastExpandBody`, `contrastExpandToggle`, `contrastExpandSummary`, `contrastDualCol`, `contrastPlatformTop5`, `contrastDecisionTop5`, `flowCard`, `flowContent`, `dishCard`, `dishContent`, `evidenceSection`, `evidenceToggle`, `evidenceBody`, `rankingContrast`, `constraintSatisfaction`, `mealIntentSummary`, `decisionRanking`, `platformRanking`, `judgeToggle`, `judgeBody`, `judgeContent`, `rawJson`, `dataDisclaimer`, `tagGroupsContainer`

---

## 6. 数据说明

### 6.1 数据来源

- 合成虚构数据，`data/restaurants.json`，约235家餐厅
- 基于餐厅原型 + 控制分布生成，而非纯随机打分
- 明确 disclaimer：不使用真实美团/大众点评评论，不爬取平台数据

### 6.2 餐厅数据核心字段

id, name, cuisine, area, avgPrice, distanceMinutes, distanceKm, walkMinutes, taxiMinutes, transitMinutes, distanceLabel, platformRating, reviewCount, tags, tasteScore, ingredientScore, consistencyScore, environmentScore, serviceScore, valueScore, photoSocialScore, waitingRisk, fakeReviewRisk, influencerHypeRisk, preparedFoodRisk, recentTrend, recentNegativeSignals, queueInfo, recommendedDishes, riskyDishes, packages, reviews, environmentTags, dishHighlights, photoFriendly, businessHours 等

### 6.3 数据质量保障

- `docs/data_quality_report.md` 数据质量报告
- `docs/synthetic_data_schema.md` 合成数据 Schema
- `scripts/check_data_quality.py` 数据质量检查
- `scripts/diversify_synthetic_data.py` 数据多样化
- `scripts/enhance_synthetic_data.py` 数据增强

---

## 7. AI / LLM 参与方式

### 7.1 三种模式

| 模式 | LLM 调用范围 | aiMode 标签 |
|---|---|---|
| `rule_only` | 不调用 LLM | `rule` |
| `intent_only` | 只解析 mealIntent | `llm_intent_only` |
| `full` | intent + review signal + explanation | `llm_enhanced` |

### 7.2 LLM 能做什么

- ✅ 解析需求（IntentParsingTool）—— 将自然语言转为结构化 mealIntent
- ✅ 辅助抽取评论信号（SignalExtractionTool，仅 full 模式，Top-10）
- ✅ 生成解释（ExplanationTool，仅 full 模式）

### 7.3 LLM 不能做什么（红线）

- ❌ **不能直接决定最终排名**
- ❌ 不能针对示例输入写死结果
- ❌ 不能根据目标答案反推规则

### 7.4 容错机制

- LLM 返回空 → fallback 规则解析
- LLM 输出 JSON 提取失败 → fallback（`extract_json_object` 5层策略）
- LLM 调用异常 → fallback
- LLM warnings > 15 → `should_fallback_to_rule()` → fallback
- 超时 → `LLM_TIMEOUT` 控制（当前30s）
- 缓存 → 内存缓存（100条，10分钟TTL）
- `_merge_intents()` 规则保护：预算区间不被LLM模糊结果覆盖
- 中文枚举自动映射：`_map_cn_enum()` 支持 LLM 返回中文枚举

### 7.5 当前配置

```
LLM_API_KEY=sk-kbKK...（openai-proxy.org）
LLM_BASE_URL=https://api.openai-proxy.org/v1
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT=30
LLM_ENABLE=true
LLM_MODE=intent_only
LLM_DEBUG=true
```

---

## 8. 当前已完成内容

- [x] FastAPI 后端（5个API端点 + CORS）
- [x] 单主Agent编排19个工具模块
- [x] 完整决策链路：意图解析→约束→权重→评分→排序→复核→拍板→等待→点菜→PlanB→证据→行动
- [x] LLM增强（3种模式）+ 完整fallback
- [x] Replan二次决策（结构化，非开放式聊天）
- [x] 体检单店接口
- [x] 本地调试前端（杂志风，Tailwind CSS）
- [x] 前端视觉重构：全局布局居中稳定、左侧步骤化入口、右侧实体产品承诺卡片
- [x] 53个测试文件
- [x] 合成数据（~235家餐厅，完整结构化字段）
- [x] 完整文档体系（13个文档 + API契约 + 语义契约）
- [x] 数据质量检查 + 语义审计脚本（8个脚本）
- [x] 3分钟演示脚本 + 演示检查清单
- [x] NoCode API 契约文档（v2.1，20个冻结字段）
- [x] CORS 配置（支持 NoCode 跨域）
- [x] Pydantic 数据校验（请求/响应模型）

---

## 9. 当前主要问题

| # | 问题 | 优先级 |
|---|------|--------|
| 1 | LLM 依赖外部 API（openai-proxy.org），比赛现场可能不可用 | P0 |
| 2 | 前端 GARBAGE_MAP 硬编码文本清洗，说明 LLM/模板存在幻觉问题 | P1 |
| 3 | 多轮 replan 仍是结构化二次决策，不是完整对话系统 | P1 |
| 4 | 无用户反馈闭环，无法验证推荐效果 | P2 |
| 5 | 无性能优化（每次全量计算235家） | P2 |
| 6 | API 响应体26个顶层字段，部分前端可能用不到 | P2 |
| 7 | NoCode 前端尚未正式对接（当前仅本地调试页） | P1 |
| 8 | 快速场景模板按钮的 emoji 与文案不完全匹配（如⏱️配"赶时间吃饭"实际输入是老饕硬核场景） | P1 |

---

## 10. 后续开发注意事项

1. **不破坏 API**：`/api/decide`、`/api/replan`、`/api/diagnose` 的请求/响应结构不能向后不兼容，新增字段可以，删除/改名字段不行
2. **不破坏 DOM ID**：前端 JS 依赖的 47 个 DOM ID 不能改名或删除，修改 HTML 结构时必须同步检查 `app.js` 中的 `getElementById` / `querySelector`
3. **不破坏 JS 事件绑定**：`onclick="handleDecide()"`、`onclick="fireDemo(this)"`、`onclick="fireReplanChip(this)"` 等内联事件绑定不能被移除或改名
4. **不删除核心模块**：`services/` 下所有模块都有职责，不能随意删除或合并
5. **不随意重构**：当前代码结构清晰，模块职责明确，不要为了"更优雅"而重构
6. **优先保证比赛演示稳定**：所有改动必须先保证演示场景不出错
7. **优先提升"饭局决策 Copilot"差异化**：强化拍板、取舍、等待、Plan B 等差异点
8. **LLM 红线不可逾越**：LLM 不直接决定排名，这条原则不能破坏
9. **硬约束不能被评分压过**：约束引擎的核心逻辑不能被削弱
10. **修改代码前先跑测试**：`python -m pytest tests/ -q`
11. **不针对某几个示例输入写死结果**
12. **不改 `.env` 中的 API Key 或敏感配置**
13. **不修改 `data/restaurants.json`**，除非明确要求
14. **前端视觉语言保持统一**：奶油色背景、深墨绿主色、温暖橄榄绿、克制番茄红、复古杂志感、餐饮生活方式感、AI 决策工具感——不要改成冷冰冰 SaaS 后台、纯黑白极简、花哨营销页或赛博霓虹

---

## 11. CatPaw 协作规则

1. **上下文恢复**：每次新会话开始时，先读取本文件建立项目上下文，再开始工作
2. **改动前确认**：任何代码改动前，确认是否影响 API 兼容性、DOM ID、JS 事件绑定、前端展示、测试不变量
3. **测试驱动**：改动后运行 `python -m pytest tests/ -q`，确保无回归
4. **不改 .env**：不要修改 `.env` 中的 API Key 或敏感配置
5. **不改数据**：不要修改 `data/restaurants.json`，除非明确要求
6. **文档同步**：如果改动影响了 API 结构、DOM 结构或模块职责，更新本文件
7. **优先级排序**：P0 > 演示稳定 > P1 > 差异化 > P2
8. **增量改动**：优先在现有模块上增量开发，不创建新模块除非必要
9. **前端修改规则**：修改 HTML 结构时必须同步检查 `app.js` 中的 DOM ID 引用和事件绑定，确保不破坏交互逻辑
10. **不自动 commit**：所有改动完成后不要自动 git commit
11. **不把高级调试信息默认展开**：评委模式、审计铁证、原始 JSON 等默认折叠
12. **视觉风格守卫**：保持奶油色+橄榄绿+深墨绿+番茄红+复古杂志风，不接受偏离项目调性的视觉方案

---

## 12. 每次重新打开项目时应该优先阅读哪些文件

按以下顺序阅读，约 10 分钟可恢复完整上下文：

| 顺序 | 文件 | 目的 |
|---|---|---|
| 1 | `docs/CATPAW_PROJECT_CONTEXT.md`（本文件） | 一站式恢复项目全貌 |
| 2 | `README.md` | 项目概述、用户流程、核心能力、技术架构 |
| 3 | `app.py` | 后端入口、API 路由、请求/响应模型、数据加载 |
| 4 | `services/agent.py` | 主流程编排、AgentContext、工具注册表（理解决策链路的核心） |
| 5 | `static/index.html` | 前端 HTML 结构、DOM ID、布局骨架 |
| 6 | `static/app.js` | 前端 JS 交互逻辑、API 调用、数据渲染、DOM ID 依赖 |
| 7 | `.env` | 当前 LLM 配置（模型、模式、超时等） |
| 8 | `nocode_api_contract.md` | API 契约、冻结字段、请求/响应结构 |

可选补充阅读（按需）：

| 文件 | 场景 |
|---|---|
| `services/intent_parser.py` | 需要理解意图解析逻辑时 |
| `services/constraint_engine.py` | 需要理解约束分层逻辑时 |
| `services/llm_interface.py` | 需要理解 LLM fallback / 缓存机制时 |
| `static/style.css` | 需要修改前端样式时 |
| `docs/demo_script.md` | 比赛演示前需要熟悉演示脚本时 |
| `docs/demo_checklist.md` | 演示前检查清单 |
| `docs/agent_design.md` | Agent 设计原则和架构决策 |

---

## 13. 开发备忘

- 本地启动：`python -m uvicorn app:app --reload --host 0.0.0.0 --port 8001`
- 测试运行：`python -m pytest tests/ -q`
- 数据质量：`python scripts/check_data_quality.py`
- 语义审计：`python scripts/run_manual_semantic_check.py`
- API 文档：http://localhost:8001/docs
- 调试页面：http://localhost:8001

---

*本文档由 CatPaw 基于代码库全量扫描生成，如需更新请重新运行上下文扫描。*
