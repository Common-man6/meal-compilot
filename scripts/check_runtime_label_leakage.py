# -*- coding: utf-8 -*-
"""Check whether runtime code reads hidden evaluation labels.

The scanner is intentionally conservative and text-based so it can run even
when the active Python interpreter is older than the app's required version.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PATHS = [
    ROOT / "app.py",
    ROOT / "services",
    ROOT / "static",
]

HIDDEN_FIELDS = {
    "ground_truth",
    "groundTruth",
    "hidden_label",
    "hiddenLabel",
    "shop_type",
    "shopType",
    "true_quality",
    "trueQuality",
}

DIRECT_READ_PATTERNS = [
    re.compile(r"\.get\(\s*['\"](?P<field>[^'\"]+)['\"]"),
    re.compile(r"\[\s*['\"](?P<field>[^'\"]+)['\"]\s*\]"),
]


def iter_files() -> List[Path]:
    files = []  # type: List[Path]
    for path in RUNTIME_PATHS:
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.suffix in {".py", ".js", ".html"}:
                    files.append(child)
    return sorted(files)


def scan_text(path: Path, text: str) -> List[Dict[str, Any]]:
    findings = []  # type: List[Dict[str, Any]]
    display_path = _display_path(path)
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            continue

        for pattern in DIRECT_READ_PATTERNS:
            for match in pattern.finditer(line):
                field = match.group("field")
                if field in HIDDEN_FIELDS:
                    findings.append({
                        "risk": "high",
                        "file": display_path,
                        "line": lineno,
                        "field": field,
                        "context": stripped[:180],
                    })

        for field in HIDDEN_FIELDS:
            if field in line:
                findings.append({
                    "risk": "info",
                    "file": display_path,
                    "line": lineno,
                    "field": field,
                    "context": stripped[:180],
                })
    return findings


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def scan() -> Dict[str, Any]:
    findings = []  # type: List[Dict[str, Any]]
    for path in iter_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8", errors="replace")
        findings.extend(scan_text(path, text))

    high_risk = [item for item in findings if item["risk"] == "high"]
    return {
        "boundary": {
            "scanned_runtime_paths": [str(path.relative_to(ROOT)) for path in RUNTIME_PATHS],
            "hidden_fields": sorted(HIDDEN_FIELDS),
            "scanner_type": "text_direct_field_read_scan",
        },
        "status": "PASS" if not high_risk else "FAIL",
        "high_risk_count": len(high_risk),
        "finding_count": len(findings),
        "findings": findings,
    }


def write_report(report: Dict[str, Any]) -> None:
    output_dir = ROOT / "outputs"
    output_dir.mkdir(exist_ok=True)
    json_path = output_dir / "runtime_label_leakage_report.json"
    md_path = output_dir / "runtime_label_leakage_report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Runtime Label Leakage Report",
        "",
        "This report checks whether runtime files directly read hidden evaluation labels.",
        "",
        f"- Status: `{report['status']}`",
        f"- High-risk direct reads: `{report['high_risk_count']}`",
        f"- Total findings including informational mentions: `{report['finding_count']}`",
        "",
        "## Findings",
        "",
        "| Risk | File | Line | Field | Context |",
        "| --- | --- | ---: | --- | --- |",
    ]
    if report["findings"]:
        for item in report["findings"]:
            context = str(item["context"]).replace("|", "\\|")
            lines.append(
                f"| {item['risk']} | `{item['file']}` | {item['line']} | `{item['field']}` | {context} |"
            )
    else:
        lines.append("| PASS | - | - | - | No hidden-label direct reads found. |")

    lines.extend([
        "",
        "## Boundary",
        "",
        "- Hidden labels may be used in data generation or offline evaluation only.",
        "- Runtime ranking must use observable synthetic fields and user intent only.",
        "- This text scanner detects direct field reads; it is not a formal proof of semantic independence.",
    ])
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print("Wrote", json_path)
    print("Wrote", md_path)


def main() -> None:
    report = scan()
    write_report(report)
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
