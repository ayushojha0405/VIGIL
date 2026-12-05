"""Unit and integration tests for Phase 13 evaluation and confidence calibration."""

import json
from pathlib import Path

import numpy as np

from ml.datasets.prepare_dataset import VALID_LABELS
from ml.evaluation.calibration import (
    determine_confidence_thresholds,
    evaluate_calibration_metrics,
    fit_temperature_scaler,
    softmax_with_temperature,
)
from ml.evaluation.confusion_matrix import compute_confusion_matrix_stats
from ml.evaluation.evaluate import (
    DEFAULT_CALIBRATION_CONFIG_PATH,
    DEFAULT_EVALUATION_REPORT_PATH,
    DEFAULT_EVALUATION_SUMMARY_PATH,
    run_evaluation_and_calibration,
)


def test_confusion_matrix_stats_computes_fp_fn_and_binary_safety() -> None:
    """Verify per-class FP/FN rates and binary SAFE-vs-Violation safety metrics."""
    y_true = ["SAFE", "SAFE", "THREAT", "COERCION", "PRIVACY_RISK"]
    y_pred = ["SAFE", "THREAT", "SAFE", "THREAT", "PRIVACY_RISK"]

    stats = compute_confusion_matrix_stats(y_true, y_pred, labels=VALID_LABELS)
    assert stats["total_samples"] == 5
    assert stats["per_class"]["SAFE"]["tp"] == 1
    assert stats["per_class"]["SAFE"]["fp"] == 1
    assert stats["per_class"]["SAFE"]["fn"] == 1
    assert stats["per_class"]["THREAT"]["fp"] == 2
    assert stats["binary_safety"]["violation_fn"] == 1
    assert stats["binary_safety"]["violation_fp"] == 1
    assert stats["binary_safety"]["violation_recall"] == round(2 / 3, 4)


def test_temperature_scaling_softens_overconfident_logits() -> None:
    """Verify T >= 1.0 temperature scaling lowers NLL when synthetic validation logits are overconfident."""
    rng = np.random.default_rng(7)
    true_idx = np.array([0, 1, 2, 3, 4, 5] * 10)
    logits = rng.normal(0.0, 1.0, size=(len(true_idx), 6))
    for i, lbl in enumerate(true_idx):
        # Simulate sharp logits with 15% label noise so optimal T > 1.0.
        target = lbl if i % 7 != 0 else (lbl + 1) % 6
        logits[i, target] += 6.0

    uncal = evaluate_calibration_metrics(logits, true_idx, temperature=1.0)
    t_star = fit_temperature_scaler(logits, true_idx)
    cal = evaluate_calibration_metrics(logits, true_idx, temperature=t_star)

    assert t_star > 1.0
    assert cal["nll"] <= uncal["nll"]
    probs = softmax_with_temperature(logits, temperature=t_star)
    assert np.allclose(probs.sum(axis=1), 1.0)


def test_determine_confidence_thresholds_returns_ordered_band() -> None:
    """Verify calibrated threshold selector yields valid review < confidence boundaries."""
    probs = np.array(
        [
            [0.95, 0.01, 0.01, 0.01, 0.01, 0.01],
            [0.92, 0.02, 0.02, 0.02, 0.01, 0.01],
            [0.02, 0.91, 0.04, 0.01, 0.01, 0.01],
            [0.05, 0.45, 0.40, 0.05, 0.03, 0.02],  # Misclassified borderline sample
        ]
    )
    true_idx = np.array([0, 0, 1, 2])
    res = determine_confidence_thresholds(probs, true_idx, labels=VALID_LABELS)
    assert 0.35 <= res["review_threshold"] < res["confidence_threshold"] <= 0.95


def test_saved_evaluation_artifacts_and_pipeline_reproducibility(tmp_path: Path) -> None:
    """Verify calibration_config.json, evaluation_summary.json, evaluation_report.md, and rerun."""
    assert DEFAULT_CALIBRATION_CONFIG_PATH.is_file()
    assert DEFAULT_EVALUATION_SUMMARY_PATH.is_file()
    assert DEFAULT_EVALUATION_REPORT_PATH.is_file()

    cal_cfg = json.loads(DEFAULT_CALIBRATION_CONFIG_PATH.read_text(encoding="utf-8"))
    assert cal_cfg["temperature"] >= 1.0
    assert 0.3 <= cal_cfg["review_threshold"] < cal_cfg["confidence_threshold"] <= 1.0
    assert tuple(cal_cfg["labels"]) == VALID_LABELS

    report_md = DEFAULT_EVALUATION_REPORT_PATH.read_text(encoding="utf-8")
    assert "Probability Calibration (Temperature Scaling)" in report_md
    assert "False Negatives & False Positives Audit" in report_md

    rerun = run_evaluation_and_calibration(
        calibration_config_path=tmp_path / "cal_cfg.json",
        summary_path=tmp_path / "eval_summary.json",
        report_path=tmp_path / "eval_report.md",
    )
    assert rerun["test_confusion"]["binary_safety"]["violation_false_negative_rate"] <= 0.05
    assert rerun["test_confusion"]["binary_safety"]["safe_false_positive_rate"] == 0.0
