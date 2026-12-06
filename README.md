# VIGIL — Voice Integrity, Governance & Invariant Layer

**AI Voice Agent Safety & Invariant Verification Platform**  
*Yubi Engineering Campus Challenge — Problem Statement 4*

VIGIL is an independent compliance auditing and safety verification platform for autonomous AI voice agents. Rather than acting as a voice agent itself, VIGIL evaluates voice-agent conversation transcripts and structured operational events to verify critical safety invariants, detect policy violations, and emit explainable, evidence-backed audit decisions.

---

## Overview

Customer-facing AI voice agents operating in lending, collections, and financial support carry high compliance risk. Automated auditing must catch violations reliably at scale (**~100,000 calls/day**) without relying blindly on fragile keyword checks or opaque LLM judgments alone.

VIGIL enforces a **deterministic-first, hybrid verification pipeline**:

1. **Transcript Validation & Normalization:** Validates structured call payloads, canonicalizes speakers and timestamps, and preserves original transcript evidence immutably.
2. **Event & Invariant Verification:** Enforces strict operational sequencing (e.g., identity verification must precede protected account disclosures) and detects missing, duplicate, or contradictory events.
3. **Deterministic Rule Engine:** Applies explicit policy rules for clear-cut breaches such as OTP/PIN solicitation, unauthorized financial commitments, explicit threats, and missing mandatory disclosures.
4. **Semantic ML Classification:** Identifies paraphrased threats, coercion, abusive language, privacy risks, and contextual misrepresentation using calibrated NLP classifiers.
5. **Hybrid Decision Engine:** Synthesizes deterministic findings and ML confidence scores into a reproducible **`PASS`**, **`FAIL`**, or **`REVIEW`** verdict with exact utterance evidence.

---

## Audit Verdicts & Safety Guarantees

| Verdict | Meaning |
| :--- | :--- |
| **`PASS`** | Zero rule or invariant violations, consistent event telemetry, and clean semantic classification. |
| **`FAIL`** | One or more confirmed invariant, deterministic rule, or high-confidence semantic violations, backed by traceable evidence. |
| **`REVIEW`** | Low/borderline semantic confidence, incomplete or contradictory event telemetry, or uncertain evidence requiring human inspection. |

### Non-Negotiable Principles
- **Deterministic Boundaries Hold First:** A confirmed hard-rule or invariant violation can never be overridden by an ML `SAFE` prediction.
- **No Silent Passes on Missing Evidence:** Missing or contradictory operational events cannot silently resolve to `PASS`.
- **Immutable Evidence & Audit Lineage:** Raw transcript payloads and original machine-generated verdicts are preserved even after human review overrides.
- **Untrusted Input Isolation:** Transcript text is treated strictly as untrusted data; embedded prompt-injection strings never control auditing behavior.

---

## Architecture

```text
                VOICE AGENT TRANSCRIPTS & EVENTS
                               |
                               v
                INGESTION & SCHEMA VALIDATION
                      (FastAPI + Pydantic)
                               |
                               v
                   TRANSCRIPT NORMALIZATION
               (Preserves Raw Transcript Immutably)
                               |
                               v
                 EVENT VALIDATION & INVARIANTS
                               |
                +--------------+--------------+
                |                             |
                v                             v
         DETERMINISTIC                 SEMANTIC ML
          RULE ENGINE                  CLASSIFIER
                |                             |
                +--------------+--------------+
                               |
                               v
                        DECISION ENGINE
                  (PASS  |  FAIL  |  REVIEW)
                               |
                +--------------+--------------+
                |              |              |
                v              v              v
           POSTGRESQL     REVIEW QUEUE    ANALYTICS UI
          AUDIT STORE    (HUMAN REVIEW)     (REACT)
```

---

## Technology Stack

| Layer | Technology |
| :--- | :--- |
| **API & Validation** | Python 3.12, FastAPI, Pydantic v2, pydantic-settings |
| **Database & ORM** | PostgreSQL, SQLAlchemy, psycopg |
| **Async Processing** | Redis, Celery |
| **ML / NLP** | Scikit-learn (TF-IDF + Logistic Regression baseline), PyTorch, Hugging Face Transformers (`DeBERTa-v3-base`) |
| **Frontend** | React, TypeScript, Tailwind CSS, Recharts |
| **Testing & Packaging** | Pytest, HTTPX, `scripts/benchmark.py`, Docker & Docker Compose |

---

## Repository Structure

```text
VIGIL/
├── backend/                # Modular FastAPI core (`src/` equivalent per ADR-006): schemas, ingestion, invariants, rules, ML & engine
├── frontend/               # React + TypeScript compliance, explorer, analytics & review dashboard (`Dockerfile` + Nginx)
├── ml/                     # Datasets, TF-IDF baseline & DeBERTa-v3 training, calibration & Phase 23 benchmark reports
├── scripts/                # CLI runners: one-command sample evaluator (`evaluate_sample.py`) & scalability benchmarker (`benchmark.py`)
├── tests/                  # Unit, integration, invariant (`INV`/`SYS`), performance & adversarial pytest suites
├── sample_data/            # Sample evaluation calls (`sample_calls.json`) for < 3 minute end-to-end verification
├── docs/                   # Requirements, compliance policies, system invariants, ADRs & benchmark report
├── Dockerfile              # Production backend/worker image with pinned dependencies & offline entrypoint
├── docker-compose.yml      # Full stack: PostgreSQL 16, Redis 7, FastAPI backend, Celery worker & Nginx React UI
├── Makefile                # Automation targets (`make run`, `make test`, `make benchmark`, `make up`)
├── pyproject.toml          # Project metadata and pytest configuration
├── requirements.in         # Core backend, async worker & ML dependency specifications
├── requirements.txt        # Pinned dependency lockfile (`uv pip compile --universal`)
├── .env.example            # Environment variable template
└── SUBMISSION.md           # Technical engineering write-up matching Yubi challenge specification (<= 800 words)
```

---

## Local Development Setup

### Prerequisites
- Python **3.12**
- Git

### Setup Steps

1. **Create and activate a Python 3.12 virtual environment:**
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(Linux / macOS: `python3.12 -m venv .venv && source .venv/bin/activate`)*

2. **Install pinned dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure local environment variables:**
   ```powershell
   Copy-Item .env.example .env
   ```

4. **Run the test suite:**
   ```powershell
   pytest
   ```

5. **Start the FastAPI backend:**
   ```powershell
   uvicorn app.main:app --app-dir backend --reload
   ```
   Verify service health:
   - `GET http://127.0.0.1:8000/health`
   - `GET http://127.0.0.1:8000/api/v1/health`

   Expected response:
   ```json
   {
     "status": "healthy",
     "application": "VIGIL",
     "version": "1.0.0"
   }
   ```

6. **Start the React compliance dashboard (development mode):**
   ```powershell
   Push-Location frontend
   npm install
   npm run dev
   ```
   Dashboard runs at `http://localhost:5173` (proxying `/api` and `/health` to `127.0.0.1:8000`).

---

## One-Command Execution Routine (< 3 Minutes)

Run the full end-to-end sample evaluation across `sample_data/sample_calls.json` (Alembic migrations + FastAPI ingestion, auditing, analytics, and review queue verification without runtime model downloads):

```bash
# Option A: Make (Linux / macOS / WSL)
make run

# Option B: Direct cross-platform Python (~14s locally)
python scripts/evaluate_sample.py

# Option C: Standalone Docker build & sample evaluation run (< 3 minutes)
docker build -t vigil:latest . && docker run --rm vigil:latest python scripts/evaluate_sample.py
```

---

## Docker & Full-Stack Deployment

Launch PostgreSQL 16, Redis 7, FastAPI backend (with automatic `alembic upgrade head`), Celery async worker (`vigil.audits`), and Nginx-served React dashboard (`http://localhost:3000`):

```bash
docker compose up --build
```

> **Offline Model Note:** Large ML artifacts under `ml/models/` are `.gitignored` per repository hygiene rules. Docker defaults to `ML_ENABLED=false` (deterministic + invariant pipeline, zero network downloads). To enable ML scoring in Compose on a fresh clone, train the baseline locally (`python -m ml.training.train_baseline`) or place fine-tuned DeBERTa checkpoints in `ml/models/deberta_v3_compliance/` and start with `ML_ENABLED=true docker compose up --build`.

Verify endpoints once healthy:
- **Dashboard UI:** `http://localhost:3000`
- **Backend Health:** `http://localhost:8000/health`
- **API Docs (Swagger):** `http://localhost:8000/docs`

---

## Adversarial Testing & Scalability Benchmarks (Phase 23)

Reproduce adversarial robustness metrics (32 calls across 7 threat vectors) and performance/concurrency/queue-backlog measurements (1k / 10k / 100k calls + 200-utterance transcripts):

```bash
make benchmark
# Emits ml/evaluation/benchmark_results.json and docs/benchmark_report.md
```

Key measured highlights (full breakdown in [Quantitative Benchmark Report](docs/benchmark_report.md)):
- **Adversarial F1:** `0.9756` (Precision `0.9524`, Recall `1.0000`, FNR `0.0000`) using calibrated Fine-Tuned `DeBERTa-v3-base` + Deterministic Invariant Guardrails.
- **100,000-Call Throughput:** `59.80s` (`1,672.24 calls/s`, P99 `1.037 ms`) deterministic; `242.85 calls/s` single-process / `422.88 calls/s` (`1.69x` scaling across 8 workers) with TF-IDF Hybrid ML; `1,234.06 jobs/s` queue drain (`0` lost jobs).

---

## Documentation

- [Technical Submission Report (<= 800 words)](SUBMISSION.md)
- [Quantitative Performance & Adversarial Report](docs/benchmark_report.md)
- [Software Requirements Specification](docs/requirements.md)
- [Compliance Policies & Rule Catalog (`POL-001` – `POL-014`)](docs/compliance_policies.md)
- [System Invariants (`INV-001` – `INV-006`, `SYS-001` – `SYS-010`)](docs/system_invariants.md)
- [Architecture Decision Records](docs/architecture_decisions.md)
