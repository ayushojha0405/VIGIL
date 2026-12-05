"""Confusion matrix, per-class FP/FN metrics, and safety-boundary error analysis."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

from ml.datasets.prepare_dataset import VALID_LABELS


def compute_confusion_matrix_stats(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    *,
    labels: tuple[str, ...] = VALID_LABELS,
    safe_label: str = "SAFE",
) -> dict[str, Any]:
    """Compute N×N confusion matrix, class-wise FP/FN/precision/recall/F1, and binary safety metrics."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length")
    if not y_true:
        raise ValueError("Cannot compute confusion matrix stats on empty inputs")

    label_list = list(labels)
    cm = confusion_matrix(y_true, y_pred, labels=label_list)
    counts = [[int(v) for v in row] for row in cm.tolist()]
    total = len(y_true)

    normalized_rows: list[list[float]] = []
    for row in counts:
        row_sum = sum(row)
        normalized_rows.append([round(val / row_sum, 4) if row_sum > 0 else 0.0 for val in row])

    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(
        y_true, y_pred, labels=label_list, average=None, zero_division=0
    )
    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=label_list, average="macro", zero_division=0
    )
    weighted_p, weighted_r, weighted_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=label_list, average="weighted", zero_division=0
    )

    per_class: dict[str, dict[str, Any]] = {}
    for idx, label in enumerate(label_list):
        tp = counts[idx][idx]
        fn = sum(counts[idx]) - tp
        fp = sum(counts[r][idx] for r in range(len(label_list))) - tp
        tn = total - tp - fn - fp
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
        specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        per_class[label] = {
            "support": int(sup_cls[idx]),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(float(p_cls[idx]), 4),
            "recall": round(float(r_cls[idx]), 4),
            "f1": round(float(f1_cls[idx]), 4),
            "specificity": round(specificity, 4),
            "false_positive_rate": round(fpr, 4),
            "false_negative_rate": round(fnr, 4),
        }

    # Binary safety evaluation: SAFE vs ANY_VIOLATION (critical compliance boundary).
    viol_tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt != safe_label and yp != safe_label)
    viol_fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt != safe_label and yp == safe_label)
    viol_fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == safe_label and yp != safe_label)
    viol_tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == safe_label and yp == safe_label)

    viol_recall = viol_tp / (viol_tp + viol_fn) if (viol_tp + viol_fn) > 0 else 1.0
    viol_precision = viol_tp / (viol_tp + viol_fp) if (viol_tp + viol_fp) > 0 else 1.0
    viol_fnr = viol_fn / (viol_tp + viol_fn) if (viol_tp + viol_fn) > 0 else 0.0
    safe_fpr = viol_fp / (viol_fp + viol_tn) if (viol_fp + viol_tn) > 0 else 0.0

    off_diagonal: list[dict[str, Any]] = []
    for i, t_lbl in enumerate(label_list):
        for j, p_lbl in enumerate(label_list):
            if i != j and counts[i][j] > 0:
                off_diagonal.append(
                    {"true_label": t_lbl, "predicted_label": p_lbl, "count": counts[i][j]}
                )
    off_diagonal.sort(key=lambda item: (-item["count"], item["true_label"], item["predicted_label"]))

    return {
        "total_samples": total,
        "labels": label_list,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(macro_p), 4),
        "macro_recall": round(float(macro_r), 4),
        "macro_f1": round(float(macro_f1), 4),
        "weighted_precision": round(float(weighted_p), 4),
        "weighted_recall": round(float(weighted_r), 4),
        "weighted_f1": round(float(weighted_f1), 4),
        "counts": counts,
        "normalized_by_true": normalized_rows,
        "per_class": per_class,
        "off_diagonal_errors": off_diagonal,
        "binary_safety": {
            "violation_tp": viol_tp,
            "violation_fp": viol_fp,
            "violation_fn": viol_fn,
            "violation_tn": viol_tn,
            "violation_precision": round(viol_precision, 4),
            "violation_recall": round(viol_recall, 4),
            "violation_false_negative_rate": round(viol_fnr, 4),
            "safe_false_positive_rate": round(safe_fpr, 4),
        },
    }


def format_confusion_matrix_markdown(stats: dict[str, Any], *, normalized: bool = False) -> str:
    """Format confusion matrix stats as a GitHub-flavored Markdown table."""
    labels = stats["labels"]
    matrix = stats["normalized_by_true"] if normalized else stats["counts"]
    lines = [
        "| True \\ Pred | " + " | ".join(f"`{lbl}`" for lbl in labels) + " |",
        "| :--- | " + " | ".join(["---:"] * len(labels)) + " |",
    ]
    for idx, label in enumerate(labels):
        if normalized:
            cells = " | ".join(f"{val:.2f}" for val in matrix[idx])
        else:
            cells = " | ".join(str(val) for val in matrix[idx])
        lines.append(f"| `{label}` | {cells} |")
    return "\n".join(lines)
