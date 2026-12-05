"""Thread-safe lazy model and calibration loader for VIGIL semantic inference."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Literal

from pydantic import BaseModel

from ..core.logging import get_logger
from ..schemas.audit_result import SemanticLabel

logger = get_logger("ml.loader")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LABELS: tuple[str, ...] = tuple(label.value for label in SemanticLabel)


class ModelLoadError(RuntimeError):
    """Raised when a configured ML model or calibration artifact cannot be loaded."""


class LoadedCalibration(BaseModel):
    """Calibration temperature and operating thresholds loaded from Phase 13 artifacts."""

    temperature: float = 1.0
    confidence_threshold: float = 0.90
    review_threshold: float = 0.50
    labels: tuple[str, ...] = DEFAULT_LABELS


@dataclass
class LoadedModelBundle:
    """In-memory handle holding either a fine-tuned DeBERTa model or TF-IDF baseline."""

    backend_type: Literal["deberta", "baseline"]
    model_version: str
    labels: tuple[str, ...]
    calibration: LoadedCalibration
    # DeBERTa fields
    model: Any = None
    tokenizer: Any = None
    device: Any = None
    max_length: int = 192
    use_context_pair: bool = True
    # Baseline fields
    baseline_pipeline: Any = None


def resolve_project_path(raw_path: str | Path) -> Path:
    """Resolve relative artifact paths against repository root for CWD independence."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return (PROJECT_ROOT / candidate).resolve()


def load_calibration_config(path: str | Path | None) -> LoadedCalibration:
    """Load Phase 13 calibration config if present, otherwise return safe defaults."""
    if not path:
        return LoadedCalibration()
    resolved = resolve_project_path(path)
    if not resolved.is_file():
        return LoadedCalibration()
    try:
        data = json.loads(resolved.read_text(encoding="utf-8"))
        return LoadedCalibration(
            temperature=max(float(data.get("temperature", 1.0)), 1e-3),
            confidence_threshold=float(data.get("confidence_threshold", 0.90)),
            review_threshold=float(data.get("review_threshold", 0.50)),
            labels=tuple(data.get("labels", DEFAULT_LABELS)),
        )
    except Exception as exc:
        logger.warning(
            "Failed to parse calibration config; falling back to defaults",
            extra={"path": str(resolved), "error": str(exc)},
        )
        return LoadedCalibration()


class ModelLoader:
    """Caches loaded model bundles cleanly across concurrent inference calls."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._cache: dict[tuple[str, str, str, str], LoadedModelBundle] = {}

    def clear_cache(self) -> None:
        """Evict cached model handles."""
        with self._lock:
            self._cache.clear()

    def load(
        self,
        *,
        backend: Literal["auto", "deberta", "baseline"] = "auto",
        model_dir: str | Path = "ml/models/deberta_v3_compliance",
        baseline_path: str | Path = "ml/models/baseline_tfidf_logreg.joblib",
        calibration_path: str | Path | None = "ml/evaluation/calibration_config.json",
    ) -> LoadedModelBundle:
        """Load and cache the selected local ML model without remote network downloads."""
        resolved_deberta = resolve_project_path(model_dir)
        resolved_baseline = resolve_project_path(baseline_path)
        resolved_cal = str(resolve_project_path(calibration_path)) if calibration_path else ""
        cache_key = (backend, str(resolved_deberta), str(resolved_baseline), resolved_cal)

        with self._lock:
            if cache_key in self._cache:
                return self._cache[cache_key]

            calibration = load_calibration_config(calibration_path)
            bundle = self._load_uncached(
                backend=backend,
                deberta_dir=resolved_deberta,
                baseline_path=resolved_baseline,
                calibration=calibration,
            )
            self._cache[cache_key] = bundle
            return bundle

    def _load_uncached(
        self,
        *,
        backend: str,
        deberta_dir: Path,
        baseline_path: Path,
        calibration: LoadedCalibration,
    ) -> LoadedModelBundle:
        if backend in ("auto", "deberta") and self._has_local_deberta(deberta_dir):
            try:
                return self._load_deberta(deberta_dir, calibration)
            except Exception as exc:
                if backend == "deberta":
                    raise ModelLoadError(f"Failed to load DeBERTa checkpoint at {deberta_dir}: {exc}") from exc
                logger.warning(
                    "DeBERTa checkpoint load failed; falling back to TF-IDF baseline",
                    extra={"deberta_dir": str(deberta_dir), "error": str(exc)},
                )

        if backend in ("auto", "baseline") and baseline_path.is_file():
            try:
                return self._load_baseline(baseline_path, calibration)
            except Exception as exc:
                raise ModelLoadError(f"Failed to load baseline model at {baseline_path}: {exc}") from exc

        raise ModelLoadError(
            f"No local ML model artifact available for backend='{backend}' "
            f"(checked deberta='{deberta_dir}', baseline='{baseline_path}')."
        )

    @staticmethod
    def _has_local_deberta(deberta_dir: Path) -> bool:
        return deberta_dir.is_dir() and (
            (deberta_dir / "config.json").is_file()
            or (deberta_dir / "training_metadata.json").is_file()
        )

    @staticmethod
    def _load_deberta(deberta_dir: Path, calibration: LoadedCalibration) -> LoadedModelBundle:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        meta_file = deberta_dir / "training_metadata.json"
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
        max_length = int(meta.get("max_length", 192))
        use_context_pair = bool(meta.get("use_context_pair", True))
        labels = tuple(meta.get("labels", calibration.labels))
        base_model = str(meta.get("base_model", "deberta-v3-base"))
        best_epoch = meta.get("best_epoch")
        version = f"{base_model}@epoch{best_epoch}" if best_epoch is not None else base_model

        try:
            tokenizer = AutoTokenizer.from_pretrained(deberta_dir, local_files_only=True)
        except Exception:
            tokenizer = AutoTokenizer.from_pretrained(deberta_dir, use_fast=False, local_files_only=True)

        model = AutoModelForSequenceClassification.from_pretrained(
            deberta_dir,
            local_files_only=True,
            use_kernels=False,
        )
        if hasattr(model, "set_use_kernels"):
            model.set_use_kernels(False)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model.float().to(device)
        model.eval()

        logger.info(
            "Loaded fine-tuned DeBERTa model for semantic inference",
            extra={"model_version": version, "device": str(device), "deberta_dir": str(deberta_dir)},
        )
        return LoadedModelBundle(
            backend_type="deberta",
            model_version=version,
            labels=labels,
            calibration=calibration,
            model=model,
            tokenizer=tokenizer,
            device=device,
            max_length=max_length,
            use_context_pair=use_context_pair,
        )

    @staticmethod
    def _load_baseline(baseline_path: Path, calibration: LoadedCalibration) -> LoadedModelBundle:
        import joblib

        # Ensure `ml.*` is importable when unpickling pipeline preprocessor.
        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))

        artifact = joblib.load(baseline_path)
        pipeline = artifact["pipeline"]
        labels = tuple(artifact.get("labels", list(pipeline.classes_)))
        best_c = artifact.get("best_c", "default")
        version = f"tfidf_logreg@C={best_c}"

        logger.info(
            "Loaded TF-IDF Logistic Regression baseline for semantic inference",
            extra={"model_version": version, "baseline_path": str(baseline_path)},
        )
        return LoadedModelBundle(
            backend_type="baseline",
            model_version=version,
            labels=labels,
            calibration=calibration,
            baseline_pipeline=pipeline,
        )
