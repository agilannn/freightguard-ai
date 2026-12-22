"""Deterministic Contract & 3-Way Freight Audit Rule Engine.

Checks 7 contractual clauses against reconciled Invoice + BoL + POD + Rate Card data:
  1. CLAUSE_4_1: Base freight rate variance (>1.0%)
  2. CLAUSE_4_2: Fuel Surcharge (FSC) index drift (>1.2 pp)
  3. CLAUSE_5_1: Weight inflation vs. verified BoL weight (>3.0%)
  4. CLAUSE_6_2: Duplicate or re-numbered invoice submission
  5. CLAUSE_7_1: Phantom or excessive detention vs. POD timestamps
  6. CLAUSE_8_3: Delivered quantity shortage / damage on POD
  7. CLAUSE_9_1: Uncontracted accessorial charge
"""

from __future__ import annotations

from typing import Any

from src.config import FSC_TOLERANCE_ABS, RATE_TOLERANCE_PCT, WEIGHT_TOLERANCE_PCT


def audit_record(
    rec: dict[str, Any],
    allowed_accessorials: dict[str, float] | None = None,
    clauses: dict[str, str] | None = None,
    seen_bols: set[str] | None = None,
) -> dict[str, Any]:
    """Run all deterministic audit rules on a single shipment record."""
    allowed = allowed_accessorials or {
        "TAILGATE": 1800.0,
        "REEFER_PLUG": 3200.0,
        "ESCORT": 4500.0,
        "LOADING_ASSIST": 1500.0,
    }
    clause_text = clauses or {}
    findings: list[dict[str, Any]] = []

    contract_base = float(rec.get("contract_base_inr", 0.0))
    billed_base = float(rec.get("billed_base_inr", 0.0))
    contract_fsc = float(rec.get("contract_fsc_pct", 0.0))
    billed_fsc = float(rec.get("billed_fsc_pct", 0.0))
    bol_wt = float(rec.get("bol_weight_kg", 0.0))
    billed_wt = float(rec.get("billed_weight_kg", 0.0))
    bol_qty = int(rec.get("bol_qty", 0))
    pod_qty = int(rec.get("pod_qty", 0))
    free_hrs = float(rec.get("free_detention_hrs", 4.0))
    actual_wait = float(rec.get("actual_wait_hrs", 0.0))
    billed_det_hrs = float(rec.get("billed_det_hrs", 0.0))
    det_rate = float(rec.get("detention_rate_per_hr", 850.0))
    acc_code = str(rec.get("accessorial_code", "NONE"))
    acc_inr = float(rec.get("billed_accessorial_inr", 0.0))
    billed_total = float(rec.get("billed_total_inr", 0.0))

    # Rule 1: Duplicate invoice check (exact/disguised duplicate via BoL or flag)
    is_dup = bool(int(rec.get("is_duplicate_ref", 0)))
    if not is_dup and seen_bols is not None and rec.get("bol_number") in seen_bols:
        is_dup = True
    if is_dup:
        findings.append(
            {
                "rule_id": "RULE_DUPLICATE",
                "clause": "CLAUSE_6_2",
                "clause_text": clause_text.get("CLAUSE_6_2", "Duplicate invoice submissions are prohibited."),
                "category": "DUPLICATE_INVOICE",
                "severity": "CRITICAL",
                "expected_inr": 0.0,
                "billed_inr": round(billed_total, 2),
                "disputed_inr": round(billed_total, 2),
                "detail": f"Invoice {rec.get('invoice_id')} shares BoL {rec.get('bol_number')} with an already billed shipment.",
            }
        )

    # Rule 2: Base rate check (if not duplicate)
    if contract_base > 0 and not is_dup:
        base_diff_pct = (billed_base - contract_base) / contract_base
        if base_diff_pct > RATE_TOLERANCE_PCT:
            diff_inr = round(billed_base - contract_base, 2)
            # Only classify separately if weight isn't the primary inflation driver
            wt_diff_pct = (billed_wt - bol_wt) / bol_wt if bol_wt > 0 else 0.0
            cat = "WEIGHT_INFLATION" if wt_diff_pct > WEIGHT_TOLERANCE_PCT else "RATE_OVERCHARGE"
            findings.append(
                {
                    "rule_id": "RULE_BASE_RATE" if cat == "RATE_OVERCHARGE" else "RULE_WEIGHT",
                    "clause": "CLAUSE_4_1" if cat == "RATE_OVERCHARGE" else "CLAUSE_5_1",
                    "clause_text": clause_text.get(
                        "CLAUSE_4_1" if cat == "RATE_OVERCHARGE" else "CLAUSE_5_1",
                        "Charges must match contracted rate card and verified BoL weight.",
                    ),
                    "category": cat,
                    "severity": "HIGH" if diff_inr > 5000 else "MEDIUM",
                    "expected_inr": round(contract_base, 2),
                    "billed_inr": round(billed_base, 2),
                    "disputed_inr": diff_inr,
                    "detail": (
                        f"Base freight INR {billed_base:,.2f} exceeds contracted INR {contract_base:,.2f} "
                        f"(+{base_diff_pct*100:.2f}%, weight variance +{wt_diff_pct*100:.2f}%)."
                    ),
                }
            )

    # Rule 3: Fuel surcharge index drift
    if not is_dup and (billed_fsc - contract_fsc) > FSC_TOLERANCE_ABS:
        expected_fsc_inr = round(contract_base * contract_fsc, 2)
        billed_fsc_inr = float(rec.get("billed_fsc_inr", billed_base * billed_fsc))
        diff_inr = round(max(0.0, billed_fsc_inr - expected_fsc_inr), 2)
        findings.append(
            {
                "rule_id": "RULE_FSC_DRIFT",
                "clause": "CLAUSE_4_2",
                "clause_text": clause_text.get("CLAUSE_4_2", "FSC must match monthly contracted index."),
                "category": "FSC_DRIFT",
                "severity": "HIGH" if diff_inr > 3000 else "MEDIUM",
                "expected_inr": expected_fsc_inr,
                "billed_inr": round(billed_fsc_inr, 2),
                "disputed_inr": diff_inr,
                "detail": (
                    f"Billed FSC {billed_fsc*100:.2f}% exceeds contracted index {contract_fsc*100:.2f}% "
                    f"(+{(billed_fsc - contract_fsc)*100:.2f} pp)."
                ),
            }
        )

    # Rule 4: Weight variance standalone (if base rate wasn't flagged above)
    if bol_wt > 0 and not is_dup:
        wt_diff_pct = (billed_wt - bol_wt) / bol_wt
        if wt_diff_pct > WEIGHT_TOLERANCE_PCT and not any(f["category"] == "WEIGHT_INFLATION" for f in findings):
            findings.append(
                {
                    "rule_id": "RULE_WEIGHT_ONLY",
                    "clause": "CLAUSE_5_1",
                    "clause_text": clause_text.get("CLAUSE_5_1", "Chargeable weight must match verified BoL weight."),
                    "category": "WEIGHT_INFLATION",
                    "severity": "MEDIUM",
                    "expected_inr": round(contract_base, 2),
                    "billed_inr": round(billed_base, 2),
                    "disputed_inr": round(max(0.0, billed_base - contract_base), 2),
                    "detail": f"Billed weight {billed_wt:,.1f} kg exceeds BoL weight {bol_wt:,.1f} kg (+{wt_diff_pct*100:.2f}%).",
                }
            )

    # Rule 5: Phantom / excessive detention vs. POD timestamps
    if not is_dup:
        expected_det_hrs = max(0.0, actual_wait - free_hrs)
        if (billed_det_hrs - expected_det_hrs) > 1.5:
            expected_det_inr = round(expected_det_hrs * det_rate, 2)
            billed_det_inr = round(billed_det_hrs * det_rate, 2)
            diff_inr = round(max(0.0, billed_det_inr - expected_det_inr), 2)
            findings.append(
                {
                    "rule_id": "RULE_DETENTION",
                    "clause": "CLAUSE_7_1",
                    "clause_text": clause_text.get("CLAUSE_7_1", "Detention requires verified POD gate-in/gate-out timestamps."),
                    "category": "PHANTOM_DETENTION",
                    "severity": "HIGH" if diff_inr > 3000 else "MEDIUM",
                    "expected_inr": expected_det_inr,
                    "billed_inr": billed_det_inr,
                    "disputed_inr": diff_inr,
                    "detail": (
                        f"Billed {billed_det_hrs:.2f} detention hrs vs. {expected_det_hrs:.2f} hrs justified by POD "
                        f"({actual_wait:.2f} total wait - {free_hrs:.1f} free hrs)."
                    ),
                }
            )

    # Rule 6: POD quantity shortage / damage
    if bol_qty > 0 and pod_qty < bol_qty and not is_dup:
        ratio = pod_qty / bol_qty
        expected_after_claim = round(billed_total * ratio, 2)
        diff_inr = round(billed_total - expected_after_claim, 2)
        findings.append(
            {
                "rule_id": "RULE_QTY_SHORTAGE",
                "clause": "CLAUSE_8_3",
                "clause_text": clause_text.get("CLAUSE_8_3", "Shortages noted on POD entitle shipper to proportional claim credit."),
                "category": "QTY_MISMATCH",
                "severity": "HIGH",
                "expected_inr": expected_after_claim,
                "billed_inr": round(billed_total, 2),
                "disputed_inr": diff_inr,
                "detail": f"POD shows {pod_qty}/{bol_qty} cartons received ({rec.get('pod_note', 'Shortage noted')}).",
            }
        )

    # Rule 7: Uncontracted accessorial charge
    if acc_code not in ("NONE", "", None) and acc_inr > 0 and not is_dup:
        if acc_code not in allowed:
            findings.append(
                {
                    "rule_id": "RULE_ACCESSORIAL",
                    "clause": "CLAUSE_9_1",
                    "clause_text": clause_text.get("CLAUSE_9_1", "Only Schedule B accessorial codes are reimbursable."),
                    "category": "UNCONTRACTED_ACCESSORIAL",
                    "severity": "MEDIUM",
                    "expected_inr": 0.0,
                    "billed_inr": round(acc_inr, 2),
                    "disputed_inr": round(acc_inr, 2),
                    "detail": f"Uncontracted accessorial code '{acc_code}' billed at INR {acc_inr:,.2f}.",
                }
            )

    total_disputed = round(sum(f["disputed_inr"] for f in findings), 2)
    return {
        "rule_flagged": len(findings) > 0,
        "findings": findings,
        "finding_count": len(findings),
        "primary_category": findings[0]["category"] if findings else "CLEAN",
        "total_disputed_inr": total_disputed,
    }
