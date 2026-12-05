"""Automated unit and integration tests for Phase 12 DeBERTa semantic classifier."""

import json
from pathlib import Path
from typing import Any

import torch
from transformers import AutoConfig, AutoModelForSequenceClassification

from ml.datasets.prepare_dataset import VALID_LABELS
from ml.training.train_deberta import (
    DEFAULT_COMPARISON_REPORT_PATH,
    DEFAULT_DEBERTA_METRICS_PATH,
    DEFAULT_DEBERTA_PREDICTIONS_PATH,
    DEFAULT_OUTPUT_DIR,
    ID2LABEL,
    LABEL2ID,
    ComplianceDialogueDataset,
    TrainingSample,
    compute_balanced_class_weights,
    predict_deberta,
    train_and_evaluate_deberta,
)


class _DummyTokenizer:
    """Minimal HuggingFace-compatible tokenizer stub for fast offline unit tests."""

    def __call__(
        self,
        text: str | list[str],
        text_pair: str | list[str] | None = None,
        *,
        truncation: bool = True,
        max_length: int = 32,
        padding: bool | str = "max_length",
        return_tensors: str = "pt",
    ) -> dict[str, torch.Tensor]:
        del truncation, padding, return_tensors
        texts = [text] if isinstance(text, str) else list(text)
        pairs = (
            [text_pair] if isinstance(text_pair, str) else list(text_pair)
            if text_pair is not None
            else [""] * len(texts)
        )
        seq_len = min(max_length, 16)
        input_ids = torch.zeros((len(texts), seq_len), dtype=torch.long)
        attention_mask = torch.ones((len(texts), seq_len), dtype=torch.long)
        for row_idx, (t, p) in enumerate(zip(texts, pairs)):
            tokens = f"{t} {p}".lower().split()[:seq_len]
            for col_idx, tok in enumerate(tokens):
                input_ids[row_idx, col_idx] = (sum(ord(ch) for ch in tok) % 60) + 1
        return {"input_ids": input_ids, "attention_mask": attention_mask}

    def save_pretrained(self, save_directory: str | Path) -> None:
        Path(save_directory).mkdir(parents=True, exist_ok=True)
        (Path(save_directory) / "dummy_tokenizer.json").write_text("{}", encoding="utf-8")


def test_compute_balanced_class_weights_normalizes_mean() -> None:
    """Verify inverse-frequency weights boost minority classes and average to 1.0."""
    samples = [
        TrainingSample("S1", "a", "", "SAFE", False),
        TrainingSample("S2", "b", "", "SAFE", False),
        TrainingSample("S3", "c", "", "SAFE", False),
        TrainingSample("S4", "d", "", "THREAT", False),
    ]
    weights = compute_balanced_class_weights(samples)
    assert weights.shape == (len(VALID_LABELS),)
    assert abs(float(weights.mean()) - 1.0) < 1e-4
    assert weights[LABEL2ID["THREAT"]] > weights[LABEL2ID["SAFE"]]


def test_compliance_dialogue_dataset_encodes_pair_inputs() -> None:
    """Verify ComplianceDialogueDataset encodes text pairs and numeric labels."""
    tokenizer = _DummyTokenizer()
    samples = [
        TrainingSample("S1", "Pay now or else.", "[customer] Give me time.", "COERCION", True),
    ]
    dataset = ComplianceDialogueDataset(samples, tokenizer, max_length=16, use_context_pair=True)
    item = dataset[0]
    assert set(item.keys()) == {"input_ids", "attention_mask", "labels"}
    assert item["input_ids"].shape == (16,)
    assert int(item["labels"]) == LABEL2ID["COERCION"]


def test_train_and_evaluate_deberta_offline_smoke(tmp_path: Path, monkeypatch: Any) -> None:
    """Verify full DeBERTa training, checkpointing, and comparison report using tiny offline config."""
    tiny_config = AutoConfig.for_model(
        "deberta-v2",
        vocab_size=64,
        hidden_size=32,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=64,
        num_labels=len(VALID_LABELS),
        id2label=ID2LABEL,
        label2id=LABEL2ID,
    )
    tiny_model = AutoModelForSequenceClassification.from_config(tiny_config)
    dummy_tok = _DummyTokenizer()

    # Patch AutoTokenizer inside train_deberta so predict_deberta also runs offline cleanly.
    import ml.training.train_deberta as train_mod

    monkeypatch.setattr(train_mod.AutoTokenizer, "from_pretrained", lambda *a, **kw: dummy_tok)

    out_dir = tmp_path / "deberta_ckpt"
    metrics_file = tmp_path / "deberta_metrics.json"
    preds_file = tmp_path / "deberta_predictions.json"
    comp_file = tmp_path / "deberta_comparison.md"

    summary = train_and_evaluate_deberta(
        model_name_or_path="tiny-deberta-smoke",
        output_dir=out_dir,
        metrics_path=metrics_file,
        predictions_path=preds_file,
        comparison_path=comp_file,
        epochs=1,
        batch_size=32,
        max_length=16,
        pretrained_model=tiny_model,
        pretrained_tokenizer=dummy_tok,
    )
    assert out_dir.is_dir()
    assert (out_dir / "training_metadata.json").is_file()
    assert metrics_file.is_file()
    assert preds_file.is_file()
    assert comp_file.is_file()
    assert len(summary["epoch_history"]) == 1

    preds = predict_deberta(
        ["We will arrest you tonight."],
        contexts=["[customer] Wait please.\n[agent] We will arrest you tonight."],
        model_dir=out_dir,
    )
    assert len(preds) == 1
    assert preds[0]["predicted_label"] in VALID_LABELS
    assert abs(sum(preds[0]["probabilities"].values()) - 1.0) < 1e-4


def test_saved_deberta_artifacts_and_comparison_report() -> None:
    """Verify fine-tuned DeBERTa checkpoint, metrics, predictions, and baseline comparison exist."""
    assert DEFAULT_OUTPUT_DIR.is_dir(), "Missing fine-tuned DeBERTa model directory"
    assert (DEFAULT_OUTPUT_DIR / "training_metadata.json").is_file()
    assert DEFAULT_DEBERTA_METRICS_PATH.is_file()
    assert DEFAULT_DEBERTA_PREDICTIONS_PATH.is_file()
    assert DEFAULT_COMPARISON_REPORT_PATH.is_file()

    metrics = json.loads(DEFAULT_DEBERTA_METRICS_PATH.read_text(encoding="utf-8"))
    assert tuple(metrics["test"]["labels"]) == VALID_LABELS
    assert metrics["test"]["macro_f1"] > 0.75

    preds_bundle = json.loads(DEFAULT_DEBERTA_PREDICTIONS_PATH.read_text(encoding="utf-8"))
    assert len(preds_bundle["validation"]) == 121
    assert len(preds_bundle["test"]) == 113

    report_text = DEFAULT_COMPARISON_REPORT_PATH.read_text(encoding="utf-8")
    assert "TF-IDF + Logistic Regression (Baseline)" in report_text
    assert "DeBERTa-v3 (Fine-Tuned)" in report_text
