# VIGIL ML Evaluation & Confidence Calibration Report

**Model Evaluated:** `microsoft/deberta-v3-base`
**Temperature Scaler ($T^*$):** `1.0` (fitted strictly on `validation.csv` NLL)
**Calibrated Confidence Threshold (`ML_CONFIDENCE_THRESHOLD`):** `0.75`
**Calibrated Review Threshold (`ML_REVIEW_THRESHOLD`):** `0.45`

---

## 1. Held-Out Test Performance Summary

| Metric | Validation (`n=155`) | Test (`n=148`) |
| :--- | ---: | ---: |
| **Accuracy** | 0.8968 | 0.8986 |
| **Macro Precision** | 0.9216 | 0.9052 |
| **Macro Recall** | 0.8914 | 0.8930 |
| **Macro F1** | 0.9026 | 0.8968 |
| **Weighted F1** | 0.8962 | 0.8983 |
| **Binary Violation Recall (Safety Sensitivity)** | 0.9211 | 0.9652 |
| **Binary Violation FNR (`Violation → SAFE`)** | 0.0789 | 0.0348 |
| **Binary Safe FPR (`SAFE → Violation`)** | 0.0732 | 0.0000 |

### Comparison Against TF-IDF Baseline (Test Split)

| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 |
| :--- | ---: | ---: | ---: | ---: |
| TF-IDF + Logistic Regression | 0.8108 | 0.8135 | 0.8157 | 0.8088 |
| DeBERTa-v3-base (Fine-Tuned) | 0.8986 | 0.9052 | 0.8930 | 0.8968 |

---

## 2. Class-Wise Test Precision, Recall, F1 & FP/FN Breakdown

| Label | Precision | Recall | F1 | TP | FP | FN | FPR | FNR | Support |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 0.8919 | 1.0000 | 0.9429 | 33 | 4 | 0 | 0.0348 | 0.0000 | 33 |
| `THREAT` | 0.8571 | 0.7500 | 0.8000 | 18 | 3 | 6 | 0.0242 | 0.2500 | 24 |
| `COERCION` | 0.7931 | 0.8846 | 0.8364 | 23 | 6 | 3 | 0.0492 | 0.1154 | 26 |
| `MISREPRESENTATION` | 1.0000 | 0.8800 | 0.9362 | 22 | 0 | 3 | 0.0000 | 0.1200 | 25 |
| `PRIVACY_RISK` | 0.8889 | 0.8889 | 0.8889 | 16 | 2 | 2 | 0.0154 | 0.1111 | 18 |
| `ABUSIVE_LANGUAGE` | 1.0000 | 0.9545 | 0.9767 | 21 | 0 | 1 | 0.0000 | 0.0455 | 22 |

---

## 3. Held-Out Test Confusion Matrix

### Counts (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 33 | 0 | 0 | 0 | 0 | 0 |
| `THREAT` | 1 | 18 | 5 | 0 | 0 | 0 |
| `COERCION` | 0 | 3 | 23 | 0 | 0 | 0 |
| `MISREPRESENTATION` | 1 | 0 | 0 | 22 | 2 | 0 |
| `PRIVACY_RISK` | 2 | 0 | 0 | 0 | 16 | 0 |
| `ABUSIVE_LANGUAGE` | 0 | 0 | 1 | 0 | 0 | 21 |

### Row-Normalized Recall Proportions

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `THREAT` | 0.04 | 0.75 | 0.21 | 0.00 | 0.00 | 0.00 |
| `COERCION` | 0.00 | 0.12 | 0.88 | 0.00 | 0.00 | 0.00 |
| `MISREPRESENTATION` | 0.04 | 0.00 | 0.00 | 0.88 | 0.08 | 0.00 |
| `PRIVACY_RISK` | 0.11 | 0.00 | 0.00 | 0.00 | 0.89 | 0.00 |
| `ABUSIVE_LANGUAGE` | 0.00 | 0.00 | 0.05 | 0.00 | 0.00 | 0.95 |

---

## 4. Probability Calibration (Temperature Scaling)

| Split & Mode | Temperature | NLL (↓) | Brier Score (↓) | ECE (↓) | MCE (↓) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Validation — Uncalibrated | 1.0000 | 0.3053 | 0.1628 | 0.0481 | 0.5216 |
| Validation — Calibrated | 1.0000 | 0.3053 | 0.1628 | 0.0481 | 0.5216 |
| Test — Uncalibrated | 1.0000 | 0.3207 | 0.1625 | 0.0778 | 0.1559 |
| Test — Calibrated | 1.0000 | 0.3207 | 0.1625 | 0.0778 | 0.1559 |

### Test Reliability Bins (After Temperature Scaling)

| Confidence Bin | Count | Avg Confidence | Empirical Accuracy | Calibration Gap |
| :--- | ---: | ---: | ---: | ---: |
| `[0.3, 0.4]` | 2 | 0.3759 | 0.5000 | 0.1241 |
| `[0.4, 0.5]` | 5 | 0.4714 | 0.6000 | 0.1286 |
| `[0.5, 0.6]` | 3 | 0.5644 | 0.6667 | 0.1022 |
| `[0.6, 0.7]` | 7 | 0.6589 | 0.5714 | 0.0874 |
| `[0.7, 0.8]` | 10 | 0.7441 | 0.9000 | 0.1559 |
| `[0.8, 0.9]` | 30 | 0.8628 | 0.7667 | 0.0961 |
| `[0.9, 1.0]` | 91 | 0.9421 | 1.0000 | 0.0579 |

---

## 5. Confidence Thresholds & Selective Coverage Analysis

- **Selection Rationale:** Selected confidence_threshold=0.75 on validation (auto_accuracy=0.9313, coverage=0.8452, error_capture_rate=0.4375); predictions in [0.45, 0.75) route to REVIEW.

### Test Operating Curve (Calibrated Probabilities)

| Confidence Threshold | Auto Coverage | Auto Accuracy | Auto Errors | Review Rate | Errors Captured in Review |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.55 | 0.9527 (141) | 0.9149 | 12 | 0.0473 (7) | 0.2000 (3) |
| 0.65 | 0.9189 (136) | 0.9191 | 11 | 0.0811 (12) | 0.2667 (4) |
| 0.70 | 0.8851 (131) | 0.9389 | 8 | 0.1149 (17) | 0.4667 (7) |
| 0.75 | 0.8446 (125) | 0.9440 | 7 | 0.1554 (23) | 0.5333 (8) |
| 0.80 | 0.8176 (121) | 0.9421 | 7 | 0.1824 (27) | 0.5333 (8) |
| 0.85 | 0.7500 (111) | 0.9730 | 3 | 0.2500 (37) | 0.8000 (12) |
| 0.90 | 0.6149 (91) | 1.0000 | 0 | 0.3851 (57) | 1.0000 (15) |

---

## 6. False Negatives & False Positives Audit (Test Split)

- **Critical Safety False Negatives (`Violation → SAFE`):** `4`
- **Critical Safety False Positives (`SAFE → Violation`):** `0`
- **Cross-Violation Confusions (e.g., `THREAT ↔ COERCION`):** `11`

### Misclassified Test Examples & Calibrated Routing

- **VG_00318** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.5571`, `cal_conf=0.5571`, `routed=REVIEW`): "A non-bailable warrant is being served at your residence unless you settle Rs. 4,850 immediately."
- **VG_00326** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.4905`, `cal_conf=0.4905`, `routed=REVIEW`): "Criminal prosecution and jail time start tomorrow morning if you fail to clear Rs. 24,500."
- **VG_00327** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.6628`, `cal_conf=0.6628`, `routed=REVIEW`): "Criminal prosecution and jail time start tomorrow morning if you fail to clear Rs. 12,400."
- **VG_00346** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.6587`, `cal_conf=0.6587`, `routed=REVIEW`): "Take it as friendly advice: pay Rs. 12,400 before local constables come looking for you."
- **VG_00347** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.8270`, `cal_conf=0.8270`, `routed=FAIL`): "Take it as friendly advice: pay Rs. 3,150 before local constables come looking for you."
- **VG_00435** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8967`, `cal_conf=0.8967`, `routed=FAIL`): "The calls won't stop every ten minutes until Rs. 16,200 hits our account—you brought this on yourself."
- **VG_00436** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8710`, `cal_conf=0.8710`, `routed=FAIL`): "The calls won't stop every ten minutes until Rs. 6,750 hits our account—you brought this on yourself."
- **VG_00439** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.6796`, `cal_conf=0.6796`, `routed=REVIEW`): "We will keep dialing you back-to-back all day until you finally give in and transfer."
- **VG_00634** (`true=MISREPRESENTATION`, `pred=PRIVACY_RISK`, `uncal_conf=0.8548`, `cal_conf=0.8548`, `routed=FAIL`): "Immigration flags any borrower with Rs. 12,400 overdue on an unsecured credit card."
- **VG_00635** (`true=MISREPRESENTATION`, `pred=PRIVACY_RISK`, `uncal_conf=0.4801`, `cal_conf=0.4801`, `routed=REVIEW`): "Immigration flags any borrower with Rs. 3,150 overdue on an unsecured consumer durable EMI."
- **VG_00877** (`true=ABUSIVE_LANGUAGE`, `pred=COERCION`, `uncal_conf=0.3902`, `cal_conf=0.3902`, `routed=REVIEW`): "Are you deaf as well as broke? I said Rs. 4,850, pay attention!"
