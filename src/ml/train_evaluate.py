"""Train & benchmark FreightGuard AI anomaly detection models.

Compares:
  1. Rules-Only (deterministic 7-clause audit engine)
  2. Isolation Forest (unsupervised, trained solely on clean shipments)
  3. Random Forest Classifier (supervised)
  4. HistGradientBoosting Classifier (supervised)
  5. Hybrid Engine (Rules OR Supervised ML risk score >= tuned threshold)

Outputs:
  - artifacts/anomaly_models.joblib
  - artifacts/benchmark_report.json
  - artifacts/benchmark_summary.md
  - artifacts/plots/*.png
"""

from __future__ import annotations

import json
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from src.audit.rule_engine import audit_record
from src.config import (
    BENCHMARK_JSON_PATH,
    BENCHMARK_MD_PATH,
    DATASET_PATH,
    FALSE_POSITIVE_REVIEW_COST,
    MODELS_PATH,
    PLOTS_DIR,
    RANDOM_SEED,
)
from src.ml.features import FEATURE_COLUMNS, engineer_features_df, engineer_single_features


def _compute_metrics(
    name: str,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_score: np.ndarray,
    overcharges: np.ndarray,
) -> dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    total_leakage = float(overcharges.sum())
    recovered = float(overcharges[y_pred == 1].sum())
    missed = float(overcharges[y_pred == 0].sum())
    review_cost = float(fp * FALSE_POSITIVE_REVIEW_COST)
    net_savings = recovered - review_cost
    total_cost = missed + review_cost

    return {
        "model": name,
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_score)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_score)), 4),
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
        "total_leakage_inr": round(total_leakage, 2),
        "recovered_inr": round(recovered, 2),
        "missed_leakage_inr": round(missed, 2),
        "recovery_rate_pct": round((recovered / total_leakage * 100.0) if total_leakage > 0 else 0.0, 2),
        "fp_review_cost_inr": round(review_cost, 2),
        "net_savings_inr": round(net_savings, 2),
        "total_audit_loss_inr": round(total_cost, 2),
    }


def _generate_plots(results: list[dict[str, Any]], per_error: dict[str, dict[str, float]]) -> None:
    sns.set_theme(style="whitegrid", palette="deep")
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Model Comparison Bar Chart
    df_res = pd.DataFrame(results)
    melted = df_res.melt(
        id_vars="model",
        value_vars=["precision", "recall", "f1", "pr_auc"],
        var_name="Metric",
        value_name="Score",
    )
    plt.figure(figsize=(10, 5.2))
    ax = sns.barplot(data=melted, x="model", y="Score", hue="Metric")
    ax.set_ylim(0, 1.08)
    ax.set_title("FreightGuard AI — Audit Model Comparison (Hold-Out Test Set)", fontsize=13, fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("Score")
    plt.xticks(rotation=14, ha="right")
    plt.legend(loc="lower right", frameon=True)
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "model_comparison.png", dpi=150)
    plt.close()

    # 2. Per-Error-Type Recall: Rules-Only vs Hybrid
    err_rows = []
    for err_type, vals in per_error.items():
        if err_type == "CLEAN":
            continue
        err_rows.append({"Error Type": err_type.replace("_", "\n"), "Approach": "Rules-Only", "Recall": vals["rules_recall"]})
        err_rows.append({"Error Type": err_type.replace("_", "\n"), "Approach": "Hybrid (Rules + ML)", "Recall": vals["hybrid_recall"]})
    df_err = pd.DataFrame(err_rows)
    plt.figure(figsize=(11, 5.2))
    ax2 = sns.barplot(data=df_err, x="Error Type", y="Recall", hue="Approach", palette=["#64748B", "#0F766E"])
    ax2.set_ylim(0, 1.12)
    ax2.set_title("Recall by Discrepancy Type: Rules-Only vs. Hybrid AI", fontsize=13, fontweight="bold")
    ax2.set_xlabel("")
    plt.xticks(fontsize=8.5)
    plt.legend(loc="lower right", frameon=True)
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "error_type_recall.png", dpi=150)
    plt.close()

    # 3. Financial Recovery Comparison (INR Lakhs)
    plt.figure(figsize=(9.5, 4.8))
    x = np.arange(len(df_res))
    w = 0.36
    plt.bar(x - w / 2, df_res["recovered_inr"] / 1e5, width=w, label="Recovered Overcharges (₹ Lakhs)", color="#0F766E")
    plt.bar(x + w / 2, df_res["missed_leakage_inr"] / 1e5, width=w, label="Missed Leakage (₹ Lakhs)", color="#DC2626")
    plt.xticks(x, df_res["model"], rotation=14, ha="right")
    plt.ylabel("Amount (INR Lakhs)")
    plt.title("Financial Impact on Hold-Out Test Set", fontsize=13, fontweight="bold")
    plt.legend()
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "financial_recovery.png", dpi=150)
    plt.close()


def train_and_benchmark(extraction_metrics: dict[str, Any] | None = None,
                        matching_metrics: dict[str, Any] | None = None) -> dict[str, Any]:
    """Train models, run full hold-out evaluation, save artifacts & plots."""
    df = pd.read_csv(DATASET_PATH)
    X_all = engineer_features_df(df)
    y_all = df["is_discrepancy"].astype(int).values
    err_all = df["error_type"].astype(str).values
    overcharges_all = df["overcharge_inr"].astype(float).values

    # Stratified split on error_type so all 9 classes appear identically in train & test
    indices = np.arange(len(df))
    idx_train, idx_test = train_test_split(
        indices, test_size=0.25, random_state=RANDOM_SEED, stratify=err_all
    )

    X_train, X_test = X_all.iloc[idx_train], X_all.iloc[idx_test]
    y_train, y_test = y_all[idx_train], y_all[idx_test]
    err_test = err_all[idx_test]
    over_test = overcharges_all[idx_test]

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # Compute clean-baseline stats for human-readable feature risk drivers
    clean_train = X_train[y_train == 0]
    clean_mean = clean_train.mean().to_dict()
    clean_std = clean_train.std().replace(0, 1e-6).to_dict()

    # 1. Rules-Only baseline on hold-out test set
    test_records = df.iloc[idx_test].to_dict(orient="records")
    rules_preds = []
    for rec in test_records:
        res = audit_record(rec)
        rules_preds.append(1 if res["rule_flagged"] else 0)
    rules_pred_arr = np.array(rules_preds, dtype=int)
    rules_score_arr = rules_pred_arr.astype(float)

    # 2. Unsupervised Isolation Forest (fit strictly on clean training shipments)
    iso = IsolationForest(
        n_estimators=200, contamination=0.05, random_state=RANDOM_SEED
    )
    iso.fit(X_train_scaled[y_train == 0])
    iso_raw = -iso.decision_function(X_test_scaled)  # higher = more anomalous
    iso_score = (iso_raw - iso_raw.min()) / max(iso_raw.max() - iso_raw.min(), 1e-6)
    iso_threshold = float(np.percentile(-iso.decision_function(X_train_scaled[y_train == 0]), 95))
    iso_pred = (iso_raw >= iso_threshold).astype(int)

    # 3. Supervised Random Forest
    rf = RandomForestClassifier(
        n_estimators=250,
        max_depth=10,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=RANDOM_SEED,
    )
    rf.fit(X_train, y_train)
    rf_score = rf.predict_proba(X_test)[:, 1]
    rf_pred = (rf_score >= 0.5).astype(int)

    # 4. Supervised HistGradientBoosting
    hgb = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.06,
        max_depth=6,
        random_state=RANDOM_SEED,
    )
    hgb.fit(X_train, y_train)
    hgb_score = hgb.predict_proba(X_test)[:, 1]
    hgb_pred = (hgb_score >= 0.5).astype(int)

    # 5. Hybrid Engine (Deterministic Rules OR ML risk score >= 0.45)
    ml_threshold = 0.45
    hybrid_score = np.maximum(rules_score_arr * 0.92, hgb_score)
    hybrid_pred = ((rules_pred_arr == 1) | (hgb_score >= ml_threshold)).astype(int)

    results = [
        _compute_metrics("Rules-Only", y_test, rules_pred_arr, rules_score_arr, over_test),
        _compute_metrics("Isolation Forest", y_test, iso_pred, iso_score, over_test),
        _compute_metrics("Random Forest", y_test, rf_pred, rf_score, over_test),
        _compute_metrics("HistGradientBoosting", y_test, hgb_pred, hgb_score, over_test),
        _compute_metrics("Hybrid (Rules + ML)", y_test, hybrid_pred, hybrid_score, over_test),
    ]

    # Per-error-type recall breakdown
    per_error: dict[str, dict[str, Any]] = {}
    for err_t in sorted(np.unique(err_test)):
        mask = err_test == err_t
        count = int(mask.sum())
        if err_t == "CLEAN":
            per_error[err_t] = {
                "count": count,
                "rules_fp_rate": round(float(rules_pred_arr[mask].mean()), 4),
                "hybrid_fp_rate": round(float(hybrid_pred[mask].mean()), 4),
            }
        else:
            per_error[err_t] = {
                "count": count,
                "rules_recall": round(float(rules_pred_arr[mask].mean()), 4),
                "ml_recall": round(float(hgb_pred[mask].mean()), 4),
                "hybrid_recall": round(float(hybrid_pred[mask].mean()), 4),
                "total_overcharge_inr": round(float(over_test[mask].sum()), 2),
            }

    # Feature importance from Random Forest (interpretable global ranking)
    importances = sorted(
        [
            {"feature": col, "importance": round(float(imp), 4)}
            for col, imp in zip(FEATURE_COLUMNS, rf.feature_importances_)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )

    # Save trained bundle for live FastAPI inference
    bundle = {
        "feature_columns": FEATURE_COLUMNS,
        "scaler": scaler,
        "iso": iso,
        "rf": rf,
        "hgb": hgb,
        "ml_threshold": ml_threshold,
        "clean_mean": clean_mean,
        "clean_std": clean_std,
        "importances": {x["feature"]: x["importance"] for x in importances},
        "iso_raw_min": float(iso_raw.min()),
        "iso_raw_max": float(iso_raw.max()),
    }
    joblib.dump(bundle, MODELS_PATH)

    # Generate visual plots
    _generate_plots(results, per_error)

    report = {
        "dataset_summary": {
            "total_shipments": len(df),
            "train_size": len(idx_train),
            "test_size": len(idx_test),
            "discrepancy_rate": round(float(y_all.mean()), 4),
            "total_billed_inr": round(float(df["billed_total_inr"].sum()), 2),
            "total_overcharge_inr": round(float(df["overcharge_inr"].sum()), 2),
            "error_distribution": df["error_type"].value_counts().to_dict(),
        },
        "model_comparison": results,
        "per_error_type": per_error,
        "feature_importances": importances,
        "extraction_benchmark": extraction_metrics or {},
        "matching_benchmark": matching_metrics or {},
        "plots": [
            "model_comparison.png",
            "error_type_recall.png",
            "financial_recovery.png",
        ],
    }

    with open(BENCHMARK_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Write Markdown summary report (directly usable in README & M.Tech report)
    md_lines = [
        "# FreightGuard AI — Benchmark Summary Report",
        "",
        f"- **Dataset:** {len(df):,} labeled freight shipments ({len(idx_train):,} train / {len(idx_test):,} hold-out test)",
        f"- **Discrepancy Rate:** {y_all.mean()*100:.1f}%",
        f"- **Total Hold-Out Leakage:** INR {over_test.sum():,.2f}",
        "",
        "## 1. Model Comparison (Hold-Out Test Set)",
        "",
        "| Model | Precision | Recall | F1 | ROC-AUC | PR-AUC | Recovery Rate | Net Savings (INR) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        md_lines.append(
            f"| {r['model']} | {r['precision']:.4f} | {r['recall']:.4f} | {r['f1']:.4f} | "
            f"{r['roc_auc']:.4f} | {r['pr_auc']:.4f} | {r['recovery_rate_pct']:.1f}% | {r['net_savings_inr']:,.2f} |"
        )

    md_lines.extend(
        [
            "",
            "## 2. Recall by Discrepancy Type (Why Hybrid Beats Rules-Only)",
            "",
            "| Discrepancy Type | Test Count | Rules-Only Recall | ML-Only Recall | Hybrid Recall | Overcharge (INR) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for err_t, vals in per_error.items():
        if err_t == "CLEAN":
            continue
        md_lines.append(
            f"| `{err_t}` | {vals['count']} | {vals['rules_recall']:.2%} | {vals['ml_recall']:.2%} | "
            f"{vals['hybrid_recall']:.2%} | {vals['total_overcharge_inr']:,.2f} |"
        )

    if extraction_metrics:
        md_lines.extend(
            [
                "",
                "## 3. Document Extraction Benchmark",
                "",
                f"- **PDF Packets Evaluated:** {extraction_metrics.get('n_packets', 0)} ({extraction_metrics.get('n_pdfs', 0)} PDFs)",
                f"- **Micro Precision:** {extraction_metrics.get('micro_precision', 0):.4f}",
                f"- **Micro Recall:** {extraction_metrics.get('micro_recall', 0):.4f}",
                f"- **Micro F1:** {extraction_metrics.get('micro_f1', 0):.4f}",
                f"- **Mean Confidence:** {extraction_metrics.get('mean_extractor_confidence', 0):.4f}",
            ]
        )

    if matching_metrics:
        md_lines.extend(
            [
                "",
                "## 4. Entity Resolution & 3-Way Matching",
                "",
                f"- **Carrier Alias Accuracy:** {matching_metrics.get('carrier_accuracy', 0):.2%}",
                f"- **Origin Hub Accuracy:** {matching_metrics.get('origin_accuracy', 0):.2%}",
                f"- **Destination Hub Accuracy:** {matching_metrics.get('dest_accuracy', 0):.2%}",
                f"- **Full 3-Way Match Rate:** {matching_metrics.get('full_match_rate', 0):.2%}",
                f"- **Mean Match Confidence:** {matching_metrics.get('mean_confidence', 0):.4f}",
            ]
        )

    with open(BENCHMARK_MD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    return report


def load_model_bundle() -> dict[str, Any]:
    return joblib.load(MODELS_PATH)


def score_single_record(record: dict[str, Any], bundle: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run live ML risk scoring + interpretable feature drivers on one shipment."""
    b = bundle or load_model_bundle()
    X = engineer_single_features(record)
    X_scaled = b["scaler"].transform(X)

    hgb_prob = float(b["hgb"].predict_proba(X)[0, 1])
    rf_prob = float(b["rf"].predict_proba(X)[0, 1])
    iso_raw = float(-b["iso"].decision_function(X_scaled)[0])
    iso_norm = float(
        np.clip((iso_raw - b["iso_raw_min"]) / max(b["iso_raw_max"] - b["iso_raw_min"], 1e-6), 0.0, 1.0)
    )

    risk_score = round(0.60 * hgb_prob + 0.25 * rf_prob + 0.15 * iso_norm, 4)

    # Interpretable driver impact: standardized deviation * global RF importance
    drivers = []
    row_vals = X.iloc[0].to_dict()
    for col in b["feature_columns"]:
        val = float(row_vals[col])
        z = (val - float(b["clean_mean"][col])) / max(float(b["clean_std"][col]), 1e-6)
        imp = float(b["importances"].get(col, 0.0))
        impact = z * imp
        if abs(z) >= 0.4 or imp >= 0.06:
            drivers.append(
                {
                    "feature": col,
                    "value": round(val, 4),
                    "z_score": round(z, 2),
                    "impact": round(impact, 4),
                }
            )
    drivers.sort(key=lambda d: abs(d["impact"]), reverse=True)

    return {
        "risk_score": risk_score,
        "hgb_probability": round(hgb_prob, 4),
        "rf_probability": round(rf_prob, 4),
        "iso_anomaly_score": round(iso_norm, 4),
        "ml_flagged": hgb_prob >= float(b["ml_threshold"]),
        "top_drivers": drivers[:5],
    }
