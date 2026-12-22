"""Domain feature engineering for freight billing anomaly detection."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

ALLOWED_ACCESSORIALS = {"NONE", "", "TAILGATE", "REEFER_PLUG", "ESCORT", "LOADING_ASSIST"}

FEATURE_COLUMNS = [
    "base_rate_diff_pct",
    "fsc_diff_pp",
    "weight_diff_pct",
    "excess_det_hrs",
    "det_over_base_ratio",
    "qty_shortage_ratio",
    "uncontracted_acc_flag",
    "accessorial_to_base_ratio",
    "stacked_variance_index",
    "total_vs_core_expected_ratio",
    "rate_per_km_inr",
    "is_duplicate_ref",
]


def engineer_features_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute leak-free numerical audit features from shipment dataframe."""
    out = pd.DataFrame(index=df.index)

    contract_base = df["contract_base_inr"].astype(float).clip(lower=1.0)
    billed_base = df["billed_base_inr"].astype(float)
    contract_fsc = df["contract_fsc_pct"].astype(float)
    billed_fsc = df["billed_fsc_pct"].astype(float)
    bol_wt = df["bol_weight_kg"].astype(float).clip(lower=1.0)
    billed_wt = df["billed_weight_kg"].astype(float)
    bol_qty = df["bol_qty"].astype(float).clip(lower=1.0)
    pod_qty = df["pod_qty"].astype(float)
    free_hrs = df["free_detention_hrs"].astype(float)
    actual_wait = df["actual_wait_hrs"].astype(float)
    billed_det_hrs = df["billed_det_hrs"].astype(float)
    det_rate = df["detention_rate_per_hr"].astype(float)
    billed_det_inr = df["billed_det_inr"].astype(float)
    acc_code = df["accessorial_code"].fillna("NONE").astype(str)
    acc_inr = df["billed_accessorial_inr"].astype(float)
    billed_total = df["billed_total_inr"].astype(float)
    distance = df["distance_km"].astype(float).clip(lower=1.0)

    expected_det_hrs = np.maximum(0.0, actual_wait - free_hrs)
    base_diff = (billed_base - contract_base) / contract_base
    fsc_diff = (billed_fsc - contract_fsc) * 100.0  # percentage points
    wt_diff = (billed_wt - bol_wt) / bol_wt
    excess_det = billed_det_hrs - expected_det_hrs
    qty_short = np.maximum(0.0, (bol_qty - pod_qty) / bol_qty)
    uncontracted = (~acc_code.isin(ALLOWED_ACCESSORIALS) & (acc_inr > 0)).astype(float)

    # Core expected total computed strictly from contract + BoL + POD (no label leakage)
    core_expected = (
        contract_base
        + (contract_base * contract_fsc)
        + (expected_det_hrs * det_rate)
        + np.where(uncontracted > 0, 0.0, acc_inr)
    ).clip(lower=1.0)

    out["base_rate_diff_pct"] = base_diff
    out["fsc_diff_pp"] = fsc_diff
    out["weight_diff_pct"] = wt_diff
    out["excess_det_hrs"] = excess_det
    out["det_over_base_ratio"] = billed_det_inr / contract_base
    out["qty_shortage_ratio"] = qty_short
    out["uncontracted_acc_flag"] = uncontracted
    out["accessorial_to_base_ratio"] = acc_inr / contract_base
    # Combined normalized drift: catches stacked sub-threshold "margin creep"
    out["stacked_variance_index"] = (
        np.maximum(0.0, base_diff) / 0.01
        + np.maximum(0.0, fsc_diff) / 1.2
        + np.maximum(0.0, wt_diff) / 0.03
        + np.maximum(0.0, excess_det) / 1.5
    )
    out["total_vs_core_expected_ratio"] = (billed_total - core_expected) / core_expected
    out["rate_per_km_inr"] = billed_base / distance
    out["is_duplicate_ref"] = df["is_duplicate_ref"].fillna(0).astype(float)

    return out[FEATURE_COLUMNS].replace([np.inf, -np.inf], 0.0).fillna(0.0)


def engineer_single_features(record: dict[str, Any]) -> pd.DataFrame:
    """Compute ML features for a single reconciled shipment record."""
    row = dict(record)
    row.setdefault("is_duplicate_ref", 0)
    row.setdefault("distance_km", 1000.0)
    row.setdefault("billed_fsc_inr", float(row.get("billed_base_inr", 0.0)) * float(row.get("billed_fsc_pct", 0.0)))
    return engineer_features_df(pd.DataFrame([row]))
