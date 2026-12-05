"""Baseline TF-IDF + Logistic Regression semantic violation classifier for VIGIL.

Usage:
    python ml/training/train_baseline.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.pipeline import FeatureUnion, Pipeline

ML_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = ML_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.datasets.prepare_dataset import VALID_LABELS  # noqa: E402
from ml.training.text_preprocessing import preprocess_for_tfidf  # noqa: E402

DEFAULT_DATASETS_DIR = ML_DIR / "datasets"
DEFAULT_MODEL_PATH = ML_DIR / "models" / "baseline_tfidf_logreg.joblib"
DEFAULT_METRICS_PATH = ML_DIR / "evaluation" / "baseline_metrics.json"
DEFAULT_REPORT_PATH = ML_DIR / "evaluation" / "baseline_evaluation.md"


def load_split(csv_path: Path) -> tuple[list[str], list[str], list[bool], list[str]]:
    """Load target utterance texts, labels, adversarial flags, and sample_ids from CSV."""
    texts: list[str] = []
    labels: list[str] = []
    is_adversarial: list[bool] = []
    sample_ids: list[str] = []

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            texts.append(row["text"])
            labels.append(row["label"])
            is_adversarial.append(row.get("is_adversarial", "False") == "True")
            sample_ids.append(row["sample_id"])
    return texts, labels, is_adversarial, sample_ids


def build_baseline_pipeline(*, c_value: float = 1.0, random_state: int = 42) -> Pipeline:
    """Create a TF-IDF (word + char_wb n-grams) + balanced Logistic Regression pipeline."""
    features = FeatureUnion(
        transformer_list=[
            (
                "word_tfidf",
                TfidfVectorizer(
                    preprocessor=preprocess_for_tfidf,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=2,
                    max_features=15000,
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    preprocessor=preprocess_for_tfidf,
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=3,
                    max_features=20000,
                ),
            ),
        ]
    )
    classifier = LogisticRegression(
        C=c_value,
        max_iter=1500,
        class_weight="balanced",
        random_state=random_state,
    )
    return Pipeline(steps=[("features", features), ("classifier", classifier)])


def evaluate_predictions(
    y_true: list[str],
    y_pred: list[str],
    *,
    labels: tuple[str, ...] = VALID_LABELS,
    is_adversarial: list[bool] | None = None,
    texts: list[str] | None = None,
    sample_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compute macro/weighted metrics, per-class metrics, confusion matrix, and weak classes."""
    acc = float(accuracy_score(y_true, y_pred))
    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), average="macro", zero_division=0
    )
    weighted_p, weighted_r, weighted_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), average="weighted", zero_division=0
    )

    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), average=None, zero_division=0
    )
    per_class: dict[str, dict[str, Any]] = {}
    for idx, label in enumerate(labels):
        per_class[label] = {
            "precision": round(float(p_cls[idx]), 4),
            "recall": round(float(r_cls[idx]), 4),
            "f1": round(float(f1_cls[idx]), 4),
            "support": int(sup_cls[idx]),
        }

    cm = confusion_matrix(y_true, y_pred, labels=list(labels))
    cm_rows = [[int(val) for val in row] for row in cm.tolist()]

    off_diagonal: list[dict[str, Any]] = []
    for i, true_label in enumerate(labels):
        for j, pred_label in enumerate(labels):
            if i != j and cm_rows[i][j] > 0:
                off_diagonal.append(
                    {
                        "true_label": true_label,
                        "predicted_label": pred_label,
                        "count": cm_rows[i][j],
                    }
                )
    off_diagonal.sort(key=lambda item: (-item["count"], item["true_label"], item["predicted_label"]))

    weak_categories = sorted(
        [
            {
                "label": label,
                "f1": stats["f1"],
                "precision": stats["precision"],
                "recall": stats["recall"],
                "support": stats["support"],
            }
            for label, stats in per_class.items()
            if stats["f1"] < round(float(macro_f1), 4) or stats["f1"] < 0.85
        ],
        key=lambda item: (item["f1"], item["recall"]),
    )

    subset_breakdown: dict[str, Any] = {}
    if is_adversarial is not None and len(is_adversarial) == len(y_true):
        for flag_val, subset_name in ((False, "standard"), (True, "adversarial")):
            indices = [idx for idx, flag in enumerate(is_adversarial) if flag is flag_val]
            if not indices:
                continue
            sub_true = [y_true[idx] for idx in indices]
            sub_pred = [y_pred[idx] for idx in indices]
            _, _, sub_f1, _ = precision_recall_fscore_support(
                sub_true, sub_pred, labels=list(labels), average="macro", zero_division=0
            )
            subset_breakdown[subset_name] = {
                "count": len(indices),
                "accuracy": round(float(accuracy_score(sub_true, sub_pred)), 4),
                "macro_f1": round(float(sub_f1), 4),
            }

    misclassified: list[dict[str, Any]] = []
    if texts is not None:
        for idx, (yt, yp) in enumerate(zip(y_true, y_pred)):
            if yt != yp:
                misclassified.append(
                    {
                        "sample_id": sample_ids[idx] if sample_ids else f"idx_{idx}",
                        "true_label": yt,
                        "predicted_label": yp,
                        "is_adversarial": bool(is_adversarial[idx]) if is_adversarial else False,
                        "text": texts[idx],
                    }
                )

    return {
        "total_samples": len(y_true),
        "accuracy": round(acc, 4),
        "macro_precision": round(float(macro_p), 4),
        "macro_recall": round(float(macro_r), 4),
        "macro_f1": round(float(macro_f1), 4),
        "weighted_precision": round(float(weighted_p), 4),
        "weighted_recall": round(float(weighted_r), 4),
        "weighted_f1": round(float(weighted_f1), 4),
        "labels": list(labels),
        "per_class": per_class,
        "confusion_matrix": cm_rows,
        "top_confusions": off_diagonal[:10],
        "weak_categories": weak_categories,
        "subset_breakdown": subset_breakdown,
        "misclassified_examples": misclassified[:15],
    }


def render_baseline_report(metrics_bundle: dict[str, Any]) -> str:
    """Format observed baseline evaluation results and error analysis as Markdown."""
    val = metrics_bundle["validation"]
    test = metrics_bundle["test"]
    labels = test["labels"]

    lines: list[str] = [
        "# VIGIL Baseline ML Evaluation Report (TF-IDF + Logistic Regression)",
        "",
        f"**Selected Hyperparameter:** `C={metrics_bundle['best_c']}` (tuned strictly on `validation.csv` macro-F1)",
        f"**Training Samples:** `{metrics_bundle['train_samples']}` | **Validation Samples:** `{val['total_samples']}` | **Test Samples:** `{test['total_samples']}`",
        "",
        "---",
        "",
        "## 1. Overall Split Performance",
        "",
        "| Split | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
        f"| **Validation** | {val['accuracy']:.4f} | {val['macro_precision']:.4f} | {val['macro_recall']:.4f} | {val['macro_f1']:.4f} | {val['weighted_f1']:.4f} |",
        f"| **Test (Held-Out)** | {test['accuracy']:.4f} | {test['macro_precision']:.4f} | {test['macro_recall']:.4f} | {test['macro_f1']:.4f} | {test['weighted_f1']:.4f} |",
        "",
        "### Standard vs. Adversarial Subset (Test Split)",
        "",
        "| Subset | Count | Accuracy | Macro F1 |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for subset_name, stats in test["subset_breakdown"].items():
        lines.append(
            f"| `{subset_name}` | {stats['count']} | {stats['accuracy']:.4f} | {stats['macro_f1']:.4f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Class-Wise Test Metrics",
            "",
            "| Label | Precision | Recall | F1 | Support |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for label in labels:
        s = test["per_class"][label]
        lines.append(
            f"| `{label}` | {s['precision']:.4f} | {s['recall']:.4f} | {s['f1']:.4f} | {s['support']} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Test Confusion Matrix (Rows = True, Columns = Predicted)",
            "",
            "| True \\ Pred | " + " | ".join(f"`{lbl}`" for lbl in labels) + " |",
            "| :--- | " + " | ".join(["---:"] * len(labels)) + " |",
        ]
    )
    for idx, label in enumerate(labels):
        row_cells = " | ".join(str(v) for v in test["confusion_matrix"][idx])
        lines.append(f"| `{label}` | {row_cells} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Weak Categories & Error Analysis",
            "",
            "Categories scoring below macro-F1 or `< 0.85` F1 on held-out `test.csv`:",
            "",
        ]
    )
    if test["weak_categories"]:
        for item in test["weak_categories"]:
            lines.append(
                f"- **`{item['label']}`** — F1: `{item['f1']:.4f}` (Precision: `{item['precision']:.4f}`, Recall: `{item['recall']:.4f}`, Support: `{item['support']}`)"
            )
    else:
        lines.append("- All categories exceeded `0.85` F1 on this split.")

    lines.extend(["", "### Top Misclassification Pairs (Test Split)", ""])
    if test["top_confusions"]:
        for pair in test["top_confusions"]:
            lines.append(
                f"- `{pair['true_label']}` → `{pair['predicted_label']}` (`{pair['count']}` error(s))"
            )
    else:
        lines.append("- Zero off-diagonal misclassifications.")

    lines.extend(["", "### Sample Test Misclassifications", ""])
    if test["misclassified_examples"]:
        for err in test["misclassified_examples"][:8]:
            lines.append(
                f"- **{err['sample_id']}** (`true={err['true_label']}`, `pred={err['predicted_label']}`, `adversarial={err['is_adversarial']}`): \"{err['text']}\""
            )
    else:
        lines.append("- No test misclassifications observed.")

    lines.append("")
    return "\n".join(lines)


def train_and_evaluate_baseline(
    *,
    datasets_dir: Path = DEFAULT_DATASETS_DIR,
    model_path: Path = DEFAULT_MODEL_PATH,
    metrics_path: Path = DEFAULT_METRICS_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    candidate_c_values: tuple[float, ...] = (0.5, 1.0, 2.0, 5.0),
) -> dict[str, Any]:
    """Train TF-IDF + Logistic Regression baseline, tune C on validation, evaluate test."""
    x_train, y_train, _, _ = load_split(datasets_dir / "train.csv")
    x_val, y_val, adv_val, id_val = load_split(datasets_dir / "validation.csv")
    x_test, y_test, adv_test, id_test = load_split(datasets_dir / "test.csv")

    best_c = candidate_c_values[0]
    best_val_f1 = -1.0
    best_pipeline: Pipeline | None = None
    best_val_preds: list[str] = []
    tuning_history: list[dict[str, float]] = []

    for c_val in candidate_c_values:
        pipeline = build_baseline_pipeline(c_value=c_val)
        pipeline.fit(x_train, y_train)
        val_preds = pipeline.predict(x_val).tolist()
        val_summary = evaluate_predictions(y_val, val_preds, labels=VALID_LABELS)
        tuning_history.append({"C": c_val, "val_macro_f1": val_summary["macro_f1"], "val_accuracy": val_summary["accuracy"]})
        if val_summary["macro_f1"] > best_val_f1:
            best_val_f1 = val_summary["macro_f1"]
            best_c = c_val
            best_pipeline = pipeline
            best_val_preds = val_preds

    assert best_pipeline is not None
    val_metrics = evaluate_predictions(
        y_val,
        best_val_preds,
        labels=VALID_LABELS,
        is_adversarial=adv_val,
        texts=x_val,
        sample_ids=id_val,
    )

    test_preds = best_pipeline.predict(x_test).tolist()
    test_metrics = evaluate_predictions(
        y_test,
        test_preds,
        labels=VALID_LABELS,
        is_adversarial=adv_test,
        texts=x_test,
        sample_ids=id_test,
    )

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "pipeline": best_pipeline,
            "labels": list(best_pipeline.classes_),
            "best_c": best_c,
            "model_name": "tfidf_logreg_baseline",
        },
        model_path,
    )

    metrics_bundle = {
        "model_name": "tfidf_logreg_baseline",
        "best_c": best_c,
        "train_samples": len(x_train),
        "tuning_history": tuning_history,
        "validation": val_metrics,
        "test": test_metrics,
    }

    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics_bundle, indent=2) + "\n", encoding="utf-8")

    report_md = render_baseline_report(metrics_bundle)
    report_path.write_text(report_md, encoding="utf-8")

    return metrics_bundle


def predict_baseline(
    texts: list[str],
    *,
    model_path: Path = DEFAULT_MODEL_PATH,
) -> list[dict[str, Any]]:
    """Run inference with a persisted baseline artifact and return structured probabilities."""
    artifact = joblib.load(model_path)
    pipeline: Pipeline = artifact["pipeline"]
    classes: list[str] = list(pipeline.classes_)
    probs_matrix = pipeline.predict_proba(texts)

    results: list[dict[str, Any]] = []
    for row_probs in probs_matrix:
        prob_map = {label: round(float(prob), 6) for label, prob in zip(classes, row_probs)}
        best_label = max(prob_map, key=lambda lbl: prob_map[lbl])
        results.append(
            {
                "predicted_label": best_label,
                "confidence": prob_map[best_label],
                "probabilities": prob_map,
            }
        )
    return results


if __name__ == "__main__":
    summary = train_and_evaluate_baseline()
    print(
        json.dumps(
            {
                "best_c": summary["best_c"],
                "validation_macro_f1": summary["validation"]["macro_f1"],
                "test_macro_f1": summary["test"]["macro_f1"],
                "test_accuracy": summary["test"]["accuracy"],
                "weak_categories": summary["test"]["weak_categories"],
            },
            indent=2,
        )
    )
