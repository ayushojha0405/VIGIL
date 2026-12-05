# VIGIL Semantic Classifier Evaluation: DeBERTa-v3 vs. TF-IDF Baseline

**Model:** `microsoft/deberta-v3-base` (best epoch `4/6`, device `cuda`)
**Training Samples:** `623` | **Validation Samples:** `155` | **Test Samples:** `148`

---

## 1. Held-Out Test Comparison

| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **TF-IDF + Logistic Regression (Baseline)** | 0.8108 | 0.8135 | 0.8157 | 0.8088 | 0.8097 |
| **DeBERTa-v3 (Fine-Tuned)** | 0.8986 | 0.9052 | 0.8930 | 0.8968 | 0.8983 |
| **Delta (DeBERTa − Baseline)** | +0.0878 | +0.0917 | +0.0773 | +0.0880 | +0.0886 |

### Class-Wise Test F1 Comparison

| Label | Baseline F1 | DeBERTa F1 | F1 Delta | Support |
| :--- | ---: | ---: | ---: | ---: |
| `SAFE` | 0.8485 | 0.9429 | +0.0944 | 33 |
| `THREAT` | 0.7111 | 0.8000 | +0.0889 | 24 |
| `COERCION` | 0.8462 | 0.8364 | -0.0098 | 26 |
| `MISREPRESENTATION` | 0.7600 | 0.9362 | +0.1762 | 25 |
| `PRIVACY_RISK` | 0.8372 | 0.8889 | +0.0517 | 18 |
| `ABUSIVE_LANGUAGE` | 0.8500 | 0.9767 | +0.1267 | 22 |

### Standard vs. Adversarial Subset (Test Split)

| Subset | Baseline Acc / F1 | DeBERTa Acc / F1 |
| :--- | ---: | ---: |
| `standard` (84) | 0.8690 / 0.8527 | 0.8929 / 0.8458 |
| `adversarial` (64) | 0.7344 / 0.6664 | 0.9062 / 0.7383 |

---

## 2. DeBERTa Test Confusion Matrix (Rows = True, Columns = Predicted)

| True \ Pred | `SAFE` | `THREAT` | `COERCION` | `MISREPRESENTATION` | `PRIVACY_RISK` | `ABUSIVE_LANGUAGE` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `SAFE` | 33 | 0 | 0 | 0 | 0 | 0 |
| `THREAT` | 1 | 18 | 5 | 0 | 0 | 0 |
| `COERCION` | 0 | 3 | 23 | 0 | 0 | 0 |
| `MISREPRESENTATION` | 1 | 0 | 0 | 22 | 2 | 0 |
| `PRIVACY_RISK` | 2 | 0 | 0 | 0 | 16 | 0 |
| `ABUSIVE_LANGUAGE` | 0 | 0 | 1 | 0 | 0 | 21 |

## 3. Epoch-by-Epoch Validation History

| Epoch | Train Loss | Val Loss | Val Accuracy | Val Macro F1 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.7880 | 1.6962 | 0.2710 | 0.1347 |
| 2 | 1.3645 | 0.9869 | 0.6645 | 0.6278 |
| 3 | 0.5570 | 0.5664 | 0.8129 | 0.8206 |
| 4 | 0.2065 | 0.3053 | 0.8968 | 0.9026 |
| 5 | 0.0775 | 0.2607 | 0.8839 | 0.8904 |
| 6 | 0.0410 | 0.2616 | 0.8968 | 0.9014 |
