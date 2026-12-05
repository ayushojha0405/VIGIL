"""Pydantic models for call metadata, ingestion requests, and stored call records."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ._validators import validate_non_blank_str
from .events import CallEvent
from .transcript import SpeakerInfo, Utterance


class CallStatus(StrEnum):
    """Lifecycle status of an ingested call within VIGIL."""

    INGESTED = "ingested"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class CallMetadata(BaseModel):
    """Operational context attached to an audited call."""

    model_config = ConfigDict(extra="allow")

    channel: str = "voice"
    call_direction: Literal["inbound", "outbound", "unknown"] = "unknown"
    language: str = "en"
    region: str | None = None
    queue: str | None = None
    is_transfer: bool = False
    call_type: str = "general"

    @field_validator("channel", "language", "call_type", mode="before")
    @classmethod
    def _validate_non_blank_labels(cls, value: Any, info: Any) -> str:
        return validate_non_blank_str(value, field_name=info.field_name).lower()


class CallIngestRequest(BaseModel):
    """API request payload for submitting a structured call transcript for auditing."""

    call_id: str = Field(max_length=128)
    agent_id: str = Field(max_length=128)
    customer_id: str | None = Field(default=None, max_length=128)
    call_timestamp: datetime | None = None
    policy_version: str = "v1.0.0"
    metadata: CallMetadata = Field(default_factory=CallMetadata)
    speakers: list[SpeakerInfo] = Field(default_factory=list)
    utterances: list[Utterance] = Field(min_length=1)
    events: list[CallEvent] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _unwrap_nested_transcript(cls, data: Any) -> Any:
        """Allow optional nested `transcript` object while normalizing to top-level utterances."""
        if not isinstance(data, dict):
            return data
        payload = dict(data)
        nested = payload.pop("transcript", None)
        if isinstance(nested, dict):
            if "utterances" not in payload and "utterances" in nested:
                payload["utterances"] = nested["utterances"]
            if "speakers" not in payload and "speakers" in nested:
                payload["speakers"] = nested["speakers"]
        return payload

    @field_validator("call_id", "agent_id", "policy_version", mode="before")
    @classmethod
    def _validate_required_ids(cls, value: Any, info: Any) -> str:
        return validate_non_blank_str(value, field_name=info.field_name)

    @field_validator("customer_id", mode="before")
    @classmethod
    def _validate_optional_customer_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        return validate_non_blank_str(value, field_name="customer_id")


class CallRecord(BaseModel):
    """Canonical stored call record preserving raw input alongside parsed models."""

    call_id: str
    agent_id: str
    customer_id: str | None = None
    call_timestamp: datetime | None = None
    policy_version: str
    metadata: CallMetadata = Field(default_factory=CallMetadata)
    speakers: list[SpeakerInfo] = Field(default_factory=list)
    utterances: list[Utterance] = Field(min_length=1)
    events: list[CallEvent] = Field(default_factory=list)
    status: CallStatus = CallStatus.INGESTED
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload_hash: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class CallIngestResponse(BaseModel):
    """Response returned by the transcript ingestion endpoint."""

    call_id: str
    policy_version: str
    status: CallStatus
    duplicate: bool = False
    utterance_count: int = Field(ge=1)
    event_count: int = Field(ge=0)
    ingested_at: datetime
    message: str


class CallListResponse(BaseModel):
    """Paginated list of ingested call records."""

    items: list[CallRecord]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
