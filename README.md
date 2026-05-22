# Meal Decision Copilot / 饭局决策 Copilot

## 1. 项目一句话

一个面向本地生活吃饭场景的 AI 决策 Copilot：把用户的自然语言需求转成饭局画像、约束和取舍，在候选餐厅中给出“选哪家、为什么、最多等多久、不行换哪家、点什么更稳”的行动建议。

平台评分告诉你“大家觉得怎样”；Meal Decision Copilot 回答“这顿饭该不该选、最多等多久、什么时候换”。

当前项目是 Hackathon 原型：后端使用 FastAPI，本地 `static/` 提供杂志风格产品演示前端（温暖橄榄绿+奶油色视觉系统），正式前端由 NoCode / CatPaw 实现。数据为虚构合成餐厅数据，用于验证产品逻辑、Agent 决策链路、接口结构和前端交互，不代表真实消费建议。

## 2. 为什么不是普通推荐榜

普通评分榜适合回答“哪家整体评价高”，但用户临下单前真正纠结的是：

- 高分店要排很久，现在到底值不值得等？
- 明确想吃湘菜，评分更高的江浙菜能不能被推荐？
- 多人聚餐里有人不吃辣、有人想拍照、还有预算上限，怎么折中？
- 价格不敏感时，为什么还要拿“性价比”当核心理由？
- 首选店满了、排队 1 小时、Plan B 也失败时，系统会不会重新判断？

本项目的差异是：

- 从评分排序到行动决策；
- 从推荐列表到拍板建议；
- 从分数解释到取舍解释；
- 从一次性推荐到计划变化后的 replan；
- 从“看起来都不错”到“这顿饭现在怎么执行”。

核心原则：

```text
少讲分数，多讲取舍。
少讲推荐，多讲拍板。
少讲功能，多讲行动建议。
```

## 3. 用户第一眼能看到什么

用户输入一句自然语言需求后，系统会输出：

1. 选哪家；
2. 一句话拍板理由；
3. 这次守住了什么、牺牲了什么；
4. 最多值得等多久；
5. 超过什么条件切 Plan B；
6. 点什么更稳，哪些菜慎点；
7. 为什么饭局决策榜和平台评分榜不一样。

示例表达：

```text
这次更像是一顿味道优先的一人食：价格不是主要限制，但等待时间是硬约束。
建议选 A，原因是口味和出品稳定，等待也更可控。
如果现场等待超过 15 分钟，直接切换 Plan B。
```

## 4. Demo 输入示例

### 示例 1：味道优先 + 价格不敏感 + 不排队

```text
一个人吃，多贵都没关系，好吃就行，不排队。
```

系统应理解：

- 一人食；
- 价格不敏感；
- 味道强优先；
- 不想排队；
- 需要 Plan B。

### 示例 2：明确菜系约束

```text
想吃湘菜，多贵都行，好吃就行。
```

系统应理解：

- 湘菜是明确菜系约束；
- 非湘菜不能因为评分更高成为首选；
- platformRanking 和 decisionRanking 都应基于本轮可用候选池。

### 示例 3：多人约束

```text
四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队。
```

系统应理解：

- 不吃辣和预算优先；
- 拍照是软偏好；
- 输出应解释谁的需求被保护、谁做了妥协。

### 示例 4：计划变化 replan

第一轮：

```text
周末想找一家特别好吃的店，贵点没关系，可以提前安排。
```

第二轮：

```text
多了一个不吃辣的人。
```

系统应理解：

- 新增硬约束；
- 原首选如果非辣适配不足，应被降权或切换；
- 新首选要更满足同行人限制。

### 示例 5：等待策略

```text
现在就吃，好吃点，但不想排队。
```

和：

```text
周末想找一家特别好吃的店，贵点没关系，可以提前安排。
```

系统会把等待视为决策成本，而不是简单负面风险：现在吃、不想排队时更应切 Plan B；提前规划时，可以给出提前取号、预约或错峰的 demo 行动建议。

## 5. 核心能力

### 5.1 MealIntent 饭局画像

系统会把自然语言解析成结构化饭局画像，包括：

- 场景：一人食、约会、朋友聚餐、家庭、商务等；
- 菜系：湘菜、川菜、日料、火锅等；
- 预算语义：上限、下限、目标值、区间、价格态度；
- 价格敏感度：价格不敏感、预算严格、性价比优先等；
- 饮食限制：不吃辣、吃素、海鲜过敏、带小孩等；
- 等待容忍：不排队、最多等多久、是否需要 Plan B；
- 时间意图：现在吃、今晚、提前规划、先看看；
- 偏好与可牺牲项：味道、环境、服务、拍照、稳定、省心等。

预算语义不会简单“看到数字就塞进 budgetMax”：

- `人均100以内` = 预算上限；
- `人均100以上` = 预算下限或偏高预算；
- `100左右` = 目标价位；
- `100到150` = 预算区间；
- `多贵都行` = 价格不敏感；
- `便宜点 / 性价比高` = value first。

### 5.2 Constraint Engine 约束引擎

系统不只是打分，而是先判断“这家店对这顿饭能不能选”。

约束分三层：

- hard constraints：明确菜系、饮食限制、预算红线、当前店不可用、不排队等；
- strong preferences：味道优先、稳定、低等待、非网红、省心等；
- soft preferences：拍照、出片、新奇、漂亮摆盘等。

硬约束不能被平台评分、味道分、环境分压过去。例如：

- 用户明确想吃湘菜，江浙菜不能靠高评分成为首选；
- 用户有不吃辣同行者，高辣且非辣选择不足的店不能靠味道分反超；
- 当前店满了或现场排队 1 小时且用户不想排，不能继续作为首选。

### 5.3 Decision Ranking 决策排序

项目同时保留两个视角：

- platformRanking：在本轮可用候选池内按平台评分排序；
- decisionRanking：结合本次饭局画像、约束和动态权重排序。

如果平台榜第一不是饭局首选，系统会解释为什么：

```text
平台评分高不等于这顿饭适合你。
这次你更重视不排队和味道稳定，所以等待风险更高的候选被降权。
```

### 5.4 Wait Strategy 等待策略

等待不是绝对坏事，而是决策成本。系统会结合：

- 是否现在就吃；
- 是否可以提前安排；
- 等待原因：味道需求、网红热度、座位少、高峰期、翻台慢；
- 是否支持取号、预约或错峰；
- Plan B 触发条件。

注意：当前只基于 demo 合成等待字段给出行动建议，不代表真实排队预测，也没有接入真实取号或预约接口。

### 5.5 Dish Advice 点菜建议

系统会基于本次饭局画像给出点菜建议：

- 推荐更稳的菜；
- 提醒慎点菜；
- 在不吃辣、吃素、过敏等约束下过滤或提示风险；
- 如果招牌菜卖完，replan 会把它作为本轮风险处理。

### 5.6 Replan 二次决策

`/api/replan` 不是开放式聊天，而是结构化二次决策。

用户计划变化时，系统会：

1. 识别变化类型；
2. 判断影响对象：当前首选、Plan B、具体餐厅、全部候选或用户偏好；
3. 合并到原饭局画像；
4. 重建约束；
5. 重新做可行性检查和排序；
6. 输出前做轻量复核；
7. 如果首选已失效，自动修复一次并切换更稳候选。

示例：

```text
到店发现要排队一小时，不想排。
```

会被理解为当前首选店现场状态变化，系统会把当前店本轮等待覆盖为约 60 分钟，并重新判断是否应切 Plan B。

## 6. 技术架构

核心链路：

```text
userInput
→ Intent Parsing
→ Semantic Consistency
→ MealIntent
→ ConstraintProfile
→ Feasibility Check
→ Candidate Set
→ WeightProfile
→ Scoring & Ranking
→ FinalDecision
→ EvidenceCards / WaitAdvice / DishAdvice / PlanB
→ Replan
```

模块说明：

- `services/intent_parser.py`：自然语言解析和语义归一；
- `services/llm_interface.py`：LLM intent parsing 与 fallback；
- `services/constraint_engine.py`：约束分层、候选可行性检查、候选池；
- `services/weight_profile.py`：根据 mealIntent 生成动态权重；
- `services/scorer.py`：统一评分与排序；
- `services/decision_maker.py`：生成 finalDecision；
- `services/evidence_cards.py`：生成证据卡片；
- `services/wait_advisor.py` / `services/wait_strategy.py`：等待建议与等待策略；
- `services/dish_advisor.py`：点菜建议；
- `services/plan_b.py`：备选方案；
- `services/replan.py`：二次决策、临时调整、复核和修复。

详细字段契约见 [nocode_api_contract.md](nocode_api_contract.md)。语义契约见 [docs/intent_semantic_contract.md](docs/intent_semantic_contract.md)。

## 7. API 快速开始

安装依赖：

```bash
pip install -r requirements.txt
```

启动服务：

```bash
python -m uvicorn app:app --reload --host 0.0.0.0 --port 8001
```

访问：

- 本地调试页：[http://localhost:8001](http://localhost:8001)
- Swagger：[http://localhost:8001/docs](http://localhost:8001/docs)
- 健康检查：[http://localhost:8001/api/health](http://localhost:8001/api/health)
- 简化健康检查：[http://localhost:8001/health](http://localhost:8001/health)

核心接口：

| Method | Path | 说明 |
|---|---|---|
| GET | `/health` | 简化健康检查 |
| GET | `/api/health` | API 健康检查 |
| GET | `/api/tags` | 标签配置 |
| POST | `/api/decide` | 主决策接口 |
| POST | `/api/replan` | 实验性二次决策接口 |
| POST | `/api/diagnose` | 单店适配体检接口 |

Render 等云端部署可使用平台注入的 `$PORT`，本地演示建议使用 `8001`，避免旧服务占用 `8000`。

## 8. API 示例

PowerShell 示例：

```powershell
$body = @{
  userInput = "一个人吃，多贵都没关系，好吃就行，不排队。"
  selectedTags = @()
  decisionStyle = "balanced"
} | ConvertTo-Json -Depth 8

Invoke-RestMethod `
  -Uri "http://localhost:8001/api/decide" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

响应中重点看这些字段：

- `mealIntent` / `mealIntentDisplay`
- `constraintProfile`
- `candidateSetScope`
- `platformRanking`
- `decisionRanking`
- `finalDecision`
- `waitWorthAdvice`
- `waitStrategyAdvice`
- `dishAdvice`
- `planB`
- `constraintSatisfaction`

完整字段说明见 [nocode_api_contract.md](nocode_api_contract.md)。

## 9. NoCode 对接说明

后端通过 FastAPI 提供结构化 API，NoCode 页面可以通过第三方接口调用：

```text
GET  {API_BASE_URL}/api/health
GET  {API_BASE_URL}/api/tags
POST {API_BASE_URL}/api/decide
POST {API_BASE_URL}/api/replan
```

注意：

- NoCode 在线页面不能直接访问 `localhost`，正式对接应使用公网 HTTPS API 地址；
- `selectedTags` 请求格式保持兼容；
- README 只保留最小对接说明，完整字段契约见 [nocode_api_contract.md](nocode_api_contract.md)；
- `static/index.html` 是本地调试页，不是正式 NoCode 前端。

## 10. 数据说明与边界

当前 demo 使用虚构合成餐厅数据：

- 约 235 家虚构餐厅；
- 结构化合成评论、菜品、等待、价格、风险和场景适配字段；
- 用于验证饭局决策链路、接口结构和交互原型。

明确边界：

- 不包含真实美团/大众点评商家数据；
- 不爬取真实平台评论；
- 不代表真实消费建议；
- 不判断真实商家好坏；
- 不声称真实预测等待、爆火或刷评；
- 不接入真实取号、预约、地图或定位能力；
- 如使用公开/旧评论语料，只用于 aspect 分布或风格校准，不复制真实评论原文、真实店名、真实用户信息。

真实落地需要平台授权数据，包括商家信息、评论、菜单、排队状态、营业状态、用户反馈等。

数据质量报告见 [docs/data_quality_report.md](docs/data_quality_report.md)。

## 11. 测试与质量保障

项目通过测试保障关键业务不变量，例如：

- “想吃湘菜”不能推荐江浙菜，除非没有可行湘菜并明确说明；
- “人均100以上”不能解析成 `budgetMax=100`；
- “多贵都行”不能形成 `budget_strict`，也不能主打性价比；
- “不吃辣”不能推荐高辣且无非辣选择的店作为首选；
- 当前店满了或现场等待过长，replan 不能继续推荐当前店；
- “不排队”应触发等待约束和 Plan B；
- Plan B 要尽量满足硬约束；
- 用户说“不考虑拍照”，解释不能主打出片；
- 用户说“服务差点没关系”，解释不能主打服务。

运行测试：

```bash
python -m pytest tests/ -q
```

## 12. Demo 展示收束

本地调试页的第一屏以 `finalDecisionText` 为主：先给出一句自然语言拍板，再展示主要理由、牺牲点、等待上限、Plan B、点菜建议和约束满足情况。

平台评分榜默认折叠在“为什么不是评分最高？”里，避免评委第一眼看到两个榜单而误以为这是普通推荐器。核心演示仍围绕三件事：

1. 明确菜系、预算、饮食等硬约束不能被高评分压过去。
2. 等待不是绝对风险，而是需要结合时间意图和等待原因处理的决策成本。
3. replan 会展示“新增变化 → 原首选为什么不稳 → 新首选为什么胜出 → 牺牲了什么”。

3 分钟演示脚本见 [docs/demo_script.md](docs/demo_script.md)。

数据质量检查：

```bash
python scripts/check_data_quality.py
```

语义审计脚本：

```bash
python scripts/run_manual_semantic_check.py
python scripts/run_semantic_stress_audit.py
```

## 12. 项目价值

从评委和平台视角看，本项目的价值在于：

- AI 不直接拍脑袋推荐，而是做自然语言语义理解；
- 约束引擎保证硬要求不被平台评分、味道分或环境分压过去；
- 决策排序解释“为什么不是平台最高分”；
- 等待、点菜、Plan B 让输出更接近真实行动；
- replan 能处理计划变化，而不是只给一次性榜单；
- 合成数据避免真实平台采集风险，重点验证决策链路和产品形态。

一句话总结：

```text
这不是餐厅推荐榜，而是把评分、等待、点菜和备选方案转成行动决策的饭局 Copilot。
```

## 13. 当前边界与后续方向

当前仍是 Hackathon 原型：

- 不接真实排队、取号、预约或地图接口；
- 不声称真实等待预测；
- 合成数据不能代表真实商家质量；
- 长期个性化学习暂未实现；
- 多轮 replan 已有原型，但还不是完整开放式聊天系统；
- 真实落地需要平台授权数据和更完整的候选召回、特征服务、监控与降级能力。

后续方向：

- 接入授权商家、评论、菜单和排队数据；
- 用户反馈闭环；
- 更强的多轮 replan；
- 更细的过敏、忌口、家庭、商务约束；
- NoCode 页面进一步收束核心展示：拍板、取舍、等待、点菜、Plan B。

## 14. 文档导航

- [nocode_api_contract.md](nocode_api_contract.md)：NoCode API 字段契约；
- [docs/intent_semantic_contract.md](docs/intent_semantic_contract.md)：MealIntent 语义契约；
- [docs/data_quality_report.md](docs/data_quality_report.md)：合成数据质量报告；
- [docs/demo_script.md](docs/demo_script.md)：演示脚本；
- [docs/submission_summary.md](docs/submission_summary.md)：提交摘要；
- [mock_response.json](mock_response.json)：主接口示例响应；
- [mock_replan_response.json](mock_replan_response.json)：replan 示例响应。
