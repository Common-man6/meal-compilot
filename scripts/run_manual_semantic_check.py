# scripts/run_manual_semantic_check.py
# 用法：先启动后端 http://localhost:8001，再运行：
# python scripts/run_manual_semantic_check.py

import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


BASE_URL = "http://localhost:8001"


def safe_write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(text, encoding="utf-8")
        return path
    except PermissionError:
        fallback = path.with_name(f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{path.suffix}")
        fallback.write_text(text, encoding="utf-8")
        print(f"[WARN] Could not write {path}; wrote fallback report to {fallback}", file=sys.stderr)
        return fallback


def post_json(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def jdump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def text_of(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def get_meal_intent(resp: Dict[str, Any]) -> Dict[str, Any]:
    return resp.get("mealIntent") or resp.get("mergedMealIntent") or {}


def get_constraint_profile(resp: Dict[str, Any]) -> Dict[str, Any]:
    return resp.get("constraintProfile") or get_meal_intent(resp).get("constraintProfile") or {}


def get_top(resp: Dict[str, Any]) -> Dict[str, Any]:
    return resp.get("topRecommendation") or resp.get("finalDecision", {}).get("topRecommendation") or {}


def get_final_text(resp: Dict[str, Any]) -> str:
    parts = [
        resp.get("finalDecision"),
        resp.get("topRecommendation"),
        resp.get("evidenceCards"),
        resp.get("tradeOffLedger"),
        resp.get("decisionContrast"),
        resp.get("constraintSatisfaction"),
        resp.get("replanSummary"),
    ]
    return text_of(parts)


def list_contains(xs: Any, keyword: str) -> bool:
    if not isinstance(xs, list):
        return False
    return any(keyword in str(x) for x in xs)


def has_hard_constraint(profile: Dict[str, Any], keyword: str) -> bool:
    hard = profile.get("hardConstraints") or []
    return keyword in text_of(hard)


def top_matches_cuisine(resp: Dict[str, Any], keyword: str) -> bool:
    top = get_top(resp)
    cuisine = str(top.get("cuisine", ""))
    tags = text_of(top.get("tags", []))
    return keyword in cuisine or keyword in tags


def ok(condition: bool, reason: str) -> Tuple[bool, str]:
    return condition, reason if not condition else "OK"


def check_budget_lower(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    condition = (
        mi.get("budgetMax") in (None, "", 0)
        and (
            mi.get("budgetMin") == 100
            or mi.get("budgetIntent") in ["lower_bound", "premium_preferred"]
        )
        and not has_hard_constraint(profile, "budget_strict")
    )
    return ok(condition, "人均100以上不应解析成 budgetMax=100，也不应触发 budget_strict")


def check_budget_upper(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    condition = (
        mi.get("budgetMax") == 100
        and mi.get("budgetIntent") == "strict_limit"
        and mi.get("priceSensitivity") == "high"
        and has_hard_constraint(profile, "budget_strict")
    )
    return ok(condition, "人均100以内应解析成 budgetMax=100 / strict_limit / priceSensitivity=high / budget_strict")


def check_not_required_xiang(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    hard_text = text_of(profile.get("hardConstraints", []))
    condition = (
        "cuisine_required" not in hard_text
        and not list_contains(mi.get("cuisinePreference"), "湘菜")
    )
    return ok(condition, "不是非要湘菜不能触发 cuisine_required=湘菜")


def check_required_xiang(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    condition = (
        list_contains(mi.get("cuisinePreference"), "湘菜")
        or has_hard_constraint(profile, "cuisine_required")
    ) and top_matches_cuisine(resp, "湘菜")
    return ok(condition, "明确想吃湘菜时，首选必须是湘菜或 tags 匹配湘菜")


def check_weak_spicy(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    strong_text = text_of(profile.get("strongPreferences", []))
    condition = (
        not list_contains(mi.get("dietConstraints"), "no_spicy")
        and not has_hard_constraint(profile, "diet_no_spicy")
        and (
            mi.get("spicyTolerance") in ["mild", "medium"]
            or "mild_spicy" in strong_text
            or "avoid_too_spicy" in strong_text
        )
    )
    return ok(condition, "不是不能吃辣，只是不想太辣，不应触发 hard no_spicy，应保留低辣偏好")


def check_no_spicy(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    profile = get_constraint_profile(resp)
    condition = (
        list_contains(mi.get("dietConstraints"), "no_spicy")
        or has_hard_constraint(profile, "diet_no_spicy")
    )
    return ok(condition, "不吃辣的人应触发 diet_no_spicy 硬约束")


def check_now_no_queue(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    condition = (
        mi.get("diningTimingIntent") == "eat_now"
        and (
            list_contains(mi.get("avoidRisks"), "long_queue")
            or mi.get("waitToleranceMinutes") is not None
        )
        and mi.get("needsPlanB") is True
    )
    return ok(condition, "现在吃且不想排队，应识别 eat_now / long_queue / needsPlanB=true")


def check_planned(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    condition = (
        mi.get("diningTimingIntent") in ["planned", "flexible", "later_today"]
        and mi.get("timeFlexibility") in ["high", "medium"]
    )
    return ok(condition, "周末/提前安排应识别为 planned/flexible，并提高 timeFlexibility")


def check_no_value_reason(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    txt = get_final_text(resp)
    condition = (
        mi.get("budgetIntent") in ["no_limit", "flexible"]
        and mi.get("priceSensitivity") == "low"
        and "性价比" not in txt
        and "价格亲民" not in txt
        and "预算合适" not in txt
    )
    return ok(condition, "多贵都行/价格不敏感时，解释不应主打性价比/价格亲民")


def check_no_photo_reason(resp: Dict[str, Any]) -> Tuple[bool, str]:
    mi = get_meal_intent(resp)
    txt = get_final_text(resp)
    condition = (
        mi.get("photoNeed") in ["none", None, "low"]
        and "拍照" not in txt
        and "出片" not in txt
    )
    return ok(condition, "不考虑拍照时，解释不应主打拍照/出片")


DECIDE_CASES = [
    {
        "id": "D01",
        "category": "预算语义",
        "input": "人均100以上，想吃好一点。",
        "expectation": "budgetMin=100，不应 budgetMax=100，不应 budget_strict",
        "check": check_budget_lower,
        "severity_if_fail": "P0",
    },
    {
        "id": "D02",
        "category": "预算语义",
        "input": "人均100以内，别太贵。",
        "expectation": "budgetMax=100，strict_limit",
        "check": check_budget_upper,
        "severity_if_fail": "P0",
    },
    {
        "id": "D03",
        "category": "菜系约束",
        "input": "不是非要湘菜，别太贵就行。",
        "expectation": "不能触发 cuisine_required=湘菜",
        "check": check_not_required_xiang,
        "severity_if_fail": "P0",
    },
    {
        "id": "D04",
        "category": "菜系约束",
        "input": "我明确想吃湘菜，多贵都行。",
        "expectation": "必须触发 cuisine_required=湘菜，首选应是湘菜",
        "check": check_required_xiang,
        "severity_if_fail": "P0",
    },
    {
        "id": "D05",
        "category": "否定句/辣度",
        "input": "不是不能吃辣，只是不想太辣。",
        "expectation": "不能触发 hard no_spicy，应是低辣偏好",
        "check": check_weak_spicy,
        "severity_if_fail": "P0",
    },
    {
        "id": "D06",
        "category": "饮食限制",
        "input": "多了一个不吃辣的人。",
        "expectation": "应触发 diet_no_spicy 硬约束",
        "check": check_no_spicy,
        "severity_if_fail": "P0",
    },
    {
        "id": "D07",
        "category": "等待/时间",
        "input": "现在就吃，好吃点，但不想排队。",
        "expectation": "eat_now + long_queue + needsPlanB",
        "check": check_now_no_queue,
        "severity_if_fail": "P0",
    },
    {
        "id": "D08",
        "category": "等待/时间",
        "input": "周末想找一家特别好吃的店，贵点没关系，可以提前安排。",
        "expectation": "planned/flexible，timeFlexibility 高",
        "check": check_planned,
        "severity_if_fail": "P1",
    },
    {
        "id": "D09",
        "category": "解释相关性",
        "input": "多贵都行，好吃就行。",
        "expectation": "价格不敏感，不应主打性价比",
        "check": check_no_value_reason,
        "severity_if_fail": "P0",
    },
    {
        "id": "D10",
        "category": "解释相关性",
        "input": "不考虑拍照，只看味道。",
        "expectation": "不应主打拍照/出片",
        "check": check_no_photo_reason,
        "severity_if_fail": "P1",
    },
]


def run_decide_case(case: Dict[str, Any]) -> Dict[str, Any]:
    payload = {"userInput": case["input"], "selectedTags": []}
    try:
        resp = post_json("/api/decide", payload)
        passed, reason = case["check"](resp)
        mi = get_meal_intent(resp)
        profile = get_constraint_profile(resp)
        top = get_top(resp)

        return {
            "id": case["id"],
            "category": case["category"],
            "input": case["input"],
            "expectation": case["expectation"],
            "passed": passed,
            "severity": "PASS" if passed else case["severity_if_fail"],
            "reason": reason,
            "mealIntentSummary": {
                "scene": mi.get("scene"),
                "budgetMax": mi.get("budgetMax"),
                "budgetMin": mi.get("budgetMin"),
                "budgetTarget": mi.get("budgetTarget"),
                "budgetIntent": mi.get("budgetIntent"),
                "priceSensitivity": mi.get("priceSensitivity"),
                "cuisinePreference": mi.get("cuisinePreference"),
                "cuisineOptional": mi.get("cuisineOptional"),
                "dietConstraints": mi.get("dietConstraints"),
                "spicyTolerance": mi.get("spicyTolerance"),
                "avoidRisks": mi.get("avoidRisks"),
                "waitToleranceMinutes": mi.get("waitToleranceMinutes"),
                "diningTimingIntent": mi.get("diningTimingIntent"),
                "needsPlanB": mi.get("needsPlanB"),
                "semanticWarnings": mi.get("semanticWarnings"),
            },
            "constraintProfile": profile,
            "topRecommendation": {
                "restaurantId": top.get("restaurantId"),
                "restaurantName": top.get("restaurantName"),
                "cuisine": top.get("cuisine"),
                "tags": top.get("tags"),
                "oneLiner": top.get("oneLiner"),
            },
            "raw": resp,
        }
    except Exception as e:
        return {
            "id": case["id"],
            "category": case["category"],
            "input": case["input"],
            "expectation": case["expectation"],
            "passed": False,
            "severity": "P0",
            "reason": f"接口调用失败：{e}",
            "raw": {},
        }


def write_report(results: List[Dict[str, Any]]) -> None:
    out_dir = Path("outputs")
    out_dir.mkdir(exist_ok=True)

    md_path = out_dir / "manual_semantic_check.md"
    json_path = out_dir / "manual_semantic_check_raw.json"

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed
    p0 = sum(1 for r in results if r["severity"] == "P0")
    p1 = sum(1 for r in results if r["severity"] == "P1")

    lines = []
    lines.append("# Manual Semantic Check\n")
    lines.append(f"- Total: {total}\n")
    lines.append(f"- Passed: {passed}\n")
    lines.append(f"- Failed: {failed}\n")
    lines.append(f"- P0: {p0}\n")
    lines.append(f"- P1: {p1}\n\n")

    lines.append("| ID | 类别 | 输入 | 期望 | 结论 | 失败原因 |\n")
    lines.append("|---|---|---|---|---|---|\n")

    for r in results:
        verdict = "✅ PASS" if r["passed"] else f"❌ {r['severity']}"
        lines.append(
            f"| {r['id']} | {r['category']} | {r['input']} | {r['expectation']} | {verdict} | {r['reason']} |\n"
        )

    lines.append("\n## Details\n")

    for r in results:
        lines.append(f"\n### {r['id']} {r['input']}\n")
        lines.append(f"- 结论：{'PASS' if r['passed'] else r['severity']}\n")
        lines.append(f"- 检查结果：{r['reason']}\n")

        if "mealIntentSummary" in r:
            lines.append("\n**mealIntent 摘要**\n\n")
            lines.append("```json\n")
            lines.append(jdump(r["mealIntentSummary"]))
            lines.append("\n```\n")

        if "topRecommendation" in r:
            lines.append("\n**topRecommendation 摘要**\n\n")
            lines.append("```json\n")
            lines.append(jdump(r["topRecommendation"]))
            lines.append("\n```\n")

        if "constraintProfile" in r:
            lines.append("\n**constraintProfile**\n\n")
            lines.append("```json\n")
            lines.append(jdump(r["constraintProfile"]))
            lines.append("\n```\n")

    written_md = safe_write_text(md_path, "".join(lines))
    written_json = safe_write_text(json_path, jdump(results))

    print(f"\nDone.")
    print(f"Markdown report: {written_md}")
    print(f"Raw JSON: {written_json}")


def main() -> None:
    results = []
    for case in DECIDE_CASES:
        print(f"Running {case['id']}: {case['input']}")
        results.append(run_decide_case(case))

    write_report(results)


if __name__ == "__main__":
    main()
