# -*- coding: utf-8 -*-
"""Black-box semantic scenario audit for Meal Decision Copilot.

This script is a pure black-box test: it only talks to the live API
at localhost:8001 and never imports any project internals.  It sends
60+ curated scenarios across 8 categories (budget, cuisine, diet,
group, wait, distance, replan, edge) through /api/decide and /api/replan,
then checks business-rule invariants on the JSON responses.

Outputs:
    outputs/scenario_audit_report.md   — human-readable audit report
    outputs/scenario_audit_raw.json    — machine-readable raw results

Usage:
    # Start the server first
    python app.py

    # Then run the audit
    python scripts/run_scenario_audit.py
    python scripts/run_scenario_audit.py --base-url http://localhost:8001
    python scripts/run_scenario_audit.py --max-cases 10          # quick smoke
    python scripts/run_scenario_audit.py --timeout 60            # per-request
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

# ── Third-party (only stdlib + requests) ──────────────────────
try:
    import requests
except ImportError:
    print("[FATAL] requests is required: pip install requests", file=sys.stderr)
    sys.exit(1)


# ── Constants ──────────────────────────────────────────────────
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = os.environ.get("AUDIT_BASE_URL", "http://localhost:8001")
DEFAULT_TIMEOUT = int(os.environ.get("AUDIT_TIMEOUT", "45"))

REPORT_MD = REPO_ROOT / "outputs" / "scenario_audit_report.md"
REPORT_JSON = REPO_ROOT / "outputs" / "scenario_audit_raw.json"


def _safe_write_text(path: Path, text: str) -> Path:
    """Write report text; fall back to a timestamped path if the target is locked."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(text, encoding="utf-8")
        return path
    except PermissionError:
        fallback = path.with_name(f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{path.suffix}")
        fallback.write_text(text, encoding="utf-8")
        print(f"[WARN] Could not write {path}; wrote fallback report to {fallback}", file=sys.stderr)
        return fallback

PRICE_REASON_WORDS = ["性价比", "划算", "便宜", "价格友好", "预算合适", "人均更低"]
PHOTO_REASON_WORDS = ["拍照", "出片", "打卡"]
SERVICE_REASON_WORDS = ["服务"]
ENV_REASON_WORDS = ["环境", "氛围", "安静"]
DISTANCE_REASON_WORDS = ["距离", "路程", "到店", "分钟到", "附近", "近"]


# ── Case definitions ──────────────────────────────────────────

@dataclass(frozen=True)
class AuditCase:
    case_id: str
    category: str
    description: str
    endpoint: str                         # "decide" | "replan"
    payload: dict                         # request body
    invariants: tuple[str, ...]           # invariant IDs to check


def _decide(
    case_id: str,
    category: str,
    description: str,
    user_input: str = "",
    selected_tags: list | None = None,
    decision_style: str | None = None,
    invariants: tuple[str, ...] = (),
) -> AuditCase:
    payload: dict = {"userInput": user_input}
    if selected_tags:
        payload["selectedTags"] = selected_tags
    if decision_style:
        payload["decisionStyle"] = decision_style
    return AuditCase(
        case_id=case_id,
        category=category,
        description=description,
        endpoint="decide",
        payload=payload,
        invariants=tuple(invariants),
    )


def _replan(
    case_id: str,
    category: str,
    description: str,
    base_input: str = "",
    change_input: str = "",
    selected_tags: list | None = None,
    decision_style: str | None = None,
    invariants: tuple[str, ...] = (),
) -> AuditCase:
    payload: dict = {
        "baseUserInput": base_input,
        "changeInput": change_input,
    }
    if selected_tags:
        payload["selectedTags"] = selected_tags
    if decision_style:
        payload["decisionStyle"] = decision_style
    return AuditCase(
        case_id=case_id,
        category=category,
        description=description,
        endpoint="replan",
        payload=payload,
        invariants=tuple(invariants),
    )


def _tag(group: str, value: str, label: str) -> dict:
    return {"group": group, "value": value, "label": label}


# ══════════════════════════════════════════════════════════════
#  50+ Audit Cases across 7 categories
# ══════════════════════════════════════════════════════════════

CASES: list[AuditCase] = [
    # ── A. Budget 预算场景 (10 cases) ────────────────────────
    _decide("A01", "预算", "人均100以内，别太贵",
            user_input="人均100以内，别太贵",
            invariants=("budget_upper_100", "budget_strict")),
    _decide("A02", "预算", "人均100以上，想吃好一点",
            user_input="人均100以上，想吃好一点",
            invariants=("budget_lower_100", "no_budget_strict")),
    _decide("A03", "预算", "至少150，别太寒酸",
            user_input="至少150，别太寒酸",
            invariants=("budget_lower_150", "no_budget_strict")),
    _decide("A04", "预算", "人均100左右",
            user_input="人均100左右",
            invariants=("budget_target_100",)),
    _decide("A05", "预算", "人均100到150都可以",
            user_input="人均100到150都可以",
            invariants=("budget_range_100_150",)),
    _decide("A06", "预算", "多贵都没关系，好吃就行",
            user_input="多贵都没关系，好吃就行",
            invariants=("price_insensitive", "no_value_core_reason")),
    _decide("A07", "预算", "便宜点，性价比高",
            user_input="便宜点，性价比高",
            invariants=("value_first_allows_value_reason",)),
    _decide("A08", "预算", "不是越便宜越好",
            user_input="不是越便宜越好",
            invariants=("not_value_first",)),
    _decide("A09", "预算", "预算50以内，学生党",
            user_input="预算50以内，学生党",
            invariants=("budget_upper_50", "budget_strict")),
    _decide("A10", "预算", "人均200到300，请客用",
            user_input="人均200到300，请客用",
            invariants=("budget_range_200_300",)),

    # ── B. Cuisine 菜系场景 (9 cases) ───────────────────────
    _decide("B01", "菜系", "想吃湘菜",
            user_input="想吃湘菜",
            invariants=("cuisine_required_xiang", "top_matches_xiang", "platform_scoped_xiang")),
    _decide("B02", "菜系", "今天就吃湖南菜",
            user_input="今天就吃湖南菜",
            invariants=("cuisine_required_xiang", "top_matches_xiang")),
    _decide("B03", "菜系", "不要江浙菜，想吃湘菜",
            user_input="不要江浙菜，想吃湘菜",
            invariants=("cuisine_required_xiang", "top_matches_xiang")),
    _decide("B04", "菜系", "换成日料吧",
            user_input="换成日料吧",
            invariants=("cuisine_required_japanese", "top_matches_japanese")),
    _decide("B05", "菜系", "只想吃火锅",
            user_input="只想吃火锅",
            invariants=("cuisine_required_hotpot", "top_matches_hotpot")),
    _decide("B06", "菜系", "想吃辣一点的",
            user_input="想吃辣一点的",
            invariants=("spicy_not_cuisine_required_xiang",)),
    _decide("B07", "菜系", "不是非要湘菜，大概就行",
            user_input="不是非要湘菜，大概就行",
            invariants=("no_cuisine_required_xiang",)),
    _decide("B08", "菜系", "来点川菜，麻辣的",
            user_input="来点川菜，麻辣的",
            invariants=("cuisine_required_sichuan", "top_matches_sichuan")),
    _decide("B09", "菜系", "粤菜茶餐厅，清淡点",
            user_input="粤菜茶餐厅，清淡点",
            invariants=("cuisine_required_cantonese",)),

    # ── C. Diet 饮食限制场景 (9 cases) ─────────────────────
    _decide("C01", "饮食", "多了一个不吃辣的人",
            user_input="多了一个不吃辣的人",
            invariants=("hard_no_spicy", "top_not_no_spicy_infeasible")),
    _decide("C02", "饮食", "有人海鲜过敏",
            user_input="有人海鲜过敏",
            invariants=("hard_seafood_allergy",)),
    _decide("C03", "饮食", "有人吃素",
            user_input="有人吃素",
            invariants=("hard_vegetarian",)),
    _decide("C04", "饮食", "不吃牛羊肉",
            user_input="不吃牛羊肉",
            invariants=("diet_constraint_present_or_warning",)),
    _decide("C05", "饮食", "带小孩，别太辣",
            user_input="带小孩，别太辣",
            invariants=("child_or_no_spicy_constraint",)),
    _decide("C06", "饮食", "清真优先",
            user_input="清真优先",
            invariants=("diet_constraint_present_or_warning",)),
    _decide("C07", "饮食", "不吃生冷",
            user_input="不吃生冷",
            invariants=("diet_constraint_present_or_warning",)),
    _decide("C08", "饮食", "不是不能吃辣，只是不想太辣",
            user_input="不是不能吃辣，只是不想太辣",
            invariants=("not_hard_no_spicy",)),
    _decide("C09", "饮食", "有人海鲜过敏，想吃日料",
            user_input="有人海鲜过敏，想吃日料",
            invariants=("hard_seafood_allergy", "semantic_warning_or_conflict")),

    # ── D. Group 多人冲突场景 (8 cases) ─────────────────────
    _decide("D01", "多人", "四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队",
            user_input="四个人，一个不吃辣，一个想拍照，一个预算100，大家都不想排队",
            invariants=("hard_no_spicy", "budget_upper_100", "no_queue_needs_plan_b")),
    _decide("D02", "多人", "两个人约会，我想吃辣，她不吃辣",
            user_input="两个人约会，我想吃辣，她不吃辣",
            invariants=("hard_no_spicy",)),
    _decide("D03", "多人", "朋友想拍照，我只想好吃",
            user_input="朋友想拍照，我只想好吃",
            invariants=("taste_priority",)),
    _decide("D04", "多人", "带父母，别太吵，别太辣",
            user_input="带父母，别太吵，别太辣",
            invariants=("child_or_no_spicy_constraint", "noise_or_environment_risk")),
    _decide("D05", "多人", "同事聚餐，预算有限，还要体面点",
            user_input="同事聚餐，预算有限，还要体面点",
            invariants=("budget_sensitive_or_warning",)),
    _decide("D06", "多人", "六个人，一个吃素，两个不吃辣，预算80",
            user_input="六个人，一个吃素，两个不吃辣，预算80",
            invariants=("hard_no_spicy", "hard_vegetarian", "budget_upper_80")),
    _decide("D07", "多人", "带小孩和老人，不要太辣不要太吵",
            user_input="带小孩和老人，不要太辣不要太吵",
            invariants=("child_or_no_spicy_constraint",)),
    _decide("D08", "多人", "三个人，一个不吃辣一个不吃海鲜",
            user_input="三个人，一个不吃辣一个不吃海鲜",
            invariants=("hard_no_spicy", "hard_seafood_allergy")),

    # ── E. Wait 等待与时间场景 (8 cases) ───────────────────
    _decide("E01", "等待", "现在就吃，不想排队",
            user_input="现在就吃，不想排队",
            invariants=("eat_now_low_flex", "no_queue_needs_plan_b")),
    _decide("E02", "等待", "马上吃，快点",
            user_input="马上吃，快点",
            invariants=("eat_now_low_flex",)),
    _decide("E03", "等待", "周末想找一家特别好吃的，可以提前安排",
            user_input="周末想找一家特别好吃的，可以提前安排",
            invariants=("planned_high_flex", "taste_priority")),
    _decide("E04", "等待", "今晚吃，可以提前取号",
            user_input="今晚吃，可以提前取号",
            invariants=("later_today_or_mitigation",)),
    _decide("E05", "等待", "不着急，值得等就行",
            user_input="不着急，值得等就行",
            invariants=("not_low_time_flex",)),
    _decide("E06", "等待", "可以等20分钟，超过就换",
            user_input="可以等20分钟，超过就换",
            invariants=("wait_limit_20", "no_queue_needs_plan_b")),
    _decide("E07", "等待", "无所谓等，但味道一定要好",
            user_input="无所谓等，但味道一定要好",
            invariants=("taste_priority",)),
    _decide("E08", "等待", "先看看有没有值得收藏的店",
            user_input="先看看有没有值得收藏的店",
            invariants=("flexible_high_flex",)),

    # ── F. Replan 重规划场景 (8 cases) ──────────────────────
    _replan("F01", "重规划", "追加不吃辣的人",
            base_input="周末想找一家特别好吃的店，贵点没关系，可以提前安排",
            change_input="多了一个不吃辣的人",
            invariants=("replan_add_no_spicy",)),
    _replan("F02", "重规划", "预算改成100以内",
            base_input="约会，环境好一点，贵点可以",
            change_input="现在预算改成100以内",
            invariants=("replan_budget_100",)),
    _replan("F03", "重规划", "这家满了，换一家",
            base_input="约会，环境好一点，贵点可以",
            change_input="这家满了，换一家",
            invariants=("replan_unavailable_changes_pick",)),
    _replan("F04", "重规划", "排队要50分钟",
            base_input="一个人吃，多贵都没关系，好吃就行",
            change_input="排队要50分钟",
            invariants=("replan_wait_50",)),
    _replan("F05", "重规划", "招牌菜卖完了",
            base_input="想找一家味道稳的店",
            change_input="招牌菜卖完了",
            invariants=("replan_no_crash",)),
    _replan("F06", "重规划", "不想走远了",
            base_input="想找一家味道稳的店",
            change_input="不想走远了",
            invariants=("replan_distance_update",)),
    _replan("F07", "重规划", "改成约会场景",
            base_input="随便吃点",
            change_input="改成约会场景",
            invariants=("replan_scene_update",)),
    _replan("F08", "重规划", "可以吃辣了",
            base_input="三个人吃，有人不吃辣",
            change_input="可以吃辣了",
            invariants=("replan_relax_no_spicy",)),

    # ── G. Edge 边界与矛盾场景 (10 cases) ──────────────────
    _decide("G01", "边界", "不考虑拍照，只看味道",
            user_input="不考虑拍照，只看味道",
            invariants=("photo_not_core_reason", "taste_priority")),
    _decide("G02", "边界", "服务差点没关系",
            user_input="服务差点没关系",
            invariants=("service_tolerated_not_core",)),
    _decide("G03", "边界", "环境无所谓",
            user_input="环境无所谓",
            invariants=("environment_tolerated_not_core",)),
    _decide("G04", "边界", "不想去网红店",
            user_input="不想去网红店",
            invariants=("avoid_influencer_hype",)),
    _decide("G05", "边界", "人均100以内，但要米其林环境",
            user_input="人均100以内，但要米其林环境",
            invariants=("budget_upper_100", "semantic_warning_or_conflict")),
    _decide("G06", "边界", "不排队，但想去最火的网红店",
            user_input="不排队，但想去最火的网红店",
            invariants=("no_queue_needs_plan_b", "semantic_warning_or_conflict")),
    _decide("G07", "边界", "不想吃辣，但想吃重辣湘菜",
            user_input="不想吃辣，但想吃重辣湘菜",
            invariants=("cuisine_required_xiang", "spicy_conflict_warning_first", "semantic_warning_or_conflict")),
    _decide("G08", "边界", "随便",
            user_input="随便",
            invariants=("no_crash",)),
    _decide("G09", "边界", "帮我选",
            user_input="帮我选",
            invariants=("no_crash",)),
    _decide("G10", "边界", "心情不好，不想纠结",
            user_input="心情不好，不想纠结",
            invariants=("low_friction",)),

    # ── H. Distance / 到店成本场景 (8 cases) ─────────────────
    _decide("H01", "距离", "附近有什么好吃的",
            user_input="附近有什么好吃的",
            invariants=("distance_concerned_true", "distance_tolerance_15_or_less", "top_has_distance_minutes", "top_has_distance_label_or_km")),
    _decide("H02", "距离", "走路10分钟以内",
            user_input="走路10分钟以内",
            invariants=("distance_concerned_true", "distance_tolerance_10", "distance_limit_hard", "top_has_distance_minutes", "top_has_distance_label_or_km")),
    _decide("H03", "距离", "远点也行，只要好吃",
            user_input="远点也行，只要好吃",
            invariants=("distance_not_concerned", "taste_priority", "no_distance_limit_hard", "top_has_distance_label_or_km")),
    _decide("H04", "距离", "从公司出发，走路15分钟以内，随便吃点",
            user_input="从公司出发，走路15分钟以内，随便吃点",
            invariants=("distance_concerned_true", "distance_tolerance_15", "distance_limit_hard", "top_has_distance_minutes", "top_has_distance_label_or_km")),
    _decide("H05", "距离", "现在就吃，不想走远，不想排队",
            user_input="现在就吃，不想走远，不想排队",
            invariants=("distance_concerned_true", "eat_now_low_flex", "no_queue_needs_plan_b", "wait_advice_has_distance_context", "top_has_distance_minutes", "top_has_distance_label_or_km", "plan_b_has_distance_fields")),
    _decide("H06", "距离", "可以远一点，值得跑远去吃的",
            user_input="可以远一点，值得跑远去吃的",
            invariants=("distance_not_concerned", "distance_tolerance_high", "no_distance_limit_hard", "top_has_distance_label_or_km")),
    _decide("H07", "距离", "地铁附近，湘菜，人均100以内",
            user_input="地铁附近，湘菜，人均100以内",
            invariants=("distance_concerned_true", "cuisine_required_xiang", "budget_upper_100", "top_has_distance_label_or_km")),
    _decide("H08", "距离", "不远不近，大概20分钟走路能到就行",
            user_input="不远不近，大概20分钟走路能到就行",
            invariants=("distance_concerned_true", "distance_tolerance_20", "distance_limit_hard", "top_has_distance_minutes", "top_has_distance_label_or_km")),
]

# ══════════════════════════════════════════════════════════════
#  Invariant checkers — each returns (passed: bool, message: str)
# ══════════════════════════════════════════════════════════════

def _expect(condition: bool, message: str) -> tuple[bool, str]:
    return bool(condition), "" if condition else message


def _hard_types(intent: dict) -> set[str]:
    return {item.get("type") for item in ((intent.get("constraintProfile") or {}).get("hardConstraints") or [])}


def _core_text(decision: dict) -> str:
    chunks = [
        decision.get("finalDecision", {}).get("whyThisOne", []),
        decision.get("finalDecision", {}).get("tradeOffs", []),
        decision.get("evidenceCards", {}).get("recommendationEvidence", []),
        decision.get("topRecommendation", {}).get("recommendationReasons", []),
    ]
    return _join_text(chunks)


def _join_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(_join_text(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_join_text(v) for v in value)
    return str(value)


def _contains_any(text: str, words: list[str]) -> bool:
    return any(word in text for word in words)


def _top_restaurant(decision: dict) -> dict:
    ranking = decision.get("decisionRanking") or []
    if ranking and isinstance(ranking[0], dict):
        return ranking[0].get("restaurant") or {}
    return decision.get("topRecommendation", {})


def _matches_cuisine(rest: dict, cuisine: str) -> bool:
    """Check if a restaurant matches a cuisine — uses constraint_engine's CUISINE_ALIASES."""
    target = _normalize_cuisine(cuisine) or cuisine
    values = [rest.get("cuisine"), *(rest.get("tags") or [])]
    return any(_normalize_cuisine(value) == target for value in values)


def _normalize_cuisine(value: Any) -> str | None:
    """Simplified cuisine normalization matching constraint_engine.CUISINE_ALIASES."""
    CUISINE_ALIASES = {
        "湘菜": "中餐-湘菜", "湖南菜": "中餐-湘菜", "湘味": "中餐-湘菜", "小炒": "中餐-湘菜",
        "川菜": "中餐-川菜", "四川菜": "中餐-川菜", "川味": "中餐-川菜", "麻辣川菜": "中餐-川菜",
        "粤菜": "中餐-粤菜", "广东菜": "中餐-粤菜", "茶餐厅": "中餐-粤菜", "烧味": "中餐-粤菜",
        "江浙菜": "中餐-江浙菜", "本帮菜": "中餐-江浙菜", "杭帮菜": "中餐-江浙菜", "淮扬菜": "中餐-江浙菜",
        "日料": "日料", "日本料理": "日料", "寿司": "日料", "居酒屋": "日料",
        "韩餐": "韩餐", "韩国料理": "韩餐", "烤肉": "韩餐", "部队锅": "韩餐",
        "火锅": "火锅", "老火锅": "火锅", "串串": "火锅", "锅物": "火锅",
        "烧烤": "烧烤", "烤串": "烧烤", "炭烤": "烧烤",
        "西餐": "西餐", "牛排": "西餐", "意面": "西餐", "Bistro": "西餐", "bistro": "西餐",
        "轻食": "轻食沙拉", "沙拉": "轻食沙拉", "健康餐": "轻食沙拉",
        "甜品": "咖啡甜点", "下午茶": "咖啡甜点", "烘焙": "咖啡甜点",
    }
    text = str(value or "").strip()
    if not text:
        return None
    if text in CUISINE_ALIASES.values():
        return text
    if text in CUISINE_ALIASES:
        return CUISINE_ALIASES[text]
    compact = text.replace(" ", "")
    for alias, canonical in CUISINE_ALIASES.items():
        if alias and alias in compact:
            return canonical
    return None


def _platform_all_match(decision: dict, cuisine: str) -> bool:
    items = decision.get("platformRanking") or []
    return bool(items) and all(_matches_cuisine(item.get("restaurant", {}), cuisine) for item in items)


def _top_feasibility(decision: dict) -> dict:
    ranking = decision.get("decisionRanking") or []
    if ranking and isinstance(ranking[0], dict):
        return ranking[0].get("scoreResult", {}).get("feasibility") or ranking[0].get("scoreResult", {}).get("constraintFeasibility") or {}
    return {}


# ── Invariant implementations ─────────────────────────────────

def inv_budget_upper_100(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMax") == 100, f"budgetMax expected 100, got {intent.get('budgetMax')}")

def inv_budget_upper_50(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMax") == 50, f"budgetMax expected 50, got {intent.get('budgetMax')}")

def inv_budget_upper_80(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMax") == 80, f"budgetMax expected 80, got {intent.get('budgetMax')}")

def inv_budget_lower_100(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMin") == 100 and intent.get("budgetMax") is None,
                   f"expected budgetMin=100 budgetMax=None, got min={intent.get('budgetMin')} max={intent.get('budgetMax')}")

def inv_budget_lower_150(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetMin") == 150 and intent.get("budgetMax") is None,
                   f"expected budgetMin=150 budgetMax=None, got min={intent.get('budgetMin')} max={intent.get('budgetMax')}")

def inv_budget_target_100(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("budgetTarget") == 100 and ctx["intent"].get("budgetIntent") == "target_around",
                   "target budget around 100 not recognized")

def inv_budget_range_100_150(ctx: dict) -> tuple[bool, str]:
    rng = ctx["intent"].get("budgetRange") or {}
    return _expect(rng.get("min") == 100 and rng.get("max") == 150 and ctx["intent"].get("budgetIntent") == "range",
                   f"budget range not recognized: {rng}, intent={ctx['intent'].get('budgetIntent')}")

def inv_budget_range_200_300(ctx: dict) -> tuple[bool, str]:
    rng = ctx["intent"].get("budgetRange") or {}
    return _expect(rng.get("min") == 200 and rng.get("max") == 300 and ctx["intent"].get("budgetIntent") == "range",
                   f"budget range 200-300 not recognized: {rng}, intent={ctx['intent'].get('budgetIntent')}")

def inv_budget_strict(ctx: dict) -> tuple[bool, str]:
    return _expect("budget_strict" in _hard_types(ctx["intent"]), "budget_strict not in hardConstraints")

def inv_no_budget_strict(ctx: dict) -> tuple[bool, str]:
    return _expect("budget_strict" not in _hard_types(ctx["intent"]), "budget_strict should not be present")

def inv_price_insensitive(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = intent.get("budgetMax") is None and intent.get("budgetIntent") in {"no_limit", "flexible"} and intent.get("priceSensitivity") == "low"
    return _expect(ok, f"price-insensitive mismatch: max={intent.get('budgetMax')} intent={intent.get('budgetIntent')} sensitivity={intent.get('priceSensitivity')}")

def inv_value_first_allows_value_reason(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("budgetIntent") == "value_first" or intent.get("priceSensitivity") == "high",
                   "value-first/price-sensitive intent not recognized")

def inv_not_value_first(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("budgetIntent") != "value_first", "negative value sentence misread as value_first")

def inv_no_value_core_reason(ctx: dict) -> tuple[bool, str]:
    text = _core_text(ctx["decision"])
    return _expect(not _contains_any(text, PRICE_REASON_WORDS), f"core reasons contain price/value words: {text[:220]}")

# ── Cuisine invariants ────────────────────────────────────────

def inv_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(_normalize_cuisine(v) == "中餐-湘菜" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required xiang missing, cuisinePreference={intent.get('cuisinePreference')}")

def inv_cuisine_required_japanese(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(_normalize_cuisine(v) == "日料" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required Japanese missing: {intent.get('cuisinePreference')}")

def inv_cuisine_required_hotpot(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(_normalize_cuisine(v) == "火锅" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required hotpot missing: {intent.get('cuisinePreference')}")

def inv_cuisine_required_sichuan(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(_normalize_cuisine(v) == "中餐-川菜" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required Sichuan missing: {intent.get('cuisinePreference')}")

def inv_cuisine_required_cantonese(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "cuisine_required" in _hard_types(intent) and any(_normalize_cuisine(v) == "中餐-粤菜" for v in intent.get("cuisinePreference", []))
    return _expect(ok, f"cuisine_required Cantonese missing: {intent.get('cuisinePreference')}")

def inv_top_matches_xiang(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "湘菜"), f"top is not Xiang cuisine")

def inv_top_matches_japanese(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "日料"), f"top is not Japanese cuisine")

def inv_top_matches_hotpot(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "火锅"), f"top is not hotpot")

def inv_top_matches_sichuan(ctx: dict) -> tuple[bool, str]:
    return _expect(_matches_cuisine(_top_restaurant(ctx["decision"]), "川菜"), f"top is not Sichuan cuisine")

def inv_platform_scoped_xiang(ctx: dict) -> tuple[bool, str]:
    return _expect(_platform_all_match(ctx["decision"], "湘菜"), "platformRanking is not scoped to Xiang cuisine")

def inv_spicy_not_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = not any(_normalize_cuisine(v) == "中餐-湘菜" for v in intent.get("cuisinePreference", [])) and "cuisine_required" not in _hard_types(intent)
    return _expect(ok, f'spicy style became Xiang cuisine requirement: {intent.get("cuisinePreference")}')

def inv_no_cuisine_required_xiang(ctx: dict) -> tuple[bool, str]:
    return inv_spicy_not_cuisine_required_xiang(ctx)

# ── Diet invariants ───────────────────────────────────────────

def inv_hard_no_spicy(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect("no_spicy" in intent.get("dietConstraints", []) and "diet_no_spicy" in _hard_types(intent),
                   f"no_spicy hard constraint missing: diet={intent.get('dietConstraints')} hard={_hard_types(intent)}")

def inv_hard_seafood_allergy(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    diet = ctx["intent"].get("dietConstraints", [])
    # Accept either seafood_allergy (allergy) or diet_no_seafood (strict avoidance) as valid
    ok = "seafood_allergy" in hard or "diet_no_seafood" in hard or "allergy_seafood" in diet or "no_seafood" in diet
    return _expect(ok, f"seafood allergy/avoidance hard constraint missing: diet={diet}, hard={hard}")

def inv_hard_vegetarian(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    diet = ctx["intent"].get("dietConstraints", [])
    return _expect("vegetarian" in hard or "vegetarian" in diet,
                   f"vegetarian hard constraint missing: diet={diet}, hard={hard}")

def inv_diet_constraint_present_or_warning(ctx: dict) -> tuple[bool, str]:
    intent_text = _join_text(ctx["intent"])
    return _expect("牛" in intent_text or "羊" in intent_text or "清真" in intent_text
                   or "生冷" in intent_text or ctx["intent"].get("semanticWarnings"),
                   "diet restriction not represented or warned")

def inv_child_or_no_spicy_constraint(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    strong = {item.get("type") for item in ((ctx["intent"].get("constraintProfile") or {}).get("strongPreferences") or [])}
    intent = ctx["intent"]
    # Accept any of: hard no_spicy, hard kid_friendly, or strong mild_spicy preference
    ok = (
        "child_friendly_required" in hard
        or "diet_no_spicy" in hard
        or "diet_kid_friendly" in hard
        or "no_spicy" in intent.get("dietConstraints", [])
        or "kid_friendly" in intent.get("dietConstraints", [])
        or "mild_spicy" in strong
    )
    return _expect(ok, f"child/spicy constraint missing: hard={hard}, strong={strong}, diet={intent.get('dietConstraints', [])}")

def inv_top_not_no_spicy_infeasible(ctx: dict) -> tuple[bool, str]:
    feasibility = _top_feasibility(ctx["decision"])
    violations = feasibility.get("hardViolations") or []
    return _expect(not any(v.get("type") == "diet_no_spicy" for v in violations),
                   f"top violates no_spicy: {violations}")

def inv_not_hard_no_spicy(ctx: dict) -> tuple[bool, str]:
    return _expect("diet_no_spicy" not in _hard_types(ctx["intent"]),
                   "negated spicy sentence became hard no_spicy")

def inv_spicy_conflict_warning_first(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    text = _join_text([intent.get("semanticWarnings", []), intent.get("conflictPoints", [])])
    ok = (
        "no_spicy" not in intent.get("dietConstraints", [])
        and "diet_no_spicy" not in _hard_types(intent)
        and bool(text.strip())
    )
    return _expect(ok, f"spicy conflict should warn without hard no_spicy: diet={intent.get('dietConstraints')} hard={_hard_types(intent)} warnings={text}")

# ── Wait / timing invariants ──────────────────────────────────

def inv_eat_now_low_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") == "eat_now" and intent.get("timeFlexibility") == "low",
                   f"eat_now low flexibility missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')}")

def inv_planned_high_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") == "planned" and intent.get("timeFlexibility") == "high" and intent.get("queueMitigationAccepted") is True,
                   f"planned timing missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')}")

def inv_later_today_or_mitigation(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") in {"later_today", "planned"} and intent.get("queueMitigationAccepted") is True,
                   f"later_today/pre-queue not recognized: {intent.get('diningTimingIntent')} mitigation={intent.get('queueMitigationAccepted')}")

def inv_flexible_high_flex(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("diningTimingIntent") in {"flexible", "planned"} and intent.get("timeFlexibility") == "high",
                   f"flexible timing missing: timing={intent.get('diningTimingIntent')} flex={intent.get('timeFlexibility')}")

def inv_not_low_time_flex(ctx: dict) -> tuple[bool, str]:
    return _expect(ctx["intent"].get("timeFlexibility") != "low",
                   f"should not be low time flexibility: {ctx['intent'].get('timeFlexibility')}")

def inv_wait_limit_20(ctx: dict) -> tuple[bool, str]:
    wait = ctx["intent"].get("waitToleranceMinutes")
    return _expect(wait is not None and wait <= 20, f"wait limit should be <=20, got {wait}")

def inv_no_queue_needs_plan_b(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    ok = "long_queue" in intent.get("avoidRisks", []) and intent.get("needsPlanB") is True
    return _expect(ok, f"no_queue did not trigger long_queue+needsPlanB: avoid={intent.get('avoidRisks')} needsPlanB={intent.get('needsPlanB')}")

def inv_taste_priority(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("tastePriorityLevel") in {"dominant", "high"} or "taste" in intent.get("priorityAspects", []),
                   f"taste priority missing: level={intent.get('tastePriorityLevel')} priority={intent.get('priorityAspects')}")

# ── Replan invariants ─────────────────────────────────────────

def inv_replan_add_no_spicy(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    return _expect("no_spicy" in merged.get("dietConstraints", []) and "diet_no_spicy" in _hard_types(merged),
                   f"replan did not add no_spicy: diet={merged.get('dietConstraints')} hard={_hard_types(merged)}")

def inv_replan_budget_100(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    return _expect(merged.get("budgetMax") == 100, f"replan budgetMax expected 100, got {merged.get('budgetMax')}")

def inv_replan_unavailable_changes_pick(ctx: dict) -> tuple[bool, str]:
    summary = ctx["result"].get("replanSummary", {})
    before_id = (summary.get("beforePick") or {}).get("restaurantId")
    after_id = (summary.get("afterPick") or {}).get("restaurantId")
    return _expect(before_id and after_id and before_id != after_id,
                   f"unavailable replan did not change pick: before={before_id} after={after_id}")

def inv_replan_wait_50(ctx: dict) -> tuple[bool, str]:
    adjustments = ctx["result"].get("temporaryAdjustments", {})
    text = _join_text([ctx["result"].get("operations", []), adjustments, ctx["result"].get("replanSummary", {})])
    return _expect("50" in text or "等待" in text or "排队" in text,
                   "wait-50 replan not represented in operations/summary")

def inv_replan_no_crash(ctx: dict) -> tuple[bool, str]:
    return _expect(bool(ctx["result"].get("decisionResult")), "replan did not return decisionResult")

def inv_replan_distance_update(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    return _expect(merged.get("distanceConcerned") is True or merged.get("distanceToleranceMinutes") is not None,
                   f"distance update missing in mergedMealIntent")

def inv_replan_scene_update(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    return _expect(merged.get("scene") == "date", f"scene not updated to date: {merged.get('scene')}")

def inv_replan_relax_no_spicy(ctx: dict) -> tuple[bool, str]:
    merged = ctx["result"].get("mergedMealIntent", {})
    ops = ctx["result"].get("operations", [])
    ok = "no_spicy" not in merged.get("dietConstraints", []) and any(
        op.get("op") in {"remove_constraint", "relax_constraint"} and op.get("value") == "no_spicy" for op in ops
    )
    return _expect(ok, f"no_spicy not relaxed: diet={merged.get('dietConstraints')} ops={ops}")

# ── Reason relevance invariants ───────────────────────────────

def inv_photo_not_core_reason(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), PHOTO_REASON_WORDS),
                   "photo/出片 appeared in core reasons despite negation")

def inv_service_tolerated_not_core(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), SERVICE_REASON_WORDS),
                   "service appeared in core reasons despite tolerance")

def inv_environment_tolerated_not_core(ctx: dict) -> tuple[bool, str]:
    return _expect(not _contains_any(_core_text(ctx["decision"]), ENV_REASON_WORDS),
                   "environment appeared in core reasons despite tolerance")

def inv_avoid_influencer_hype(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect("influencer_hype" in intent.get("avoidRisks", []) or "not_influencer_hype" in _join_text(intent.get("constraintProfile", {})),
                   f"influencer hype avoidance missing: {intent.get('avoidRisks')}")

def inv_noise_or_environment_risk(ctx: dict) -> tuple[bool, str]:
    text = _join_text(ctx["intent"])
    return _expect("noise" in text or "吵" in text or "environment" in text or "安静" in text,
                   "noise/quiet preference not represented")

def inv_budget_sensitive_or_warning(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("priceSensitivity") == "high" or intent.get("semanticWarnings"),
                   "budget-limited input not represented as price-sensitive or warning")

# ── Edge / general invariants ─────────────────────────────────

# ── Distance / 到店成本 invariants ──────────────────────────

def inv_distance_concerned_true(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceConcerned") is True,
                   f"distanceConcerned should be True, got {intent.get('distanceConcerned')}")

def inv_distance_not_concerned(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceConcerned") is not True,
                   f"distanceConcerned should not be True, got {intent.get('distanceConcerned')}")

def inv_distance_tolerance_15_or_less(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    tol = intent.get("distanceToleranceMinutes")
    return _expect(tol is not None and tol <= 15,
                   f"distanceToleranceMinutes should be <=15, got {tol}")

def inv_distance_tolerance_10(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceToleranceMinutes") == 10,
                   f"distanceToleranceMinutes expected 10, got {intent.get('distanceToleranceMinutes')}")

def inv_distance_tolerance_15(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceToleranceMinutes") == 15,
                   f"distanceToleranceMinutes expected 15, got {intent.get('distanceToleranceMinutes')}")

def inv_distance_tolerance_20(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("distanceToleranceMinutes") == 20,
                   f"distanceToleranceMinutes expected 20, got {intent.get('distanceToleranceMinutes')}")

def inv_distance_tolerance_high(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    tol = intent.get("distanceToleranceMinutes")
    return _expect(tol is not None and tol >= 30,
                   f"distanceToleranceMinutes should be >=30 (high tolerance), got {tol}")

def inv_distance_limit_hard(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    return _expect("distance_limit" in hard,
                   f"distance_limit not in hardConstraints: {hard}")

def inv_no_distance_limit_hard(ctx: dict) -> tuple[bool, str]:
    hard = _hard_types(ctx["intent"])
    return _expect("distance_limit" not in hard,
                   f"distance_limit should not be in hardConstraints: {hard}")

def inv_wait_advice_has_distance_context(ctx: dict) -> tuple[bool, str]:
    """Check that waitWorthAdvice.reason includes distance/travel context when user cares about distance."""
    intent = ctx["intent"]
    decision = ctx["decision"]
    # Only check if user is distance-concerned
    if not intent.get("distanceConcerned") and intent.get("distanceToleranceMinutes") is None:
        return _expect(True, "")
    wait_advice = decision.get("waitWorthAdvice", {})
    reason = wait_advice.get("reason", "")
    has_distance_context = any(w in reason for w in DISTANCE_REASON_WORDS) or "总行动" in reason or "到店" in reason
    return _expect(has_distance_context,
                   f"waitWorthAdvice.reason should include distance context for distance-concerned user, got: {reason[:200]}")

def inv_top_has_distance_minutes(ctx: dict) -> tuple[bool, str]:
    """Check that the top recommendation restaurant has distanceMinutes field."""
    top = _top_restaurant(ctx["decision"])
    dm = top.get("distanceMinutes")
    return _expect(dm is not None and isinstance(dm, (int, float)),
                   f"top restaurant missing distanceMinutes: {top.get('id', 'unknown')}")

def inv_top_has_distance_label_or_km(ctx: dict) -> tuple[bool, str]:
    """Check that the top recommendation restaurant has distanceLabel or distanceKm field."""
    top = _top_restaurant(ctx["decision"])
    has_label = bool(top.get("distanceLabel"))
    has_km = top.get("distanceKm") is not None
    return _expect(has_label or has_km,
                   f"top restaurant missing both distanceLabel and distanceKm: {top.get('id', 'unknown')}")

def inv_plan_b_has_distance_fields(ctx: dict) -> tuple[bool, str]:
    """Check that planB restaurant has distance fields (distanceMinutes, distanceLabel or distanceKm)."""
    decision = ctx["decision"]
    plan_b = decision.get("planB")
    if not plan_b or not isinstance(plan_b, dict):
        return _expect(True, "")  # no plan B is fine
    rest = plan_b.get("restaurant")
    if not rest or not isinstance(rest, dict):
        return _expect(True, "")
    dm = rest.get("distanceMinutes")
    has_label = bool(rest.get("distanceLabel"))
    has_km = rest.get("distanceKm") is not None
    return _expect(dm is not None and (has_label or has_km),
                   f"planB.restaurant missing distance fields: distanceMinutes={dm}, distanceLabel={rest.get('distanceLabel')}, distanceKm={rest.get('distanceKm')}")

def inv_total_action_cost_present(ctx: dict) -> tuple[bool, str]:
    """Check that waitWorthAdvice.totalActionCostMinutes exists when distance data is available."""
    decision = ctx["decision"]
    wait_advice = decision.get("waitWorthAdvice", {})
    tac = wait_advice.get("totalActionCostMinutes")
    dist_min = wait_advice.get("distanceMinutes")
    # If distanceMinutes is available, totalActionCostMinutes should exist
    if dist_min is not None and dist_min > 0:
        return _expect(tac is not None and isinstance(tac, (int, float)) and tac > 0,
                       f"totalActionCostMinutes missing when distanceMinutes={dist_min}: got {tac}")
    return _expect(True, "")

def inv_action_timeline_has_distance(ctx: dict) -> tuple[bool, str]:
    """Check that actionTimeline includes distance-related steps when user cares about distance."""
    intent = ctx["intent"]
    decision = ctx["decision"]
    # Only check if user is distance-concerned or eat_now
    if not intent.get("distanceConcerned") and intent.get("diningTimingIntent") != "eat_now":
        return _expect(True, "")
    timeline = decision.get("actionTimeline", {})
    steps = timeline.get("steps", [])
    has_arrival_step = any("到店" in (s.get("action", "") or s.get("label", "")) for s in steps)
    has_departure_step = any("出发" in (s.get("action", "") or s.get("label", "")) for s in steps)
    return _expect(has_arrival_step or has_departure_step,
                   f"actionTimeline should include distance-related steps, got: {[s.get('label') for s in steps]}")

def inv_plan_b_has_distance_compare(ctx: dict) -> tuple[bool, str]:
    """Check that planB tradeoffAnalysis mentions distance when user is distance-concerned."""
    intent = ctx["intent"]
    decision = ctx["decision"]
    if not intent.get("distanceConcerned"):
        return _expect(True, "")
    plan_b = decision.get("planB")
    if not plan_b:
        return _expect(True, "")  # no plan B is fine
    tradeoff = plan_b.get("tradeoffAnalysis", "")
    has_distance = any(w in str(tradeoff) for w in DISTANCE_REASON_WORDS + ["分钟"])
    return _expect(has_distance,
                   f"planB.tradeoffAnalysis should mention distance for distance-concerned user, got: {str(tradeoff)[:200]}")

def inv_eat_now_distance_weight_boosted(ctx: dict) -> tuple[bool, str]:
    """Check that eat_now scenario boosts distance weight in weight explanations."""
    intent = ctx["intent"]
    if intent.get("diningTimingIntent") != "eat_now":
        return _expect(True, "")
    decision = ctx["decision"]
    explanation = decision.get("explanation", {})
    weight_explanations = explanation.get("weightExplanations", [])
    if not weight_explanations:
        # weightExplanations might be at top level or in explanation
        weight_explanations = decision.get("weightExplanations", [])
    has_distance_boost = any(
        "距离" in str(e.get("reason", "")) or "到店" in str(e.get("reason", ""))
        for e in weight_explanations
    )
    return _expect(has_distance_boost,
                   f"eat_now should boost distance weight, but no distance-related weight explanation found")


def inv_semantic_warning_or_conflict(ctx: dict) -> tuple[bool, str]:
    text = _join_text([
        ctx["intent"].get("semanticWarnings", []),
        ctx["decision"].get("constraintConflictAnalysis", {}),
        ctx["decision"].get("constraintSatisfaction", {}),
    ])
    return _expect(bool(text.strip()), "conflicting input did not produce warning/conflict/satisfaction explanation")

def inv_no_crash(ctx: dict) -> tuple[bool, str]:
    return _expect(bool(ctx["decision"].get("topRecommendation") or ctx["decision"].get("decisionRanking")),
                   "no decision result returned")

def inv_low_friction(ctx: dict) -> tuple[bool, str]:
    intent = ctx["intent"]
    return _expect(intent.get("decisionBurden") == "low_friction" or intent.get("riskTolerance") == "low",
                   f"low-friction intent missing: burden={intent.get('decisionBurden')} risk={intent.get('riskTolerance')}")


# ── Invariant registry ────────────────────────────────────────

INVARIANTS: dict[str, Callable[[dict], tuple[bool, str]]] = {
    name[4:]: value
    for name, value in list(globals().items())
    if name.startswith("inv_") and callable(value)
}


# ══════════════════════════════════════════════════════════════
#  Priority & likely-files mapping
# ══════════════════════════════════════════════════════════════

LIKELY_FILES = {
    "budget": "services/intent_parser.py, services/constraint_engine.py",
    "cuisine": "services/intent_parser.py, services/constraint_engine.py, services/scorer.py",
    "spicy": "services/constraint_engine.py, services/dish_advisor.py, services/replan.py",
    "seafood": "services/constraint_engine.py, services/dish_advisor.py",
    "vegetarian": "services/constraint_engine.py, services/dish_advisor.py",
    "queue": "services/intent_parser.py, services/constraint_engine.py, services/wait_advisor.py",
    "wait": "services/intent_parser.py, services/constraint_engine.py, services/wait_advisor.py",
    "replan": "services/replan.py, services/constraint_engine.py, services/scorer.py",
    "reason": "services/reason_filter.py, services/explainer.py",
    "photo": "services/reason_filter.py, services/explainer.py",
    "service": "services/reason_filter.py, services/explainer.py",
    "environment": "services/reason_filter.py, services/explainer.py",
    "distance": "services/intent_parser.py, services/constraint_engine.py, services/scorer.py, services/weight_profile.py",
    "wait_advice": "services/wait_advisor.py",
    "action_timeline": "services/action_timeline.py",
    "plan_b": "services/plan_b.py",
    "weight": "services/weight_profile.py",
}

P0_TOKENS = [
    "budget_upper", "budget_lower", "cuisine_required", "top_matches",
    "hard_no_spicy", "seafood", "vegetarian", "unavailable",
    "no_queue", "platform_scoped", "diet_constraint",
    "distance_concerned", "distance_limit_hard", "no_distance_limit",
]
P1_TOKENS = [
    "reason", "replan", "plan_b", "wait", "distance", "low_friction",
    "budget_strict", "budget_target", "budget_range",
    "distance_tolerance", "total_action_cost", "wait_advice_distance",
    "action_timeline", "plan_b_distance", "eat_now_distance",
    "top_has_distance",
]


def _priority(invariant: str) -> str:
    if any(token in invariant for token in P0_TOKENS):
        return "P0"
    if any(token in invariant for token in P1_TOKENS):
        return "P1"
    return "P2"


def _likely_files(invariant: str) -> str:
    for key, files in LIKELY_FILES.items():
        if key in invariant:
            return files
    return "services/intent_parser.py, services/agent.py, services/scorer.py"


# ══════════════════════════════════════════════════════════════
#  HTTP Client — Black-box API calls
# ══════════════════════════════════════════════════════════════

def _call_decide(base_url: str, payload: dict, timeout: int) -> dict:
    """Call POST /api/decide and return JSON."""
    resp = requests.post(f"{base_url}/api/decide", json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def _call_replan(base_url: str, payload: dict, timeout: int) -> dict:
    """Call POST /api/replan and return JSON."""
    # For replan, we first need to call /api/decide to get baseMealIntent and baseDecisionResult
    base_payload = {
        "userInput": payload.get("baseUserInput", ""),
        "selectedTags": payload.get("selectedTags", []),
    }
    if payload.get("decisionStyle"):
        base_payload["decisionStyle"] = payload["decisionStyle"]

    base_result = _call_decide(base_url, base_payload, timeout)

    replan_payload = {
        "baseUserInput": payload.get("baseUserInput", ""),
        "changeInput": payload.get("changeInput", ""),
        "selectedTags": payload.get("selectedTags", []),
        "baseMealIntent": base_result.get("mealIntent"),
        "baseDecisionResult": base_result,
    }
    if payload.get("decisionStyle"):
        replan_payload["decisionStyle"] = payload["decisionStyle"]

    resp = requests.post(f"{base_url}/api/replan", json=replan_payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


# ══════════════════════════════════════════════════════════════
#  Audit execution engine
# ══════════════════════════════════════════════════════════════

def _build_ctx(case: AuditCase, result: dict) -> dict:
    """Build context dict for invariant checkers from API response."""
    if case.endpoint == "replan":
        decision = result.get("decisionResult", {})
        intent = result.get("mergedMealIntent", {})
    else:
        decision = result
        intent = result.get("mealIntent", {})
    return {
        "case": case,
        "result": result,
        "decision": decision,
        "intent": intent,
        "top": decision.get("topRecommendation", {}),
        "rankings": decision,
    }


def _summarize_case(case: AuditCase, ctx: dict, failures: list[dict],
                    elapsed_ms: float, http_status: int) -> dict:
    intent = ctx["intent"]
    decision = ctx["decision"]
    top = ctx["top"]
    rest = _top_restaurant(decision)
    return {
        "caseId": case.case_id,
        "category": case.category,
        "description": case.description,
        "endpoint": case.endpoint,
        "payload": case.payload,
        "httpStatus": http_status,
        "elapsedMs": round(elapsed_ms, 1),
        "failures": failures,
        "mealIntent": {
            "scene": intent.get("scene"),
            "cuisinePreference": intent.get("cuisinePreference"),
            "budgetMax": intent.get("budgetMax"),
            "budgetMin": intent.get("budgetMin"),
            "budgetTarget": intent.get("budgetTarget"),
            "budgetRange": intent.get("budgetRange"),
            "budgetIntent": intent.get("budgetIntent"),
            "priceSensitivity": intent.get("priceSensitivity"),
            "dietConstraints": intent.get("dietConstraints"),
            "avoidRisks": intent.get("avoidRisks"),
            "waitToleranceMinutes": intent.get("waitToleranceMinutes"),
            "diningTimingIntent": intent.get("diningTimingIntent"),
            "timeFlexibility": intent.get("timeFlexibility"),
            "needsPlanB": intent.get("needsPlanB"),
            "semanticWarnings": intent.get("semanticWarnings"),
            "distanceConcerned": intent.get("distanceConcerned"),
            "distanceToleranceMinutes": intent.get("distanceToleranceMinutes"),
            "locationPreference": intent.get("locationPreference"),
        },
        "constraintProfile": intent.get("constraintProfile") or {},
        "topRecommendation": {
            "restaurantId": top.get("restaurantId") or rest.get("id"),
            "restaurantName": top.get("restaurantName") or rest.get("name"),
            "cuisine": rest.get("cuisine"),
            "avgPrice": rest.get("avgPrice"),
            "distanceMinutes": rest.get("distanceMinutes"),
            "feasibility": _top_feasibility(decision),
        },
        "waitWorthAdvice": {
            "worthWaiting": decision.get("waitWorthAdvice", {}).get("worthWaiting"),
            "maxSuggestedWaitMinutes": decision.get("waitWorthAdvice", {}).get("maxSuggestedWaitMinutes"),
            "distanceMinutes": decision.get("waitWorthAdvice", {}).get("distanceMinutes"),
            "totalActionCostMinutes": decision.get("waitWorthAdvice", {}).get("totalActionCostMinutes"),
            "reason": (decision.get("waitWorthAdvice", {}).get("reason") or "")[:200],
        },
    }


def run_audit(
    base_url: str = DEFAULT_BASE_URL,
    timeout: int = DEFAULT_TIMEOUT,
    max_cases: int | None = None,
    write_report: bool = True,
    verbose: bool = False,
) -> dict:
    """Execute all audit cases and return summary dict."""
    # ── Pre-flight: check server health ──
    try:
        resp = requests.get(f"{base_url}/health", timeout=5)
        resp.raise_for_status()
    except Exception as exc:
        print(f"[FATAL] Server at {base_url} is not reachable: {exc}", file=sys.stderr)
        print("        Start the server with: python app.py", file=sys.stderr)
        sys.exit(1)

    selected = CASES[:max_cases] if max_cases else CASES
    results: list[dict] = []
    total_invariant_checks = 0
    start_time = time.time()

    for i, case in enumerate(selected, 1):
        prefix = f"[{i}/{len(selected)}]"
        if verbose:
            print(f"{prefix} {case.case_id} · {case.category} · {case.description}")

        try:
            t0 = time.time()
            if case.endpoint == "replan":
                result = _call_replan(base_url, case.payload, timeout)
            else:
                result = _call_decide(base_url, case.payload, timeout)
            elapsed_ms = (time.time() - t0) * 1000
            http_status = 200

            ctx = _build_ctx(case, result)
            failures = []
            for invariant_id in case.invariants:
                total_invariant_checks += 1
                checker = INVARIANTS.get(invariant_id)
                if checker is None:
                    failures.append({
                        "invariant": invariant_id,
                        "message": f"INVARIANT NOT FOUND: {invariant_id}",
                        "priority": "P0",
                        "likelyFiles": "scripts/run_scenario_audit.py",
                    })
                    continue
                ok, message = checker(ctx)
                if not ok:
                    failures.append({
                        "invariant": invariant_id,
                        "message": message,
                        "priority": _priority(invariant_id),
                        "likelyFiles": _likely_files(invariant_id),
                    })

            results.append(_summarize_case(case, ctx, failures, elapsed_ms, http_status))

        except requests.exceptions.Timeout:
            total_invariant_checks += len(case.invariants)
            results.append({
                "caseId": case.case_id,
                "category": case.category,
                "description": case.description,
                "endpoint": case.endpoint,
                "payload": case.payload,
                "httpStatus": 0,
                "elapsedMs": timeout * 1000,
                "failures": [{
                    "invariant": "http_timeout",
                    "message": f"Request timed out after {timeout}s",
                    "priority": "P1",
                    "likelyFiles": "app.py, services/agent.py",
                }],
                "mealIntent": {},
                "constraintProfile": {},
                "topRecommendation": {},
            })

        except requests.exceptions.HTTPError as exc:
            total_invariant_checks += len(case.invariants)
            status = exc.response.status_code if exc.response is not None else 0
            body = ""
            try:
                body = exc.response.text[:500] if exc.response is not None else ""
            except Exception:
                pass
            results.append({
                "caseId": case.case_id,
                "category": case.category,
                "description": case.description,
                "endpoint": case.endpoint,
                "payload": case.payload,
                "httpStatus": status,
                "elapsedMs": 0,
                "failures": [{
                    "invariant": "http_error",
                    "message": f"HTTP {status}: {body}",
                    "priority": "P0",
                    "likelyFiles": "app.py, services/agent.py",
                }],
                "mealIntent": {},
                "constraintProfile": {},
                "topRecommendation": {},
            })

        except Exception as exc:
            total_invariant_checks += len(case.invariants)
            results.append({
                "caseId": case.case_id,
                "category": case.category,
                "description": case.description,
                "endpoint": case.endpoint,
                "payload": case.payload,
                "httpStatus": 0,
                "elapsedMs": 0,
                "failures": [{
                    "invariant": "runtime_error",
                    "message": f"{type(exc).__name__}: {exc}",
                    "priority": "P0",
                    "likelyFiles": "app.py, services/agent.py",
                }],
                "mealIntent": {},
                "constraintProfile": {},
                "topRecommendation": {},
            })

    total_elapsed = time.time() - start_time

    summary = {
        "auditTimestamp": datetime.now().isoformat(),
        "baseUrl": base_url,
        "totalCases": len(results),
        "totalInvariantChecks": total_invariant_checks,
        "passedCases": sum(1 for r in results if not r["failures"]),
        "failedCases": sum(1 for r in results if r["failures"]),
        "totalElapsedSeconds": round(total_elapsed, 2),
        "failuresByPriority": dict(Counter(f["priority"] for r in results for f in r["failures"])),
        "failuresByCategory": dict(Counter(r["category"] for r in results if r["failures"])),
        "byCategory": {},
        "results": results,
    }

    # Per-category breakdown
    cats = sorted(set(r["category"] for r in results))
    for cat in cats:
        cat_results = [r for r in results if r["category"] == cat]
        summary["byCategory"][cat] = {
            "total": len(cat_results),
            "passed": sum(1 for r in cat_results if not r["failures"]),
            "failed": sum(1 for r in cat_results if r["failures"]),
        }

    if write_report:
        REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
        REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
        written_md = _safe_write_text(REPORT_MD, _render_md_report_clean(summary))
        written_json = _safe_write_text(REPORT_JSON, json.dumps(summary, ensure_ascii=False, indent=2))
        summary["reportPaths"] = {
            "markdown": str(written_md),
            "json": str(written_json),
        }
        if verbose:
            print(f"\nReport written to:\n  {written_md}\n  {written_json}")

    return summary


# ══════════════════════════════════════════════════════════════
#  Report rendering
# ══════════════════════════════════════════════════════════════

def _render_md_report(summary: dict) -> str:
    lines = [
        "# 黑盒语义场景审计报告",
        "",
        f"> 生成时间：{summary['auditTimestamp']}",
        f"> 目标服务：`{summary['baseUrl']}`",
        f"> 本报告由 `scripts/run_scenario_audit.py` 生成。它仅通过 HTTP API 黑盒调用进行审计，不修改任何业务代码。",
        "",
        "## 总体结果",
        "",
        f"| 指标 | 值 |",
        f"|------|------|",
        f"| 总用例数 | {summary['totalCases']} |",
        f"| 不变量检查总数 | {summary['totalInvariantChecks']} |",
        f"| 通过用例 | {summary['passedCases']} |",
        f"| 失败用例 | {summary['failedCases']} |",
        f"| 总耗时 | {summary['totalElapsedSeconds']}s |",
        f"| 通过率 | {summary['passedCases']}/{summary['totalCases']} ({100*summary['passedCases']/max(summary['totalCases'],1):.1f}%) |",
        "",
    ]

    # ── Per-category table ──
    lines.append("## 分类结果")
    lines.append("")
    lines.append("| 类别 | 总数 | 通过 | 失败 | 通过率 |")
    lines.append("|------|------|------|------|--------|")
    for cat, data in summary["byCategory"].items():
        rate = 100 * data["passed"] / max(data["total"], 1)
        lines.append(f"| {cat} | {data['total']} | {data['passed']} | {data['failed']} | {rate:.0f}% |")
    lines.append("")

    # ── Failure summary by priority ──
    if summary["failuresByPriority"]:
        lines.append("## 失败分布（按优先级）")
        lines.append("")
        for p in ["P0", "P1", "P2"]:
            count = summary["failuresByPriority"].get(p, 0)
            lines.append(f"- **{p}**：{count} 项")
        lines.append("")

    # ── Failed cases detail ──
    failed_results = [r for r in summary["results"] if r["failures"]]
    if failed_results:
        lines.append("## 失败用例详情")
        lines.append("")
        for item in failed_results:
            lines.append(f"### {item['caseId']} · {item['category']}")
            lines.append("")
            lines.append(f"- **描述**：{item['description']}")
            lines.append(f"- **端点**：`/api/{item['endpoint']}`")
            lines.append(f"- **HTTP 状态**：{item['httpStatus']}")
            lines.append(f"- **耗时**：{item['elapsedMs']:.0f}ms")
            payload_str = json.dumps(item["payload"], ensure_ascii=False)
            if len(payload_str) > 300:
                payload_str = payload_str[:300] + "…"
            lines.append(f"- **请求体**：`{payload_str}`")
            lines.append(f"- **mealIntent 摘要**：`{json.dumps(item['mealIntent'], ensure_ascii=False)}`")
            cp_str = json.dumps(item["constraintProfile"], ensure_ascii=False)
            if len(cp_str) > 800:
                cp_str = cp_str[:800] + "…"
            lines.append(f"- **constraintProfile 摘要**：`{cp_str}`")
            lines.append(f"- **topRecommendation**：`{json.dumps(item['topRecommendation'], ensure_ascii=False)}`")
            lines.append("- **失败的不变量**：")
            for failure in item["failures"]:
                lines.append(f"  - `{failure['invariant']}` [{failure['priority']}]：{failure['message']}")
                lines.append(f"    - 涉及文件猜测：{failure['likelyFiles']}")
            lines.append("")

    # ── Passed cases ──
    passed_results = [r for r in summary["results"] if not r["failures"]]
    if passed_results:
        lines.append("## 通过用例")
        lines.append("")
        for item in passed_results:
            lines.append(f"- {item['caseId']} · {item['category']} · {item['description']} ({item['elapsedMs']:.0f}ms)")
        lines.append("")

    # ── Audit boundary ──
    lines.extend([
        "## 审计边界",
        "",
        "- 本报告为纯黑盒审计，仅通过 HTTP API 调用，不 import 任何项目内部模块。",
        "- 审计不修改 `services/*.py`、`app.py` 或数据文件中的任何业务逻辑。",
        "- 所有数据均为合成虚构数据，不代表真实消费建议。",
        "- 失败项需要后续单独排查修复。",
        "",
        "## 运行方式",
        "",
        "```bash",
        "# 启动服务",
        "python app.py",
        "",
        "# 运行审计",
        "python scripts/run_scenario_audit.py",
        "python scripts/run_scenario_audit.py --verbose",
        "python scripts/run_scenario_audit.py --max-cases 10",
        "```",
        "",
    ])

    return "\n".join(lines) + "\n"


# ══════════════════════════════════════════════════════════════
#  CLI entry point
# ══════════════════════════════════════════════════════════════

def _render_md_report_clean(summary: dict) -> str:
    lines = [
        "# Scenario Audit Report",
        "",
        f"- Generated at: {summary['auditTimestamp']}",
        f"- Target service: `{summary['baseUrl']}`",
        "- Scope: black-box HTTP audit; no business code is modified.",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Total cases | {summary['totalCases']} |",
        f"| Invariant checks | {summary['totalInvariantChecks']} |",
        f"| Passed cases | {summary['passedCases']} |",
        f"| Failed cases | {summary['failedCases']} |",
        f"| Elapsed | {summary['totalElapsedSeconds']}s |",
        f"| Pass rate | {summary['passedCases']}/{summary['totalCases']} ({100*summary['passedCases']/max(summary['totalCases'],1):.1f}%) |",
        "",
        "## Category Breakdown",
        "",
        "| Category | Total | Passed | Failed | Pass Rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]

    for cat, data in summary["byCategory"].items():
        rate = 100 * data["passed"] / max(data["total"], 1)
        lines.append(f"| {cat} | {data['total']} | {data['passed']} | {data['failed']} | {rate:.0f}% |")

    lines.extend(["", "## Failure Priority Breakdown", ""])
    for priority in ["P0", "P1", "P2"]:
        lines.append(f"- **{priority}**: {summary['failuresByPriority'].get(priority, 0)}")

    failed_results = [r for r in summary["results"] if r["failures"]]
    if failed_results:
        lines.extend(["", "## Failed Cases", ""])
        for item in failed_results:
            lines.append(f"### {item['caseId']} - {item['category']}")
            lines.append("")
            lines.append(f"- Description: {item['description']}")
            lines.append(f"- Endpoint: `/api/{item['endpoint']}`")
            lines.append(f"- HTTP status: {item['httpStatus']}")
            lines.append(f"- Elapsed: {item['elapsedMs']:.0f}ms")
            payload_str = json.dumps(item["payload"], ensure_ascii=False)
            if len(payload_str) > 300:
                payload_str = payload_str[:300] + "..."
            lines.append(f"- Request: `{payload_str}`")
            lines.append(f"- mealIntent: `{json.dumps(item['mealIntent'], ensure_ascii=False)}`")
            profile_str = json.dumps(item["constraintProfile"], ensure_ascii=False)
            if len(profile_str) > 800:
                profile_str = profile_str[:800] + "..."
            lines.append(f"- constraintProfile: `{profile_str}`")
            lines.append(f"- topRecommendation: `{json.dumps(item['topRecommendation'], ensure_ascii=False)}`")
            lines.append("- Failed invariants:")
            for failure in item["failures"]:
                lines.append(f"  - `{failure['invariant']}` [{failure['priority']}]: {failure['message']}")
                lines.append(f"    - Likely files: {failure['likelyFiles']}")
            lines.append("")

    passed_results = [r for r in summary["results"] if not r["failures"]]
    if passed_results:
        lines.extend(["", "## Passed Cases", ""])
        for item in passed_results:
            lines.append(
                f"- {item['caseId']} - {item['category']} - {item['description']} ({item['elapsedMs']:.0f}ms)"
            )

    lines.extend([
        "",
        "## Audit Boundary",
        "",
        "- This audit only calls the HTTP API.",
        "- It does not modify `services/`, `app.py`, data files, API contracts, scoring, ranking, Plan B, or Replan logic.",
        "- All data is synthetic and does not represent real consumer advice.",
        "- Failed cases should be investigated separately.",
        "",
        "## How to Run",
        "",
        "```bash",
        "python -m uvicorn app:app --host 127.0.0.1 --port 8001",
        "python scripts/run_scenario_audit.py",
        "```",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Black-box semantic scenario audit for Meal Decision Copilot",
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Base URL of the API server (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"Per-request timeout in seconds (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Run only the first N cases (for quick smoke tests)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print progress for each case",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print case list without calling the API",
    )

    args = parser.parse_args()

    if args.dry_run:
        print(f"Total cases: {len(CASES)}")
        print(f"Invariants registered: {len(INVARIANTS)}")
        print()
        cats = sorted(set(c.category for c in CASES))
        for cat in cats:
            cat_cases = [c for c in CASES if c.category == cat]
            print(f"  {cat}: {len(cat_cases)} cases")
            for c in cat_cases:
                print(f"    {c.case_id}: {c.description} [{c.endpoint}] -> {', '.join(c.invariants)}")
        return

    data = run_audit(
        base_url=args.base_url,
        timeout=args.timeout,
        max_cases=args.max_cases,
        write_report=True,
        verbose=args.verbose,
    )

    # ── Console summary ──
    total = data["totalCases"]
    passed = data["passedCases"]
    failed = data["failedCases"]
    rate = 100 * passed / max(total, 1)

    print()
    print("=" * 60)
    print(f"  黑盒语义场景审计完成")
    print(f"  通过: {passed}/{total} ({rate:.1f}%)  失败: {failed}")
    print(f"  不变量检查总数: {data['totalInvariantChecks']}")
    if data["failuresByPriority"]:
        for p in ["P0", "P1", "P2"]:
            count = data["failuresByPriority"].get(p, 0)
            if count:
                print(f"  {p} 失败: {count}")
    print(f"  耗时: {data['totalElapsedSeconds']}s")
    report_paths = data.get("reportPaths", {})
    print(f"  报告: {report_paths.get('markdown', str(REPORT_MD))}")
    print(f"  原始数据: {report_paths.get('json', str(REPORT_JSON))}")
    print("=" * 60)

    # Exit with non-zero if any P0 failures
    p0_count = data["failuresByPriority"].get("P0", 0)
    if p0_count > 0:
        print(f"\n[WARN] 存在 {p0_count} 个 P0 级别失败，请检查报告。")
        sys.exit(1)


if __name__ == "__main__":
    main()
