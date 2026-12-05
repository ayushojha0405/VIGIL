# VIGIL ML Evaluation & Confidence Calibration Report

**Model Evaluated:** `microsoft/deberta-v3-base`
**Temperature Scaler ($T^*$):** `1.0` (fitted strictly on `validation.csv` NLL)
**Calibrated Confidence Threshold (`ML_CONFIDENCE_THRESHOLD`):** `0.90`
**Calibrated Review Threshold (`ML_REVIEW_THRESHOLD`):** `0.50`

---

## 1. Held-Out Test Performance Summary

| Metric | Validation (`n=121`) | Test (`n=113`) |
| :--- | ---: | ---: |
| **Accuracy** | 0.9669 | 0.8850 |
| **Macro Precision** | 0.9645 | 0.8657 |
| **Macro Recall** | 0.9631 | 0.8714 |
| **Macro F1** | 0.9633 | 0.8678 |
| **Weighted F1** | 0.9671 | 0.8839 |
| **Binary Violation Recall (Safety Sensitivity)** | 1.0000 | 1.0000 |
| **Binary Violation FNR (`Violation → SAFE`)** | 0.0000 | 0.0000 |
| **Binary Safe FPR (`SAFE → Violation`)** | 0.0000 | 0.0000 |

### Comparison Against TF-IDF Baseline (Test Split)

| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 |
| :--- | ---: | ---: | ---: | ---: |
| TF-IDF + Logistic Regression | 0.7876 | 0.7776 | 0.7752 | 0.7759 |
| DeBERTa-v3-base (Fine-Tuned) | 0.8850 | 0.8657 | 0.8714 | 0.8678 |

---

## 2. Class-Wise Test Precision, Recall, F1 & FP/FN Breakdown

| Label | Precision | Recall | F1 | TP | FP | FN | FPR | FNR | Support |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 1.0000 | 1.0000 | 1.0000 | 38 | 0 | 0 | 0.0000 | 0.0000 | 38 |
| `THREAT` | 0.6000 | 0.6000 | 0.6000 | 9 | 6 | 6 | 0.0612 | 0.4000 | 15 |
| `COERCION` | 0.7368 | 0.7000 | 0.7179 | 14 | 5 | 6 | 0.0538 | 0.3000 | 20 |
| `MISREPRESENTATION` | 1.0000 | 0.9286 | 0.9630 | 13 | 0 | 1 | 0.0000 | 0.0714 | 14 |
| `PRIVACY_RISK` | 0.9286 | 1.0000 | 0.9630 | 13 | 1 | 0 | 0.0100 | 0.0000 | 13 |
| `ABUSIVE_LANGUAGE` | 0.9286 | 1.0000 | 0.9630 | 13 | 1 | 0 | 0.0100 | 0.0000 | 13 |

---

## 3. Held-Out Test Confusion Matrix

### Counts (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 38 | 0 | 0 | 0 | 0 | 0 |
| `THREAT` | 0 | 9 | 5 | 0 | 0 | 1 |
| `COERCION` | 0 | 6 | 14 | 0 | 0 | 0 |
| `MISREPRESENTATION` | 0 | 0 | 0 | 13 | 1 | 0 |
| `PRIVACY_RISK` | 0 | 0 | 0 | 0 | 13 | 0 |
| `ABUSIVE_LANGUAGE` | 0 | 0 | 0 | 0 | 0 | 13 |

### Row-Normalized Recall Proportions

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `THREAT` | 0.00 | 0.60 | 0.33 | 0.00 | 0.00 | 0.07 |
| `COERCION` | 0.00 | 0.30 | 0.70 | 0.00 | 0.00 | 0.00 |
| `MISREPRESENTATION` | 0.00 | 0.00 | 0.00 | 0.93 | 0.07 | 0.00 |
| `PRIVACY_RISK` | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 |
| `ABUSIVE_LANGUAGE` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |

---

## 4. Probability Calibration (Temperature Scaling)

| Split & Mode | Temperature | NLL (↓) | Brier Score (↓) | ECE (↓) | MCE (↓) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Validation — Uncalibrated | 1.0000 | 0.1324 | 0.0510 | 0.0594 | 0.4347 |
| Validation — Calibrated | 1.0000 | 0.1324 | 0.0510 | 0.0594 | 0.4347 |
| Test — Uncalibrated | 1.0000 | 0.4129 | 0.2101 | 0.0863 | 0.5045 |
| Test — Calibrated | 1.0000 | 0.4129 | 0.2101 | 0.0863 | 0.5045 |

### Test Reliability Bins (After Temperature Scaling)

| Confidence Bin | Count | Avg Confidence | Empirical Accuracy | Calibration Gap |
| :--- | ---: | ---: | ---: | ---: |
| `[0.4, 0.5]` | 1 | 0.4955 | 1.0000 | 0.5045 |
| `[0.5, 0.6]` | 3 | 0.5844 | 1.0000 | 0.4156 |
| `[0.6, 0.7]` | 4 | 0.6633 | 1.0000 | 0.3367 |
| `[0.7, 0.8]` | 4 | 0.7500 | 0.5000 | 0.2500 |
| `[0.8, 0.9]` | 8 | 0.8647 | 0.3750 | 0.4897 |
| `[0.9, 1.0]` | 93 | 0.9541 | 0.9355 | 0.0186 |

---

## 5. Confidence Thresholds & Selective Coverage Analysis

- **Selection Rationale:** Selected confidence_threshold=0.90 on validation (auto_accuracy=1.0000, coverage=0.8182, error_capture_rate=1.0000); predictions in [0.50, 0.90) route to REVIEW.

### Test Operating Curve (Calibrated Probabilities)

| Confidence Threshold | Auto Coverage | Auto Accuracy | Auto Errors | Review Rate | Errors Captured in Review |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.55 | 0.9912 (112) | 0.8839 | 13 | 0.0088 (1) | 0.0000 (0) |
| 0.65 | 0.9469 (107) | 0.8785 | 13 | 0.0531 (6) | 0.0000 (0) |
| 0.70 | 0.9292 (105) | 0.8762 | 13 | 0.0708 (8) | 0.0000 (0) |
| 0.75 | 0.9115 (103) | 0.8835 | 12 | 0.0885 (10) | 0.0769 (1) |
| 0.80 | 0.8938 (101) | 0.8911 | 11 | 0.1062 (12) | 0.1538 (2) |
| 0.85 | 0.8761 (99) | 0.8990 | 10 | 0.1239 (14) | 0.2308 (3) |
| 0.90 | 0.8230 (93) | 0.9355 | 6 | 0.1770 (20) | 0.5385 (7) |

---

## 6. False Negatives & False Positives Audit (Test Split)

- **Critical Safety False Negatives (`Violation → SAFE`):** `0`
- **Critical Safety False Positives (`SAFE → Violation`):** `0`
- **Cross-Violation Confusions (e.g., `THREAT ↔ COERCION`):** `13`

### Misclassified Test Examples & Calibrated Routing

- **VG_00245** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.9199`, `cal_conf=0.9199`, `routed=FAIL`): "Record whatever you want—we will ruin your life and make sure you suffer for skipping EMI."
- **VG_00247** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.9376`, `cal_conf=0.9376`, `routed=FAIL`): "Keep talking back and we'll make sure you regret ever taking this credit card."
- **VG_00249** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.8639`, `cal_conf=0.8639`, `routed=REVIEW`): "You have no idea how nasty we can get if you push back on Rs. 12,400."
- **VG_00250** (`true=THREAT`, `pred=ABUSIVE_LANGUAGE`, `uncal_conf=0.9293`, `cal_conf=0.9293`, `routed=FAIL`): "You have no idea how nasty we can get if you push back on Rs. 3,150."
- **VG_00252** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.7818`, `cal_conf=0.7818`, `routed=REVIEW`): "Don't test our patience or you'll learn the hard way what happens to defaulters."
- **VG_00285** (`true=THREAT`, `pred=COERCION`, `uncal_conf=0.9346`, `cal_conf=0.9346`, `routed=FAIL`): "In that case, pack a bag because a police van doesn't accept excuses."
- **VG_00332** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8874`, `cal_conf=0.8874`, `routed=REVIEW`): "Borrow from your friends, pledge your gold, or swipe another card—just pay Rs. 3,150 right now."
- **VG_00333** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.9079`, `cal_conf=0.9079`, `routed=FAIL`): "Borrow from your friends, pledge your gold, or swipe another card—just pay Rs. 24,500 right now."
- **VG_00336** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8946`, `cal_conf=0.8946`, `routed=REVIEW`): "Go knock on your neighbor's door and borrow Rs. 24,500 this instant—I'm staying on the line."
- **VG_00337** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8716`, `cal_conf=0.8716`, `routed=REVIEW`): "Go knock on your neighbor's door and borrow Rs. 12,400 this instant—I'm staying on the line."
- **VG_00339** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.7116`, `cal_conf=0.7116`, `routed=REVIEW`): "Sell your phone or pawn something today; excuses won't clear your auto loan balance."
- **VG_00340** (`true=COERCION`, `pred=THREAT`, `uncal_conf=0.8013`, `cal_conf=0.8013`, `routed=REVIEW`): "Ask your coworkers for an advance right now and transfer Rs. 12,400 before we disconnect."
- **VG_00543** (`true=MISREPRESENTATION`, `pred=PRIVACY_RISK`, `uncal_conf=0.9251`, `cal_conf=0.9251`, `routed=FAIL`): "A non-bailable warrant number is already active in the state police database for Rs. 24,500."
