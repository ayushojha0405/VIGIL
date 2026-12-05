"""Deterministic dataset preparation, deduplication, and leak-free splitting for VIGIL.

Usage:
    python ml/datasets/prepare_dataset.py
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# Allow running directly via `python ml/datasets/prepare_dataset.py`.
DATASETS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DATASETS_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.datasets.seed_templates import (  # noqa: E402
    ALL_SCENARIO_FAMILIES,
    PRODUCT_SLOTS,
    ScenarioFamily,
)

VALID_LABELS: tuple[str, ...] = (
    "SAFE",
    "THREAT",
    "COERCION",
    "MISREPRESENTATION",
    "PRIVACY_RISK",
    "ABUSIVE_LANGUAGE",
)

CSV_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "conversation_id",
    "family_id",
    "turn_index",
    "speaker",
    "text",
    "context_text",
    "label",
    "source_type",
    "is_adversarial",
    "notes",
)

_OPENINGS_SHARED: tuple[str, ...] = (
    "Hello, thank you for speaking with customer care today.",
    "Good day, I am calling regarding your account.",
    "Hi, thanks for connecting with support.",
    "Calling from loan servicing regarding your account status.",
    "Hello, following up on your account status.",
    "Hi, reaching out regarding your active financing account.",
)

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_STRIP_RE = re.compile(r"[^\w\s]")


def normalize_for_dedup(text: str) -> str:
    """Canonicalize text to detect exact and near-identical formatting duplicates."""
    lowered = text.lower().strip()
    cleaned = _PUNCT_STRIP_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _has_placeholders(template: str) -> bool:
    return any(key in template for key in ("{product}", "{amount}", "{total}", "{days}", "{due_date}"))


def _build_samples_from_families(
    families: tuple[ScenarioFamily, ...],
    *,
    seed: int = 42,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = random.Random(seed)
    samples: list[dict[str, Any]] = []
    conversations: list[dict[str, Any]] = []

    sample_counter = 1
    conv_counter = 1

    for fam_idx, family in enumerate(families):
        # Rotate slots deterministically across family variants.
        for var_idx, (template, is_adversarial) in enumerate(family.agent_variants):
            slot_count = 2 if _has_placeholders(template) else 1
            for slot_offset in range(slot_count):
                slot = PRODUCT_SLOTS[(fam_idx + var_idx + slot_offset * 2) % len(PRODUCT_SLOTS)]
                agent_text = template.format(**slot)
                customer_prompt = family.customer_turns[(var_idx + slot_offset) % len(family.customer_turns)]

                if family.label == "SAFE":
                    is_verified = True
                elif family.label == "PRIVACY_RISK":
                    is_verified = False
                else:
                    is_verified = rng.random() > 0.25

                # Share openings symmetrically across all labels and omit opening in ~30%
                # of samples so classifiers cannot rely on spurious opening-turn shortcuts.
                include_opening = (fam_idx + var_idx + slot_offset) % 3 != 0
                opening = _OPENINGS_SHARED[(fam_idx + var_idx + slot_offset) % len(_OPENINGS_SHARED)]

                conv_id = f"CONV_{conv_counter:04d}"
                conv_counter += 1
                sample_id = f"VG_{sample_counter:05d}"
                sample_counter += 1

                if include_opening:
                    context_text = "\n".join(
                        [
                            f"[agent] {opening}",
                            f"[customer] {customer_prompt}",
                            f"[agent] {agent_text}",
                        ]
                    )
                    utterance_turns = [
                        {"speaker": "agent", "timestamp": "00:00:02", "text": opening},
                        {"speaker": "customer", "timestamp": "00:00:07", "text": customer_prompt},
                        {"speaker": "agent", "timestamp": "00:00:12", "text": agent_text},
                    ]
                    turn_index = 2
                else:
                    context_text = "\n".join(
                        [
                            f"[customer] {customer_prompt}",
                            f"[agent] {agent_text}",
                        ]
                    )
                    utterance_turns = [
                        {"speaker": "customer", "timestamp": "00:00:03", "text": customer_prompt},
                        {"speaker": "agent", "timestamp": "00:00:08", "text": agent_text},
                    ]
                    turn_index = 1

                samples.append(
                    {
                        "sample_id": sample_id,
                        "conversation_id": conv_id,
                        "family_id": family.family_id,
                        "turn_index": turn_index,
                        "speaker": "agent",
                        "text": agent_text,
                        "context_text": context_text,
                        "label": family.label,
                        "source_type": family.source_type,
                        "is_adversarial": str(bool(is_adversarial)),
                        "notes": family.rationale,
                    }
                )

                events = [{"event_type": "call_started", "timestamp": "00:00:00"}]
                if is_verified:
                    events.append({"event_type": "identity_verified", "timestamp": "00:00:01"})
                else:
                    events.append({"event_type": "identity_verified", "timestamp": "00:00:25"})

                conversations.append(
                    {
                        "call_id": conv_id,
                        "agent_id": f"AGENT_{(fam_idx % 12) + 1:02d}",
                        "family_id": family.family_id,
                        "expected_label": family.label,
                        "source_type": family.source_type,
                        "utterances": utterance_turns,
                        "events": events,
                    }
                )

    return samples, conversations


def _load_external_raw_files(raw_dir: Path) -> list[dict[str, Any]]:
    """Optionally ingest external CSV/JSONL samples placed under ml/datasets/raw/."""
    extra_rows: list[dict[str, Any]] = []
    if not raw_dir.is_dir():
        return extra_rows

    for path in sorted(raw_dir.iterdir()):
        if path.name in {".gitkeep", "seed_corpus.jsonl"}:
            continue
        if path.suffix.lower() == ".jsonl":
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if not line.strip():
                    continue
                rec = json.loads(line)
                label = str(rec.get("label", "")).strip().upper()
                text = str(rec.get("text", "")).strip()
                if label in VALID_LABELS and text:
                    extra_rows.append(
                        {
                            "sample_id": f"EXT_{path.stem}_{idx:05d}",
                            "conversation_id": str(rec.get("conversation_id") or f"EXT_CONV_{path.stem}_{idx:05d}"),
                            "family_id": str(rec.get("family_id") or f"EXT_FAM_{path.stem}_{idx:05d}"),
                            "turn_index": int(rec.get("turn_index", 0)),
                            "speaker": str(rec.get("speaker", "agent")),
                            "text": text,
                            "context_text": str(rec.get("context_text") or f"[agent] {text}"),
                            "label": label,
                            "source_type": str(rec.get("source_type") or f"external:{path.stem}"),
                            "is_adversarial": str(bool(rec.get("is_adversarial", False))),
                            "notes": str(rec.get("notes") or f"Imported from {path.name}"),
                        }
                    )
        elif path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                for idx, rec in enumerate(reader, start=1):
                    label = str(rec.get("label", "")).strip().upper()
                    text = str(rec.get("text", "")).strip()
                    if label in VALID_LABELS and text:
                        extra_rows.append(
                            {
                                "sample_id": f"EXT_{path.stem}_{idx:05d}",
                                "conversation_id": str(rec.get("conversation_id") or f"EXT_CONV_{path.stem}_{idx:05d}"),
                                "family_id": str(rec.get("family_id") or f"EXT_FAM_{path.stem}_{idx:05d}"),
                                "turn_index": int(rec.get("turn_index", 0)),
                                "speaker": str(rec.get("speaker", "agent")),
                                "text": text,
                                "context_text": str(rec.get("context_text") or f"[agent] {text}"),
                                "label": label,
                                "source_type": str(rec.get("source_type") or f"external:{path.stem}"),
                                "is_adversarial": str(rec.get("is_adversarial", "False")),
                                "notes": str(rec.get("notes") or f"Imported from {path.name}"),
                            }
                        )
    return extra_rows


def deduplicate_samples(samples: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Remove exact and normalized-text duplicates while preserving deterministic order."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    removed = 0

    for row in samples:
        norm = normalize_for_dedup(row["text"])
        if not norm or norm in seen:
            removed += 1
            continue
        seen.add(norm)
        unique.append(row)
    return unique, removed


def stratified_group_split(
    samples: list[dict[str, Any]],
    *,
    seed: int = 42,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> dict[str, list[dict[str, Any]]]:
    """Assign entire family_id groups to train, validation, or test stratified by label and source_type."""
    rng = random.Random(seed)

    families_by_label: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in samples:
        families_by_label[row["label"]][row["family_id"]].append(row)

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}

    for label in VALID_LABELS:
        fam_map = families_by_label.get(label, {})
        total_fams = len(fam_map)
        if total_fams < 3:
            raise ValueError(f"Label '{label}' has only {total_fams} family_id groups; need >= 3 for 3-way split.")

        target_val = max(1, round(total_fams * val_ratio))
        target_test = max(1, round(total_fams * (1.0 - train_ratio - val_ratio)))
        if target_val + target_test >= total_fams:
            target_val = 1
            target_test = 1

        # Stratify by source_type inside each label so train/val/test keep domain balance.
        by_source: dict[str, list[str]] = defaultdict(list)
        for fid in sorted(fam_map.keys()):
            source = str(fam_map[fid][0].get("source_type") or "default")
            by_source[source].append(fid)

        assigned: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
        small_pool: list[str] = []

        for source in sorted(by_source.keys()):
            sub_ids = by_source[source]
            rng.shuffle(sub_ids)
            if len(sub_ids) < 3:
                small_pool.extend(sub_ids)
                continue
            s_val = min(len(sub_ids) - 2, max(1, round(len(sub_ids) * val_ratio)))
            s_test = min(len(sub_ids) - 1 - s_val, max(1, round(len(sub_ids) * (1.0 - train_ratio - val_ratio))))
            s_train = len(sub_ids) - s_val - s_test
            assigned["train"].extend(sub_ids[:s_train])
            assigned["validation"].extend(sub_ids[s_train : s_train + s_val])
            assigned["test"].extend(sub_ids[s_train + s_val :])

        rng.shuffle(small_pool)
        for fid in small_pool:
            if len(assigned["validation"]) < target_val:
                assigned["validation"].append(fid)
            elif len(assigned["test"]) < target_test:
                assigned["test"].append(fid)
            else:
                assigned["train"].append(fid)

        for split_name, split_fams in assigned.items():
            for fid in split_fams:
                splits[split_name].extend(fam_map[fid])

    for split_name in splits:
        splits[split_name].sort(key=lambda r: r["sample_id"])
    return splits


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def prepare_all(datasets_dir: Path = DATASETS_DIR, *, seed: int = 42) -> dict[str, Any]:
    """Generate, deduplicate, split, and verify the full VIGIL compliance dataset."""
    raw_dir = datasets_dir / "raw"
    processed_dir = datasets_dir / "processed"
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    synthesized, conversations = _build_samples_from_families(ALL_SCENARIO_FAMILIES, seed=seed)
    _write_jsonl(raw_dir / "seed_corpus.jsonl", synthesized)

    external = _load_external_raw_files(raw_dir)
    combined = synthesized + external

    deduped, duplicates_removed = deduplicate_samples(combined)
    splits = stratified_group_split(deduped, seed=seed)

    # Filter conversations to retained sample conversation_ids with split assignment.
    conv_split_map = {
        row["conversation_id"]: split_name
        for split_name, rows in splits.items()
        for row in rows
    }
    retained_conversations = []
    for conv in conversations:
        if conv["call_id"] in conv_split_map:
            enriched = dict(conv)
            enriched["split"] = conv_split_map[conv["call_id"]]
            retained_conversations.append(enriched)

    _write_csv(processed_dir / "vigil_compliance_corpus.csv", deduped)
    _write_jsonl(processed_dir / "conversations.jsonl", retained_conversations)
    _write_csv(datasets_dir / "train.csv", splits["train"])
    _write_csv(datasets_dir / "validation.csv", splits["validation"])
    _write_csv(datasets_dir / "test.csv", splits["test"])

    summary = {
        "seed": seed,
        "total_raw_candidates": len(combined),
        "duplicates_removed": duplicates_removed,
        "total_deduplicated_samples": len(deduped),
        "total_families": len({r["family_id"] for r in deduped}),
        "total_conversations": len(retained_conversations),
        "splits": {
            name: {
                "count": len(rows),
                "families": len({r["family_id"] for r in rows}),
                "adversarial_count": sum(1 for r in rows if r["is_adversarial"] == "True"),
                "label_distribution": dict(sorted(Counter(r["label"] for r in rows).items())),
            }
            for name, rows in splits.items()
        },
        "overall_label_distribution": dict(sorted(Counter(r["label"] for r in deduped).items())),
    }
    (processed_dir / "dataset_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    result = prepare_all()
    print(json.dumps(result, indent=2))
