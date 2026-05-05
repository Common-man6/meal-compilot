# 饭局决策 Copilot

> 饭局决策 Copilot 不是替代平台评分，也不是判断真实商家好坏，而是在平台评分之上增加一层 AI 决策解释能力。

## 项目简介

饭局决策 Copilot 是一个面向本地生活餐饮场景的 AI 决策助手原型。它不试图替代平台评分，也不声称基于 demo 数据判断真实商家好坏。平台评分回答的是"大家总体觉得怎么样"，但用户在真实下单前更关心"这顿饭适不适合我"。

因此，本项目在平台评分之上增加一层 AI 决策解释能力：通过自然语言和标签理解用户当前饭局需求，生成饭局画像，再结合餐厅的价格、距离、等待、口味、环境、服务、出片、近期趋势、点菜和 Plan B，输出个性化行动建议。

当前 demo 使用合成餐饮数据，仅用于验证产品逻辑、Agent 决策链路、接口结构和 NoCode 前端交互。真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、用户授权反馈和真实时间序列数据。

### 核心差异

|| | 平台评分榜 | 饭局决策榜 |
|---|---|---|
| 回答的问题 | 大家总体觉得怎么样？ | 这顿饭适不适合我？ |
| 排序依据 | 通用综合评分 | 当前饭局适配度 + 风险提示 + 等位/距离因素 |
| 典型案例 | 4.8 分综合评分最高 | 4.4 分安静店更适合当前约会需求 |

### 项目定位

- **后端**：Python FastAPI，提供 `/api/decide` 结构化 JSON 接口
- **前端正式页面**：由美团 NoCode 实现
- **本地调试页面**：`static/index.html`，仅供本地测试和备用演示

## 项目边界：本项目不做什么

1. **不替代美团/大众点评平台评分**：平台评分是通用声誉层，本项目在其之上提供个性化决策层
2. **不基于合成数据判断真实商家好坏**：demo 数据仅为验证产品逻辑，不代表真实商家情况
3. **不爬取真实平台评论**：所有评论数据为合成生成
4. **不声称能发现真实刷评店**：风险标记仅为合成数据中的信号模拟，展示平台授权数据接入后的可扩展能力
5. **不声称能预测真实店铺爆火**：趋势信号为合成时间序列模拟，当前 demo 不代表真实平台预测
6. **不提供真实消费建议**：所有推荐基于合成数据，仅供产品逻辑验证
7. **不让 LLM 直接决定最终排名**：最终排序由 mealIntent + weightProfile + score_restaurant 统一算法完成

本项目关注的是"如果平台拥有授权数据，AI 如何把评分、评论、排队、菜单、套餐和用户需求转化成更可解释的饭局决策建议"。

## 对平台的价值

1. **平台评分是通用声誉层，饭局决策 Copilot 是个性化决策层**：两者互补而非替代
2. **提升用户从浏览到下单的决策效率**：减少用户在多维度信息间反复比较的负担
3. **减少用户预期错配**：把出片店推荐给想拍照的人，把味道型小馆推荐给味道优先的人，帮助用户找到真正适合自己的店
4. **帮助不同类型商家匹配更合适的用户**：味道型小馆、安静约会店等不再被通用评分埋没
5. **将评论、榜单、排队、菜单、套餐等信息转化为行动建议**：从"信息展示"到"决策辅助"
6. **增强平台推荐解释性，而不是替代平台推荐**：用户能理解"为什么推荐这家"
7. **为 NoCode/CatPaw 场景展示一种"平台数据 + AI 决策助手"的产品形态**

## 技术栈

- **后端**：Python 3.10+ / FastAPI
- **数据**：JSON 文件（合成虚构数据，107 家餐厅，基于 11 种原型生成）
- **前端正式页面**：美团 NoCode
- **本地调试页面**：HTML / CSS / JavaScript

## 项目结构

```
meal-decision-copilot/
  app.py                 # FastAPI 主应用（API 入口）
  .env.example           # 环境变量示例（不含真实密钥）
  data/
    restaurants.json     # 合成虚构餐厅数据（107家，基于11种原型生成）
  services/
    __init__.py
    constants.py         # 评分引擎常量配置（阈值、倍率、系数集中定义）
    tag_registry.py      # 统一标签注册表（标签组 + 映射规则）
    intent_parser.py     # 饭局画像解析（自然语言 + 标签融合）
    weight_profile.py    # 动态权重生成（标签驱动，非场景驱动）
    scorer.py            # 统一评分引擎（阈值引用 constants.py）
    signal_extractor.py  # 餐厅信号抽取
    explainer.py         # 排序变化解释（基于 scoreBreakdown，不独立判断阈值）
    dish_advisor.py      # 点菜建议
    plan_b.py            # Plan B 推荐（复用主评分体系，区分明确约束和未提及要素）
    reviewer.py          # 决策审查（仅检查用户明确约束）
    llm_interface.py     # LLM 增强接口（支持 rule_only/intent_only/full 三种模式 + 超时 fallback + 缓存）
    agent.py             # Agent 主流程（串联所有子模块 + timing + aiMode）
  static/
    index.html           # 本地调试页面（非正式前端）
    style.css
    app.js
  tests/
    test_generalization.py      # 泛化性测试
    test_tag_system.py          # 标签体系测试
    test_data_integrity.py      # 数据可信性测试
    test_data_expansion.py      # 数据扩充专项测试（规模/自洽/性能/Top-K）
    test_unspecified_aspects.py # 未提及要素测试
    test_llm_integration.py     # LLM 集成与 fallback 测试
    test_copy_and_constraints.py # 文案与约束分级专项测试
  requirements.txt
  README.md
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动服务

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

### 3. 访问

- **Swagger 文档**：http://localhost:8000/docs
- **本地调试页面**：http://localhost:8000
- **健康检查**：http://localhost:8000/api/health
- **标签配置**：http://localhost:8000/api/tags

## Agent 核心流程

```
用户自然语言输入 + 标签选择
       ↓
1. parse_meal_intent       → 饭局画像（自然语言解析 + 标签融合，标签优先级高于 NLU 猜测）
       ↓
2. extract_shop_signals    → 餐厅结构化信号（规则抽取为基础 + LLM 评论信号增强）
       ↓
3. build_weight_profile    → 动态多维权重（标签驱动：priorityAspects / avoidRisks / dietConstraints 等为核心，场景仅辅助）
       ↓
4. score_restaurant        → 统一算法评分（加权 + PRIORITY_BOOST + 风险提示 + 约束分级：Hard/Soft/Info）
       ↓
5. rank_restaurants        → 双榜排序（平台评分榜 + 饭局决策榜）
       ↓
6. review_decision         → 硬约束复核（仅检查用户明确约束，未提及要素不触发硬约束失败）
       ↓
7. generate_dish_advice    → 点菜建议（推荐菜/慎点菜/饮食约束提醒/预算组合/套餐/点菜策略）
       ↓
8. generate_plan_b         → 备选方案（硬约束过滤 + 差异化 + 个性化触发条件）
       ↓
9. generate_explanation    → 解释生成（排序变化/适配度差异/提权原因，neutralInfo 不归入风险提醒）
```

## 核心原则

1. **标签不是故事按钮，而是结构化约束输入**
2. **标签不是筛选终点，而是权重和约束输入**：参与硬约束、动态权重、解释生成
3. **不针对某几个示例输入写死逻辑**
4. **不使用餐厅 name/id 做硬编码推荐**
5. **不让 LLM 直接决定最终排序**，排序必须来自 mealIntent + weightProfile + score_restaurant
6. **场景 scene 仅辅助调权，不作为唯一驱动**
7. **未提及要素不作为硬约束**：用户未提及的预算/等位/距离设为 `null`，不触发硬约束惩罚或误导性文案

## 约束分级机制

系统将用户输入分为三个层级，确保只有用户明确提到的要素才作为硬约束：

| 级别 | 含义 | 触发条件 | 评分影响 | 复核检查 | 文案处理 |
|------|------|----------|----------|----------|----------|
| **Hard（硬约束）** | 用户明确要求 | 用户直接提到预算/不想排队/距离等 | 违反则大幅扣分，产生 `constraint_level: hard` 惩罚 | 检查首选是否违反 | 明确提及约束值（如"人均 100 元在预算内"） |
| **Soft（软偏好）** | 用户偏好但不强制 | priorityAspects/photoNeed/cuisinePreference 等 | 对应维度权重提升，但违反不产生 hard 级惩罚 | 不单独检查 | 作为推荐理由提及 |
| **Info（中性信息）** | 用户未提及 | budgetMax/waitToleranceMinutes/distanceToleranceMinutes 为 `None` | 仅作轻量参考（0.1 基础权重），不触发硬约束扣分 | 记为"未提及"，始终 `passed: True` | 不暗示用户有此要求，仅陈述客观信息 |

### 关键设计

- `budgetMax = None`：用户未提预算 → 预算不作为硬约束，仅作 0.1 × weight 的轻微参考
- `waitToleranceMinutes = None`：用户未提等位 → 等位不触发超容忍惩罚，超长等位仅标记为 `info` 级提醒
- `distanceToleranceMinutes = None`：用户未提距离 → 距离不触发超容忍惩罚，远距离仅标记为 `info` 级提醒
- `explicitConstraints` / `softPreferences` / `unspecifiedAspects` 三个字段自动推断，互不重叠

### penaltyReasons 约束级别标示

评分引擎在 `penaltyReasons` 中新增 `constraint_level` 字段：

- `constraint_level: "hard"` — 用户明确要求且被违反
- `constraint_level: "info"` — 用户未提及，系统仅作信息性提醒

## 合成数据说明

### 核心前提

1. **当前 demo 使用合成虚构餐厅数据**，共 107 家，基于 11 种原型生成
2. **合成数据不是为了证明真实店铺质量**，而是用于覆盖不同餐厅类型和用户决策场景
3. **合成数据用于验证产品逻辑、Agent 决策链路、接口结构和前端交互**
4. **数据中只包含可观察特征**：口味、环境、服务、等待、价格、出片、近期趋势信号、评论风险信号
5. **数据中不包含答案标签**：如 `shouldRecommend`、`expectedRank`、`isPlanB`、`适合约会第一名` 等
6. **推荐结果由 mealIntent + weightProfile + score_restaurant 统一算法推导**，不写进数据
7. **项目通过改名测试、反事实测试、不同输入不同排序测试，避免"对着答案写过程"**

### 原型与场景覆盖

| 原型 | 特征 | 数量 | 验证场景 |
|------|------|------|----------|
| 网红出片店 | 高平台分、高拍照分、低口味、高等位 | ~5 | 规避出片与口味不匹配、不想排队 |
| 味道型小馆 | 口味高分、环境一般、价格亲民 | ~5 | 味道优先、本地人常去 |
| 约会友好店 | 环境高分、口味稳定、等位短 | ~5 | 约会场景适配 |
| 朋友聚餐性价比店 | 价格低、分量大、口味尚可 | ~5 | 预算敏感场景 |
| 快速一人食 | 出餐快、价格低、预制菜风险 | ~5 | 一人食/赶时间场景 |
| 拍照不踩雷氛围店 | 出片+味道均在线 | ~4 | 拍照但不能难吃 |
| 照骗/网红溢价店 | 极高拍照、极低口味、刷评风险 | ~4 | 规避网红溢价和照骗 |
| 老牌下滑店 | 口碑下滑、出品不稳定 | ~3 | 关注近期口碑场景 |
| 隐藏宝藏店 | 味道极佳、评论少、距离远 | ~4 | 可以远一点、味道优先 |
| 饮食限制友好店 | 素食/清淡可选、食材好 | ~4 | 饮食约束场景 |
| 商务/纪念日店 | 高端环境、服务好、价格高 | ~3 | 商务请客/纪念日场景 |

**设计原则**：
- 每种原型的餐厅属性（口味/环境/服务/风险/等位等）均按控制分布生成，而非纯随机打分
- 不同原型之间有显著差异，确保不同用户需求能匹配到不同餐厅
- 同一原型内的餐厅属性有合理浮动，避免同质化

### 近期趋势信号说明

- 数据中的 `recentTrend`（rising/stable/declining/volatile）为**合成时间序列信号模拟**
- 用于展示平台授权数据接入后可扩展的趋势识别能力
- 可用于辅助判断热度变化、营销异常和排队风险变化
- **当前 demo 不代表真实平台预测**

### 合成数据可信性保证

#### 核心承诺：推荐结论由算法推导，不写进数据

1. **本 demo 使用合成数据，但不是纯随机生成**：数据按餐厅原型控制分布生成，用于覆盖真实本地生活中的不同店铺类型（如出片型店铺、味道小馆、约会餐厅等）。

2. **原型只用于数据生成，不作为运行时推荐依据**：
   - 餐厅原型（如 `influencer_photo_shop`、`local_taste_bistro` 等）仅用于控制生成数据的属性分布
   - 原型不进入最终 `restaurants.json`
   - `score_restaurant` 不能读取原型
   - `explainer` 不能直接读取原型
   - `plan_b` 不能直接读取原型

3. **运行时推荐只使用可观察特征和统一评分算法**：
   - 数据中仅包含可观察特征字段（如 `tasteScore`、`environmentScore`、`waitingRisk` 等）
   - 不包含答案型字段（如 `bestFor`、`shouldRecommendFor`、`expectedRank`、`targetScene` 等）
   - 不包含场景答案型 tags（如 `约会推荐`、`朋友聚会`、`商务宴请`、`家庭聚餐`、`一人食`）
   - 场景适配由算法从数值特征推导（如环境分 ≥ 4.0 + 安静 → 适合约会），而非从标签读取

4. **项目通过以下测试避免"对着答案写过程"**：
   - **改名测试**：修改所有餐厅名称后，排序结果完全不变
   - **删除 tags 测试**：删除所有描述性 tags 后，算法仍能正常运行
   - **反事实因子测试**：修改属性值（如降低 waitingRisk）后，对应场景的分数应变化
   - **不同输入不同排序测试**：不同用户需求产生不同的 topRecommendation

5. **禁止的编码模式**：
   - `if restaurant["name"] == ...` — 不按店名硬编码
   - `if restaurant["id"] == ...` — 不按 ID 硬编码
   - `if restaurant["archetype"] == ...` — 不按原型硬编码
   - `if "约会首选" in tags` — 不使用答案型 tags
   - `force_top` / `expected_rank` / `target_restaurant` — 不预设推荐结果

#### 可观察特征字段清单

| 类别 | 字段 | 说明 |
|------|------|------|
| 基础信息 | id, name, cuisine, area | 标识和分类 |
| 价格 | avgPrice | 人均消费 |
| 距离 | distanceMinutes | 到达时间 |
| 平台数据 | platformRating, reviewCount | 平台评分和评论量 |
| 体验评分 | tasteScore, ingredientScore, consistencyScore, environmentScore, serviceScore, valueScore, photoSocialScore | 各维度 1-5 评分 |
| 风险标记 | waitingRisk, fakeReviewRisk, influencerHypeRisk, preparedFoodRisk | 合成风险信号 |
| 趋势 | recentTrend, recentNegativeSignals | 合成近期趋势信号 |
| 等位 | queueInfo | 合成等位信息 |
| 菜品 | recommendedDishes, riskyDishes, packages | 合成菜单数据 |
| 评论 | reviews | 合成评论 |
| 描述性标签 | tags | 可观察特征标签（如"安静氛围"、"拍照出片"、"老字号"等，不含场景结论标签） |

## AI 如何参与

### AI/LLM 主要参与

1. **理解自然语言需求**：将用户的口语化输入转化为结构化的饭局画像
2. **将用户输入和标签转化为 mealIntent**：提取场景、预算、优先维度、规避风险、饮食约束等
3. **辅助抽取评论和趋势信号**：从评论中提取口味、服务、环境等维度的语义信号
4. **生成更自然的解释**：将算法结果转化为用户可理解的自然语言行动建议
5. **进行决策复核辅助**：检查推荐是否与用户明确约束一致

### AI 不做什么

1. **LLM 不直接决定最终排名**：排序由动态权重和统一评分算法完成
2. **LLM 失败时可 fallback 到规则模式**：系统在 LLM 不可用时仍能正常输出决策结果
3. **避免黑盒推荐和演示不稳定**：算法流程可追踪、可解释，AI 增强仅为辅助

### AI 模式

系统支持三种 AI 模式：

| 模式 | 说明 |
|------|------|
| `rule_only` | 纯规则模式，不调用 LLM |
| `intent_only` | LLM 仅参与意图解析，评分和排序由规则完成 |
| `full` | LLM 参与意图解析 + 评论信号抽取 + 解释生成，评分和排序仍由规则完成 |

### Top-K LLM 处理策略

在 `full` 模式下，LLM 评论信号增强仅对排序后的 Top-K（前 10 家）餐厅执行，不对全量餐厅逐家调用 LLM：

1. **全量规则评分**：先对所有餐厅用规则方法抽取信号并评分排序
2. **Top-K LLM 增强**：仅取排序前 10 家餐厅，对其评论调用 LLM 提取语义信号
3. **信号合并**：LLM 信号（权重 0.3）与规则信号（权重 0.7）加权合并
4. **重新排序**：仅对 Top-K 增强后的信号重新排序

这种策略确保了：
- **性能保障**：LLM 调用次数 ≤ 10，不会因数据规模扩大而线性增长
- **质量保障**：LLM 增强集中在最有可能是推荐结果的候选集上
- **降级安全**：LLM 调用失败不影响主流程，系统自动 fallback 到纯规则结果

## API 接口文档

### 1. 健康检查

```
GET /api/health
```

**响应**：
```json
{
  "status": "ok",
  "message": "饭局决策 Copilot API is running (v2.0)"
}
```

---

### 2. 标签配置

```
GET /api/tags
```

返回 NoCode 前端需要的标准标签组配置。

**响应**：
```json
{
  "tagGroups": [
    {
      "group": "scene",
      "title": "场景目的",
      "tags": [
        {"value": "solo", "label": "一个人吃"},
        {"value": "friends", "label": "朋友聚餐"},
        {"value": "date", "label": "约会"},
        {"value": "family", "label": "家庭聚餐"},
        {"value": "business", "label": "商务请客"},
        {"value": "celebration", "label": "生日纪念"},
        {"value": "novelty", "label": "探店尝鲜"},
        {"value": "casual", "label": "快速解决一餐"}
      ]
    },
    {
      "group": "cuisine",
      "title": "菜系",
      "tags": [
        {"value": "中餐-川菜", "label": "川菜"},
        {"value": "中餐-湘菜", "label": "湘菜"},
        {"value": "火锅", "label": "火锅"},
        {"value": "烧烤", "label": "烤肉"},
        {"value": "日料", "label": "日料"},
        {"value": "韩餐", "label": "韩餐"},
        {"value": "西餐", "label": "西餐"},
        {"value": "中餐-江浙菜", "label": "江浙菜"},
        {"value": "中餐-粤菜", "label": "粤菜"},
        {"value": "小吃快餐", "label": "小吃快餐"},
        {"value": "甜品咖啡", "label": "甜品咖啡"},
        {"value": "素食轻食", "label": "素食轻食"},
        {"value": "any", "label": "不限菜系"}
      ]
    },
    {
      "group": "taste",
      "title": "味道",
      "tags": [
        {"value": "taste_first", "label": "味道优先"},
        {"value": "fresh_ingredient", "label": "食材新鲜"},
        {"value": "consistency", "label": "菜品稳定"},
        {"value": "signature_strong", "label": "招牌菜强"},
        {"value": "local_frequent", "label": "本地人常去"},
        {"value": "no_prepared_food", "label": "不要预制菜感"},
        {"value": "taste_baseline", "label": "不能难吃"}
      ]
    },
    {
      "group": "environment",
      "title": "环境",
      "tags": [
        {"value": "env_comfortable", "label": "环境舒服"},
        {"value": "quiet_chat", "label": "安静好聊天"},
        {"value": "photo_friendly", "label": "适合拍照"},
        {"value": "atmosphere", "label": "氛围感强"},
        {"value": "elderly_friendly", "label": "适合带长辈"},
        {"value": "kid_friendly", "label": "适合带小孩"},
        {"value": "need_private_room", "label": "需要包间"},
        {"value": "no_noisy", "label": "不要太吵"}
      ]
    },
    {
      "group": "service",
      "title": "服务",
      "tags": [
        {"value": "service_good", "label": "服务好"},
        {"value": "fast_serving", "label": "上菜快"},
        {"value": "tolerate_service", "label": "不介意服务一般"},
        {"value": "no_bad_service", "label": "不接受服务差"}
      ]
    },
    {
      "group": "price",
      "title": "价格",
      "tags": [
        {"value": "value_for_money", "label": "性价比高"},
        {"value": "budget_50", "label": "人均50以内"},
        {"value": "budget_100", "label": "人均100以内"},
        {"value": "budget_150", "label": "人均150以内"},
        {"value": "budget_200", "label": "人均200以内"},
        {"value": "can_price_high", "label": "可以贵一点"},
        {"value": "not_too_expensive", "label": "不要太贵"}
      ]
    },
    {
      "group": "convenience",
      "title": "距离与等待",
      "tags": [
        {"value": "nearby", "label": "附近优先"},
        {"value": "can_far", "label": "可以远一点"},
        {"value": "no_queue", "label": "不想排队"},
        {"value": "wait_30", "label": "可以等30分钟"},
        {"value": "wait_60", "label": "可以等60分钟"},
        {"value": "in_hurry", "label": "赶时间"},
        {"value": "online_queue", "label": "需要线上拿号"}
      ]
    },
    {
      "group": "risk",
      "title": "风险规避",
      "tags": [
        {"value": "no_influencer", "label": "不要网红溢价"},
        {"value": "no_photo_trap", "label": "不要照骗"},
        {"value": "no_fake_reviews", "label": "不要刷评感"},
        {"value": "no_fail", "label": "不要踩雷"},
        {"value": "no_hygiene_risk", "label": "不要卫生风险"},
        {"value": "no_long_queue", "label": "不要排队太久"},
        {"value": "no_declining", "label": "不要近期口碑下滑"}
      ]
    },
    {
      "group": "diet",
      "title": "饮食限制",
      "tags": [
        {"value": "no_spicy", "label": "不吃辣"},
        {"value": "light", "label": "清淡一点"},
        {"value": "vegetarian", "label": "素食"},
        {"value": "no_raw", "label": "不吃生食"},
        {"value": "allergy_seafood", "label": "海鲜过敏"},
        {"value": "no_alcohol", "label": "不喝酒"}
      ]
    },
    {
      "group": "feature",
      "title": "额外需求",
      "tags": [
        {"value": "need_dish_advice", "label": "想知道点什么"},
        {"value": "need_plan_b", "label": "需要Plan B"},
        {"value": "follow_trend", "label": "关注近期口碑"},
        {"value": "see_ranking_reason", "label": "想看排序原因"},
        {"value": "see_dish_trap", "label": "想看点菜避坑"},
        {"value": "see_package_value", "label": "想看套餐是否划算"}
      ]
    }
  ]
}
```

---

### 3. 饭局决策主接口

```
POST /api/decide
```

**请求体**：

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| userInput | string | 否 | "" | 用户自然语言输入 |
| selectedTags | array | 否 | [] | 用户选择的标签列表（支持新旧格式，见下方说明） |

**selectedTags 支持两种格式（可混用）：**

**旧格式（纯字符串，向后兼容）：**
```json
{
  "userInput": "今晚约会，预算150，不想排队，味道不能翻车",
  "selectedTags": ["约会推荐", "不想排队", "不能难吃"]
}
```

**新格式（结构化对象，推荐）：**
```json
{
  "userInput": "今晚约会，预算150，不想排队",
  "selectedTags": [
    {"group": "scene", "value": "date", "label": "约会"},
    {"group": "taste", "value": "taste_first", "label": "味道优先"},
    {"group": "price", "value": "budget_150", "label": "人均150以内"}
  ]
}
```

后端会自动将两种格式 normalize 为统一的内部 Tag 对象，然后映射到 mealIntent 的结构化字段。

**特殊场景**：
- 仅自然语言、无标签：`{"userInput": "和对象吃饭，人均150以内，别太吵", "selectedTags": []}`
- 仅标签、无自然语言：`{"userInput": "", "selectedTags": [{"group": "taste", "value": "taste_first", "label": "味道优先"}, {"group": "price", "value": "budget_100", "label": "人均100以内"}]}`

**标签到 mealIntent 的映射规则**：

| 标签 value | 映射字段 | 映射类型 |
|------------|---------|---------|
| date / friends / family / ... | scene | override |
| 中餐-川菜 / 日料 / ... | cuisinePreference | append |
| taste_first / fresh_ingredient / ... | priorityAspects | append |
| no_spicy / vegetarian / ... | dietConstraints | append |
| no_queue / in_hurry | waitToleranceMinutes | override |
| nearby / can_far | distanceToleranceMinutes | override |
| budget_50 / budget_100 / ... | budgetMax | override |
| photo_friendly | photoNeed | override |
| no_influencer / no_fake_reviews / ... | avoidRisks | append |
| tolerate_service / can_far | toleratedWeaknesses | append |
| need_plan_b | needsPlanB | flag |
| need_dish_advice | needsDishAdvice | flag |
| see_package_value | needsPackageAdvice | flag |

**映射类型说明**：
- `override`：标签值直接覆盖（标签优先级高于 NLU 猜测）
- `append`：追加到列表（去重）
- `flag`：设置布尔标记

---

**响应体**：

```json
{
  "mealIntent": {
    "scene": "date",
    "budgetMax": 150,
    "partySize": 2,
    "cuisinePreference": [],
    "dietConstraints": [],
    "priorityAspects": ["taste", "environment", "consistency"],
    "toleratedWeaknesses": [],
    "avoidRisks": ["long_queue"],
    "waitToleranceMinutes": 15,
    "distanceToleranceMinutes": 25,
    "photoNeed": "nice_to_have",
    "riskTolerance": "low",
    "needsDishAdvice": true,
    "needsPlanB": true,
    "needsPackageAdvice": false,
    "wantsLocal": false,
    "conflictPoints": []
  },
  "weightProfile": {
    "weights": {
      "platform_rating": 0.5,
      "taste_score": 2.0,
      "ingredient_score": 1.05,
      "...": "..."
    },
    "explanations": [
      {
        "reason": "您优先「口味」",
        "affected_weights": ["口味评分", "食材评分", "稳定性评分"],
        "direction": "boost"
      }
    ]
  },
  "platformRanking": [
    {
      "restaurant": { "id": "r16", "name": "鮨的场", "platformRating": 4.9, "..." : "..." },
      "rank": 1,
      "score": 4.9
    }
  ],
  "decisionRanking": [
    {
      "restaurant": { "id": "r03", "name": "月影轩", "tasteScore": 4.3, "..." : "..." },
      "rank": 1,
      "score": 3.95,
      "scoreBreakdown": {
        "taste": 0.825,
        "ingredient": 0.55,
        "...": "..."
      },
      "boostReasons": [
        { "type": "within_budget", "description": "人均 148 元在预算 150 元内", "dimension": "budget_match" }
      ],
      "penaltyReasons": []
    }
  ],
  "topRecommendation": {
    "restaurantId": "r03",
    "restaurantName": "月影轩",
    "recommendationReasons": ["..."],
    "riskWarnings": [],
    "recentTrendSummary": "近期趋势信号稳定（合成数据）",
    "dishAdviceSummary": "推荐：龙井虾仁、东坡肉；慎点：蟹粉小笼",
    "intentMatchScore": 79,
    "oneLiner": "人均 148 元在预算 150 元内，推荐选择"
  },
  "downgradedHighScoreShops": [
    {
      "restaurant": { "id": "r01", "name": "云栖花舍", "..." : "..." },
      "platformRank": 1,
      "decisionRank": 5,
      "downgradeReasons": [
        { "type": "queue_exceeds_tolerance", "description": "等位约 95 分钟，超出您 15 分钟的容忍" }
      ]
    }
  ],
  "whyRankingChanged": "【为什么不是简单按平台评分排序？】\n...",
  "dishAdvice": {
    "restaurantId": "r03",
    "restaurantName": "月影轩",
    "recommendedDishes": [
      { "name": "龙井虾仁", "reason": "虾仁鲜嫩，茶香清雅，招牌必点", "referencePrice": 88 }
    ],
    "riskyDishes": [
      { "name": "蟹粉小笼", "reason": "非蟹季出品一般，性价比低", "referencePrice": 58 }
    ],
    "dietWarnings": [],
    "budgetCombo": {
      "totalPrice": 194,
      "dishes": ["龙井虾仁", "东坡肉", "桂花糖藕"],
      "suitPartySize": 2,
      "comment": "精致双人组合：龙井虾仁 + 东坡肉 + 桂花糖藕，总价 194 元，适合两人分享"
    },
    "recommendedPackage": {
      "name": "月下双人约会套餐",
      "price": 288,
      "reason": "单点约 340 元，套餐省 52 元，适合约会分享"
    },
    "orderingStrategy": "约会推荐少而精，注重颜值和口味平衡；两人用餐推荐2-3个菜加主食；人均 148 元在预算 150 元内；优先点招牌菜，口味最有保障"
  },
  "planB": {
    "restaurant": { "id": "r04", "name": "星河酒馆", "..." : "..." },
    "triggerConditions": ["如果月影轩现场等待超过 15 分钟", "如果到店发现氛围不适合约会"],
    "tradeOffSummary": "等位更短（0 分钟 vs 0 分钟），菜系不同（中餐-江浙菜 vs 中餐-江浙菜）",
    "constraintGuarantees": ["人均 98 元在预算 150 元内", "等位约 0 分钟在容忍范围内"]
  },
  "decisionReview": {
    "passed": true,
    "checks": [
      { "name": "预算硬约束", "passed": true, "detail": "首选在预算范围内" },
      { "name": "等位硬约束", "passed": true, "detail": "首选等位约 0 分钟" },
      { "name": "口味底线", "passed": true, "detail": "首选口味评分 4.3" }
    ],
    "suggestions": []
  },
  "explanation": {
    "rankingLogicSummary": "基于您的饭局需求（约会，预算 150 元/人，优先口味/环境）...",
    "keyDifferencesFromPlatform": ["云栖花舍：平台第1 → 决策第5，原因：..."],
    "overallAdvice": "..."
  },
  "llmExplanation": null,
  "llmUsed": false,
  "agentTrace": [
    { "step": "start", "detail": "开始决策，用户输入: 今晚约会，预算150，不想排队，味道不能翻车", "timestamp": 1746300000 },
    { "step": "parse_intent", "detail": "规则解析完成", "timestamp": 1746300001 },
    { "step": "extract_signals", "detail": "已为 107 家餐厅抽取信号", "timestamp": 1746300002 },
    { "step": "build_weights", "detail": "动态权重生成完成", "timestamp": 1746300003 },
    { "step": "rank", "detail": "双榜排序完成", "timestamp": 1746300004 },
    { "step": "dish_advice", "detail": "点菜建议生成完成（融合饭局画像）", "timestamp": 1746300005 },
    { "step": "plan_b", "detail": "Plan B 生成: True", "timestamp": 1746300006 },
    { "step": "final_review", "detail": "最终审查通过", "timestamp": 1746300007 }
  ],
  "downgradeSuggestions": [],
  "dataDisclaimer": "⚠️ 本 demo 使用合成餐饮数据..."
}
```

---

### 4. 体检单店

```
POST /api/diagnose
```

针对指定餐厅，基于用户饭局画像生成适配分析。回答"这家店适不适合我这次饭局"。

> **注意**：本接口基于合成数据，不声称真实体检真实商家。与 `/api/decide` 完全独立，不影响已有接口。

**请求体**：

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| restaurantId | string | 是 | — | 餐厅ID，来自 restaurants.json 的 id 字段 |
| userInput | string | 否 | "" | 用户自然语言输入 |
| selectedTags | array | 否 | [] | 用户选择的标签列表（格式与 /api/decide 相同） |

**请求示例**：

```json
{
  "restaurantId": "r03",
  "userInput": "约会，不想排队，环境安静点",
  "selectedTags": []
}
```

**响应**：

```json
{
  "restaurant": {
    "id": "r03",
    "name": "粤海阁·精致粤菜",
    "cuisine": "中餐-粤菜",
    "avgPrice": 180,
    "waitingRisk": "medium",
    "..."
  },
  "mealIntent": {
    "scene": "date",
    "priorityAspects": ["environment", "taste"],
    "avoidRisks": ["long_queue"],
    "..."
  },
  "fitScore": 3.45,
  "suitableFor": [
    "环境评分较高（0.8），符合你的environment优先需求"
  ],
  "notSuitableFor": [
    "人均 180 元，超出你 150 元预算较多"
  ],
  "strengths": [
    "环境突出（0.8）",
    "口味突出（0.7）"
  ],
  "risks": [
    "等位风险：中等"
  ],
  "waitAdvice": "该店有一定等位可能性，建议错峰前往。",
  "dishAdvice": {
    "recommendedDishes": [{"name": "招牌虾饺", "reason": "口味评分高，符合味道优先"}],
    "riskyDishes": [{"name": "避风塘炒蟹", "reason": "含海鲜，有过敏风险"}],
    "dietWarnings": [],
    "orderingStrategy": "建议2人点3-4道菜..."
  },
  "packageAdvice": {},
  "finalAdvice": "对于你的约会场景，「粤海阁·精致粤菜」适配度中等（评分 3.45），需注意：等位风险：中等。优势方面，环境评分较高（0.8），符合你的environment优先需求。",
  "dataDisclaimer": "⚠️ 本分析基于合成餐饮数据..."
}
```

**响应字段说明**：

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 精简后的餐厅信息（不含 reviews 等大体积字段） |
| mealIntent | object | 饭局画像（由 parse_meal_intent 生成） |
| fitScore | float | 适配度评分（0-5，由 score_restaurant 统一算法计算，非独立公式） |
| suitableFor | string[] | 适配维度列表，基于评分和权重变化 |
| notSuitableFor | string[] | 不适配维度列表，基于评分和约束检查 |
| strengths | string[] | 优势列表（全维度高分项，不限用户优先维度） |
| risks | string[] | 风险列表（等位/网红溢价/预制菜/刷评风险） |
| waitAdvice | string | 等位建议（基于 waitingRisk 和 waitToleranceMinutes） |
| dishAdvice | object | 点菜建议（复用 dish_advisor） |
| packageAdvice | object | 套餐推荐 |
| finalAdvice | string | 综合建议（基于适配度/硬约束/风险/优势，非固定文案） |
| dataDisclaimer | string | 数据合规声明 |

---

### 响应字段详细说明

#### mealIntent — 饭局画像

| 字段 | 类型 | 说明 | 可选值 |
|------|------|------|--------|
| scene | string | 饭局场景 | date / family / friends / business / solo / celebration / casual / late_night |
| budgetMax | int/null | 人均预算上限（元），`null` 表示用户未提及 | 用户未提时为 `null`，明确提时为具体值 |
| partySize | int | 用餐人数 | 默认 2 |
| cuisinePreference | string[] | 菜系偏好 | 如 ["中餐-川菜"] |
| dietConstraints | string[] | 饮食约束 | no_spicy / light / halal / vegetarian / allergy_seafood / no_raw |
| priorityAspects | string[] | 优先维度 | taste / environment / service / value / photo / ingredient / consistency / novelty |
| toleratedWeaknesses | string[] | 容忍短板 | environment / service / distance / wait / price / consistency |
| avoidRisks | string[] | 规避风险 | fake_reviews / influencer_hype / prepared_food / long_queue / inconsistent / hygiene / price_trap |
| waitToleranceMinutes | int/null | 等位容忍（分钟），`null` 表示用户未提及 | 用户未提时为 `null`，明确提时为具体值 |
| distanceToleranceMinutes | int/null | 距离容忍（分钟），`null` 表示用户未提及 | 用户未提时为 `null`，明确提时为具体值 |
| photoNeed | string | 拍照需求 | none / nice_to_have / important / must |
| riskTolerance | string | 风险容忍度 | very_low / low / medium / high |
| needsDishAdvice | bool | 是否需要点菜建议 | - |
| needsPlanB | bool | 是否需要备选 | - |
| needsPackageAdvice | bool | 是否需要套餐建议 | - |
| wantsLocal | bool | 偏好本地小馆 | - |
| locationPreference | string/null | 位置偏好 | nearby / mall / subway_nearby / no_preference 等，null 表示未提及 |
| distanceConcerned | bool | 是否关心距离 | true 时远距离产生软惩罚 |
| conflictPoints | string[] | 需求冲突点 | 人类可读描述 |
| explicitConstraints | string[] | 用户明确提出的硬约束 | 如 ["budget", "wait", "no_queue"] |
| softPreferences | string[] | 用户的软偏好 | 如 ["taste", "environment", "photo"] |
| unspecifiedAspects | string[] | 用户未提及的要素 | 如 ["budget", "wait", "distance"]，不作为硬约束 |

#### weightProfile — 动态权重

| 字段 | 类型 | 说明 |
|------|------|------|
| weights | object | 15 个维度的权重值，如 taste_score: 2.0, budget_match: 0.6 |
| explanations | array | 权重调整解释，每项含 reason / affected_weights / direction |

#### platformRanking / decisionRanking — 排序榜

每项包含：

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 餐厅精简对象（见下方 restaurant 字段表） |
| rank | int | 排名 |
| score | float | 分数（平台评分 / 决策评分） |
| scoreBreakdown | object | 仅 decisionRanking，各维度得分明细 |
| boostReasons | array | 仅 decisionRanking，加分原因 [{type, description, dimension}] |
| penaltyReasons | array | 仅 decisionRanking，扣分原因 [{type, description, dimension}] |

#### restaurant 精简对象（排序榜和 planB 中使用）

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
| tags | string[] | 标签 |
| tasteScore | float | 口味评分 (1-5) |
| ingredientScore | float | 食材评分 (1-5) |
| consistencyScore | float | 稳定性评分 (1-5) |
| environmentScore | float | 环境评分 (1-5) |
| serviceScore | float | 服务评分 (1-5) |
| valueScore | float | 性价比评分 (1-5) |
| photoSocialScore | float | 拍照社交评分 (1-5) |
| waitingRisk | string | 等位风险：none / low / medium / high / extreme |
| fakeReviewRisk | string | 刷评风险信号：none / low / medium / high |
| influencerHypeRisk | string | 网红溢价风险信号：none / low / medium / high |
| preparedFoodRisk | string | 预制菜风险信号：none / low / medium / high |
| recentTrend | string | 近期趋势信号：rising / stable / declining / volatile |

#### topRecommendation — 首选推荐

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurantId | string | 餐厅 ID |
| restaurantName | string | 餐厅名称 |
| recommendationReasons | string[] | 推荐理由列表 |
| riskWarnings | string[] | 风险提示列表 |
| recentTrendSummary | string | 近期趋势信号摘要 |
| dishAdviceSummary | string | 点菜建议摘要 |
| intentMatchScore | int | 当前饭局适配度分数（百分制） |
| oneLiner | string | 一句话总结 |

#### downgradedHighScoreShops — 适配度差异说明

每项包含：

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 餐厅精简对象 |
| platformRank | int | 平台榜排名 |
| decisionRank | int/null | 决策榜排名（null 表示跌出 Top5） |
| downgradeReasons | array | 适配度差异原因 [{type, description}] |

#### dishAdvice — 点菜建议（融合饭局画像）

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurantId | string | 餐厅 ID |
| restaurantName | string | 餐厅名称 |
| recommendedDishes | array | 推荐菜品（按 priorityAspects 排序 + dietConstraints 过滤） [{name, reason, referencePrice}] |
| riskyDishes | array | 慎点菜品（原有 + 饮食约束冲突菜品自动扩展） [{name, reason, referencePrice}] |
| dietWarnings | string[] | 饮食约束风险提醒（如"该店为川菜馆，大部分菜品偏辣"） |
| budgetCombo | object/null | 预算内组合（按场景+优先维度智能选菜） {totalPrice, dishes[], suitPartySize, comment} |
| recommendedPackage | object/null | 推荐套餐（结合场景偏好+饮食约束） {name, price, reason} |
| orderingStrategy | string | 点菜策略建议（综合场景/人数/饮食约束/优先维度） |

#### planB — 备选方案（尊重预算和硬约束）

| 字段 | 类型 | 说明 |
|------|------|------|
| restaurant | object | 备选餐厅精简对象（已通过硬约束过滤） |
| triggerConditions | string[] | 个性化触发条件（基于 meal_intent 生成） |
| tradeOffSummary | string | 权衡说明（详细优劣标注） |
| constraintGuarantees | string[] | 硬约束保障说明（如"人均 98 元在预算 150 元内"） |

#### decisionReview — 决策审查

| 字段 | 类型 | 说明 |
|------|------|------|
| passed | bool | 是否全部检查通过 |
| checks | array | 检查项 [{name, passed, detail}] |
| suggestions | string[] | 建议列表 |

#### explanation — 全局解释

| 字段 | 类型 | 说明 |
|------|------|------|
| rankingLogicSummary | string | 排序逻辑摘要 |
| keyDifferencesFromPlatform | string[] | 与平台评分的关键差异 |
| overallAdvice | string | 总体建议 |

#### llmExplanation — LLM 增强解释

| 字段 | 类型 | 说明 |
|------|------|------|
| llmExplanation | string/null | LLM 生成的自然语言解释（无 LLM 时为 null） |
| llmUsed | bool | 是否使用了 LLM 增强 |
| aiMode | string | AI 模式标签：rule / llm_intent_only / llm_enhanced |
| llmUsedFor | string[] | LLM 参与的步骤列表 |
| llmWarnings | string[] | LLM 相关警告信息 |

#### timing — 性能计时

| 字段 | 类型 | 说明 |
|------|------|------|
| totalMs | int | 总耗时（毫秒） |
| intentParsingMs | int | 意图解析耗时（毫秒） |
| rankingMs | int | 排序耗时（毫秒） |

#### agentTrace — Agent 执行追踪

| 字段 | 类型 | 说明 |
|------|------|------|
| step | string | 步骤名称（start / parse_intent / extract_signals / build_weights / rank / pre_review / dish_advice / plan_b / final_review） |
| detail | string | 步骤详情描述 |
| timestamp | float | 时间戳 |

#### downgradeSuggestions — 降级建议

| 字段 | 类型 | 说明 |
|------|------|------|
| downgradeSuggestions | string[] | 最终审查未通过时的降级建议 |

---

## NoCode 前端对接指南（接口已冻结 v2.0）

### 调用方式

```
POST /api/decide
Content-Type: application/json

{
  "userInput": "用户自然语言",
  "selectedTags": [
    {"group": "scene", "value": "date", "label": "约会"},
    {"group": "taste", "value": "taste_first", "label": "味道优先"}
  ]
}
```

### 标签配置获取

```
GET /api/tags
```

返回完整的标签组配置，前端应按标签组渲染多选组件。

### 前端展示建议

| 区域 | 使用字段 | 展示方式 |
|------|---------|---------|
| 用户画像卡片 | mealIntent | 展示场景/预算/优先维度/规避风险/饮食约束 |
| 双榜对比 | platformRanking + decisionRanking | 左右对比或上下对比列表 |
| 首选推荐卡 | topRecommendation | 突出推荐理由 + 风险提示 + 适配度 |
| 排序变化解释 | whyRankingChanged | 展示为文本段落 |
| 适配度差异 | downgradedHighScoreShops | 展示店铺名 + 适配度差异原因 |
| 点菜建议 | dishAdvice | 推荐菜/慎点菜/饮食约束提醒/套餐/点菜策略 |
| Plan B | planB | 备选店 + 触发条件 + 约束保障 |
| 审查结果 | decisionReview | 通过/未通过状态 |
| 合规声明 | dataDisclaimer | 页脚展示 |

### 权重可视化

`weightProfile.weights` 包含 15 个维度的权重值，可用于雷达图或其他可视化。

`weightProfile.explanations` 包含权重调整的解释，可用于说明为什么某个维度权重较高。

### 标签不是固定答案的证明

标签参与的是 mealIntent 和 weightProfile 的生成，而非直接对应推荐结果：

1. **味道优先**标签 → `priorityAspects: ["taste"]` → 提高 taste_score / ingredient_score / consistency_score 权重
2. **适合拍照**标签 → `priorityAspects: ["photo"]` + `photoNeed: "important"` → 提高 photo_social_score / environment_score 权重
3. **不吃辣**标签 → `dietConstraints: ["no_spicy"]` → 提高 diet_constraint_match 权重 + 对川湘菜馆降权/提醒
4. **人均100以内**标签 → `budgetMax: 100` → 提高 budget_match 权重 + 预算敏感场景增强
5. **不想排队**标签 → `waitToleranceMinutes: 15` + `avoidRisks: ["long_queue"]` → 提高 waiting_risk 权重

不同标签组合产生不同的 weightProfile，进而产生不同的排序结果。排序由 `score_restaurant` 统一算法完成，不硬编码任何推荐结果。

---

## 评分常量配置

评分引擎中的所有阈值、倍率和系数已集中定义在 `services/constants.py` 中，避免魔数散落在业务逻辑里。主要包含：

| 类别 | 常量 | 默认值 | 说明 |
|------|------|--------|------|
| 评分范围 | SCORE_MIN / SCORE_MAX | 0.0 / 5.0 | 决策分范围 |
| 优先维度放大 | PRIORITY_BOOST | 2.5 | 优先维度得分差异放大系数 |
| 预算匹配 | BUDGET_OVER_RATIO | 1.2 | 超预算此倍率触发 penalty |
| 预算匹配 | BUDGET_HARD_LOW_MAX | 100 | 低预算阈值（≤此值时超支为硬约束） |
| 等位匹配 | WAIT_LONG_INFO_MIN | 45 | 用户未提等位时≥此分钟→neutralInfo |
| 距离匹配 | DIST_OVER_TOLERANCE_RATIO | 1.5 | 超距离容忍此倍率→penalty |
| 风险扣分 | REVIEW_RISK_PENALTY_FACTOR | 0.3 | 刷评风险扣分系数 |
| 风险扣分 | INFLUENCER_RISK_PENALTY_FACTOR | 0.25 | 网红溢价扣分系数 |
| 风险扣分 | PREPARED_FOOD_RISK_PENALTY_FACTOR | 0.25 | 预制菜扣分系数 |
| 趋势影响 | TREND_IMPACT_FACTOR | 0.15 | 趋势对总分贡献系数 |
| 及格线/底线 | PRIORITY_WEAK_THRESHOLD | 3.5 | 优先维度评分<此值→penalty |
| 及格线/底线 | PRIORITY_SEVERE_THRESHOLD | 3.0 | 优先维度评分<此值→硬约束 |
| 拍照底线 | PHOTO_TASTE_FLOOR | 3.0 | 拍照场景口味最低可接受分 |

调参时只需修改 `constants.py` 中的数值，无需搜索业务代码中的硬编码值。

## 接口冻结声明

当前 `/api/decide` 和 `/api/tags` 接口的请求/响应结构已冻结（v2.0），NoCode 前端可安全对接：

- **请求体字段**：`userInput` + `selectedTags`（两种格式均可），不再变更
- **响应体字段**：`mealIntent` / `weightProfile` / `platformRanking` / `decisionRanking` / `topRecommendation` / `downgradedHighScoreShops` / `dishAdvice` / `planB` / `decisionReview` / `explanation` / `agentTrace` 等，字段名和类型不再变更
- **新增字段**：未来只可新增，不可删除或重命名现有字段
- **AI 模式**：通过 `.env` 的 `LLM_MODE` 控制（`rule_only` / `intent_only` / `full`），默认 `intent_only`

---

## 为什么这是 Agent，而不是简单 LLM API 调用

本项目采用**单主 Agent 编排多个工具模块**的架构。LLM 只负责自然语言理解、信号抽取和解释增强，最终排序由可解释算法完成。Agent 通过 `AgentContext` 保存中间状态，并通过 `agentTrace` 暴露决策链路，因此不是简单的"用户输入 → LLM 直接推荐"。

### Agent 工具链

| 工具名 | 模块 | 作用 | LLM 增强 |
|--------|------|------|----------|
| IntentParsingTool | `services.intent_parser` | 解析用户自然语言和标签，生成结构化饭局画像 | 是（intent_only/full 模式） |
| SignalExtractionTool | `services.signal_extractor` | 从餐厅数据中抽取结构化信号 | 是（full 模式，Top-K 评论信号增强） |
| WeightProfileTool | `services.weight_profile` | 根据 mealIntent 动态生成 15 维权重 | 否 |
| ScoringTool | `services.scorer` | 统一算法评分（LLM 不直接决定评分） | **否** |
| RankingTool | `services.scorer` | 双榜排序（LLM 不直接决定排名） | **否** |
| ReviewTool | `services.reviewer` | 硬约束复核 | 否 |
| DishAdviceTool | `services.dish_advisor` | 点菜建议 | 否 |
| PlanBTool | `services.plan_b` | 备选方案 | 否 |
| ExplanationTool | `services.explainer` | 解释生成 | 是（full 模式 LLM 增强解释） |

### 核心论证

1. **9 个工具模块**串行执行，不是单次 LLM 调用
2. **AgentContext 上下文传递**：每一步的输出是下一步的输入，确保一致性
3. **LLM 不决定排名**：排名来自 score_restaurant 统一算法，LLM 无法绕过
4. **agentTrace 可审计**：每一步的工具、输入、输出、耗时、回退都有记录
5. **Fallback 可靠**：LLM 失败时自动回退规则模式，结果仍然完整

### 与简单 LLM API 调用的区别

| 维度 | 简单 LLM API 调用 | 本项目 |
|------|-------------------|--------|
| 调用次数 | 1 次 LLM 调用 | 9 个工具模块串行执行，LLM 最多参与 3 个步骤 |
| 中间状态 | 无 | AgentContext 保存 mealIntent / shop_signals / weightProfile / scored_restaurants 等 |
| 排名来源 | LLM 直接输出 | ScoringTool + RankingTool 统一算法 |
| 可审计性 | 黑盒 | agentTrace 记录每一步的输入/输出/工具/耗时/回退 |
| 稳定性 | 同一输入可能不同结果 | 算法部分确定性输出，LLM 部分有 fallback |
| fallback | LLM 失败则整体失败 | LLM 失败自动回退规则模式，结果仍然可用 |

详细设计文档请参见 [docs/agent_design.md](docs/agent_design.md)。

---

## 反事实解释

反事实解释用于回答"如果用户更重视味道/拍照/低等待/预算变化，推荐是否会改变"。它不是 LLM 编造的解释，而是通过改变 mealIntent、重新生成 weightProfile、重新调用 score_restaurant 得到结果，用来体现系统的可解释性和动态决策能力。

### 设计原则

1. **真实重算**：每个反事实场景都通过修改 mealIntent → `build_weight_profile()` → `rank_restaurants()` 完整重算，不使用独立评分公式
2. **LLM 不直接排名**：反事实排名与主流程一样由 ScoringTool + RankingTool 的统一算法决定，LLM 不参与
3. **不硬编码结果**：不按餐厅 name/id 预设任何排名变化
4. **解释有依据**：summary 和 keyReason 基于权重和分数变化生成，不是固定文案

### 默认场景

| 场景 | 修改内容 |
|------|----------|
| 如果你更重视味道 | priorityAspects 增加 taste / ingredient / consistency |
| 如果你更重视拍照出片 | priorityAspects 增加 photo / environment，photoNeed = important |
| 如果你完全不想排队 | avoidRisks 增加 long_queue，waitToleranceMinutes = 15 |
| 如果预算变化 | budgetMax +50 或加入人均100限制 |

### 输出结构

```json
{
  "counterfactualExplanations": [
    {
      "scenario": "如果你更重视味道",
      "changedIntent": {
        "priorityAspectsAdded": ["consistency", "ingredient", "taste"]
      },
      "topRestaurantBefore": {
        "id": "xxx",
        "name": "xxx",
        "score": 85.2
      },
      "topRestaurantAfter": {
        "id": "yyy",
        "name": "yyy",
        "score": 88.1
      },
      "rankingChanged": true,
      "summary": "如果你更重视味道，权重最高的维度变为口味、食材、稳定性，首选从「A店」(评分 85.20) 变为「B店」(评分 88.10)。",
      "keyReason": "因为口味和食材权重上升，评分体系重新计算后排名发生了变化",
      "top3After": [
        {"id": "yyy", "name": "yyy", "score": 88.1},
        {"id": "zzz", "name": "zzz", "score": 86.5},
        {"id": "xxx", "name": "xxx", "score": 84.3}
      ]
    }
  ]
}
```

### NoCode 对接

`counterfactualExplanations` 是 `/api/decide` 新增字段，**不影响已有字段绑定**。NoCode 前端可选择性展示此字段，无需重新绑定已有字段。

---

## 数据合规声明

⚠️ 本 demo 使用合成餐饮数据，不使用真实美团/大众点评评论，不爬取平台数据，不代表真实消费建议。所有餐厅信息、评分、评论均为模拟生成，仅供产品逻辑验证和 Hackathon 演示使用，不代表真实商家情况。

数据基于 11 种餐厅原型和控制分布生成（而非纯随机打分），覆盖网红出片店、味道型小馆、约会友好店、朋友聚餐性价比店、快速一人食、拍照不踩雷氛围店、照骗/网红溢价店、老牌下滑店、隐藏宝藏店、饮食限制友好店、商务/纪念日店等典型场景。共 107 家餐厅，确保不同用户需求能匹配到差异化推荐。

真实落地需要接入平台授权评论、商家菜单、排队拿号、团购套餐、用户授权反馈和真实时间序列数据。

## 比赛答辩口径

### 30 秒介绍

饭局决策 Copilot 是一个在平台评分之上增加 AI 决策解释能力的助手原型。平台评分回答"大家总体觉得怎么样"，但用户下单前更关心"这顿饭适不适合我"——本项目通过理解用户的饭局需求，结合价格、距离、等待、口味、环境、出片、趋势和点菜建议，输出个性化行动建议。当前 demo 使用合成数据验证产品逻辑，真实落地需要接入平台授权数据。AI 辅助理解需求和生成解释，但最终排序由统一算法完成，LLM 不直接决定排名。

### 一句话定位

饭局决策 Copilot 不是替代平台评分，也不是判断真实商家好坏，而是在平台评分之上增加一层 AI 决策解释能力——根据用户当前饭局需求，把评分、价格、距离、等待、口味、环境、服务、出片、趋势、点菜和 Plan B 转化为个性化行动建议。
