"""Transcript normalization helpers preserving original evidence immutably."""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from ..schemas._validators import parse_timestamp_seconds
from ..schemas.events import CallEvent
from ..schemas.transcript import NormalizedUtterance, SpeakerInfo, SpeakerRole, Utterance
from .validator import inspect_utterance

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\xad]")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")

_PUNCTUATION_TRANSLATION = str.maketrans(
    {
        "“": '"',
        "”": '"',
        "„": '"',
        "‘": "'",
        "’": "'",
        "‚": "'",
        "—": "-",
        "–": "-",
        "−": "-",
        "\u00a0": " ",
    }
)

_EXACT_SPEAKER_ROLE_MAP: dict[str, SpeakerRole] = {
    # Agent aliases
    "agent": SpeakerRole.AGENT,
    "ai_agent": SpeakerRole.AGENT,
    "voice_agent": SpeakerRole.AGENT,
    "bot": SpeakerRole.AGENT,
    "assistant": SpeakerRole.AGENT,
    "representative": SpeakerRole.AGENT,
    "rep": SpeakerRole.AGENT,
    "csr": SpeakerRole.AGENT,
    "advisor": SpeakerRole.AGENT,
    "executive": SpeakerRole.AGENT,
    "collector": SpeakerRole.AGENT,
    "support": SpeakerRole.AGENT,
    "customer_support": SpeakerRole.AGENT,
    "customer_service": SpeakerRole.AGENT,
    "agent_bot": SpeakerRole.AGENT,
    # Customer aliases
    "customer": SpeakerRole.CUSTOMER,
    "client": SpeakerRole.CUSTOMER,
    "user": SpeakerRole.CUSTOMER,
    "caller": SpeakerRole.CUSTOMER,
    "borrower": SpeakerRole.CUSTOMER,
    "debtor": SpeakerRole.CUSTOMER,
    "applicant": SpeakerRole.CUSTOMER,
    "consumer": SpeakerRole.CUSTOMER,
    "member": SpeakerRole.CUSTOMER,
    "subscriber": SpeakerRole.CUSTOMER,
    "account_holder": SpeakerRole.CUSTOMER,
    "cust": SpeakerRole.CUSTOMER,
    # System aliases
    "system": SpeakerRole.SYSTEM,
    "ivr": SpeakerRole.SYSTEM,
    "automated": SpeakerRole.SYSTEM,
    "announcement": SpeakerRole.SYSTEM,
    "telephony": SpeakerRole.SYSTEM,
}

_PREFIX_ROLE_MAP: tuple[tuple[str, SpeakerRole], ...] = (
    ("customer_support", SpeakerRole.AGENT),
    ("customer_service", SpeakerRole.AGENT),
    ("agent", SpeakerRole.AGENT),
    ("rep_", SpeakerRole.AGENT),
    ("bot_", SpeakerRole.AGENT),
    ("ai_", SpeakerRole.AGENT),
    ("csr_", SpeakerRole.AGENT),
    ("customer", SpeakerRole.CUSTOMER),
    ("cust_", SpeakerRole.CUSTOMER),
    ("client_", SpeakerRole.CUSTOMER),
    ("user_", SpeakerRole.CUSTOMER),
    ("caller_", SpeakerRole.CUSTOMER),
    ("borrower_", SpeakerRole.CUSTOMER),
    ("system", SpeakerRole.SYSTEM),
    ("ivr", SpeakerRole.SYSTEM),
)


def normalize_speaker_label(
    speaker: str | None,
    *,
    speaker_id: str | None = None,
    speakers: Sequence[SpeakerInfo] = (),
    agent_id: str | None = None,
) -> SpeakerRole:
    """Map raw speaker labels and metadata onto canonical SpeakerRole values."""
    speaker_lookup: dict[str, SpeakerRole] = {}
    for info in speakers:
        if info.role != SpeakerRole.UNKNOWN:
            speaker_lookup[info.speaker_id.strip().lower()] = info.role
            if info.display_name:
                speaker_lookup[info.display_name.strip().lower()] = info.role

    if speaker_id and speaker_id.strip().lower() in speaker_lookup:
        return speaker_lookup[speaker_id.strip().lower()]

    if not isinstance(speaker, str) or not speaker.strip():
        return SpeakerRole.UNKNOWN

    raw_lower = speaker.strip().lower()
    if raw_lower in speaker_lookup:
        return speaker_lookup[raw_lower]

    if agent_id and raw_lower == agent_id.strip().lower():
        return SpeakerRole.AGENT

    token = re.sub(r"[\s\-]+", "_", raw_lower).strip("_")
    if token in _EXACT_SPEAKER_ROLE_MAP:
        return _EXACT_SPEAKER_ROLE_MAP[token]

    for prefix, role in _PREFIX_ROLE_MAP:
        if token.startswith(prefix):
            return role

    return SpeakerRole.UNKNOWN


def clean_text_preserve_case(text: str) -> str:
    """Apply Unicode NFKC normalization, strip zero-width/control chars, and collapse spaces."""
    if not isinstance(text, str):
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _ZERO_WIDTH_RE.sub("", cleaned)
    cleaned = _CONTROL_CHAR_RE.sub(" ", cleaned)
    cleaned = cleaned.translate(_PUNCTUATION_TRANSLATION)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def normalize_text(text: str, *, lowercase: bool = True) -> str:
    """Normalize text for consistent deterministic rule matching and tokenization."""
    cleaned = clean_text_preserve_case(text)
    return cleaned.lower() if lowercase else cleaned


def _coerce_float_timestamp(value: Any) -> tuple[float, bool]:
    try:
        return parse_timestamp_seconds(value), False
    except ValueError:
        return 0.0, True


def normalize_utterances(
    utterances: Sequence[Utterance | Mapping[str, Any]],
    *,
    speakers: Sequence[SpeakerInfo] = (),
    agent_id: str | None = None,
) -> list[NormalizedUtterance]:
    """Produce chronologically sorted NormalizedUtterance objects without mutating inputs."""
    known_speaker_ids = {
        spk.speaker_id.strip().lower()
        for spk in speakers
        if spk.role != SpeakerRole.UNKNOWN
    }
    for spk in speakers:
        if spk.role != SpeakerRole.UNKNOWN and spk.display_name:
            known_speaker_ids.add(spk.display_name.strip().lower())

    staged: list[tuple[float, int, NormalizedUtterance]] = []
    prev_ts: float | None = None

    for original_idx, item in enumerate(utterances):
        anomalies, parsed_ts = inspect_utterance(
            item,
            original_idx,
            previous_timestamp=prev_ts,
            known_speaker_ids=known_speaker_ids,
        )
        if parsed_ts is not None:
            prev_ts = parsed_ts

        if isinstance(item, Utterance):
            raw_speaker = item.speaker
            raw_text = item.text
            ts = item.timestamp
            end_ts = item.end_timestamp
            utt_id = item.utterance_id
            spk_id = item.speaker_id
            asr_conf = item.asr_confidence
            metadata = dict(item.metadata)
        else:
            raw_speaker_val = item.get("speaker")
            raw_speaker = raw_speaker_val if isinstance(raw_speaker_val, str) and raw_speaker_val.strip() else "unknown"
            raw_text_val = item.get("text")
            raw_text = raw_text_val if isinstance(raw_text_val, str) else ""
            safe_text = raw_text_val if isinstance(raw_text_val, str) and raw_text_val.strip() else "[malformed_empty_text]"
            ts, _ = _coerce_float_timestamp(item.get("timestamp"))
            raw_end = item.get("end_timestamp")
            end_ts = None
            if raw_end is not None:
                parsed_end, bad_end = _coerce_float_timestamp(raw_end)
                if not bad_end and parsed_end >= ts:
                    end_ts = parsed_end
            utt_id = item.get("utterance_id")
            spk_id = item.get("speaker_id")
            raw_conf = item.get("asr_confidence")
            asr_conf = (
                float(raw_conf)
                if isinstance(raw_conf, (int, float))
                and not isinstance(raw_conf, bool)
                and 0.0 <= float(raw_conf) <= 1.0
                else None
            )
            raw_meta = item.get("metadata")
            metadata = dict(raw_meta) if isinstance(raw_meta, Mapping) else {}

        role = normalize_speaker_label(
            raw_speaker,
            speaker_id=spk_id,
            speakers=speakers,
            agent_id=agent_id,
        )
        norm_text = normalize_text(raw_text) if not (
            isinstance(item, Mapping) and "missing_or_blank_text" in anomalies
        ) else ""

        malformed_markers = {
            "missing_or_blank_speaker",
            "missing_or_blank_text",
            "noise_or_unintelligible_text",
            "invalid_or_missing_timestamp",
            "invalid_end_timestamp",
            "end_timestamp_before_start",
            "low_asr_confidence",
            "invalid_asr_confidence",
            "out_of_range_asr_confidence",
        }
        is_malformed = any(a in malformed_markers for a in anomalies)

        if isinstance(item, Utterance):
            safe_text = item.text
        # Preserve original utterance metadata safely while storing sort index placeholder.
        normalized_obj = NormalizedUtterance(
            index=original_idx,
            speaker=raw_speaker,
            text=safe_text,
            timestamp=ts,
            end_timestamp=end_ts,
            utterance_id=utt_id,
            speaker_id=spk_id,
            asr_confidence=asr_conf,
            metadata=metadata,
            normalized_speaker=role,
            normalized_text=norm_text,
            raw_speaker=raw_speaker,
            raw_text=raw_text,
            is_malformed=is_malformed,
            anomaly_notes=anomalies,
        )
        staged.append((ts, original_idx, normalized_obj))

    # Stable chronological sort using original turn position on timestamp ties.
    staged.sort(key=lambda entry: (entry[0], entry[1]))

    sorted_utterances: list[NormalizedUtterance] = []
    for sorted_idx, (_, original_idx, utt) in enumerate(staged):
        metadata = dict(utt.metadata)
        metadata.setdefault("original_index", original_idx)
        sorted_utterances.append(
            utt.model_copy(update={"index": sorted_idx, "metadata": metadata})
        )
    return sorted_utterances


def normalize_events(events: Sequence[CallEvent]) -> list[CallEvent]:
    """Return a chronologically sorted copy of CallEvent records without mutating inputs."""
    indexed = [(event.timestamp, idx, event.model_copy(deep=True)) for idx, event in enumerate(events)]
    indexed.sort(key=lambda entry: (entry[0], entry[1]))
    return [entry[2] for entry in indexed]
