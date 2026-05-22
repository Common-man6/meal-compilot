# Manual Semantic Check
- Total: 10
- Passed: 10
- Failed: 0
- P0: 0
- P1: 0

| ID | 类别 | 输入 | 期望 | 结论 | 失败原因 |
|---|---|---|---|---|---|
| D01 | 预算语义 | 人均100以上，想吃好一点。 | budgetMin=100，不应 budgetMax=100，不应 budget_strict | ✅ PASS | OK |
| D02 | 预算语义 | 人均100以内，别太贵。 | budgetMax=100，strict_limit | ✅ PASS | OK |
| D03 | 菜系约束 | 不是非要湘菜，别太贵就行。 | 不能触发 cuisine_required=湘菜 | ✅ PASS | OK |
| D04 | 菜系约束 | 我明确想吃湘菜，多贵都行。 | 必须触发 cuisine_required=湘菜，首选应是湘菜 | ✅ PASS | OK |
| D05 | 否定句/辣度 | 不是不能吃辣，只是不想太辣。 | 不能触发 hard no_spicy，应是低辣偏好 | ✅ PASS | OK |
| D06 | 饮食限制 | 多了一个不吃辣的人。 | 应触发 diet_no_spicy 硬约束 | ✅ PASS | OK |
| D07 | 等待/时间 | 现在就吃，好吃点，但不想排队。 | eat_now + long_queue + needsPlanB | ✅ PASS | OK |
| D08 | 等待/时间 | 周末想找一家特别好吃的店，贵点没关系，可以提前安排。 | planned/flexible，timeFlexibility 高 | ✅ PASS | OK |
| D09 | 解释相关性 | 多贵都行，好吃就行。 | 价格不敏感，不应主打性价比 | ✅ PASS | OK |
| D10 | 解释相关性 | 不考虑拍照，只看味道。 | 不应主打拍照/出片 | ✅ PASS | OK |

## Details

### D01 人均100以上，想吃好一点。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": 100,
  "budgetTarget": null,
  "budgetIntent": "flexible",
  "priceSensitivity": "low",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r217",
  "restaurantName": "辣府小炒",
  "cuisine": "川菜",
  "tags": [
    "川菜",
    "合成数据",
    "味道优先",
    "出品稳定",
    "适合提前规划"
  ],
  "oneLiner": "稳定性评分 4.5，符合您\"稳定性\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "stable_output",
      "value": true,
      "reason": "用户需要更省心、稳定、少踩雷的选择"
    }
  ],
  "softPreferences": []
}
```

### D02 人均100以内，别太贵。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": 100,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "strict_limit",
  "priceSensitivity": "high",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r53",
  "restaurantName": "巷尾角落",
  "cuisine": "中餐-湘菜",
  "tags": [
    "性价比",
    "宝藏店"
  ],
  "oneLiner": "人均 75 元在预算 100 元内，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [
    {
      "type": "budget_strict",
      "value": 100,
      "reason": "用户给出预算上限，需要优先守住人均 100",
      "severity": "must"
    }
  ],
  "strongPreferences": [
    {
      "type": "value_first",
      "value": true,
      "reason": "用户明确希望价格友好或性价比更稳"
    }
  ],
  "softPreferences": []
}
```

### D03 不是非要湘菜，别太贵就行。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "value_first",
  "priceSensitivity": "high",
  "cuisinePreference": [],
  "cuisineOptional": [
    "中餐-湘菜"
  ],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": [
    "菜系不是硬性要求，系统不会把它作为候选池硬约束。"
  ]
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r49",
  "restaurantName": "深处山间",
  "cuisine": "中餐-川菜",
  "tags": [
    "性价比",
    "宝藏店"
  ],
  "oneLiner": "性价比评分 4.9，符合您\"性价比\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "value_first",
      "value": true,
      "reason": "用户明确希望价格友好或性价比更稳"
    }
  ],
  "softPreferences": []
}
```

### D04 我明确想吃湘菜，多贵都行。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "no_limit",
  "priceSensitivity": "low",
  "cuisinePreference": [
    "中餐-湘菜"
  ],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r53",
  "restaurantName": "巷尾角落",
  "cuisine": "中餐-湘菜",
  "tags": [
    "性价比",
    "宝藏店"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [
    {
      "type": "cuisine_required",
      "value": [
        "中餐-湘菜"
      ],
      "reason": "用户明确指定想吃中餐-湘菜，菜系要求不能被评分高的非目标菜系覆盖",
      "severity": "must"
    }
  ],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    }
  ],
  "softPreferences": []
}
```

### D05 不是不能吃辣，只是不想太辣。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "unknown",
  "priceSensitivity": "medium",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "mild",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": [
    "你表达的是降低辣度偏好，不是完全不能吃辣。"
  ]
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r53",
  "restaurantName": "巷尾角落",
  "cuisine": "中餐-湘菜",
  "tags": [
    "性价比",
    "宝藏店"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "mild_spicy",
      "value": true,
      "reason": "用户不是完全不能吃辣，但希望降低辣度、避免重辣"
    },
    {
      "type": "value_first",
      "value": true,
      "reason": "用户明确希望价格友好或性价比更稳"
    }
  ],
  "softPreferences": []
}
```

### D06 多了一个不吃辣的人。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "unknown",
  "priceSensitivity": "medium",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [
    "no_spicy"
  ],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r99",
  "restaurantName": "樱割烹Ⅱ",
  "cuisine": "日料",
  "tags": [
    "本地人常去"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [
    {
      "type": "diet_no_spicy",
      "value": true,
      "reason": "同行者或用户明确不能吃辣，饮食限制优先于口味偏好",
      "severity": "must"
    }
  ],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "value_first",
      "value": true,
      "reason": "用户明确希望价格友好或性价比更稳"
    }
  ],
  "softPreferences": []
}
```

### D07 现在就吃，好吃点，但不想排队。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "unknown",
  "priceSensitivity": "medium",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [
    "inconsistent",
    "long_queue"
  ],
  "waitToleranceMinutes": 10,
  "diningTimingIntent": "eat_now",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r97",
  "restaurantName": "江南轩",
  "cuisine": "中餐-江浙菜",
  "tags": [
    "本地人常去"
  ],
  "oneLiner": "稳定性评分 4.5，符合您\"稳定性\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [
    {
      "type": "no_queue",
      "value": 10,
      "reason": "用户明确不想排队，长等待不能被其他软偏好覆盖",
      "severity": "must"
    },
    {
      "type": "wait_limit",
      "value": 10,
      "reason": "用户等待容忍较低，建议控制在 10 分钟以内",
      "severity": "must"
    }
  ],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "stable_output",
      "value": true,
      "reason": "用户需要更省心、稳定、少踩雷的选择"
    },
    {
      "type": "low_wait",
      "value": true,
      "reason": "等待成本会显著影响本次决策"
    }
  ],
  "softPreferences": []
}
```

### D08 周末想找一家特别好吃的店，贵点没关系，可以提前安排。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "flexible",
  "priceSensitivity": "low",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "planned",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r217",
  "restaurantName": "辣府小炒",
  "cuisine": "川菜",
  "tags": [
    "川菜",
    "合成数据",
    "味道优先",
    "出品稳定",
    "适合提前规划"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "stable_output",
      "value": true,
      "reason": "用户需要更省心、稳定、少踩雷的选择"
    }
  ],
  "softPreferences": []
}
```

### D09 多贵都行，好吃就行。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "no_limit",
  "priceSensitivity": "low",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r217",
  "restaurantName": "辣府小炒",
  "cuisine": "川菜",
  "tags": [
    "川菜",
    "合成数据",
    "味道优先",
    "出品稳定",
    "适合提前规划"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "stable_output",
      "value": true,
      "reason": "用户需要更省心、稳定、少踩雷的选择"
    }
  ],
  "softPreferences": []
}
```

### D10 不考虑拍照，只看味道。
- 结论：PASS
- 检查结果：OK

**mealIntent 摘要**

```json
{
  "scene": "casual",
  "budgetMax": null,
  "budgetMin": null,
  "budgetTarget": null,
  "budgetIntent": "unknown",
  "priceSensitivity": "medium",
  "cuisinePreference": [],
  "cuisineOptional": [],
  "dietConstraints": [],
  "spicyTolerance": "unknown",
  "avoidRisks": [],
  "waitToleranceMinutes": null,
  "diningTimingIntent": "unknown",
  "needsPlanB": true,
  "semanticWarnings": []
}
```

**topRecommendation 摘要**

```json
{
  "restaurantId": "r97",
  "restaurantName": "江南轩",
  "cuisine": "中餐-江浙菜",
  "tags": [
    "本地人常去"
  ],
  "oneLiner": "口味评分 4.9，符合您\"口味\"的需求，推荐选择"
}
```

**constraintProfile**

```json
{
  "hardConstraints": [],
  "strongPreferences": [
    {
      "type": "taste_first",
      "value": true,
      "reason": "味道是本次核心偏好"
    },
    {
      "type": "stable_output",
      "value": true,
      "reason": "用户需要更省心、稳定、少踩雷的选择"
    }
  ],
  "softPreferences": []
}
```
