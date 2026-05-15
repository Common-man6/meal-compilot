# 饭局决策 Copilot 主链路验收报告

生成时间：2026-05-15

## 1. 主链路说明

当前主链路为：

userInput
→ LLM parsing / rule fallback
→ normalize_semantic_consistency
→ mealIntent
→ constraintProfile
→ evaluate_candidate_feasibility
→ scoped candidate set
→ weightProfile
→ scoring / ranking
→ finalDecision
→ evidenceCards / waitWorthAdvice / waitStrategyAdvice / dishAdvice / planB
→ replan

关键接入点：

- `services/intent_parser.py`：规则语义解析、预算上下限、否定句、时间/等待/饮食语义、语义一致性校验。
- `services/llm_interface.py`：LLM intent parsing 与 normalize，LLM 不直接决定餐厅排序。
- `services/agent.py`：主链路编排，合并 LLM/rule intent，生成 mealIntent、constraintProfile、weightProfile，并组装返回字段。
- `services/constraint_engine.py`：构建 constraintProfile，评估 feasibility，构建 scoped candidate set，生成 constraintSatisfaction。
- `services/scorer.py`：在 scoped candidate set 内生成 platformRanking 与 decisionRanking。
- `services/plan_b.py`：从候选池中选择更稳妥的备选，优先满足硬约束。
- `services/dish_advisor.py`：根据饮食约束过滤或提示菜品风险。
- `services/replan.py`：将 changeInput 转成 operations，合并 mealIntent，重建 constraintProfile 与候选池，再重新决策。

验收结论：核心字段不是只存在于响应中，已进入 constraintProfile、candidate set、ranking、Plan B 和 replan 的主要决策链路。

## 2. 七条业务红线验收

| 红线 | 状态 | 对应测试 | 备注 |
|---|---|---|---|
| 预算上下限不能反 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_budget_semantics.py`, manual D01/D02 | `人均100以内` 形成 `budgetMax/budget_strict`；`人均100以上` 不形成 `budgetMax=100`。 |
| 明确菜系不能被其他菜系反超 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_candidate_set_scope.py`, `tests/test_cuisine_constraint.py` | `cuisine_required` 进入 hardConstraints，platformRanking 和 decisionRanking 都在同一候选池内。 |
| 饮食限制不能被口味分反超 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_constraint_engine.py`, `tests/test_constraint_replan.py` | `no_spicy` 进入 feasibility；dishAdvice 不推荐 hot 菜作为推荐菜。 |
| 当前店不可用不能继续推荐 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_replan_constraint_explanation.py` | replan “这家满了” 后当前店不再作为 afterPick。 |
| 现在吃不排队不能推荐长等待且无解释 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_timing_wait_constraints.py` | `eat_now + long_queue` 会触发 needsPlanB；若首选等待偏高，必须有等待/Plan B 解释。 |
| Plan B 必须满足硬约束 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_candidate_set_scope.py`, `tests/test_constraint_engine.py` | Plan B 优先来自同一 scoped candidate set；无法满足时需 warning。 |
| 解释不能讲用户不关心的卖点 | Pass | `tests/test_acceptance_invariants.py`, `tests/test_reason_relevance.py` | 价格不敏感/味道优先时不主打性价比；不考虑拍照时不主打拍照。 |

## 3. Unified Candidate Set Pipeline

当前候选池流程：

rawRestaurants
→ `build_candidate_set(restaurants, mealIntent, temporaryAdjustments)`
→ `eligibleCandidates / riskyCandidates / infeasibleCandidates`
→ `rankingCandidates`
→ scoped `platformRanking`
→ scoped `decisionRanking`
→ `finalDecision`
→ `planB`

验收结论：

- `platformRanking` 不再从全量店铺直接排序，而是在 `candidateScored` 中按平台评分排序。
- `decisionRanking` 使用同一 scoped candidate set。
- `finalDecision` 使用 `decisionRanking[0]`。
- `planB` 使用 `candidateScored` 作为候选来源，优先满足硬约束。
- `replan` 在 mergedMealIntent 后重新生成 decisionResult，因此会重新走 constraintProfile 与 candidate set。
- `candidateSetScope` 会暴露候选池边界、硬约束、eligible/risky/infeasible 数量与 fallback 状态。

本轮未发现需要修改业务代码的候选池 P0。

## 4. 本轮新增验收测试

新增：

- `tests/test_acceptance_invariants.py`

覆盖：

- 预算上限/下限/价格不限；
- 明确菜系与可选菜系；
- platformRanking / decisionRanking / Plan B 候选池一致性；
- no_spicy 到 feasibility 和 dishAdvice；
- replan 当前店不可用；
- eat_now + no_queue；
- reason relevance filter。

## 5. 本轮修复的 P0

本轮验收未发现需要继续修改 production 业务逻辑的 P0。

修复项仅限测试层：

- 移除了新增验收测试中的全局 `LLM_MODE=rule_only` 环境副作用。该副作用曾导致 `test_is_llm_enabled_with_env` 在同一 pytest 进程中失败；已修复，不影响业务代码。

## 6. 当前回归结果

- `python -m pytest tests/ -q`
  - 结果：677 passed, 2 warnings
  - warnings：pytest cache 路径写入 warning，不影响业务逻辑。

- `python scripts/check_data_quality.py`
  - 结果：通过，hard_errors=0。
  - 店铺数 235，评论数 2215，菜品数 2091，waitProfile 覆盖率 100%。

- `python scripts/run_manual_semantic_check.py`
  - 结果：Total 10 / Passed 10 / Failed 0 / P0 0 / P1 0。

- `python scripts/run_semantic_stress_audit.py`
  - 结果：69/73 passed。
  - 仍有 4 条审计失败记录，其中 2 条 P2、1 条 P1、1 条审计口径需要更新。

## 7. 记录但未修的 P1/P2

本轮按要求只修 P0，以下只记录：

- P1：replan “现在预算改成100以内” 的预算上限解析仍可能不稳定。建议下一轮单独修 replan delta parsing 的 budget upper bound。
- P2：带小孩/别太辣场景的审计口径与当前 `diet_kid_friendly`、`mild_spicy` 语义不完全一致。建议补充 child-friendly 约束说明与测试口径。
- P2：部分家庭场景下“不太辣”目前偏 strong preference，而不是 hard no_spicy；这符合当前语义设计，但审计报告仍可能按旧规则标失败。
- 审计口径问题：“不想吃辣，但想吃重辣湘菜”当前设计是 semanticWarnings + 不静默生成 hard no_spicy；压力脚本仍把它标为 hard_no_spicy P0，应更新审计脚本预期。

## 8. 仍有边界风险

- replan 对某些二轮预算变化仍依赖 delta parsing，稳定性低于主 `/api/decide`。
- 交通便利、带小孩、牛羊肉/清真等扩展饮食限制是轻量支持，数据字段不完整时只能 warning，不能做强事实判断。
- LLM 模式下仍依赖 normalize 与 rule merge 兜底，建议关键 demo 使用已覆盖的 golden inputs。
- `app.py` 和部分测试/文档中存在历史 mojibake 注释或字符串展示问题，运行不受影响，但影响代码可读性。

## 9. 比赛演示建议

建议主演示围绕这些已验收稳定链路：

1. “我明确想吃湘菜，多贵都行。”
2. “人均100以内，别太贵。”
3. “一个人吃，多贵都没关系，好吃就行，不排队。”
4. “多了一个不吃辣的人。”
5. 第一次决策后 replan：“这家满了。”

暂时避开：

- “现在预算改成100以内”作为 replan 重点演示；
- 需要真实交通/地铁/停车判断的输入；
- 需要精细食材过敏数据库的输入。

## 10. 后续最小优化建议

1. P1：修 replan delta parsing 对“预算改成100以内 / 人均100以内”的上限识别。
2. P1：更新 semantic stress audit 中“不想吃辣但想吃重辣湘菜”的预期，匹配当前 warning-first 设计。
3. P2：补充 child-friendly 与 mild-spicy 的约束口径。
4. P2：清理历史 mojibake 注释/测试字符串，提升工程观感。
