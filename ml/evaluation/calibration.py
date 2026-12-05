"""Probability calibration (temperature scaling), ECE/Brier metrics, and threshold tuning."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from scipy.optimize import minimize_scalar

from ml.datasets.prepare_dataset import VALID_LABELS


def softmax_with_temperature(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Compute temperature-scaled softmax probabilities over logits [N, C]."""
    if temperature <= 0.0:
        raise ValueError("temperature must be positive")
    scaled = np.asarray(logits, dtype=np.float64) / float(temperature)
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def compute_nll(probs: np.ndarray, true_indices: np.ndarray) -> float:
    """Compute mean negative log-likelihood (cross-entropy) in nats."""
    clipped = np.clip(probs, 1e-12, 1.0)
    nll = -np.log(clipped[np.arange(len(true_indices)), true_indices])
    return float(np.mean(nll))


def compute_multiclass_brier(probs: np.ndarray, true_indices: np.ndarray) -> float:
    """Compute multi-class Brier score (mean squared error across probability vector)."""
    one_hot = np.zeros_like(probs, dtype=np.float64)
    one_hot[np.arange(len(true_indices)), true_indices] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def compute_ece(
    probs: np.ndarray,
    true_indices: np.ndarray,
    *,
    num_bins: int = 10,
) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE), MCE, and reliability bins."""
    confidences = np.max(probs, axis=1)
    predictions = np.argmax(probs, axis=1)
    accuracies = (predictions == true_indices).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, num_bins + 1)
    ece = 0.0
    mce = 0.0
    bins_summary: list[dict[str, Any]] = []
    n_total = len(true_indices)

    for b_idx in range(num_bins):
        low = float(bin_edges[b_idx])
        high = float(bin_edges[b_idx + 1])
        if b_idx == num_bins - 1:
            mask = (confidences >= low) & (confidences <= high)
        else:
            mask = (confidences >= low) & (confidences < high)

        count = int(np.sum(mask))
        if count == 0:
            bins_summary.append(
                {
                    "bin": f"[{low:.1f}, {high:.1f}]",
                    "count": 0,
                    "avg_confidence": None,
                    "avg_accuracy": None,
                    "abs_gap": None,
                }
            )
            continue

        avg_conf = float(np.mean(confidences[mask]))
        avg_acc = float(np.mean(accuracies[mask]))
        gap = abs(avg_acc - avg_conf)
        ece += (count / max(n_total, 1)) * gap
        mce = max(mce, gap)
        bins_summary.append(
            {
                "bin": f"[{low:.1f}, {high:.1f}]",
                "count": count,
                "avg_confidence": round(avg_conf, 4),
                "avg_accuracy": round(avg_acc, 4),
                "abs_gap": round(gap, 4),
            }
        )

    return {
        "ece": round(float(ece), 4),
        "mce": round(float(mce), 4),
        "bins": bins_summary,
    }


def evaluate_calibration_metrics(
    logits: np.ndarray,
    true_indices: np.ndarray,
    *,
    temperature: float = 1.0,
    num_bins: int = 10,
) -> dict[str, Any]:
    """Evaluate NLL, Brier score, ECE, MCE, and accuracy at a given temperature."""
    probs = softmax_with_temperature(logits, temperature=temperature)
    preds = np.argmax(probs, axis=1)
    ece_info = compute_ece(probs, true_indices, num_bins=num_bins)
    return {
        "temperature": round(float(temperature), 4),
        "accuracy": round(float(np.mean(preds == true_indices)), 4),
        "nll": round(compute_nll(probs, true_indices), 4),
        "brier_score": round(compute_multiclass_brier(probs, true_indices), 4),
        "ece": ece_info["ece"],
        "mce": ece_info["mce"],
        "bins": ece_info["bins"],
    }


def fit_temperature_scaler(
    val_logits: np.ndarray,
    val_true_indices: np.ndarray,
    *,
    bounds: tuple[float, float] = (1.0, 5.0),
) -> float:
    """Fit scalar temperature T >= 1.0 on validation logits by minimizing NLL.

    Defaults to non-sharpening bounds (T >= 1.0) to avoid inflating confidence
    on unseen domain shifts when validation accuracy is already very high.
    """
    logits_arr = np.asarray(val_logits, dtype=np.float64)
    labels_arr = np.asarray(val_true_indices, dtype=np.int64)

    def _objective(temp: float) -> float:
        probs = softmax_with_temperature(logits_arr, temperature=temp)
        return compute_nll(probs, labels_arr)

    res = minimize_scalar(_objective, bounds=bounds, method="bounded")
    return round(float(res.x), 4)


def evaluate_threshold_operating_points(
    probs: np.ndarray,
    true_indices: np.ndarray,
    *,
    labels: Sequence[str] = VALID_LABELS,
    candidate_confidence_thresholds: Sequence[float] = (0.55, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90),
    safe_label: str = "SAFE",
) -> list[dict[str, Any]]:
    """Measure auto-decision coverage, selective accuracy, and error capture across thresholds."""
    confidences = np.max(probs, axis=1)
    pred_indices = np.argmax(probs, axis=1)
    correct = pred_indices == true_indices
    total = len(true_indices)
    total_errors = int(np.sum(~correct))
    safe_idx = list(labels).index(safe_label) if safe_label in labels else 0

    rows: list[dict[str, Any]] = []
    for conf_thresh in candidate_confidence_thresholds:
        auto_mask = confidences >= conf_thresh
        review_mask = ~auto_mask

        auto_count = int(np.sum(auto_mask))
        review_count = int(np.sum(review_mask))
        auto_acc = float(np.mean(correct[auto_mask])) if auto_count > 0 else 1.0
        auto_errors = int(np.sum(~correct[auto_mask]))
        captured_errors = int(np.sum(~correct[review_mask]))
        error_capture_rate = (captured_errors / total_errors) if total_errors > 0 else 1.0

        # Auto-decided violation -> SAFE false negatives (critical risk).
        auto_safe_fn = int(
            np.sum(auto_mask & (pred_indices == safe_idx) & (true_indices != safe_idx))
        )

        rows.append(
            {
                "confidence_threshold": round(float(conf_thresh), 2),
                "auto_decided_count": auto_count,
                "auto_coverage": round(auto_count / max(total, 1), 4),
                "auto_accuracy": round(auto_acc, 4),
                "auto_errors": auto_errors,
                "auto_safe_false_negatives": auto_safe_fn,
                "review_count": review_count,
                "review_rate": round(review_count / max(total, 1), 4),
                "errors_captured_in_review": captured_errors,
                "error_capture_rate": round(error_capture_rate, 4),
            }
        )
    return rows


def determine_confidence_thresholds(
    val_probs: np.ndarray,
    val_true_indices: np.ndarray,
    *,
    labels: Sequence[str] = VALID_LABELS,
    min_target_auto_accuracy: float = 0.99,
    max_review_rate: float = 0.20,
) -> dict[str, Any]:
    """Select (review_threshold, confidence_threshold) on validation operating curve."""
    operating_points = evaluate_threshold_operating_points(
        val_probs,
        val_true_indices,
        labels=labels,
        candidate_confidence_thresholds=(0.55, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90),
    )

    feasible = [
        pt
        for pt in operating_points
        if pt["auto_accuracy"] >= min_target_auto_accuracy and pt["review_rate"] <= max_review_rate
    ]
    if feasible:
        chosen = sorted(
            feasible,
            key=lambda p: (-p["auto_accuracy"], -p["error_capture_rate"], -p["auto_coverage"]),
        )[0]
    else:
        chosen = next(
            (pt for pt in operating_points if pt["confidence_threshold"] == 0.75),
            operating_points[len(operating_points) // 2],
        )

    confidence_threshold = float(chosen["confidence_threshold"])
    # Lower bound for REVIEW band stays bounded in [0.45, 0.60].
    review_threshold = round(min(0.60, max(0.45, confidence_threshold - 0.40)), 2)

    return {
        "confidence_threshold": confidence_threshold,
        "review_threshold": review_threshold,
        "selection_rationale": (
            f"Selected confidence_threshold={confidence_threshold:.2f} on validation "
            f"(auto_accuracy={chosen['auto_accuracy']:.4f}, coverage={chosen['auto_coverage']:.4f}, "
            f"error_capture_rate={chosen['error_capture_rate']:.4f}); "
            f"predictions in [{review_threshold:.2f}, {confidence_threshold:.2f}) route to REVIEW."
        ),
        "validation_operating_points": operating_points,
    }
