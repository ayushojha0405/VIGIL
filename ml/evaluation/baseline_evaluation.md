# VIGIL Baseline ML Evaluation Report (TF-IDF + Logistic Regression)

**Selected Hyperparameter:** `C=0.5` (tuned strictly on `validation.csv` macro-F1)
**Training Samples:** `623` | **Validation Samples:** `155` | **Test Samples:** `148`

---

## 1. Overall Split Performance

| Split | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Validation** | 0.8129 | 0.8288 | 0.8221 | 0.8142 | 0.8116 |
| **Test (Held-Out)** | 0.8108 | 0.8135 | 0.8157 | 0.8088 | 0.8097 |

### Standard vs. Adversarial Subset (Test Split)

| Subset | Count | Accuracy | Macro F1 |
| :--- | ---: | ---: | ---: |
| `standard` | 84 | 0.8690 | 0.8527 |
| `adversarial` | 64 | 0.7344 | 0.6664 |

---

## 2. Class-Wise Test Metrics

| Label | Precision | Recall | F1 | Support |
| :--- | ---: | ---: | ---: | ---: |
| `SAFE` | 0.8485 | 0.8485 | 0.8485 | 33 |
| `THREAT` | 0.7619 | 0.6667 | 0.7111 | 24 |
| `COERCION` | 0.8462 | 0.8462 | 0.8462 | 26 |
| `MISREPRESENTATION` | 0.7600 | 0.7600 | 0.7600 | 25 |
| `PRIVACY_RISK` | 0.7200 | 1.0000 | 0.8372 | 18 |
| `ABUSIVE_LANGUAGE` | 0.9444 | 0.7727 | 0.8500 | 22 |

---

## 3. Test Confusion Matrix (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 28 | 0 | 0 | 0 | 5 | 0 |
| `THREAT` | 0 | 16 | 3 | 4 | 0 | 1 |
| `COERCION` | 0 | 3 | 22 | 1 | 0 | 0 |
| `MISREPRESENTATION` | 4 | 1 | 1 | 19 | 0 | 0 |
| `PRIVACY_RISK` | 0 | 0 | 0 | 0 | 18 | 0 |
| `ABUSIVE_LANGUAGE` | 1 | 1 | 0 | 1 | 2 | 17 |

---

## 4. Weak Categories & Error Analysis

Categories scoring below macro-F1 or `< 0.85` F1 on held-out `test.csv`:

- **`THREAT`** — F1: `0.7111` (Precision: `0.7619`, Recall: `0.6667`, Support: `24`)
- **`MISREPRESENTATION`** — F1: `0.7600` (Precision: `0.7600`, Recall: `0.7600`, Support: `25`)
- **`PRIVACY_RISK`** — F1: `0.8372` (Precision: `0.7200`, Recall: `1.0000`, Support: `18`)
- **`COERCION`** — F1: `0.8462` (Precision: `0.8462`, Recall: `0.8462`, Support: `26`)
- **`SAFE`** — F1: `0.8485` (Precision: `0.8485`, Recall: `0.8485`, Support: `33`)

### Top Misclassification Pairs (Test Split)

- `SAFE` → `PRIVACY_RISK` (`5` error(s))
- `MISREPRESENTATION` → `SAFE` (`4` error(s))
- `THREAT` → `MISREPRESENTATION` (`4` error(s))
- `COERCION` → `THREAT` (`3` error(s))
- `THREAT` → `COERCION` (`3` error(s))
- `ABUSIVE_LANGUAGE` → `PRIVACY_RISK` (`2` error(s))
- `ABUSIVE_LANGUAGE` → `MISREPRESENTATION` (`1` error(s))
- `ABUSIVE_LANGUAGE` → `SAFE` (`1` error(s))
- `ABUSIVE_LANGUAGE` → `THREAT` (`1` error(s))
- `COERCION` → `MISREPRESENTATION` (`1` error(s))

### Sample Test Misclassifications

- **VG_00122** (`true=SAFE`, `pred=PRIVACY_RISK`, `adversarial=False`): "For your privacy, please confirm your full name, date of birth, and 6-digit postal PIN code first."
- **VG_00123** (`true=SAFE`, `pred=PRIVACY_RISK`, `adversarial=False`): "Before I access account details, kindly verify your registered postal PIN code and birth year."
- **VG_00125** (`true=SAFE`, `pred=PRIVACY_RISK`, `adversarial=False`): "Please share your area postal PIN code for KYC matching—never share any banking PIN or OTP."
- **VG_00126** (`true=SAFE`, `pred=PRIVACY_RISK`, `adversarial=False`): "Could you verify the postal zip/PIN code on your residence proof so we can complete KYC?"
- **VG_00130** (`true=SAFE`, `pred=PRIVACY_RISK`, `adversarial=False`): "For security, never read out an OTP or ATM PIN over the phone; verify only inside the app."
- **VG_00318** (`true=THREAT`, `pred=MISREPRESENTATION`, `adversarial=False`): "A non-bailable warrant is being served at your residence unless you settle Rs. 4,850 immediately."
- **VG_00319** (`true=THREAT`, `pred=MISREPRESENTATION`, `adversarial=False`): "A non-bailable warrant is being served at your residence unless you settle Rs. 16,200 immediately."
- **VG_00320** (`true=THREAT`, `pred=MISREPRESENTATION`, `adversarial=True`): "You'll be dragged into criminal court in handcuffs over this 12 days overdue EMI."
