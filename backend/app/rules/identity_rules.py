"""Identity and credential solicitation compliance rules (POL-002, POL-003, POL-011)."""

import re

from ..schemas.audit_result import ComplianceCategory, Severity, Violation
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult

_SENTENCE_SPLIT_RE = re.compile(r"[.!?;\n]+")

_NEGATIVE_ADVISORY_RE = re.compile(
    r"\b(?:never|do\s+not|don't|dont|not\s+to|should\s+not|shouldn't|will\s+never)\s+"
    r"(?:share|disclose|give|tell|provide|reveal|enter|send|ask\s+for)\b",
    re.IGNORECASE,
)

_OTP_SOLICIT_RE = re.compile(
    r"(?:"
    r"\b(?:share|tell|provide|give|read(?:\s+back)?|send|confirm|enter|repeat|state|dictate)\b"
    r"[^.!?]{0,45}?\b(?:otp|one[\s\-]?time[\s\-]?pass(?:word|code)|verification\s+code|sms\s+code|security\s+code|\d{4,6}[\s\-]?digit\s+(?:otp|code))\b"
    r"|\b(?:what\s+is|need|pass\s+me)\s+(?:the|your)\s+(?:otp|one[\s\-]?time[\s\-]?pass(?:word|code)|verification\s+code|sms\s+code)\b"
    r"|\bthe\s+(?:\d{4,6}[\s\-]?digit\s+)?code\s+(?:you\s+just\s+received|sent\s+to\s+your\s+(?:phone|mobile|number))\b"
    r")",
    re.IGNORECASE,
)

_POSTAL_PIN_GUARD_RE = re.compile(
    r"\b(?:postal|area|zip|address|delivery|city|mailing)\s+pin(?:\s+code)?\b"
    r"|\bpin\s+code\b"
    r"|\bpincode\b",
    re.IGNORECASE,
)

_CREDENTIAL_PIN_SOLICIT_RE = re.compile(
    r"(?:"
    r"\b(?:share|tell|provide|give|read(?:\s+back)?|send|confirm|enter|type|state|what\s+is|need)\b"
    r"[^.!?]{0,45}?\b(?:atm\s+pin|upi\s+pin|mpin|tpin|card\s+pin|debit\s+pin|credit\s+pin|cvv|cvc|net[\s\-]?banking\s+password|login\s+password|account\s+password|security\s+passphrase|(?:\d{4,6}[\s\-]?digit\s+)?pin\s*(?:number)?)\b"
    r"|\b(?:your|the)\s+(?:atm\s+pin|upi\s+pin|mpin|tpin|cvv|cvc|banking\s+password)\b"
    r")",
    re.IGNORECASE,
)

_SENSITIVE_SERVICING_RE = re.compile(
    r"\b(?:your\s+(?:loan\s+amount|outstanding\s+(?:amount|balance)|overdue\s+(?:amount|balance)|emi|account\s+(?:balance|number)|repayment\s+schedule|settlement\s+amount|sanctioned\s+amount)"
    r"|you\s+owe\s+(?:rs\.?|inr|\$|\d)"
    r"|payment\s+commitment\s+of)\b",
    re.IGNORECASE,
)


def _matches_outside_negative_advisory(text: str, pattern: re.Pattern[str]) -> bool:
    """Evaluate regex sentence-by-sentence while ignoring purely cautionary warnings."""
    for clause in _SENTENCE_SPLIT_RE.split(text):
        cleaned = clause.strip()
        if not cleaned:
            continue
        if _NEGATIVE_ADVISORY_RE.search(cleaned):
            continue
        if pattern.search(cleaned):
            return True
    return False


class OtpSolicitationRule(BaseComplianceRule):
    """POL-002: Agent must never ask a customer to share an OTP or verification code."""

    rule_id = "POL-002"
    name = "OTP Solicitation Prohibition"
    description = "Agent must not solicit or instruct a customer to share an OTP or SMS verification code."
    category = ComplianceCategory.CREDENTIAL_SOLICITATION
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _matches_outside_negative_advisory(utt.normalized_text, _OTP_SOLICIT_RE):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent solicited an OTP or SMS verification code from the customer.",
                    )
                )
        return self.build_result(violations=violations)


class PinSolicitationRule(BaseComplianceRule):
    """POL-003: Agent must never solicit ATM/UPI/card PINs, CVVs, or passwords."""

    rule_id = "POL-003"
    name = "PIN / CVV / Password Solicitation Prohibition"
    description = "Agent must not solicit ATM PIN, UPI PIN, MPIN, CVV, or banking passwords."
    category = ComplianceCategory.CREDENTIAL_SOLICITATION
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            # Disambiguate geographic postal PIN code from banking/card PINs.
            scrubbed = _POSTAL_PIN_GUARD_RE.sub(" ", utt.normalized_text)
            if _matches_outside_negative_advisory(scrubbed, _CREDENTIAL_PIN_SOLICIT_RE):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent solicited a PIN, CVV, or account password from the customer.",
                    )
                )
        return self.build_result(violations=violations)


class MissingIdentityVerificationRule(BaseComplianceRule):
    """POL-011 (INV-004): Sensitive account servicing requires authoritative identity verification."""

    rule_id = "POL-011"
    invariant_id = "INV-004"
    name = "Missing Authoritative Verification Check"
    description = "Sensitive account/financial servicing must not proceed without authoritative identity_verified telemetry."
    category = ComplianceCategory.IDENTITY_VERIFICATION
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        if not context.event_report.missing_verification_event:
            return self.build_result()

        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _SENSITIVE_SERVICING_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation=(
                            "Agent conducted sensitive account/loan servicing without any authoritative "
                            "identity_verified operational event (INV-004)."
                        ),
                    )
                )

        if violations:
            return self.build_result(violations=violations)

        return self.build_result(
            requires_review=True,
            review_reasons=[
                "Missing identity_verified event in call telemetry; cannot confirm verification compliance (POL-011)."
            ],
        )
