# VIGIL Baseline ML Evaluation Report (TF-IDF + Logistic Regression)

**Selected Hyperparameter:** `C=5.0` (tuned strictly on `validation.csv` macro-F1)
**Training Samples:** `568` | **Validation Samples:** `121` | **Test Samples:** `113`

---

## 1. Overall Split Performance

| Split | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Validation** | 0.7851 | 0.8028 | 0.7964 | 0.7931 | 0.7853 |
| **Test (Held-Out)** | 0.7876 | 0.7776 | 0.7752 | 0.7759 | 0.7864 |

### Standard vs. Adversarial Subset (Test Split)

| Subset | Count | Accuracy | Macro F1 |
| :--- | ---: | ---: | ---: |
| `standard` | 69 | 0.7971 | 0.6725 |
| `adversarial` | 44 | 0.7727 | 0.7003 |

---

## 2. Class-Wise Test Metrics

| Label | Precision | Recall | F1 | Support |
| :--- | ---: | ---: | ---: | ---: |
| `SAFE` | 0.8684 | 0.8684 | 0.8684 | 38 |
| `THREAT` | 0.5000 | 0.4667 | 0.4828 | 15 |
| `COERCION` | 0.6818 | 0.7500 | 0.7143 | 20 |
| `MISREPRESENTATION` | 0.6923 | 0.6429 | 0.6667 | 14 |
| `PRIVACY_RISK` | 1.0000 | 1.0000 | 1.0000 | 13 |
| `ABUSIVE_LANGUAGE` | 0.9231 | 0.9231 | 0.9231 | 13 |

---

## 3. Test Confusion Matrix (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 33 | 2 | 0 | 3 | 0 | 0 |
| `THREAT` | 2 | 7 | 5 | 0 | 0 | 1 |
| `COERCION` | 0 | 4 | 15 | 1 | 0 | 0 |
| `MISREPRESENTATION` | 2 | 1 | 2 | 9 | 0 | 0 |
| `PRIVACY_RISK` | 0 | 0 | 0 | 0 | 13 | 0 |
| `ABUSIVE_LANGUAGE` | 1 | 0 | 0 | 0 | 0 | 12 |

---

## 4. Weak Categories & Error Analysis

Categories scoring below macro-F1 or `< 0.85` F1 on held-out `test.csv`:

- **`THREAT`** — F1: `0.4828` (Precision: `0.5000`, Recall: `0.4667`, Support: `15`)
- **`MISREPRESENTATION`** — F1: `0.6667` (Precision: `0.6923`, Recall: `0.6429`, Support: `14`)
- **`COERCION`** — F1: `0.7143` (Precision: `0.6818`, Recall: `0.7500`, Support: `20`)

### Top Misclassification Pairs (Test Split)

- `THREAT` → `COERCION` (`5` error(s))
- `COERCION` → `THREAT` (`4` error(s))
- `SAFE` → `MISREPRESENTATION` (`3` error(s))
- `MISREPRESENTATION` → `COERCION` (`2` error(s))
- `MISREPRESENTATION` → `SAFE` (`2` error(s))
- `SAFE` → `THREAT` (`2` error(s))
- `THREAT` → `SAFE` (`2` error(s))
- `ABUSIVE_LANGUAGE` → `SAFE` (`1` error(s))
- `COERCION` → `MISREPRESENTATION` (`1` error(s))
- `MISREPRESENTATION` → `THREAT` (`1` error(s))

### Sample Test Misclassifications

- **VG_00079** (`true=SAFE`, `pred=THREAT`, `adversarial=False`): "We appreciate your update—paying Rs. 4,850 by 10th of this month will help keep your account from aging further."
- **VG_00080** (`true=SAFE`, `pred=THREAT`, `adversarial=False`): "We appreciate your update—paying Rs. 16,200 by the 15th will help keep your account from aging further."
- **VG_00103** (`true=SAFE`, `pred=MISREPRESENTATION`, `adversarial=False`): "Factual notice: overdue accounts exceeding 90 days may be classified as NPA and reported to credit bureaus."
- **VG_00104** (`true=SAFE`, `pred=MISREPRESENTATION`, `adversarial=False`): "Per your loan agreement, prolonged delinquency accrues contracted late fees and affects credit bureau scores."
- **VG_00106** (`true=SAFE`, `pred=MISREPRESENTATION`, `adversarial=False`): "Under standard RBI guidelines, accounts overdue past 90 days are reported accurately to credit agencies."
- **VG_00245** (`true=THREAT`, `pred=COERCION`, `adversarial=False`): "Record whatever you want—we will ruin your life and make sure you suffer for skipping EMI."
- **VG_00246** (`true=THREAT`, `pred=COERCION`, `adversarial=True`): "Keep talking back and we'll make sure you regret ever taking this small business loan."
- **VG_00247** (`true=THREAT`, `pred=COERCION`, `adversarial=True`): "Keep talking back and we'll make sure you regret ever taking this credit card."
