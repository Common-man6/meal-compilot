# MealIntent Semantic Contract V2

本项目的语义层目标不是把自然语言粗暴映射成关键词，而是把用户当前饭局需求归一成稳定的结构化 `mealIntent`，再交给 `constraintProfile`、`weightProfile` 和可解释排序使用。

## 预算字段语义

- `budgetMax`: 只表示预算上限，例如“人均100以内”“最多100”。
- `budgetMin`: 只表示预算下限，例如“人均100以上”“至少100”。
- `budgetTarget`: 表示目标价位，例如“人均100左右”。
- `budgetRange`: 表示区间，例如“人均100到150”。

禁止把所有数字都写入 `budgetMax`。例如“人均100以上”必须进入 `budgetMin`，不能当作预算上限。

## budgetIntent

- `strict_limit`: 明确预算上限，需要守住。
- `lower_bound`: 明确不想太低价，价格是下限而非上限。
- `target_around`: 目标价位附近。
- `range`: 预算区间。
- `flexible`: 预算有弹性。
- `no_limit`: 价格不是主要限制。
- `value_first`: 明确重视便宜、划算、性价比。
- `premium_preferred`: 不追求低价，更愿意为品质或体面感付费。
- `unknown`: 未明确价格态度。

## 约束分层

`constraintProfile` 分为三层：

- `hardConstraints`: 不满足就应强降权或排除，例如不吃辣、海鲜过敏、明确预算上限、当前不可用、强等待上限。
- `strongPreferences`: 重要偏好，例如味道优先、稳定、省心、低等待、不想网红。
- `softPreferences`: 加分项，例如拍照、出片、新鲜感。

## 时间意图

- `eat_now`: 现在就吃，等待成本更高。
- `later_today`: 今晚或稍后，可先确认排队/预约。
- `planned`: 周末或提前安排，等待可通过取号、预约、错峰缓解。
- `flexible`: 先看看、收藏、不急，等待不应机械一票否决。
- `unknown`: 未明确时间。

`queueMitigationAccepted=true` 只表示用户接受“提前取号/预约/错峰”这种行动建议；不代表系统接入了真实取号或真实预约能力。

## 一致性校验规则

`normalize_semantic_consistency` 会在最终返回 `mealIntent` 前执行：

- `budgetIntent=no_limit/flexible` 不生成 `budget_strict`，也不把性价比当核心理由。
- `budgetMin` 不触发预算硬约束。
- `priorityAspects` 包含 `taste` 时，`tastePriorityLevel` 不能保持 `unknown`。
- `long_queue` 或低等待容忍会触发 `needsPlanB=true`。
- `scene=solo` 会设置 `partySize=1`，但不会自动加入 `value`。
- `decisionBurden=low_friction` 会提高稳定、省心、低风险语义，不会自动变成性价比优先。

## 已知边界

- 当前仍是 demo 合成数据，不代表真实消费建议。
- LLM 只参与语义解析，不直接决定排名。
- 时间与等待策略不接真实排队、真实预约或真实取号接口。
- 语义层通过 golden tests 保证高频表达稳定，但不声称覆盖所有中文表达。
