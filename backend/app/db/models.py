"""SQLAlchemy ORM models for persistent calls, events, violations, audits, and reviews."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, JSONType


def utcnow() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class CallModel(Base):
    """Persistent ingested voice call record preserving exact raw transcript evidence (SYS-005)."""

    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("call_id", "policy_version", name="uq_calls_call_policy"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    call_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ingested", index=True)
    payload_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    speakers_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    utterances: Mapped[list[CallUtteranceModel]] = relationship(
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="CallUtteranceModel.sequence_index",
    )
    events: Mapped[list[CallEventModel]] = relationship(
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="CallEventModel.sequence_index",
    )
    audit_results: Mapped[list[AuditResultModel]] = relationship(
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="AuditResultModel.audit_timestamp",
    )


class CallUtteranceModel(Base):
    """Normalized/submitted utterance rows linked to an ingested call."""

    __tablename__ = "call_utterances"
    __table_args__ = (
        UniqueConstraint("call_pk_id", "sequence_index", name="uq_call_utterances_seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_pk_id: Mapped[int] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[float] = mapped_column(Float, nullable=False)
    end_timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    utterance_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    speaker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    asr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    call: Mapped[CallModel] = relationship(back_populates="utterances")


class CallEventModel(Base):
    """Operational telemetry events attached to an ingested call."""

    __tablename__ = "call_events"
    __table_args__ = (
        UniqueConstraint("call_pk_id", "sequence_index", name="uq_call_events_seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_pk_id: Mapped[int] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    timestamp: Mapped[float] = mapped_column(Float, nullable=False)
    event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="voice_platform")
    verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    call: Mapped[CallModel] = relationship(back_populates="events")


class AuditResultModel(Base):
    """Persistent hybrid audit verdict keyed uniquely per (call_id, policy_version) (SYS-003/004)."""

    __tablename__ = "audit_results"
    __table_args__ = (
        UniqueConstraint("call_id", "policy_version", name="uq_audit_results_call_policy"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_pk_id: Mapped[int | None] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), nullable=True, index=True
    )
    audit_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    agent_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    original_machine_verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    review_reasons_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    audit_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    processing_time_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    call: Mapped[CallModel | None] = relationship(back_populates="audit_results")
    violations: Mapped[list[ViolationModel]] = relationship(
        back_populates="audit_result",
        cascade="all, delete-orphan",
        order_by="ViolationModel.sequence_index",
    )
    event_issues: Mapped[list[EventIssueModel]] = relationship(
        back_populates="audit_result",
        cascade="all, delete-orphan",
        order_by="EventIssueModel.sequence_index",
    )
    semantic_predictions: Mapped[list[SemanticPredictionModel]] = relationship(
        back_populates="audit_result",
        cascade="all, delete-orphan",
        order_by="SemanticPredictionModel.sequence_index",
    )
    human_reviews: Mapped[list[HumanReviewModel]] = relationship(
        back_populates="audit_result",
        cascade="all, delete-orphan",
        order_by="HumanReviewModel.sequence_index",
    )


class ViolationModel(Base):
    """Structured compliance violation evidence record linked to an AuditResult."""

    __tablename__ = "violations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_pk_id: Mapped[int] = mapped_column(
        ForeignKey("audit_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invariant_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    detection_method: Mapped[str] = mapped_column(String(32), nullable=False)
    utterance_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    speaker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    audit_result: Mapped[AuditResultModel] = relationship(back_populates="violations")


class EventIssueModel(Base):
    """Operational event validation anomaly persisted alongside an AuditResult."""

    __tablename__ = "event_issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_pk_id: Mapped[int] = mapped_column(
        ForeignKey("audit_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    invariant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    issue_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    event_types_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    timestamps_json: Mapped[list[float]] = mapped_column(JSONType, nullable=False, default=list)

    audit_result: Mapped[AuditResultModel] = relationship(back_populates="event_issues")


class SemanticPredictionModel(Base):
    """Per-utterance calibrated ML classification prediction persisted for audit traceability."""

    __tablename__ = "semantic_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_pk_id: Mapped[int] = mapped_column(
        ForeignKey("audit_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    utterance_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(64), nullable=False)
    timestamp: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    predicted_label: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    probabilities_json: Mapped[dict[str, float]] = mapped_column(JSONType, nullable=False, default=dict)
    requires_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    audit_result: Mapped[AuditResultModel] = relationship(back_populates="semantic_predictions")


class HumanReviewModel(Base):
    """Immutable human adjudication entry appended alongside original machine verdict (SYS-008)."""

    __tablename__ = "human_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_pk_id: Mapped[int] = mapped_column(
        ForeignKey("audit_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    audit_result: Mapped[AuditResultModel] = relationship(back_populates="human_reviews")
