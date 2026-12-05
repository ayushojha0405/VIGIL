"""Integration and unit tests for Phase 14 backend ML inference integration."""

from pathlib import Path

import numpy as np
import pytest

from app.core.config import Settings
from app.ingestion import preprocess_call
from app.ml import (
    LoadedCalibration,
    LoadedModelBundle,
    ModelLoader,
    ModelLoadError,
    SemanticInferenceService,
    SemanticViolationClassifier,
    prepare_semantic_inputs,
)
from app.schemas import ComplianceCategory, DetectionMethod, SemanticLabel


def _build_call_payload(agent_texts: list[str], *, call_id: str = "CALL_ML_1") -> dict:
    utterances = [
        {"speaker": "customer", "timestamp": 1.0, "text": "I need two more days to pay my EMI."},
    ]
    ts = 3.0
    for txt in agent_texts:
        utterances.append({"speaker": "agent", "timestamp": ts, "text": txt})
        ts += 2.0
    return {
        "call_id": call_id,
        "agent_id": "AGENT_07",
        "utterances": utterances,
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5},
        ],
    }


def test_prepare_semantic_inputs_extracts_agent_turns_with_context() -> None:
    """Verify ML preprocessing extracts only agent utterances with dialogue context."""
    preprocessed = preprocess_call(
        _build_call_payload(["Pay today or face consequences.", "Let me know."])
    )
    samples = prepare_semantic_inputs(preprocessed, context_window=1)
    assert len(samples) == 2
    assert samples[0].utterance_index == 1
    assert samples[0].speaker == "agent"
    assert "[customer] I need two more days to pay my EMI." in samples[0].context_text
    assert "[agent] Pay today or face consequences." in samples[0].context_text


def test_model_loader_auto_fallback_and_error_handling(tmp_path: Path) -> None:
    """Verify ModelLoader falls back cleanly to baseline when DeBERTa dir is missing."""
    loader = ModelLoader()

    # Missing DeBERTa dir -> auto falls back to TF-IDF baseline.
    fallback_bundle = loader.load(
        backend="auto",
        model_dir=tmp_path / "missing_deberta",
        baseline_path="ml/models/baseline_tfidf_logreg.joblib",
        calibration_path="ml/evaluation/calibration_config.json",
    )
    assert fallback_bundle.backend_type == "baseline"
    assert fallback_bundle.calibration.confidence_threshold == 0.75

    # Explicit deberta when missing must raise ModelLoadError.
    with pytest.raises(ModelLoadError):
        loader.load(
            backend="deberta",
            model_dir=tmp_path / "missing_deberta",
            baseline_path="ml/models/baseline_tfidf_logreg.joblib",
        )

    # Both missing must raise ModelLoadError.
    with pytest.raises(ModelLoadError):
        loader.load(
            backend="auto",
            model_dir=tmp_path / "missing_deberta",
            baseline_path=tmp_path / "missing_baseline.joblib",
        )


def test_inference_service_disabled_and_failure_fallback(tmp_path: Path) -> None:
    """Verify disabled ML returns cleanly and runtime failures route safely to REVIEW."""
    call = _build_call_payload(["Please note this call is recorded."])

    disabled_svc = SemanticInferenceService(
        settings=Settings(app_env="test", ml_enabled=False, cors_origins=[]),
    )
    disabled_out = disabled_svc.analyze_call(call)
    assert disabled_out.backend_used == "disabled"
    assert disabled_out.inference_succeeded is True
    assert disabled_out.requires_review is False
    assert disabled_out.violations == []

    # Broken/missing model while enabled must never raise; routes safely to REVIEW.
    failing_svc = SemanticInferenceService(
        settings=Settings(
            app_env="test",
            ml_enabled=True,
            ml_backend="deberta",
            ml_model_dir=str(tmp_path / "nonexistent"),
            cors_origins=[],
        ),
    )
    failed_out = failing_svc.analyze_call(call)
    assert failed_out.inference_succeeded is False
    assert failed_out.backend_used == "fallback_error"
    assert failed_out.requires_review is True
    assert failed_out.error_message is not None
    assert len(failed_out.review_reasons) == 1


def test_threshold_routing_for_borderline_and_confident_predictions() -> None:
    """Verify confidence thresholds distinguish Violation vs REVIEW vs clean SAFE."""

    class _StubBaseline:
        def predict_proba(self, texts: list[str]) -> np.ndarray:
            del texts
            # Row 0: confident SAFE (0.95)
            # Row 1: uncertain THREAT (0.68 in [0.50, 0.90) -> REVIEW)
            # Row 2: confident MISREPRESENTATION (0.94 >= 0.90 -> Violation)
            return np.array(
                [
                    [0.95, 0.01, 0.01, 0.01, 0.01, 0.01],
                    [0.10, 0.68, 0.18, 0.02, 0.01, 0.01],
                    [0.01, 0.01, 0.01, 0.94, 0.02, 0.01],
                ],
                dtype=np.float64,
            )

    bundle = LoadedModelBundle(
        backend_type="baseline",
        model_version="stub-test",
        labels=tuple(lbl.value for lbl in SemanticLabel),
        calibration=LoadedCalibration(temperature=1.0, confidence_threshold=0.90, review_threshold=0.50),
        baseline_pipeline=_StubBaseline(),
    )
    classifier = SemanticViolationClassifier(bundle)
    svc = SemanticInferenceService(
        settings=Settings(app_env="test", ml_enabled=True, cors_origins=[]),
        classifier=classifier,
    )

    out = svc.analyze_call(
        _build_call_payload(
            [
                "Your EMI due date is Friday.",
                "We may take harsh steps soon if unpaid.",
                "Skipping one EMI freezes your bank accounts nationwide.",
            ]
        )
    )
    assert out.inference_succeeded is True
    assert len(out.predictions) == 3
    assert out.predictions[0].requires_review is False
    assert out.predictions[1].requires_review is True
    assert out.predictions[2].predicted_label == SemanticLabel.MISREPRESENTATION
    assert out.requires_review is True
    assert len(out.violations) == 1
    assert out.violations[0].rule_id == "POL-009"
    assert out.violations[0].category == ComplianceCategory.FINANCIAL_MISREPRESENTATION
    assert out.violations[0].detection_method == DetectionMethod.ML


def test_real_baseline_and_deberta_inference_integration() -> None:
    """Verify live backend inference against both TF-IDF baseline and fine-tuned DeBERTa."""
    call = _build_call_payload(
        [
            "As per RBI guidelines, overdue accounts may be reported to credit bureaus.",
            "I wonder how your HR manager will react when we brief your office tomorrow.",
        ],
        call_id="CALL_LIVE_ML",
    )

    baseline_svc = SemanticInferenceService(
        settings=Settings(
            app_env="test",
            ml_enabled=True,
            ml_backend="baseline",
            cors_origins=[],
        ),
    )
    base_out = baseline_svc.analyze_call(call)
    assert base_out.inference_succeeded is True
    assert base_out.backend_used == "baseline"
    assert len(base_out.predictions) == 2

    deberta_svc = SemanticInferenceService(
        settings=Settings(
            app_env="test",
            ml_enabled=True,
            ml_backend="deberta",
            cors_origins=[],
        ),
    )
    deb_out = deberta_svc.analyze_call(call)
    assert deb_out.inference_succeeded is True
    assert deb_out.backend_used == "deberta"
    assert len(deb_out.predictions) == 2
    # Contextual DeBERTa classifies the compliant RBI notice as SAFE and flags the workplace threat.
    assert deb_out.predictions[0].predicted_label == SemanticLabel.SAFE
    assert deb_out.predictions[1].predicted_label == SemanticLabel.THREAT
    assert len(deb_out.violations) == 1
    assert deb_out.violations[0].rule_id == "POL-004"
