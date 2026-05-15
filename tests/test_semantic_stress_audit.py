# -*- coding: utf-8 -*-
"""Audit harness for free-form semantic stress cases.

These tests verify the audit suite itself is broad and executable. The full
semantic pass/fail details are written by scripts/run_semantic_stress_audit.py
to outputs/semantic_stress_report.md, so production code is not changed just to
make exploratory audit cases pass.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "run_semantic_stress_audit.py"


def _load_audit_module():
    spec = importlib.util.spec_from_file_location("semantic_stress_audit", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_semantic_stress_case_bank_is_broad_enough():
    audit = _load_audit_module()
    categories = {case.category for case in audit.CASES}

    assert len(audit.CASES) >= 60
    assert len(categories) >= 12
    assert {"预算语义", "菜系要求", "饮食限制", "等待与时间", "Replan", "解释理由相关性"} <= categories


def test_semantic_stress_audit_runner_executes_smoke_subset():
    audit = _load_audit_module()
    result = audit.run_audit(max_cases=6, write_report=False)

    assert result["total"] == 6
    assert result["passed"] + result["failed"] == 6
    assert "results" in result
    for item in result["results"]:
        assert "mealIntent" in item
        assert "constraintProfile" in item
        assert "topRecommendation" in item
