# Interview Guide: Meal Decision Copilot

本文用于面试前快速复习，重点讲清楚：这不是普通餐厅推荐器，而是平台评分纠偏 + 多约束饭局决策 Copilot。

## 1. 30 秒项目介绍

Meal Decision Copilot 是一个 FastAPI 驱动的 AI 饭局决策应用。它不是简单按平台分推荐餐厅，而是把用户的自然语言需求解析成预算、菜系、忌口、等待、距离、多人偏好等约束，再通过可复现的评分和决策链路输出最终选择、等待建议、点菜建议、Plan B 和 Replan。LLM 负责意图解析和解释生成，最终 ranking 不由 LLM 直接决定。

## 2. 1 分钟项目介绍

普通平台评分回答的是“大家觉得这家店怎么样”，但真实饭局更关心“这顿饭该选哪家”。高分店可能排队久、距离远、价格高，或者不适合当前多人约束；中分店可能更近、更稳、更符合预算和忌口。

这个项目接收用户输入和标签，解析成 `mealIntent`，构建 `constraintProfile`，先处理硬约束，再根据场景调整权重，对候选餐厅做平台榜和决策榜对比。输出不只是餐厅列表，而是 `finalDecision`、`waitWorthAdvice`、distance cost、`dishAdvice`、Plan B 和 Replan。

LLM 只做有边界的任务：意图解析、Replan 变化理解、解释生成。最终排序由约束和评分链路完成，这样更稳定、可测、可解释。

## 3. 3 分钟架构讲解

可以按这条链路讲：

```text
userInput
-> mealIntent
-> constraintProfile
-> candidate set
-> feasibility review
-> scoring / ranking
-> finalDecision
-> waitWorthAdvice
-> dishAdvice
-> Plan B
-> Replan
-> evaluation
```

讲解口径：

1. 用户输入自然语言，例如“约会，预算 150，不想排队，环境安静一点”。
2. 系统解析出 `mealIntent`：场景、预算、菜系偏好、忌口、等待容忍度、距离偏好、多人约束。
3. `constraintProfile` 把硬约束和软偏好分开。硬约束不能被平台高分覆盖，软偏好可以在评分中权衡。
4. 候选集先按明确约束收缩，再进入 scoring/ranking。
5. 决策链同时保留 `platformRanking` 和 `decisionRanking`，用来说明为什么本次不一定选平台分最高的店。
6. `finalDecision` 给出拍板结果，`waitWorthAdvice` 给出等待阈值，distance cost 给出到店成本，`dishAdvice` 给出推荐菜和慎点菜。
7. Plan B 不是简单第二名，而是满足关键约束的兜底方案，并带触发条件。
8. Replan 处理计划变化，例如“多了一个不吃辣的人”“这家满了”，合并变化后重新走决策链。
9. 评估侧用 pytest、data quality、manual semantic check、scenario audit 和 label leakage check 控制回归风险。

## 4. 核心技术点

- **LLM intent parsing**：把自然语言变成结构化 `mealIntent`。
- **rule fallback**：LLM 不可用或解析不稳定时，保留规则解析能力。
- **hard constraints vs soft preferences**：明确区分忌口/预算红线/菜系要求与口味、环境、拍照等偏好。
- **ranking/scoring**：最终排序由可复现链路完成，不让 LLM 直接拍板。
- **evidenceCards**：评论证据只用于解释，不直接控制最终排名。
- **Plan B**：根据关键约束生成可执行备选和触发条件。
- **Replan**：把变化理解成 delta，合并后重新决策。
- **scenario audit**：用黑盒场景验证预算、菜系、忌口、等待、距离、多人和 Replan。
- **synthetic data boundary**：所有数据是合成数据，不代表真实消费建议。

## 5. 面试高频追问与回答

### 1. 为什么不让 LLM 直接推荐餐厅？

因为最终排序需要稳定、可复现、可测试。LLM 直接排序容易受 prompt 表达影响，也难以证明硬约束一定被执行。本项目让 LLM 做理解和解释，排序交给约束和评分链路。

### 2. 硬约束和软偏好怎么区分？

硬约束是不能违反的条件，例如不吃辣、海鲜过敏、明确预算上限、明确菜系要求。软偏好是可以权衡的因素，例如环境更好、距离更近、拍照更好、服务更稳。

### 3. 如果用户输入矛盾怎么办？

先保护硬约束，再在解释中暴露冲突。如果冲突无法同时满足，系统应推荐放宽某个软偏好，或者通过 Plan B 给出备选。

### 4. Replan 如何避免旧结果污染？

Replan 不直接复用旧推荐结论，而是解析变化，合并到新的 meal intent，再重新构建约束和评分。旧结果只作为对比和解释背景。

### 5. Plan B 如何生成？

Plan B 不是简单取第二名，而是在保留关键约束的前提下选备选，并说明何时切换，例如等待超过阈值、当前店满了、出现新增忌口。

### 6. 为什么使用合成数据？

因为求职项目重点是验证 AI 应用链路、后端设计、约束建模和评估方法。真实商家/评论/排队数据需要授权和合规，不能伪装成真实平台数据。

### 7. 如何防止 hidden label 泄漏？

运行时 ranking 不应读取 hidden label 或 ground truth。hidden label 只能用于数据生成或离线评估。项目通过 label leakage check 检查高风险字段读取。

### 8. 和普通推荐系统有什么不同？

普通推荐系统通常输出排序列表；本项目输出的是饭局决策，包括为什么选、最多等多久、怎么点菜、什么时候换、计划变化后如何重拍板。

### 9. 如果接入真实业务数据，下一步怎么做？

先定义授权数据接口，把真实商家、菜单、排队、距离、评论作为 adapter 接入；再补日志、监控、模型调用治理、缓存、评估集和用户反馈闭环。

### 10. 为什么适合 AI 应用开发岗位？

它不是单点模型调用，而是把 LLM、后端 API、业务约束、可解释输出、Plan B、Replan 和评估脚本串成一个完整 AI 应用流程。

### 11. 为什么说它是 Agentic Workflow，而不是普通 pipeline？

它有目标驱动的决策链：理解意图、构建约束、调用多个内部工具、复核结果、生成 Plan B、在环境变化后 Replan。它不是多 Agent 框架，但符合单 Agent 工具链编排的特点。

### 12. 当前最大不足是什么？

最大不足是没有授权真实数据和生产 telemetry。当前项目更适合作为 AI 应用开发能力展示，而不是证明真实平台推荐效果。

## 6. 不应该夸大的点

- 不使用真实美团/大众点评数据；
- 不识别真实刷评；
- 不预测真实排队；
- 不声称线上业务提升；
- 不声称企业级 Agent 平台；
- 不声称 LLM 决定最终 ranking；
- 不声称 proxy evaluation 等于真实线上效果。

## 7. 简历 Bullet 建议

- 构建 FastAPI 饭局决策 Copilot，将自然语言需求解析为 `mealIntent` 和 `constraintProfile`，支持预算、菜系、忌口、等待、距离和多人偏好建模。
- 设计平台榜 vs 决策榜重排链路，使用可复现 scoring/ranking 执行最终排序，LLM 仅用于意图解析、Replan 变化理解和解释生成。
- 实现 `finalDecision`、`waitWorthAdvice`、distance cost、`dishAdvice`、Plan B、Replan 等结构化输出，提升项目从“推荐列表”到“可执行决策”的完整度。
- 补充 scenario audit、manual semantic check、data quality、label leakage check 等验证脚本，用 70 个黑盒场景检查预算、菜系、忌口、等待、距离和 Replan 行为。
- 明确 synthetic data 边界，不声称真实平台数据、真实排队预测或真实业务指标，用于展示 AI 应用开发、后端 API 和 Agentic Workflow 设计能力。
