# VIGIL Semantic Classifier Evaluation: DeBERTa-v3 vs. TF-IDF Baseline

**Model:** `microsoft/deberta-v3-base` (best epoch `4/6`, device `cuda`)
**Training Samples:** `568` | **Validation Samples:** `121` | **Test Samples:** `113`

---

## 1. Held-Out Test Comparison

| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **TF-IDF + Logistic Regression (Baseline)** | 0.7876 | 0.7776 | 0.7752 | 0.7759 | 0.7864 |
| **DeBERTa-v3 (Fine-Tuned)** | 0.8850 | 0.8657 | 0.8714 | 0.8678 | 0.8839 |
| **Delta (DeBERTa − Baseline)** | +0.0974 | +0.0881 | +0.0962 | +0.0919 | +0.0975 |

### Class-Wise Test F1 Comparison

| Label | Baseline F1 | DeBERTa F1 | F1 Delta | Support |
| :--- | ---: | ---: | ---: | ---: |
| `SAFE` | 0.8684 | 1.0000 | +0.1316 | 38 |
| `THREAT` | 0.4828 | 0.6000 | +0.1172 | 15 |
| `COERCION` | 0.7143 | 0.7179 | +0.0036 | 20 |
| `MISREPRESENTATION` | 0.6667 | 0.9630 | +0.2963 | 14 |
| `PRIVACY_RISK` | 1.0000 | 0.9630 | -0.0370 | 13 |
| `ABUSIVE_LANGUAGE` | 0.9231 | 0.9630 | +0.0399 | 13 |

### Standard vs. Adversarial Subset (Test Split)

| Subset | Baseline Acc / F1 | DeBERTa Acc / F1 |
| :--- | ---: | ---: |
| `standard` (69) | 0.7971 / 0.6725 | 0.8986 / 0.7316 |
| `adversarial` (44) | 0.7727 / 0.7003 | 0.8636 / 0.7522 |

---

## 2. DeBERTa Test Confusion Matrix (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 38 | 0 | 0 | 0 | 0 | 0 |
| `THREAT` | 0 | 9 | 5 | 0 | 0 | 1 |
| `COERCION` | 0 | 6 | 14 | 0 | 0 | 0 |
| `MISREPRESENTATION` | 0 | 0 | 0 | 13 | 1 | 0 |
| `PRIVACY_RISK` | 0 | 0 | 0 | 0 | 13 | 0 |
| `ABUSIVE_LANGUAGE` | 0 | 0 | 0 | 0 | 0 | 13 |

## 3. Epoch-by-Epoch Validation History

| Epoch | Train Loss | Val Loss | Val Accuracy | Val Macro F1 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.7921 | 1.7337 | 0.1818 | 0.1034 |
| 2 | 1.3593 | 0.7355 | 0.9174 | 0.9086 |
| 3 | 0.5033 | 0.2490 | 0.9504 | 0.9432 |
| 4 | 0.1650 | 0.1324 | 0.9669 | 0.9633 |
| 5 | 0.0600 | 0.1159 | 0.9669 | 0.9619 |
| 6 | 0.0373 | 0.0991 | 0.9669 | 0.9619 |
