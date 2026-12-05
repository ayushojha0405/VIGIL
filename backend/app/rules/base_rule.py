"""Base contracts and shared helpers for deterministic compliance rules."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from ..ingestion.preprocessing import PreprocessedCall
from ..invariants.event_validator import EventValidationReport
from ..schemas.audit_result import (
    ComplianceCategory,
    DetectionMethod,
    Severity,
    Violation,
)
from ..schemas.transcript import NormalizedUtterance


class RuleContext(BaseModel):
    """Shared read-only evaluation context passed to all compliance rules."""

    call: PreprocessedCall
    event_report: EventValidationReport


class RuleEvaluationResult(BaseModel):
    """Outcome emitted by a single deterministic compliance rule."""

    rule_id: str
    invariant_id: str | None = None
    name: str
    passed: bool
    requires_review: bool = False
    violations: list[Violation] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)


class BaseComplianceRule(ABC):
    """Abstract base class for deterministic compliance policy checks."""

    rule_id: str
    invariant_id: str | None = None
    name: str
    description: str
    category: ComplianceCategory
    severity: Severity
    detection_method: DetectionMethod = DetectionMethod.DETERMINISTIC

    @abstractmethod
    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        """Evaluate the rule against preprocessed utterances and verified events."""

    def make_violation(
        self,
        *,
        explanation: str,
        utterance: NormalizedUtterance | None = None,
        evidence_text: str | None = None,
        timestamp: float | None = None,
        speaker: str | None = None,
        severity: Severity | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Violation:
        """Construct a standardized Violation object preserving raw utterance evidence."""
        resolved_evidence = (
            evidence_text
            if evidence_text is not None
            else (utterance.raw_text if utterance is not None else self.description)
        )
        resolved_speaker = (
            speaker
            if speaker is not None
            else (utterance.raw_speaker if utterance is not None else "system")
        )
        resolved_timestamp = (
            timestamp
            if timestamp is not None
            else (utterance.timestamp if utterance is not None else None)
        )
        return Violation(
            rule_id=self.rule_id,
            invariant_id=self.invariant_id,
            category=self.category,
            severity=severity or self.severity,
            detection_method=self.detection_method,
            utterance_index=utterance.index if utterance is not None else None,
            speaker=resolved_speaker,
            timestamp=resolved_timestamp,
            evidence_text=resolved_evidence,
            confidence=1.0,
            explanation=explanation,
            metadata=metadata or {},
        )

    def build_result(
        self,
        *,
        violations: list[Violation] | None = None,
        requires_review: bool = False,
        review_reasons: list[str] | None = None,
    ) -> RuleEvaluationResult:
        """Create a standardized RuleEvaluationResult from findings."""
        found_violations = violations or []
        reasons = review_reasons or []
        return RuleEvaluationResult(
            rule_id=self.rule_id,
            invariant_id=self.invariant_id,
            name=self.name,
            passed=not found_violations and not requires_review,
            requires_review=requires_review,
            violations=found_violations,
            review_reasons=reasons,
        )
