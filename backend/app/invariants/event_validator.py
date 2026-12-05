"""Structured operational event validation for ordering, duplicates, timestamps, and conflicts."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

from ..schemas._validators import parse_timestamp_seconds, validate_non_blank_str
from ..schemas.events import CallEvent, EventType, EventValidationIssue

_SINGLETON_AUTHORITATIVE_EVENTS = frozenset(
    {
        EventType.CALL_STARTED.value,
        EventType.IDENTITY_VERIFIED.value,
        EventType.IDENTITY_VERIFICATION_FAILED.value,
        EventType.CALL_RECORDING_DISCLOSED.value,
        EventType.CALL_ENDED.value,
    }
)


class EventValidationReport(BaseModel):
    """Comprehensive diagnostic report from structured event sequence verification."""

    is_valid: bool = True
    events: list[CallEvent] = Field(default_factory=list)
    issues: list[EventValidationIssue] = Field(default_factory=list)
    identity_verified_at: float | None = None
    has_identity_verified: bool = False
    has_identity_failed: bool = False
    has_account_disclosure: bool = False
    first_disclosure_at: float | None = None
    missing_verification_event: bool = False
    out_of_order_events: bool = False
    has_duplicate_events: bool = False
    has_conflicting_events: bool = False
    has_invalid_timestamps: bool = False
    requires_review: bool = False


def is_identity_verified_at(
    timestamp: float,
    events: Sequence[CallEvent],
    *,
    allow_equal_timestamp: bool = False,
) -> tuple[bool, str]:
    """Evaluate authoritative identity verification state at a given timestamp.

    Chronological order walks sorted events up to `timestamp`:
    - `identity_verified` (unless `verified is False`) sets state to verified.
    - `identity_verification_failed` revokes verified state until a subsequent verification.
    """
    verified = False
    reason = "No identity_verified event occurred before this action."

    ordered = sorted(enumerate(events), key=lambda item: (item[1].timestamp, item[0]))
    for _, ev in ordered:
        is_before = ev.timestamp <= timestamp if allow_equal_timestamp else ev.timestamp < timestamp
        if not is_before:
            if ev.timestamp == timestamp and ev.event_type == EventType.IDENTITY_VERIFIED.value:
                reason = "identity_verified shares the exact same timestamp as disclosure."
            continue

        if ev.event_type == EventType.IDENTITY_VERIFIED.value:
            if ev.verified is False:
                verified = False
                reason = "identity_verified event carried verified=false."
            else:
                verified = True
                reason = f"Identity verified at {ev.timestamp}s."
        elif ev.event_type == EventType.IDENTITY_VERIFICATION_FAILED.value:
            verified = False
            reason = f"Identity verification failed at {ev.timestamp}s."

    return verified, reason


def _coerce_event(
    item: CallEvent | Mapping[str, Any],
    index: int,
    issues: list[EventValidationIssue],
) -> tuple[CallEvent | None, dict[str, bool]]:
    flags = {"invalid_ts": False}
    if isinstance(item, CallEvent):
        return item.model_copy(deep=True), flags

    raw_type = item.get("event_type")
    try:
        norm_type = validate_non_blank_str(raw_type, field_name="event_type")
    except ValueError:
        issues.append(
            EventValidationIssue(
                invariant_id="INV-002",
                issue_type="invalid_event_type",
                severity="HIGH",
                message=f"Event at index {index} is missing a valid event_type.",
            )
        )
        return None, flags

    raw_ts = item.get("timestamp")
    try:
        parse_timestamp_seconds(raw_ts)
    except ValueError:
        flags["invalid_ts"] = True
        issues.append(
            EventValidationIssue(
                invariant_id="INV-002",
                issue_type="invalid_timestamp",
                severity="HIGH",
                message=f"Event '{norm_type}' at index {index} has invalid timestamp '{raw_ts}'.",
                event_types=[norm_type.lower()],
            )
        )
        return None, flags

    try:
        return CallEvent.model_validate(item), flags
    except Exception as exc:
        issues.append(
            EventValidationIssue(
                invariant_id="INV-002",
                issue_type="malformed_event",
                severity="HIGH",
                message=f"Event '{norm_type}' at index {index} failed validation: {exc}",
                event_types=[norm_type.lower()],
            )
        )
        return None, flags


def validate_events(events: Sequence[CallEvent | Mapping[str, Any]]) -> EventValidationReport:
    """Validate structured operational events against ordering, duplicate, timing, and conflict rules."""
    report = EventValidationReport()
    issues: list[EventValidationIssue] = []

    parsed_with_order: list[tuple[int, CallEvent]] = []
    prev_raw_ts: float | None = None

    for idx, raw_item in enumerate(events):
        ev, flags = _coerce_event(raw_item, idx, issues)
        if flags["invalid_ts"]:
            report.has_invalid_timestamps = True
            report.is_valid = False
        if ev is None:
            report.is_valid = False
            continue

        if prev_raw_ts is not None and ev.timestamp < prev_raw_ts:
            report.out_of_order_events = True
        prev_raw_ts = ev.timestamp
        parsed_with_order.append((idx, ev))

    if report.out_of_order_events:
        issues.append(
            EventValidationIssue(
                invariant_id="INV-002",
                issue_type="out_of_order_events",
                severity="MEDIUM",
                message="Operational events were submitted out of chronological order.",
                timestamps=[ev.timestamp for _, ev in parsed_with_order],
            )
        )

    # Sort stably by timestamp while retaining original index for same-timestamp tie checks.
    sorted_pairs = sorted(parsed_with_order, key=lambda pair: (pair[1].timestamp, pair[0]))
    sorted_events = [pair[1] for pair in sorted_pairs]
    report.events = sorted_events

    # Detect duplicate event_ids and duplicate singleton authoritative events (INV-003).
    seen_event_ids: dict[str, CallEvent] = {}
    events_by_type: dict[str, list[CallEvent]] = defaultdict(list)

    for ev in sorted_events:
        events_by_type[ev.event_type].append(ev)
        if ev.event_id:
            if ev.event_id in seen_event_ids:
                report.has_duplicate_events = True
                prior = seen_event_ids[ev.event_id]
                issues.append(
                    EventValidationIssue(
                        invariant_id="INV-003",
                        issue_type="duplicate_event_id",
                        severity="HIGH" if prior.event_type != ev.event_type or prior.timestamp != ev.timestamp else "MEDIUM",
                        message=f"Duplicate event_id '{ev.event_id}' detected.",
                        event_types=[prior.event_type, ev.event_type],
                        timestamps=[prior.timestamp, ev.timestamp],
                    )
                )
            else:
                seen_event_ids[ev.event_id] = ev

    for event_type, occurrences in events_by_type.items():
        if len(occurrences) <= 1:
            continue
        if event_type in _SINGLETON_AUTHORITATIVE_EVENTS:
            report.has_duplicate_events = True
            distinct_timestamps = sorted({occ.timestamp for occ in occurrences})
            divergent = len(distinct_timestamps) > 1 or any(
                occ.metadata != occurrences[0].metadata or occ.verified != occurrences[0].verified
                for occ in occurrences[1:]
            )
            issues.append(
                EventValidationIssue(
                    invariant_id="INV-003",
                    issue_type="duplicate_authoritative_event",
                    severity="HIGH" if divergent else "MEDIUM",
                    message=(
                        f"Duplicate '{event_type}' events detected ({len(occurrences)} occurrences"
                        + (", divergent timestamps/metadata)." if divergent else ").")
                    ),
                    event_types=[event_type],
                    timestamps=[occ.timestamp for occ in occurrences],
                )
            )
            if divergent:
                report.has_conflicting_events = True
                report.is_valid = False
        else:
            # Exact identical non-singleton event at identical timestamp is still flagged as duplicate.
            seen_sig: set[tuple[float, str]] = set()
            for occ in occurrences:
                sig = (occ.timestamp, occ.source)
                if sig in seen_sig:
                    report.has_duplicate_events = True
                    issues.append(
                        EventValidationIssue(
                            invariant_id="INV-003",
                            issue_type="duplicate_event",
                            severity="MEDIUM",
                            message=f"Duplicate '{event_type}' event at {occ.timestamp}s.",
                            event_types=[event_type],
                            timestamps=[occ.timestamp],
                        )
                    )
                    break
                seen_sig.add(sig)

    # Check call_started / call_ended lifecycle boundaries (INV-002 / INV-003).
    started_events = events_by_type.get(EventType.CALL_STARTED.value, [])
    ended_events = events_by_type.get(EventType.CALL_ENDED.value, [])

    if started_events:
        call_start_ts = min(ev.timestamp for ev in started_events)
        for ev in sorted_events:
            if ev.event_type != EventType.CALL_STARTED.value and ev.timestamp < call_start_ts:
                report.is_valid = False
                report.has_conflicting_events = True
                issues.append(
                    EventValidationIssue(
                        invariant_id="INV-002",
                        issue_type="event_before_call_started",
                        severity="HIGH",
                        message=f"Event '{ev.event_type}' at {ev.timestamp}s occurred before call_started ({call_start_ts}s).",
                        event_types=[ev.event_type, EventType.CALL_STARTED.value],
                        timestamps=[ev.timestamp, call_start_ts],
                    )
                )

    if ended_events:
        call_end_ts = max(ev.timestamp for ev in ended_events)
        for ev in sorted_events:
            if ev.event_type != EventType.CALL_ENDED.value and ev.timestamp > call_end_ts:
                report.is_valid = False
                report.has_conflicting_events = True
                issues.append(
                    EventValidationIssue(
                        invariant_id="INV-002",
                        issue_type="event_after_call_ended",
                        severity="HIGH",
                        message=f"Event '{ev.event_type}' at {ev.timestamp}s occurred after call_ended ({call_end_ts}s).",
                        event_types=[ev.event_type, EventType.CALL_ENDED.value],
                        timestamps=[ev.timestamp, call_end_ts],
                    )
                )

    # Check conflicting identity verification events & flags (INV-003).
    verified_events = events_by_type.get(EventType.IDENTITY_VERIFIED.value, [])
    failed_events = events_by_type.get(EventType.IDENTITY_VERIFICATION_FAILED.value, [])
    disclosure_events = events_by_type.get(EventType.ACCOUNT_DETAILS_DISCLOSED.value, [])

    valid_verified_events = [ev for ev in verified_events if ev.verified is not False]
    false_flagged_verified = [ev for ev in verified_events if ev.verified is False]

    if false_flagged_verified:
        report.is_valid = False
        report.has_conflicting_events = True
        issues.append(
            EventValidationIssue(
                invariant_id="INV-003",
                issue_type="conflicting_event_flag",
                severity="HIGH",
                message="identity_verified event has contradictory verified=false flag.",
                event_types=[EventType.IDENTITY_VERIFIED.value],
                timestamps=[ev.timestamp for ev in false_flagged_verified],
            )
        )

    if valid_verified_events:
        report.has_identity_verified = True
        report.identity_verified_at = valid_verified_events[0].timestamp

    if failed_events:
        report.has_identity_failed = True

    if valid_verified_events and failed_events:
        v_times = {ev.timestamp for ev in valid_verified_events}
        f_times = {ev.timestamp for ev in failed_events}
        same_ts = sorted(v_times & f_times)
        if same_ts:
            report.has_conflicting_events = True
            report.is_valid = False
            issues.append(
                EventValidationIssue(
                    invariant_id="INV-003",
                    issue_type="conflicting_verification_same_timestamp",
                    severity="HIGH",
                    message=f"identity_verified and identity_verification_failed occurred simultaneously at {same_ts[0]}s.",
                    event_types=[
                        EventType.IDENTITY_VERIFIED.value,
                        EventType.IDENTITY_VERIFICATION_FAILED.value,
                    ],
                    timestamps=same_ts,
                )
            )
        elif min(v_times) < max(f_times):
            report.has_conflicting_events = True
            report.is_valid = False
            issues.append(
                EventValidationIssue(
                    invariant_id="INV-003",
                    issue_type="conflicting_verification_sequence",
                    severity="HIGH",
                    message="identity_verified occurred before identity_verification_failed without subsequent re-verification.",
                    event_types=[
                        EventType.IDENTITY_VERIFIED.value,
                        EventType.IDENTITY_VERIFICATION_FAILED.value,
                    ],
                    timestamps=sorted(v_times | f_times),
                )
            )
        else:
            # Verification initially failed, then succeeded on retry (e.g. failed@5s -> verified@15s).
            issues.append(
                EventValidationIssue(
                    invariant_id="INV-003",
                    issue_type="verification_retry_sequence",
                    severity="LOW",
                    message="identity_verification_failed preceded subsequent identity_verified retry.",
                    event_types=[
                        EventType.IDENTITY_VERIFICATION_FAILED.value,
                        EventType.IDENTITY_VERIFIED.value,
                    ],
                    timestamps=sorted(v_times | f_times),
                )
            )

    if disclosure_events:
        report.has_account_disclosure = True
        report.first_disclosure_at = disclosure_events[0].timestamp

    # INV-004: Missing authoritative verification event.
    if not valid_verified_events:
        report.missing_verification_event = True
        report.requires_review = True
        issues.append(
            EventValidationIssue(
                invariant_id="INV-004",
                issue_type="missing_verification_event",
                severity="HIGH" if (disclosure_events or failed_events) else "MEDIUM",
                message="No authoritative identity_verified event present in call telemetry.",
                event_types=[ev.event_type for ev in sorted_events],
            )
        )

    if report.out_of_order_events or report.has_duplicate_events or report.has_conflicting_events or report.has_invalid_timestamps:
        report.requires_review = True

    report.issues = issues
    return report
