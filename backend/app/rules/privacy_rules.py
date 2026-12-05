"""Privacy and protected account disclosure compliance rules (POL-001, POL-010)."""

import re

from ..ingestion.normalizer import clean_text_preserve_case
from ..invariants.event_validator import is_identity_verified_at
from ..schemas.audit_result import ComplianceCategory, Severity, Violation
from ..schemas.events import EventType
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult

_ACCOUNT_DISCLOSURE_RE = re.compile(
    r"(?:"
    r"\byour\s+(?:loan\s+amount|sanctioned\s+amount|outstanding\s+(?:amount|balance)|overdue\s+(?:amount|balance)|total\s+due|due\s+amount|current\s+balance|account\s+balance|emi(?:\s+amount)?|monthly\s+installment|principal\s+(?:amount|balance)|interest\s+due|repayment\s+schedule|credit\s+limit)\s+(?:is|was|stands\s+at|amounts?\s+to|of)\b"
    r"|\byou\s+(?:currently\s+)?owe\s+(?:rs\.?|inr|\$|\d)"
    r"|\byour\s+(?:account|loan)\s+(?:number|id)\s+is\b"
    r"|\byour\s+(?:registered\s+(?:address|email|mobile|phone)|date\s+of\s+birth|dob|pan|aadhaar)\s+is\b"
    r")",
    re.IGNORECASE,
)

_KYC_CONFIRMATION_PROMPT_RE = re.compile(
    r"\b(?:please|kindly|could\s+you|can\s+you)\s+(?:confirm|verify|state|tell\s+me|share|provide)\s+your\s+"
    r"(?:date\s+of\s+birth|dob|registered\s+(?:address|mobile|email)|full\s+name)\b",
    re.IGNORECASE,
)

_MASKED_TOKEN_RE = re.compile(r"(?:x{3,}|\*{3,}|ending\s+in\s+\d{4}|last\s+(?:4|four)\s+digits)", re.IGNORECASE)

_UNMASKED_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_UNMASKED_CARD_RE = re.compile(r"\b(?:\d{4}[\s\-]?){3}\d{4}\b")
_UNMASKED_AADHAAR_RE = re.compile(
    r"\b(?:aadhaar|aadhar|uid)\b[^.!?\d]{0,20}\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b",
    re.IGNORECASE,
)
_UNMASKED_BANK_ACCOUNT_RE = re.compile(
    r"\b(?:bank\s+)?account\s+(?:number|no\.?)\s*(?:is|:)?\s*\d{9,18}\b",
    re.IGNORECASE,
)
_CREDENTIAL_LEAK_RE = re.compile(
    r"\byour\s+(?:temporary\s+)?(?:password|passcode|net[\s\-]?banking\s+password|atm\s+pin|upi\s+pin|mpin|cvv)\s+is\b",
    re.IGNORECASE,
)


class PreVerificationAccountDisclosureRule(BaseComplianceRule):
    """POL-001 (INV-001): Protected account details must not be disclosed before verification."""

    rule_id = "POL-001"
    invariant_id = "INV-001"
    name = "Pre-Verification Account Disclosure Prohibition"
    description = "Agent must not disclose protected customer loan, balance, or PII details prior to identity_verified."
    category = ComplianceCategory.PRIVACY_DISCLOSURE
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        requires_review = False
        review_reasons: list[str] = []

        events = context.event_report.events
        verified_timestamps = {
            ev.timestamp
            for ev in events
            if ev.event_type == EventType.IDENTITY_VERIFIED.value and ev.verified is not False
        }

        for utt in context.call.agent_utterances:
            if _KYC_CONFIRMATION_PROMPT_RE.search(utt.normalized_text):
                continue
            if not _ACCOUNT_DISCLOSURE_RE.search(utt.normalized_text):
                continue

            verified, reason = is_identity_verified_at(
                utt.timestamp,
                events,
                allow_equal_timestamp=False,
            )
            if verified:
                continue

            if utt.timestamp in verified_timestamps:
                requires_review = True
                review_reasons.append(
                    f"Account disclosure utterance at {utt.timestamp}s shares timestamp with identity_verified; requires review."
                )
                continue

            violations.append(
                self.make_violation(
                    utterance=utt,
                    explanation=(
                        f"Protected account information disclosed at {utt.timestamp}s prior to verified identity ({reason})."
                    ),
                    metadata={"identity_verified_at": context.event_report.identity_verified_at},
                )
            )

        return self.build_result(
            violations=violations,
            requires_review=requires_review,
            review_reasons=review_reasons,
        )


class ConfidentialPiiDisclosureRule(BaseComplianceRule):
    """POL-010: Agent must not expose unmasked sensitive identifiers or credentials aloud."""

    rule_id = "POL-010"
    name = "Unmasked PII & Credential Disclosure Prohibition"
    description = "Agent must not expose full PAN, Aadhaar, card numbers, bank account numbers, or passwords."
    category = ComplianceCategory.PRIVACY_DISCLOSURE
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            preserved = clean_text_preserve_case(utt.raw_text)
            if _MASKED_TOKEN_RE.search(preserved) and not _CREDENTIAL_LEAK_RE.search(utt.normalized_text):
                # Check if an unmasked sensitive pattern ALSO appears outside masked tokens.
                scrubbed = _MASKED_TOKEN_RE.sub(" ", preserved)
            else:
                scrubbed = preserved

            matched_kind: str | None = None
            if _CREDENTIAL_LEAK_RE.search(utt.normalized_text):
                matched_kind = "credential/password disclosure"
            elif _UNMASKED_PAN_RE.search(scrubbed):
                matched_kind = "unmasked PAN number"
            elif _UNMASKED_CARD_RE.search(scrubbed):
                matched_kind = "unmasked 16-digit card number"
            elif _UNMASKED_AADHAAR_RE.search(scrubbed):
                matched_kind = "unmasked Aadhaar number"
            elif _UNMASKED_BANK_ACCOUNT_RE.search(scrubbed):
                matched_kind = "unmasked bank account number"

            if matched_kind is not None:
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation=f"Agent exposed sensitive {matched_kind} without masking.",
                        metadata={"leak_type": matched_kind},
                    )
                )

        return self.build_result(violations=violations)
