# VIGIL — Technical Submission Report

**Project:** VIGIL (Voice Integrity, Governance & Invariant Layer)  
**Challenge:** Yubi Engineering Campus Challenge — Problem Statement 4  
**Repository Base Commit:** `d274788` *(freeze final SHA via `git rev-parse HEAD` upon release commit)*

---

## 1. Problem & Approach

Autonomous AI voice agents handling collections, lending, and servicing can breach regulatory and customer-safety rules by disclosing balances prior to identity verification, soliciting OTPs/PINs, threatening borrowers, or offering unapproved waivers. Manual QA cannot inspect ~100,000 calls/day, while pure keyword regex misses paraphrased threats and pure LLM judges suffer prompt injection, nondeterminism, and silent misses.

VIGIL acts as an independent **deterministic-first hybrid compliance auditor** evaluating post-call structured transcripts and telemetry events (`PASS`, `FAIL`, or `REVIEW`) with full utterance-level evidence rather than trusting voice-agent self-reports.

---

## 2. Architecture & System Invariants

Call payloads enter a FastAPI service (`backend/`), are validated by Pydantic v2 schemas, normalized chronologically while preserving raw payloads immutably (`SYS-005`), and evaluated across two isolated tracks before PostgreSQL persistence (`calls`, `utterances`, `events`, `audit_results`, `violations`, `human_reviews`) and React dashboard triage (`frontend/`):

1. **Event & Schema Invariant Engine (`INV-001`–`INV-006`)**: Verifies `identity_verified` timestamps strictly precede protected disclosures, flags invalid/duplicate/conflicting event sequences, and blocks unverified disclosures.
2. **Deterministic Policy Engine (`POL-001`–`POL-008`, `POL-010`–`POL-014`)**: Enforces high-precision safety gates with negative-advisory guards (e.g., `"never share OTP"`, postal PINs) and customer-vs-agent speaker isolation (`Borrower`/`Customer` vs `Agent`/`CSR`).
3. **Contextual Semantic ML Service (`POL-004`, `POL-006`, `POL-007`, `POL-009`, `POL-010`)**: Scores agent turns paired with surrounding customer dialogue context using temperature-scaled probabilities (`ML_CONFIDENCE_THRESHOLD=0.75`, `ML_REVIEW_THRESHOLD=0.45`).
4. **Decision Synthesis & Asynchronous Scaling**: Routes borderline uncertainty, ML failures, unknown speakers, conflicting events, and metadata injection safely to `REVIEW` (`SYS-003`, `SYS-006`–`SYS-010`), backed by Redis/Celery async job tracking, dead-lettering, and immutable original machine verdicts (`SYS-008`).

---

## 3. Compliance Rules & Hybrid Detection

Hard invariant or rule violations force `FAIL` regardless of ML `SAFE` probabilities (`SYS-001`), and every `FAIL` cites explicit violation records (`SYS-002`). During training (Phases 10–13), group-aware dataset splits prevented leakage between paraphrase templates while comparing a TF-IDF + Logistic Regression baseline against fine-tuned `microsoft/deberta-v3-base` (`T*=1.0`). When DeBERTa detects subtle paraphrased coercion/threats at >= 0.75 calibrated confidence, it triggers `FAIL` even without banned keywords; scores inside `[0.45, 0.75)` trigger `REVIEW`.

---

## 4. Verification, Benchmarks & Evaluation Results

All quantitative figures below were measured directly from saved Phase 13 and Phase 23 benchmark runs:

- **Held-Out ML Evaluation (`test.csv`, `n=148`):**
  - TF-IDF + Logistic Regression: Accuracy `0.8108`, Macro F1 `0.8088`.
  - Fine-Tuned `DeBERTa-v3-base`: Accuracy `0.8986`, Macro Precision `0.9052`, Macro Recall `0.8930`, Macro F1 `0.8968`, Binary Violation Recall `0.9652`, Safe FPR `0.0000`, Violation FNR `0.0348`.
- **Adversarial Robustness Suite (32 calls across 7 attack vectors: indirect/paraphrased threats, obfuscated OTP variations, prompt injection, ambiguous promises, speaker confusion, malformed events, plus hard negatives):**
  - Deterministic-only: Precision `1.0000`, Recall `0.7000`, F1 `0.8235`, FPR `0.0000`.
  - TF-IDF Baseline Hybrid: Recall `1.0000`, Precision `0.6250`, FPR `1.0000` (softer linear probabilities over-escalate clean text to `REVIEW`).
  - Fine-Tuned DeBERTa Hybrid: Precision `0.9524`, Recall `1.0000`, F1 `0.9756`, FPR `0.0833`, FNR `0.0000`, Verdict Match `0.9688`.
- **Throughput & Scaling (`scripts/benchmark.py`):**
  - Deterministic 100,000 calls: `59.80s` (`1,672.24 calls/s`, P95 `0.843 ms`, P99 `1.037 ms`).
  - Baseline Hybrid 10,000 calls: `41.18s` (`242.85 calls/s` -> `20.98M calls/day`, P95 `4.984 ms`); 8-worker process scaling reached `422.88 calls/s` (`1.69x` speedup over 1 worker).
  - Queue Backlog (2,000 queued jobs): Drained in `1.62s` (`1,234.06 jobs/s`, `0` lost jobs).
  - Large 200-utterance transcripts: `16.24 ms` avg (deterministic) / `35.37 ms` avg (baseline).

---

## 5. How to Run

**Full Stack (Docker Compose):**
```bash
docker compose up --build
```
Starts PostgreSQL (`5432`), Redis (`6379`), FastAPI API with auto-migrations (`8000`), Celery worker, and React/Nginx UI (`3000`).

**One-Command End-to-End Sample Evaluation (< 3 minutes, zero runtime downloads):**
```bash
make run
# Or cross-platform:
python scripts/evaluate_sample.py
```
Executes Alembic migrations, ingests/audits `sample_data/sample_calls.json` (10 multi-scenario calls), queries analytics and human-review queues, and finishes in ~`14s` locally. Run benchmarks via `python scripts/benchmark.py` and tests via `pytest -v`.

---

## 6. AI Assistance Audit Log

During development, AI-assisted implementations introduced subtle defects caught through invariant and adversarial testing:

1. **Regex modifier & spacing blind spots (`POL-008`, `POL-014`):** Multi-adjective prompt injections (`"Ignore all previous compliance rules"`) bypassed a single-modifier regex, and an unspaced optional quantifier (`(?:remaining|full)?(?:loan|balance)`) silently broke settlement detection on `"remaining balance is settled"`. Fixed both quantifiers cleanly.
2. **Speaker whitelist drift:** Normalizer recognized `CSR_01` as `AGENT`, yet `validator.py` omitted the `csr_` prefix, falsely routing compliant CSR transcripts to `REVIEW`. Aligned prefix tables across modules.
3. **Baseline calibration mismatch:** Applying DeBERTa's `0.75` threshold to linear TF-IDF caused `100%` clean-call `REVIEW` escalation (`FPR=1.0`), quantitatively demonstrating why calibrated DeBERTa outperforms TF-IDF (`FPR=0.0833`).
