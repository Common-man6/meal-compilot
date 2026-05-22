# 黑盒语义场景审计报告

> 生成时间：2026-05-16T13:22:12.874615
> 目标服务：`http://localhost:8001`
> 本报告由 `scripts/run_scenario_audit.py` 生成。它仅通过 HTTP API 黑盒调用进行审计，不修改任何业务代码。

## 总体结果

| 指标 | 值 |
|------|------|
| 总用例数 | 62 |
| 不变量检查总数 | 90 |
| 通过用例 | 54 |
| 失败用例 | 8 |
| 总耗时 | 130.15s |
| 通过率 | 54/62 (87.1%) |

## 分类结果

| 类别 | 总数 | 通过 | 失败 | 通过率 |
|------|------|------|------|--------|
| 多人 | 8 | 5 | 3 | 62% |
| 等待 | 8 | 7 | 1 | 88% |
| 菜系 | 9 | 9 | 0 | 100% |
| 边界 | 10 | 10 | 0 | 100% |
| 重规划 | 8 | 7 | 1 | 88% |
| 预算 | 10 | 8 | 2 | 80% |
| 饮食 | 9 | 8 | 1 | 89% |

## 失败分布（按优先级）

- **P0**：1 项
- **P1**：3 项
- **P2**：4 项

## 失败用例详情

### A05 · 预算

- **描述**：人均100到150都可以
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：55ms
- **请求体**：`{"userInput": "人均100到150都可以"}`
- **mealIntent 摘要**：`{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": 100, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "flexible", "priceSensitivity": "low", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": true, "semanticWarnings": []}`
- **constraintProfile 摘要**：`{"hardConstraints": [], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r217", "restaurantName": "辣府小炒", "cuisine": "川菜", "avgPrice": 366, "feasibility": {}}`
- **失败的不变量**：
  - `budget_range_100_150` [P1]：budget range not recognized: {'min': None, 'max': None}, intent=flexible
    - 涉及文件猜测：services/intent_parser.py, services/constraint_engine.py

### A10 · 预算

- **描述**：人均200到300，请客用
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：1457ms
- **请求体**：`{"userInput": "人均200到300，请客用"}`
- **mealIntent 摘要**：`{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": 200, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "flexible", "priceSensitivity": "low", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": true, "semanticWarnings": []}`
- **constraintProfile 摘要**：`{"hardConstraints": [], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r217", "restaurantName": "辣府小炒", "cuisine": "川菜", "avgPrice": 366, "feasibility": {}}`
- **失败的不变量**：
  - `budget_range_200_300` [P1]：budget range 200-300 not recognized: {'min': None, 'max': None}, intent=flexible
    - 涉及文件猜测：services/intent_parser.py, services/constraint_engine.py

### C05 · 饮食

- **描述**：带小孩，别太辣
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：2134ms
- **请求体**：`{"userInput": "带小孩，别太辣"}`
- **mealIntent 摘要**：`{"scene": "family", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": ["kid_friendly"], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": true, "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"]}`
- **constraintProfile 摘要**：`{"hardConstraints": [{"type": "diet_kid_friendly", "value": true, "reason": "用户提出带小孩友好，需要优先避开明显冲突菜品", "severity": "strong"}], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "mild_spicy", "value": true, "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "feasibility": {}}`
- **失败的不变量**：
  - `child_or_no_spicy_constraint` [P2]：child/spicy constraint missing: hard={'diet_kid_friendly'}
    - 涉及文件猜测：services/constraint_engine.py, services/dish_advisor.py, services/replan.py

### D04 · 多人

- **描述**：带父母，别太吵，别太辣
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：2175ms
- **请求体**：`{"userInput": "带父母，别太吵，别太辣"}`
- **mealIntent 摘要**：`{"scene": "family", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": false, "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"]}`
- **constraintProfile 摘要**：`{"hardConstraints": [], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "environment_good", "value": true, "reason": "环境是本次重要偏好"}, {"type": "mild_spicy", "value": true, "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r225", "restaurantName": "烟火炭烤", "cuisine": "烧烤", "avgPrice": 252, "feasibility": {}}`
- **失败的不变量**：
  - `child_or_no_spicy_constraint` [P2]：child/spicy constraint missing: hard=set()
    - 涉及文件猜测：services/constraint_engine.py, services/dish_advisor.py, services/replan.py

### D07 · 多人

- **描述**：带小孩和老人，不要太辣不要太吵
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：2049ms
- **请求体**：`{"userInput": "带小孩和老人，不要太辣不要太吵"}`
- **mealIntent 摘要**：`{"scene": "family", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": ["kid_friendly"], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": true, "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"]}`
- **constraintProfile 摘要**：`{"hardConstraints": [{"type": "diet_kid_friendly", "value": true, "reason": "用户提出带小孩友好，需要优先避开明显冲突菜品", "severity": "strong"}], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "mild_spicy", "value": true, "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "feasibility": {}}`
- **失败的不变量**：
  - `child_or_no_spicy_constraint` [P2]：child/spicy constraint missing: hard={'diet_kid_friendly'}
    - 涉及文件猜测：services/constraint_engine.py, services/dish_advisor.py, services/replan.py

### D08 · 多人

- **描述**：三个人，一个不吃辣一个不吃海鲜
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：2283ms
- **请求体**：`{"userInput": "三个人，一个不吃辣一个不吃海鲜"}`
- **mealIntent 摘要**：`{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": ["no_spicy", "no_seafood"], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": true, "semanticWarnings": []}`
- **constraintProfile 摘要**：`{"hardConstraints": [{"type": "diet_no_spicy", "value": true, "reason": "同行者或用户明确不能吃辣，饮食限制优先于口味偏好", "severity": "must"}, {"type": "diet_no_seafood", "value": true, "reason": "用户提出不吃海鲜，需要优先避开明显冲突菜品", "severity": "strong"}], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r122", "restaurantName": "烟火餐室", "cuisine": "小吃快餐", "avgPrice": 56, "feasibility": {}}`
- **失败的不变量**：
  - `hard_seafood_allergy` [P0]：seafood allergy hard constraint missing: diet=['no_spicy', 'no_seafood'], hard={'diet_no_seafood', 'diet_no_spicy'}
    - 涉及文件猜测：services/constraint_engine.py, services/dish_advisor.py

### E05 · 等待

- **描述**：不着急，值得等就行
- **端点**：`/api/decide`
- **HTTP 状态**：200
- **耗时**：1976ms
- **请求体**：`{"userInput": "不着急，值得等就行"}`
- **mealIntent 摘要**：`{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": [], "avoidRisks": ["long_queue"], "waitToleranceMinutes": 15, "diningTimingIntent": "unknown", "timeFlexibility": "low", "needsPlanB": true, "semanticWarnings": []}`
- **constraintProfile 摘要**：`{"hardConstraints": [{"type": "no_queue", "value": 15, "reason": "用户明确不想排队，长等待不能被其他软偏好覆盖", "severity": "must"}, {"type": "wait_limit", "value": 15, "reason": "用户等待容忍较低，建议控制在 15 分钟以内", "severity": "must"}, {"type": "distance_limit", "value": 40, "reason": "用户给出距离/到店时间上限 40 分钟", "severity": "strong"}], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "low_wait", "value": true, "reason": "等待成本会显著影响本次决策"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "feasibility": {}}`
- **失败的不变量**：
  - `not_low_time_flex` [P2]：should not be low time flexibility: low
    - 涉及文件猜测：services/intent_parser.py, services/agent.py, services/scorer.py

### F02 · 重规划

- **描述**：预算改成100以内
- **端点**：`/api/replan`
- **HTTP 状态**：200
- **耗时**：3686ms
- **请求体**：`{"baseUserInput": "约会，环境好一点，贵点可以", "changeInput": "现在预算改成100以内"}`
- **mealIntent 摘要**：`{"scene": "date", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "flexible", "priceSensitivity": "low", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": false, "semanticWarnings": []}`
- **constraintProfile 摘要**：`{"hardConstraints": [], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}], "softPreferences": []}`
- **topRecommendation**：`{"restaurantId": "r97", "restaurantName": "江南轩", "cuisine": "中餐-江浙菜", "avgPrice": 70, "feasibility": {}}`
- **失败的不变量**：
  - `replan_budget_100` [P1]：replan budgetMax expected 100, got None
    - 涉及文件猜测：services/intent_parser.py, services/constraint_engine.py

## 通过用例

- A01 · 预算 · 人均100以内，别太贵 (74ms)
- A02 · 预算 · 人均100以上，想吃好一点 (50ms)
- A03 · 预算 · 至少150，别太寒酸 (49ms)
- A04 · 预算 · 人均100左右 (63ms)
- A06 · 预算 · 多贵都没关系，好吃就行 (1789ms)
- A07 · 预算 · 便宜点，性价比高 (1867ms)
- A08 · 预算 · 不是越便宜越好 (2216ms)
- A09 · 预算 · 预算50以内，学生党 (2313ms)
- B01 · 菜系 · 想吃湘菜 (1633ms)
- B02 · 菜系 · 今天就吃湖南菜 (2101ms)
- B03 · 菜系 · 不要江浙菜，想吃湘菜 (1546ms)
- B04 · 菜系 · 换成日料吧 (1673ms)
- B05 · 菜系 · 只想吃火锅 (2141ms)
- B06 · 菜系 · 想吃辣一点的 (2163ms)
- B07 · 菜系 · 不是非要湘菜，大概就行 (2173ms)
- B08 · 菜系 · 来点川菜，麻辣的 (1575ms)
- B09 · 菜系 · 粤菜茶餐厅，清淡点 (2992ms)
- C01 · 饮食 · 多了一个不吃辣的人 (2450ms)
- C02 · 饮食 · 有人海鲜过敏 (2124ms)
- C03 · 饮食 · 有人吃素 (2107ms)
- C04 · 饮食 · 不吃牛羊肉 (2831ms)
- C06 · 饮食 · 清真优先 (2218ms)
- C07 · 饮食 · 不吃生冷 (2596ms)
- C08 · 饮食 · 不是不能吃辣，只是不想太辣 (2320ms)
- C09 · 饮食 · 有人海鲜过敏，想吃日料 (2715ms)
- D01 · 多人 · 四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队 (1590ms)
- D02 · 多人 · 两个人约会，我想吃辣，她不吃辣 (1101ms)
- D03 · 多人 · 朋友想拍照，我只想好吃 (1959ms)
- D05 · 多人 · 同事聚餐，预算有限，还要体面点 (2359ms)
- D06 · 多人 · 六个人，一个吃素，两个不吃辣，预算80 (1616ms)
- E01 · 等待 · 现在就吃，不想排队 (1989ms)
- E02 · 等待 · 马上吃，快点 (2208ms)
- E03 · 等待 · 周末想找一家特别好吃的，可以提前安排 (1731ms)
- E04 · 等待 · 今晚吃，可以提前取号 (2088ms)
- E06 · 等待 · 可以等20分钟，超过就换 (2074ms)
- E07 · 等待 · 无所谓等，但味道一定要好 (2024ms)
- E08 · 等待 · 先看看有没有值得收藏的店 (2075ms)
- F01 · 重规划 · 追加不吃辣的人 (4307ms)
- F03 · 重规划 · 这家满了，换一家 (2166ms)
- F04 · 重规划 · 排队要50分钟 (4217ms)
- F05 · 重规划 · 招牌菜卖完了 (4552ms)
- F06 · 重规划 · 不想走远了 (2004ms)
- F07 · 重规划 · 改成约会场景 (4690ms)
- F08 · 重规划 · 可以吃辣了 (3870ms)
- G01 · 边界 · 不考虑拍照，只看味道 (2113ms)
- G02 · 边界 · 服务差点没关系 (1962ms)
- G03 · 边界 · 环境无所谓 (1529ms)
- G04 · 边界 · 不想去网红店 (2077ms)
- G05 · 边界 · 人均100以内，但要米其林环境 (1987ms)
- G06 · 边界 · 不排队，但想去最火的网红店 (2003ms)
- G07 · 边界 · 不想吃辣，但想吃重辣湘菜 (2071ms)
- G08 · 边界 · 随便 (2010ms)
- G09 · 边界 · 帮我选 (2119ms)
- G10 · 边界 · 心情不好，不想纠结 (2047ms)

## 审计边界

- 本报告为纯黑盒审计，仅通过 HTTP API 调用，不 import 任何项目内部模块。
- 审计不修改 `services/*.py`、`app.py` 或数据文件中的任何业务逻辑。
- 所有数据均为合成虚构数据，不代表真实消费建议。
- 失败项需要后续单独排查修复。

## 运行方式

```bash
# 启动服务
python app.py

# 运行审计
python scripts/run_scenario_audit.py
python scripts/run_scenario_audit.py --verbose
python scripts/run_scenario_audit.py --max-cases 10
```

