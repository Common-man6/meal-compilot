# 合成数据 Schema

本文档说明 `data/restaurants.json` 的合成数据结构。所有字段均为 demo 合成信号，用于验证饭局决策 Copilot 的产品逻辑和决策链路，不代表真实商家事实，不来自真实平台评论。

## 餐厅基础信息

每家餐厅至少保留旧字段，并新增便于未来真实数据映射的别名字段。

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` / `restaurantId` | string | 餐厅唯一 ID |
| `name` / `restaurantName` | string | 餐厅名称 |
| `cuisine` | string | 菜系 |
| `avgPrice` | number | 合成人均价格 |
| `platformRating` / `platformScore` | number | 合成平台评分 |
| `distanceMinutes` | number | 合成到店耗时，单位分钟 |
| `area` / `businessArea` | string | 合成商圈 |
| `tags` | string[] | 可观察描述标签，不得包含答案标签 |

## 评分维度

| 字段 | 类型 | 说明 |
|---|---|---|
| `tasteScore` | number | 口味信号 |
| `ingredientScore` | number | 食材信号 |
| `environmentScore` | number | 环境信号 |
| `serviceScore` | number | 服务信号 |
| `valueScore` | number | 性价比信号 |
| `photoSocialScore` / `photoScore` | number | 拍照出片信号 |
| `consistencyScore` | number | 出品稳定性信号 |

## 等待与行动

| 字段 | 类型 | 说明 |
|---|---|---|
| `queueInfo.estimatedWaitMinutes` | number | 合成等待分钟 |
| `queueInfo.queueRisk` | string | `low` / `medium` / `high` |
| `queueInfo.peakHours` | string | 合成高峰时段 |
| `queueInfo.maxWorthWaitMinutes` | number | 基于餐厅价值和风险生成的建议等待上限 |
| `distanceMinutes` | number | 相对到店耗时 |

## 风险信号

| 字段 | 类型 | 说明 |
|---|---|---|
| `influencerHypeRisk` | string | 网红溢价风险 |
| `fakeReviewRisk` | string | 刷评风险 |
| `preparedFoodRisk` | string | 预制菜风险 |
| `consistencyRisk` | string | 出品波动风险 |
| `serviceRisk` | string | 服务风险 |
| `noiseRisk` | string | 噪音风险 |
| `hygieneRisk` | string | 卫生风险 |

## 场景适配信号

以下字段使用 `low` / `medium` / `high` 表达适配度，避免伪精确百分比。

| 字段 | 类型 | 说明 |
|---|---|---|
| `goodForDating` | string | 约会适配 |
| `goodForGroup` | string | 多人聚餐适配 |
| `goodForSolo` | string | 一人食适配 |
| `goodForPhoto` | string | 拍照适配 |
| `goodForBusiness` | string | 商务/纪念日适配 |
| `goodForKids` | string | 带小孩适配 |

## 饮食与多人支持

| 字段 | 类型 | 说明 |
|---|---|---|
| `noSpicyOptions` | string | 非辣选择丰富度 |
| `vegetarianOptions` | string | 素食选择丰富度 |
| `kidFriendly` | string | 儿童友好程度 |
| `groupTableAvailability` | string | 多人桌适配 |
| `noiseLevel` | string | `low` / `medium` / `high` |
| `perPersonBudgetFit` | object | 不同人均预算下的适配程度 |

## 菜品数据

保留旧字段 `recommendedDishes` / `riskyDishes`，同时新增统一 `dishes` 列表。每个菜品至少包含：

| 字段 | 类型 | 说明 |
|---|---|---|
| `dishName` / `name` | string | 菜名 |
| `price` / `referencePrice` | number | 合成参考价 |
| `tasteTags` | string[] | 口味标签，如鲜、辣、清淡、重口 |
| `spicyLevel` | string | `none` / `mild` / `medium` / `hot` |
| `recommendedFor` | string[] | 适合场景，如 `taste_first`、`date`、`group` |
| `avoidFor` | string[] | 不适合人群，如 `no_spicy`、`kid` |
| `dishEvidence` | string | 支撑点菜建议的短证据 |
| `riskReason` | string | 慎点原因，普通菜可为空 |

## 评论数据

每条评论保留旧字段 `id/userName/content/rating/tags/date`，并新增结构化证据字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `reviewId` | string | 评论 ID |
| `date` | string | 合成评论时间 |
| `rating` | number | 1-5 分 |
| `content` | string | 自然中文合成评论 |
| `aspects` | string[] | 涉及维度，如 taste、service、environment、wait |
| `sentiment` | string | `positive` / `neutral` / `negative` |
| `evidenceSpan` | string | 评论中可作为证据的短句 |
| `mentionedDishes` | string[] | 提到的菜名 |
| `userType` | string | `couple` / `group` / `solo` / `photo_lover` 等 |

## 禁止字段

数据中不得出现答案泄漏字段，例如：

- `shouldRecommend`
- `expectedRank`
- `targetRank`
- `forceTop`
- `isBest`
- `bestForQuery`
- `bestForThisQuery`
- `labelForRecommendation`

可以有场景适配信号，但不得直接告诉推荐器“某个 query 应该选哪家”。
