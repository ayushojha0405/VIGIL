"""High-level transcript preprocessing pipeline and agent utterance extraction."""

import copy
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

from ..schemas._validators import validate_non_blank_str
from ..schemas.call import CallIngestRequest, CallMetadata, CallRecord
from ..schemas.events import CallEvent
from ..schemas.transcript import NormalizedUtterance, SpeakerInfo, SpeakerRole, Utterance
from .normalizer import clean_text_preserve_case, normalize_events, normalize_utterances
from .validator import TranscriptValidationReport, validate_transcript


class UtteranceContextWindow(BaseModel):
    """Target utterance paired with surrounding chronological dialogue turns for ML context."""

    target: NormalizedUtterance
    preceding: list[NormalizedUtterance] = Field(default_factory=list)
    following: list[NormalizedUtterance] = Field(default_factory=list)
    formatted_context: str


class PreprocessedCall(BaseModel):
    """Standardized call bundle ready for invariant verification, rules, and ML inference."""

    call_id: str
    agent_id: str
    customer_id: str | None = None
    policy_version: str = "v1.0.0"
    metadata: CallMetadata = Field(default_factory=CallMetadata)
    original_utterances: list[Utterance] = Field(default_factory=list)
    original_events: list[CallEvent] = Field(default_factory=list)
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    utterances: list[NormalizedUtterance] = Field(default_factory=list)
    agent_utterances: list[NormalizedUtterance] = Field(default_factory=list)
    customer_utterances: list[NormalizedUtterance] = Field(default_factory=list)
    unknown_speaker_utterances: list[NormalizedUtterance] = Field(default_factory=list)
    events: list[CallEvent] = Field(default_factory=list)
    validation_report: TranscriptValidationReport
    duration_seconds: float = Field(default=0.0, ge=0.0)


def extract_utterances_by_role(
    utterances: Sequence[NormalizedUtterance],
    role: SpeakerRole,
) -> list[NormalizedUtterance]:
    """Return normalized utterances belonging to the requested canonical speaker role."""
    return [utt for utt in utterances if utt.normalized_speaker == role]


def extract_agent_utterances(utterances: Sequence[NormalizedUtterance]) -> list[NormalizedUtterance]:
    """Extract normalized agent utterances in chronological order."""
    return extract_utterances_by_role(utterances, SpeakerRole.AGENT)


def extract_utterances_with_context(
    utterances: Sequence[NormalizedUtterance],
    *,
    target_role: SpeakerRole = SpeakerRole.AGENT,
    context_window: int = 2,
    include_following: bool = True,
) -> list[UtteranceContextWindow]:
    """Pair each target-role utterance with surrounding turns for contextual ML auditing."""
    if context_window < 0:
        raise ValueError("context_window must be >= 0")

    windows: list[UtteranceContextWindow] = []
    for idx, utt in enumerate(utterances):
        if utt.normalized_speaker != target_role:
            continue
        start = max(0, idx - context_window)
        end = min(len(utterances), idx + context_window + 1) if include_following else idx + 1
        preceding = list(utterances[start:idx])
        following = list(utterances[idx + 1 : end]) if include_following else []

        lines = [
            f"[{turn.normalized_speaker.value}] {clean_text_preserve_case(turn.raw_text)}"
            for turn in (*preceding, utt, *following)
        ]
        windows.append(
            UtteranceContextWindow(
                target=utt,
                preceding=preceding,
                following=following,
                formatted_context="\n".join(lines),
            )
        )
    return windows


def _parse_raw_call_mapping(
    raw: Mapping[str, Any],
) -> tuple[
    str,
    str,
    str | None,
    str,
    CallMetadata,
    list[SpeakerInfo],
    Sequence[Utterance | Mapping[str, Any]],
    list[CallEvent],
    dict[str, Any],
]:
    call_id = validate_non_blank_str(raw.get("call_id"), field_name="call_id")
    agent_id = validate_non_blank_str(raw.get("agent_id"), field_name="agent_id")
    raw_customer_id = raw.get("customer_id")
    customer_id = (
        validate_non_blank_str(raw_customer_id, field_name="customer_id")
        if raw_customer_id is not None
        else None
    )
    raw_policy = raw.get("policy_version")
    policy_version = (
        validate_non_blank_str(raw_policy, field_name="policy_version")
        if raw_policy is not None
        else "v1.0.0"
    )
    raw_metadata = raw.get("metadata")
    metadata = CallMetadata.model_validate(raw_metadata) if isinstance(raw_metadata, Mapping) else CallMetadata()

    raw_speakers = raw.get("speakers")
    speakers = [SpeakerInfo.model_validate(s) for s in raw_speakers] if isinstance(raw_speakers, list) else []

    raw_utterances = raw.get("utterances")
    if raw_utterances is None and isinstance(raw.get("transcript"), Mapping):
        raw_utterances = raw["transcript"].get("utterances")
    utterance_items: list[Utterance | Mapping[str, Any]] = (
        list(raw_utterances) if isinstance(raw_utterances, list) else []
    )

    raw_events = raw.get("events")
    events: list[CallEvent] = []
    if isinstance(raw_events, list):
        for ev in raw_events:
            if isinstance(ev, CallEvent):
                events.append(ev.model_copy(deep=True))
            elif isinstance(ev, Mapping):
                try:
                    events.append(CallEvent.model_validate(ev))
                except Exception:
                    # Preserve invalid raw event dicts in raw_payload for InvariantEngine (INV-002).
                    continue

    return (
        call_id,
        agent_id,
        customer_id,
        policy_version,
        metadata,
        speakers,
        utterance_items,
        events,
        copy.deepcopy(dict(raw)),
    )


def preprocess_call(source: CallRecord | CallIngestRequest | Mapping[str, Any]) -> PreprocessedCall:
    """Validate, normalize, sort, and extract role-specific utterances while preserving originals."""
    if isinstance(source, (CallRecord, CallIngestRequest)):
        call_id = source.call_id
        agent_id = source.agent_id
        customer_id = source.customer_id
        policy_version = source.policy_version
        metadata = source.metadata.model_copy(deep=True)
        speakers = [s.model_copy(deep=True) for s in source.speakers]
        utterance_items: Sequence[Utterance | Mapping[str, Any]] = source.utterances
        original_utterances = [u.model_copy(deep=True) for u in source.utterances]
        original_events = [e.model_copy(deep=True) for e in source.events]
        raw_payload = (
            copy.deepcopy(source.raw_payload)
            if isinstance(source, CallRecord) and source.raw_payload
            else source.model_dump(mode="json")
        )
        validation_report = validate_transcript(source)
    else:
        (
            call_id,
            agent_id,
            customer_id,
            policy_version,
            metadata,
            speakers,
            utterance_items,
            original_events,
            raw_payload,
        ) = _parse_raw_call_mapping(source)
        original_utterances = []
        for item in utterance_items:
            if isinstance(item, Utterance):
                original_utterances.append(item.model_copy(deep=True))
            elif isinstance(item, Mapping):
                # Preserve valid raw utterances as Utterance copies; malformed dicts stay in raw_payload.
                try:
                    original_utterances.append(Utterance.model_validate(item))
                except Exception:
                    continue
        validation_report = validate_transcript(
            utterance_items,
            speakers=speakers,
            events=original_events,
            customer_id=customer_id,
        )

    normalized_utterances = normalize_utterances(
        utterance_items,
        speakers=speakers,
        agent_id=agent_id,
    )
    sorted_events = normalize_events(original_events)

    agent_utterances = extract_agent_utterances(normalized_utterances)
    customer_utterances = extract_utterances_by_role(normalized_utterances, SpeakerRole.CUSTOMER)
    unknown_utterances = extract_utterances_by_role(normalized_utterances, SpeakerRole.UNKNOWN)

    max_utt_ts = max(
        (u.end_timestamp if u.end_timestamp is not None else u.timestamp for u in normalized_utterances),
        default=0.0,
    )
    max_event_ts = max((e.timestamp for e in sorted_events), default=0.0)
    duration_seconds = max(max_utt_ts, max_event_ts)

    return PreprocessedCall(
        call_id=call_id,
        agent_id=agent_id,
        customer_id=customer_id,
        policy_version=policy_version,
        metadata=metadata,
        original_utterances=original_utterances,
        original_events=original_events,
        raw_payload=raw_payload,
        utterances=normalized_utterances,
        agent_utterances=agent_utterances,
        customer_utterances=customer_utterances,
        unknown_speaker_utterances=unknown_utterances,
        events=sorted_events,
        validation_report=validation_report,
        duration_seconds=duration_seconds,
    )
