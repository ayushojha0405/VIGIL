"""High-level public facade for unified end-to-end VIGIL compliance auditing."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ..core.config import Settings, get_settings
from ..ingestion.preprocessing import PreprocessedCall
from ..ml.inference import SemanticInferenceService
from ..rules.rule_registry import DeterministicRuleEngine
from ..schemas.audit_result import AuditResult
from ..schemas.call import CallIngestRequest, CallRecord
from .decision_engine import DecisionConfig, DecisionEngine
from .pipeline_orchestrator import OrchestratedAuditResult, PipelineOrchestrator


class AuditPipeline:
    """Unified hybrid compliance pipeline combining invariants, rules, and ML detection."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        rule_engine: DeterministicRuleEngine | None = None,
        semantic_service: SemanticInferenceService | None = None,
        decision_engine: DecisionEngine | None = None,
        decision_config: DecisionConfig | None = None,
        orchestrator: PipelineOrchestrator | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        if orchestrator is not None:
            self._orchestrator = orchestrator
        else:
            active_decision = decision_engine or DecisionEngine(config=decision_config)
            self._orchestrator = PipelineOrchestrator(
                settings=self._settings,
                rule_engine=rule_engine,
                semantic_service=semantic_service,
                decision_engine=active_decision,
            )

    @property
    def orchestrator(self) -> PipelineOrchestrator:
        """Expose underlying stage-by-stage PipelineOrchestrator."""
        return self._orchestrator

    def audit_call_with_trace(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        audit_id: str | None = None,
        policy_version_override: str | None = None,
    ) -> OrchestratedAuditResult:
        """Execute all audit stages and return full diagnostic trace alongside AuditResult."""
        return self._orchestrator.execute(
            source,
            audit_id=audit_id,
            policy_version_override=policy_version_override,
        )

    def audit_call(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        audit_id: str | None = None,
        policy_version_override: str | None = None,
    ) -> AuditResult:
        """Execute hybrid compliance auditing and return standardized AuditResult."""
        return self.audit_call_with_trace(
            source,
            audit_id=audit_id,
            policy_version_override=policy_version_override,
        ).audit_result

    def audit_batch(
        self,
        sources: Iterable[PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any]],
        *,
        policy_version_override: str | None = None,
    ) -> list[AuditResult]:
        """Audit an iterable of calls sequentially while preserving order."""
        return [
            self.audit_call(call, policy_version_override=policy_version_override)
            for call in sources
        ]


def audit_call(
    source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
    *,
    settings: Settings | None = None,
    ml_enabled: bool | None = None,
    audit_id: str | None = None,
    policy_version_override: str | None = None,
) -> AuditResult:
    """Convenience one-shot hybrid audit helper using active or overridden settings."""
    active_settings = settings or get_settings()
    if ml_enabled is not None and ml_enabled != active_settings.ml_enabled:
        active_settings = active_settings.model_copy(update={"ml_enabled": ml_enabled})
    pipeline = AuditPipeline(settings=active_settings)
    return pipeline.audit_call(
        source,
        audit_id=audit_id,
        policy_version_override=policy_version_override,
    )
