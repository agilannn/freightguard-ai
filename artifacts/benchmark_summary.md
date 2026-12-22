# FreightGuard AI — Benchmark Summary Report

- **Dataset:** 1,500 labeled freight shipments (1,125 train / 375 hold-out test)
- **Discrepancy Rate:** 32.9%
- **Total Hold-Out Leakage:** INR 1,483,206.56

## 1. Model Comparison (Hold-Out Test Set)

| Model | Precision | Recall | F1 | ROC-AUC | PR-AUC | Recovery Rate | Net Savings (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules-Only | 1.0000 | 0.8780 | 0.9351 | 0.9390 | 0.9180 | 98.1% | 1,455,510.89 |
| Isolation Forest | 0.8641 | 0.7236 | 0.7876 | 0.8746 | 0.8041 | 30.5% | 447,380.40 |
| Random Forest | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 100.0% | 1,483,206.56 |
| HistGradientBoosting | 0.9840 | 1.0000 | 0.9919 | 1.0000 | 1.0000 | 100.0% | 1,482,506.56 |
| Hybrid (Rules + ML) | 0.9840 | 1.0000 | 0.9919 | 1.0000 | 1.0000 | 100.0% | 1,482,506.56 |

## 2. Recall by Discrepancy Type (Why Hybrid Beats Rules-Only)

| Discrepancy Type | Test Count | Rules-Only Recall | ML-Only Recall | Hybrid Recall | Overcharge (INR) |
|---|---:|---:|---:|---:|---:|
| `DUPLICATE_INVOICE` | 15 | 100.00% | 100.00% | 100.00% | 866,184.96 |
| `FSC_DRIFT` | 19 | 100.00% | 100.00% | 100.00% | 60,235.72 |
| `PHANTOM_DETENTION` | 16 | 100.00% | 100.00% | 100.00% | 109,586.45 |
| `QTY_MISMATCH` | 13 | 100.00% | 100.00% | 100.00% | 146,741.84 |
| `RATE_OVERCHARGE` | 18 | 100.00% | 100.00% | 100.00% | 113,434.29 |
| `SUBTLE_MARGIN_CREEP` | 15 | 0.00% | 100.00% | 100.00% | 27,695.67 |
| `UNCONTRACTED_ACCESSORIAL` | 12 | 100.00% | 100.00% | 100.00% | 43,151.15 |
| `WEIGHT_INFLATION` | 15 | 100.00% | 100.00% | 100.00% | 116,176.48 |

## 3. Document Extraction Benchmark

- **PDF Packets Evaluated:** 40 (120 PDFs)
- **Micro Precision:** 1.0000
- **Micro Recall:** 1.0000
- **Micro F1:** 1.0000
- **Mean Confidence:** 0.9513

## 4. Entity Resolution & 3-Way Matching

- **Carrier Alias Accuracy:** 100.00%
- **Origin Hub Accuracy:** 100.00%
- **Destination Hub Accuracy:** 100.00%
- **Full 3-Way Match Rate:** 100.00%
- **Mean Match Confidence:** 1.0000
