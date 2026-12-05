"""Invariant verification engine evaluating structured event and ordering invariants."""

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

from ..ingestion.preprocessing import PreprocessedCall, preprocess_call
from ..schemas.audit_result import ComplianceCategory, DetectionMethod, Severity, Violation
from ..schemas.call import CallIngestRequest, CallRecord
from ..schemas.events import CallEvent, EventType, EventValidationIssue
from .event_validator import EventValidationReport, is_identity_verified_at, validate_events
from .invariant_registry import BaseInvariant, InvariantCheckResult, InvariantRegistry

_SENSITIVE_EVENT_TYPES = frozenset(
    {
        EventType.ACCOUNT_DETAILS_DISCLOSED.value,
        EventType.PAYMENT_COMMITMENT_RECORDED.value,
        EventType.AUTHORIZED_SETTLEMENT_APPROVED.value,
    }
)


class PreVerificationDisclosureInvariant(BaseInvariant):
    """INV-001: Account-related details must not be disclosed before successful identity verification."""

    invariant_id = "INV-001"
    name = "Pre-Verification Account Disclosure Prohibition"
    description = "Account-related information must not be disclosed before successful identity verification."
    default_severity = Severity.CRITICAL

    def evaluate(
        self,
        call: PreprocessedCall,
        event_report: EventValidationReport,
    ) -> InvariantCheckResult:
        violations: list[Violation] = []
        notes: list[str] = []
        requires_review = False

        disclosures = [
            ev
            for ev in event_report.events
            if ev.event_type == EventType.ACCOUNT_DETAILS_DISCLOSED.value
        ]
        for ev in disclosures:
            verified, reason = is_identity_verified_at(
                ev.timestamp,
                event_report.events,
                allow_equal_timestamp=False,
            )
            if verified:
                continue

            # Disambiguate simultaneous timestamp ties using original submitted event order.
            same_ts_verified = [
                orig_idx
                for orig_idx, orig_ev in enumerate(call.original_events)
                if orig_ev.event_type == EventType.IDENTITY_VERIFIED.value
                and orig_ev.verified is not False
                and orig_ev.timestamp == ev.timestamp
            ]
            same_ts_disclosed = [
                orig_idx
                for orig_idx, orig_ev in enumerate(call.original_events)
                if orig_ev.event_type == EventType.ACCOUNT_DETAILS_DISCLOSED.value
                and orig_ev.timestamp == ev.timestamp
            ]
            if (
                same_ts_verified
                and same_ts_disclosed
                and min(same_ts_verified) < min(same_ts_disclosed)
            ):
                requires_review = True
                notes.append(
                    f"identity_verified and account_details_disclosed share timestamp {ev.timestamp}s; routed for review."
                )
                continue

            violations.append(
                Violation(
                    rule_id="POL-001",
                    invariant_id=self.invariant_id,
                    category=ComplianceCategory.PRIVACY_DISCLOSURE,
                    severity=self.default_severity,
                    detection_method=DetectionMethod.INVARIANT,
                    speaker="system",
                    timestamp=ev.timestamp,
                    evidence_text=f"Operational event '{ev.event_type}' recorded at {ev.timestamp}s",
                    confidence=1.0,
                    explanation=(
                        f"{self.invariant_id} breach: account disclosure occurred at {ev.timestamp}s "
                        f"before verified identity ({reason})"
                    ),
                    metadata={
                        "event_type": ev.event_type,
                        "identity_verified_at": event_report.identity_verified_at,
                    },
                )
            )

        return InvariantCheckResult(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=not violations and not requires_review,
            requires_review=requires_review,
            violations=violations,
            notes=notes,
        )


class TimestampConsistencyInvariant(BaseInvariant):
    """INV-002: Events and utterances must have valid timestamps and consistent lifecycle boundaries."""

    invariant_id = "INV-002"
    name = "Timestamp Validity & Chronological Consistency"
    description = "All utterances and events must carry valid, non-negative, boundary-consistent timestamps."
    default_severity = Severity.HIGH

    _HARD_ISSUE_TYPES = frozenset(
        {
            "invalid_timestamp",
            "invalid_event_type",
            "malformed_event",
            "event_before_call_started",
            "event_after_call_ended",
        }
    )

    def evaluate(
        self,
        call: PreprocessedCall,
        event_report: EventValidationReport,
    ) -> InvariantCheckResult:
        violations: list[Violation] = []
        notes: list[str] = []
        requires_review = False

        inv2_issues = [iss for iss in event_report.issues if iss.invariant_id == self.invariant_id]
        for iss in inv2_issues:
            if iss.issue_type in self._HARD_ISSUE_TYPES:
                ts = iss.timestamps[0] if iss.timestamps else None
                violations.append(
                    Violation(
                        rule_id="POL-011",
                        invariant_id=self.invariant_id,
                        category=ComplianceCategory.IDENTITY_VERIFICATION,
                        severity=Severity.HIGH,
                        detection_method=DetectionMethod.INVARIANT,
                        speaker="system",
                        timestamp=ts,
                        evidence_text=iss.message,
                        confidence=1.0,
                        explanation=f"{self.invariant_id} breach ({iss.issue_type}): {iss.message}",
                        metadata={"issue_type": iss.issue_type, "event_types": iss.event_types},
                    )
                )
            else:
                requires_review = True
                notes.append(iss.message)

        if call.validation_report.out_of_order_timestamps:
            requires_review = True
            notes.append("Utterance timestamps arrived out of chronological order.")

        for idx, anomalies in call.validation_report.utterance_anomalies.items():
            timing_defects = [
                a
                for a in anomalies
                if a in {"invalid_or_missing_timestamp", "invalid_end_timestamp", "end_timestamp_before_start"}
            ]
            if timing_defects:
                violations.append(
                    Violation(
                        rule_id="POL-011",
                        invariant_id=self.invariant_id,
                        category=ComplianceCategory.IDENTITY_VERIFICATION,
                        severity=Severity.HIGH,
                        detection_method=DetectionMethod.INVARIANT,
                        utterance_index=idx,
                        speaker="system",
                        evidence_text=f"Utterance {idx} timing defects: {', '.join(timing_defects)}",
                        confidence=1.0,
                        explanation=f"{self.invariant_id} breach in utterance {idx}: {', '.join(timing_defects)}",
                        metadata={"anomalies": timing_defects},
                    )
                )

        return InvariantCheckResult(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=not violations and not requires_review,
            requires_review=requires_review,
            violations=violations,
            issues=inv2_issues,
            notes=notes,
        )


class EventIntegrityInvariant(BaseInvariant):
    """INV-003: Duplicate authoritative events and contradictory event sequences must be detected."""

    invariant_id = "INV-003"
    name = "Duplicate & Contradictory Event Integrity"
    description = "Duplicate authoritative events and mutually contradictory sequences must be surfaced."
    default_severity = Severity.HIGH

    _HARD_ISSUE_TYPES = frozenset(
        {
            "conflicting_event_flag",
            "conflicting_verification_same_timestamp",
            "conflicting_verification_sequence",
        }
    )

    def evaluate(
        self,
        call: PreprocessedCall,
        event_report: EventValidationReport,
    ) -> InvariantCheckResult:
        violations: list[Violation] = []
        notes: list[str] = []
        requires_review = False

        inv3_issues = [iss for iss in event_report.issues if iss.invariant_id == self.invariant_id]
        for iss in inv3_issues:
            is_hard = iss.issue_type in self._HARD_ISSUE_TYPES or iss.severity == "HIGH"
            if is_hard:
                ts = iss.timestamps[0] if iss.timestamps else None
                violations.append(
                    Violation(
                        rule_id="POL-011",
                        invariant_id=self.invariant_id,
                        category=ComplianceCategory.IDENTITY_VERIFICATION,
                        severity=Severity.HIGH,
                        detection_method=DetectionMethod.INVARIANT,
                        speaker="system",
                        timestamp=ts,
                        evidence_text=iss.message,
                        confidence=1.0,
                        explanation=f"{self.invariant_id} breach ({iss.issue_type}): {iss.message}",
                        metadata={"issue_type": iss.issue_type, "event_types": iss.event_types},
                    )
                )
            elif iss.severity == "MEDIUM":
                requires_review = True
                notes.append(iss.message)
            else:
                notes.append(iss.message)

        return InvariantCheckResult(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=not violations and not requires_review,
            requires_review=requires_review,
            violations=violations,
            issues=inv3_issues,
            notes=notes,
        )


class MissingVerificationEvidenceInvariant(BaseInvariant):
    """INV-004: Missing authoritative identity verification must never silently pass."""

    invariant_id = "INV-004"
    name = "Missing Verification Telemetry Guard"
    description = "Absence of authoritative identity verification event must be flagged and never assume PASS."
    default_severity = Severity.HIGH

    def evaluate(
        self,
        call: PreprocessedCall,
        event_report: EventValidationReport,
    ) -> InvariantCheckResult:
        violations: list[Violation] = []
        notes: list[str] = []
        requires_review = False

        inv4_issues = [iss for iss in event_report.issues if iss.invariant_id == self.invariant_id]
        if event_report.missing_verification_event:
            sensitive_non_disclosure = [
                ev
                for ev in event_report.events
                if ev.event_type in _SENSITIVE_EVENT_TYPES
                and ev.event_type != EventType.ACCOUNT_DETAILS_DISCLOSED.value
            ]
            for ev in sensitive_non_disclosure:
                violations.append(
                    Violation(
                        rule_id="POL-011",
                        invariant_id=self.invariant_id,
                        category=ComplianceCategory.IDENTITY_VERIFICATION,
                        severity=Severity.HIGH,
                        detection_method=DetectionMethod.INVARIANT,
                        speaker="system",
                        timestamp=ev.timestamp,
                        evidence_text=f"Sensitive event '{ev.event_type}' recorded without identity_verified",
                        confidence=1.0,
                        explanation=(
                            f"{self.invariant_id} breach: '{ev.event_type}' occurred at {ev.timestamp}s "
                            "without any authoritative identity_verified event."
                        ),
                        metadata={"event_type": ev.event_type},
                    )
                )

            if not sensitive_non_disclosure:
                requires_review = True
                notes.append(
                    "Authoritative identity_verified event is absent; cannot silently assume PASS."
                )

        return InvariantCheckResult(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=not violations and not requires_review,
            requires_review=requires_review,
            violations=violations,
            issues=inv4_issues,
            notes=notes,
        )


def build_default_invariant_registry() -> InvariantRegistry:
    """Create an InvariantRegistry populated with VIGIL's core event/sequence invariants."""
    registry = InvariantRegistry()
    registry.register(PreVerificationDisclosureInvariant())
    registry.register(TimestampConsistencyInvariant())
    registry.register(EventIntegrityInvariant())
    registry.register(MissingVerificationEvidenceInvariant())
    return registry


class InvariantEvaluationReport(BaseModel):
    """Aggregated outcome across event validation and all registered invariants."""

    call_id: str
    passed: bool
    requires_review: bool
    event_report: EventValidationReport
    violations: list[Violation] = Field(default_factory=list)
    event_issues: list[EventValidationIssue] = Field(default_factory=list)
    check_results: list[InvariantCheckResult] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)


class InvariantEngine:
    """Executes event validation and all registered invariant checks over a call."""

    def __init__(self, registry: InvariantRegistry | None = None) -> None:
        self._registry = registry or build_default_invariant_registry()

    @property
    def registry(self) -> InvariantRegistry:
        """Expose active invariant registry."""
        return self._registry

    def evaluate(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        raw_events: Sequence[CallEvent | Mapping[str, Any]] | None = None,
    ) -> InvariantEvaluationReport:
        """Verify event sequences and registered invariants without mutating source data."""
        preprocessed = source if isinstance(source, PreprocessedCall) else preprocess_call(source)
        events_to_validate: Sequence[CallEvent | Mapping[str, Any]]
        if raw_events is not None:
            events_to_validate = raw_events
        elif isinstance(source, Mapping) and isinstance(source.get("events"), list):
            events_to_validate = source["events"]
        else:
            events_to_validate = preprocessed.original_events

        event_report = validate_events(events_to_validate)

        violations: list[Violation] = []
        check_results: list[InvariantCheckResult] = []
        review_reasons: list[str] = []
        requires_review = event_report.requires_review

        for invariant in self._registry.list_invariants():
            result = invariant.evaluate(preprocessed, event_report)
            check_results.append(result)
            violations.extend(result.violations)
            if result.requires_review:
                requires_review = True
                review_reasons.extend(result.notes)

        # Deduplicate review notes preserving order.
        unique_reasons = list(dict.fromkeys(review_reasons))
        passed = len(violations) == 0 and not requires_review and event_report.is_valid

        return InvariantEvaluationReport(
            call_id=preprocessed.call_id,
            passed=passed,
            requires_review=requires_review,
            event_report=event_report,
            violations=violations,
            event_issues=event_report.issues,
            check_results=check_results,
            review_reasons=unique_reasons,
        )
