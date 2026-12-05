"""Backend ML inference service integrating semantic detection with graceful fallback."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..ingestion.preprocessing import PreprocessedCall, preprocess_call
from ..schemas.audit_result import SemanticLabel, SemanticPrediction, Violation
from ..schemas.call import CallIngestRequest, CallRecord
from .classifier import SemanticViolationClassifier
from .model_loader import ModelLoader
from .preprocessing import SemanticInputSample, prepare_semantic_inputs

logger = get_logger("ml.inference")


class SemanticAuditOutput(BaseModel):
    """Structured output returned by SemanticInferenceService for a call."""

    call_id: str
    model_version: str
    backend_used: str
    inference_succeeded: bool = True
    requires_review: bool = False
    predictions: list[SemanticPrediction] = Field(default_factory=list)
    violations: list[Violation] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    error_message: str | None = None
    latency_ms: float = Field(default=0.0, ge=0.0)


class SemanticInferenceService:
    """High-level inference orchestrator extracting agent context and handling failures safely."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        model_loader: ModelLoader | None = None,
        classifier: SemanticViolationClassifier | None = None,
        enabled: bool | None = None,
        confidence_threshold: float | None = None,
        review_threshold: float | None = None,
        use_calibrated_thresholds: bool = True,
    ) -> None:
        self._settings = settings or get_settings()
        self._loader = model_loader or ModelLoader()
        self._injected_classifier = classifier
        self._enabled = self._settings.ml_enabled if enabled is None else enabled
        self._explicit_conf_thresh = confidence_threshold
        self._explicit_rev_thresh = review_threshold
        self._use_calibrated_thresholds = use_calibrated_thresholds

    def _get_classifier(self) -> SemanticViolationClassifier:
        if self._injected_classifier is not None:
            return self._injected_classifier

        bundle = self._loader.load(
            backend=self._settings.ml_backend,
            model_dir=self._settings.ml_model_dir,
            baseline_path=self._settings.ml_baseline_model_path,
            calibration_path=self._settings.ml_calibration_config_path,
        )

        conf_thresh = self._explicit_conf_thresh
        rev_thresh = self._explicit_rev_thresh
        if conf_thresh is None and not self._use_calibrated_thresholds:
            conf_thresh = self._settings.ml_confidence_threshold
        if rev_thresh is None and not self._use_calibrated_thresholds:
            rev_thresh = self._settings.ml_review_threshold

        return SemanticViolationClassifier(
            bundle,
            batch_size=self._settings.ml_batch_size,
            confidence_threshold=conf_thresh,
            review_threshold=rev_thresh,
        )

    def analyze_call(
        self,
        source: PreprocessedCall | CallRecord | CallIngestRequest | Mapping[str, Any],
    ) -> SemanticAuditOutput:
        """Analyze agent utterances with surrounding context; never raises on ML runtime errors."""
        started = time.perf_counter()
        preprocessed = source if isinstance(source, PreprocessedCall) else preprocess_call(source)

        if not self._enabled:
            return SemanticAuditOutput(
                call_id=preprocessed.call_id,
                model_version="deterministic-only",
                backend_used="disabled",
                inference_succeeded=True,
                requires_review=False,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )

        samples = prepare_semantic_inputs(
            preprocessed,
            context_window=self._settings.ml_context_window,
        )
        if not samples:
            return SemanticAuditOutput(
                call_id=preprocessed.call_id,
                model_version=self._settings.ml_model_version,
                backend_used="none",
                inference_succeeded=True,
                requires_review=False,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )

        try:
            classifier = self._get_classifier()
            predictions = classifier.predict_batch(samples)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.exception(
                "Semantic ML inference failed; routing call safely for review",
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
                latency_ms=elapsed_ms,
            )

        violations: list[Violation] = []
        review_reasons: list[str] = []
        requires_review = False

        for sample, pred in zip(samples, predictions):
            violation = classifier.prediction_to_violation(sample, pred)
            if violation is not None:
                violations.append(violation)
            if pred.requires_review:
                requires_review = True
                if pred.predicted_label == SemanticLabel.SAFE:
                    review_reasons.append(
                        f"Uncertain SAFE classification at utterance {pred.utterance_index} "
                        f"(confidence={pred.confidence:.4f}, threshold={classifier.confidence_threshold:.2f})."
                    )
                else:
                    review_reasons.append(
                        f"Uncertain semantic signal {pred.predicted_label.value} at utterance "
                        f"{pred.utterance_index} (confidence={pred.confidence:.4f}, "
                        f"threshold={classifier.confidence_threshold:.2f})."
                    )

        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return SemanticAuditOutput(
            call_id=preprocessed.call_id,
            model_version=classifier.bundle.model_version,
            backend_used=classifier.bundle.backend_type,
            inference_succeeded=True,
            requires_review=requires_review,
            predictions=predictions,
            violations=violations,
            review_reasons=review_reasons,
            latency_ms=elapsed_ms,
        )

    def analyze_utterance_samples(
        self,
        samples: list[SemanticInputSample],
    ) -> list[SemanticPrediction]:
        """Direct batch scoring helper for evaluation and latency benchmarking."""
        classifier = self._get_classifier()
        return classifier.predict_batch(samples)
