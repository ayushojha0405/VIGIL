"""Fine-tuning and evaluation script for DeBERTa-v3-base semantic violation classifier.

Usage:
    python ml/training/train_deberta.py
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoConfig,
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
)

ML_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = ML_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.datasets.prepare_dataset import VALID_LABELS  # noqa: E402
from ml.training.train_baseline import (  # noqa: E402
    DEFAULT_METRICS_PATH as BASELINE_METRICS_PATH,
    evaluate_predictions,
)

DEFAULT_MODEL_NAME = "microsoft/deberta-v3-base"
DEFAULT_DATASETS_DIR = ML_DIR / "datasets"
DEFAULT_OUTPUT_DIR = ML_DIR / "models" / "deberta_v3_compliance"
DEFAULT_DEBERTA_METRICS_PATH = ML_DIR / "evaluation" / "deberta_metrics.json"
DEFAULT_DEBERTA_PREDICTIONS_PATH = ML_DIR / "evaluation" / "deberta_predictions.json"
DEFAULT_COMPARISON_REPORT_PATH = ML_DIR / "evaluation" / "deberta_comparison.md"

LABEL2ID: dict[str, int] = {label: idx for idx, label in enumerate(VALID_LABELS)}
ID2LABEL: dict[int, str] = {idx: label for idx, label in enumerate(VALID_LABELS)}


@dataclass(frozen=True)
class TrainingSample:
    """Single contextualized classification record loaded from CSV split."""

    sample_id: str
    text: str
    context_text: str
    label: str
    is_adversarial: bool


def set_seed(seed: int) -> None:
    """Fix random seeds across Python, NumPy, and PyTorch."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_contextual_split(csv_path: Path) -> list[TrainingSample]:
    """Load utterance text, dialogue context, label, and adversarial flags from split CSV."""
    records: list[TrainingSample] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            records.append(
                TrainingSample(
                    sample_id=row["sample_id"],
                    text=row["text"],
                    context_text=row.get("context_text", ""),
                    label=row["label"],
                    is_adversarial=row.get("is_adversarial", "False") == "True",
                )
            )
    return records


class ComplianceDialogueDataset(Dataset[dict[str, torch.Tensor]]):
    """PyTorch dataset encoding target utterance paired with surrounding conversation context."""

    def __init__(
        self,
        samples: list[TrainingSample],
        tokenizer: Any,
        *,
        max_length: int = 256,
        use_context_pair: bool = True,
    ) -> None:
        self.samples = samples
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.use_context_pair = use_context_pair

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> dict[str, torch.Tensor]:
        sample = self.samples[idx]
        if self.use_context_pair and sample.context_text.strip():
            encoded = self.tokenizer(
                sample.text,
                sample.context_text,
                truncation=True,
                max_length=self.max_length,
                padding="max_length",
                return_tensors="pt",
            )
        else:
            encoded = self.tokenizer(
                sample.text,
                truncation=True,
                max_length=self.max_length,
                padding="max_length",
                return_tensors="pt",
            )

        item = {key: val.squeeze(0) for key, val in encoded.items()}
        item["labels"] = torch.tensor(LABEL2ID[sample.label], dtype=torch.long)
        return item


def compute_balanced_class_weights(samples: list[TrainingSample]) -> torch.Tensor:
    """Compute smoothed inverse-frequency class weights from training samples."""
    counts = np.zeros(len(VALID_LABELS), dtype=np.float64)
    for sample in samples:
        counts[LABEL2ID[sample.label]] += 1.0
    counts = np.maximum(counts, 1.0)
    total = float(counts.sum())
    weights = total / (len(VALID_LABELS) * counts)
    # Normalize mean weight to 1.0 to keep loss scale stable.
    weights = weights / weights.mean()
    return torch.tensor(weights, dtype=torch.float32)


def run_inference_logits(
    model: nn.Module,
    dataloader: DataLoader[dict[str, torch.Tensor]],
    device: torch.device,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Run forward pass and return (logits, labels, avg_loss)."""
    model.eval()
    all_logits: list[np.ndarray] = []
    all_labels: list[np.ndarray] = []
    loss_fn = nn.CrossEntropyLoss()
    total_loss = 0.0
    total_count = 0

    with torch.no_grad():
        for batch in dataloader:
            labels = batch["labels"].to(device)
            inputs = {k: v.to(device) for k, v in batch.items() if k != "labels"}
            outputs = model(**inputs)
            logits = outputs.logits
            loss = loss_fn(logits, labels)
            batch_size = labels.size(0)
            total_loss += float(loss.item()) * batch_size
            total_count += batch_size
            all_logits.append(logits.detach().cpu().float().numpy())
            all_labels.append(labels.detach().cpu().numpy())

    logits_arr = np.concatenate(all_logits, axis=0)
    labels_arr = np.concatenate(all_labels, axis=0)
    avg_loss = total_loss / max(total_count, 1)
    return logits_arr, labels_arr, avg_loss


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def _evaluate_split(
    model: nn.Module,
    samples: list[TrainingSample],
    tokenizer: Any,
    device: torch.device,
    *,
    batch_size: int = 16,
    max_length: int = 256,
    use_context_pair: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    dataset = ComplianceDialogueDataset(
        samples,
        tokenizer,
        max_length=max_length,
        use_context_pair=use_context_pair,
    )
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False)
    logits, label_ids, avg_loss = run_inference_logits(model, loader, device)
    probs = _softmax(logits)

    y_true = [ID2LABEL[int(i)] for i in label_ids]
    pred_ids = np.argmax(probs, axis=1)
    y_pred = [ID2LABEL[int(i)] for i in pred_ids]

    metrics = evaluate_predictions(
        y_true,
        y_pred,
        labels=VALID_LABELS,
        is_adversarial=[s.is_adversarial for s in samples],
        texts=[s.text for s in samples],
        sample_ids=[s.sample_id for s in samples],
    )
    metrics["avg_loss"] = round(avg_loss, 4)

    detailed_predictions: list[dict[str, Any]] = []
    for idx, sample in enumerate(samples):
        row_probs = {
            VALID_LABELS[c_idx]: round(float(probs[idx, c_idx]), 6)
            for c_idx in range(len(VALID_LABELS))
        }
        detailed_predictions.append(
            {
                "sample_id": sample.sample_id,
                "true_label": sample.label,
                "predicted_label": y_pred[idx],
                "confidence": round(float(probs[idx, int(pred_ids[idx])]), 6),
                "is_adversarial": sample.is_adversarial,
                "logits": [round(float(x), 6) for x in logits[idx].tolist()],
                "probabilities": row_probs,
            }
        )

    return metrics, detailed_predictions


def render_comparison_report(
    deberta_bundle: dict[str, Any],
    baseline_bundle: dict[str, Any] | None,
) -> str:
    """Generate a Markdown report comparing DeBERTa-v3-base against the TF-IDF baseline."""
    d_val = deberta_bundle["validation"]
    d_test = deberta_bundle["test"]

    lines: list[str] = [
        "# VIGIL Semantic Classifier Evaluation: DeBERTa-v3 vs. TF-IDF Baseline",
        "",
        f"**Model:** `{deberta_bundle['model_name']}` (best epoch `{deberta_bundle['best_epoch']}/{deberta_bundle['epochs']}`, device `{deberta_bundle['device']}`)",
        f"**Training Samples:** `{deberta_bundle['train_samples']}` | **Validation Samples:** `{d_val['total_samples']}` | **Test Samples:** `{d_test['total_samples']}`",
        "",
        "---",
        "",
        "## 1. Held-Out Test Comparison",
        "",
    ]

    if baseline_bundle is not None:
        b_test = baseline_bundle["test"]
        acc_delta = d_test["accuracy"] - b_test["accuracy"]
        f1_delta = d_test["macro_f1"] - b_test["macro_f1"]
        lines.extend(
            [
                "| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |",
                "| :--- | ---: | ---: | ---: | ---: | ---: |",
                f"| **TF-IDF + Logistic Regression (Baseline)** | {b_test['accuracy']:.4f} | {b_test['macro_precision']:.4f} | {b_test['macro_recall']:.4f} | {b_test['macro_f1']:.4f} | {b_test['weighted_f1']:.4f} |",
                f"| **DeBERTa-v3 (Fine-Tuned)** | {d_test['accuracy']:.4f} | {d_test['macro_precision']:.4f} | {d_test['macro_recall']:.4f} | {d_test['macro_f1']:.4f} | {d_test['weighted_f1']:.4f} |",
                f"| **Delta (DeBERTa − Baseline)** | {acc_delta:+.4f} | {d_test['macro_precision'] - b_test['macro_precision']:+.4f} | {d_test['macro_recall'] - b_test['macro_recall']:+.4f} | {f1_delta:+.4f} | {d_test['weighted_f1'] - b_test['weighted_f1']:+.4f} |",
                "",
                "### Class-Wise Test F1 Comparison",
                "",
                "| Label | Baseline F1 | DeBERTa F1 | F1 Delta | Support |",
                "| :--- | ---: | ---: | ---: | ---: |",
            ]
        )
        for label in VALID_LABELS:
            bf1 = b_test["per_class"][label]["f1"]
            df1 = d_test["per_class"][label]["f1"]
            sup = d_test["per_class"][label]["support"]
            lines.append(f"| `{label}` | {bf1:.4f} | {df1:.4f} | {df1 - bf1:+.4f} | {sup} |")

        lines.extend(["", "### Standard vs. Adversarial Subset (Test Split)", ""])
        lines.append("| Subset | Baseline Acc / F1 | DeBERTa Acc / F1 |")
        lines.append("| :--- | ---: | ---: |")
        for sub in ("standard", "adversarial"):
            b_sub = b_test["subset_breakdown"].get(sub, {})
            d_sub = d_test["subset_breakdown"].get(sub, {})
            if b_sub and d_sub:
                lines.append(
                    f"| `{sub}` ({d_sub['count']}) | {b_sub['accuracy']:.4f} / {b_sub['macro_f1']:.4f} | {d_sub['accuracy']:.4f} / {d_sub['macro_f1']:.4f} |"
                )
    else:
        lines.extend(
            [
                "| Split | Accuracy | Macro Precision | Macro Recall | Macro F1 |",
                "| :--- | ---: | ---: | ---: | ---: |",
                f"| **Validation** | {d_val['accuracy']:.4f} | {d_val['macro_precision']:.4f} | {d_val['macro_recall']:.4f} | {d_val['macro_f1']:.4f} |",
                f"| **Test** | {d_test['accuracy']:.4f} | {d_test['macro_precision']:.4f} | {d_test['macro_recall']:.4f} | {d_test['macro_f1']:.4f} |",
            ]
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. DeBERTa Test Confusion Matrix (Rows = True, Columns = Predicted)",
            "",
            "| True \\ Pred | " + " | ".join(f"`{lbl}`" for lbl in VALID_LABELS) + " |",
            "| :--- | " + " | ".join(["---:"] * len(VALID_LABELS)) + " |",
        ]
    )
    for idx, label in enumerate(VALID_LABELS):
        row_cells = " | ".join(str(v) for v in d_test["confusion_matrix"][idx])
        lines.append(f"| `{label}` | {row_cells} |")

    lines.extend(["", "## 3. Epoch-by-Epoch Validation History", ""])
    lines.append("| Epoch | Train Loss | Val Loss | Val Accuracy | Val Macro F1 |")
    lines.append("| ---: | ---: | ---: | ---: | ---: |")
    for ep in deberta_bundle["epoch_history"]:
        lines.append(
            f"| {ep['epoch']} | {ep['train_loss']:.4f} | {ep['val_loss']:.4f} | {ep['val_accuracy']:.4f} | {ep['val_macro_f1']:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def train_and_evaluate_deberta(
    *,
    model_name_or_path: str = DEFAULT_MODEL_NAME,
    datasets_dir: Path = DEFAULT_DATASETS_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    metrics_path: Path = DEFAULT_DEBERTA_METRICS_PATH,
    predictions_path: Path = DEFAULT_DEBERTA_PREDICTIONS_PATH,
    comparison_path: Path = DEFAULT_COMPARISON_REPORT_PATH,
    baseline_metrics_path: Path = BASELINE_METRICS_PATH,
    epochs: int = 6,
    batch_size: int = 8,
    grad_accum_steps: int = 2,
    learning_rate: float = 2e-5,
    max_length: int = 192,
    weight_decay: float = 0.01,
    seed: int = 42,
    use_context_pair: bool = True,
    use_amp: bool = False,
    pretrained_model: nn.Module | None = None,
    pretrained_tokenizer: Any = None,
) -> dict[str, Any]:
    """Fine-tune DeBERTa on train.csv, checkpoint best validation F1, and evaluate test.csv."""
    set_seed(seed)
    started = time.perf_counter()

    train_samples = load_contextual_split(datasets_dir / "train.csv")
    val_samples = load_contextual_split(datasets_dir / "validation.csv")
    test_samples = load_contextual_split(datasets_dir / "test.csv")

    if pretrained_tokenizer is not None:
        tokenizer = pretrained_tokenizer
    else:
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_name_or_path)
        except Exception:
            tokenizer = AutoTokenizer.from_pretrained(model_name_or_path, use_fast=False)

    if pretrained_model is not None:
        model = pretrained_model
    else:
        config = AutoConfig.from_pretrained(
            model_name_or_path,
            num_labels=len(VALID_LABELS),
            id2label=ID2LABEL,
            label2id=LABEL2ID,
        )
        model = AutoModelForSequenceClassification.from_pretrained(
            model_name_or_path,
            config=config,
            use_kernels=False,
        )
    if hasattr(model, "set_use_kernels"):
        model.set_use_kernels(False)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    # Keep DeBERTa-v3 weights in FP32 to prevent disentangled attention overflow.
    model.float().to(device)

    train_dataset = ComplianceDialogueDataset(
        train_samples,
        tokenizer,
        max_length=max_length,
        use_context_pair=use_context_pair,
    )
    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)

    class_weights = compute_balanced_class_weights(train_samples).to(device)
    loss_fn = nn.CrossEntropyLoss(weight=class_weights)

    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    updates_per_epoch = max(math.ceil(len(train_loader) / max(grad_accum_steps, 1)), 1)
    total_steps = max(updates_per_epoch * epochs, 1)
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=max(1, int(total_steps * 0.1)),
        num_training_steps=total_steps,
    )

    use_bf16 = use_amp and device.type == "cuda" and torch.cuda.is_bf16_supported()
    output_dir.mkdir(parents=True, exist_ok=True)

    best_val_f1 = -1.0
    best_epoch = 1
    epoch_history: list[dict[str, Any]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        seen = 0
        optimizer.zero_grad(set_to_none=True)

        for step_idx, batch in enumerate(train_loader, start=1):
            labels = batch["labels"].to(device)
            inputs = {k: v.to(device) for k, v in batch.items() if k != "labels"}

            if use_bf16:
                with torch.amp.autocast("cuda", dtype=torch.bfloat16):
                    outputs = model(**inputs)
                    raw_loss = loss_fn(outputs.logits.float(), labels)
            else:
                outputs = model(**inputs)
                raw_loss = loss_fn(outputs.logits, labels)

            raw_loss_val = float(raw_loss.item())
            if not math.isfinite(raw_loss_val):
                raise RuntimeError(f"Non-finite training loss encountered at epoch {epoch}, step {step_idx}.")

            scaled_loss = raw_loss / max(grad_accum_steps, 1)
            scaled_loss.backward()

            if step_idx % grad_accum_steps == 0 or step_idx == len(train_loader):
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)

            batch_count = labels.size(0)
            running_loss += raw_loss_val * batch_count
            seen += batch_count

        train_loss = running_loss / max(seen, 1)
        val_metrics, _ = _evaluate_split(
            model,
            val_samples,
            tokenizer,
            device,
            batch_size=batch_size,
            max_length=max_length,
            use_context_pair=use_context_pair,
        )
        epoch_history.append(
            {
                "epoch": epoch,
                "train_loss": round(train_loss, 4),
                "val_loss": val_metrics["avg_loss"],
                "val_accuracy": val_metrics["accuracy"],
                "val_macro_f1": val_metrics["macro_f1"],
            }
        )
        print(
            f"[Epoch {epoch}/{epochs}] train_loss={train_loss:.4f} "
            f"val_loss={val_metrics['avg_loss']:.4f} "
            f"val_acc={val_metrics['accuracy']:.4f} "
            f"val_macro_f1={val_metrics['macro_f1']:.4f}",
            flush=True,
        )

        if val_metrics["macro_f1"] > best_val_f1:
            best_val_f1 = val_metrics["macro_f1"]
            best_epoch = epoch
            model.save_pretrained(output_dir)
            tokenizer.save_pretrained(output_dir)
            (output_dir / "training_metadata.json").write_text(
                json.dumps(
                    {
                        "base_model": model_name_or_path,
                        "best_epoch": best_epoch,
                        "epochs": epochs,
                        "max_length": max_length,
                        "use_context_pair": use_context_pair,
                        "labels": list(VALID_LABELS),
                        "label2id": LABEL2ID,
                        "id2label": {str(k): v for k, v in ID2LABEL.items()},
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

    # Reload best checkpoint cleanly for final validation and held-out test scoring.
    best_model = AutoModelForSequenceClassification.from_pretrained(
        output_dir,
        local_files_only=True,
        use_kernels=False,
    )
    if hasattr(best_model, "set_use_kernels"):
        best_model.set_use_kernels(False)
    best_model = best_model.to(device)
    final_val_metrics, val_predictions = _evaluate_split(
        best_model,
        val_samples,
        tokenizer,
        device,
        batch_size=batch_size,
        max_length=max_length,
        use_context_pair=use_context_pair,
    )
    final_test_metrics, test_predictions = _evaluate_split(
        best_model,
        test_samples,
        tokenizer,
        device,
        batch_size=batch_size,
        max_length=max_length,
        use_context_pair=use_context_pair,
    )

    elapsed_sec = round(time.perf_counter() - started, 2)
    metrics_bundle: dict[str, Any] = {
        "model_name": model_name_or_path,
        "checkpoint_dir": str(output_dir.relative_to(PROJECT_ROOT))
        if output_dir.is_relative_to(PROJECT_ROOT)
        else str(output_dir),
        "device": str(device),
        "seed": seed,
        "epochs": epochs,
        "best_epoch": best_epoch,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "max_length": max_length,
        "use_context_pair": use_context_pair,
        "training_duration_seconds": elapsed_sec,
        "train_samples": len(train_samples),
        "epoch_history": epoch_history,
        "validation": final_val_metrics,
        "test": final_test_metrics,
    }

    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics_bundle, indent=2) + "\n", encoding="utf-8")

    predictions_path.write_text(
        json.dumps(
            {
                "model_name": model_name_or_path,
                "labels": list(VALID_LABELS),
                "validation": val_predictions,
                "test": test_predictions,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    baseline_bundle = (
        json.loads(baseline_metrics_path.read_text(encoding="utf-8"))
        if baseline_metrics_path.is_file()
        else None
    )
    comparison_md = render_comparison_report(metrics_bundle, baseline_bundle)
    comparison_path.write_text(comparison_md, encoding="utf-8")

    return metrics_bundle


def predict_deberta(
    texts: list[str],
    *,
    contexts: list[str] | None = None,
    model_dir: Path = DEFAULT_OUTPUT_DIR,
    batch_size: int = 16,
) -> list[dict[str, Any]]:
    """Run batch inference using a saved DeBERTa compliance checkpoint."""
    if not texts:
        return []
    meta_path = model_dir / "training_metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    max_length = int(meta.get("max_length", 256))
    use_context_pair = bool(meta.get("use_context_pair", True))

    try:
        tokenizer = AutoTokenizer.from_pretrained(model_dir)
    except Exception:
        tokenizer = AutoTokenizer.from_pretrained(model_dir, use_fast=False)

    model = AutoModelForSequenceClassification.from_pretrained(
        model_dir,
        local_files_only=True,
        use_kernels=False,
    )
    if hasattr(model, "set_use_kernels"):
        model.set_use_kernels(False)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.float().to(device)
    model.eval()

    results: list[dict[str, Any]] = []
    with torch.no_grad():
        for start in range(0, len(texts), batch_size):
            batch_texts = texts[start : start + batch_size]
            if use_context_pair and contexts is not None:
                batch_ctx = contexts[start : start + batch_size]
                encoded = tokenizer(
                    batch_texts,
                    batch_ctx,
                    truncation=True,
                    max_length=max_length,
                    padding=True,
                    return_tensors="pt",
                )
            else:
                encoded = tokenizer(
                    batch_texts,
                    truncation=True,
                    max_length=max_length,
                    padding=True,
                    return_tensors="pt",
                )
            inputs = {k: v.to(device) for k, v in encoded.items()}
            logits = model(**inputs).logits.detach().cpu().float().numpy()
            probs = _softmax(logits)
            for row in probs:
                prob_map = {
                    VALID_LABELS[idx]: round(float(row[idx]), 6)
                    for idx in range(len(VALID_LABELS))
                }
                best_label = max(prob_map, key=lambda lbl: prob_map[lbl])
                results.append(
                    {
                        "predicted_label": best_label,
                        "confidence": prob_map[best_label],
                        "probabilities": prob_map,
                    }
                )
    return results


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fine-tune DeBERTa-v3 for VIGIL compliance auditing")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--grad-accum", type=int, default=2)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--max-length", type=int, default=192)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    summary = train_and_evaluate_deberta(
        model_name_or_path=args.model_name,
        epochs=args.epochs,
        batch_size=args.batch_size,
        grad_accum_steps=args.grad_accum,
        learning_rate=args.lr,
        max_length=args.max_length,
        seed=args.seed,
    )
    print(
        json.dumps(
            {
                "model_name": summary["model_name"],
                "device": summary["device"],
                "best_epoch": summary["best_epoch"],
                "validation_macro_f1": summary["validation"]["macro_f1"],
                "test_macro_f1": summary["test"]["macro_f1"],
                "test_accuracy": summary["test"]["accuracy"],
                "duration_sec": summary["training_duration_seconds"],
            },
            indent=2,
        )
    )
