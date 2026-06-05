# JD Alignment: AI 应用开发 / Agentic Workflow 岗位能力对齐

本文用于面试前复习，说明 Meal Decision Copilot 如何对应大厂 AI 应用开发、AI Agent、AI 应用后端岗位的常见 JD 信号。表述保持克制：本项目使用 synthetic data，不声称真实平台数据、真实排队预测、真实刷评识别或线上业务提升。

## 1. 岗位信号总结

这类岗位通常真正关注的是：

- 能把 LLM 接入一个可运行的业务流程，而不是只做 prompt demo；
- 有后端工程能力，能设计 API、拆分服务模块、处理异常和 fallback；
- 理解 Agentic Workflow：输入理解、状态/上下文、工具链、决策、复核、重规划；
- 关注评估、稳定性、可复现性和边界说明；
- 能把业务约束显式建模，而不是让模型自由发挥；
- 有产品意识，知道用户最终要的是可执行决策；
- 能说明生产化还缺什么，而不是把 demo 包装成线上系统。

## 2. 本项目对应能力

| JD 能力要求 | 项目对应实现 |
| --- | --- |
| AI 应用落地 | 饭局决策 Copilot，把自然语言需求转成结构化决策结果 |
| LLM 意图理解 | `intent_parser` / `mealIntent`，用于解析场景、预算、忌口、等待、距离等 |
| Agentic Workflow | decision chain、Plan B、Replan、decision review、agent trace |
| 约束决策 | `constraintProfile`、hard constraints、soft preferences、feasibility review |
| 后端 API | FastAPI、`/api/decide`、`/api/replan`、`/api/diagnose`、health check |
| 评估能力 | pytest、scenario audit、manual semantic check、data quality、label leakage check |
| 可解释性 | `evidenceCards`、`finalDecision`、ranking contrast、constraint satisfaction |
| 产品化展示 | static Web Demo 展示平台榜 vs 决策榜、Plan B、Replan、等待/距离成本 |
| 部署意识 | deploy checklist、health endpoint、verification commands |

## 3. 已具备能力

- LLM 不直接决定最终 ranking，而是用于意图解析、Replan 变化理解和解释生成；
- 约束和评分链路可复现，硬约束不会被高平台分直接压过去；
- 支持平台评分纠偏：能解释“高分但本次不优先”和“分数不是最高但更适合当前饭局”；
- 支持 Plan B，并给出触发条件和取舍说明；
- 支持 Replan，把“新增不吃辣的人”“当前店满了”等变化转成二次决策；
- 支持 distance / wait cost，让输出更像可执行饭局方案，而不是餐厅列表；
- 有测试和审计脚本，能用场景用例检查语义解析和约束行为；
- 有前端 Demo，方便 GitHub 展示和面试演示。

## 4. 当前不足

- 使用合成数据，不代表真实美团/大众点评商家、评论、菜单或排队状态；
- 不是企业级 Agent 平台，没有多租户、权限、任务调度或复杂状态管理；
- 没有真实地图、真实交通时间、真实排队预测；
- 没有真实用户长期反馈闭环；
- 后端基础设施不包含 Redis、MQ、数据库、监控、限流、权限系统；
- 评估主要验证 AI 应用决策链路，不是生产级 A/B test 或真实业务指标评估。

## 5. 后续生产化方向

这些是后续方向，不是当前已经实现的能力：

- 接入授权的真实商家、菜单、排队、距离和评论数据；
- 增加统一模型调用层：timeout、retry、成本统计、trace、fallback reason；
- 建立评估集管理，跟踪 scenario pass rate、latency、fallback rate、constraint violation rate；
- 引入用户反馈闭环，区分“用户满意”和“规则正确”；
- 增加日志、监控、告警和可观测性；
- 根据流量需要增加缓存、限流和持久化；
- 在真实业务场景下做灰度和 A/B testing。

## 6. 面试表达边界

可以说：

- “这是一个 AI 应用决策链路 demo，重点是 LLM 边界、约束建模、Plan B、Replan 和评估。”
- “项目使用合成数据验证工作流，不使用真实平台数据。”
- “LLM 不直接排序，最终排名由可复现的约束和评分链路完成。”

不要说：

- “使用真实美团/大众点评数据。”
- “可以预测真实排队。”
- “可以识别真实刷评商家。”
- “已经带来线上用户增长或业务指标提升。”
