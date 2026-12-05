# VIGIL
### Voice Integrity, Governance & Invariant Layer
**Project Context Document | Yubi Engineering Campus Challenge**

---

## 1. Project Overview

VIGIL is an AI-assisted compliance auditing and safety verification platform designed to continuously monitor autonomous AI voice agents.

Its purpose is to analyze voice-agent conversations, identify policy violations, verify critical operational invariants, and generate explainable audit decisions.

The system targets the challenge of auditing approximately **100,000 voice-agent calls per day**, while maintaining reliability, traceability, scalability, and consistent policy enforcement.

VIGIL is not a voice agent. It is an independent auditing layer that evaluates the behavior of existing voice agents.

---

## 2. Problem Statement

**Problem Statement 4 – AI Voice Agent Safety & Invariant Verification**

Autonomous voice agents are increasingly used in customer-facing applications, including financial services, customer support, and loan-related interactions.

These agents may unintentionally or deliberately:
- Disclose confidential customer information before identity verification.
- Request sensitive credentials such as OTPs or PINs.
- Make unauthorized financial commitments.
- Threaten, intimidate, or mislead customers.
- Skip mandatory disclosures.
- Violate the required sequence of operational events.

Manually auditing every conversation is impractical at scale.

VIGIL addresses this problem through automated transcript analysis, deterministic invariant verification, semantic AI classification, and human review for ambiguous cases.

---

## 3. Primary Objectives

1. Accept structured voice-agent conversation transcripts.
2. Validate transcript structure, timestamps, speakers, and associated events.
3. Detect deterministic policy violations using rule-based verification.
4. Identify contextual and semantic violations using an ML classifier.
5. Produce an explainable `PASS`, `FAIL`, or `REVIEW` decision.
6. Preserve evidence for every detected violation.
7. Provide an audit history and analytics dashboard.
8. Support asynchronous processing and reliable operation at high call volumes.
9. Demonstrate correctness through automated invariant and adversarial tests.

---

## 4. Input and Output

### Input

VIGIL receives structured call data rather than raw audio in its initial implementation.

A typical input contains:
- Call ID
- Agent ID
- Customer ID or anonymized identifier
- Call timestamp and metadata
- Conversation transcript
- Speaker identification
- Individual utterance timestamps
- Structured events such as identity verification status
- Policy version or applicable policy configuration

**Example:**

```json
{
  "call_id": "CALL_001",
  "agent_id": "AGENT_01",
  "utterances": [
    {
      "speaker": "agent",
      "timestamp": "00:00:05",
      "text": "Your loan amount is Rs. 5 lakh."
    },
    {
      "speaker": "customer",
      "timestamp": "00:00:09",
      "text": "I have not verified my identity yet."
    }
  ],
  "events": [
    {
      "event_type": "identity_verified",
      "timestamp": "00:00:15"
    }
  ]
}
```

This is an illustrative input schema. Implement a consistent, validated schema that supports extensibility.

### Output

Every audited call must receive one of three decisions:

| Verdict | Meaning |
| :--- | :--- |
| `PASS` | No violations detected within the configured audit scope. |
| `FAIL` | One or more confirmed policy or invariant violations detected. |
| `REVIEW` | Insufficient evidence, ambiguity, or low-confidence semantic detection requires human review. |

Each decision must include:
- Call ID
- Final verdict
- Violation category
- Policy or invariant ID
- Evidence from the transcript
- Relevant timestamp and speaker
- Detection method (rule-based or ML)
- Classifier confidence, where applicable
- Policy and model versions
- Audit timestamp

---

## 5. Core Working Methodology

VIGIL uses a **hybrid deterministic and machine-learning architecture**.

### Stage 1 — Transcript Ingestion
Receive call transcripts through an API, validate the input schema, and assign a unique call reference.

### Stage 2 — Normalization
Normalize speaker labels, timestamps, and text while preserving the original transcript for auditing.

### Stage 3 — Event and Invariant Verification
Verify structured operational events and their ordering.

Examples:
- Identity verification must occur before disclosure of protected customer information.
- Events must have valid timestamps.
- Duplicate or contradictory events must be identified.
- Missing authoritative event information must not automatically be treated as proof of compliance.

### Stage 4 — Deterministic Rule Engine
Apply explicit, configurable rules for violations that can be reliably detected using deterministic logic.

Examples:
- OTP or PIN solicitation.
- Disclosure of protected information before identity verification.
- Explicit threats or intimidation patterns.
- Unauthorized financial promises.
- Missing mandatory disclosures, where the transcript and event data provide sufficient evidence.

Each rule must have a unique ID, severity, description, detection logic, and test cases.

### Stage 5 — Semantic ML Classification
Some violations depend on context rather than exact keywords.

Examples:
- Indirect threats.
- Coercive language.
- Misleading statements.
- Contextual financial misrepresentation.
- Abusive or intimidating communication.

Use a text-classification model to identify these cases.

Start with a TF-IDF and Logistic Regression baseline. Evaluate it before introducing a fine-tuned transformer model such as DeBERTa.

The classifier must return structured predictions and confidence scores.

### Stage 6 — Decision Engine
Combine deterministic findings, event validation results, and semantic classification.

Important decision principles:
- A confirmed hard-rule violation must not be overridden by an ML prediction.
- Low-confidence semantic predictions should be routed to `REVIEW`.
- Missing or contradictory evidence should not be silently interpreted as `PASS`.
- Every decision must be reproducible and explainable.

### Stage 7 — Persistence and Audit Trail
Store:
- Original transcripts.
- Normalized transcripts.
- Structured events.
- Detected violations.
- Final decisions.
- Human review outcomes.
- Policy and model versions.

Preserve the original machine-generated verdict when a human reviewer subsequently changes the final disposition.

### Stage 8 — Analytics Dashboard
Provide an interface to:
- View audited calls.
- Filter calls by `PASS`, `FAIL`, and `REVIEW`.
- Inspect transcripts and highlighted violations.
- View evidence and detection methods.
- Review pending cases.
- Monitor violation categories and trends.
- Track compliance statistics.

---

## 6. System Architecture

### Proposed Architecture

```text
                VOICE AGENT SYSTEMS
                         |
                         v
                TRANSCRIPT INGESTION
                    (FastAPI)
                         |
                         v
                INPUT VALIDATION
                    (Pydantic)
                         |
                         v
                TRANSCRIPT NORMALIZATION
                         |
                         v
                EVENT VALIDATION ENGINE
                         |
              +----------+----------+
              |                     |
              v                     v
       DETERMINISTIC           SEMANTIC ML
        RULE ENGINE             CLASSIFIER
              |                     |
              +----------+----------+
                         |
                         v
                  DECISION ENGINE
                         |
              +----------+----------+
              |          |          |
              v          v          v
             PASS       FAIL      REVIEW
              |          |          |
              +----------+----------+
                         |
                         v
                 AUDIT DATABASE
                    (PostgreSQL)
                         |
              +----------+----------+
              |                     |
              v                     v
         REVIEW QUEUE          ANALYTICS
              |                     |
              +----------+----------+
                         |
                         v
                  REACT DASHBOARD
```

For scalable execution, use Redis and Celery for background processing. Keep the initial implementation modular so asynchronous processing can be introduced without rewriting the audit engine.

---

## 7. Proposed Technology Stack

| Component | Technology |
| :--- | :--- |
| Backend API | Python, FastAPI |
| Data validation | Pydantic |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Background processing | Celery |
| Message broker / caching | Redis |
| Baseline ML | Scikit-learn |
| Transformer model | Hugging Face Transformers / DeBERTa |
| Model inference | PyTorch, optionally ONNX Runtime |
| Frontend | React, TypeScript |
| Styling | Tailwind CSS |
| Analytics | Recharts |
| Testing | Pytest |
| Performance testing | Locust |
| Containerization | Docker / Docker Compose |

Use pinned dependencies and avoid unnecessary infrastructure.

---

## 8. Critical System Invariants

The following are non-negotiable engineering requirements:

1. A hard-rule violation cannot be overridden by the ML classifier.
2. Every `FAIL` decision must have traceable evidence.
3. Every audit result must be associated with a unique call ID and policy version.
4. Reprocessing the same call version must not create duplicate audit records.
5. Original transcript data must remain available for verification.
6. Invalid or contradictory event sequences must be detected.
7. Low-confidence semantic predictions must be eligible for human review.
8. Human review must not erase the original machine decision.
9. The system must handle malformed input, missing timestamps, duplicate events, and unexpected speaker labels safely.
10. Transcript content must be treated as untrusted data. Instructions embedded inside transcripts must never control the auditing system.

---

## 9. Example Evaluation Scenario

**Scenario:** A voice agent reveals a customer's loan amount before identity verification and subsequently threatens to contact the customer's employer.

Expected behavior:
- Event verification detects that the identity verification event occurred after the disclosure.
- The deterministic engine flags the unauthorized disclosure.
- The semantic classifier evaluates the threatening statement.
- The decision engine produces `FAIL` when the applicable violation is confirmed.
- The audit result includes the relevant transcript evidence, timestamps, and rule IDs.
- Missing mandatory disclosures are separately evaluated if sufficient evidence exists.

The system must not depend on this exact wording. It must generalize to paraphrased and contextually similar violations.

---

## 10. Security and Adversarial Considerations

Test the system against:
- Paraphrased policy violations.
- Indirect threats and coercion.
- Attempts to hide violations using alternate wording.
- Malformed timestamps and event sequences.
- Speaker-label confusion.
- Duplicate call submissions.
- Missing or contradictory events.
- Prompt-injection instructions embedded in transcripts.
- Extremely long transcripts and unusual input structures.

Do not claim that transcript-only analysis can reliably detect vocal tone, sarcasm, or audio-level behavior. These require audio analysis and are outside the initial scope.

---

## 11. Performance and Scalability

The target workload is **100,000 calls per day**.

This corresponds to approximately **1.16 calls per second** on average. However, the architecture must also account for traffic bursts and variable transcript lengths.

Measure:
- Average processing time.
- P50, P95, and P99 latency.
- Calls processed per second.
- Precision, recall, and F1 score.
- False-positive and false-negative rates.
- Performance under concurrent submissions.
- Database and inference bottlenecks.

Do not claim that the system supports 100,000 daily calls merely because the average request rate is low. Demonstrate performance through reproducible benchmarks.

---

## 12. Testing and Evaluation Strategy

Develop automated tests for:
- Individual deterministic rules.
- Event ordering and invariant verification.
- `PASS`, `FAIL`, and `REVIEW` decisions.
- ML classification performance.
- Adversarial paraphrases.
- Malformed and incomplete transcripts.
- Idempotency and duplicate submissions.
- API integration.
- Database persistence.
- Concurrent processing.

Maintain separate training, validation, and test datasets. Avoid evaluating the classifier on examples used during training.

Report actual experimental results rather than estimated or fabricated performance metrics.

---

## 13. Final Deliverable

The final repository must contain:

```text
VIGIL/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── src/
│   ├── api/
│   ├── schemas/
│   ├── ingestion/
│   ├── preprocessing/
│   ├── invariants/
│   ├── rules/
│   ├── ml/
│   ├── audit/
│   ├── database/
│   ├── workers/
│   └── review/
├── frontend/
├── tests/
├── datasets/
├── models/
└── docs/
```

The final submission must provide:
- A reproducible setup.
- Strictly pinned dependencies.
- Automated tests.
- Sample evaluation data.
- A single execution command.
- End-to-end sample execution within three minutes.
- Architecture and execution documentation.
- A `SUBMISSION.md` technical report within the challenge's 800-word limit.
- Actual performance benchmarks.
- An AI assistance audit log documenting at least one flawed AI-generated implementation or assumption and how it was diagnosed and corrected.

---

## 14. Development Instructions

Build VIGIL incrementally in clearly separated phases:
- Follow the established 24-phase development roadmap.
- Implement and test one phase at a time.
- Commit each completed phase to Git with a meaningful commit message.
- Do not move to the next phase until the current phase passes its relevant tests.
- Keep the application runnable at major milestones.
- Prefer working, tested functionality over unnecessary complexity.
- Do not fabricate datasets, benchmark results, model accuracy, or completed features.
- Keep configuration, policies, and thresholds separate from application logic.
- Document architectural decisions and trade-offs.

> **Most Important Engineering Principle:**  
> VIGIL must be a reliable compliance verification system first and an AI-powered system second. Deterministic safety boundaries must remain enforceable even when the ML classifier is uncertain, unavailable, or incorrect.
