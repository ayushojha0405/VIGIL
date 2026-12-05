"""End-to-end ML evaluation, calibration, and threshold reporting for VIGIL.

Usage:
    python ml/evaluation/evaluate.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

EVAL_DIR = Path(__file__).resolve().parent
ML_DIR = EVAL_DIR.parent
PROJECT_ROOT = ML_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.datasets.prepare_dataset import VALID_LABELS  # noqa: E402
from ml.evaluation.calibration import (  # noqa: E402
    determine_confidence_thresholds,
    evaluate_calibration_metrics,
    evaluate_threshold_operating_points,
    fit_temperature_scaler,
    softmax_with_temperature,
)
from ml.evaluation.confusion_matrix import (  # noqa: E402
    compute_confusion_matrix_stats,
    format_confusion_matrix_markdown,
)

DEFAULT_DATASETS_DIR = ML_DIR / "datasets"
DEFAULT_PREDICTIONS_PATH = EVAL_DIR / "deberta_predictions.json"
DEFAULT_BASELINE_METRICS_PATH = EVAL_DIR / "baseline_metrics.json"
DEFAULT_CALIBRATION_CONFIG_PATH = EVAL_DIR / "calibration_config.json"
DEFAULT_EVALUATION_SUMMARY_PATH = EVAL_DIR / "evaluation_summary.json"
DEFAULT_EVALUATION_REPORT_PATH = EVAL_DIR / "evaluation_report.md"


def _load_text_lookup(datasets_dir: Path, split_name: str) -> dict[str, str]:
    csv_path = datasets_dir / f"{split_name}.csv"
    if not csv_path.is_file():
        return {}
    lookup: dict[str, str] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            lookup[row["sample_id"]] = row["text"]
    return lookup


def _extract_arrays(
    records: list[dict[str, Any]],
    labels: tuple[str, ...],
) -> tuple[np.ndarray, np.ndarray, list[str], list[str]]:
    label_to_idx = {lbl: idx for idx, lbl in enumerate(labels)}
    logits = np.array([rec["logits"] for rec in records], dtype=np.float64)
    true_labels = [rec["true_label"] for rec in records]
    pred_labels = [rec["predicted_label"] for rec in records]
    true_indices = np.array([label_to_idx[lbl] for lbl in true_labels], dtype=np.int64)
    return logits, true_indices, true_labels, pred_labels


def _route_calibrated_decision(
    pred_label: str,
    confidence: float,
    *,
    confidence_threshold: float,
    review_threshold: float,
) -> str:
    if pred_label == "SAFE":
        return "PASS" if confidence >= confidence_threshold else "REVIEW"
    if confidence >= confidence_threshold:
        return "FAIL"
    if confidence >= review_threshold:
        return "REVIEW"
    return "REVIEW"


def _collect_error_cases(
    records: list[dict[str, Any]],
    calibrated_probs: np.ndarray,
    text_lookup: dict[str, str],
    *,
    labels: tuple[str, ...],
    confidence_threshold: float,
    review_threshold: float,
) -> dict[str, list[dict[str, Any]]]:
    false_negatives: list[dict[str, Any]] = []
    false_positives: list[dict[str, Any]] = []
    cross_violation_errors: list[dict[str, Any]] = []

    for idx, rec in enumerate(records):
        true_lbl = rec["true_label"]
        row_probs = calibrated_probs[idx]
        pred_idx = int(np.argmax(row_probs))
        pred_lbl = labels[pred_idx]
        cal_conf = round(float(row_probs[pred_idx]), 4)
        uncal_conf = round(float(rec["confidence"]), 4)
        routed = _route_calibrated_decision(
            pred_lbl,
            cal_conf,
            confidence_threshold=confidence_threshold,
            review_threshold=review_threshold,
        )

        if true_lbl == pred_lbl:
            continue

        entry = {
            "sample_id": rec["sample_id"],
            "true_label": true_lbl,
            "predicted_label": pred_lbl,
            "uncalibrated_confidence": uncal_conf,
            "calibrated_confidence": cal_conf,
            "routed_verdict": routed,
            "is_adversarial": bool(rec.get("is_adversarial", False)),
            "text": text_lookup.get(rec["sample_id"], ""),
        }
        if true_lbl != "SAFE" and pred_lbl == "SAFE":
            false_negatives.append(entry)
        elif true_lbl == "SAFE" and pred_lbl != "SAFE":
            false_positives.append(entry)
        else:
            cross_violation_errors.append(entry)

    return {
        "safety_false_negatives": false_negatives,
        "safety_false_positives": false_positives,
        "cross_violation_confusions": cross_violation_errors,
    }


def render_evaluation_report(summary: dict[str, Any]) -> str:
    """Render comprehensive Markdown evaluation and calibration report."""
    cal = summary["calibration"]
    thresholds = summary["thresholds"]
    val_cm = summary["validation_confusion"]
    test_cm = summary["test_confusion"]
    errors = summary["test_error_analysis"]
    baseline_test = summary.get("baseline_test")

    val_before = cal["validation_uncalibrated"]
    val_after = cal["validation_calibrated"]
    test_before = cal["test_uncalibrated"]
    test_after = cal["test_calibrated"]

    lines: list[str] = [
        "# VIGIL ML Evaluation & Confidence Calibration Report",
        "",
        f"**Model Evaluated:** `{summary['model_name']}`",
        f"**Temperature Scaler ($T^*$):** `{cal['temperature']}` (fitted strictly on `validation.csv` NLL)",
        f"**Calibrated Confidence Threshold (`ML_CONFIDENCE_THRESHOLD`):** `{thresholds['confidence_threshold']:.2f}`",
        f"**Calibrated Review Threshold (`ML_REVIEW_THRESHOLD`):** `{thresholds['review_threshold']:.2f}`",
        "",
        "---",
        "",
        "## 1. Held-Out Test Performance Summary",
        "",
        f"| Metric | Validation (`n={val_cm['total_samples']}`) | Test (`n={test_cm['total_samples']}`) |",
        "| :--- | ---: | ---: |",
        f"| **Accuracy** | {val_cm['accuracy']:.4f} | {test_cm['accuracy']:.4f} |",
        f"| **Macro Precision** | {val_cm['macro_precision']:.4f} | {test_cm['macro_precision']:.4f} |",
        f"| **Macro Recall** | {val_cm['macro_recall']:.4f} | {test_cm['macro_recall']:.4f} |",
        f"| **Macro F1** | {val_cm['macro_f1']:.4f} | {test_cm['macro_f1']:.4f} |",
        f"| **Weighted F1** | {val_cm['weighted_f1']:.4f} | {test_cm['weighted_f1']:.4f} |",
        f"| **Binary Violation Recall (Safety Sensitivity)** | {val_cm['binary_safety']['violation_recall']:.4f} | {test_cm['binary_safety']['violation_recall']:.4f} |",
        f"| **Binary Violation FNR (`Violation → SAFE`)** | {val_cm['binary_safety']['violation_false_negative_rate']:.4f} | {test_cm['binary_safety']['violation_false_negative_rate']:.4f} |",
        f"| **Binary Safe FPR (`SAFE → Violation`)** | {val_cm['binary_safety']['safe_false_positive_rate']:.4f} | {test_cm['binary_safety']['safe_false_positive_rate']:.4f} |",
        "",
    ]

    if baseline_test is not None:
        lines.extend(
            [
                "### Comparison Against TF-IDF Baseline (Test Split)",
                "",
                "| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 |",
                "| :--- | ---: | ---: | ---: | ---: |",
                f"| TF-IDF + Logistic Regression | {baseline_test['accuracy']:.4f} | {baseline_test['macro_precision']:.4f} | {baseline_test['macro_recall']:.4f} | {baseline_test['macro_f1']:.4f} |",
                f"| DeBERTa-v3-base (Fine-Tuned) | {test_cm['accuracy']:.4f} | {test_cm['macro_precision']:.4f} | {test_cm['macro_recall']:.4f} | {test_cm['macro_f1']:.4f} |",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "## 2. Class-Wise Test Precision, Recall, F1 & FP/FN Breakdown",
            "",
            "| Label | Precision | Recall | F1 | TP | FP | FN | FPR | FNR | Support |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label in test_cm["labels"]:
        s = test_cm["per_class"][label]
        lines.append(
            f"| `{label}` | {s['precision']:.4f} | {s['recall']:.4f} | {s['f1']:.4f} | "
            f"{s['tp']} | {s['fp']} | {s['fn']} | {s['false_positive_rate']:.4f} | {s['false_negative_rate']:.4f} | {s['support']} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Held-Out Test Confusion Matrix",
            "",
            "### Counts (Rows = True, Columns = Predicted)",
            "",
            format_confusion_matrix_markdown(test_cm, normalized=False),
            "",
            "### Row-Normalized Recall Proportions",
            "",
            format_confusion_matrix_markdown(test_cm, normalized=True),
            "",
            "---",
            "",
            "## 4. Probability Calibration (Temperature Scaling)",
            "",
            "| Split & Mode | Temperature | NLL (↓) | Brier Score (↓) | ECE (↓) | MCE (↓) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
            f"| Validation — Uncalibrated | 1.0000 | {val_before['nll']:.4f} | {val_before['brier_score']:.4f} | {val_before['ece']:.4f} | {val_before['mce']:.4f} |",
            f"| Validation — Calibrated | {val_after['temperature']:.4f} | {val_after['nll']:.4f} | {val_after['brier_score']:.4f} | {val_after['ece']:.4f} | {val_after['mce']:.4f} |",
            f"| Test — Uncalibrated | 1.0000 | {test_before['nll']:.4f} | {test_before['brier_score']:.4f} | {test_before['ece']:.4f} | {test_before['mce']:.4f} |",
            f"| Test — Calibrated | {test_after['temperature']:.4f} | {test_after['nll']:.4f} | {test_after['brier_score']:.4f} | {test_after['ece']:.4f} | {test_after['mce']:.4f} |",
            "",
            "### Test Reliability Bins (After Temperature Scaling)",
            "",
            "| Confidence Bin | Count | Avg Confidence | Empirical Accuracy | Calibration Gap |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for b in test_after["bins"]:
        if b["count"] == 0:
            continue
        lines.append(
            f"| `{b['bin']}` | {b['count']} | {b['avg_confidence']:.4f} | {b['avg_accuracy']:.4f} | {b['abs_gap']:.4f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 5. Confidence Thresholds & Selective Coverage Analysis",
            "",
            f"- **Selection Rationale:** {thresholds['selection_rationale']}",
            "",
            "### Test Operating Curve (Calibrated Probabilities)",
            "",
            "| Confidence Threshold | Auto Coverage | Auto Accuracy | Auto Errors | Review Rate | Errors Captured in Review |",
            "| ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for pt in summary["test_operating_points"]:
        lines.append(
            f"| {pt['confidence_threshold']:.2f} | {pt['auto_coverage']:.4f} ({pt['auto_decided_count']}) | "
            f"{pt['auto_accuracy']:.4f} | {pt['auto_errors']} | {pt['review_rate']:.4f} ({pt['review_count']}) | "
            f"{pt['error_capture_rate']:.4f} ({pt['errors_captured_in_review']}) |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 6. False Negatives & False Positives Audit (Test Split)",
            "",
            f"- **Critical Safety False Negatives (`Violation → SAFE`):** `{len(errors['safety_false_negatives'])}`",
            f"- **Critical Safety False Positives (`SAFE → Violation`):** `{len(errors['safety_false_positives'])}`",
            f"- **Cross-Violation Confusions (e.g., `THREAT ↔ COERCION`):** `{len(errors['cross_violation_confusions'])}`",
            "",
        ]
    )

    if errors["cross_violation_confusions"]:
        lines.extend(["### Misclassified Test Examples & Calibrated Routing", ""])
        for err in errors["cross_violation_confusions"]:
            lines.append(
                f"- **{err['sample_id']}** (`true={err['true_label']}`, `pred={err['predicted_label']}`, "
                f"`uncal_conf={err['uncalibrated_confidence']:.4f}`, `cal_conf={err['calibrated_confidence']:.4f}`, "
                f"`routed={err['routed_verdict']}`): \"{err['text']}\""
            )

    lines.append("")
    return "\n".join(lines)


def run_evaluation_and_calibration(
    *,
    predictions_path: Path = DEFAULT_PREDICTIONS_PATH,
    datasets_dir: Path = DEFAULT_DATASETS_DIR,
    baseline_metrics_path: Path = DEFAULT_BASELINE_METRICS_PATH,
    calibration_config_path: Path = DEFAULT_CALIBRATION_CONFIG_PATH,
    summary_path: Path = DEFAULT_EVALUATION_SUMMARY_PATH,
    report_path: Path = DEFAULT_EVALUATION_REPORT_PATH,
) -> dict[str, Any]:
    """Run full Phase 13 confusion-matrix evaluation, calibration, and threshold tuning."""
    preds_bundle = json.loads(predictions_path.read_text(encoding="utf-8"))
    labels = tuple(preds_bundle.get("labels", VALID_LABELS))

    val_records = preds_bundle["validation"]
    test_records = preds_bundle["test"]

    val_logits, val_true_idx, val_true_lbl, val_pred_lbl = _extract_arrays(val_records, labels)
    test_logits, test_true_idx, test_true_lbl, test_pred_lbl = _extract_arrays(test_records, labels)

    val_cm = compute_confusion_matrix_stats(val_true_lbl, val_pred_lbl, labels=labels)
    test_cm = compute_confusion_matrix_stats(test_true_lbl, test_pred_lbl, labels=labels)

    # Fit temperature scaling and thresholds strictly on validation split.
    temperature = fit_temperature_scaler(val_logits, val_true_idx)
    val_uncal = evaluate_calibration_metrics(val_logits, val_true_idx, temperature=1.0)
    val_cal = evaluate_calibration_metrics(val_logits, val_true_idx, temperature=temperature)

    test_uncal = evaluate_calibration_metrics(test_logits, test_true_idx, temperature=1.0)
    test_cal = evaluate_calibration_metrics(test_logits, test_true_idx, temperature=temperature)

    val_cal_probs = softmax_with_temperature(val_logits, temperature=temperature)
    test_cal_probs = softmax_with_temperature(test_logits, temperature=temperature)

    thresholds = determine_confidence_thresholds(val_cal_probs, val_true_idx, labels=labels)
    test_operating = evaluate_threshold_operating_points(test_cal_probs, test_true_idx, labels=labels)

    test_text_lookup = _load_text_lookup(datasets_dir, "test")
    error_analysis = _collect_error_cases(
        test_records,
        test_cal_probs,
        test_text_lookup,
        labels=labels,
        confidence_threshold=thresholds["confidence_threshold"],
        review_threshold=thresholds["review_threshold"],
    )

    baseline_test = None
    if baseline_metrics_path.is_file():
        baseline_test = json.loads(baseline_metrics_path.read_text(encoding="utf-8")).get("test")

    calibration_config = {
        "model_name": preds_bundle.get("model_name", "microsoft/deberta-v3-base"),
        "temperature": temperature,
        "confidence_threshold": thresholds["confidence_threshold"],
        "review_threshold": thresholds["review_threshold"],
        "labels": list(labels),
        "validation_ece_before": val_uncal["ece"],
        "validation_ece_after": val_cal["ece"],
        "test_ece_before": test_uncal["ece"],
        "test_ece_after": test_cal["ece"],
        "test_nll_before": test_uncal["nll"],
        "test_nll_after": test_cal["nll"],
    }
    calibration_config_path.write_text(
        json.dumps(calibration_config, indent=2) + "\n", encoding="utf-8"
    )

    summary = {
        "model_name": preds_bundle.get("model_name", "microsoft/deberta-v3-base"),
        "calibration": {
            "temperature": temperature,
            "validation_uncalibrated": val_uncal,
            "validation_calibrated": val_cal,
            "test_uncalibrated": test_uncal,
            "test_calibrated": test_cal,
        },
        "thresholds": thresholds,
        "test_operating_points": test_operating,
        "validation_confusion": val_cm,
        "test_confusion": test_cm,
        "test_error_analysis": error_analysis,
        "baseline_test": baseline_test,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    report_md = render_evaluation_report(summary)
    report_path.write_text(report_md, encoding="utf-8")

    return summary


if __name__ == "__main__":
    out = run_evaluation_and_calibration()
    print(
        json.dumps(
            {
                "temperature": out["calibration"]["temperature"],
                "confidence_threshold": out["thresholds"]["confidence_threshold"],
                "review_threshold": out["thresholds"]["review_threshold"],
                "test_macro_f1": out["test_confusion"]["macro_f1"],
                "test_ece_before": out["calibration"]["test_uncalibrated"]["ece"],
                "test_ece_after": out["calibration"]["test_calibrated"]["ece"],
                "test_nll_before": out["calibration"]["test_uncalibrated"]["nll"],
                "test_nll_after": out["calibration"]["test_calibrated"]["nll"],
            },
            indent=2,
        )
    )
