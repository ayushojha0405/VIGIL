"""Non-destructive transcript validation and malformed-utterance inspection."""

import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ..schemas._validators import parse_timestamp_seconds
from ..schemas.call import CallIngestRequest, CallRecord
from ..schemas.events import CallEvent
from ..schemas.transcript import SpeakerInfo, SpeakerRole, Transcript, Utterance

_NOISE_ONLY_RE = re.compile(
    r"^(?:[\W_]+|\[(?:inaudible|noise|silence|unintelligible|crosstalk|beep)\])+$",
    re.IGNORECASE,
)

_KNOWN_SPEAKER_ALIASES = {
    "agent",
    "ai_agent",
    "voice_agent",
    "bot",
    "assistant",
    "representative",
    "rep",
    "csr",
    "advisor",
    "executive",
    "collector",
    "support",
    "customer_support",
    "customer_service",
    "customer",
    "client",
    "user",
    "caller",
    "borrower",
    "debtor",
    "applicant",
    "consumer",
    "member",
    "subscriber",
    "account_holder",
    "cust",
    "system",
    "ivr",
    "automated",
    "announcement",
    "telephony",
}


class TranscriptValidationReport(BaseModel):
    """Structured diagnostic summary produced without altering original transcript evidence."""

    is_valid: bool = True
    has_malformed_utterances: bool = False
    malformed_indices: list[int] = Field(default_factory=list)
    out_of_order_timestamps: bool = False
    unknown_speakers_detected: bool = False
    missing_optional_fields: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    utterance_anomalies: dict[int, list[str]] = Field(default_factory=dict)


def _extract_field(item: Utterance | Mapping[str, Any], name: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(name, default)
    return getattr(item, name, default)


def _is_known_speaker_token(
    speaker: str,
    known_speaker_ids: set[str],
) -> bool:
    token = speaker.strip().lower().replace("-", "_").replace(" ", "_")
    if token in known_speaker_ids or token in _KNOWN_SPEAKER_ALIASES:
        return True
    for prefix in (
        "agent_",
        "rep_",
        "bot_",
        "ai_",
        "csr_",
        "customer_",
        "cust_",
        "client_",
        "user_",
        "caller_",
        "borrower_",
        "system_",
        "ivr_",
    ):
        if token.startswith(prefix):
            return True
    return False


def inspect_utterance(
    utterance: Utterance | Mapping[str, Any],
    index: int,
    *,
    previous_timestamp: float | None = None,
    known_speaker_ids: set[str] | None = None,
    low_asr_threshold: float = 0.35,
) -> tuple[list[str], float | None]:
    """Inspect a single utterance for structural, timing, text, or speaker anomalies."""
    anomalies: list[str] = []
    known_ids = known_speaker_ids or set()

    raw_speaker = _extract_field(utterance, "speaker")
    if not isinstance(raw_speaker, str) or not raw_speaker.strip():
        anomalies.append("missing_or_blank_speaker")
    elif not _is_known_speaker_token(raw_speaker, known_ids):
        anomalies.append(f"unrecognized_speaker:{raw_speaker.strip()}")

    raw_text = _extract_field(utterance, "text")
    if not isinstance(raw_text, str) or not raw_text.strip():
        anomalies.append("missing_or_blank_text")
    elif _NOISE_ONLY_RE.match(raw_text.strip()):
        anomalies.append("noise_or_unintelligible_text")

    parsed_ts: float | None = None
    raw_ts = _extract_field(utterance, "timestamp")
    try:
        parsed_ts = parse_timestamp_seconds(raw_ts)
    except ValueError:
        anomalies.append("invalid_or_missing_timestamp")

    raw_end_ts = _extract_field(utterance, "end_timestamp")
    if raw_end_ts is not None:
        try:
            parsed_end = parse_timestamp_seconds(raw_end_ts)
            if parsed_ts is not None and parsed_end < parsed_ts:
                anomalies.append("end_timestamp_before_start")
        except ValueError:
            anomalies.append("invalid_end_timestamp")

    if parsed_ts is not None and previous_timestamp is not None and parsed_ts < previous_timestamp:
        anomalies.append("out_of_order_timestamp")

    asr_conf = _extract_field(utterance, "asr_confidence")
    if asr_conf is not None:
        if isinstance(asr_conf, bool) or not isinstance(asr_conf, (int, float)) or not math.isfinite(float(asr_conf)):
            anomalies.append("invalid_asr_confidence")
        elif not (0.0 <= float(asr_conf) <= 1.0):
            anomalies.append("out_of_range_asr_confidence")
        elif float(asr_conf) < low_asr_threshold:
            anomalies.append("low_asr_confidence")

    return anomalies, parsed_ts


def validate_transcript(
    source: CallRecord | CallIngestRequest | Transcript | Sequence[Utterance | Mapping[str, Any]],
    *,
    speakers: Sequence[SpeakerInfo] = (),
    events: Sequence[CallEvent] | None = None,
    customer_id: str | None = None,
    call_timestamp: datetime | None = None,
) -> TranscriptValidationReport:
    """Validate transcript structure and identify malformed utterances without mutating inputs."""
    utterances: Sequence[Utterance | Mapping[str, Any]]
    effective_speakers: Sequence[SpeakerInfo] = speakers
    effective_events: Sequence[CallEvent] | None = events
    effective_customer_id = customer_id
    effective_call_timestamp = call_timestamp

    if isinstance(source, (CallRecord, CallIngestRequest)):
        utterances = source.utterances
        if not effective_speakers:
            effective_speakers = source.speakers
        if effective_events is None:
            effective_events = source.events
        if effective_customer_id is None:
            effective_customer_id = source.customer_id
        if effective_call_timestamp is None:
            effective_call_timestamp = source.call_timestamp
    elif isinstance(source, Transcript):
        utterances = source.utterances
        if not effective_speakers:
            effective_speakers = source.speakers
    else:
        utterances = source

    report = TranscriptValidationReport()

    if isinstance(source, (CallRecord, CallIngestRequest)):
        if effective_customer_id is None:
            report.missing_optional_fields.append("customer_id")
        if effective_call_timestamp is None:
            report.missing_optional_fields.append("call_timestamp")
        if not effective_speakers:
            report.missing_optional_fields.append("speakers")
        if not effective_events:
            report.missing_optional_fields.append("events")

    if not utterances:
        report.is_valid = False
        report.issues.append("Transcript contains zero utterances.")
        return report

    known_speaker_ids = set()
    for spk in effective_speakers:
        if spk.role != SpeakerRole.UNKNOWN:
            known_speaker_ids.add(spk.speaker_id.strip().lower())
            if spk.display_name:
                known_speaker_ids.add(spk.display_name.strip().lower())

    prev_ts: float | None = None
    for idx, utt in enumerate(utterances):
        anomalies, parsed_ts = inspect_utterance(
            utt,
            idx,
            previous_timestamp=prev_ts,
            known_speaker_ids=known_speaker_ids,
        )
        if parsed_ts is not None:
            prev_ts = parsed_ts

        if not anomalies:
            continue

        report.utterance_anomalies[idx] = anomalies
        if "out_of_order_timestamp" in anomalies:
            report.out_of_order_timestamps = True
        if any(a.startswith("unrecognized_speaker:") for a in anomalies):
            report.unknown_speakers_detected = True

        # Structural/text/timing/low-ASR defects mark an utterance malformed.
        blocking_or_malformed = {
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
        if any(a in blocking_or_malformed for a in anomalies):
            report.has_malformed_utterances = True
            report.malformed_indices.append(idx)

        hard_invalid = {
            "missing_or_blank_speaker",
            "missing_or_blank_text",
            "invalid_or_missing_timestamp",
            "end_timestamp_before_start",
        }
        if any(a in hard_invalid for a in anomalies):
            report.is_valid = False

    if report.out_of_order_timestamps:
        report.issues.append("Utterances were submitted out of chronological order.")
    if report.unknown_speakers_detected:
        report.issues.append("One or more utterances carry unrecognized speaker labels.")
    if report.has_malformed_utterances:
        report.issues.append(
            f"Detected {len(report.malformed_indices)} malformed utterance(s) at indices {report.malformed_indices}."
        )

    return report
