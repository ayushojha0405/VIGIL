# VIGIL — Architecture Decision Records (ADRs)

This document records foundational design choices made in Phase 3 so that implementation across Stages 1–6 remains cohesive and verifiable.

---

## ADR-001: Hybrid Deterministic + Semantic ML Architecture
- **Status:** Accepted
- **Context:** Voice-agent compliance failures span both explicit structural/lexical breaches (OTP requests, disclosing loan balances prior to `identity_verified`) and context-dependent linguistic violations (paraphrased threats, subtle coercion, misleading settlement claims). Pure regex rules miss paraphrases; pure ML classifiers can hallucinate, miss exact event sequences, or fail silently under uncertainty.
- **Decision:** Run a two-track evaluation after normalization and event validation:
  1. **Event Invariant Engine & Deterministic Rule Engine** (authoritative hard safety boundaries).
  2. **Semantic ML Classifier** (contextual text classification with calibrated probabilities).
  Confirmed deterministic/invariant violations always force `FAIL` and cannot be overridden by ML `SAFE` scores.
- **Consequences:**
  - Deterministic auditing works standalone at Milestone 1 (Phase 9) before any ML model is trained.
  - Safety guarantees remain intact even when ML is unavailable or low-confidence.

---

## ADR-002: Three-State Verdict (`PASS` / `FAIL` / `REVIEW`) with Uncertainty Routing
- **Status:** Accepted
- **Context:** Binary `PASS`/`FAIL` auditing either creates unacceptable false negatives (silent misses on ambiguous calls) or overwhelming false positives when classifier confidence is borderline or event logs are incomplete.
- **Decision:** Introduce a mandatory third state, `REVIEW`, triggered when:
  - Semantic ML probability for a violation class falls inside the ambiguity band `[ML_REVIEW_THRESHOLD, ML_CONFIDENCE_THRESHOLD)`.
  - Required operational event telemetry is missing or inconclusive rather than demonstrably compliant.
  - Semantic inference fails or times out on a transcript that passed deterministic checks.
- **Consequences:** Guarantees missing/ambiguous evidence never silently degrades into `PASS`, and enables targeted human-in-the-loop triage.

---

## ADR-003: Immutable Evidence & Original Verdict Preservation
- **Status:** Accepted
- **Context:** Regulatory and engineering audits require proving both what the voice agent actually said and what the automated auditor originally concluded.
- **Decision:**
  - Transcript normalization must produce a derived structure and **never mutate** the stored raw transcript payload.
  - Human review submissions (`POST /api/v1/reviews/{call_id}/decision`) append a review record and update final disposition while preserving `original_machine_verdict`, `policy_version`, and `model_version`.
- **Consequences:** Full audit lineage and reproducibility across policy/model upgrades.

---

## ADR-004: Baseline-First ML Progression & Offline Three-Minute Evaluation
- **Status:** Accepted
- **Context:** Jumping directly to a large transformer obscures dataset flaws and class bottlenecks. Furthermore, the Yubi challenge requires end-to-end sample execution under **3 minutes**, making multi-hundred-megabyte runtime model downloads fragile.
- **Decision:**
  1. Split datasets strictly by conversation/paraphrase group to prevent leakage.
  2. Train and evaluate a fast **TF-IDF + Logistic Regression** baseline (Phase 11) before fine-tuning **`DeBERTa-v3-base`** (Phase 12) and calibrating thresholds (Phase 13).
  3. Support deterministic fallback + local lightweight/ONNX or cached artifact loading (`ML_ENABLED` flag) so `make run` executes end-to-end well under 3 minutes without internet downloads at runtime.
- **Consequences:** Measurable comparative ML justification (`baseline` vs `DeBERTa`) and fast, deterministic evaluation runs.

---

## ADR-005: Modular Synchronous Core with Pluggable Async Persistence
- **Status:** Accepted
- **Context:** Early stages (Phases 4–15) focus on audit correctness and rapid testing without database/broker overhead, whereas production scale (~100,000 calls/day) requires PostgreSQL persistence and Redis/Celery asynchronous workers (Phases 16–17).
- **Decision:** Decouple repository interfaces and pipeline execution from HTTP endpoints and Celery task wrappers. Initially back calls with an in-memory repository (Phase 6), then swap in SQLAlchemy/PostgreSQL repositories (Phase 16) and Celery workers (Phase 17) without rewriting `invariants/`, `rules/`, or `engine/`.
- **Consequences:** Clean unit/invariant testability in memory and seamless transition to persistent asynchronous production execution.

---

## ADR-006: Repository Module Organization
- **Status:** Accepted
- **Context:** [ROADMAP.md](../ROADMAP.md) places backend packages under `backend/app/` (`schemas/`, `ingestion/`, `invariants/`, `rules/`, `ml/`, `engine/`), ML research/training under `ml/`, UI under `frontend/`, and tests under `tests/`, while the high-level diagram in [PROJECT_DESCRIPTION.md](../PROJECT_DESCRIPTION.md) depicts `src/`.
- **Decision:** Follow the concrete 24-phase layout (`backend/app/`, `ml/`, `frontend/`, `tests/`, `sample_data/`, `docs/`) so every phase maps one-to-one with [ROADMAP.md](../ROADMAP.md), keeping Python package boundaries clean via `pyproject.toml` (`pythonpath = [".", "backend"]`).
- **Consequences:** Zero path ambiguity across Phases 4–24 while maintaining every module boundary specified in the project context.
