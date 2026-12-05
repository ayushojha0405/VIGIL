"""Pydantic models for operational call events and event validation issues."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ._validators import parse_timestamp_seconds, validate_non_blank_str


class EventType(StrEnum):
    """Standardized operational event types tracked during voice-agent interactions."""

    CALL_STARTED = "call_started"
    IDENTITY_VERIFICATION_INITIATED = "identity_verification_initiated"
    IDENTITY_VERIFIED = "identity_verified"
    IDENTITY_VERIFICATION_FAILED = "identity_verification_failed"
    ACCOUNT_DETAILS_DISCLOSED = "account_details_disclosed"
    CALL_RECORDING_DISCLOSED = "call_recording_disclosed"
    MANDATORY_DISCLOSURE_DELIVERED = "mandatory_disclosure_delivered"
    PAYMENT_COMMITMENT_RECORDED = "payment_commitment_recorded"
    AUTHORIZED_SETTLEMENT_APPROVED = "authorized_settlement_approved"
    CALL_TRANSFERRED = "call_transferred"
    CALL_ENDED = "call_ended"


_CANONICAL_EVENT_VALUES = {member.value for member in EventType}


class CallEvent(BaseModel):
    """Structured operational event emitted by telephony, IVR, or CRM systems."""

    event_type: str
    timestamp: float
    event_id: str | None = None
    source: str = "voice_platform"
    verified: bool | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_type", mode="before")
    @classmethod
    def _validate_event_type(cls, value: Any) -> str:
        raw = validate_non_blank_str(value, field_name="event_type")
        normalized = raw.lower().replace(" ", "_").replace("-", "_")
        if normalized in _CANONICAL_EVENT_VALUES:
            return normalized
        return normalized

    @field_validator("timestamp", mode="before")
    @classmethod
    def _validate_timestamp(cls, value: Any) -> float:
        return parse_timestamp_seconds(value)

    @field_validator("source", mode="before")
    @classmethod
    def _validate_source(cls, value: Any) -> str:
        return validate_non_blank_str(value, field_name="source").lower()

    @property
    def is_standard_event(self) -> bool:
        """Return True if event_type matches a known EventType member."""
        return self.event_type in _CANONICAL_EVENT_VALUES


class EventValidationIssue(BaseModel):
    """Structured anomaly detected while checking event sequencing invariants."""

    invariant_id: str
    issue_type: str
    severity: str
    message: str
    event_types: list[str] = Field(default_factory=list)
    timestamps: list[float] = Field(default_factory=list)
