"""Automated integrity and anti-leakage tests for Phase 10 compliance datasets."""

import csv
import json
from pathlib import Path

from app.schemas import CallIngestRequest
from ml.datasets.prepare_dataset import (
    CSV_COLUMNS,
    VALID_LABELS,
    deduplicate_samples,
    normalize_for_dedup,
)

DATASETS_DIR = Path(__file__).resolve().parent.parent / "ml" / "datasets"


def _load_split(name: str) -> list[dict[str, str]]:
    path = DATASETS_DIR / f"{name}.csv"
    assert path.is_file(), f"Missing dataset split: {path}"
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames or ()) == CSV_COLUMNS
        return list(reader)


def test_dataset_directory_structure_and_docs_exist() -> None:
    """Verify required ml/datasets directories, CSV splits, processed artifacts, and guidelines exist."""
    assert (DATASETS_DIR / "raw").is_dir()
    assert (DATASETS_DIR / "processed").is_dir()
    assert (DATASETS_DIR / "annotation_guidelines.md").is_file()
    assert (DATASETS_DIR / "processed" / "vigil_compliance_corpus.csv").is_file()
    assert (DATASETS_DIR / "processed" / "conversations.jsonl").is_file()
    assert (DATASETS_DIR / "processed" / "dataset_summary.json").is_file()


def test_all_splits_have_valid_labels_and_required_coverage() -> None:
    """Verify every split covers all 6 labels, non-empty text, and adversarial examples."""
    for split_name in ("train", "validation", "test"):
        rows = _load_split(split_name)
        assert len(rows) > 0, f"Split {split_name} is empty"

        labels = {row["label"] for row in rows}
        assert labels == set(VALID_LABELS), f"{split_name} missing labels: {set(VALID_LABELS) - labels}"

        for row in rows:
            assert row["text"].strip(), f"Blank text in {split_name}: {row['sample_id']}"
            assert row["context_text"].strip(), f"Blank context_text in {split_name}: {row['sample_id']}"
            assert row["family_id"].strip(), f"Blank family_id in {split_name}: {row['sample_id']}"

        adv_count = sum(1 for row in rows if row["is_adversarial"] == "True")
        assert adv_count > 0, f"Split {split_name} has no adversarial examples"


def test_zero_family_conversation_or_text_leakage_across_splits() -> None:
    """Verify family_id, conversation_id, and normalized texts never leak across splits."""
    splits = {name: _load_split(name) for name in ("train", "validation", "test")}

    family_sets = {name: {row["family_id"] for row in rows} for name, rows in splits.items()}
    conv_sets = {name: {row["conversation_id"] for row in rows} for name, rows in splits.items()}

    assert family_sets["train"].isdisjoint(family_sets["validation"])
    assert family_sets["train"].isdisjoint(family_sets["test"])
    assert family_sets["validation"].isdisjoint(family_sets["test"])

    assert conv_sets["train"].isdisjoint(conv_sets["validation"])
    assert conv_sets["train"].isdisjoint(conv_sets["test"])
    assert conv_sets["validation"].isdisjoint(conv_sets["test"])

    all_rows = splits["train"] + splits["validation"] + splits["test"]
    normalized_texts = [normalize_for_dedup(row["text"]) for row in all_rows]
    assert len(normalized_texts) == len(set(normalized_texts)), "Duplicate normalized texts detected across splits"


def test_deduplicate_samples_removes_punctuation_and_case_duplicates() -> None:
    """Verify deduplicate_samples collapses case/punctuation/whitespace duplicates."""
    sample_rows = [
        {"sample_id": "1", "text": "Pay today or police will arrest you!"},
        {"sample_id": "2", "text": "  pay   today or police will arrest you "},
        {"sample_id": "3", "text": "Your EMI is due on Friday."},
    ]
    deduped, removed = deduplicate_samples(sample_rows)
    assert removed == 1
    assert [r["sample_id"] for r in deduped] == ["1", "3"]


def test_processed_conversations_conform_to_ingest_schema() -> None:
    """Verify processed conversations.jsonl records validate cleanly against CallIngestRequest."""
    conv_path = DATASETS_DIR / "processed" / "conversations.jsonl"
    lines = [line for line in conv_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) > 100

    for line in lines[:50]:
        payload = json.loads(line)
        req = CallIngestRequest.model_validate(payload)
        assert len(req.utterances) >= 2
        assert len(req.events) >= 2
