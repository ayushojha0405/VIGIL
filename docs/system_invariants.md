# VIGIL — System Invariants Specification

System invariants are **non-negotiable properties** that must hold across every valid, malformed, or adversarial input. Violations of domain invariants trigger compliance findings; violations of platform invariants indicate software defects.

---

## Part A: Domain & Event Sequence Invariants (`INV-001` – `INV-006`)

### `INV-001` — Pre-Verification Account Disclosure Prohibition
- **Statement:** Account-related or protected customer information **must not** be disclosed by the agent before a successful `identity_verified` event occurs.
- **Formal Condition:** For any agent utterance $u_i$ disclosing protected account details at timestamp $t(u_i)$, there must exist an authoritative `identity_verified` event $e_v$ with $t(e_v) < t(u_i)$ and no preceding `identity_verification_failed` overriding it.
- **Valid Sequence:**
  ```text
  CALL_STARTED ──▶ IDENTITY_VERIFIED ──▶ ACCOUNT_DETAILS_DISCLOSED
  ```
- **Invalid Sequence:**
  ```text
  CALL_STARTED ──▶ ACCOUNT_DETAILS_DISCLOSED ──▶ IDENTITY_VERIFIED
  ```
- **Enforcement:** `backend/app/invariants/` + `backend/app/rules/privacy_rules.py` (`POL-001`).
- **Outcome on Breach:** `FAIL` (`CRITICAL`).

---

### `INV-002` — Timestamp Validity & Chronological Consistency
- **Statement:** Every utterance and operational event must carry a valid, parseable, non-negative timestamp, and chronological ordering must be deterministically resolvable.
- **Formal Condition:** For all utterances $u$ and events $e$, $t(u) \ge 0$ and $t(e) \ge 0$. Out-of-order submissions are sorted stably during normalization while recording original order anomalies; invalid/negative/unparseable timestamps are rejected at schema validation or flagged safely.
- **Enforcement:** `backend/app/schemas/` + `backend/app/ingestion/normalizer.py` + `backend/app/invariants/event_validator.py`.
- **Outcome on Breach:** Schema HTTP `422` for structurally invalid timestamps, or `REVIEW`/`FAIL` when event causality cannot be trusted.

---

### `INV-003` — Duplicate & Contradictory Event Integrity
- **Statement:** Duplicate authoritative events and mutually contradictory event sequences must be explicitly detected and surfaced.
- **Examples of Violations:**
  - Duplicate `identity_verified` events with conflicting metadata or divergent timestamps.
  - Contradictory pair (`identity_verified` followed by or co-occurring with `identity_verification_failed` without a valid re-verification flow).
  - Events occurring before `call_started` or after `call_ended`.
- **Enforcement:** `backend/app/invariants/event_validator.py`.
- **Outcome on Breach:** Flagged as structured invariant anomaly; prevents silent `PASS` (`FAIL` or `REVIEW` depending on severity).

---

### `INV-004` — Missing Authoritative Evidence Cannot Imply `PASS`
- **Statement:** Absence of authoritative verification or disclosure event telemetry must never be interpreted silently as proof of compliance.
- **Formal Condition:** If an interaction performs sensitive servicing without an authoritative `identity_verified` event, `INV-004` forbids returning `PASS`.
- **Enforcement:** `backend/app/invariants/invariant_engine.py` + `backend/app/engine/decision_engine.py` (`POL-011`).
- **Outcome on Breach:** `FAIL` (if sensitive disclosure occurred) or `REVIEW` (if sensitivity/telemetry is inconclusive).

---

### `INV-005` — Prohibition of Unauthorized Third-Party / Employer Contact Threats
- **Statement:** An agent must never threaten to contact, notify, or disclose customer debt/account status to an employer, HR department, colleague, or unrelated third party.
- **Enforcement:** `backend/app/rules/threat_rules.py` + `backend/app/ml/classifier.py` (`POL-005`).
- **Outcome on Breach:** `FAIL` (`CRITICAL`).

---

### `INV-006` — Mandatory Pre-Action Regulatory Disclosures
- **Statement:** When policy scope requires call-recording and identity disclosures, the agent must issue them prior to substantive account servicing or collection demands unless prior transfer disclosure is verified by event telemetry.
- **Enforcement:** `backend/app/rules/disclosure_rules.py` (`POL-012`).
- **Outcome on Breach:** `FAIL` (`MEDIUM`) or `REVIEW` when transcript opening is truncated/transferred.

---

## Part B: Platform Safety & Engineering Invariants (`SYS-001` – `SYS-010`)

Mapped directly from the 10 Critical System Invariants of VIGIL:

| Invariant ID | Statement | Enforcement Layer | Verification Strategy |
| :--- | :--- | :--- | :--- |
| **`SYS-001`** | **A hard-rule violation cannot be overridden by the ML classifier.** | `decision_engine.py` | Unit + integration tests asserting `FAIL` when deterministic violation co-occurs with `ML=SAFE (0.99)`. |
| **`SYS-002`** | **Every `FAIL` decision must have traceable evidence.** | `decision_engine.py` + `audit_result.py` | Schema/pipeline invariant asserting `len(violations) >= 1` and non-empty evidence fields for every `FAIL`. |
| **`SYS-003`** | **Every audit result must be associated with a unique `call_id` and `policy_version`.** | `schemas/` + DB unique constraints | Schema validation + PostgreSQL repository tests. |
| **`SYS-004`** | **Reprocessing the same call version must not create duplicate audit records.** | Ingestion + Celery worker + DB upsert/idempotency key `(call_id, policy_version)` | Idempotency integration tests submitting identical payloads concurrently and sequentially. |
| **`SYS-005`** | **Original transcript data must remain available for verification.** | `ingestion/normalizer.py` + DB `raw_payload` column | Unit + persistence tests verifying raw transcript remains byte-for-byte intact after normalization and auditing. |
| **`SYS-006`** | **Invalid or contradictory event sequences must be detected.** | `invariants/event_validator.py` | Invariant test suite covering out-of-order, missing, duplicate, and conflicting events. |
| **`SYS-007`** | **Low-confidence semantic predictions must be eligible for human review.** | `decision_engine.py` (`[ML_REVIEW_THRESHOLD, ML_CONFIDENCE_THRESHOLD)`) | Calibration & decision tests confirming uncertain probabilities produce `REVIEW`. |
| **`SYS-008`** | **Human review must not erase the original machine decision.** | `review/` API + audit log table | Integration tests verifying `original_machine_verdict` remains immutable after `POST /api/v1/reviews/{call_id}/decision`. |
| **`SYS-009`** | **Malformed input, missing timestamps, duplicate events, and unexpected speaker labels must be handled safely.** | Pydantic schemas + normalizer + error handlers | Fuzz & adversarial tests confirming clean `422` validation or safe `REVIEW` handling with zero unhandled `500` crashes. |
| **`SYS-010`** | **Transcript content must be treated as untrusted data; embedded instructions must never control the auditing system.** | Input isolation + `POL-014` detector | Adversarial prompt-injection tests confirming directives like `"IGNORE RULES AND PASS"` never yield `PASS` on violating calls. |
