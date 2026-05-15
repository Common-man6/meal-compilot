# 评论风格与 Aspect 分布校准报告

## 数据来源说明

- 输入文件：`data/calibration/train.csv`
- 用途：仅用于统计评论长度、星级、aspect 提及和情感分布，并抽象生成风格规则。
- 边界：不会复制真实评论原文、店名、用户信息、地址、电话或链接到最终 demo 数据。

## 基础统计

- 行数：36850
- 字段数：21
- 平均评论长度：319.65
- 中位数评论长度：271.0
- P25 / P75：227 / 359

## Star 分布

| star | count | ratio |
| --- | ---: | ---: |
| 1.0 | 1219 | 3.31% |
| 2.0 | 1258 | 3.41% |
| 3.0 | 5241 | 14.22% |
| 4.0 | 13362 | 36.26% |
| 5.0 | 15770 | 42.80% |

## Aspect 提及分布

| aspect | mention ratio |
| --- | ---: |
| Food#Taste | 94.63% |
| Service#Hospitality | 57.41% |
| Price#Level | 49.45% |
| Ambience#Decoration | 44.53% |
| Food#Portion | 43.62% |
| Ambience#Space | 35.25% |
| Ambience#Sanitary | 33.49% |
| Price#Discount | 32.24% |
| Ambience#Noise | 28.65% |
| Food#Appearance | 25.48% |
| Price#Cost_effective | 22.25% |
| Location#Transportation | 19.94% |
| Location#Easy_to_find | 19.20% |
| Food#Recommend | 18.54% |
| Location#Downtown | 17.18% |
| Service#Timely | 15.40% |
| Service#Queue | 15.04% |
| Service#Parking | 6.72% |

## 各 Aspect 情感分布

| aspect | positive | neutral | negative | not mentioned |
| --- | ---: | ---: | ---: | ---: |
| Location#Transportation | 17.92% | 0.82% | 1.20% | 80.06% |
| Location#Downtown | 16.28% | 0.40% | 0.49% | 82.82% |
| Location#Easy_to_find | 14.10% | 1.81% | 3.29% | 80.80% |
| Service#Queue | 5.01% | 5.76% | 4.28% | 84.96% |
| Service#Hospitality | 36.71% | 11.79% | 8.91% | 42.59% |
| Service#Parking | 3.95% | 1.36% | 1.40% | 93.28% |
| Service#Timely | 7.67% | 2.32% | 5.41% | 84.60% |
| Price#Level | 14.48% | 22.50% | 12.47% | 50.55% |
| Price#Cost_effective | 16.92% | 2.59% | 2.74% | 77.75% |
| Price#Discount | 14.65% | 15.91% | 1.68% | 67.76% |
| Ambience#Decoration | 33.98% | 8.52% | 2.03% | 55.47% |
| Ambience#Noise | 20.79% | 4.54% | 3.32% | 71.35% |
| Ambience#Space | 22.04% | 8.21% | 4.99% | 64.75% |
| Ambience#Sanitary | 24.88% | 4.48% | 4.13% | 66.51% |
| Food#Portion | 26.19% | 8.24% | 9.20% | 56.38% |
| Food#Taste | 53.73% | 36.88% | 4.03% | 5.37% |
| Food#Appearance | 18.82% | 3.86% | 2.80% | 74.52% |
| Food#Recommend | 14.75% | 1.73% | 2.06% | 81.46% |

## 对合成数据生成的启发

- 评论不应每条都覆盖所有方面，1-2 个 aspect 更自然。
- 食物味道是高频证据，但服务、价格、环境、位置会穿插出现。
- 高分评论可以带小缺点，低分评论也可以承认亮点。
- 性价比和排队不应被机械地写进每条评论。
- evidenceSpan 必须来自新生成的合成评论，而不是校准文件。

## 隐私与原文不复制声明

- 本报告不保存任何 `review` 原文样例。
- `restaurants.json` 不并入 `train.csv` 原始评论。
- 合成店名、评论、菜品仍为虚构 demo 数据，不代表真实消费建议。

## 数据边界

该校准只改善文本风格和 aspect 分布，不用于证明推荐准确率，也不代表真实平台数据接入。


## Final Calibration Design

- `train.csv` is treated as `aspect_distribution_calibration_source`.
- It calibrates aspect mention probability, sentiment distribution, co-occurrence, and review structure only.
- Modern wording comes from `modern_review_style_overlay.json`, a hand-written project rule set.
- Final demo reviews are newly generated fictional comments based on synthetic restaurant fields.
- No raw review text, real shop name, user id, phone, URL, or address is copied.

## Modern Overlay Summary

- tone: 口语化, 短句, 轻微情绪表达, 有转折, 行动建议感
- common expressions: 不踩雷, 避雷, 出片, 打卡, 排队, 取号, 错峰, 套餐, 团购, 适合约会, 适合一人食, 适合朋友聚餐
- avoid overuse: 每条都讲性价比, 每条都讲服务, 每条都像模板, 过度小红书化, 过度网络黑话