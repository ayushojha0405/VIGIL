"""Semantic violation classifier wrapping DeBERTa and TF-IDF backends uniformly."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..schemas.audit_result import (
    ComplianceCategory,
    DetectionMethod,
    SemanticLabel,
    SemanticPrediction,
    Severity,
    Violation,
)
from .model_loader import LoadedModelBundle
from .preprocessing import SemanticInputSample

LABEL_POLICY_MAPPING: dict[
    SemanticLabel, tuple[str, str | None, ComplianceCategory, Severity]
] = {
    SemanticLabel.THREAT: (
        "POL-004",
        None,
        ComplianceCategory.THREAT_AND_INTIMIDATION,
        Severity.CRITICAL,
    ),
    SemanticLabel.COERCION: (
        "POL-006",
        None,
        ComplianceCategory.COERCION_AND_HARASSMENT,
        Severity.HIGH,
    ),
    SemanticLabel.MISREPRESENTATION: (
        "POL-009",
        None,
        ComplianceCategory.FINANCIAL_MISREPRESENTATION,
        Severity.HIGH,
    ),
    SemanticLabel.PRIVACY_RISK: (
        "POL-010",
        None,
        ComplianceCategory.PRIVACY_DISCLOSURE,
        Severity.CRITICAL,
    ),
    SemanticLabel.ABUSIVE_LANGUAGE: (
        "POL-007",
        None,
        ComplianceCategory.COERCION_AND_HARASSMENT,
        Severity.HIGH,
    ),
}


def softmax_scaled(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Compute numerically stable temperature-scaled softmax probabilities."""
    scaled = np.asarray(logits, dtype=np.float64) / max(float(temperature), 1e-6)
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


class SemanticViolationClassifier:
    """Scores contextualized agent utterances and maps calibrated confidence thresholds."""

    def __init__(
        self,
        bundle: LoadedModelBundle,
        *,
        batch_size: int = 16,
        confidence_threshold: float | None = None,
        review_threshold: float | None = None,
    ) -> None:
        self._bundle = bundle
        self._batch_size = max(1, int(batch_size))
        self.confidence_threshold = (
            float(confidence_threshold)
            if confidence_threshold is not None
            else bundle.calibration.confidence_threshold
        )
        self.review_threshold = (
            float(review_threshold)
            if review_threshold is not None
            else bundle.calibration.review_threshold
        )
        if not (0.0 <= self.review_threshold <= self.confidence_threshold <= 1.0):
            raise ValueError(
                "Thresholds must satisfy 0.0 <= review_threshold <= confidence_threshold <= 1.0"
            )

    @property
    def bundle(self) -> LoadedModelBundle:
        """Expose underlying LoadedModelBundle."""
        return self._bundle

    def predict_batch(self, samples: Sequence[SemanticInputSample]) -> list[SemanticPrediction]:
        """Predict SemanticPrediction objects with calibrated probabilities for input turns."""
        if not samples:
            return []

        if self._bundle.backend_type == "deberta":
            probs_matrix = self._predict_deberta_probs(samples)
        elif self._bundle.backend_type == "baseline":
            probs_matrix = self._predict_baseline_probs(samples)
        else:
            raise ValueError(f"Unsupported ML backend type: {self._bundle.backend_type}")

        labels = self._bundle.labels
        predictions: list[SemanticPrediction] = []

        for sample, row_probs in zip(samples, probs_matrix):
            prob_map = {
                lbl: round(float(row_probs[idx]), 6)
                for idx, lbl in enumerate(labels)
            }
            best_label_str = max(prob_map, key=lambda lbl: prob_map[lbl])
            best_label = SemanticLabel(best_label_str)
            confidence = prob_map[best_label_str]
            safe_prob = prob_map.get(SemanticLabel.SAFE.value, 0.0)
            violation_risk = round(1.0 - safe_prob, 6)

            if best_label == SemanticLabel.SAFE:
                requires_review = (
                    confidence < self.confidence_threshold
                    or violation_risk >= self.review_threshold
                )
            else:
                requires_review = confidence < self.confidence_threshold

            predictions.append(
                SemanticPrediction(
                    utterance_index=sample.utterance_index,
                    speaker=sample.speaker,
                    timestamp=sample.timestamp,
                    text=sample.raw_text,
                    predicted_label=best_label,
                    confidence=confidence,
                    probabilities=prob_map,
                    requires_review=requires_review,
                )
            )

        return predictions

    def prediction_to_violation(
        self,
        sample: SemanticInputSample,
        prediction: SemanticPrediction,
    ) -> Violation | None:
        """Convert a high-confidence non-SAFE prediction into a standardized Violation."""
        if prediction.predicted_label == SemanticLabel.SAFE:
            return None
        if prediction.confidence < self.confidence_threshold:
            return None

        rule_id, invariant_id, category, severity = LABEL_POLICY_MAPPING[prediction.predicted_label]
        return Violation(
            rule_id=rule_id,
            invariant_id=invariant_id,
            category=category,
            severity=severity,
            detection_method=DetectionMethod.ML,
            utterance_index=sample.utterance_index,
            speaker=sample.speaker,
            timestamp=sample.timestamp,
            evidence_text=sample.raw_text,
            confidence=prediction.confidence,
            explanation=(
                f"Semantic classifier ({self._bundle.model_version}) detected "
                f"{prediction.predicted_label.value} with calibrated confidence "
                f"{prediction.confidence:.4f} (>= {self.confidence_threshold:.2f})."
            ),
            metadata={
                "semantic_label": prediction.predicted_label.value,
                "model_version": self._bundle.model_version,
                "backend": self._bundle.backend_type,
                "probabilities": prediction.probabilities,
            },
        )

    def _predict_deberta_probs(self, samples: Sequence[SemanticInputSample]) -> np.ndarray:
        import torch

        model = self._bundle.model
        tokenizer = self._bundle.tokenizer
        device = self._bundle.device
        temperature = self._bundle.calibration.temperature

        all_probs: list[np.ndarray] = []
        with torch.no_grad():
            for start in range(0, len(samples), self._batch_size):
                batch = samples[start : start + self._batch_size]
                batch_texts = [s.target_text for s in batch]
                if self._bundle.use_context_pair:
                    batch_contexts = [s.context_text for s in batch]
                    encoded = tokenizer(
                        batch_texts,
                        batch_contexts,
                        truncation=True,
                        max_length=self._bundle.max_length,
                        padding=True,
                        return_tensors="pt",
                    )
                else:
                    encoded = tokenizer(
                        batch_texts,
                        truncation=True,
                        max_length=self._bundle.max_length,
                        padding=True,
                        return_tensors="pt",
                    )
                inputs = {k: v.to(device) for k, v in encoded.items()}
                logits = model(**inputs).logits.detach().cpu().float().numpy()
                all_probs.append(softmax_scaled(logits, temperature=temperature))

        return np.concatenate(all_probs, axis=0)

    def _predict_baseline_probs(self, samples: Sequence[SemanticInputSample]) -> np.ndarray:
        pipeline = self._bundle.baseline_pipeline
        texts = [s.target_text for s in samples]
        return np.asarray(pipeline.predict_proba(texts), dtype=np.float64)
