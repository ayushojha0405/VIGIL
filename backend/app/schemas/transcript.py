"""Pydantic models for speakers, utterances, and structured transcripts."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from ._validators import parse_timestamp_seconds, validate_non_blank_str


class SpeakerRole(StrEnum):
    """Canonical speaker roles recognized by the auditing pipeline."""

    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class SpeakerInfo(BaseModel):
    """Metadata describing a participant in a call transcript."""

    speaker_id: str
    role: SpeakerRole = SpeakerRole.UNKNOWN
    display_name: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("speaker_id", mode="before")
    @classmethod
    def _validate_speaker_id(cls, value: Any) -> str:
        return validate_non_blank_str(value, field_name="speaker_id")

    @field_validator("display_name", mode="before")
    @classmethod
    def _validate_display_name(cls, value: Any) -> str | None:
        if value is None:
            return None
        return validate_non_blank_str(value, field_name="display_name")


class Utterance(BaseModel):
    """Single spoken or system turn inside a call transcript."""

    speaker: str
    text: str
    timestamp: float
    end_timestamp: float | None = None
    utterance_id: str | None = None
    speaker_id: str | None = None
    asr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("speaker", mode="before")
    @classmethod
    def _validate_speaker(cls, value: Any) -> str:
        return validate_non_blank_str(value, field_name="speaker")

    @field_validator("text", mode="before")
    @classmethod
    def _validate_text(cls, value: Any) -> str:
        # Keep original text verbatim (SYS-005) while rejecting blank utterances.
        return validate_non_blank_str(value, field_name="text", strip=False)

    @field_validator("timestamp", mode="before")
    @classmethod
    def _validate_timestamp(cls, value: Any) -> float:
        return parse_timestamp_seconds(value)

    @field_validator("end_timestamp", mode="before")
    @classmethod
    def _validate_end_timestamp(cls, value: Any) -> float | None:
        if value is None:
            return None
        return parse_timestamp_seconds(value)

    @model_validator(mode="after")
    def _validate_time_window(self) -> "Utterance":
        if self.end_timestamp is not None and self.end_timestamp < self.timestamp:
            raise ValueError("end_timestamp must be greater than or equal to timestamp")
        return self


class NormalizedUtterance(Utterance):
    """Standardized utterance derived from raw evidence without mutating originals."""

    index: int = Field(ge=0)
    normalized_speaker: SpeakerRole
    normalized_text: str
    raw_speaker: str
    raw_text: str
    is_malformed: bool = False
    anomaly_notes: list[str] = Field(default_factory=list)


class Transcript(BaseModel):
    """Structured call transcript container with speakers and utterances."""

    utterances: list[Utterance] = Field(min_length=1)
    speakers: list[SpeakerInfo] = Field(default_factory=list)
    language: str = "en"
    duration_seconds: float | None = None

    @field_validator("language", mode="before")
    @classmethod
    def _validate_language(cls, value: Any) -> str:
        return validate_non_blank_str(value, field_name="language").lower()

    @field_validator("duration_seconds", mode="before")
    @classmethod
    def _validate_duration(cls, value: Any) -> float | None:
        if value is None:
            return None
        return parse_timestamp_seconds(value)

    @property
    def computed_duration_seconds(self) -> float:
        """Return explicit duration if supplied, otherwise derive from latest timestamp."""
        if self.duration_seconds is not None:
            return self.duration_seconds
        return max(u.end_timestamp if u.end_timestamp is not None else u.timestamp for u in self.utterances)
