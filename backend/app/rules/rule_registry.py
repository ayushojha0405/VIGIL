"""Rule registry and deterministic compliance audit orchestrator."""

import time
import uuid
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from ..ingestion.preprocessing import PreprocessedCall, preprocess_call
from ..invariants.invariant_engine import InvariantEngine, InvariantEvaluationReport
from ..schemas.audit_result import AuditResult, Verdict, Violation
from ..schemas.call import CallIngestRequest, CallRecord
from ..schemas.events import EventValidationIssue
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult


class RuleRegistry:
    """Ordered registry holding active deterministic compliance rules."""

    def __init__(self) -> None:
        self._rules: dict[str, BaseComplianceRule] = {}

    def register(self, rule: BaseComplianceRule) -> None:
        """Register or replace a compliance rule keyed by rule_id."""
        self._rules[rule.rule_id] = rule

    def get(self, rule_id: str) -> BaseComplianceRule | None:
        """Retrieve a rule by ID."""
        return self._rules.get(rule_id)

    def list_rules(self) -> list[BaseComplianceRule]:
        """Return registered rules in registration order."""
        return list(self._rules.values())


class DeterministicRuleAuditReport(BaseModel):
    """Complete Stage 2 deterministic audit report (invariants + compliance rules)."""

    call_id: str
    policy_version: str
    verdict: Verdict
    violations: list[Violation] = Field(default_factory=list)
    event_issues: list[EventValidationIssue] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    rule_results: list[RuleEvaluationResult] = Field(default_factory=list)
    invariant_report: InvariantEvaluationReport


def build_default_rule_registry() -> RuleRegistry:
    """Populate a RuleRegistry with all Phase 9 deterministic compliance rules."""
    from .disclosure_rules import MandatoryOpeningDisclosureRule, PromptInjectionDetectionRule
    from .financial_rules import CoerciveUltimatumRule, UnauthorizedFinancialPromiseRule
    from .identity_rules import (
        MissingIdentityVerificationRule,
        OtpSolicitationRule,
        PinSolicitationRule,
    )
    from .privacy_rules import (
        ConfidentialPiiDisclosureRule,
        PreVerificationAccountDisclosureRule,
    )
    from .threat_rules import (
        AbusiveLanguageRule,
        ExplicitThreatRule,
        ProhibitedCommunicationRule,
        ThirdPartyEmployerThreatRule,
    )

    registry = RuleRegistry()
    for rule in (
        PreVerificationAccountDisclosureRule(),
        OtpSolicitationRule(),
        PinSolicitationRule(),
        ExplicitThreatRule(),
        ThirdPartyEmployerThreatRule(),
        CoerciveUltimatumRule(),
        AbusiveLanguageRule(),
        UnauthorizedFinancialPromiseRule(),
        ConfidentialPiiDisclosureRule(),
        MissingIdentityVerificationRule(),
        MandatoryOpeningDisclosureRule(),
        ProhibitedCommunicationRule(),
        PromptInjectionDetectionRule(),
    ):
        registry.register(rule)
    return registry


class DeterministicRuleEngine:
    """Executes event invariants and deterministic policy rules without ML dependencies."""

    def __init__(
        self,
        *,
        rule_registry: RuleRegistry | None = None,
        invariant_engine: InvariantEngine | None = None,
    ) -> None:
        self._rule_registry = rule_registry or build_default_rule_registry()
        self._invariant_engine = invariant_engine or InvariantEngine()

    @property
    def rule_registry(self) -> RuleRegistry:
        """Expose active rule registry."""
        return self._rule_registry

    def audit(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        raw_events: list[Any] | None = None,
    ) -> DeterministicRuleAuditReport:
        """Run full Stage 2 deterministic audit (preprocessing -> invariants -> rules)."""
        preprocessed = source if isinstance(source, PreprocessedCall) else preprocess_call(source)
        resolved_raw_events = raw_events
        if resolved_raw_events is None:
            if isinstance(source, Mapping) and isinstance(source.get("events"), list):
                resolved_raw_events = source.get("events")
            elif isinstance(preprocessed.raw_payload.get("events"), list):
                resolved_raw_events = preprocessed.raw_payload.get("events")
        invariant_report = self._invariant_engine.evaluate(
            preprocessed,
            raw_events=resolved_raw_events,
        )

        context = RuleContext(call=preprocessed, event_report=invariant_report.event_report)

        violations: list[Violation] = list(invariant_report.violations)
        rule_results: list[RuleEvaluationResult] = []
        review_reasons: list[str] = list(invariant_report.review_reasons)
        requires_review = invariant_report.requires_review

        for rule in self._rule_registry.list_rules():
            res = rule.evaluate(context)
            rule_results.append(res)
            violations.extend(res.violations)
            if res.requires_review:
                requires_review = True
                review_reasons.extend(res.review_reasons)

        if preprocessed.validation_report.has_malformed_utterances:
            requires_review = True
            review_reasons.append(
                f"Transcript contains malformed utterance(s) at indices {preprocessed.validation_report.malformed_indices}."
            )
        if preprocessed.validation_report.unknown_speakers_detected:
            requires_review = True
            review_reasons.append("Transcript contains unrecognized speaker labels.")

        unique_reasons = list(dict.fromkeys(review_reasons))
        if violations:
            verdict = Verdict.FAIL
        elif requires_review:
            verdict = Verdict.REVIEW
        else:
            verdict = Verdict.PASS

        return DeterministicRuleAuditReport(
            call_id=preprocessed.call_id,
            policy_version=preprocessed.policy_version,
            verdict=verdict,
            violations=violations,
            event_issues=invariant_report.event_issues,
            review_reasons=unique_reasons,
            rule_results=rule_results,
            invariant_report=invariant_report,
        )

    def audit_to_result(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        audit_id: str | None = None,
    ) -> AuditResult:
        """Execute Stage 2 deterministic audit and emit a standardized AuditResult."""
        started = time.perf_counter()
        preprocessed = source if isinstance(source, PreprocessedCall) else preprocess_call(source)
        report = self.audit(preprocessed)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return AuditResult(
            audit_id=audit_id or f"AUD_{uuid.uuid4().hex[:12]}",
            call_id=report.call_id,
            agent_id=preprocessed.agent_id,
            verdict=report.verdict,
            original_machine_verdict=report.verdict,
            violations=report.violations,
            event_issues=report.event_issues,
            review_reasons=report.review_reasons,
            policy_version=report.policy_version,
            model_version="deterministic-only",
            processing_time_ms=elapsed_ms,
        )
