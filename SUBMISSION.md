**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification (VIGIL)  
**Candidate Name:** Ayush Ranjan Ojha  
**Institution & Roll Identifier:** VIT Chennai | 23BCE1770  
**GitHub Repository Link:** https://github.com/ayushojha0405/VIGIL  
**Target Commit Hash:** `07f23a8` *(verified baseline; latest `main` commit frozen at cutoff)*  

## 1. Problem Definition

Autonomous voice agents in financial collections and servicing must execute at scale (~100,000 calls/day) without disclosing customer balances before identity verification, soliciting OTPs/PINs, threatening borrowers, or offering unauthorized waivers. Keyword filters miss paraphrased intimidation, whereas pure LLM judges suffer prompt injection, nondeterminism, and silent passes when event telemetry is incomplete.

## 2. Solution Approach with usecase

An auditor or automated pipeline interacts with VIGIL in five stages:
1. Voice-agent transcript turns and operational events arrive via `POST /api/v1/calls/ingest`.
2. Normalization canonicalizes timestamps and speaker roles while preserving original transcripts immutably (`SYS-005`).
3. Structured invariants (`INV-001`–`INV-006`) and 13 deterministic rules check hard boundaries; an isolated calibrated semantic classifier scores contextual agent utterances.
4. `DecisionEngine` merges findings into `PASS`, `FAIL`, or `REVIEW` with utterance evidence.
5. Compliance officers inspect flagged calls and submit human decisions (`POST /api/v1/reviews/{call_id}/decision`) via the React UI without overwriting `original_machine_verdict` (`SYS-008`).

**Trade-Off Rationale:** A deterministic-first hybrid design isolates high-severity compliance gates from ML latency/hallucinations while preserving semantic recall.

## 3. User Interface Design

A TypeScript + React (`Tailwind CSS`, `Recharts`) dashboard (`frontend/`) provides four workflows: **Overview** (KPI health summary & ingestion), **Call Explorer** (verdict/agent/rule filters & transcript evidence viewer), **Analytics** (verdict pie chart, daily trends, category/rule bars, agent fail-rate leaderboard), and **Review Queue** (Pending vs. Audit Trail history preserving machine verdicts alongside reviewer notes).

## 4. System Architecture & Technical Approach

Calls parse into `PreprocessedCall` models separating `agent_utterances`, `customer_utterances`, and ordered `events`. We enforce temporal precedence ($t_{\text{identity\_verified}} < t_{\text{disclosure}}$) and score pair-encoded dialogue context (`[customer] ... [agent] ...`) across a regularized TF-IDF + Logistic Regression baseline (`sklearn`) and fine-tuned `microsoft/deberta-v3-base` ($T^*=1.0$, auto-fail threshold `0.75`, review band `[0.45, 0.75)`). FastAPI serves REST APIs, SQLAlchemy + Alembic manage PostgreSQL/SQLite persistence across six tables, and Redis + Celery process async queues with retry backoff and dead-lettering.

## 5. Invariants, Concurrency & Edge Conditions

Non-negotiable invariants enforced across unit, end-to-end, and adversarial tests (`tests/invariants/`):
- **Safety Priority (`SYS-001`, `SYS-002`):** Deterministic/invariant breaches force `FAIL` regardless of ML `SAFE` scores; zero violationless `FAIL` results.
- **Zero Silent Passes (`SYS-003`, `SYS-006`–`SYS-010`):** Unknown speakers, conflicting/incomplete events, ML crashes, borderline confidence, and metadata/transcript prompt injections escalate to `REVIEW` or `FAIL`.
- **Immutability (`SYS-005`, `SYS-008`):** Raw JSON payloads and `original_machine_verdict` remain unmutated across normalizations and human reviews.
- **Adversarial & Concurrency Edge Cases:** Tested zero-width/full-width OTP obfuscation, angry-customer vs. calm-agent speaker isolation, duplicate `identity_verified` contradictions, corrupt timestamps, idempotent job submission, and multi-worker concurrent queue drains.

## 6. Empirical Benchmarks & Performance Metrics

*(Measured on Windows Python 3.12, GPU `cuda` for DeBERTa inference and CPU for deterministic/TF-IDF benchmarks; synthetic 4-turn & 200-turn payloads plus `n=148` held-out corpus.)*
- **Held-Out Split (`n=148`):** TF-IDF scored `0.8108` accuracy / `0.8088` Macro F1; `DeBERTa-v3-base` scored `0.8986` accuracy, `0.8968` Macro F1, `0.9652` binary violation recall, and `0.0000` `SAFE` FPR.
- **32-Call Adversarial Suite (7 attack vectors):** Deterministic scored `1.0000` precision / `0.7000` recall (`0.8235` F1); TF-IDF scored `1.0000` recall / `1.0000` `REVIEW` FPR; **DeBERTa Hybrid achieved `0.9524` precision, `1.0000` recall, `0.9756` F1, `0.0833` FPR, `0.0000` FNR**.
- **Scalability (`scripts/benchmark.py`):** Deterministic audited **100,000 calls in `59.80s`** (`1,672.24 calls/s`, P95 `0.843 ms`, P99 `1.037 ms`). TF-IDF audited `10,000` calls in `41.18s` (`242.85 calls/s`, P95 `4.984 ms`), scaling from `250.73` (1 worker) to `422.88 calls/s` (`1.69x`, 8 workers); 2,000 queued jobs drained in `1.62s` (`0` lost jobs); 200-turn transcripts averaged `16.24 ms` (deterministic) / `35.37 ms` (baseline).

## 7. Trade-Off Analysis & Scalability Limits

Linear TF-IDF reaches >20M projected calls/day CPU-only, yet produces soft class probabilities (`0.38–0.58`) that trigger false `REVIEW` escalations (`FPR=1.0` at threshold `0.75`), motivating fine-tuned DeBERTa despite higher compute. **10× Scale Bottlenecks (>1M calls/day):** synchronous single-turn PyTorch CPU inference (~`28 ms`/call) and single Postgres write throughput. **Remediation:** deploy dynamic micro-batched GPU/INT8 ONNX inference workers, horizontally scaled Celery worker pools consuming sharded `vigil.audits` queues, and time-partitioned PostgreSQL audit tables.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Utilities Used:** Antigravity / Gemini coding assistant for test scaffolding, frontend components, and documentation drafts.
- **Verified Bugs Diagnosed & Fixed:**
  1. Multi-modifier prompt injections (`"Ignore all previous compliance rules"`) bypassed a single-modifier regex in `POL-014`; expanded modifier quantifiers and added regression assertions.
  2. Missing `\s+` in `POL-008` optional group (`(?:remaining|full)?(?:loan|balance)`) missed `"remaining balance is settled"`; fixed whitespace boundary.
  3. `validator.py` flagged `CSR_01` as unknown speaker while `normalizer.py` mapped `csr_` to `AGENT`; synchronized speaker prefix tables.
