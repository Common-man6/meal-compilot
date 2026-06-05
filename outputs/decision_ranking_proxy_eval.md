# Decision Ranking Proxy Evaluation

Boundary: synthetic proxy evaluation only; no real platform data, no hidden labels, no real consumer outcomes.

## Summary

| Metric | Platform | Decision |
| --- | ---: | ---: |
| Hit@5 | 0.8571 | 0.8571 |
| NDCG@5 | 0.6831 | 0.9535 |
| Fake Avoid@5 | 1.0 | 1.0 |
| Middle-score Discovery@5 | 0.0571 | 0.7714 |

## Query Rows

### 约会，环境安静一点，人均150以内，不想排太久

- Platform NDCG@5: 0.3232
- Decision NDCG@5: 0.981
- Platform Top5: 金盏餐厅2, 雅集料理5, 幻彩滤镜工坊, 提香餐厅Ⅱ, 滤镜滤镜
- Decision Top5: 龙井居Ⅱ, 花间月影, 水岸轩, 巷尾角落, 港湾烧味

### 只看味道，服务差一点可以接受，别太贵

- Platform NDCG@5: 0.7607
- Decision NDCG@5: 0.9782
- Platform Top5: 松月酒馆4, 南岸西餐厅, 金鼎阁, 花境轩7, 浮光馆9
- Decision Top5: 江南轩, 灶台灶台, 辣府小炒, 烟火餐室, 老火砂锅

### 朋友聚餐，预算100左右，可以排队但不能踩雷

- Platform NDCG@5: 0.7849
- Decision NDCG@5: 0.9628
- Platform Top5: 南岸西餐厅, 松月酒馆4, 花境轩7, 山城上席, 金记粥粉面
- Decision Top5: 巷尾角落, 山城上席, 烟火炭烤, 樱割烹Ⅱ, 云隐居酒屋

### 不想去网红店，想找本地人常去的小馆

- Platform NDCG@5: 0.6941
- Decision NDCG@5: 0.9536
- Platform Top5: 松月酒馆4, 南岸西餐厅, 金鼎阁, 花境轩7, 浮光馆9
- Decision Top5: 巷尾角落, 老火砂锅, 深处山间, 小筑深处, 陶陶轩

### 带小孩，别太辣，距离近一点

- Platform NDCG@5: 0.7093
- Decision NDCG@5: 0.9525
- Platform Top5: 松月酒馆4, 花境轩7, 滤镜食社6, 南岸西餐厅, 蜜语咖啡
- Decision Top5: 苏堤本帮菜, 川巷私房菜, 辣堂江湖菜, 辣府小炒, 灶边家常菜

### 现在就吃，不想排队，帮我直接拍板

- Platform NDCG@5: 0.6954
- Decision NDCG@5: 0.9693
- Platform Top5: 南岸西餐厅, 花境轩7, 松月酒馆4, 山城上席, 金记粥粉面
- Decision Top5: 巷尾角落, 深处山间, 川巷食府, 老火砂锅, 陶陶轩

### 想吃火锅，别给我只适合拍照的店

- Platform NDCG@5: 0.814
- Decision NDCG@5: 0.8771
- Platform Top5: 老城庄, 蜀锅锅物, 锅博士火锅, 老灶火锅, 老灶小馆
- Decision Top5: 热辣锅物, 老灶火锅, 蜀锅锅物, 围炉局, 沸腾食堂
