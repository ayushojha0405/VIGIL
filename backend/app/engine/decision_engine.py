"""Hybrid compliance decision synthesis combining invariants, rules, and semantic ML."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from ..ingestion.preprocessing import PreprocessedCall
from ..ml.inference import SemanticAuditOutput
from ..rules.rule_registry import DeterministicRuleAuditReport
from ..schemas.audit_result import (
    ComplianceCategory,
    DetectionMethod,
    SemanticLabel,
    SemanticPrediction,
    Severity,
    Verdict,
    Violation,
)
from ..schemas.events import EventValidationIssue

# Compatible compliance categories allowing ML findings to corroborate deterministic violations
# at the exact same utterance index without emitting duplicate violation records.
_FUSION_CATEGORY_GROUPS: tuple[frozenset[ComplianceCategory], ...] = (
    frozenset(
        {
            ComplianceCategory.PRIVACY_DISCLOSURE,
            ComplianceCategory.CREDENTIAL_SOLICITATION,
            ComplianceCategory.IDENTITY_VERIFICATION,
        }
    ),
    frozenset({ComplianceCategory.THREAT_AND_INTIMIDATION}),
    frozenset({ComplianceCategory.COERCION_AND_HARASSMENT}),
    frozenset({ComplianceCategory.FINANCIAL_MISREPRESENTATION}),
)


def _categories_compatible(det_category: ComplianceCategory, ml_category: ComplianceCategory) -> bool:
    if det_category == ml_category:
        return True
    return any(det_category in group and ml_category in group for group in _FUSION_CATEGORY_GROUPS)


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item.strip() for item in items if item and item.strip()))


def _violation_sort_key(v: Violation) -> tuple[int, int, int, float, str]:
    return (
        1 if v.utterance_index is None else 0,
        v.utterance_index if v.utterance_index is not None else 0,
        1 if v.timestamp is None else 0,
        v.timestamp if v.timestamp is not None else 0.0,
        v.rule_id,
    )


@dataclass(frozen=True)
class DecisionConfig:
    """Configurable policy decision gates for hybrid verdict synthesis."""

    fail_on_medium: bool = True
    fail_on_low: bool = False
    ml_can_trigger_fail: bool = True
    require_ml_when_enabled: bool = True


class DecisionOutcome(BaseModel):
    """Unified output emitted by DecisionEngine prior to AuditResult wrapping."""

    verdict: Verdict
    original_machine_verdict: Verdict
    violations: list[Violation] = Field(default_factory=list)
    advisory_findings: list[Violation] = Field(default_factory=list)
    event_issues: list[EventValidationIssue] = Field(default_factory=list)
    semantic_predictions: list[SemanticPrediction] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    decision_notes: list[str] = Field(default_factory=list)


class DecisionEngine:
    """Synthesizes deterministic rules, invariants, and calibrated ML into PASS/FAIL/REVIEW."""

    def __init__(self, config: DecisionConfig | None = None) -> None:
        self._config = config or DecisionConfig()

    @property
    def config(self) -> DecisionConfig:
        """Return active decision configuration."""
        return self._config

    def decide(
        self,
        *,
        preprocessed: PreprocessedCall,
        deterministic_report: DeterministicRuleAuditReport,
        semantic_output: SemanticAuditOutput | None = None,
    ) -> DecisionOutcome:
        """Apply strict precedence rules: Deterministic/Invariant > Confident ML > Review > Pass."""
        merged_violations = self._fuse_violations(
            deterministic_report.violations,
            semantic_output.violations if semantic_output is not None and self._config.ml_can_trigger_fail else [],
        )

        failing_violations: list[Violation] = []
        advisory_findings: list[Violation] = []
        review_reasons: list[str] = list(deterministic_report.review_reasons)
        decision_notes: list[str] = []

        for violation in merged_violations:
            if self._triggers_fail(violation):
                failing_violations.append(violation)
            else:
                advisory_findings.append(violation)
                review_reasons.append(
                    f"Advisory violation {violation.rule_id} ({violation.severity.value}) flagged for review."
                )

        if semantic_output is not None:
            review_reasons.extend(semantic_output.review_reasons)
            if (
                semantic_output.backend_used == "fallback_error"
                and self._config.require_ml_when_enabled
                and not failing_violations
            ):
                decision_notes.append(
                    "ML inference failed on clean deterministic call; escalated safely to REVIEW."
                )

            # Explicitly audit SYS-001 when ML predicts SAFE alongside deterministic breaches.
            if failing_violations and semantic_output.predictions:
                all_ml_safe = all(
                    pred.predicted_label == SemanticLabel.SAFE
                    for pred in semantic_output.predictions
                )
                if all_ml_safe:
                    decision_notes.append(
                        "SYS-001 enforced: deterministic/invariant violation preserved despite ML SAFE predictions."
                    )

        # Ensure preprocessed warnings never slip silently to PASS.
        if preprocessed.validation_report.has_malformed_utterances:
            review_reasons.append(
                f"Transcript contains malformed utterance(s) at indices {preprocessed.validation_report.malformed_indices}."
            )
        if preprocessed.validation_report.unknown_speakers_detected:
            review_reasons.append("Transcript contains unrecognized speaker labels.")

        unique_reasons = _dedupe_preserve_order(review_reasons)

        if failing_violations:
            verdict = Verdict.FAIL
        elif (
            deterministic_report.verdict == Verdict.REVIEW
            or bool(unique_reasons)
            or (semantic_output is not None and semantic_output.requires_review)
        ):
            verdict = Verdict.REVIEW
        else:
            verdict = Verdict.PASS

        # SYS-002 defense-in-depth: FAIL must always carry non-empty traceable evidence.
        if verdict == Verdict.FAIL and not failing_violations:
            raise RuntimeError("SYS-002 invariant violated: FAIL decision produced without violation evidence.")

        failing_violations.sort(key=_violation_sort_key)
        advisory_findings.sort(key=_violation_sort_key)

        return DecisionOutcome(
            verdict=verdict,
            original_machine_verdict=verdict,
            violations=failing_violations,
            advisory_findings=advisory_findings,
            event_issues=list(deterministic_report.event_issues),
            semantic_predictions=list(semantic_output.predictions) if semantic_output else [],
            review_reasons=unique_reasons,
            decision_notes=_dedupe_preserve_order(decision_notes),
        )

    def _triggers_fail(self, violation: Violation) -> bool:
        if violation.severity in (Severity.CRITICAL, Severity.HIGH):
            return True
        if violation.severity == Severity.MEDIUM:
            return self._config.fail_on_medium
        return self._config.fail_on_low

    @staticmethod
    def _fuse_violations(
        det_violations: list[Violation],
        ml_violations: list[Violation],
    ) -> list[Violation]:
        """Merge deterministic and ML findings, upgrading exact-turn overlaps to HYBRID."""
        fused = [v.model_copy(deep=True) for v in det_violations]

        for ml_v in ml_violations:
            matched_idx = _find_corroboration_index(fused, ml_v)
            if matched_idx is not None:
                target = fused[matched_idx]
                meta: dict[str, Any] = dict(target.metadata)
                corroborations = list(meta.get("ml_corroboration", []))
                corroborations.append(
                    {
                        "semantic_label": ml_v.metadata.get("semantic_label"),
                        "ml_rule_id": ml_v.rule_id,
                        "confidence": ml_v.confidence,
                        "model_version": ml_v.metadata.get("model_version"),
                        "backend": ml_v.metadata.get("backend"),
                    }
                )
                meta["ml_corroboration"] = corroborations
                fused[matched_idx] = target.model_copy(
                    update={
                        "detection_method": DetectionMethod.HYBRID,
                        "metadata": meta,
                    }
                )
            else:
                fused.append(ml_v.model_copy(deep=True))

        return fused


def _find_corroboration_index(existing: list[Violation], ml_violation: Violation) -> int | None:
    if ml_violation.utterance_index is None:
        return None

    # Prefer exact rule match at the same utterance index.
    for idx, det in enumerate(existing):
        if det.utterance_index == ml_violation.utterance_index and det.rule_id == ml_violation.rule_id:
            return idx

    # Fall back to compatible compliance categories at the same utterance index.
    for idx, det in enumerate(existing):
        if (
            det.utterance_index == ml_violation.utterance_index
            and _categories_compatible(det.category, ml_violation.category)
        ):
            return idx

    return None
