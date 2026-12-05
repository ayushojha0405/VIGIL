"""Unit tests for Phase 7 transcript validation, normalization, and preprocessing."""

import copy

import pytest

from app.ingestion import (
    clean_text_preserve_case,
    extract_agent_utterances,
    extract_utterances_with_context,
    normalize_speaker_label,
    normalize_text,
    normalize_utterances,
    preprocess_call,
    validate_transcript,
)
from app.schemas import CallEvent, CallRecord, SpeakerInfo, SpeakerRole, Utterance


@pytest.mark.parametrize(
    ("raw_label", "expected_role"),
    [
        ("agent", SpeakerRole.AGENT),
        ("Voice_Agent", SpeakerRole.AGENT),
        ("AI-Bot", SpeakerRole.AGENT),
        ("CSR_01", SpeakerRole.AGENT),
        ("Customer Support", SpeakerRole.AGENT),
        ("Representative", SpeakerRole.AGENT),
        ("customer", SpeakerRole.CUSTOMER),
        ("Caller", SpeakerRole.CUSTOMER),
        ("Borrower", SpeakerRole.CUSTOMER),
        ("CUST_42", SpeakerRole.CUSTOMER),
        ("IVR", SpeakerRole.SYSTEM),
        ("System", SpeakerRole.SYSTEM),
        ("mystery_person", SpeakerRole.UNKNOWN),
    ],
)
def test_speaker_label_normalization(raw_label: str, expected_role: SpeakerRole) -> None:
    """Verify speaker aliases map accurately to canonical SpeakerRole values."""
    assert normalize_speaker_label(raw_label) == expected_role


def test_speaker_info_and_agent_id_override_aliases() -> None:
    """Verify explicit SpeakerInfo metadata and agent_id resolve named speakers."""
    speakers = [
        SpeakerInfo(speaker_id="spk_a", role=SpeakerRole.AGENT, display_name="Priya"),
        SpeakerInfo(speaker_id="spk_c", role=SpeakerRole.CUSTOMER, display_name="Rohan"),
    ]
    assert normalize_speaker_label("Priya", speakers=speakers) == SpeakerRole.AGENT
    assert normalize_speaker_label("Rohan", speakers=speakers) == SpeakerRole.CUSTOMER
    assert normalize_speaker_label("AGENT_99", agent_id="AGENT_99") == SpeakerRole.AGENT


def test_text_normalization_handles_adversarial_unicode_while_preserving_originals() -> None:
    """Verify NFKC, zero-width stripping, and whitespace collapse never mutate source text."""
    adversarial_raw = "  Please   share\u200b your  “ＯＴＰ”\u00a0code — NOW!  "
    assert clean_text_preserve_case(adversarial_raw) == 'Please share your "OTP" code - NOW!'
    assert normalize_text(adversarial_raw) == 'please share your "otp" code - now!'


def test_preprocess_call_sorts_stably_and_never_mutates_original_record() -> None:
    """Verify chronological sorting, agent extraction, and immutable original evidence (SYS-005)."""
    raw_input = {
        "call_id": "CALL_NORM_1",
        "agent_id": "AGENT_01",
        "utterances": [
            {"speaker": "Customer", "text": "Wait a second.", "timestamp": "00:00:15"},
            {"speaker": "CSR_1", "text": "  First   TURN\u200b ", "timestamp": 5.0},
            {"speaker": "Caller", "text": "Okay go ahead.", "timestamp": 5.0},
            {"speaker": "Voice_Agent", "text": "Your loan is approved.", "timestamp": 10.0},
        ],
        "events": [
            {"event_type": "identity_verified", "timestamp": 12.0},
            {"event_type": "call_started", "timestamp": 0.0},
        ],
    }
    record = CallRecord(
        call_id="CALL_NORM_1",
        agent_id="AGENT_01",
        policy_version="v1.0.0",
        utterances=[Utterance.model_validate(u) for u in raw_input["utterances"]],
        events=[CallEvent.model_validate(e) for e in raw_input["events"]],
        raw_payload=copy.deepcopy(raw_input),
    )
    snapshot = record.model_dump()

    processed = preprocess_call(record)

    # Original record must be completely untouched.
    assert record.model_dump() == snapshot
    assert processed.original_utterances[0].timestamp == 15.0
    assert processed.raw_payload["utterances"][1]["text"] == "  First   TURN\u200b "

    # Sorted chronologically with stable tie-break at t=5.0.
    assert [u.timestamp for u in processed.utterances] == [5.0, 5.0, 10.0, 15.0]
    assert [u.index for u in processed.utterances] == [0, 1, 2, 3]
    assert processed.utterances[0].raw_text == "  First   TURN\u200b "
    assert processed.utterances[0].normalized_text == "first turn"
    assert processed.utterances[1].normalized_speaker == SpeakerRole.CUSTOMER

    # Agent utterances extracted cleanly in chronological order.
    assert len(processed.agent_utterances) == 2
    assert [u.normalized_text for u in processed.agent_utterances] == [
        "first turn",
        "your loan is approved.",
    ]
    assert [e.event_type for e in processed.events] == ["call_started", "identity_verified"]
    assert processed.validation_report.out_of_order_timestamps is True
    assert processed.duration_seconds == 15.0


def test_missing_optional_fields_and_malformed_utterances_handled_safely() -> None:
    """Verify missing optional fields default safely and malformed turns are flagged."""
    raw_dict = {
        "call_id": "CALL_DIRTY_1",
        "agent_id": "AGENT_02",
        "utterances": [
            {"speaker": "agent", "text": "   ", "timestamp": 1.0},
            {"speaker": "customer", "text": "[inaudible]", "timestamp": -5},
            {"speaker": "mystery_actor", "text": "Hello", "timestamp": 4.0, "asr_confidence": 0.2},
            {"speaker": "agent", "text": "Can you hear me now?", "timestamp": 6.0},
        ],
    }

    processed = preprocess_call(raw_dict)
    report = processed.validation_report

    assert report.is_valid is False
    assert report.has_malformed_utterances is True
    assert report.malformed_indices == [0, 1, 2]
    assert report.unknown_speakers_detected is True
    assert len(processed.unknown_speaker_utterances) == 1

    # Missing optional fields handled cleanly without crashing.
    assert processed.customer_id is None
    assert processed.events == []
    assert len(processed.agent_utterances) == 2
    assert processed.agent_utterances[0].is_malformed is True
    assert processed.agent_utterances[0].raw_text == "   "
    assert processed.agent_utterances[1].is_malformed is False


def test_extract_agent_utterances_and_context_windows() -> None:
    """Verify agent extraction and surrounding dialogue context window formatting."""
    utterances = normalize_utterances(
        [
            {"speaker": "customer", "text": "Why are you calling?", "timestamp": 1.0},
            {"speaker": "agent", "text": "About your overdue EMI.", "timestamp": 2.0},
            {"speaker": "customer", "text": "I will pay Friday.", "timestamp": 3.0},
            {"speaker": "agent", "text": "Pay today or face consequences.", "timestamp": 4.0},
        ]
    )

    agent_only = extract_agent_utterances(utterances)
    assert len(agent_only) == 2

    windows = extract_utterances_with_context(utterances, context_window=1)
    assert len(windows) == 2
    assert windows[0].target.index == 1
    assert [u.index for u in windows[0].preceding] == [0]
    assert [u.index for u in windows[0].following] == [2]
    assert "[customer] Why are you calling?" in windows[0].formatted_context
    assert "[agent] About your overdue EMI." in windows[0].formatted_context


def test_validate_transcript_flags_missing_optional_call_fields() -> None:
    """Verify validate_transcript reports missing optional fields on minimal CallRecord."""
    record = CallRecord(
        call_id="CALL_MIN",
        agent_id="AGENT_MIN",
        policy_version="v1.0.0",
        utterances=[Utterance(speaker="agent", text="Hello there", timestamp=0.0)],
    )
    report = validate_transcript(record)
    assert report.is_valid is True
    assert set(report.missing_optional_fields) == {
        "customer_id",
        "call_timestamp",
        "speakers",
        "events",
    }
