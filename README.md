# VIGIL — Voice Integrity, Governance & Invariant Layer

**Yubi Engineering Campus Challenge — Problem Statement 4: AI Voice Agent Safety & Invariant Verification**

VIGIL is an independent compliance auditing and safety verification platform for autonomous AI voice agents. It analyzes structured conversation transcripts and operational events using a hybrid architecture—combining deterministic invariant checks, explicit compliance rules, and semantic ML classification—to produce explainable `PASS`, `FAIL`, or `REVIEW` audit verdicts with traceable transcript evidence.

---

## Core Design Principles

1. **Deterministic Safety First:** Confirmed hard-rule or invariant violations cannot be overridden by ML predictions.
2. **Evidence Preservation:** Original transcripts and machine verdicts are preserved immutably for auditability.
3. **Explainable Verdicts:** Every `FAIL` and `REVIEW` outcome cites the policy/invariant ID, utterance evidence, speaker, timestamp, and detection method.
4. **Scale-Ready Architecture:** Built to evolve cleanly toward asynchronous background auditing (Redis + Celery + PostgreSQL) for high-volume call auditing (~100,000 calls/day).

---

## Repository Structure

```text
VIGIL/
├── backend/                 # FastAPI service, schemas, ingestion, invariants, rules, engine
├── frontend/                # React + TypeScript + Tailwind compliance dashboard
├── ml/                      # Datasets, training scripts, evaluation, and model artifacts
├── tests/                   # Unit, integration, invariant, and adversarial test suites
├── sample_data/             # Sample transcripts and evaluation datasets
├── docs/                    # Requirements, compliance policies, invariants, and ADRs
├── PROJECT_DESCRIPTION.md   # Problem context and architecture specification
├── ROADMAP.md               # 24-phase incremental development roadmap
├── README.md                # Repository overview and workflow guide
├── SUBMISSION.md            # Technical submission report (800-word limit at release)
└── .gitignore               # Exclusion rules for secrets, environments, and large binaries
```

---

## Git Branch & Commit Strategy

VIGIL is built incrementally across **24 verified phases** (see [ROADMAP.md](ROADMAP.md)):

- **`main` branch:** Always holds working, tested phase milestones. Broken or untested code is never pushed to `main`.
- **Feature / Phase branches (optional per phase):** Work can be developed on short-lived branches named `phase/<nn>-<short-name>` (e.g., `phase/04-fastapi-init`) and fast-forward or squash-merged into `main` once tests pass.
- **Commit convention:** Conventional commit prefixes aligned with the phase schedule (`chore:`, `docs:`, `feat:`, `test:`, `release:`).
- **Repository hygiene:** Never commit `.env`, API credentials, virtual environments, `node_modules/`, sensitive raw data, or multi-hundred-megabyte model weights.

---

## Current Status

- **Phase 1 (Repository Initialization):** Complete — directory structure, `.gitignore`, project documentation, and Git initialization.
- **Next:** Phase 2 — Python 3.12 environment, pinned dependencies, and `.env.example`.
