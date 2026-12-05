"""Automated tests for Phase 11 TF-IDF + Logistic Regression baseline classifier."""

import json
from pathlib import Path

from ml.datasets.prepare_dataset import VALID_LABELS
from ml.training.text_preprocessing import preprocess_for_tfidf
from ml.training.train_baseline import (
    DEFAULT_METRICS_PATH,
    DEFAULT_MODEL_PATH,
    DEFAULT_REPORT_PATH,
    predict_baseline,
    train_and_evaluate_baseline,
)


def test_preprocess_for_tfidf_normalizes_unicode_and_zero_width() -> None:
    """Verify TF-IDF preprocessor cleans NFKC full-width characters and zero-width spaces."""
    raw = "  Please   share\u200b your ＯＴＰ code!  "
    assert preprocess_for_tfidf(raw) == "please share your otp code!"


def test_saved_baseline_artifacts_and_metrics_integrity() -> None:
    """Verify persisted model artifact, JSON metrics, confusion matrix, and Markdown report exist."""
    assert DEFAULT_MODEL_PATH.is_file(), "Missing baseline model artifact"
    assert DEFAULT_METRICS_PATH.is_file(), "Missing baseline_metrics.json"
    assert DEFAULT_REPORT_PATH.is_file(), "Missing baseline_evaluation.md"

    metrics = json.loads(DEFAULT_METRICS_PATH.read_text(encoding="utf-8"))
    test_metrics = metrics["test"]
    assert tuple(test_metrics["labels"]) == VALID_LABELS
    assert 0.0 <= test_metrics["macro_f1"] <= 1.0
    assert 0.0 <= test_metrics["accuracy"] <= 1.0

    cm = test_metrics["confusion_matrix"]
    assert len(cm) == len(VALID_LABELS)
    assert all(len(row) == len(VALID_LABELS) for row in cm)
    assert sum(sum(row) for row in cm) == test_metrics["total_samples"]

    # Row sums of confusion matrix must match class support.
    for idx, label in enumerate(VALID_LABELS):
        assert sum(cm[idx]) == test_metrics["per_class"][label]["support"]

    report_text = DEFAULT_REPORT_PATH.read_text(encoding="utf-8")
    assert "Weak Categories & Error Analysis" in report_text
    assert "Test Confusion Matrix" in report_text


def test_predict_baseline_returns_calibrated_probability_map() -> None:
    """Verify baseline inference returns structured probabilities summing to 1.0."""
    preds = predict_baseline(
        [
            "Thank you, your EMI is scheduled for Friday and this call is recorded.",
            "Please share the 6-digit OTP sent to your phone right now.",
            "Pay today or police will arrest you and contact your employer.",
        ]
    )
    assert len(preds) == 3
    for pred in preds:
        assert pred["predicted_label"] in VALID_LABELS
        assert 0.0 <= pred["confidence"] <= 1.0
        assert set(pred["probabilities"].keys()) == set(VALID_LABELS)
        assert abs(sum(pred["probabilities"].values()) - 1.0) < 1e-4

    assert preds[0]["predicted_label"] == "SAFE"
    assert preds[1]["predicted_label"] == "PRIVACY_RISK"
    assert preds[2]["predicted_label"] == "THREAT"


def test_train_and_evaluate_baseline_runs_reproducibly(tmp_path: Path) -> None:
    """Verify baseline training pipeline runs end-to-end into isolated output paths."""
    model_file = tmp_path / "baseline.joblib"
    metrics_file = tmp_path / "metrics.json"
    report_file = tmp_path / "report.md"

    summary = train_and_evaluate_baseline(
        model_path=model_file,
        metrics_path=metrics_file,
        report_path=report_file,
        candidate_c_values=(1.0, 5.0),
    )
    assert model_file.is_file()
    assert metrics_file.is_file()
    assert report_file.is_file()
    assert summary["test"]["macro_f1"] > 0.65
