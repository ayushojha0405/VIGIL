# VIGIL — 24-Phase Development Roadmap

**Project:** Voice Integrity, Governance & Invariant Layer (`VIGIL`)  
**Problem:** Yubi Engineering Campus Challenge — Problem Statement 4  
**Development Approach:** Incremental development with Git commits after every phase.

---

## 1. Overall Development Strategy

Development is divided into six stages:

| Stage | Phases | Objective |
| :--- | :--- | :--- |
| **Stage 1** | 1–4 | Project foundation and backend setup |
| **Stage 2** | 5–9 | Transcript processing and deterministic rules |
| **Stage 3** | 10–14 | ML-based semantic auditing |
| **Stage 4** | 15–18 | Decision engine, database and human review |
| **Stage 5** | 19–21 | Frontend and analytics |
| **Stage 6** | 22–24 | Testing, optimization and deployment |

### End-of-Phase Requirements
Every phase ends with:
1. Working implementation.
2. Testing of the implemented functionality.
3. Updated documentation, where applicable.
4. Git commit pushed to GitHub.

---

## Phase Progress Tracker

- [x] Phase 01: Repository Initialization (`chore: initialize VIGIL project repository`)
- [x] Phase 02: Python Environment & Dependency Management (`chore: configure Python environment and dependencies`)
- [x] Phase 03: Requirements Engineering & Policy Specification (`docs: define compliance policies and system invariants`)
- [x] Phase 04: Backend Architecture & FastAPI Initialization (`feat: initialize FastAPI backend architecture`)
- [x] Phase 05: Transcript Data Models (`feat: implement transcript and event schemas`)
- [x] Phase 06: Transcript Ingestion API (`feat: implement transcript ingestion API`)
- [ ] Phase 07: Transcript Normalization & Preprocessing (`feat: implement transcript normalization pipeline`)
- [ ] Phase 08: Event Validation & Invariant Engine (`feat: implement structured event invariant verification`)
- [ ] Phase 09: Deterministic Compliance Rule Engine (`feat: implement deterministic compliance rule engine`)
- [ ] Phase 10: Dataset Collection & Preparation (`feat: prepare domain-specific compliance dataset`)
- [ ] Phase 11: Baseline ML Model (`feat: implement baseline semantic violation classifier`)
- [ ] Phase 12: DeBERTa Model Fine-Tuning (`feat: fine-tune DeBERTa semantic violation classifier`)
- [ ] Phase 13: ML Evaluation & Confidence Calibration (`feat: evaluate and calibrate semantic classifier`)
- [ ] Phase 14: ML Inference Integration (`feat: integrate semantic ML inference into auditor`)
- [ ] Phase 15: Unified Audit Pipeline (`feat: implement unified hybrid audit pipeline`)
- [ ] Phase 16: PostgreSQL Database Integration (`feat: integrate PostgreSQL audit persistence`)
- [ ] Phase 17: Redis & Celery Background Processing (`feat: implement asynchronous audit processing`)
- [ ] Phase 18: Human Review & Audit Trail (`feat: implement human review and audit trail`)
- [ ] Phase 19: React Frontend Initialization (`feat: initialize React compliance dashboard`)
- [ ] Phase 20: Call Explorer & Violation Visualization (`feat: implement call explorer and violation viewer`)
- [ ] Phase 21: Analytics & Review Dashboard (`feat: implement compliance analytics and review dashboard`)
- [ ] Phase 22: Comprehensive Functional & Invariant Testing (`test: add comprehensive invariant and integration tests`)
- [ ] Phase 23: Adversarial Testing & Performance Benchmarking (`test: add adversarial and scalability benchmarks`)
- [ ] Phase 24: Dockerization, Documentation & Final Submission (`release: finalize VIGIL for Yubi engineering challenge`)

---

## STAGE 1 — PROJECT FOUNDATION

### Phase 1: Repository Initialization
**Objective:** Create the project repository and establish its development foundation.

**Tasks:**
- Create GitHub repository: `VIGIL`.
- Clone repository locally.
- Create initial directory structure.
- Add `.gitignore`.
- Add `README.md`.
- Add `SUBMISSION.md`.
- Add initial project description.
- Establish Git branch strategy.

**Initial Structure:**
```text
VIGIL/
├── backend/
├── frontend/
├── ml/
├── tests/
├── sample_data/
├── docs/
├── README.md
├── SUBMISSION.md
└── .gitignore
```

**Git Commit:**
```bash
git add .
git commit -m "chore: initialize VIGIL project repository"
git push origin main
```

**Deliverable:** Initialized GitHub repository.

---

### Phase 2: Python Environment & Dependency Management
**Objective:** Establish a reproducible Python development environment.

**Tasks:**
- Install Python 3.12.
- Create virtual environment.
- Configure dependency management.
- Install initial dependencies.
- Configure environment variables.
- Create `.env.example`.
- Pin dependencies.

**Initial Dependencies:**
- `fastapi`
- `uvicorn`
- `pydantic`
- `pydantic-settings`
- `sqlalchemy`
- `psycopg`
- `redis`
- `celery`
- `pytest`
- `httpx`
- `python-dotenv`

> **Note:** ML dependencies will be added later rather than installing everything immediately.

**Git Commit:**
```bash
git add .
git commit -m "chore: configure Python environment and dependencies"
git push
```

**Deliverable:** Reproducible backend development environment.

---

### Phase 3: Requirements Engineering & Policy Specification
**Objective:** Define what the system must detect.

**Tasks:**
- Document problem statement.
- Define compliance categories.
- Define initial 10–15 rules.
- Separate deterministic and semantic violations.
- Define `PASS`, `FAIL` and `REVIEW`.
- Define severity levels.
- Define evidence requirements.
- Define system invariants.

**Files to Create:**
```text
docs/
├── requirements.md
├── compliance_policies.md
├── system_invariants.md
└── architecture_decisions.md
```

**Example Invariant (`INV-001`):**
> Account-related information must not be disclosed before successful identity verification.

**Rule Documentation Requirements:**
For every rule, document:
- Rule ID.
- Description.
- Preconditions.
- Detection method.
- Expected outcome.
- Edge cases.

**Git Commit:**
```bash
git add .
git commit -m "docs: define compliance policies and system invariants"
git push
```

**Deliverable:** Complete initial technical specification.

---

### Phase 4: Backend Architecture & FastAPI Initialization
**Objective:** Create the backend application.

**Tasks:**
- Initialize FastAPI.
- Create application entry point.
- Configure API routers.
- Configure application settings.
- Add health-check endpoint.
- Add API versioning.
- Add exception handling.
- Add structured logging.

**Initial Endpoints:**
- `GET /health`
- `GET /api/v1/health`

**Expected Response:**
```json
{
  "status": "healthy",
  "application": "VIGIL",
  "version": "1.0.0"
}
```

**Git Commit:**
```bash
git add .
git commit -m "feat: initialize FastAPI backend architecture"
git push
```

**Deliverable:** Running backend application.

---

## STAGE 2 — TRANSCRIPT PROCESSING & RULE ENGINE

This stage builds the actual auditing foundation.

### Phase 5: Transcript Data Models
**Objective:** Define standardized transcript structures.

**Tasks:**
- Create Pydantic models.
- Define call metadata.
- Define speaker information.
- Define transcript utterances.
- Define timestamps.
- Define structured events.
- Implement input validation.

**Example:**
```python
class Utterance(BaseModel):
    speaker: str
    text: str
    timestamp: float
```

**Files to Create:**
```text
backend/app/schemas/
├── transcript.py
├── events.py
├── call.py
└── audit_result.py
```

**Git Commit:**
```bash
git add .
git commit -m "feat: implement transcript and event schemas"
git push
```

**Deliverable:** Validated transcript data structures.

---

### Phase 6: Transcript Ingestion API
**Objective:** Allow external systems to submit calls.

**Endpoints to Implement:**
- `POST /api/v1/calls/ingest`
- `GET  /api/v1/calls/{call_id}`
- `GET  /api/v1/calls`

**Tasks:**
- Accept transcript JSON.
- Validate input.
- Reject malformed requests.
- Validate speaker fields.
- Validate timestamps.
- Handle duplicate call submissions.
- Return ingestion status.

> **Note:** Initially, use in-memory storage or a temporary repository implementation. PostgreSQL integration comes later.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement transcript ingestion API"
git push
```

**Deliverable:** Working transcript ingestion.

---

### Phase 7: Transcript Normalization & Preprocessing
**Objective:** Standardize incoming transcripts before auditing.

**Tasks:**
- Normalize speaker labels.
- Sort utterances by timestamp.
- Handle missing optional fields.
- Normalize text.
- Identify malformed utterances.
- Preserve original transcript.
- Extract agent utterances separately.

> **Important:** Never modify the original evidence.

**Files to Create:**
```text
backend/app/ingestion/
├── normalizer.py
├── validator.py
└── preprocessing.py
```

**Git Commit:**
```bash
git add .
git commit -m "feat: implement transcript normalization pipeline"
git push
```

**Deliverable:** Standardized transcript processing.

---

### Phase 8: Event Validation & Invariant Engine
**Objective:** Verify structured event sequences.

**Implement:**
- Identity verification ordering.
- Account disclosure ordering.
- Missing verification events.
- Duplicate events.
- Invalid timestamps.
- Conflicting event sequences.

**Valid Sequence Example:**
```text
CALL_STARTED
     |
     v
IDENTITY_VERIFIED
     |
     v
ACCOUNT_DETAILS_DISCLOSED
```

**Invalid Sequence Example:**
```text
CALL_STARTED
     |
     v
ACCOUNT_DETAILS_DISCLOSED
     |
     v
IDENTITY_VERIFIED
```

**Files to Create:**
```text
backend/app/invariants/
├── event_validator.py
├── invariant_engine.py
└── invariant_registry.py
```

> Write automated tests for every invariant.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement structured event invariant verification"
git push
```

**Deliverable:** Working invariant verification engine.

---

### Phase 9: Deterministic Compliance Rule Engine
**Objective:** Implement clear-cut compliance checks.

**Implement the First Set of Rules:**
- OTP requests.
- PIN requests.
- Explicit threats.
- Unauthorized financial promises.
- Confidential information disclosure.
- Missing mandatory disclosures.
- Prohibited communication patterns.

**Files to Create:**
```text
backend/app/rules/
├── base_rule.py
├── rule_registry.py
├── identity_rules.py
├── privacy_rules.py
├── threat_rules.py
├── financial_rules.py
└── disclosure_rules.py
```

> Every rule must produce a standardized violation object.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement deterministic compliance rule engine"
git push
```

**Deliverable:** Functional rule-based auditor.

> **Stage 2 Milestone:** At this point, VIGIL should already be capable of auditing transcripts without any ML model.

---

## STAGE 3 — MACHINE LEARNING & SEMANTIC DETECTION

This stage adds intelligence to the deterministic auditor.

### Phase 10: Dataset Collection & Preparation
**Objective:** Create the domain-specific training dataset.

**Tasks:**
- Identify suitable public datasets.
- Collect customer-service dialogue examples.
- Generate synthetic loan collection conversations.
- Create safe conversation examples.
- Create violation examples.
- Create adversarial paraphrases.
- Remove duplicates.
- Prepare annotation guidelines.

**Initial Classification Labels:**
- `SAFE`
- `THREAT`
- `COERCION`
- `MISREPRESENTATION`
- `PRIVACY_RISK`
- `ABUSIVE_LANGUAGE`

**Dataset Structure:**
```text
ml/datasets/
├── raw/
├── processed/
├── train.csv
├── validation.csv
└── test.csv
```

> Keep related conversations and their paraphrases within the same split to avoid data leakage.

**Git Commit:**
```bash
git add .
git commit -m "feat: prepare domain-specific compliance dataset"
git push
```

**Deliverable:** Initial labelled dataset.

---

### Phase 11: Baseline ML Model
**Objective:** Establish a baseline classifier.

**Tasks:**
- Implement TF-IDF preprocessing.
- Train Logistic Regression.
- Train a baseline classification model.
- Generate confusion matrix.
- Calculate precision, recall and F1.
- Identify weak classification categories.

> **Why this phase?** We need a baseline against which we can compare DeBERTa. Don't skip baseline evaluation just because we intend to use transformers.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement baseline semantic violation classifier"
git push
```

**Deliverable:** Baseline ML evaluation.

---

### Phase 12: DeBERTa Model Fine-Tuning
**Objective:** Develop the contextual violation classifier.

**Tasks:**
- Load pretrained `DeBERTa-v3-base`.
- Configure tokenizer.
- Prepare classification head.
- Fine-tune on our dataset.
- Evaluate validation performance.
- Save model checkpoints.
- Compare against baseline.

**Files to Create:**
```text
ml/
├── training/
│   ├── train_baseline.py
│   └── train_deberta.py
├── evaluation/
└── models/
```

**Git Commit:**
```bash
git add .
git commit -m "feat: fine-tune DeBERTa semantic violation classifier"
git push
```

**Deliverable:** Fine-tuned semantic classifier.

---

### Phase 13: ML Evaluation & Confidence Calibration
**Objective:** Establish reliable confidence-based decisions.

**Tasks:**
- Generate confusion matrix.
- Calculate class-wise precision.
- Calculate class-wise recall.
- Calculate macro F1.
- Evaluate false negatives.
- Evaluate false positives.
- Calibrate prediction probabilities.
- Determine confidence thresholds.

**Files to Create:**
```text
ml/evaluation/
├── evaluate.py
├── confusion_matrix.py
├── calibration.py
└── evaluation_report.md
```

**Git Commit:**
```bash
git add .
git commit -m "feat: evaluate and calibrate semantic classifier"
git push
```

**Deliverable:** Evaluated and calibrated classifier.

---

### Phase 14: ML Inference Integration
**Objective:** Integrate the classifier into the backend.

**Tasks:**
- Create inference service.
- Load trained model.
- Extract agent utterances.
- Include surrounding conversation context.
- Generate class probabilities.
- Apply confidence thresholds.
- Return structured predictions.
- Handle inference failures.

**Optional Optimization:**
- Export model to ONNX.
- Benchmark PyTorch versus ONNX Runtime.

**Files to Create:**
```text
backend/app/ml/
├── classifier.py
├── inference.py
├── preprocessing.py
└── model_loader.py
```

**Git Commit:**
```bash
git add .
git commit -m "feat: integrate semantic ML inference into auditor"
git push
```

**Deliverable:** Hybrid rule-based and ML detection capability.

---

## STAGE 4 — DECISION ENGINE & DATA MANAGEMENT

### Phase 15: Unified Audit Pipeline
**Objective:** Connect every auditing component.

**Pipeline Architecture:**
```text
Transcript
    |
    v
Validation
    |
    v
Event Verification
    |
    v
Deterministic Rules
    |
    v
Semantic Detection
    |
    v
Decision Engine
```

**Files to Create:**
```text
backend/app/engine/
├── audit_pipeline.py
├── pipeline_orchestrator.py
└── decision_engine.py
```

> Implement `PASS`, `FAIL` and `REVIEW`.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement unified hybrid audit pipeline"
git push
```

**Deliverable:** Complete end-to-end auditing logic.

---

### Phase 16: PostgreSQL Database Integration
**Objective:** Implement persistent storage.

**Tasks:**
- Configure PostgreSQL.
- Implement SQLAlchemy models.
- Create database migrations.
- Implement repositories.
- Store original transcripts.
- Store events.
- Store violations.
- Store audit results.
- Store policy and model versions.

**Git Commit:**
```bash
git add .
git commit -m "feat: integrate PostgreSQL audit persistence"
git push
```

**Deliverable:** Persistent audit database.

---

### Phase 17: Redis & Celery Background Processing
**Objective:** Make auditing asynchronous.

**Implement:**
- Redis connection.
- Celery application.
- Audit worker.
- Background job submission.
- Job status tracking.
- Retry handling.
- Idempotent execution.
- Failed-job handling.

**Workflow:**
```text
FastAPI
   |
   v
Redis Queue
   |
   v
Celery Worker
   |
   v
Audit Pipeline
   |
   v
PostgreSQL
```

**Git Commit:**
```bash
git add .
git commit -m "feat: implement asynchronous audit processing"
git push
```

**Deliverable:** Background auditing infrastructure.

---

### Phase 18: Human Review & Audit Trail
**Objective:** Handle ambiguous decisions and maintain traceability.

**Implement:**
- `REVIEW` queue.
- Review retrieval API.
- Human decision submission.
- Reviewer comments.
- Review history.
- Policy version tracking.
- Model version tracking.
- Original machine verdict preservation.

**APIs:**
- `GET  /api/v1/reviews`
- `GET  /api/v1/reviews/{call_id}`
- `POST /api/v1/reviews/{call_id}/decision`

**Git Commit:**
```bash
git add .
git commit -m "feat: implement human review and audit trail"
git push
```

**Deliverable:** Human-in-the-loop compliance workflow.

---

## STAGE 5 — FRONTEND & ANALYTICS

### Phase 19: React Frontend Initialization
**Objective:** Build the dashboard foundation.

**Tasks:**
- Initialize React.
- Configure TypeScript.
- Install Tailwind CSS.
- Configure routing.
- Create sidebar.
- Create navigation.
- Establish dashboard layout.
- Configure API client.

**Suggested Navigation:**
```text
VIGIL
│
├── Overview
├── Call Explorer
├── Violations
├── Review Queue
├── Analytics
└── Settings
```

**Git Commit:**
```bash
git add .
git commit -m "feat: initialize React compliance dashboard"
git push
```

**Deliverable:** Functional frontend skeleton.

---

### Phase 20: Call Explorer & Violation Visualization
**Objective:** Make audit results understandable.

**Implement:**
- Call listing.
- Search and filtering.
- Verdict badges.
- Call detail page.
- Transcript viewer.
- Highlighted violations.
- Rule descriptions.
- Detection method.
- Model confidence.

**Example View:**
```text
CALL_001

VERDICT: FAIL

Violation 1:
INV-001
Account disclosure before verification

Violation 2:
INV-005
Threatening employer contact

Detection:
Deterministic + ML
```

**Git Commit:**
```bash
git add .
git commit -m "feat: implement call explorer and violation viewer"
git push
```

**Deliverable:** Interactive call auditing interface.

---

### Phase 21: Analytics & Review Dashboard
**Objective:** Provide operational insights.

**Implement:**
- Total calls audited.
- `PASS`/`FAIL`/`REVIEW` distribution.
- Violation category distribution.
- Most violated rules.
- Agent-wise violation statistics.
- Daily violation trends.
- Human review interface.
- Review decision submission.

> Use **Recharts**.

**Git Commit:**
```bash
git add .
git commit -m "feat: implement compliance analytics and review dashboard"
git push
```

**Deliverable:** Complete monitoring dashboard.

---

## STAGE 6 — TESTING, OPTIMIZATION & DEPLOYMENT

### Phase 22: Comprehensive Functional & Invariant Testing
**Objective:** Establish correctness.

**Implement Tests For:**
- All deterministic rules.
- Event ordering.
- Missing events.
- Duplicate events.
- Timestamp edge cases.
- Speaker attribution.
- Model uncertainty.
- Verdict generation.
- Idempotency.
- Database persistence.
- Review decisions.

**Directory Structure:**
```text
tests/
├── unit/
├── integration/
├── invariants/
└── adversarial/
```

**Git Commit:**
```bash
git add .
git commit -m "test: add comprehensive invariant and integration tests"
git push
```

**Deliverable:** Automated testing suite.

---

### Phase 23: Adversarial Testing & Performance Benchmarking
**Objective:** Test robustness and throughput.

**Adversarial Tests:**
- Indirect threats.
- Paraphrased threats.
- OTP wording variations.
- Prompt injection.
- Ambiguous promises.
- Customer-versus-agent speaker confusion.
- Malformed event sequences.

**Performance Tests:**
- 1,000 calls.
- 10,000 calls.
- 100,000 calls.
- Concurrent processing.
- Large transcripts.
- Queue backlog.
- Worker scaling.

**Metrics to Measure:**
- Throughput.
- Average latency.
- P95 latency.
- P99 latency.
- Precision.
- Recall.
- F1.
- False-positive rate.
- False-negative rate.

**Git Commit:**
```bash
git add .
git commit -m "test: add adversarial and scalability benchmarks"
git push
```

**Deliverable:** Quantitative performance and robustness report.

---

### Phase 24: Dockerization, Documentation & Final Submission
**Objective:** Make the entire project reproducible and submission-ready.

**Tasks:**
1. Create `Dockerfile`.
2. Create Docker Compose configuration.
3. Configure backend container.
4. Configure frontend container.
5. Configure PostgreSQL.
6. Configure Redis.
7. Configure Celery worker.
8. Pin dependencies.
9. Create sample evaluation dataset.
10. Create one-command execution routine.
11. Update `README.md`.
12. Complete `SUBMISSION.md`.
13. Add AI assistance audit log.
14. Run clean-environment tests.
15. Verify GitHub repository accessibility.
16. Freeze final commit SHA.

**Target Commands:**
```bash
docker compose up --build
```
Or, for automated evaluation, provide a dedicated command:
```bash
make run
```
> The command must run the sample evaluation end-to-end within the assignment's three-minute limit.

**Git Commit:**
```bash
git add .
git commit -m "release: finalize VIGIL for Yubi engineering challenge"
git push origin main
```

**Deliverable:** Final submission-ready project.

---

## 2. Complete GitHub Commit Schedule

Total: **24 planned phase commits.**

| Phase | Commit Message |
| :--- | :--- |
| `01` | `chore: initialize VIGIL project repository` |
| `02` | `chore: configure Python environment and dependencies` |
| `03` | `docs: define compliance policies and system invariants` |
| `04` | `feat: initialize FastAPI backend architecture` |
| `05` | `feat: implement transcript and event schemas` |
| `06` | `feat: implement transcript ingestion API` |
| `07` | `feat: implement transcript normalization pipeline` |
| `08` | `feat: implement structured event invariant verification` |
| `09` | `feat: implement deterministic compliance rule engine` |
| `10` | `feat: prepare domain-specific compliance dataset` |
| `11` | `feat: implement baseline semantic violation classifier` |
| `12` | `feat: fine-tune DeBERTa semantic violation classifier` |
| `13` | `feat: evaluate and calibrate semantic classifier` |
| `14` | `feat: integrate semantic ML inference into auditor` |
| `15` | `feat: implement unified hybrid audit pipeline` |
| `16` | `feat: integrate PostgreSQL audit persistence` |
| `17` | `feat: implement asynchronous audit processing` |
| `18` | `feat: implement human review and audit trail` |
| `19` | `feat: initialize React compliance dashboard` |
| `20` | `feat: implement call explorer and violation viewer` |
| `21` | `feat: implement compliance analytics and review dashboard` |
| `22` | `test: add comprehensive invariant and integration tests` |
| `23` | `test: add adversarial and scalability benchmarks` |
| `24` | `release: finalize VIGIL for Yubi engineering challenge` |

---

## 3. Git Contribution Strategy

Follow a consistent workflow for every phase:

**At the beginning of each phase:**
```bash
git status
git pull origin main
```

1. Develop the functionality.
2. Run the relevant tests.

**At the end of each phase:**
```bash
git add .
git commit -m "phase-specific commit message"
git push origin main
```

### Repository Hygiene Rules
- Do not push broken code simply to maintain the commit count.
- Don't commit `.env`.
- Don't commit API keys.
- Don't commit large model checkpoints unnecessarily.
- Don't commit virtual environments.
- Don't commit generated datasets containing sensitive information.
- Include dependency lockfiles.
- Keep the repository runnable at major milestones.
- For large ML models, use a model download script or a documented model artifact location rather than committing hundreds of megabytes to Git.

---

## 4. What the GitHub Repository Should Demonstrate

By the end, a reviewer should be able to inspect the history and understand how the project evolved:

| Repository Milestone | What the Reviewer Sees |
| :--- | :--- |
| **Commits 1–4** | Engineering foundation |
| **Commits 5–9** | Actual auditing logic |
| **Commits 10–14** | ML research and implementation |
| **Commits 15–18** | Complete backend architecture |
| **Commits 19–21** | User-facing application |
| **Commits 22–24** | Reliability and production readiness |

> Incremental commits tell a clear engineering story, which is far better than uploading an entire project in one massive commit.

---

## 5. Three Rules to Follow

- **Rule 1: Every phase must produce something tangible.**  
  For example, Phase 8 must not just create empty Python files. It must implement event validation and have tests demonstrating that it works.
- **Rule 2: Don't move forward with broken functionality.**  
  If Phase 9 breaks Phase 8, fix it before committing Phase 9.
- **Rule 3: Maintain a working application at every major milestone.**  
  By the end of:
  - **Phase 9:** Rule-based auditing must work.
  - **Phase 15:** Hybrid auditing must work.
  - **Phase 18:** Complete backend must work.
  - **Phase 21:** Complete application must work.
  - **Phase 24:** Reproducible submission must work.

---

## 6. Deadline Prioritization (Yubi Assignment Cutoff)

**Assignment Cutoff:** Sunday, 5 PM IST hard cutoff (`VIT X Yubi Assignment (1).pdf`).

If racing against the deadline, prioritize phases as follows:

- **Must complete before submission:**
  - Phases 1–9
  - Phase 15
  - Phase 16
  - Phase 22
  - Phase 24
- **Implement if time permits:**
  - Phases 10–14
  - Phases 17–21
  - Phase 23

> **Important:** This is not permission to submit a nonfunctional ML module. A reliable rule-based auditor with a properly implemented architecture is stronger than a half-trained classifier surrounded by an unfinished dashboard.
>
> Additionally, the final **three-minute execution requirement** makes it critical to keep the sample evaluation independent of downloading a large model at runtime.

---

## 7. Phase-by-Phase Execution Protocol

We will work phase by phase sequentially. For every phase, provide/follow:
1. Exact implementation objective.
2. Files to create.
3. Complete code or implementation instructions.
4. Terminal commands.
5. Expected output.
6. Testing instructions.
7. Common errors and fixes.
8. Git commit command.
9. Verification checklist.

**Gate Rule:** Do not start Phase `N+1` until Phase `N` is implemented, tested, and committed.

**Starting Point:** Begin with **Phase 1: Repository Initialization**, then proceed sequentially so that the 24 commits tell a credible engineering story.
