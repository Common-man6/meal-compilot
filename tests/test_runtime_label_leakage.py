# -*- coding: utf-8 -*-
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from check_runtime_label_leakage import scan_text


def test_runtime_label_leakage_detects_direct_read():
    findings = scan_text(
        Path("services/example.py"),
        'value = restaurant.get("ground_truth")\n',
    )
    assert any(item["risk"] == "high" for item in findings)


def test_runtime_label_leakage_allows_observable_fields():
    findings = scan_text(
        Path("services/example.py"),
        'value = restaurant.get("platformRating")\n',
    )
    assert not findings
