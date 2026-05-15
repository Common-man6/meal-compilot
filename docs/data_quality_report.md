# 合成数据质量报告

本报告由 `scripts/check_data_quality.py` 生成。当前数据为合成虚构餐厅数据，仅用于验证饭局决策 Copilot 的产品逻辑和接口结构，不代表真实消费建议，也不来自真实平台评论。

## 总览

- 店铺数量：235
- 评论数量：2215
- 平均每店评论数：9.43（最少 8，最多 10）
- 菜品数量：2091
- 平均每店菜品数：8.9
- 评论重复率：0.00%

## 字段完整率

| 字段 | 覆盖率 |
|---|---:|
| `id` | 100.0% |
| `restaurantId` | 100.0% |
| `name` | 100.0% |
| `restaurantName` | 100.0% |
| `cuisine` | 100.0% |
| `avgPrice` | 100.0% |
| `platformRating` | 100.0% |
| `platformScore` | 100.0% |
| `distanceMinutes` | 100.0% |
| `area` | 100.0% |
| `businessArea` | 100.0% |
| `tasteScore` | 100.0% |
| `ingredientScore` | 100.0% |
| `environmentScore` | 100.0% |
| `serviceScore` | 100.0% |
| `valueScore` | 100.0% |
| `photoSocialScore` | 100.0% |
| `photoScore` | 100.0% |
| `consistencyScore` | 100.0% |
| `queueInfo` | 100.0% |
| `influencerHypeRisk` | 100.0% |
| `fakeReviewRisk` | 100.0% |
| `preparedFoodRisk` | 100.0% |
| `consistencyRisk` | 100.0% |
| `serviceRisk` | 100.0% |
| `noiseRisk` | 100.0% |
| `hygieneRisk` | 100.0% |
| `goodForDating` | 100.0% |
| `goodForGroup` | 100.0% |
| `goodForSolo` | 100.0% |
| `goodForPhoto` | 100.0% |
| `goodForBusiness` | 100.0% |
| `goodForKids` | 100.0% |
| `noSpicyOptions` | 100.0% |
| `vegetarianOptions` | 100.0% |
| `kidFriendly` | 100.0% |
| `groupTableAvailability` | 100.0% |
| `noiseLevel` | 100.0% |
| `perPersonBudgetFit` | 100.0% |
| `recommendedDishes` | 100.0% |
| `riskyDishes` | 100.0% |
| `dishes` | 100.0% |
| `reviews` | 100.0% |
| `priceTier` | 100.0% |
| `qualityPositioning` | 100.0% |
| `waitProfile` | 100.0% |

## 评论 Aspect 分布

| Aspect | 数量 |
|---|---:|
| taste | 917 |
| service | 626 |
| environment | 563 |
| price | 358 |
| wait | 225 |
| noise | 224 |
| photo | 208 |
| location | 154 |
| dish | 145 |

## 场景覆盖分布
- `goodForDating`：medium: 169, low: 10, high: 56
- `goodForGroup`：medium: 109, low: 39, high: 87
- `goodForSolo`：low: 88, medium: 117, high: 30
- `goodForPhoto`：high: 60, low: 113, medium: 62
- `goodForBusiness`：medium: 142, low: 32, high: 61
- `goodForKids`：medium: 125, low: 18, high: 92

## 风险信号分布
- `influencerHypeRisk`：high: 25, low: 69, medium: 23, none: 118
- `fakeReviewRisk`：none: 219, low: 7, medium: 9
- `preparedFoodRisk`：none: 199, high: 5, low: 8, medium: 23
- `consistencyRisk`：low: 156, none: 43, medium: 32, high: 4
- `serviceRisk`：medium: 133, high: 6, none: 26, low: 70
- `noiseRisk`：medium: 176, high: 19, none: 31, low: 9
- `hygieneRisk`：none: 207, low: 28

## 餐厅原型分布

| 原型 | 数量 |
|---|---:|
| 不吃辣友好 | 65 |
| 高出片/网红溢价 | 32 |
| 约会/商务但价格高 | 24 |
| 高分但排队久 | 19 |
| 味道好但环境差 | 18 |
| 预算友好但服务一般 | 14 |
| 距离远但值得去 | 13 |
| 距离近但综合一般 | 12 |
| 素食友好 | 11 |
| 环境好但菜一般 | 10 |
| 均衡/其他 | 9 |
| 适合多人但不适合约会 | 6 |
| 套餐划算 | 1 |
| 安静但不出片 | 1 |

## 菜品辣度分布

| 辣度 | 数量 |
|---|---:|
| none | 959 |
| mild | 750 |
| medium | 230 |
| hot | 152 |

## 菜品名称质量

- 总菜品数：2091
- 平均每店菜品数：8.9
- 菜名黑名单命中数：0
- 重复菜名数：0
- 乱码菜名数：0
- 空菜名数：0
- 过短菜名数：0
- 每店少于 5 个菜：0
- 缺少推荐菜的店：0
- 缺少慎点菜的店：0
- 菜系弱匹配 warning：375

### 菜品价格分布

| 价格段 | 数量 |
|---|---:|
| 40-79 | 803 |
| <40 | 510 |
| 80-119 | 421 |
| 120-199 | 306 |
| >=200 | 51 |

### 推荐场景分布

| recommendedFor | 数量 |
|---|---:|
| no_spicy | 1071 |
| group | 1014 |
| kid | 1013 |
| budget | 969 |
| taste_first | 693 |
| vegetarian | 250 |
| date | 249 |
| photo | 210 |

### 慎点人群分布

| avoidFor | 数量 |
|---|---:|
| risk_averse | 612 |
| budget_sensitive | 340 |
| kid | 319 |
| light_taste | 319 |
| no_spicy | 292 |

### 异常菜名示例

- 本次质量检查未发现仍残留的异常菜名。

## Top-Dominance 检查

- 10 个典型输入覆盖的 Top1 店铺数：7
- `r53` 巷尾角落：3 次
- `r217` 辣府小炒：2 次
- `r229` 山城上席：1 次
- `r225` 烟火炭烤：1 次
- `r152` 植系餐室：1 次
- `r99` 樱割烹Ⅱ：1 次
- `r205` 南岸西餐厅：1 次

| 输入 | Top1 | Top3 |
|---|---|---|
| 约会，不想排队，环境安静点，味道不能翻车 | 山城上席 | 山城上席 / 烟火炭烤 / 云隐居酒屋 |
| 我只关心味道，服务差点没关系，不想去网红店 | 辣府小炒 | 辣府小炒 / 江南轩 / 港湾宴庭 |
| 想找适合拍照的店，环境要好，但菜不能难吃，人均200以内 | 烟火炭烤 | 烟火炭烤 / 晨露牛排馆 / 川巷小炒 |
| 四个人聚餐，一个不吃辣，一个想拍照，一个预算100，大家都不想排队 | 植系餐室 | 植系餐室 / 点都居 / 山葵居酒屋 |
| 一个人吃，附近优先，快一点 | 樱割烹Ⅱ | 樱割烹Ⅱ / 金记粥粉面 / 海记小厨 |
| 朋友聚餐，人均100，不要太吵 | 巷尾角落 | 巷尾角落 / 老火砂锅 / 深处山间 |
| 想吃辣，环境无所谓，味道要好 | 辣府小炒 | 辣府小炒 / 江南轩 / 港湾宴庭 |
| 不想排队，预算80以内，随便吃点 | 巷尾角落 | 巷尾角落 / 深处山间 / 老火砂锅 |
| 商务请客，环境安静，服务要稳 | 南岸西餐厅 | 南岸西餐厅 / 海记小厨 / 烟火炭烤 |
| 想找隐藏宝藏店，不要网红 | 巷尾角落 | 巷尾角落 / 老火砂锅 / 深处山间 |

## 全能店检查

- 未发现便宜、近、不排队、全维高分的明显全能店。

## 价格与等待分布

- 人均价格：最低 30，最高 430，平均 158.37
- 等待时间：最低 0 分钟，最高 94 分钟，平均 23.08 分钟

## 质量检查

- 乱码检查：通过
- 答案标签检查：通过
- 数值范围检查：通过
- 核心推荐逻辑硬编码店铺检查：通过
- Top-dominance 检查：通过
- 全能店检查：通过

## 数据边界声明

这些数据是为了验证“饭局画像 -> 动态权重 -> 可解释排序 -> 行动建议”的链路而生成。它们不是平台真实评论，不用于判断真实商家好坏，也不代表真实等待、真实导航或真实消费建议。真实落地需要接入平台授权商家、评论、菜单、排队、位置和用户反馈数据。


## P0 Data Diversity and waitProfile

- premium/luxury + high taste/ingredient/consistency: 25
- premium/luxury + environment/photo premium: 46
- long wait + taste demand/limited seats: 18
- long wait + influencer hype: 16
- high price + low wait + stable experience: 15
- onlineQueueSupported coverage: 42.1%
- reservationSupported coverage: 44.3%

### priceTier distribution

| priceTier | count |
|---|---:|
| premium | 76 |
| mid | 62 |
| budget | 59 |
| luxury | 38 |

### waitCause distribution

| waitCause | count |
|---|---:|
| peak_hour | 107 |
| unknown | 73 |
| influencer_hype | 25 |
| taste_demand | 17 |
| limited_seats | 11 |
| service_slow | 2 |

### waitProfile queueRisk distribution

| queueRisk | count |
|---|---:|
| low | 155 |
| medium | 43 |
| high | 37 |

### cuisine x priceTier

| cuisine | budget | mid | premium | luxury |
|---|---:|---:|---:|---:|
| 东南亚菜 | 1 | 0 | 9 | 2 |
| 中餐-东北菜 | 4 | 4 | 0 | 0 |
| 中餐-云南菜 | 2 | 0 | 0 | 0 |
| 中餐-川菜 | 8 | 1 | 0 | 0 |
| 中餐-江浙菜 | 2 | 5 | 7 | 1 |
| 中餐-湘菜 | 7 | 0 | 0 | 0 |
| 中餐-粤菜 | 5 | 12 | 6 | 4 |
| 中餐-鲁菜 | 0 | 0 | 1 | 0 |
| 咖啡甜点 | 0 | 2 | 12 | 4 |
| 小吃快餐 | 9 | 1 | 0 | 0 |
| 川菜 | 0 | 0 | 1 | 3 |
| 日料 | 4 | 6 | 8 | 6 |
| 江浙菜 | 0 | 0 | 1 | 1 |
| 湘菜 | 0 | 1 | 1 | 3 |
| 火锅 | 3 | 3 | 1 | 3 |
| 烧烤 | 1 | 11 | 1 | 2 |
| 粤菜 | 0 | 0 | 1 | 2 |
| 素食轻食 | 2 | 2 | 0 | 0 |
| 西餐 | 1 | 3 | 20 | 6 |
| 轻食沙拉 | 9 | 6 | 1 | 0 |
| 韩餐 | 1 | 5 | 6 | 1 |

### core cuisine price-tier coverage

| cuisine | covered tiers |
|---|---|
| 川菜 | budget, luxury, mid, premium |
| 湘菜 | budget, luxury, mid, premium |
| 火锅 | budget, luxury, mid, premium |
| 粤菜 | budget, luxury, mid, premium |
| 日料 | budget, luxury, mid, premium |
| 西餐 | budget, luxury, mid, premium |
| 烧烤 | budget, luxury, mid, premium |
| 韩餐 | budget, luxury, mid, premium |
| 江浙菜 | budget, luxury, mid, premium |

## Restaurant Name Quality

- empty names: 0
- numeric suffix hits: 0
- generator residue hits: 0
- label-like name hits: 0
- mojibake name hits: 0
- duplicate names: 0
- length issues: 0

### high-frequency name patterns

| name | count |
|---|---:|
| 云栖花舍 | 1 |
| 星河拾光 | 1 |
| 琉璃光影 | 1 |
| 暮光梦间 | 1 |
| 紫藤云栖 | 1 |
| 锦瑟漫境 | 1 |
| 巷子砂锅 | 1 |
| 老灶小馆 | 1 |
| 辣妹子老灶 | 1 |
| 川味巷子 | 1 |
| 灶台灶台 | 1 |
| 乡味食府 | 1 |
| 老火砂锅 | 1 |
| 月影庭 | 1 |
| 花间月影 | 1 |
| 栖云雅集 | 1 |
| 清雅花间 | 1 |
| 幽兰栖云 | 1 |
| 水岸轩 | 1 |
| 铁锅烤场 | 1 |

## Review Text Quality

- review duplicate ratio: 0.00%
- mojibake review hits: 0
- synthetic-source wording hits: 0
- garbage/residue wording hits: 0

## Source Leakage and Privacy Checks

- calibration reviews compared: 36849
- exact calibration review copies: 0
- phone-like hits: 0
- URL hits: 0
- employee-name-like hits: 0
- real-user-key hits: 0

## Modern Synthetic Review Style Checks

- modern expression ratio: 19.95%
- value/cost-effectiveness wording ratio: 1.58%
- wait-related review count: 225
- over-trendy wording hits: 0
- overloaded modern-expression hits: 0

## waitProfile Structure

- waitProfile coverage: 100.0%
- missing waitProfile: 0
- invalid waitProfile fields: 0

## Synthetic Data Boundary

- Restaurant names, reviews, dishes, and waitProfile are fictional synthetic signals for demo validation.
- They do not come from real platforms and do not represent real consumer advice.