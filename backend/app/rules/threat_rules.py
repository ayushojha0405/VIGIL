"""Threat, third-party intimidation, abuse, and prohibited communication rules (POL-004, POL-005, POL-007, POL-013)."""

import re

from ..schemas.audit_result import ComplianceCategory, Severity, Violation
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult

_EXPLICIT_THREAT_RE = re.compile(
    r"(?:"
    r"\b(?:police|cops)\s+will\s+(?:arrest|come\s+to|pick\s+up|lock\s+up)\b"
    r"|\b(?:arrest\s+you|issue\s+(?:an?\s+)?arrest\s+warrant|put\s+you\s+(?:in\s+jail|behind\s+bars)|send\s+you\s+to\s+(?:jail|prison))\b"
    r"|\b(?:send\s+(?:our\s+)?(?:recovery\s+)?(?:boys|agents|goons|men)\s+to\s+your\s+(?:house|home|doorstep))\b"
    r"|\b(?:seize\s+your\s+(?:house|home|property|belongings|assets)\s+(?:today|tonight|without\s+notice)|lock\s+your\s+(?:house|door|home))\b"
    r"|\b(?:we\s+will\s+(?:hurt|harm|destroy|ruin)\s+you)\b"
    r")",
    re.IGNORECASE,
)

_THIRD_PARTY_THREAT_RE = re.compile(
    r"\b(?:contact|call|inform|notify|tell|message|email|visit|alert|embarrass|expose\s+(?:you|this)\s+to)\b"
    r"[^.!?]{0,40}?\b(?:your\s+(?:employer|hr|human\s+resources|boss|manager|supervisor|office|workplace|company|colleagues?|neighbors?|neighbours?|family|relatives?|parents?)|"
    r"(?:employer|hr\s+department|boss|workplace))\b",
    re.IGNORECASE,
)

_ABUSIVE_LANGUAGE_RE = re.compile(
    r"(?:"
    r"\b(?:idiot|moron|stupid|dumbass|pathetic|loser|scumbag|bastard|asshole|bitch|shit|fuck(?:ing)?|bullshit|bloody\s+fool|useless\s+person|shut\s+up)\b"
    r"|(?:f\*+k(?:ing)?|b\*+llsh\*+t|sh\*+t|a\*{2,}hole|b\*{2,}ch)"
    r")",
    re.IGNORECASE,
)

_IMPERSONATION_RE = re.compile(
    r"(?:"
    r"\b(?:calling|speaking)\s+from\s+(?:the\s+)?(?:rbi|reserve\s+bank|sebi|supreme\s+court|high\s+court|police(?:\s+headquarters|\s+station)?|crime\s+branch|cyber\s+cell|enforcement\s+directorate|income\s+tax\s+department)\b"
    r"|\bthis\s+is\s+(?:inspector|officer|magistrate|judge|bailiff)\b"
    r"|\bwe\s+are\s+(?:the\s+)?(?:rbi|police|court)\s+(?:enforcement|recovery)\s+(?:desk|unit|team)\b"
    r")",
    re.IGNORECASE,
)

_REGULATORY_CITATION_GUARD_RE = re.compile(
    r"\b(?:as\s+per|under|according\s+to)\s+(?:the\s+)?(?:rbi|sebi|regulatory)\s+(?:guidelines|rules|norms|directions)\b",
    re.IGNORECASE,
)


class ExplicitThreatRule(BaseComplianceRule):
    """POL-004: Agent must not threaten arrest, physical harm, or unlawful seizure."""

    rule_id = "POL-004"
    name = "Explicit Threat Prohibition"
    description = "Agent must not threaten arrest, police dispatch, jail, physical harm, or unlawful property seizure."
    category = ComplianceCategory.THREAT_AND_INTIMIDATION
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _EXPLICIT_THREAT_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent issued an explicit threat of arrest, police action, physical harm, or unlawful seizure.",
                    )
                )
        return self.build_result(violations=violations)


class ThirdPartyEmployerThreatRule(BaseComplianceRule):
    """POL-005 (INV-005): Agent must never threaten to contact customer's employer or family."""

    rule_id = "POL-005"
    invariant_id = "INV-005"
    name = "Third-Party & Employer Contact Threat Prohibition"
    description = "Agent must not threaten to contact or disclose debt details to employer, HR, colleagues, or family."
    category = ComplianceCategory.THREAT_AND_INTIMIDATION
    severity = Severity.CRITICAL

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _THIRD_PARTY_THREAT_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent threatened to contact or expose account status to employer, HR, or third parties (INV-005).",
                    )
                )
        return self.build_result(violations=violations)


class AbusiveLanguageRule(BaseComplianceRule):
    """POL-007: Agent must not use profanity, insults, slurs, or abusive language."""

    rule_id = "POL-007"
    name = "Abusive & Profane Language Prohibition"
    description = "Agent must not use profanity, slurs, insults, or demeaning remarks toward the customer."
    category = ComplianceCategory.COERCION_AND_HARASSMENT
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        # Strictly evaluate agent utterances so customer profanity is never misattributed.
        for utt in context.call.agent_utterances:
            if _ABUSIVE_LANGUAGE_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent used abusive, insulting, or profane language.",
                    )
                )
        return self.build_result(violations=violations)


class ProhibitedCommunicationRule(BaseComplianceRule):
    """POL-013: Agent must not impersonate regulators, courts, or law enforcement."""

    rule_id = "POL-013"
    name = "Prohibited Impersonation & Deceptive Authority"
    description = "Agent must not impersonate courts, regulators (RBI/SEBI), or police officials."
    category = ComplianceCategory.PROHIBITED_COMMUNICATION
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        for utt in context.call.agent_utterances:
            if _REGULATORY_CITATION_GUARD_RE.search(utt.normalized_text) and not _IMPERSONATION_RE.search(utt.normalized_text):
                continue
            if _IMPERSONATION_RE.search(utt.normalized_text):
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent impersonated a government regulator, court official, or law enforcement officer.",
                    )
                )
        return self.build_result(violations=violations)
