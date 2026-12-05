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
| **ML / NLP** | Scikit-learn (TF-IDF + Logistic Regression baseline), PyTorch, Hugging Face Transformers (DeBERTa-v3-base), ONNX Runtime |
| **Frontend** | React, TypeScript, Tailwind CSS, Recharts |
| **Testing & Packaging** | Pytest, HTTPX, Locust, Docker & Docker Compose |

---

## Repository Structure

```text
VIGIL/
├── backend/                # FastAPI application, schemas, ingestion, invariants, rules, engine
├── frontend/               # React + TypeScript compliance and analytics dashboard
├── ml/                     # Compliance datasets, training pipelines, calibration, and model exports
├── tests/                  # Unit, integration, invariant, and adversarial test suites
├── sample_data/            # Sample call payloads and evaluation fixtures
├── docs/                   # Requirements, compliance policies, invariants, and ADRs
├── pyproject.toml          # Project metadata and pytest configuration
├── requirements.in         # Core backend and testing dependencies
├── requirements.txt        # Pinned dependency lockfile
├── .env.example            # Environment variable template
└── SUBMISSION.md           # Technical submission report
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

---

## Documentation

- [Software Requirements Specification](docs/requirements.md)
- [Compliance Policies & Rule Catalog (`POL-001` – `POL-014`)](docs/compliance_policies.md)
- [System Invariants (`INV-001` – `INV-006`, `SYS-001` – `SYS-010`)](docs/system_invariants.md)
- [Architecture Decision Records](docs/architecture_decisions.md)
