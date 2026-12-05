"""Unit tests for Phase 5 Pydantic transcript, event, call, and audit schemas."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas import (
    AuditResult,
    CallEvent,
    CallIngestRequest,
    CallIngestResponse,
    CallRecord,
    CallStatus,
    ComplianceCategory,
    DetectionMethod,
    EventType,
    HumanReviewRecord,
    NormalizedUtterance,
    Severity,
    SpeakerInfo,
    SpeakerRole,
    Transcript,
    Utterance,
    Verdict,
    Violation,
)


def test_utterance_parses_numeric_and_duration_timestamps() -> None:
    """Verify Utterance accepts float, int, MM:SS, and HH:MM:SS timestamps."""
    u1 = Utterance(speaker="agent", text="Hello", timestamp=5)
    u2 = Utterance(speaker="customer", text="Hi there", timestamp="00:00:09")
    u3 = Utterance(speaker="agent", text="Checking now", timestamp="01:15.5", end_timestamp="01:20")
    u4 = Utterance(speaker="agent", text="  Keep exact spacing  ", timestamp="01:02:03.25")

    assert u1.timestamp == 5.0
    assert u2.timestamp == 9.0
    assert u3.timestamp == 75.5
    assert u3.end_timestamp == 80.0
    assert u4.timestamp == 3723.25
    assert u4.text == "  Keep exact spacing  "


@pytest.mark.parametrize(
    "bad_timestamp",
    [-1, -0.01, True, False, "", "   ", "abc", "00:60:00", "01:75", "1:2:3:4", float("nan"), float("inf")],
)
def test_utterance_rejects_invalid_timestamps(bad_timestamp: object) -> None:
    """Verify invalid, boolean, negative, NaN/Inf, or out-of-range timestamps fail."""
    with pytest.raises(ValidationError):
        Utterance(speaker="agent", text="Hello", timestamp=bad_timestamp)  # type: ignore[arg-type]


def test_utterance_rejects_blank_fields_and_invalid_window() -> None:
    """Verify blank speaker/text and inverted end_timestamp are rejected."""
    with pytest.raises(ValidationError):
        Utterance(speaker="   ", text="Hello", timestamp=1.0)

    with pytest.raises(ValidationError):
        Utterance(speaker="agent", text="   ", timestamp=1.0)

    with pytest.raises(ValidationError):
        Utterance(speaker="agent", text="Hello", timestamp=10.0, end_timestamp=5.0)


def test_transcript_and_normalized_utterance() -> None:
    """Verify Transcript computes duration and rejects empty utterance lists."""
    with pytest.raises(ValidationError):
        Transcript(utterances=[])

    transcript = Transcript(
        speakers=[SpeakerInfo(speaker_id="spk-1", role=SpeakerRole.AGENT, display_name="Agent A")],
        utterances=[
            Utterance(speaker="Agent A", text="Good morning.", timestamp=0.0, end_timestamp=3.5),
            Utterance(speaker="Caller", text="Hello.", timestamp=4.0),
        ],
    )
    assert transcript.computed_duration_seconds == 4.0

    norm = NormalizedUtterance(
        index=0,
        speaker="Agent A",
        text="Good morning.",
        timestamp=0.0,
        normalized_speaker=SpeakerRole.AGENT,
        normalized_text="good morning.",
        raw_speaker="Agent A",
        raw_text="Good morning.",
    )
    assert norm.normalized_speaker == SpeakerRole.AGENT


def test_call_event_normalizes_standard_and_custom_types() -> None:
    """Verify CallEvent canonicalizes standard EventType names and allows custom events."""
    ev_std = CallEvent(event_type="IDENTITY_VERIFIED", timestamp="00:00:15")
    assert ev_std.event_type == EventType.IDENTITY_VERIFIED
    assert ev_std.timestamp == 15.0
    assert ev_std.is_standard_event is True

    ev_custom = CallEvent(event_type="Consent Captured", timestamp=20.0, source="CRM")
    assert ev_custom.event_type == "consent_captured"
    assert ev_custom.source == "crm"
    assert ev_custom.is_standard_event is False

    with pytest.raises(ValidationError):
        CallEvent(event_type="   ", timestamp=1.0)


def test_call_ingest_request_supports_context_example_and_nested_transcript() -> None:
    """Verify CallIngestRequest parses the reference JSON payload and nested transcripts."""
    reference_payload = {
        "call_id": "CALL_001",
        "agent_id": "AGENT_01",
        "utterances": [
            {
                "speaker": "agent",
                "timestamp": "00:00:05",
                "text": "Your loan amount is Rs. 5 lakh.",
            },
            {
                "speaker": "customer",
                "timestamp": "00:00:09",
                "text": "I have not verified my identity yet.",
            },
        ],
        "events": [
            {
                "event_type": "identity_verified",
                "timestamp": "00:00:15",
            }
        ],
        "metadata": {"call_type": "collections", "campaign": "q4_recovery"},
    }
    req = CallIngestRequest.model_validate(reference_payload)
    assert req.call_id == "CALL_001"
    assert req.utterances[0].timestamp == 5.0
    assert req.events[0].timestamp == 15.0
    assert req.metadata.call_type == "collections"
    assert req.metadata.model_extra == {"campaign": "q4_recovery"}

    nested_req = CallIngestRequest.model_validate(
        {
            "call_id": "CALL_002",
            "agent_id": "AGENT_02",
            "transcript": {
                "utterances": [{"speaker": "agent", "text": "Hello", "timestamp": 0.0}]
            },
        }
    )
    assert len(nested_req.utterances) == 1

    record = CallRecord(
        call_id=req.call_id,
        agent_id=req.agent_id,
        policy_version=req.policy_version,
        utterances=req.utterances,
        events=req.events,
        raw_payload=reference_payload,
    )
    assert record.status == CallStatus.INGESTED
    assert record.raw_payload["utterances"][0]["timestamp"] == "00:00:05"

    resp = CallIngestResponse(
        call_id=record.call_id,
        policy_version=record.policy_version,
        status=record.status,
        utterance_count=len(record.utterances),
        event_count=len(record.events),
        ingested_at=record.ingested_at,
        message="Call ingested",
    )
    assert resp.utterance_count == 2


def test_audit_result_enforces_sys_002_and_preserves_machine_verdict() -> None:
    """Verify FAIL verdicts require violation evidence (SYS-002) and preserve machine verdicts."""
    now = datetime.now(timezone.utc)

    passed = AuditResult(
        audit_id="AUD_001",
        call_id="CALL_000",
        verdict=Verdict.PASS,
        original_machine_verdict=Verdict.PASS,
        policy_version="v1.0.0",
        model_version="none",
        audit_timestamp=now,
    )
    assert passed.verdict == Verdict.PASS

    with pytest.raises(ValidationError, match="SYS-002"):
        AuditResult(
            audit_id="AUD_BAD",
            call_id="CALL_BAD",
            verdict=Verdict.FAIL,
            original_machine_verdict=Verdict.FAIL,
            violations=[],
            policy_version="v1.0.0",
            model_version="none",
        )

    violation = Violation(
        rule_id="POL-001",
        invariant_id="INV-001",
        category=ComplianceCategory.PRIVACY_DISCLOSURE,
        severity=Severity.CRITICAL,
        detection_method=DetectionMethod.HYBRID,
        utterance_index=0,
        speaker="agent",
        timestamp=5.0,
        evidence_text="Your loan amount is Rs. 5 lakh.",
        confidence=1.0,
        explanation="Loan amount disclosed at 5.0s before identity_verified at 15.0s.",
    )
    failed = AuditResult(
        audit_id="AUD_002",
        call_id="CALL_001",
        verdict=Verdict.FAIL,
        original_machine_verdict=Verdict.FAIL,
        violations=[violation],
        policy_version="v1.0.0",
        model_version="none",
    )
    assert failed.violations[0].invariant_id == "INV-001"

    reviewed = AuditResult(
        audit_id="AUD_003",
        call_id="CALL_003",
        verdict=Verdict.PASS,
        original_machine_verdict=Verdict.REVIEW,
        review_reasons=["Borderline semantic confidence 0.52"],
        human_reviews=[
            HumanReviewRecord(
                reviewer_id="rev_01",
                decision=Verdict.PASS,
                comments="Verified false positive in context.",
            )
        ],
        policy_version="v1.0.0",
        model_version="deberta-v3-base",
    )
    assert reviewed.original_machine_verdict == Verdict.REVIEW
    assert reviewed.verdict == Verdict.PASS
