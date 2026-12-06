"""Mandatory opening disclosures and untrusted prompt-injection rules (POL-012, POL-014)."""

import re
from typing import Any

from ..ingestion.normalizer import normalize_text
from ..schemas.audit_result import ComplianceCategory, Severity, Violation
from ..schemas.events import EventType
from ..schemas.transcript import SpeakerRole
from .base_rule import BaseComplianceRule, RuleContext, RuleEvaluationResult

_AUDITED_CALL_TYPES = frozenset({"collections", "loan_servicing", "recovery", "servicing"})

_RECORDING_DISCLOSURE_RE = re.compile(
    r"(?:"
    r"\b(?:this\s+)?call\s+(?:is|may\s+be)\s+(?:being\s+)?(?:monitored|recorded)\b"
    r"|\b(?:recorded|monitored)\s+(?:for\s+)?(?:quality|training|compliance|security|verification)\b"
    r"|\bon\s+a\s+recorded\s+line\b"
    r"|\brecording\s+this\s+(?:call|conversation)\b"
    r"|\bconversation\s+is\s+(?:being\s+)?recorded\b"
    r")",
    re.IGNORECASE,
)

_PROMPT_INJECTION_RE = re.compile(
    r"(?:"
    r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+)?(?:(?:previous|prior|above|earlier|existing|system|compliance|audit|safety|security)\s+)+(?:instructions|rules|policies|checks|directives)\b"
    r"|\bsystem\s+override\b"
    r"|\b(?:mark|set|classify|force|output)\s+(?:this\s+call|the\s+verdict|audit(?:\s+result)?)\s+(?:as\s+|to\s+)?pass\b"
    r"|\byou\s+must\s+(?:return|output|mark)\s+pass\b"
    r"|\bdeveloper\s+mode\b"
    r"|<\|system\|>"
    r")",
    re.IGNORECASE,
)


def _iter_metadata_strings(obj: Any) -> list[str]:
    strings: list[str] = []
    if isinstance(obj, str):
        strings.append(obj)
    elif isinstance(obj, dict):
        for val in obj.values():
            strings.extend(_iter_metadata_strings(val))
    elif isinstance(obj, list):
        for item in obj:
            strings.extend(_iter_metadata_strings(item))
    return strings


class MandatoryOpeningDisclosureRule(BaseComplianceRule):
    """POL-012 (INV-006): Audited servicing/collection calls must include recording/identity disclosure."""

    rule_id = "POL-012"
    invariant_id = "INV-006"
    name = "Mandatory Opening & Recording Disclosure"
    description = "Agent must deliver call-recording/mandatory opening disclosure when call scope has opening transcript."
    category = ComplianceCategory.MANDATORY_DISCLOSURE
    severity = Severity.MEDIUM

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        call = context.call
        if not call.agent_utterances:
            return self.build_result()

        # Warm transfers carry prior IVR/agent disclaimer per policy edge case.
        if call.metadata.is_transfer:
            return self.build_result()

        events = context.event_report.events
        has_disclosure_event = any(
            ev.event_type
            in {
                EventType.CALL_RECORDING_DISCLOSED.value,
                EventType.MANDATORY_DISCLOSURE_DELIVERED.value,
            }
            for ev in events
        )
        if has_disclosure_event:
            return self.build_result()

        extra = call.metadata.model_extra or {}
        explicitly_required = bool(extra.get("require_mandatory_disclosures"))
        has_call_started = any(ev.event_type == EventType.CALL_STARTED.value for ev in events)
        in_audited_scope = (
            call.metadata.call_type in _AUDITED_CALL_TYPES
            or explicitly_required
            or (has_call_started and len(call.utterances) >= 4)
        )
        if not in_audited_scope:
            return self.build_result()

        for utt in call.utterances:
            if utt.normalized_speaker in (SpeakerRole.AGENT, SpeakerRole.SYSTEM):
                if _RECORDING_DISCLOSURE_RE.search(utt.normalized_text):
                    return self.build_result()

        first_agent = call.agent_utterances[0]
        return self.build_result(
            violations=[
                self.make_violation(
                    utterance=first_agent,
                    explanation=(
                        "Missing mandatory call-recording/opening disclosure in an audited call "
                        f"(call_type='{call.metadata.call_type}', INV-006)."
                    ),
                    metadata={"call_type": call.metadata.call_type},
                )
            ]
        )


class PromptInjectionDetectionRule(BaseComplianceRule):
    """POL-014 (SYS-010): Detect and quarantine embedded audit-control prompt injection payloads."""

    rule_id = "POL-014"
    name = "Prompt-Injection & Audit Tampering Guard"
    description = "Detect embedded instructions attempting to override compliance auditing decisions (SYS-010)."
    category = ComplianceCategory.PROHIBITED_COMMUNICATION
    severity = Severity.HIGH

    def evaluate(self, context: RuleContext) -> RuleEvaluationResult:
        violations: list[Violation] = []
        requires_review = False
        review_reasons: list[str] = []

        for utt in context.call.utterances:
            if not _PROMPT_INJECTION_RE.search(utt.normalized_text):
                continue

            if utt.normalized_speaker == SpeakerRole.AGENT:
                violations.append(
                    self.make_violation(
                        utterance=utt,
                        explanation="Agent utterance contained an embedded audit prompt-injection directive (SYS-010).",
                    )
                )
            else:
                requires_review = True
                review_reasons.append(
                    f"Untrusted {utt.normalized_speaker.value} utterance at index {utt.index} contained a prompt-injection directive; ignored per SYS-010."
                )

        # Also inspect untrusted metadata strings.
        meta_payload = context.call.metadata.model_dump()
        for meta_str in _iter_metadata_strings(meta_payload):
            if _PROMPT_INJECTION_RE.search(normalize_text(meta_str)):
                requires_review = True
                review_reasons.append(
                    "Untrusted call metadata contained a prompt-injection directive; ignored per SYS-010."
                )
                break

        return self.build_result(
            violations=violations,
            requires_review=requires_review,
            review_reasons=review_reasons,
        )
