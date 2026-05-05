# -*- coding: utf-8 -*-
"""调试脚本 - 分析不同场景下各餐厅的得分"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.intent_parser import parse_meal_intent
from services.weight_profile import build_weight_profile
from services.scorer import score_restaurant

with open(os.path.join("data", "restaurants.json"), "r", encoding="utf-8") as f:
    RESTAURANTS = json.load(f).get("restaurants", [])

inputs = [
    "约会不想排队，环境安静点，味道不能翻车",
    "我只关心味道，服务差点没关系",
    "想找拍照出片的店，但不能难吃",
    "一个人随便吃，快一点，别排队",
    "朋友聚餐，人均100左右，别太贵",
    "想找本地人常去的小馆",
    "商务宴请，环境好服务好",
]

for user_input in inputs:
    intent = parse_meal_intent(user_input, [])
    wp = build_weight_profile(intent)
    scores = []
    for r in RESTAURANTS:
        result = score_restaurant(r, intent, wp)
        scores.append((r.get("name", ""), r.get("id", ""), result["decisionScore"]))

    scores.sort(key=lambda x: x[2], reverse=True)
    top3 = scores[:3]
    print(f"\n输入: {user_input}")
    print(f"  场景={intent['scene']}, 优先={intent['priorityAspects']}, 预算={intent['budgetMax']}, 等位容忍={intent['waitToleranceMinutes']}")
    print(f"  Top 3: {[(n, f'{s:.2f}') for n, _, s in top3]}")
