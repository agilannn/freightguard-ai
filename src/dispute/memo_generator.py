"""Evidence-Cited, Contract-Grounded Dispute Memo Generator.

Generates structured, audit-ready dispute letters strictly referencing:
  - Extracted Invoice, BoL, and POD document fields
  - Contract clauses from the matched carrier rate card
  - Deterministic rule findings AND ML anomaly risk explanations

No ungrounded hallucinations: every INR figure and clause is pulled directly
from verified audit artifacts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def generate_dispute_memo(
    record: dict[str, Any],
    rule_result: dict[str, Any],
    ml_result: dict[str, Any] | None = None,
    match_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a structured, evidence-grounded freight billing dispute memo."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    inv_id = record.get("invoice_id", "UNKNOWN")
    bol_no = record.get("bol_number", "UNKNOWN")
    pod_no = record.get("pod_number", "UNKNOWN")
    carrier = record.get("carrier_name", "Carrier")
    contract_id = record.get("contract_id", "N/A")
    billed_total = float(record.get("billed_total_inr", 0.0))
    disputed = float(rule_result.get("total_disputed_inr", 0.0))
    ml_prob = float(ml_result.get("risk_score", 0.0)) if ml_result else 0.0
    ml_flagged = bool(ml_result.get("ml_flagged", False)) if ml_result else False

    findings = rule_result.get("findings", [])
    if not findings and not ml_flagged:
        status = "APPROVED"
        subject = f"Payment Clearance — Invoice {inv_id} (BoL {bol_no})"
        lines = [
            f"DISPUTE / AUDIT CLEARANCE MEMO",
            f"Date: {now}",
            f"Carrier: {carrier} | Contract: {contract_id}",
            f"References: Invoice {inv_id} | BoL {bol_no} | POD {pod_no}",
            "",
            "Status: APPROVED FOR PAYMENT",
            f"Total Verified Amount: INR {billed_total:,.2f}",
            "",
            "Summary: All 3-way reconciliation checks passed within contract tolerances.",
        ]
        return {
            "status": status,
            "subject": subject,
            "disputed_inr": 0.0,
            "cited_clauses": [],
            "memo_text": "\n".join(lines),
        }

    status = "DISPUTE_OPENED" if findings else "MANUAL_REVIEW_ML"
    if findings:
        subject = f"Formal Billing Dispute — Invoice {inv_id} | Claimed Deduction: INR {disputed:,.2f}"
    else:
        subject = f"Audit Hold (ML Anomaly Review) — Invoice {inv_id} | Risk Score: {ml_prob:.0%}"

    cited_clauses = sorted({f["clause"] for f in findings})
    lines = [
        "FREIGHTGUARD AI — FORMAL FREIGHT AUDIT DISPUTE MEMO",
        "=" * 58,
        f"Generated:        {now}",
        f"Status:           {status}",
        f"To (Carrier):     {carrier} (Billing & Receivables)",
        f"Contract Ref:     {contract_id}",
        f"Invoice ID:       {inv_id}",
        f"BoL / POD Refs:   {bol_no}  /  {pod_no}",
        f"Lane & Mode:      {record.get('origin')} -> {record.get('destination')} ({record.get('mode')})",
        f"Total Billed:     INR {billed_total:,.2f}",
        f"Total Disputed:   INR {disputed:,.2f}" if disputed > 0 else "Total Disputed:   Pending manual verification",
        "",
    ]

    if match_info:
        lines.append(
            f"3-Way Match Confidence: {match_info.get('match_confidence', 0.0):.1%} "
            f"(Carrier Alias Resolved: '{match_info['entity_resolution']['carrier']['raw']}' -> {record.get('carrier_id')})"
        )
        lines.append("")

    if findings:
        lines.append("CONTRACTUAL DISCREPANCIES IDENTIFIED")
        lines.append("-" * 58)
        for i, f in enumerate(findings, 1):
            lines.append(f"{i}. [{f['severity']}] {f['category']} (Ref: {f['clause']})")
            lines.append(f"   Finding:   {f['detail']}")
            lines.append(f"   Contract:  \"{f['clause_text']}\"")
            lines.append(
                f"   Amounts:   Billed INR {f['billed_inr']:,.2f} | Expected INR {f['expected_inr']:,.2f} "
                f"| Disputed INR {f['disputed_inr']:,.2f}"
            )
            lines.append("")

    if ml_result and (ml_flagged or ml_prob >= 0.45):
        lines.append("ML ANOMALY RISK ASSESSMENT")
        lines.append("-" * 58)
        lines.append(f"Combined ML Risk Score: {ml_prob:.1%} (Flagged: {ml_flagged})")
        drivers = ml_result.get("top_drivers", [])
        if drivers:
            lines.append("Top Risk Drivers:")
            for d in drivers:
                lines.append(f"  - {d['feature']}: value={d['value']} (impact={d['impact']:+.3f})")
        lines.append("")

    lines.extend(
        [
            "REQUESTED ACTION",
            "-" * 58,
            (
                f"Please issue a revised credit note / corrected invoice reducing charges by INR {disputed:,.2f} "
                "within 7 business days, or provide signed supporting documentation (weighbridge slip / approved FSC addendum / gate logs)."
                if disputed > 0
                else "Please hold payment pending auditor verification of minor stacked rate, fuel, weight, and detention variances."
            ),
            "",
            "Prepared automatically by FreightGuard AI (grounded in verified PDF evidence & contract rate card).",
        ]
    )

    return {
        "status": status,
        "subject": subject,
        "disputed_inr": round(disputed, 2),
        "cited_clauses": cited_clauses,
        "memo_text": "\n".join(lines),
    }
