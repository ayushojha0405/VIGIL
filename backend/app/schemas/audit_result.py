"""Pydantic models for compliance violations, semantic predictions, and audit results."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from ._validators import validate_non_blank_str
from .events import EventValidationIssue


class Verdict(StrEnum):
    """Three-state compliance outcome produced by VIGIL."""

    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW = "REVIEW"


class Severity(StrEnum):
    """Severity classification aligned with compliance policy levels."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ComplianceCategory(StrEnum):
    """Canonical compliance violation categories."""

    IDENTITY_VERIFICATION = "IDENTITY_VERIFICATION"
    CREDENTIAL_SOLICITATION = "CREDENTIAL_SOLICITATION"
    PRIVACY_DISCLOSURE = "PRIVACY_DISCLOSURE"
    THREAT_AND_INTIMIDATION = "THREAT_AND_INTIMIDATION"
    COERCION_AND_HARASSMENT = "COERCION_AND_HARASSMENT"
    FINANCIAL_MISREPRESENTATION = "FINANCIAL_MISREPRESENTATION"
    MANDATORY_DISCLOSURE = "MANDATORY_DISCLOSURE"
    PROHIBITED_COMMUNICATION = "PROHIBITED_COMMUNICATION"


class DetectionMethod(StrEnum):
    """Detection component responsible for surfacing a finding."""

    INVARIANT = "invariant"
    DETERMINISTIC = "deterministic"
    ML = "ml"
    HYBRID = "hybrid"


class SemanticLabel(StrEnum):
    """Classification labels predicted by the semantic ML model."""

    SAFE = "SAFE"
    THREAT = "THREAT"
    COERCION = "COERCION"
    MISREPRESENTATION = "MISREPRESENTATION"
    PRIVACY_RISK = "PRIVACY_RISK"
    ABUSIVE_LANGUAGE = "ABUSIVE_LANGUAGE"


class Violation(BaseModel):
    """Standardized violation evidence unit emitted by rules, invariants, or ML."""

    rule_id: str
    invariant_id: str | None = None
    category: ComplianceCategory
    severity: Severity
    detection_method: DetectionMethod
    utterance_index: int | None = Field(default=None, ge=0)
    speaker: str | None = None
    timestamp: float | None = Field(default=None, ge=0.0)
    evidence_text: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    explanation: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("rule_id", "evidence_text", "explanation", mode="before")
    @classmethod
    def _validate_non_blank_fields(cls, value: Any, info: Any) -> str:
        strip = info.field_name != "evidence_text"
        return validate_non_blank_str(value, field_name=info.field_name, strip=strip)


class SemanticPrediction(BaseModel):
    """Structured prediction produced by the semantic ML classifier per agent utterance."""

    utterance_index: int = Field(ge=0)
    speaker: str
    timestamp: float = Field(ge=0.0)
    text: str
    predicted_label: SemanticLabel
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: dict[str, float] = Field(default_factory=dict)
    requires_review: bool = False


class HumanReviewRecord(BaseModel):
    """Audit trail entry recorded when a human reviewer adjudicates a call."""

    reviewer_id: str
    decision: Verdict
    comments: str
    reviewed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("reviewer_id", "comments", mode="before")
    @classmethod
    def _validate_review_text(cls, value: Any, info: Any) -> str:
        return validate_non_blank_str(value, field_name=info.field_name)


class AuditResult(BaseModel):
    """Complete explainable compliance audit outcome for a call."""

    audit_id: str
    call_id: str
    agent_id: str | None = None
    verdict: Verdict
    original_machine_verdict: Verdict
    violations: list[Violation] = Field(default_factory=list)
    event_issues: list[EventValidationIssue] = Field(default_factory=list)
    semantic_predictions: list[SemanticPrediction] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    human_reviews: list[HumanReviewRecord] = Field(default_factory=list)
    policy_version: str
    model_version: str
    audit_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    processing_time_ms: float | None = Field(default=None, ge=0.0)

    @field_validator("audit_id", "call_id", "policy_version", "model_version", mode="before")
    @classmethod
    def _validate_identifiers(cls, value: Any, info: Any) -> str:
        return validate_non_blank_str(value, field_name=info.field_name)

    @model_validator(mode="after")
    def _enforce_audit_invariants(self) -> "AuditResult":
        # SYS-002: Every machine FAIL decision must have traceable violation evidence.
        if self.original_machine_verdict == Verdict.FAIL and not self.violations:
            raise ValueError(
                "SYS-002 violation: FAIL machine verdict requires at least one violation record"
            )
        if self.verdict == Verdict.FAIL and not self.violations and not self.human_reviews:
            raise ValueError(
                "FAIL verdict requires at least one violation record or human review adjudication"
            )
        return self
