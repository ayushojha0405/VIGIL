# VIGIL Quantitative Performance & Adversarial Robustness Report

**Generated:** `2026-12-06T05:41:43.422663+00:00`

## 1. Adversarial Robustness Suite (32 Curated Calls Across 7 Threat Vectors)

Vectors tested: indirect threats, paraphrased threats, OTP wording variations & obfuscation, prompt injection, ambiguous/unauthorized promises, customer-vs-agent speaker confusion, malformed event sequences, and compliant hard negatives.

| Mode | Precision | Recall | F1 | FPR | FNR | Verdict Match Rate |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic` | 1.0000 | 0.7000 | 0.8235 | 0.0000 | 0.3000 | 0.8125 |
| `baseline` | 0.6250 | 1.0000 | 0.7692 | 1.0000 | 0.0000 | 0.6250 |
| `deberta` | 0.9524 | 1.0000 | 0.9756 | 0.0833 | 0.0000 | 0.9688 |

## 2. Sequential Volume Throughput (1k / 10k / 100k Calls)

| Mode | Calls | Utterances/Call | Elapsed (s) | Throughput (calls/s) | Projected Calls/Day | Avg (ms) | P95 (ms) | P99 (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic` | 1,000 | 4 | 0.52 | 1,917.88 | 165,705,104 | 0.520 | 0.738 | 1.007 |
| `deterministic` | 10,000 | 4 | 6.82 | 1,467.23 | 126,768,503 | 0.680 | 0.934 | 4.945 |
| `baseline` | 1,000 | 4 | 5.94 | 168.31 | 14,541,867 | 5.938 | 13.458 | 39.398 |
| `baseline` | 10,000 | 4 | 41.18 | 242.85 | 20,981,828 | 4.115 | 4.984 | 11.314 |
| `deterministic` | 100,000 | 4 | 59.80 | 1,672.24 | 144,481,728 | 0.596 | 0.843 | 1.037 |
| `deterministic` | 200 | 200 | 3.25 | 61.56 | 5,318,909 | 16.240 | 18.072 | 21.821 |
| `baseline` | 100 | 200 | 3.54 | 28.27 | 2,442,233 | 35.374 | 39.615 | 48.844 |

## 3. Concurrent Processing & Worker Scaling

| Workload | Workers | Elapsed (s) | Throughput (calls/s) | Speedup | Projected Calls/Day | P95 (ms) | P99 (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic_4k` | 1 | 2.36 | 1,693.96 | 1.00x | 146,357,713 | 0.890 | 1.116 |
| `deterministic_4k` | 4 | 3.71 | 1,076.95 | 0.64x | 93,048,406 | 0.806 | 0.955 |
| `deterministic_4k` | 8 | 2.94 | 1,362.11 | 0.80x | 117,686,728 | 0.838 | 1.076 |
| `baseline_4k` | 1 | 15.95 | 250.73 | 1.00x | 21,663,362 | 5.358 | 7.320 |
| `baseline_4k` | 4 | 10.87 | 368.15 | 1.47x | 31,808,424 | 6.116 | 32.949 |
| `baseline_4k` | 8 | 9.46 | 422.88 | 1.69x | 36,537,000 | 17.731 | 44.917 |

## 4. Queue Backlog Drain (`InMemoryJobStore`, 2,000 Queued Jobs)

| Workers | Enqueue (s) | Drain (s) | Throughput (jobs/s) | Speedup | Lost Jobs | P95 (ms) | P99 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.0958 | 1.6953 | 1,179.71 | 1.00x | 0 | 1.065 | 1.339 |
| 4 | 0.0991 | 1.6207 | 1,234.06 | 1.05x | 0 | 1.134 | 48.989 |
