"""Stage-by-stage hybrid compliance pipeline orchestrator."""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..ingestion.preprocessing import PreprocessedCall, preprocess_call
from ..ml.inference import SemanticAuditOutput, SemanticInferenceService
from ..rules.rule_registry import DeterministicRuleAuditReport, DeterministicRuleEngine
from ..schemas.audit_result import AuditResult
from ..schemas.call import CallIngestRequest, CallRecord
from .decision_engine import DecisionEngine, DecisionOutcome

logger = get_logger("engine.orchestrator")


class OrchestratedAuditResult(BaseModel):
    """Complete execution trace and final AuditResult produced by PipelineOrchestrator."""

    audit_result: AuditResult
    preprocessed: PreprocessedCall
    deterministic_report: DeterministicRuleAuditReport
    semantic_output: SemanticAuditOutput | None = None
    decision_outcome: DecisionOutcome
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)


class PipelineOrchestrator:
    """Executes Validation -> Invariants & Rules -> Semantic ML -> Decision Synthesis."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        rule_engine: DeterministicRuleEngine | None = None,
        semantic_service: SemanticInferenceService | None = None,
        decision_engine: DecisionEngine | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._rule_engine = rule_engine or DeterministicRuleEngine()
        self._semantic_service = semantic_service or SemanticInferenceService(settings=self._settings)
        self._decision_engine = decision_engine or DecisionEngine()

    @property
    def rule_engine(self) -> DeterministicRuleEngine:
        """Expose active deterministic rule & invariant engine."""
        return self._rule_engine

    @property
    def semantic_service(self) -> SemanticInferenceService:
        """Expose active semantic ML inference service."""
        return self._semantic_service

    @property
    def decision_engine(self) -> DecisionEngine:
        """Expose active decision synthesis engine."""
        return self._decision_engine

    def execute(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
        *,
        audit_id: str | None = None,
        policy_version_override: str | None = None,
    ) -> OrchestratedAuditResult:
        """Run all hybrid audit stages sequentially and return a traceable AuditResult."""
        total_started = time.perf_counter()

        # Stage 1: Transcript Normalization & Validation (raw transcript stays intact).
        t0 = time.perf_counter()
        raw_events = (
            source.get("events")
            if isinstance(source, Mapping) and isinstance(source.get("events"), list)
            else None
        )
        preprocessed = source if isinstance(source, PreprocessedCall) else preprocess_call(source)
        if policy_version_override and policy_version_override.strip():
            preprocessed = preprocessed.model_copy(
                update={"policy_version": policy_version_override.strip()}
            )
        elif (
            isinstance(source, Mapping)
            and "policy_version" not in source
            and self._settings.default_policy_version
        ):
            preprocessed = preprocessed.model_copy(
                update={"policy_version": self._settings.default_policy_version}
            )
        prep_ms = round((time.perf_counter() - t0) * 1000, 2)

        # Stage 2 & 3: Operational Event Invariants + Deterministic Policy Rules.
        t1 = time.perf_counter()
        deterministic_report = self._rule_engine.audit(preprocessed, raw_events=raw_events)
        det_ms = round((time.perf_counter() - t1) * 1000, 2)

        # Stage 4: Contextual Semantic ML Detection (isolated fault-tolerant track).
        t2 = time.perf_counter()
        semantic_output = self._run_semantic_stage(preprocessed)
        ml_ms = round((time.perf_counter() - t2) * 1000, 2)

        # Stage 5: Hybrid Decision Synthesis (PASS / FAIL / REVIEW).
        t3 = time.perf_counter()
        decision_outcome = self._decision_engine.decide(
            preprocessed=preprocessed,
            deterministic_report=deterministic_report,
            semantic_output=semantic_output,
        )
        decision_ms = round((time.perf_counter() - t3) * 1000, 2)
        total_ms = round((time.perf_counter() - total_started) * 1000, 2)

        model_version = self._resolve_model_version(semantic_output)
        resolved_audit_id = audit_id or f"AUD_{uuid.uuid4().hex[:12]}"

        audit_result = AuditResult(
            audit_id=resolved_audit_id,
            call_id=preprocessed.call_id,
            agent_id=preprocessed.agent_id,
            verdict=decision_outcome.verdict,
            original_machine_verdict=decision_outcome.original_machine_verdict,
            violations=decision_outcome.violations,
            event_issues=decision_outcome.event_issues,
            semantic_predictions=decision_outcome.semantic_predictions,
            review_reasons=decision_outcome.review_reasons,
            policy_version=preprocessed.policy_version,
            model_version=model_version,
            processing_time_ms=total_ms,
        )

        logger.info(
            "Hybrid compliance audit completed",
            extra={
                "audit_id": audit_result.audit_id,
                "call_id": audit_result.call_id,
                "verdict": audit_result.verdict.value,
                "violation_count": len(audit_result.violations),
                "review_reason_count": len(audit_result.review_reasons),
                "policy_version": audit_result.policy_version,
                "model_version": audit_result.model_version,
                "processing_time_ms": total_ms,
                "ml_backend": semantic_output.backend_used if semantic_output else "disabled",
            },
        )

        return OrchestratedAuditResult(
            audit_result=audit_result,
            preprocessed=preprocessed,
            deterministic_report=deterministic_report,
            semantic_output=semantic_output,
            decision_outcome=decision_outcome,
            stage_timings_ms={
                "preprocessing": prep_ms,
                "deterministic_and_invariants": det_ms,
                "semantic_ml": ml_ms,
                "decision_synthesis": decision_ms,
                "total": total_ms,
            },
        )

    def _run_semantic_stage(self, preprocessed: PreprocessedCall) -> SemanticAuditOutput:
        try:
            return self._semantic_service.analyze_call(preprocessed)
        except Exception as exc:
            logger.exception(
                "Unexpected exception from SemanticInferenceService; escalating to REVIEW safely",
                extra={"call_id": preprocessed.call_id, "error": str(exc)},
            )
            return SemanticAuditOutput(
                call_id=preprocessed.call_id,
                model_version=self._settings.ml_model_version,
                backend_used="fallback_error",
                inference_succeeded=False,
                requires_review=True,
                review_reasons=[
                    f"Semantic ML inference unavailable ({type(exc).__name__}); routed for review."
                ],
                error_message=str(exc),
                latency_ms=0.0,
            )

    def _resolve_model_version(self, semantic_output: SemanticAuditOutput | None) -> str:
        if semantic_output is None or semantic_output.backend_used == "disabled":
            return "deterministic-only"
        if semantic_output.backend_used == "fallback_error":
            return f"{self._settings.ml_backend}-unavailable"
        if semantic_output.backend_used == "none":
            configured = self._settings.ml_model_version.strip()
            return configured if configured and configured != "unconfigured" else "deterministic-only"
        return semantic_output.model_version or "deterministic-only"
