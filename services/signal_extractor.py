# -*- coding: utf-8 -*-
"""
餐厅信号抽取模块 —— signal_extractor.py

从餐厅数据和评论中抽取结构化信号，供评分算法使用。
所有信号均来自数据本身，不硬编码任何店名或ID。
"""
from __future__ import annotations

from typing import Dict, Any, List


def extract_shop_signals(restaurant: dict) -> dict:
    """
    从餐厅数据中抽取结构化信号。

    信号来源全部是 restaurant JSON 中的字段，不引用外部硬编码值。

    Args:
        restaurant: 餐厅数据字典

    Returns:
        结构化信号字典
    """
    # ---- 口味信号 ----
    taste_signal = _normalize_score(restaurant.get("tasteScore", 0))
    ingredient_signal = _normalize_score(restaurant.get("ingredientScore", 0))
    consistency_signal = _normalize_score(restaurant.get("consistencyScore", 0))

    # ---- 服务信号 ----
    service_signal = _normalize_score(restaurant.get("serviceScore", 0))

    # ---- 环境信号 ----
    environment_signal = _normalize_score(restaurant.get("environmentScore", 0))

    # ---- 等位信号 ----
    wait_min = restaurant.get("queueInfo", {}).get("estimatedWaitMinutes", 0)
    waiting_risk_level = restaurant.get("waitingRisk", "none")
    waiting_signal = _compute_waiting_signal(wait_min, waiting_risk_level)

    # ---- 拍照/社交信号 ----
    photo_signal = _normalize_score(restaurant.get("photoSocialScore", 0))

    # ---- 性价比信号 ----
    value_signal = _normalize_score(restaurant.get("valueScore", 0))

    # ---- 近期趋势信号 ----
    recent_trend = restaurant.get("recentTrend", "stable")
    recent_trend_signal = _trend_to_signal(recent_trend)

    # ---- 预制菜风险信号 ----
    prepared_food_risk = restaurant.get("preparedFoodRisk", "none")
    prepared_food_risk_signal = _risk_to_signal(prepared_food_risk)

    # ---- 网红溢价风险信号 ----
    influencer_risk = restaurant.get("influencerHypeRisk", "none")
    influencer_hype_risk_signal = _risk_to_signal(influencer_risk)

    # ---- 刷评风险信号 ----
    fake_review_risk = restaurant.get("fakeReviewRisk", "none")
    review_reliability_signal = 1.0 - _risk_to_signal(fake_review_risk)  # 可靠性 = 1 - 风险

    # ---- 近期负面信号 ----
    negative_signals = restaurant.get("recentNegativeSignals", [])
    negative_signal_severity = _compute_negative_signal_severity(negative_signals)

    # ---- 评论标签信号（从评论中提取高频标签） ----
    review_tag_signals = _extract_review_tag_signals(restaurant.get("reviews", []))

    return {
        "restaurantId": restaurant.get("id", ""),
        "taste_signal": taste_signal,
        "service_signal": service_signal,
        "environment_signal": environment_signal,
        "waiting_signal": waiting_signal,
        "photo_signal": photo_signal,
        "value_signal": value_signal,
        "ingredient_signal": ingredient_signal,
        "consistency_signal": consistency_signal,
        "recent_trend_signal": recent_trend_signal,
        "prepared_food_risk_signal": prepared_food_risk_signal,
        "influencer_hype_risk_signal": influencer_hype_risk_signal,
        "review_reliability_signal": review_reliability_signal,
        "negative_signal_severity": negative_signal_severity,
        "review_tag_signals": review_tag_signals,
    }


def _normalize_score(score: float) -> float:
    """将 1-5 分归一化为 0-1"""
    return max(0.0, min(1.0, (score - 1.0) / 4.0))


def _compute_waiting_signal(wait_min: int, risk_level: str) -> float:
    """
    计算等位信号。0 = 不用等/极好，1 = 极端等位/极差。
    这里返回的是"等位负担"值，越高越不好。
    """
    risk_penalty = {"none": 0, "low": 0.1, "medium": 0.3, "high": 0.5, "extreme": 0.8}
    wait_score = min(1.0, wait_min / 120.0)  # 120分钟封顶
    return min(1.0, wait_score * 0.7 + risk_penalty.get(risk_level, 0) * 0.3)


def _trend_to_signal(trend: str) -> float:
    """趋势转信号：-1(declining) ~ +1(rising)"""
    mapping = {"rising": 1.0, "stable": 0.0, "declining": -0.7, "volatile": -0.4}
    return mapping.get(trend, 0.0)


def _risk_to_signal(risk: str) -> float:
    """风险等级转信号：0(none) ~ 1(high)"""
    mapping = {"none": 0.0, "low": 0.2, "medium": 0.5, "high": 1.0}
    return mapping.get(risk, 0.0)


def _compute_negative_signal_severity(signals: list) -> float:
    """计算近期负面信号的综合严重度"""
    if not signals:
        return 0.0
    severity_map = {"low": 0.15, "medium": 0.35, "high": 0.6}
    total = sum(severity_map.get(s.get("severity", "low"), 0.15) for s in signals)
    return min(1.0, total)


def _extract_review_tag_signals(reviews: list) -> dict:
    """
    从评论标签中提取高频标签统计。
    用于辅助判断餐厅特征（如"口味好""排队久"等）。
    """
    tag_counts: dict[str, int] = {}
    for review in reviews:
        for tag in review.get("tags", []):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    # 返回出现次数 >= 2 的标签
    return {tag: count for tag, count in tag_counts.items() if count >= 2}
