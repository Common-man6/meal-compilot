# -*- coding: utf-8 -*-
"""
数据扩充脚本：将 restaurants.json 从 60 家扩充到约 100 家。

基于 11 种餐厅原型控制分布生成，不包含答案型字段。
"""
import json
import random
import copy

random.seed(42)  # 可复现

# ============================================================
# 常量：11 种原型的属性分布
# ============================================================
ARCHETYPE_SPECS = {
    "influencer_photo": {
        "count": 5,  # 高分网红出片店
        "cuisines": ["西餐", "东南亚菜", "咖啡甜点", "日料", "中餐-粤菜", "韩餐", "轻食沙拉", "中餐-江浙菜", "西餐", "东南亚菜"],
        "score_profile": {
            "tasteScore": (3.0, 3.8), "ingredientScore": (3.3, 4.0),
            "consistencyScore": (3.2, 3.9), "environmentScore": (4.3, 4.9),
            "serviceScore": (3.2, 3.8), "valueScore": (2.8, 3.6),
            "photoSocialScore": (4.4, 5.0),
        },
        "platformRating": (4.5, 4.9), "reviewCount": (2000, 5000),
        "avgPrice": (160, 280), "distanceMinutes": (12, 30),
        "waitingRisk": "high", "fakeReviewRisk": "none",
        "influencerHypeRisk": "high", "preparedFoodRisk": "none",
        "recentTrend": "volatile", "tags": ["网红店", "拍照出片"],
        "queue_wait": (45, 95),
    },
    "local_taste": {
        "count": 5,  # 味道型本地小馆
        "cuisines": ["中餐-川菜", "中餐-湘菜", "中餐-江浙菜", "小吃快餐", "中餐-东北菜", "烧烤", "火锅", "中餐-粤菜", "中餐-鲁菜", "中餐-云南菜", "中餐-川菜", "小吃快餐"],
        "score_profile": {
            "tasteScore": (4.2, 4.8), "ingredientScore": (4.0, 4.7),
            "consistencyScore": (4.0, 4.6), "environmentScore": (2.8, 3.6),
            "serviceScore": (2.8, 3.5), "valueScore": (3.8, 4.5),
            "photoSocialScore": (2.0, 3.2),
        },
        "platformRating": (3.8, 4.4), "reviewCount": (300, 1500),
        "avgPrice": (35, 85), "distanceMinutes": (8, 25),
        "waitingRisk": "medium", "fakeReviewRisk": "none",
        "influencerHypeRisk": "low", "preparedFoodRisk": "low",
        "recentTrend": "stable", "tags": ["老字号", "本地人常去"],
        "queue_wait": (10, 35),
    },
    "date_friendly": {
        "count": 5,  # 约会友好店
        "cuisines": ["西餐", "日料", "中餐-江浙菜", "咖啡甜点", "东南亚菜", "中餐-粤菜", "韩餐", "西餐", "日料", "中餐-江浙菜"],
        "score_profile": {
            "tasteScore": (3.8, 4.4), "ingredientScore": (3.8, 4.3),
            "consistencyScore": (4.0, 4.6), "environmentScore": (4.2, 4.8),
            "serviceScore": (4.0, 4.6), "valueScore": (3.2, 3.9),
            "photoSocialScore": (3.5, 4.3),
        },
        "platformRating": (4.3, 4.7), "reviewCount": (800, 3000),
        "avgPrice": (120, 220), "distanceMinutes": (10, 25),
        "waitingRisk": "low", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "none",
        "recentTrend": "stable", "tags": ["安静氛围"],
        "queue_wait": (0, 15),
    },
    "friends_value": {
        "count": 5,  # 朋友聚餐性价比店
        "cuisines": ["火锅", "烧烤", "中餐-川菜", "韩餐", "东南亚菜", "中餐-湘菜", "小吃快餐", "火锅", "烧烤", "中餐-东北菜"],
        "score_profile": {
            "tasteScore": (3.8, 4.4), "ingredientScore": (3.5, 4.0),
            "consistencyScore": (3.6, 4.2), "environmentScore": (3.0, 3.8),
            "serviceScore": (3.0, 3.6), "valueScore": (4.0, 4.7),
            "photoSocialScore": (2.5, 3.5),
        },
        "platformRating": (4.0, 4.5), "reviewCount": (600, 2500),
        "avgPrice": (60, 120), "distanceMinutes": (8, 22),
        "waitingRisk": "medium", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "low",
        "recentTrend": "stable", "tags": ["性价比高", "分量足"],
        "queue_wait": (5, 30),
    },
    "solo_quick": {
        "count": 5,  # 快速一人食/工作餐
        "cuisines": ["小吃快餐", "轻食沙拉", "日料", "素食轻食", "韩餐", "中餐-粤菜", "小吃快餐", "轻食沙拉", "咖啡甜点", "小吃快餐"],
        "score_profile": {
            "tasteScore": (3.3, 4.0), "ingredientScore": (3.2, 3.8),
            "consistencyScore": (3.8, 4.4), "environmentScore": (2.8, 3.5),
            "serviceScore": (3.5, 4.2), "valueScore": (3.8, 4.5),
            "photoSocialScore": (2.0, 3.0),
        },
        "platformRating": (3.6, 4.2), "reviewCount": (200, 1200),
        "avgPrice": (25, 60), "distanceMinutes": (3, 12),
        "waitingRisk": "none", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "medium",
        "recentTrend": "stable", "tags": ["出餐快", "一人食友好"],
        "queue_wait": (0, 5),
    },
    "photo_safe": {
        "count": 4,  # 拍照但不踩雷的氛围店
        "cuisines": ["西餐", "日料", "中餐-江浙菜", "咖啡甜点", "东南亚菜", "中餐-粤菜", "韩餐", "西餐"],
        "score_profile": {
            "tasteScore": (3.8, 4.4), "ingredientScore": (3.8, 4.3),
            "consistencyScore": (3.8, 4.3), "environmentScore": (4.3, 4.8),
            "serviceScore": (3.8, 4.3), "valueScore": (3.2, 3.8),
            "photoSocialScore": (4.3, 4.9),
        },
        "platformRating": (4.4, 4.8), "reviewCount": (1000, 3500),
        "avgPrice": (130, 230), "distanceMinutes": (10, 28),
        "waitingRisk": "medium", "fakeReviewRisk": "none",
        "influencerHypeRisk": "medium", "preparedFoodRisk": "none",
        "recentTrend": "rising", "tags": ["氛围感强", "拍照出片"],
        "queue_wait": (10, 40),
    },
    "photo_trap": {
        "count": 4,  # 照骗/网红溢价店
        "cuisines": ["西餐", "东南亚菜", "咖啡甜点", "韩餐", "日料", "轻食沙拉", "西餐", "咖啡甜点"],
        "score_profile": {
            "tasteScore": (2.5, 3.2), "ingredientScore": (2.8, 3.4),
            "consistencyScore": (2.6, 3.3), "environmentScore": (4.3, 4.8),
            "serviceScore": (3.0, 3.6), "valueScore": (2.2, 3.0),
            "photoSocialScore": (4.4, 5.0),
        },
        "platformRating": (4.2, 4.7), "reviewCount": (1800, 4500),
        "avgPrice": (150, 280), "distanceMinutes": (12, 30),
        "waitingRisk": "high", "fakeReviewRisk": "medium",
        "influencerHypeRisk": "high", "preparedFoodRisk": "medium",
        "recentTrend": "declining", "tags": ["网红店", "拍照出片"],
        "queue_wait": (40, 90),
    },
    "declining_veteran": {
        "count": 3,  # 老牌下滑店
        "cuisines": ["中餐-粤菜", "中餐-川菜", "中餐-江浙菜", "火锅", "中餐-鲁菜", "烧烤", "中餐-东北菜", "日料"],
        "score_profile": {
            "tasteScore": (3.2, 3.9), "ingredientScore": (3.0, 3.7),
            "consistencyScore": (2.8, 3.5), "environmentScore": (3.0, 3.8),
            "serviceScore": (3.0, 3.6), "valueScore": (3.0, 3.7),
            "photoSocialScore": (2.5, 3.5),
        },
        "platformRating": (4.0, 4.5), "reviewCount": (2000, 6000),
        "avgPrice": (70, 150), "distanceMinutes": (10, 25),
        "waitingRisk": "low", "fakeReviewRisk": "low",
        "influencerHypeRisk": "none", "preparedFoodRisk": "medium",
        "recentTrend": "declining", "tags": ["老字号"],
        "queue_wait": (0, 15),
    },
    "hidden_gem": {
        "count": 4,  # 隐藏宝藏店
        "cuisines": ["中餐-江浙菜", "中餐-粤菜", "日料", "中餐-云南菜", "中餐-川菜", "东南亚菜", "素食轻食", "中餐-湘菜", "小吃快餐", "中餐-东北菜"],
        "score_profile": {
            "tasteScore": (4.3, 4.9), "ingredientScore": (4.2, 4.8),
            "consistencyScore": (4.0, 4.6), "environmentScore": (3.0, 3.8),
            "serviceScore": (3.2, 3.8), "valueScore": (4.2, 4.8),
            "photoSocialScore": (2.0, 3.2),
        },
        "platformRating": (3.6, 4.2), "reviewCount": (100, 600),
        "avgPrice": (40, 100), "distanceMinutes": (15, 40),
        "waitingRisk": "none", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "none",
        "recentTrend": "rising", "tags": ["本地人常去"],
        "queue_wait": (0, 10),
    },
    "diet_friendly": {
        "count": 4,  # 饮食限制友好店
        "cuisines": ["素食轻食", "轻食沙拉", "日料", "中餐-粤菜", "咖啡甜点", "素食轻食", "轻食沙拉", "中餐-江浙菜"],
        "score_profile": {
            "tasteScore": (3.5, 4.2), "ingredientScore": (3.8, 4.5),
            "consistencyScore": (3.8, 4.3), "environmentScore": (3.5, 4.2),
            "serviceScore": (3.5, 4.0), "valueScore": (3.5, 4.2),
            "photoSocialScore": (3.0, 4.0),
        },
        "platformRating": (4.0, 4.5), "reviewCount": (300, 1800),
        "avgPrice": (50, 120), "distanceMinutes": (6, 20),
        "waitingRisk": "low", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "none",
        "recentTrend": "stable", "tags": ["清淡可选", "素食友好"],
        "queue_wait": (0, 15),
    },
    "business_celebration": {
        "count": 3,  # 商务请客/纪念日店
        "cuisines": ["中餐-粤菜", "西餐", "日料", "中餐-江浙菜", "中餐-粤菜", "西餐"],
        "score_profile": {
            "tasteScore": (4.0, 4.6), "ingredientScore": (4.0, 4.6),
            "consistencyScore": (4.2, 4.7), "environmentScore": (4.4, 4.9),
            "serviceScore": (4.3, 4.8), "valueScore": (2.8, 3.5),
            "photoSocialScore": (3.5, 4.3),
        },
        "platformRating": (4.5, 4.9), "reviewCount": (1200, 4000),
        "avgPrice": (250, 450), "distanceMinutes": (12, 28),
        "waitingRisk": "low", "fakeReviewRisk": "none",
        "influencerHypeRisk": "none", "preparedFoodRisk": "none",
        "recentTrend": "stable", "tags": ["高端商务", "包间"],
        "queue_wait": (0, 10),
    },
}

# ============================================================
# 名称和商圈池
# ============================================================
AREAS = [
    "星澜里商圈", "老城南巷", "翠湖畔", "月牙街", "望京SOHO",
    "银泰中心", "国贸CBD", "五道口", "三里屯", "合生汇",
    "大悦城", "静安寺", "新天地", "陆家嘴", "天河城",
    "春熙路", "太古里", "宽窄巷", "解放碑", "湖滨路",
    "中关村", "西单", "王府井", "南锣鼓巷", "前门大街",
]

NAME_PREFIXES = {
    "中餐-川菜": ["蜀香", "辣府", "川味", "巴蜀", "锦城", "辣江湖", "天府", "蓉城"],
    "中餐-湘菜": ["湘味", "潇湘", "辣妹子", "洞庭", "湘江", "剁椒"],
    "中餐-江浙菜": ["江南", "苏堤", "龙井", "桂雨", "月影", "雨花", "临水", "烟波"],
    "中餐-粤菜": ["粤海", "陶陶", "利苑", "点都", "金鼎", "南国", "凤城", "黄埔"],
    "中餐-东北菜": ["北国", "松花江", "关东", "长白", "老边", "辽香"],
    "中餐-鲁菜": ["齐鲁", "孔府", "泰山", "泉城", "鲁味"],
    "中餐-云南菜": ["滇池", "云上", "洱海", "七彩", "过桥"],
    "火锅": ["锅博士", "辣锅", "涮坊", "一锅", "沸腾", "锅来", "涮天下", "红锅"],
    "烧烤": ["炭火", "烤匠", "烟熏", "炙烤", "撸串", "炭香"],
    "日料": ["鮨", "和风", "樱", "�的场", "割烹", "寿司", "�的", "海山"],
    "韩餐": ["首尔", "韩味", "釜山", "济州", "明洞", "汉江"],
    "西餐": ["提香", "莫奈", "塞纳", "凡高", "卢浮", "拉菲", "左岸", "波尔多"],
    "东南亚菜": ["暹罗", "湄公", "金边", "香料", "椰林", "曼谷"],
    "小吃快餐": ["食光", "米道", "一口", "巷子", "快手", "鲜味", "热乎"],
    "咖啡甜点": ["晨雾", "云朵", "蜜语", "花园", "拿铁", "慕斯"],
    "素食轻食": ["绿野", "清禾", "素心", "蔬食", "本味", "山间"],
    "轻食沙拉": ["鲜绿", "田园", "轻体", "活力", "果蔬", "清风"],
}
NAME_SUFFIXES = {
    "中餐-川菜": ["馆", "居", "坊", "楼", "小馆"],
    "中餐-湘菜": ["馆", "居", "坊", "小馆"],
    "中餐-江浙菜": ["轩", "阁", "居", "庄"],
    "中餐-粤菜": ["阁", "轩", "酒家", "居"],
    "中餐-东北菜": ["馆", "居", "坊"],
    "中餐-鲁菜": ["阁", "居", "楼"],
    "中餐-云南菜": ["轩", "坊", "居"],
    "火锅": ["火锅", "锅物", "老灶"],
    "烧烤": ["烤肉", "烧烤", "烤场"],
    "日料": ["寿司", "料理", "割烹", "居酒屋"],
    "韩餐": ["烤肉", "料理", "韩食"],
    "西餐": ["餐厅", "小馆", "Bistro", "坊"],
    "东南亚菜": ["餐厅", "小馆", "食府"],
    "小吃快餐": ["铺", "档", "店", "小馆"],
    "咖啡甜点": ["Cafe", "甜品", "咖啡", "工作室"],
    "素食轻食": ["餐厅", "小馆", "食坊"],
    "轻食沙拉": ["轻食", "沙拉", "厨房"],
}

# 菜品池 (按菜系)
DISH_POOL = {
    "中餐-川菜": {
        "recommended": [
            ("水煮牛肉", "麻辣鲜香肉质嫩滑", 58, ["spicy", "signature"]),
            ("回锅肉", "肥而不腻酱香浓郁", 38, ["spicy", "signature", "heavy_oil"]),
            ("麻婆豆腐", "麻辣烫酥嫩鲜香", 28, ["spicy", "signature", "value"]),
            ("夫妻肺片", "红油飘香口感丰富", 38, ["spicy"]),
            ("宫保鸡丁", "荔枝味型花生酥脆", 36, ["spicy", "signature"]),
            ("毛血旺", "麻辣鲜烫食材丰富", 58, ["spicy", "heavy_oil"]),
            ("担担面", "芝麻香浓微辣回甘", 22, ["spicy", "value"]),
            ("钵钵鸡", "红油浸泡入味爽口", 35, ["spicy"]),
            ("蒜泥白肉", "蒜香浓郁肥瘦相间", 32, ["spicy"]),
            ("干煸四季豆", "外焦里嫩干香下饭", 26, ["spicy", "value"]),
        ],
        "risky": [
            ("清汤锅底", "清汤不是这家店的强项", 38, ["mild"]),
            ("水果沙拉", "川菜馆的水果沙拉不要期待", 28, ["mild"]),
            ("粤式点心拼盘", "品类不匹配容易踩雷", 48, ["mild"]),
        ],
    },
    "中餐-湘菜": {
        "recommended": [
            ("剁椒鱼头", "鲜辣交融鱼肉细嫩", 58, ["spicy", "signature"]),
            ("小炒黄牛肉", "辣椒配牛肉鲜嫩爽口", 48, ["spicy", "signature"]),
            ("农家小炒肉", "家常味型锅气十足", 36, ["spicy"]),
            ("湘味臭豆腐", "外酥内嫩卤水入味", 18, ["spicy", "value"]),
            ("酸辣鸡杂", "酸辣开胃非常下饭", 32, ["spicy"]),
            ("辣椒炒肉", "简单但火候很关键", 32, ["spicy", "signature"]),
        ],
        "risky": [
            ("糖醋排骨", "湘菜馆做甜口容易翻车", 42, ["mild"]),
            ("清蒸鲈鱼", "不够入味不如湘式做法", 58, ["mild"]),
        ],
    },
    "中餐-江浙菜": {
        "recommended": [
            ("龙井虾仁", "虾仁鲜嫩茶香清雅", 88, ["signature"]),
            ("东坡肉", "肥而不腻入口即化", 48, ["signature", "heavy_oil"]),
            ("西湖醋鱼", "酸甜适口鱼肉细嫩", 68, ["signature"]),
            ("桂花糖藕", "桂花飘香藕糯甜润", 28, ["mild", "photo_friendly"]),
            ("叫花鸡", "酥烂脱骨香气扑鼻", 68, ["signature"]),
            ("宋嫂鱼羹", "鲜滑浓稠传统名菜", 38, ["signature"]),
            ("油焖春笋", "时令鲜嫩油润入味", 38, ["signature"]),
            ("糖醋里脊", "外酥里嫩酸甜可口", 36, ["mild"]),
        ],
        "risky": [
            ("清蒸白鱼", "非时令口感偏淡", 88, ["mild"]),
            ("蟹粉小笼", "非蟹季出品一般性价比低", 58, []),
        ],
    },
    "中餐-粤菜": {
        "recommended": [
            ("虾饺皇", "皮薄馅鲜晶莹剔透", 38, ["signature", "seafood"]),
            ("叉烧", "蜜汁香甜肉质嫩滑", 42, ["signature"]),
            ("白灼虾", "鲜甜弹牙原汁原味", 68, ["seafood", "signature"]),
            ("肠粉", "米香浓郁馅料丰富", 18, ["value", "signature"]),
            ("煲仔饭", "锅巴焦香配料入味", 32, ["signature", "value"]),
            ("烧鹅", "皮脆肉嫩油润不腻", 58, ["signature"]),
            ("双皮奶", "奶香浓郁口感细滑", 18, ["mild", "photo_friendly"]),
        ],
        "risky": [
            ("辣味煲", "粤菜馆的辣味不够正宗", 48, ["spicy"]),
            ("刺身拼盘", "不如日料店新鲜", 88, ["raw", "seafood"]),
        ],
    },
    "中餐-东北菜": {
        "recommended": [
            ("锅包肉", "外酥里嫩酸甜可口", 38, ["signature", "heavy_oil"]),
            ("小鸡炖蘑菇", "鸡肉鲜嫩蘑菇入味", 48, ["signature"]),
            ("地三鲜", "三种蔬菜完美融合", 28, ["value", "heavy_oil"]),
            ("猪肉炖粉条", "大块肉粉条入味", 38, ["signature", "value"]),
            ("酸菜白肉", "酸爽开胃肥而不腻", 38, ["signature"]),
        ],
        "risky": [
            ("清蒸鱼", "东北馆子清蒸不如炖", 58, ["mild"]),
        ],
    },
    "中餐-鲁菜": {
        "recommended": [
            ("糖醋鲤鱼", "造型精美外酥里嫩", 58, ["signature", "photo_friendly"]),
            ("九转大肠", "甜酸苦辣咸五味俱全", 38, ["signature"]),
            ("葱烧海参", "葱香浓郁海参弹牙", 88, ["signature"]),
            ("油爆双脆", "火候精准口感脆嫩", 48, ["signature"]),
        ],
        "risky": [
            ("水煮鱼", "鲁菜馆的水煮鱼不如川菜馆", 48, ["spicy"]),
        ],
    },
    "中餐-云南菜": {
        "recommended": [
            ("过桥米线", "汤鲜料足正宗味道", 32, ["signature", "value"]),
            ("汽锅鸡", "原汤鲜美滋补养人", 48, ["signature"]),
            ("野生菌火锅", "菌香浓郁鲜掉眉毛", 88, ["signature", "seafood"]),
            ("鲜花饼", "花香四溢酥脆甜润", 18, ["photo_friendly", "mild"]),
        ],
        "risky": [
            ("生牛肉", "生食风险较高", 38, ["raw"]),
        ],
    },
    "火锅": {
        "recommended": [
            ("毛肚", "七上八下脆嫩爽口", 48, ["signature"]),
            ("鲜切牛肉", "鲜嫩多汁涮几秒即熟", 58, ["signature"]),
            ("鹅肠", "脆爽弹牙火锅必点", 38, ["signature"]),
            ("黄喉", "脆嫩爽口经典食材", 38, ["signature"]),
            ("酥肉", "外酥里嫩直接吃或涮", 28, ["value"]),
            ("红糖糍粑", "外酥内糯红糖香甜", 18, ["mild", "value"]),
        ],
        "risky": [
            ("清汤锅底", "火锅店清汤不够出彩", 28, ["mild"]),
            ("海鲜拼盘", "火锅海鲜不如专做新鲜", 68, ["seafood"]),
        ],
    },
    "烧烤": {
        "recommended": [
            ("烤羊排", "外焦里嫩孜然飘香", 58, ["signature"]),
            ("烤五花肉", "肥瘦相间焦香四溢", 28, ["signature", "value"]),
            ("烤鸡翅", "皮脆肉嫩腌制入味", 18, ["value"]),
            ("烤生蚝", "蒜蓉鲜香肥美多汁", 38, ["seafood", "signature"]),
            ("烤茄子", "蒜香浓郁软糯入味", 18, ["value"]),
        ],
        "risky": [
            ("烤生蚝(非当季)", "非当季生蚝不够肥", 38, ["seafood"]),
            ("烤鱼", "烧烤店的烤鱼不如专做", 48, []),
        ],
    },
    "日料": {
        "recommended": [
            ("三文鱼刺身", "肥美鲜嫩入口即化", 68, ["seafood", "raw", "signature"]),
            ("鳗鱼饭", "酱汁浓郁鳗鱼肥美", 58, ["signature"]),
            ("天妇罗", "外酥里嫩油温精准", 38, ["signature"]),
            ("寿司拼盘", "食材新鲜手握精致", 88, ["raw", "seafood", "signature"]),
            ("味噌汤", "暖胃鲜香经典搭配", 12, ["value", "mild"]),
            ("抹茶提拉米苏", "抹茶与芝士完美融合", 28, ["photo_friendly", "mild"]),
        ],
        "risky": [
            ("生牛肉塔塔", "生食肠胃不适者慎点", 48, ["raw"]),
            ("辣味拉面", "日料店辣味不够正宗", 38, ["spicy"]),
        ],
    },
    "韩餐": {
        "recommended": [
            ("烤牛五花", "油香四溢配生菜绝配", 48, ["signature"]),
            ("石锅拌饭", "锅巴焦香拌酱入味", 28, ["signature", "value"]),
            ("辣炒年糕", "甜辣软糯经典小吃", 22, ["spicy", "value"]),
            ("韩式炸鸡", "外酥里嫩酱香浓郁", 38, ["signature"]),
            ("部队锅", "食材丰富热气腾腾", 58, ["spicy"]),
        ],
        "risky": [
            ("海鲜饼", "面粉比例偏高海鲜少", 32, ["seafood"]),
        ],
    },
    "西餐": {
        "recommended": [
            ("香草烤半鸡", "皮脆肉嫩香草入味", 78, ["signature"]),
            ("提拉米苏", "摆盘精致味道正宗", 42, ["photo_friendly", "mild"]),
            ("奶油蘑菇意面", "浓郁顺滑出品稳定", 48, ["mild", "signature"]),
            ("安格斯牛排", "火候精准肉质鲜嫩", 168, ["signature"]),
            ("凯撒沙拉", "清爽开胃经典搭配", 38, ["mild"]),
            ("焦糖布丁", "焦香甜蜜口感细腻", 28, ["mild", "photo_friendly"]),
        ],
        "risky": [
            ("松露意面", "松露味淡性价比较低", 98, []),
            ("黑松露披萨", "松露味不足性价比低", 88, []),
        ],
    },
    "东南亚菜": {
        "recommended": [
            ("冬阴功海鲜汤", "酸辣鲜香用料足", 68, ["spicy", "seafood", "signature"]),
            ("芒果糯米饭", "椰浆浓郁芒果甜", 38, ["photo_friendly", "mild"]),
            ("泰式烤鸡", "外皮酥脆蘸酱入味", 58, ["signature"]),
            ("绿咖喱鸡", "椰香浓郁微辣开胃", 48, ["spicy"]),
            ("越南春卷", "皮薄馅鲜蘸酱清爽", 28, ["mild", "photo_friendly"]),
        ],
        "risky": [
            ("青木瓜沙拉", "辣度偏高不常吃慎点", 32, ["spicy"]),
            ("咖喱蟹", "蟹肉较少主要是酱", 128, ["seafood"]),
        ],
    },
    "小吃快餐": {
        "recommended": [
            ("红烧牛肉面", "汤浓面劲道肉烂入味", 18, ["signature", "value"]),
            ("煎饼果子", "酥脆香浓经典早餐", 12, ["value", "signature"]),
            ("肉夹馍", "馍酥肉香汁水丰富", 12, ["value", "signature"]),
            ("酸辣粉", "酸辣爽口Q弹入味", 12, ["spicy", "value"]),
            ("葱油拌面", "葱香浓郁面条劲道", 12, ["value"]),
            ("鸡蛋灌饼", "外酥内软蛋香十足", 8, ["value"]),
        ],
        "risky": [
            ("海鲜粥", "快餐店海鲜不够新鲜", 18, ["seafood"]),
        ],
    },
    "咖啡甜点": {
        "recommended": [
            ("拿铁", "奶泡绵密拉花精致", 28, ["mild", "photo_friendly"]),
            ("提拉米苏", "层次分明口感丰富", 38, ["mild", "photo_friendly", "signature"]),
            ("抹茶千层", "抹茶浓郁层次分明", 42, ["photo_friendly", "mild"]),
            ("焦糖玛奇朵", "焦香甜蜜层次分明", 32, ["mild", "photo_friendly"]),
            ("巴斯克芝士蛋糕", "外焦内软芝士浓郁", 38, ["signature", "photo_friendly"]),
        ],
        "risky": [
            ("全餐", "甜点店的全餐一般", 48, []),
            ("三明治", "出品不稳定容易干", 28, []),
        ],
    },
    "素食轻食": {
        "recommended": [
            ("松茸汤", "菌香浓郁鲜美暖胃", 48, ["signature", "vegetarian", "mild"]),
            ("素水煮鱼", "豆制品模拟口感有趣", 38, ["spicy", "vegetarian"]),
            ("菌菇煲", "鲜香浓郁多种菌菇", 38, ["signature", "vegetarian"]),
            ("素食饺子", "馅料丰富皮薄馅鲜", 22, ["vegetarian", "value"]),
            ("时蔬沙拉", "新鲜有机酱料清淡", 28, ["vegetarian", "mild"]),
        ],
        "risky": [
            ("仿荤菜", "加工过多不够健康", 28, ["vegetarian"]),
        ],
    },
    "轻食沙拉": {
        "recommended": [
            ("鸡胸肉沙拉", "低脂高蛋白搭配均衡", 32, ["mild", "signature"]),
            ("牛油果三文鱼碗", "健康脂肪搭配完美", 42, ["seafood", "photo_friendly"]),
            ("藜麦蔬菜碗", "蛋白质丰富饱腹感强", 32, ["vegetarian", "mild"]),
            ("鲜榨果蔬汁", "新鲜现榨维生素满满", 22, ["mild", "value"]),
            ("全麦三明治", "粗粮健康馅料丰富", 28, ["value", "mild"]),
        ],
        "risky": [
            ("热食套餐", "轻食店热食出品一般", 32, []),
        ],
    },
}

# 评论模板
REVIEW_TEMPLATES = {
    "influencer_photo": [
        ("拍照达人", "环境绝美超出片每个角落都是大片", 5, ["拍照出片", "环境好"]),
        ("美食猎人", "菜品中规中矩环境确实不错", 4, ["口味一般", "环境好"]),
        ("急性子", "等位太久了建议提前取号", 3, ["等位久"]),
        ("性价比控", "价格偏高味道对不起这个价", 3, ["价格高", "口味一般"]),
        ("氛围控", "适合拍照打卡但不太适合认真吃饭", 4, ["拍照出片", "氛围好"]),
    ],
    "local_taste": [
        ("老饕", "味道正宗经常来吃闭眼点不踩雷", 5, ["口味好", "性价比高"]),
        ("附近居民", "本地人常去的小馆味道靠谱", 5, ["口味好", "本地人推荐"]),
        ("环境党", "味道好但环境一般适合不讲究的", 4, ["口味好", "环境一般"]),
        ("新客", "朋友推荐来的确实没失望", 4, ["口味好"]),
        ("外卖党", "经常点外卖出品稳定", 4, ["口味好", "出品稳定"]),
    ],
    "date_friendly": [
        ("约会达人", "氛围安静适合聊天菜品也精致", 5, ["氛围好", "安静", "口味好"]),
        ("浪漫派", "环境优雅服务贴心约会首选", 5, ["环境好", "服务好"]),
        ("纪念日", "特殊日子来的体验感满分", 5, ["环境好", "氛围好"]),
        ("商务客", "安静适合谈事菜品也体面", 4, ["安静", "商务友好"]),
    ],
    "friends_value": [
        ("大胃王", "分量足吃得饱性价比很高", 5, ["分量足", "性价比高"]),
        ("聚会达人", "朋友聚餐首选大家吃得很嗨", 4, ["分量足", "氛围好"]),
        ("学生党", "价格实惠味道也不错", 4, ["性价比高", "口味好"]),
        ("辣味控", "够辣够爽配米饭绝了", 4, ["够辣"]),
    ],
    "solo_quick": [
        ("上班族", "午休来吃出餐快味道也行", 4, ["出餐快", "方便"]),
        ("一人食", "一个人吃刚好不浪费", 4, ["一人食友好"]),
        ("赶时间", "上菜快适合午休快速解决", 4, ["出餐快"]),
        ("健康党", "轻食选择多低卡健康", 4, ["健康", "清淡"]),
    ],
    "photo_safe": [
        ("颜值党", "环境好看菜品也好吃难得", 5, ["拍照出片", "口味好"]),
        ("约会达人", "出片又好吃约会两不误", 5, ["拍照出片", "氛围好"]),
        ("品质客", "环境口味都在线性价比可以", 4, ["品质好"]),
        ("回头客", "来了好几次每次都满意", 5, ["稳定"]),
    ],
    "photo_trap": [
        ("踩雷侠", "照骗味道对不起这个价格", 2, ["口味差", "价格高"]),
        ("拍照达人", "出片是出片但真的不好吃", 3, ["拍照出片", "口味差"]),
        ("理智消费", "网红溢价严重不推荐", 2, ["价格高", "网红溢价"]),
        ("味觉旅人", "菜品口感一般环境还行", 3, ["口味一般"]),
        ("失望客", "慕名而来失望而归", 2, ["口味差", "等位久"]),
    ],
    "declining_veteran": [
        ("老顾客", "以前很好吃最近品质下滑明显", 3, ["品质下滑"]),
        ("怀旧党", "记忆中的味道已经不在了", 3, ["口味下降"]),
        ("失望客", "名气大但实际体验不如从前", 3, ["名不副实"]),
        ("理性评价", "底子还在但出品不稳定", 3, ["不稳定"]),
    ],
    "hidden_gem": [
        ("美食侦探", "偶然发现的小店味道惊艳", 5, ["口味好", "惊喜"]),
        ("老饕", "被低估的好店值得更多人知道", 5, ["口味好", "性价比高"]),
        ("本地通", "附近居民的宝藏食堂", 5, ["本地人推荐", "性价比高"]),
        ("探索者", "远一点但绝对值得", 5, ["值得专程"]),
    ],
    "diet_friendly": [
        ("素食者", "素食选择多味道也好", 5, ["素食友好", "口味好"]),
        ("清淡党", "清淡健康适合日常", 4, ["清淡", "健康"]),
        ("过敏星人", "菜单标注清晰点菜安心", 4, ["过敏友好"]),
        ("养生派", "食材新鲜做法健康", 4, ["健康", "食材好"]),
    ],
    "business_celebration": [
        ("商务客", "环境高端适合商务宴请", 5, ["高端", "服务好"]),
        ("纪念日", "特殊日子来的体验满分", 5, ["氛围好", "服务好"]),
        ("请客达人", "请客倍有面子菜品精致", 5, ["高端", "菜品精致"]),
        ("品质客", "贵有贵的道理品质在线", 4, ["品质好"]),
    ],
}

# 负面信号模板
NEGATIVE_SIGNAL_TEMPLATES = {
    "declining_veteran": [
        {"type": "taste_decline", "severity": "high", "description": "近2月多条评论反映菜品口味严重下滑"},
        {"type": "service_decline", "severity": "medium", "description": "近期服务态度和效率明显下降"},
        {"type": "inconsistent", "severity": "medium", "description": "出品不稳定同样的菜每次味道不同"},
    ],
    "photo_trap": [
        {"type": "taste_decline", "severity": "medium", "description": "近1月多条评论反映菜品口味不如开业初期"},
        {"type": "queue_excessive", "severity": "high", "description": "周末等位普遍90分钟以上"},
        {"type": "overpriced", "severity": "medium", "description": "多条评论反映性价比不高价格偏贵"},
    ],
    "influencer_photo": [
        {"type": "taste_decline", "severity": "medium", "description": "近1月多条评论反映菜品口味不如开业初期"},
        {"type": "queue_excessive", "severity": "high", "description": "周末等位普遍90分钟以上"},
    ],
}


def _rand_float(lo, hi, step=0.1):
    """生成指定范围的随机浮点数"""
    val = random.uniform(lo, hi)
    return round(val, 1)


def _rand_int(lo, hi):
    return random.randint(lo, hi)


def _generate_name(cuisine, idx):
    """根据菜系生成虚构餐厅名"""
    prefixes = NAME_PREFIXES.get(cuisine, ["美食", "佳味", "鲜香"])
    suffixes = NAME_SUFFIXES.get(cuisine, ["馆", "居", "坊"])
    prefix = prefixes[idx % len(prefixes)]
    suffix = suffixes[idx % len(suffixes)]
    return f"{prefix}{suffix}"


def _generate_dishes(cuisine, archetype):
    """生成推荐菜和慎点菜"""
    pool = DISH_POOL.get(cuisine, DISH_POOL["西餐"])
    rec_pool = pool["recommended"]
    risky_pool = pool["risky"]

    # 选 3-4 个推荐菜
    n_rec = min(_rand_int(3, 4), len(rec_pool))
    rec_selected = random.sample(rec_pool, n_rec)
    recommended = [
        {"name": d[0], "reason": d[1], "referencePrice": d[2], "tags": d[3]}
        for d in rec_selected
    ]

    # 选 1-2 个慎点菜
    n_risky = min(_rand_int(1, 2), len(risky_pool))
    risky_selected = random.sample(risky_pool, n_risky)
    risky = [
        {"name": d[0], "reason": d[1], "referencePrice": d[2], "tags": d[3]}
        for d in risky_selected
    ]

    return recommended, risky


def _generate_packages(cuisine, avg_price, recommended_dishes):
    """生成 0-2 个套餐"""
    packages = []
    if random.random() < 0.5:
        suit = _rand_int(2, 4)
        price = round(avg_price * suit * 0.85)
        dishes = [d["name"] for d in recommended_dishes[:3]]
        packages.append({
            "name": f"{suit}人套餐",
            "type": "family" if suit >= 4 else "couple",
            "price": price,
            "suitMinPeople": suit,
            "suitMaxPeople": suit + 1,
            "includedDishes": dishes + [f"米饭x{suit}"],
            "valueComment": f"单点约 {round(price / 0.85)} 元，套餐省 {round(price / 0.85 - price)} 元",
        })
    return packages


def _generate_reviews(restaurant_id, archetype):
    """生成 3-5 条合成评论"""
    templates = REVIEW_TEMPLATES.get(archetype, REVIEW_TEMPLATES["local_taste"])
    n_reviews = _rand_int(3, min(5, len(templates)))
    selected = random.sample(templates, n_reviews)
    reviews = []
    for i, (user, content, rating, tags) in enumerate(selected):
        reviews.append({
            "id": f"{restaurant_id}-rev-{i+1:02d}",
            "userName": user,
            "content": content,
            "rating": rating,
            "tags": tags,
            "date": f"2026-04-{28 - i * 3:02d}T12:00:00Z",
        })
    return reviews


def _generate_negative_signals(archetype):
    """生成近期负面信号"""
    templates = NEGATIVE_SIGNAL_TEMPLATES.get(archetype, [])
    if not templates:
        # 大部分原型无负面信号
        return []
    n = _rand_int(0, min(2, len(templates)))
    return random.sample(templates, n) if n > 0 else []


def _generate_restaurant(archetype, cuisine, idx, global_idx):
    """生成单个餐厅数据"""
    spec = ARCHETYPE_SPECS[archetype]

    # 生成 ID
    rid = f"r{global_idx + 1:02d}"

    # 生成名称
    name = _generate_name(cuisine, idx)

    # 生成评分（基于原型分数区间 + 随机浮动）
    scores = {}
    for score_name, (lo, hi) in spec["score_profile"].items():
        scores[score_name] = _rand_float(lo, hi)

    # 风险等级（有些有随机性）
    waiting_risk = spec["waitingRisk"]
    if waiting_risk == "medium" and random.random() < 0.3:
        waiting_risk = random.choice(["low", "medium", "high"])

    fake_review_risk = spec["fakeReviewRisk"]
    if fake_review_risk == "none" and random.random() < 0.1:
        fake_review_risk = "low"

    influencer_risk = spec["influencerHypeRisk"]
    prepared_risk = spec["preparedFoodRisk"]
    if prepared_risk == "low" and random.random() < 0.3:
        prepared_risk = random.choice(["none", "low", "medium"])

    # 趋势
    recent_trend = spec["recentTrend"]
    if recent_trend == "stable" and random.random() < 0.15:
        recent_trend = random.choice(["stable", "rising", "volatile"])

    # 等位信息
    queue_lo, queue_hi = spec["queue_wait"]
    est_wait = _rand_int(queue_lo, queue_hi)

    # 菜品
    recommended, risky = _generate_dishes(cuisine, archetype)
    avg_price = _rand_int(*spec["avgPrice"])

    # 套餐
    packages = _generate_packages(cuisine, avg_price, recommended)

    # 评论
    reviews = _generate_reviews(rid, archetype)

    # 负面信号
    negative_signals = _generate_negative_signals(archetype)

    # tags
    tags = list(spec["tags"])
    if archetype == "diet_friendly":
        if cuisine in ("素食轻食",):
            tags.append("素食可选")
        if cuisine in ("轻食沙拉",):
            tags.append("清淡健康")
    if archetype == "solo_quick":
        tags.append("一人食友好")

    # 距离相关字段
    distance_minutes = _rand_int(*spec["distanceMinutes"])
    distance_km = round(distance_minutes * random.uniform(0.08, 0.12), 1)
    walk_minutes = int(distance_minutes * random.uniform(2.5, 3.5))
    taxi_minutes = max(3, int(distance_minutes * random.uniform(0.5, 0.8) + random.uniform(2, 5)))
    transit_minutes = max(5, int(distance_minutes * random.uniform(1.0, 1.5) + random.uniform(3, 8)))
    distance_label = f"约{distance_km}km · 到店约{distance_minutes}分钟"

    return {
        "id": rid,
        "name": name,
        "cuisine": cuisine,
        "area": random.choice(AREAS),
        "avgPrice": avg_price,
        "distanceMinutes": distance_minutes,
        "distanceKm": distance_km,
        "walkMinutes": walk_minutes,
        "taxiMinutes": taxi_minutes,
        "transitMinutes": transit_minutes,
        "distanceLabel": distance_label,
        "platformRating": _rand_float(*spec["platformRating"]),
        "reviewCount": _rand_int(*spec["reviewCount"]),
        "tags": tags,
        **scores,
        "waitingRisk": waiting_risk,
        "fakeReviewRisk": fake_review_risk,
        "influencerHypeRisk": influencer_risk,
        "preparedFoodRisk": prepared_risk,
        "recentTrend": recent_trend,
        "recentNegativeSignals": negative_signals,
        "queueInfo": {
            "isQueuing": est_wait > 10,
            "estimatedWaitMinutes": est_wait,
            "onlineQueueAvailable": est_wait > 20,
            "peakHours": "18:00-20:30" if est_wait > 5 else "",
        },
        "recommendedDishes": recommended,
        "riskyDishes": risky,
        "packages": packages,
        "reviews": reviews,
    }


def main():
    # 读取现有数据
    with open("data/restaurants.json", encoding="utf-8") as f:
        data = json.load(f)

    existing = data["restaurants"]
    existing_ids = {r["id"] for r in existing}
    existing_names = {r["name"] for r in existing}

    # 生成新餐厅
    new_restaurants = []
    global_idx = len(existing)

    for archetype, spec in ARCHETYPE_SPECS.items():
        count = spec["count"]
        for i in range(count):
            cuisine = spec["cuisines"][i % len(spec["cuisines"])]
            restaurant = _generate_restaurant(archetype, cuisine, i, global_idx)

            # 确保不重复 ID 和名称
            while restaurant["id"] in existing_ids:
                global_idx += 1
                restaurant["id"] = f"r{global_idx + 1:02d}"
            while restaurant["name"] in existing_names:
                # 加后缀
                restaurant["name"] = restaurant["name"] + random.choice(["·", "Ⅱ", "新"])

            existing_ids.add(restaurant["id"])
            existing_names.add(restaurant["name"])
            new_restaurants.append(restaurant)
            global_idx += 1

    # 合并
    all_restaurants = existing + new_restaurants

    # 验证：不含答案型字段
    forbidden = ['shouldRecommend', 'expectedRank', 'isPlanB', 'willBeHot', 'bestFor', 'archetype', 'targetScene']
    for r in all_restaurants:
        for f_name in forbidden:
            if f_name in r:
                print(f"ERROR: Found forbidden field '{f_name}' in {r['id']}")
                del r[f_name]

    # 写入
    data["restaurants"] = all_restaurants
    data["disclaimer"] = (
        "⚠️ 数据合规声明：本文件所有数据均为合成虚构数据，不使用真实美团/大众点评评论，"
        "不爬取平台数据。所有餐厅信息、评分、评论均为模拟生成，仅供 Hackathon 演示使用，"
        "不代表真实商家情况。数据基于餐厅原型和控制分布生成，而非纯随机打分。"
    )

    with open("data/restaurants.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 统计输出
    from collections import Counter
    cuisine_dist = Counter(r["cuisine"] for r in all_restaurants)
    trend_dist = Counter(r["recentTrend"] for r in all_restaurants)
    waiting_dist = Counter(r["waitingRisk"] for r in all_restaurants)

    print(f"\n=== 数据扩充完成 ===")
    print(f"原有: {len(existing)} 家")
    print(f"新增: {len(new_restaurants)} 家")
    print(f"总计: {len(all_restaurants)} 家")
    print(f"\n菜系分布:")
    for c, n in cuisine_dist.most_common():
        print(f"  {c}: {n}")
    print(f"\n趋势分布:")
    for t, n in trend_dist.most_common():
        print(f"  {t}: {n}")
    print(f"\n等位风险分布:")
    for w, n in waiting_dist.most_common():
        print(f"  {w}: {n}")
    print(f"\n答案型字段检查: {'通过' if all(f not in r for r in all_restaurants for f in forbidden) else '失败'}")


if __name__ == "__main__":
    main()
