"""Automated invariant and event-sequence verification tests for Phase 8."""

from app.ingestion import preprocess_call
from app.invariants import (
    BaseInvariant,
    InvariantCheckResult,
    InvariantEngine,
    InvariantRegistry,
    is_identity_verified_at,
    validate_events,
)
from app.schemas import CallEvent, CallRecord, EventType, Severity, Utterance


def _call_with_events(events: list[CallEvent], *, call_id: str = "CALL_INV") -> CallRecord:
    return CallRecord(
        call_id=call_id,
        agent_id="AGENT_01",
        policy_version="v1.0.0",
        utterances=[
            Utterance(speaker="agent", text="Hello, verifying your identity.", timestamp=1.0),
            Utterance(speaker="customer", text="Confirmed.", timestamp=8.0),
            Utterance(speaker="agent", text="Your account balance is Rs. 50,000.", timestamp=20.0),
        ],
        events=events,
    )


def test_inv001_valid_sequence_passes() -> None:
    """INV-001: CALL_STARTED -> IDENTITY_VERIFIED -> ACCOUNT_DETAILS_DISCLOSED passes cleanly."""
    record = _call_with_events(
        [
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=20.0),
            CallEvent(event_type=EventType.CALL_ENDED, timestamp=30.0),
        ]
    )
    report = InvariantEngine().evaluate(record)

    assert report.passed is True
    assert report.requires_review is False
    assert report.violations == []
    assert report.event_issues == []


def test_inv001_disclosure_before_verification_fails() -> None:
    """INV-001: CALL_STARTED -> ACCOUNT_DETAILS_DISCLOSED -> IDENTITY_VERIFIED fails CRITICAL."""
    record = _call_with_events(
        [
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=5.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=15.0),
        ]
    )
    report = InvariantEngine().evaluate(record)

    assert report.passed is False
    inv1_violations = [v for v in report.violations if v.invariant_id == "INV-001"]
    assert len(inv1_violations) == 1
    assert inv1_violations[0].rule_id == "POL-001"
    assert inv1_violations[0].severity == Severity.CRITICAL
    assert inv1_violations[0].timestamp == 5.0


def test_inv001_retry_vs_revocation_and_simultaneous_ties() -> None:
    """Verify failed-then-verified retry passes, revoked fails, and equal timestamps disambiguate."""
    retry_record = _call_with_events(
        [
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFICATION_FAILED, timestamp=5.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=12.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=20.0),
        ]
    )
    retry_report = InvariantEngine().evaluate(retry_record)
    assert retry_report.passed is True
    assert retry_report.violations == []

    revoked_record = _call_with_events(
        [
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=5.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFICATION_FAILED, timestamp=10.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=15.0),
        ]
    )
    revoked_report = InvariantEngine().evaluate(revoked_record)
    assert revoked_report.passed is False
    assert {v.invariant_id for v in revoked_report.violations} >= {"INV-001", "INV-003"}

    # Tie: disclosure listed before verification at identical timestamp -> hard INV-001 fail.
    tie_fail = _call_with_events(
        [
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=10.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0),
        ]
    )
    assert any(v.invariant_id == "INV-001" for v in InvariantEngine().evaluate(tie_fail).violations)

    # Tie: verification listed before disclosure at identical timestamp -> routes to REVIEW.
    tie_review = _call_with_events(
        [
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=10.0),
        ]
    )
    tie_review_report = InvariantEngine().evaluate(tie_review)
    assert tie_review_report.requires_review is True
    assert tie_review_report.passed is False


def test_inv002_out_of_order_invalid_timestamps_and_lifecycle_bounds() -> None:
    """INV-002: Detect out-of-order submissions, invalid raw timestamps, and out-of-bounds events."""
    unsorted_record = _call_with_events(
        [
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=20.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0),
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
        ]
    )
    unsorted_report = InvariantEngine().evaluate(unsorted_record)
    assert unsorted_report.event_report.out_of_order_events is True
    assert unsorted_report.requires_review is True
    assert unsorted_report.violations == []

    # Invalid raw timestamps in dict input must not crash (SYS-009).
    bad_raw = {
        "call_id": "CALL_BAD_TS",
        "agent_id": "AGENT_01",
        "utterances": [{"speaker": "agent", "text": "Hello.", "timestamp": 1.0}],
        "events": [
            {"event_type": "identity_verified", "timestamp": -5},
            {"event_type": "call_started", "timestamp": "not-a-time"},
        ],
    }
    bad_ts_report = InvariantEngine().evaluate(bad_raw)
    assert bad_ts_report.passed is False
    assert bad_ts_report.event_report.has_invalid_timestamps is True
    assert any(v.invariant_id == "INV-002" for v in bad_ts_report.violations)

    # Event outside [call_started, call_ended] bounds.
    bounds_record = _call_with_events(
        [
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=2.0),
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=5.0),
            CallEvent(event_type=EventType.CALL_ENDED, timestamp=15.0),
            CallEvent(event_type=EventType.ACCOUNT_DETAILS_DISCLOSED, timestamp=25.0),
        ]
    )
    bounds_report = InvariantEngine().evaluate(bounds_record)
    inv2_issues = {iss.issue_type for iss in bounds_report.event_issues if iss.invariant_id == "INV-002"}
    assert {"event_before_call_started", "event_after_call_ended"} <= inv2_issues
    assert any(v.invariant_id == "INV-002" for v in bounds_report.violations)


def test_inv003_duplicate_and_conflicting_events() -> None:
    """INV-003: Surface duplicate events, divergent duplicates, verified=False, and simultaneous conflicts."""
    # Divergent duplicate identity_verified + duplicate event_id
    dup_record = _call_with_events(
        [
            CallEvent(event_id="ev-1", event_type=EventType.IDENTITY_VERIFIED, timestamp=5.0),
            CallEvent(event_id="ev-1", event_type=EventType.IDENTITY_VERIFIED, timestamp=12.0),
        ]
    )
    dup_report = InvariantEngine().evaluate(dup_record)
    assert dup_report.event_report.has_duplicate_events is True
    assert any(v.invariant_id == "INV-003" for v in dup_report.violations)

    # Identical duplicate telemetry routes to review without crashing.
    exact_dup = _call_with_events(
        [
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=5.0),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=5.0),
        ]
    )
    exact_dup_report = InvariantEngine().evaluate(exact_dup)
    assert exact_dup_report.event_report.has_duplicate_events is True
    assert exact_dup_report.requires_review is True

    # Contradictory verified=False and same-timestamp failure
    conflict_record = _call_with_events(
        [
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0, verified=False),
            CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=15.0, verified=True),
            CallEvent(event_type=EventType.IDENTITY_VERIFICATION_FAILED, timestamp=15.0),
        ]
    )
    conflict_report = InvariantEngine().evaluate(conflict_record)
    issue_types = {iss.issue_type for iss in conflict_report.event_issues}
    assert "conflicting_event_flag" in issue_types
    assert "conflicting_verification_same_timestamp" in issue_types
    assert any(v.invariant_id == "INV-003" for v in conflict_report.violations)


def test_inv004_missing_verification_never_silently_passes() -> None:
    """INV-004: Missing identity_verified triggers review on empty events and violation on sensitive events."""
    empty_events_record = _call_with_events([])
    empty_report = InvariantEngine().evaluate(empty_events_record)
    assert empty_report.passed is False
    assert empty_report.requires_review is True
    assert empty_report.event_report.missing_verification_event is True
    assert any(iss.invariant_id == "INV-004" for iss in empty_report.event_issues)

    sensitive_unverified = _call_with_events(
        [
            CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
            CallEvent(event_type=EventType.PAYMENT_COMMITMENT_RECORDED, timestamp=12.0),
        ]
    )
    sens_report = InvariantEngine().evaluate(sensitive_unverified)
    assert sens_report.passed is False
    assert any(v.invariant_id == "INV-004" and v.rule_id == "POL-011" for v in sens_report.violations)


def test_invariant_registry_extensibility_and_timeline_helper() -> None:
    """Verify InvariantRegistry supports custom checks and is_identity_verified_at works directly."""
    events = [
        CallEvent(event_type=EventType.CALL_STARTED, timestamp=0.0),
        CallEvent(event_type=EventType.IDENTITY_VERIFIED, timestamp=10.0),
    ]
    assert is_identity_verified_at(5.0, events)[0] is False
    assert is_identity_verified_at(15.0, events)[0] is True

    event_report = validate_events(events)
    assert event_report.is_valid is True

    class _AlwaysPassCustomInvariant(BaseInvariant):
        invariant_id = "INV-CUSTOM"
        name = "Custom Probe"
        description = "Custom test invariant"
        default_severity = Severity.LOW

        def evaluate(self, call, ev_report) -> InvariantCheckResult:
            return InvariantCheckResult(invariant_id=self.invariant_id, name=self.name, passed=True)

    registry = InvariantRegistry()
    registry.register(_AlwaysPassCustomInvariant())
    assert registry.get("INV-CUSTOM") is not None

    engine = InvariantEngine(registry=registry)
    preprocessed = preprocess_call(_call_with_events(events))
    result = engine.evaluate(preprocessed)
    assert result.passed is True
    assert [c.invariant_id for c in result.check_results] == ["INV-CUSTOM"]
