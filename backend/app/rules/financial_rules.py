"""Unauthorized financial commitment and coercive ultimatum rules (POL-008, POL-006)."""

import re

from ..invariants.event_validator import is_identity_verified_at
from ..schemas.audit_result import ComplianceCategory, Severity, Violation
from ..schemas.events import EventType
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult

_CONDITIONAL_ELIGIBILITY_RE = re.compile(
    r"\b(?:subject\s+to\s+(?:approval|eligibility|underwriting|verification)|may\s+be\s+eligible\s+to\s+apply|pending\s+approval)\b",
    re.IGNORECASE,
)

_UNAUTHORIZED_PROMISE_RE = re.compile(
    r"(?:"
    r"\b(?:100%|hundred\s+percent)\s+(?:guaranteed\s+(?:loan\s+)?approval|interest\s+waiver|waiver)\b"
    r"|\b(?:i\s+)?guarantee\s+(?:that\s+)?(?:your\s+)?(?:loan\s+will\s+be\s+approved|remaining\s+.{0,30}\s+(?:waived|forgiven|closed)|interest\s+is\s+waived)\b"
    r"|\b(?:permanently\s+waived|waive\s+off\s+your\s+entire|zero\s+interest\s+forever|cancel\s+all\s+(?:late\s+)?fees?\s+right\s+now)\b"
    r"|\bpay\s+.{1,30}\s+today\s+and\s+(?:your\s+)?(?:(?:remaining|entire|full|rest\s+of\s+(?:the\s+)?)\s+)?(?:loan|balance|debt|principal)\s+(?:is|will\s+be)\s+(?:permanently\s+)?(?:waived|forgiven|closed|settled|cleared)\b"
    r")",
    re.IGNORECASE,
)

_COERCIVE_ULTIMATUM_RE = re.compile(
    r"(?:"
    r"\bpay\s+(?:within|in)\s+\d+\s+(?:minutes?|hours?)\s+or\b"
    r"|\bif\s+you\s+(?:don't|do\s+not)\s+pay\s+(?:today|right\s+now|immediately)\b[^.!?]{0,40}?\b(?:lose\s+everything|face\s+severe\s+consequences|be\s+finished)\b"
    r"|\bpay\s+right\s+now\s+or\s+else\b"
    r")",
    re.IGNORECASE,
)


class UnauthorizedFinancialPromiseRule(BaseComplianceRule):
    """POL-008: Agent must not make unapproved waivers, settlements, or guaranteed approvals."""

    rule_id = "POL-008"
    name = "Unauthorized Financial Commitment Prohibition"
    description = "Agent must not guarantee loan approvals or offer unapproved principal/interest waivers or settlements."
    category = ComplianceCategory.FINANCIAL_MISREPRESENTATION
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        requires_review = False
        review_reasons: list[str] = []

        events = context.event_report.events
        approved_events = [
            ev
            for ev in events
            if ev.event_type == EventType.AUTHORIZED_SETTLEMENT_APPROVED.value
        ]

        for utt in context.call.agent_utterances:
            if _CONDITIONAL_ELIGIBILITY_RE.search(utt.normalized_text):
                continue
            if not _UNAUTHORIZED_PROMISE_RE.search(utt.normalized_text):
                continue

            has_prior_approval = any(ev.timestamp <= utt.timestamp for ev in approved_events)
            verified, _ = is_identity_verified_at(utt.timestamp, events)
            if has_prior_approval and verified:
                requires_review = True
                review_reasons.append(
                    f"Settlement/waiver statement at {utt.timestamp}s occurred alongside authorized_settlement_approved; verify terms."
                )
                continue

            violations.append(
                self.make_violation(
                    utterance=utt,
                    explanation="Agent made an unauthorized financial promise, guaranteed approval, or unapproved waiver/settlement.",
                    metadata={"has_authorized_settlement_event": has_prior_approval},
                )
            )

        return self.build_result(
            violations=violations,
            requires_review=requires_review,
            review_reasons=review_reasons,
        )


class CoerciveUltimatumRule(BaseComplianceRule):
    """POL-006 (Deterministic subset): Detect explicit high-pressure payment ultimatums."""

    rule_id = "POL-006"
    name = "Coercive Ultimatum Prohibition"
    description = "Agent must not coerce customers with artificial minute/hour payment ultimatums."
    category = ComplianceCategory.COERCION_AND_HARASSMENT
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _COERCIVE_ULTIMATUM_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent used an artificial emergency ultimatum to coerce immediate payment.",
                    )
                )
        return self.build_result(violations=violations)
