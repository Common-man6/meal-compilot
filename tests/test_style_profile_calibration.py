# -*- coding: utf-8 -*-
import json
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app import app
from scripts.calibrate_review_style import (
    DEFAULT_LEGACY_PROFILE,
    DEFAULT_MODERN_OVERLAY,
    DEFAULT_PROFILE,
    DEFAULT_TRAIN,
    build_modern_review_style_overlay,
    build_style_profile,
    load_style_profile_or_default,
    read_calibration_rows,
)
from scripts.check_data_quality import analyze


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "restaurants.json"


def _restaurants():
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))["restaurants"]


def _reviews():
    return [review for restaurant in _restaurants() for review in restaurant.get("reviews", [])]


def test_train_csv_can_generate_style_profile():
    fields, rows = read_calibration_rows(DEFAULT_TRAIN)
    profile = build_style_profile(fields, rows)

    assert profile["rowCount"] > 30000
    assert "Food#Taste" in profile["aspectMentionDistribution"]
    assert profile["sourceRole"] == "aspect_distribution_calibration_source"
    assert profile["aspectMentionDistribution"]["Food#Taste"] > 0.5
    assert profile["aspectCooccurrence"]
    assert profile["notMentionedRatio"]["Food#Taste"] < 0.2
    assert profile["reviewLengthProfile"]["median"] > 50
    assert "generationGuidelines" in profile
    assert "rawReviews" not in profile
    assert "reviewSamples" not in profile


def test_style_profile_file_exists_and_has_no_raw_reviews():
    profile = json.loads(DEFAULT_LEGACY_PROFILE.read_text(encoding="utf-8"))

    assert profile["rowCount"] > 30000
    assert profile["sourceRole"] == "aspect_distribution_calibration_source"
    assert profile["usageBoundary"].startswith("Aggregate style calibration only")
    serialized = json.dumps(profile, ensure_ascii=False)
    fields, rows = read_calibration_rows(DEFAULT_TRAIN)
    first_review = rows[0]["review"].strip()
    assert first_review not in serialized


def test_modern_review_style_overlay_is_handcrafted_and_bounded():
    overlay = json.loads(DEFAULT_MODERN_OVERLAY.read_text(encoding="utf-8"))
    generated = build_modern_review_style_overlay()

    assert overlay["sourceRole"] == "modern_language_style_overlay"
    assert overlay["source"] == "handcrafted_project_rules"
    assert "不踩雷" in overlay["languageStyle"]["commonModernExpressions"]
    assert "绝绝子" in overlay["languageStyle"]["bannedOverlyTrendyExpressions"]
    assert overlay["languageStyle"]["avoidOveruse"]
    assert generated["sourceRole"] == overlay["sourceRole"]


def test_missing_style_profile_uses_default_without_crashing(tmp_path):
    profile = load_style_profile_or_default(tmp_path / "missing-style-profile.json")

    assert profile["rowCount"] == 0
    assert profile["reviewLengthProfile"]["average"] == 0


def test_restaurants_do_not_copy_train_reviews_or_private_markers():
    fields, rows = read_calibration_rows(DEFAULT_TRAIN)
    raw_reviews = {row["review"].strip() for row in rows if len(row.get("review", "").strip()) >= 30}
    generated_contents = [review.get("content", "").strip() for review in _reviews()]

    assert not raw_reviews.intersection(generated_contents)
    assert not any("http://" in content or "https://" in content or "www." in content for content in generated_contents)
    assert not any("这是一条合成评论" in content or "真实平台" in content for content in generated_contents)


def test_synthetic_aspect_distribution_is_calibrated_but_not_overstuffed():
    reviews = _reviews()
    aspect_counts = Counter(aspect for review in reviews for aspect in review.get("aspects", []))
    review_count = len(reviews)

    assert aspect_counts["taste"] == max(aspect_counts.values())
    assert aspect_counts["taste"] / review_count >= 0.25
    assert aspect_counts["price"] / review_count < 0.25
    assert aspect_counts["wait"] / review_count < 0.2
    assert all(1 <= len(review.get("aspects", [])) <= 2 for review in reviews)


def test_quality_checker_reports_no_source_leakage():
    metrics = analyze(_restaurants())
    leakage = metrics["source_leakage_quality"]
    modern = metrics["modern_review_quality"]

    assert leakage["hard_errors"] == 0
    assert leakage["exactReviewCopies"] == []
    assert leakage["phoneHits"] == []
    assert leakage["urlHits"] == []
    assert modern["hard_errors"] == 0
    assert 0.03 <= modern["modernTermRatio"] <= 0.35
    assert modern["valueTermRatio"] < 0.25
    assert modern["overTrendyHits"] == []
    assert modern["waitCauseTermDistribution"]


def test_api_still_works_after_style_calibration(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "rule_only")
    client = TestClient(app)

    tags_resp = client.get("/api/tags")
    decide_resp = client.post(
        "/api/decide",
        json={"userInput": "一个人吃，多贵都没关系，好吃就行，不排队。", "selectedTags": []},
    )

    assert tags_resp.status_code == 200
    assert decide_resp.status_code == 200
    body = decide_resp.json()
    assert body.get("finalDecision")
    assert body.get("decisionRanking")
