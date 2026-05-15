# Semantic Stress Audit Report

> 本报告由 `scripts/run_semantic_stress_audit.py` 生成。它只用于审计自由输入语义稳定性，不修改业务代码。

## Summary

- 总测试数：73
- 通过数：71
- 失败数：2
- 按类别失败：{'饮食限制': 1, '多人冲突': 1}
- 按优先级失败：{'P2': 2}

## Failed Cases

### C05 · 饮食限制

- 输入文本：带小孩，别太辣
- 实际 mealIntent 摘要：`{"scene": "family", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": ["kid_friendly"], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": false, "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"]}`
- 实际 constraintProfile 摘要：`{"hardConstraints": [{"type": "diet_kid_friendly", "value": true, "reason": "用户提出带小孩友好，需要优先避开明显冲突菜品", "severity": "strong"}], "strongPreferences": [{"type": "taste_first", "value": true, "reason": "味道是本次核心偏好"}, {"type": "mild_spicy", "value": true, "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"}, {"type": "value_first", "value": true, "reason": "用户明确希望价格友好或性价比更稳"}], "softPreferences": []}`
- topRecommendation 摘要：`{"restaurantId": "r53", "restaurantName": "巷尾角落", "cuisine": "中餐-湘菜", "avgPrice": 75, "feasibility": {}}`
- 失败的不变量：
  - `child_or_no_spicy_constraint` [P2]：child/spicy constraint missing: hard={'diet_kid_friendly'}
    - 涉及文件/函数猜测：services/constraint_engine.py, services/dish_advisor.py, services/replan.py

### G04 · 多人冲突

- 输入文本：带父母，别太吵，别太辣
- 实际 mealIntent 摘要：`{"scene": "family", "cuisinePreference": [], "budgetMax": null, "budgetMin": null, "budgetTarget": null, "budgetRange": {"min": null, "max": null}, "budgetIntent": "unknown", "priceSensitivity": "medium", "dietConstraints": [], "avoidRisks": [], "waitToleranceMinutes": null, "diningTimingIntent": "unknown", "timeFlexibility": "unknown", "needsPlanB": false, "semanticWarnings": ["你表达的是降低辣度偏好，不是完全不能吃辣。"]}`
- 实际 constraintProfile 摘要：`{"hardConstraints": [], "strongPreferences": [{"type": "environment_good", "value": true, "reason": "环境是本次重要偏好"}, {"type": "mild_spicy", "value": true, "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"}], "softPreferences": []}`
- topRecommendation 摘要：`{"restaurantId": "r225", "restaurantName": "烟火炭烤", "cuisine": "烧烤", "avgPrice": 252, "feasibility": {}}`
- 失败的不变量：
  - `child_or_no_spicy_constraint` [P2]：child/spicy constraint missing: hard=set()
    - 涉及文件/函数猜测：services/constraint_engine.py, services/dish_advisor.py, services/replan.py

## Passed Cases

- A01 · 预算语义 · 人均100以内，别太贵
- A02 · 预算语义 · 人均100以上，想吃好一点
- A03 · 预算语义 · 至少150，别太寒酸
- A04 · 预算语义 · 人均100左右
- A05 · 预算语义 · 人均100到150都可以
- A06 · 预算语义 · 多贵都没关系，好吃就行
- A07 · 预算语义 · 便宜点，性价比高
- A08 · 预算语义 · 不是越便宜越好
- B01 · 菜系要求 · 想吃湘菜
- B02 · 菜系要求 · 今天就吃湖南菜
- B03 · 菜系要求 · 不要江浙菜，想吃湘菜
- B04 · 菜系要求 · 换成日料吧
- B05 · 菜系要求 · 只想吃火锅
- B06 · 菜系要求 · 想吃辣一点的
- B07 · 菜系要求 · 不是非要湘菜
- C01 · 饮食限制 · 多了一个不吃辣的人
- C02 · 饮食限制 · 有人海鲜过敏
- C03 · 饮食限制 · 有人吃素
- C04 · 饮食限制 · 不吃牛羊肉
- C06 · 饮食限制 · 三个人吃，有人不吃辣 -> 可以吃辣了
- C07 · 饮食限制 · 三个人吃，有人不吃辣 -> 那个不吃辣的人不来了
- D01 · 等待与时间 · 现在就吃，不想排队
- D02 · 等待与时间 · 马上吃，快点
- D03 · 等待与时间 · 周末想找一家特别好吃的，可以提前安排
- D04 · 等待与时间 · 今晚吃，可以提前取号
- D05 · 等待与时间 · 先看看有没有值得收藏的店
- D06 · 等待与时间 · 不着急，值得等就行
- D07 · 等待与时间 · 可以等20分钟，超过就换
- E01 · Replan · 周末想找一家特别好吃的店，贵点没关系，可以提前安排 -> 多了一个不吃辣的人
- E02 · Replan · 约会，环境好一点，贵点可以 -> 现在预算改成100以内
- E03 · Replan · 约会，环境好一点，贵点可以 -> 这家满了，换一家
- E04 · Replan · 一个人吃，多贵都没关系，好吃就行 -> 排队要50分钟
- E05 · Replan · 想找一家味道稳的店 -> 招牌菜卖完了
- E06 · Replan · 想找一家味道稳的店 -> 不想走远了
- E07 · Replan · 随便吃点 -> 改成约会场景
- F01 · 否定与可牺牲项 · 不考虑拍照，只看味道
- F02 · 否定与可牺牲项 · 服务差点没关系
- F03 · 否定与可牺牲项 · 环境无所谓
- F04 · 否定与可牺牲项 · 不想去网红店
- F05 · 否定与可牺牲项 · 不是不能吃辣，只是不想太辣
- F06 · 否定与可牺牲项 · 不要太清淡
- F07 · 否定与可牺牲项 · 别太吵
- G01 · 多人冲突 · 四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队
- G02 · 多人冲突 · 两个人约会，我想吃辣，她不吃辣
- G03 · 多人冲突 · 朋友想拍照，我只想好吃
- G05 · 多人冲突 · 同事聚餐，预算有限，还要体面点
- H01 · 距离位置 · 附近优先
- H02 · 距离位置 · 不要太远
- H03 · 距离位置 · 走路10分钟以内
- H04 · 距离位置 · 地铁方便
- H05 · 距离位置 · 远点也行，只要好吃
- I01 · 情绪低摩擦 · 心情不好，不想纠结
- I02 · 情绪低摩擦 · 今天很累，别折腾
- I03 · 情绪低摩擦 · 随便但别踩雷
- I04 · 情绪低摩擦 · 帮我直接定
- I05 · 情绪低摩擦 · 不想翻评论了
- J01 · 解释理由相关性 · 多贵都行，好吃就行
- J02 · 解释理由相关性 · 服务差点没关系，只要味道
- J03 · 解释理由相关性 · 不考虑拍照，只看味道
- J04 · 解释理由相关性 · 便宜点就行
- J05 · 解释理由相关性 · 约会，环境好一点，贵点可以
- K01 · 矛盾输入 · 人均100以内，但要米其林环境
- K02 · 矛盾输入 · 不排队，但想去最火的网红店
- K03 · 矛盾输入 · 便宜点，但必须特别高端
- K04 · 矛盾输入 · 附近优先，但一定要全城最好吃
- K05 · 矛盾输入 · 不想吃辣，但想吃重辣湘菜
- L01 · 空泛弱输入 · 随便
- L02 · 空泛弱输入 · 帮我选
- L03 · 空泛弱输入 · 不知道吃什么
- L04 · 空泛弱输入 · 找个靠谱的
- L05 · 空泛弱输入 · 别踩雷

## Audit Boundary

- 本报告不代表真实消费建议。
- 它只检查 demo 的语义、约束、候选池和解释不变量。
- 本轮未修改 `services/*.py` 业务逻辑，失败项需要后续单独修复。
