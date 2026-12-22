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
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CITY_NAMES = {
    "INNSA": "Mumbai (Nhava Sheva)",
    "INMAA": "Chennai",
    "INDEL": "Delhi",
    "INBLR": "Bengaluru",
    "INCCU": "Kolkata",
    "INHYD": "Hyderabad",
    "INPNQ": "Pune",
    "INAMD": "Ahmedabad",
}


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
        subject = f"Audit Hold (Closer Review Needed) — Invoice {inv_id} | Risk Level: {ml_prob:.0%}"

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
        lines.append("ADDITIONAL RISK CHECK SUMMARY")
        lines.append("-" * 58)
        lines.append(f"Overall Risk Level: {ml_prob:.1%} (Needs Review: {'Yes' if ml_flagged else 'No'})")
        drivers = ml_result.get("top_drivers", [])
        if drivers:
            lines.append("Main Signals Checked:")
            for d in drivers:
                lines.append(f"  - {d['feature'].replace('_', ' ')}: {d['value']}")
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
            "Prepared automatically by FreightGuard (based on attached PDFs and agreed contract).",
        ]
    )

    return {
        "status": status,
        "subject": subject,
        "disputed_inr": round(disputed, 2),
        "cited_clauses": cited_clauses,
        "memo_text": "\n".join(lines),
    }


def _safe_xml(text: str) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_dispute_pdf_bytes(
    record: dict[str, Any],
    dispute_memo: dict[str, Any],
    findings: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render a clean, professional Dispute Letter / Approval Note PDF into memory."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    is_approved = dispute_memo.get("status") == "APPROVED"
    accent = "#0F766E" if is_approved else "#0F2942"

    title_style = ParagraphStyle(
        "DisputeTitle",
        parent=styles["Heading1"],
        fontSize=17,
        textColor=colors.HexColor(accent),
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "DisputeSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "SecHeading",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor(accent),
        spaceBefore=10,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=9.2,
        textColor=colors.HexColor("#1E293B"),
        leading=13.5,
    )
    mono_style = ParagraphStyle(
        "Mono",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=7.8,
        textColor=colors.HexColor("#1E293B"),
        leading=11,
    )

    origin = CITY_NAMES.get(str(record.get("origin", "")), str(record.get("origin", "Unknown")))
    dest = CITY_NAMES.get(str(record.get("destination", "")), str(record.get("destination", "Unknown")))
    inv_id = str(record.get("invoice_id", "UNKNOWN"))
    billed = float(record.get("billed_total_inr", 0.0))
    disputed = float(dispute_memo.get("disputed_inr", 0.0))
    heading_text = "Payment Approval Note" if is_approved else "Freight Billing Dispute Letter"

    story: list[Any] = [
        Paragraph(_safe_xml(f"FreightGuard — {heading_text}"), title_style),
        Paragraph(_safe_xml(dispute_memo.get("subject", f"Invoice {inv_id}")), sub_style),
    ]

    summary_rows = [
        [f"Invoice: {inv_id}", f"Status: {dispute_memo.get('status', 'OPEN')}"],
        [f"Carrier: {record.get('carrier_name', 'N/A')}", f"Contract: {record.get('contract_id', 'N/A')}"],
        [f"From: {origin}", f"To: {dest}"],
        [f"BoL Ref: {record.get('bol_number', 'N/A')}", f"POD Ref: {record.get('pod_number', 'N/A')}"],
        [f"Total Billed: INR {billed:,.2f}", f"Suggested Deduction: INR {disputed:,.2f}"],
    ]
    summary_tbl = Table(summary_rows, colWidths=[89 * mm, 89 * mm])
    summary_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ]
        )
    )
    story.append(summary_tbl)

    if findings:
        story.append(Paragraph("Billing Problems Found", heading_style))
        tbl_rows = [["Issue", "Should Be (INR)", "Billed (INR)", "Ask Back (INR)"]]
        for f in findings:
            tbl_rows.append(
                [
                    str(f.get("category", "")).replace("_", " ").title(),
                    f"{float(f.get('expected_inr', 0.0)):,.2f}",
                    f"{float(f.get('billed_inr', 0.0)):,.2f}",
                    f"{float(f.get('disputed_inr', 0.0)):,.2f}",
                ]
            )
        ftbl = Table(tbl_rows, colWidths=[72 * mm, 35 * mm, 35 * mm, 36 * mm])
        ftbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(accent)),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.6),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(ftbl)

    story.append(Paragraph("Full Letter Details", heading_style))
    memo_lines = _safe_xml(dispute_memo.get("memo_text", "")).replace("\n", "<br/>")
    story.append(Paragraph(memo_lines, mono_style))
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            _safe_xml(f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')} by FreightGuard."),
            body_style,
        )
    )

    doc.build(story)
    return buf.getvalue()
