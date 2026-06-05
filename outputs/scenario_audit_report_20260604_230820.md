# Scenario Audit Report

- Generated at: 2026-06-04T23:08:20.654209
- Target service: `http://localhost:8001`
- Scope: black-box HTTP audit; no business code is modified.

## Summary

| Metric | Value |
| --- | ---: |
| Total cases | 70 |
| Invariant checks | 128 |
| Passed cases | 68 |
| Failed cases | 2 |
| Elapsed | 114.01s |
| Pass rate | 68/70 (97.1%) |

## Category Breakdown

| Category | Total | Passed | Failed | Pass Rate |
| --- | ---: | ---: | ---: | ---: |
| 多人 | 8 | 8 | 0 | 100% |
| 等待 | 8 | 8 | 0 | 100% |
| 菜系 | 9 | 9 | 0 | 100% |
| 距离 | 8 | 6 | 2 | 75% |
| 边界 | 10 | 10 | 0 | 100% |
| 重规划 | 8 | 8 | 0 | 100% |
| 预算 | 10 | 10 | 0 | 100% |
| 饮食 | 9 | 9 | 0 | 100% |

## Failure Priority Breakdown

- **P0**: 3
- **P1**: 1
- **P2**: 0

## Failed Cases

### H06 - 距离

- Description: 可以远一点，值得跑远去吃的
- Endpoint: `/api/decide`
- HTTP status: 200
- Elapsed: 1485ms
- Request: `{"userInput": "可以远一点，值得跑远去吃的"}`
- mealIntent: `{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": false, "semanticWarnings": [], "distanceConcerned": false, "distanceToleranceMinutes": 40, "locationPreference": "no_preference"}`
- constraintProfile: `{"hardConstraints": [{"type": "distance_limit", "value": 40, "reason": "用户给出距离/到店时间上限 40 分钟", "severity": "strong"}], "strongPreferences": [{"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- topRecommendation: `{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "distanceMinutes": 28, "feasibility": {}}`
- Failed invariants:
  - `no_distance_limit_hard` [P0]: distance_limit should not be in hardConstraints: {'distance_limit'}
    - Likely files: services/intent_parser.py, services/constraint_engine.py, services/scorer.py, services/weight_profile.py

### H08 - 距离

- Description: 不远不近，大概20分钟走路能到就行
- Endpoint: `/api/decide`
- HTTP status: 200
- Elapsed: 1300ms
- Request: `{"userInput": "不远不近，大概20分钟走路能到就行"}`
- mealIntent: `{"scene": "casual", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": 20, "budgetRange": {"min": 16, "max": 24}, "budgetIntent": "target_around", "priceSensitivity": "medium", "dietConstraints": [], "avoidRisks": ["long_queue"], "waitToleranceMinutes": 20, "diningTimingIntent": "unknown", "timeFlexibility": "low", "needsPlanB": true, "semanticWarnings": [], "distanceConcerned": false, "distanceToleranceMinutes": null, "locationPreference": null}`
- constraintProfile: `{"hardConstraints": [{"type": "no_queue", "value": 20, "reason": "用户明确不想排队，长等待不能被其他软偏好覆盖", "severity": "must"}, {"type": "wait_limit", "value": 20, "reason": "用户等待容忍较低，建议控制在 20 分钟以内", "severity": "must"}], "strongPreferences": [{"type": "low_wait", "value": true, "reason": "等待成本会显著影响本次决策"}, {"type": "budget_target", "value": 20, "reason": "用户给出目标价位，接近该价位更合适"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- topRecommendation: `{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "distanceMinutes": 28, "feasibility": {}}`
- Failed invariants:
  - `distance_concerned_true` [P0]: distanceConcerned should be True, got False
    - Likely files: services/intent_parser.py, services/constraint_engine.py, services/scorer.py, services/weight_profile.py
  - `distance_tolerance_20` [P1]: distanceToleranceMinutes expected 20, got None
    - Likely files: services/intent_parser.py, services/constraint_engine.py, services/scorer.py, services/weight_profile.py
  - `distance_limit_hard` [P0]: distance_limit not in hardConstraints: {'no_queue', 'wait_limit'}
    - Likely files: services/intent_parser.py, services/constraint_engine.py, services/scorer.py, services/weight_profile.py


## Passed Cases

- A01 - 预算 - 人均100以内，别太贵 (2601ms)
- A02 - 预算 - 人均100以上，想吃好一点 (1309ms)
- A03 - 预算 - 至少150，别太寒酸 (1510ms)
- A04 - 预算 - 人均100左右 (1353ms)
- A05 - 预算 - 人均100到150都可以 (1512ms)
- A06 - 预算 - 多贵都没关系，好吃就行 (1413ms)
- A07 - 预算 - 便宜点，性价比高 (1487ms)
- A08 - 预算 - 不是越便宜越好 (1436ms)
- A09 - 预算 - 预算50以内，学生党 (1489ms)
- A10 - 预算 - 人均200到300，请客用 (1502ms)
- B01 - 菜系 - 想吃湘菜 (1455ms)
- B02 - 菜系 - 今天就吃湖南菜 (1440ms)
- B03 - 菜系 - 不要江浙菜，想吃湘菜 (1394ms)
- B04 - 菜系 - 换成日料吧 (1534ms)
- B05 - 菜系 - 只想吃火锅 (1450ms)
- B06 - 菜系 - 想吃辣一点的 (1484ms)
- B07 - 菜系 - 不是非要湘菜，大概就行 (1545ms)
- B08 - 菜系 - 来点川菜，麻辣的 (1502ms)
- B09 - 菜系 - 粤菜茶餐厅，清淡点 (1594ms)
- C01 - 饮食 - 多了一个不吃辣的人 (1375ms)
- C02 - 饮食 - 有人海鲜过敏 (1637ms)
- C03 - 饮食 - 有人吃素 (1378ms)
- C04 - 饮食 - 不吃牛羊肉 (1359ms)
- C05 - 饮食 - 带小孩，别太辣 (1662ms)
- C06 - 饮食 - 清真优先 (1542ms)
- C07 - 饮食 - 不吃生冷 (1353ms)
- C08 - 饮食 - 不是不能吃辣，只是不想太辣 (1384ms)
- C09 - 饮食 - 有人海鲜过敏，想吃日料 (1734ms)
- D01 - 多人 - 四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队 (1651ms)
- D02 - 多人 - 两个人约会，我想吃辣，她不吃辣 (1529ms)
- D03 - 多人 - 朋友想拍照，我只想好吃 (1451ms)
- D04 - 多人 - 带父母，别太吵，别太辣 (1417ms)
- D05 - 多人 - 同事聚餐，预算有限，还要体面点 (1497ms)
- D06 - 多人 - 六个人，一个吃素，两个不吃辣，预算80 (1524ms)
- D07 - 多人 - 带小孩和老人，不要太辣不要太吵 (1500ms)
- D08 - 多人 - 三个人，一个不吃辣一个不吃海鲜 (1727ms)
- E01 - 等待 - 现在就吃，不想排队 (1447ms)
- E02 - 等待 - 马上吃，快点 (1298ms)
- E03 - 等待 - 周末想找一家特别好吃的，可以提前安排 (1305ms)
- E04 - 等待 - 今晚吃，可以提前取号 (1300ms)
- E05 - 等待 - 不着急，值得等就行 (1537ms)
- E06 - 等待 - 可以等20分钟，超过就换 (1433ms)
- E07 - 等待 - 无所谓等，但味道一定要好 (1545ms)
- E08 - 等待 - 先看看有没有值得收藏的店 (1458ms)
- F01 - 重规划 - 追加不吃辣的人 (3004ms)
- F02 - 重规划 - 预算改成100以内 (2762ms)
- F03 - 重规划 - 这家满了，换一家 (2895ms)
- F04 - 重规划 - 排队要50分钟 (2958ms)
- F05 - 重规划 - 招牌菜卖完了 (2801ms)
- F06 - 重规划 - 不想走远了 (2801ms)
- F07 - 重规划 - 改成约会场景 (2759ms)
- F08 - 重规划 - 可以吃辣了 (2799ms)
- G01 - 边界 - 不考虑拍照，只看味道 (1367ms)
- G02 - 边界 - 服务差点没关系 (1326ms)
- G03 - 边界 - 环境无所谓 (1336ms)
- G04 - 边界 - 不想去网红店 (1524ms)
- G05 - 边界 - 人均100以内，但要米其林环境 (1347ms)
- G06 - 边界 - 不排队，但想去最火的网红店 (1362ms)
- G07 - 边界 - 不想吃辣，但想吃重辣湘菜 (1447ms)
- G08 - 边界 - 随便 (1438ms)
- G09 - 边界 - 帮我选 (1541ms)
- G10 - 边界 - 心情不好，不想纠结 (1439ms)
- H01 - 距离 - 附近有什么好吃的 (1490ms)
- H02 - 距离 - 走路10分钟以内 (1419ms)
- H03 - 距离 - 远点也行，只要好吃 (1393ms)
- H04 - 距离 - 从公司出发，走路15分钟以内，随便吃点 (1264ms)
- H05 - 距离 - 现在就吃，不想走远，不想排队 (1348ms)
- H07 - 距离 - 地铁附近，湘菜，人均100以内 (1342ms)

## Audit Boundary

- This audit only calls the HTTP API.
- It does not modify `services/`, `app.py`, data files, API contracts, scoring, ranking, Plan B, or Replan logic.
- All data is synthetic and does not represent real consumer advice.
- Failed cases should be investigated separately.

## How to Run

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8001
python scripts/run_scenario_audit.py
```
