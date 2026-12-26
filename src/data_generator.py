"""Realistic synthetic freight data & multi-document PDF packet generator.

Produces:
  1. data/rate_cards.json     - Carrier contract rate cards with legal clauses
  2. data/freight_dataset.csv - 1,500 labeled shipments for ML & rule benchmarking
  3. data/packets/<id>/*.pdf  - Realistic BoL, POD, and Invoice PDFs (ReportLab)
  4. data/pdf_manifest.json   - Ground-truth metadata for extraction & matching eval
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.config import (
    CARRIER_PROFILES,
    DATASET_PATH,
    HUB_ALIASES,
    MANIFEST_PATH,
    PACKETS_DIR,
    RANDOM_SEED,
    RATE_CARDS_PATH,
)

LANES = [
    ("INNSA", "INDEL", 1420),
    ("INNSA", "INBLR", 990),
    ("INNSA", "INMAA", 1340),
    ("INMAA", "INHYD", 630),
    ("INMAA", "INBLR", 350),
    ("INDEL", "INCCU", 1530),
    ("INPNQ", "INAMD", 660),
    ("INPNQ", "INDEL", 1410),
    ("INHYD", "INBLR", 570),
    ("INAMD", "INNSA", 530),
    ("INCCU", "INHYD", 1490),
    ("INBLR", "INCCU", 1870),
]

MODES = [
    {"mode": "FTL", "base_per_km": 38.0, "min_wt": 3500, "max_wt": 14000},
    {"mode": "LTL", "base_per_km": 19.0, "min_wt": 300, "max_wt": 3200},
    {"mode": "Container-20ft", "base_per_km": 46.0, "min_wt": 6000, "max_wt": 18000},
    {"mode": "Container-40ft", "base_per_km": 62.0, "min_wt": 12000, "max_wt": 26000},
    {"mode": "Cold-Chain", "base_per_km": 58.0, "min_wt": 2500, "max_wt": 12000},
]

COMMODITIES = [
    "Auto Components",
    "Pharmaceuticals",
    "Electronics Sub-Assemblies",
    "Textiles & Apparel",
    "Packaged FMCG",
    "Industrial Valves",
    "Solar Inverter Units",
    "Processed Food Grade",
]

CONTRACTED_ACCESSORIALS = {
    "TAILGATE": 1800.0,
    "REEFER_PLUG": 3200.0,
    "ESCORT": 4500.0,
    "LOADING_ASSIST": 1500.0,
}

UNCONTRACTED_FEES = [
    ("FUEL_ADMIN_FEE", 2800.0, 5200.0),
    ("GATE_PRIORITY_SURCHARGE", 2200.0, 4800.0),
    ("YARD_REHANDLING", 3100.0, 6400.0),
    ("DOC_PROCESSING_EXTRA", 1200.0, 2900.0),
]


def build_rate_cards(rng: random.Random) -> dict[str, Any]:
    """Generate carrier contract rate cards with explicit clauses."""
    cards: dict[str, Any] = {}
    for c in CARRIER_PROFILES:
        cid = c["carrier_id"]
        lanes_map: dict[str, Any] = {}
        for origin, dest, dist_km in LANES:
            for m in MODES:
                lane_key = f"{origin}-{dest}:{m['mode']}"
                base_freight = round(
                    dist_km * m["base_per_km"] * c["base_multiplier"] * rng.uniform(0.95, 1.05),
                    2,
                )
                lanes_map[lane_key] = {
                    "origin": origin,
                    "destination": dest,
                    "mode": m["mode"],
                    "distance_km": dist_km,
                    "base_freight_inr": base_freight,
                    "rate_per_kg_inr": round(base_freight / max(m["max_wt"] * 0.72, 1), 2),
                    "fsc_index_pct": round(rng.uniform(0.11, 0.16), 4),
                    "free_detention_hrs": 4 if m["mode"] != "Cold-Chain" else 2,
                    "detention_rate_per_hr_inr": 850.0 if m["mode"] != "Cold-Chain" else 1450.0,
                }
        cards[cid] = {
            "carrier_id": cid,
            "carrier_name": c["name"],
            "aliases": c["aliases"],
            "contract_id": f"CTR-2026-{cid.split('-')[1]}",
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
            "currency": "INR",
            "allowed_accessorials": CONTRACTED_ACCESSORIALS,
            "clauses": {
                "CLAUSE_4_1": "Base freight charges must match the contracted lane schedule within a 1.0% rounding tolerance.",
                "CLAUSE_4_2": "Fuel Surcharge (FSC) is indexed monthly; deviations exceeding 1.2 percentage points require prior written approval.",
                "CLAUSE_5_1": "Chargeable weight shall be the verified Bill of Lading (BoL) gross weight; variance above 3.0% is non-billable without re-weigh certificate.",
                "CLAUSE_6_2": "Each shipment reference may be invoiced strictly once. Duplicate or re-numbered submissions for identical BoL/POD pairs will be rejected.",
                "CLAUSE_7_1": "Detention charges accrue solely after contracted free hours verified by gate-in/gate-out timestamps on the signed Proof of Delivery (POD).",
                "CLAUSE_8_3": "Shortages or damaged deliveries noted on the signed POD entitle shipper to proportional freight deduction and claim credit.",
                "CLAUSE_9_1": "Only pre-approved accessorial codes listed in Schedule B (TAILGATE, REEFER_PLUG, ESCORT, LOADING_ASSIST) are reimbursable.",
            },
            "lanes": lanes_map,
        }
    return cards


def _pick_alias(rng: random.Random, options: list[str], messy: bool) -> str:
    if not messy:
        return options[0]
    return rng.choice(options)


def _generate_pdf_doc(path: Path, title: str, subtitle: str, header_pairs: list[tuple[str, str]],
                      table_rows: list[list[str]], footer_note: str, accent_hex: str = "#1E3A5F") -> None:
    """Render a clean, structured freight PDF document using ReportLab."""
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor(accent_hex),
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "DocSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    note_style = ParagraphStyle(
        "DocNote",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#334155"),
        leading=12,
    )

    story = [
        Paragraph(title, title_style),
        Paragraph(subtitle, sub_style),
    ]

    # Key-value metadata block with explicit "KEY: VALUE" formatting for realistic extraction
    meta_rows = []
    for i in range(0, len(header_pairs), 2):
        left_k, left_v = header_pairs[i]
        row = [f"{left_k}: {left_v}"]
        if i + 1 < len(header_pairs):
            right_k, right_v = header_pairs[i + 1]
            row.append(f"{right_k}: {right_v}")
        else:
            row.append("")
        meta_rows.append(row)

    meta_table = Table(meta_rows, colWidths=[88 * mm, 88 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 10))

    if table_rows:
        col_count = len(table_rows[0])
        if col_count == 4:
            col_widths = [72 * mm, 34 * mm, 34 * mm, 36 * mm]
        elif col_count == 3:
            col_widths = [86 * mm, 45 * mm, 45 * mm]
        else:
            col_widths = [176 * mm / col_count] * col_count
        tbl = Table(table_rows, colWidths=col_widths)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(accent_hex)),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 10))

    story.append(Paragraph(footer_note, note_style))
    doc.build(story)


def generate_all(n_shipments: int = 1500, n_pdf_packets: int = 40, seed: int = RANDOM_SEED) -> dict[str, Any]:
    """Generate rate cards, labeled CSV dataset, and realistic PDF packets."""
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    rate_cards = build_rate_cards(rng)
    with open(RATE_CARDS_PATH, "w", encoding="utf-8") as f:
        json.dump(rate_cards, f, indent=2)

    # Error distribution: ~66% clean, ~34% realistic billing discrepancies
    error_weights = {
        "CLEAN": 0.66,
        "RATE_OVERCHARGE": 0.055,
        "FSC_DRIFT": 0.05,
        "WEIGHT_INFLATION": 0.045,
        "DUPLICATE_INVOICE": 0.04,
        "PHANTOM_DETENTION": 0.045,
        "QTY_MISMATCH": 0.03,
        "UNCONTRACTED_ACCESSORIAL": 0.035,
        "SUBTLE_MARGIN_CREEP": 0.04,
    }
    error_choices = list(error_weights.keys())
    error_probs = list(error_weights.values())

    start_date = datetime(2026, 2, 1)
    records: list[dict[str, Any]] = []
    manifest_packets: list[dict[str, Any]] = []

    # Clean old packet PDFs
    if PACKETS_DIR.exists():
        for child in PACKETS_DIR.iterdir():
            if child.is_dir():
                for file in child.glob("*.pdf"):
                    file.unlink()
                child.rmdir()

    # Keep a pool of clean shipments to duplicate from
    clean_pool: list[dict[str, Any]] = []

    # Choose PDF packet indices stratified to ensure every error type appears in the web demo
    pdf_indices: set[int] = set()
    seen_pdf_types: set[str] = set()

    for idx in range(n_shipments):
        error_type = str(np_rng.choice(error_choices, p=error_probs))
        # Ensure we always have duplicates available
        if error_type == "DUPLICATE_INVOICE" and not clean_pool:
            error_type = "CLEAN"

        if error_type == "DUPLICATE_INVOICE":
            orig = rng.choice(clean_pool)
            shipment_id = f"SHP-{10000 + idx}"
            # Disguised duplicate: slightly modified invoice ID, same BoL/POD/lane/amount
            suffix = rng.choice(["-R", "A", "-DUP", "B", "1"])
            inv_id = f"{orig['invoice_id']}{suffix}"
            rec = dict(orig)
            rec["shipment_id"] = shipment_id
            rec["invoice_id"] = inv_id
            rec["is_duplicate_ref"] = 1
            rec["duplicate_of"] = orig["invoice_id"]
            rec["invoice_date"] = (
                datetime.strptime(orig["invoice_date"], "%Y-%m-%d")
                + timedelta(days=rng.randint(2, 18))
            ).strftime("%Y-%m-%d")
            rec["error_type"] = "DUPLICATE_INVOICE"
            rec["is_discrepancy"] = 1
            rec["overcharge_inr"] = round(float(orig["billed_total_inr"]), 2)
            rec["expected_total_inr"] = 0.0
            records.append(rec)
            continue

        carrier_profile = rng.choice(CARRIER_PROFILES)
        cid = carrier_profile["carrier_id"]
        card = rate_cards[cid]
        origin, dest, dist_km = rng.choice(LANES)
        mode_info = rng.choice(MODES)
        mode = mode_info["mode"]
        lane_key = f"{origin}-{dest}:{mode}"
        lane_rate = card["lanes"][lane_key]

        ship_date = start_date + timedelta(days=rng.randint(0, 290))
        inv_date = ship_date + timedelta(days=rng.randint(3, 14))
        shipment_id = f"SHP-{10000 + idx}"
        bol_number = f"BOL-{2026}-{10000 + idx}"
        pod_number = f"POD-{2026}-{10000 + idx}"
        invoice_id = f"INV-{cid[-2:]}-{20000 + idx}"

        bol_weight_kg = round(rng.uniform(mode_info["min_wt"], mode_info["max_wt"]), 1)
        bol_qty = rng.randint(8, 120)
        pod_qty = bol_qty
        pod_damage_note = "Received in good condition"

        contract_base = float(lane_rate["base_freight_inr"])
        contract_fsc_pct = float(lane_rate["fsc_index_pct"])
        free_hrs = float(lane_rate["free_detention_hrs"])
        det_rate = float(lane_rate["detention_rate_per_hr_inr"])

        # Legitimate noise on clean invoices (prevents trivial 100% toy rules)
        billed_base = round(contract_base * rng.uniform(0.992, 1.008), 2)
        billed_fsc_pct = round(contract_fsc_pct + rng.uniform(-0.008, 0.009), 4)
        billed_weight_kg = round(bol_weight_kg * rng.uniform(0.99, 1.025), 1)
        actual_wait_hrs = round(max(0.5, np_rng.gamma(shape=2.0, scale=1.5)), 2)
        billable_det_hrs = max(0.0, round(actual_wait_hrs - free_hrs, 2))
        billed_det_hrs = billable_det_hrs
        billed_det_inr = round(billed_det_hrs * det_rate, 2)

        # Occasional legitimate contracted accessorial
        accessorial_code = "NONE"
        accessorial_inr = 0.0
        if mode == "Cold-Chain" and rng.random() < 0.45:
            accessorial_code = "REEFER_PLUG"
            accessorial_inr = CONTRACTED_ACCESSORIALS[accessorial_code]
        elif rng.random() < 0.14:
            accessorial_code = rng.choice(["TAILGATE", "LOADING_ASSIST"])
            accessorial_inr = CONTRACTED_ACCESSORIALS[accessorial_code]

        expected_base = contract_base
        expected_fsc_inr = round(contract_base * contract_fsc_pct, 2)
        expected_det_inr = round(billable_det_hrs * det_rate, 2)
        expected_accessorial_inr = accessorial_inr
        expected_total = round(expected_base + expected_fsc_inr + expected_det_inr + expected_accessorial_inr, 2)

        is_discrepancy = 0
        if error_type == "RATE_OVERCHARGE":
            billed_base = round(contract_base * rng.uniform(1.06, 1.24), 2)
            is_discrepancy = 1
        elif error_type == "FSC_DRIFT":
            billed_fsc_pct = round(contract_fsc_pct + rng.uniform(0.032, 0.095), 4)
            is_discrepancy = 1
        elif error_type == "WEIGHT_INFLATION":
            mult = rng.uniform(1.10, 1.32)
            billed_weight_kg = round(bol_weight_kg * mult, 1)
            # Carrier bills proportionally higher freight for inflated weight
            billed_base = round(contract_base * (1.0 + (mult - 1.0) * 0.65), 2)
            is_discrepancy = 1
        elif error_type == "PHANTOM_DETENTION":
            extra_hrs = round(rng.uniform(2.5, 9.0), 1)
            billed_det_hrs = round(billable_det_hrs + extra_hrs, 2)
            billed_det_inr = round(billed_det_hrs * det_rate, 2)
            is_discrepancy = 1
        elif error_type == "QTY_MISMATCH":
            shortage = max(1, int(bol_qty * rng.uniform(0.08, 0.25)))
            pod_qty = bol_qty - shortage
            pod_damage_note = f"SHORTAGE: {shortage} cartons missing at dock; outer packaging damaged"
            expected_total = round(expected_total * (pod_qty / bol_qty), 2)
            is_discrepancy = 1
        elif error_type == "UNCONTRACTED_ACCESSORIAL":
            fee_name, lo, hi = rng.choice(UNCONTRACTED_FEES)
            accessorial_code = fee_name
            accessorial_inr = round(rng.uniform(lo, hi), 2)
            expected_accessorial_inr = 0.0
            expected_total = round(expected_base + expected_fsc_inr + expected_det_inr, 2)
            is_discrepancy = 1
        elif error_type == "SUBTLE_MARGIN_CREEP":
            # Deliberately stays near/under naive single-field thresholds, stacked together
            billed_base = round(contract_base * rng.uniform(1.007, 1.0098), 2)
            billed_fsc_pct = round(contract_fsc_pct + rng.uniform(0.008, 0.0115), 4)
            billed_weight_kg = round(bol_weight_kg * rng.uniform(1.022, 1.029), 1)
            billed_det_hrs = round(billable_det_hrs + rng.uniform(0.6, 1.4), 2)
            billed_det_inr = round(billed_det_hrs * det_rate, 2)
            is_discrepancy = 1

        billed_fsc_inr = round(billed_base * billed_fsc_pct, 2)
        billed_total = round(billed_base + billed_fsc_inr + billed_det_inr + accessorial_inr, 2)
        overcharge_inr = round(max(0.0, billed_total - expected_total), 2) if is_discrepancy else 0.0

        # Subtle realism: carrier-specific historical slight drift
        if error_type == "CLEAN" and carrier_profile["reliability"] < 0.87 and rng.random() < 0.15:
            billed_base = round(contract_base * rng.uniform(1.004, 1.009), 2)
            billed_fsc_inr = round(billed_base * billed_fsc_pct, 2)
            billed_total = round(billed_base + billed_fsc_inr + billed_det_inr + accessorial_inr, 2)

        # POD timestamps
        gate_in = inv_date - timedelta(days=rng.randint(1, 3), hours=rng.randint(0, 6))
        gate_out = gate_in + timedelta(minutes=int(actual_wait_hrs * 60))

        rec = {
            "shipment_id": shipment_id,
            "invoice_id": invoice_id,
            "bol_number": bol_number,
            "pod_number": pod_number,
            "contract_id": card["contract_id"],
            "carrier_id": cid,
            "carrier_name": carrier_profile["name"],
            "origin": origin,
            "destination": dest,
            "mode": mode,
            "distance_km": dist_km,
            "commodity": rng.choice(COMMODITIES),
            "ship_date": ship_date.strftime("%Y-%m-%d"),
            "invoice_date": inv_date.strftime("%Y-%m-%d"),
            "gate_in": gate_in.strftime("%Y-%m-%d %H:%M"),
            "gate_out": gate_out.strftime("%Y-%m-%d %H:%M"),
            "contract_base_inr": contract_base,
            "billed_base_inr": billed_base,
            "contract_fsc_pct": contract_fsc_pct,
            "billed_fsc_pct": billed_fsc_pct,
            "billed_fsc_inr": billed_fsc_inr,
            "bol_weight_kg": bol_weight_kg,
            "billed_weight_kg": billed_weight_kg,
            "bol_qty": bol_qty,
            "pod_qty": pod_qty,
            "pod_note": pod_damage_note,
            "free_detention_hrs": free_hrs,
            "actual_wait_hrs": actual_wait_hrs,
            "expected_det_hrs": billable_det_hrs,
            "billed_det_hrs": billed_det_hrs,
            "detention_rate_per_hr": det_rate,
            "billed_det_inr": billed_det_inr,
            "accessorial_code": accessorial_code,
            "billed_accessorial_inr": accessorial_inr,
            "expected_accessorial_inr": expected_accessorial_inr,
            "expected_total_inr": expected_total,
            "billed_total_inr": billed_total,
            "overcharge_inr": overcharge_inr,
            "is_duplicate_ref": 0,
            "duplicate_of": "",
            "error_type": error_type,
            "is_discrepancy": is_discrepancy,
        }
        records.append(rec)
        if error_type == "CLEAN":
            clean_pool.append(rec)

    df = pd.DataFrame(records)
    df.to_csv(DATASET_PATH, index=False)

    # Select balanced subset for real PDF packets (all 9 classes represented)
    selected_rows: list[dict[str, Any]] = []
    for err in error_choices:
        subset = df[df["error_type"] == err]
        take = 14 if err == "CLEAN" else max(2, min(4, len(subset)))
        if len(subset) > 0:
            picked = subset.sample(n=min(take, len(subset)), random_state=seed)
            selected_rows.extend(picked.to_dict(orient="records"))
    selected_rows = selected_rows[:n_pdf_packets]

    for row in selected_rows:
        sid = row["shipment_id"]
        cid = row["carrier_id"]
        card = rate_cards[cid]
        pkt_dir = PACKETS_DIR / sid
        pkt_dir.mkdir(parents=True, exist_ok=True)

        messy = rng.random() < 0.72  # 72% of packets have carrier/hub alias variations
        carrier_alias_inv = _pick_alias(rng, card["aliases"], messy)
        carrier_alias_bol = _pick_alias(rng, card["aliases"], messy)
        orig_alias_inv = _pick_alias(rng, HUB_ALIASES[row["origin"]], messy)
        dest_alias_inv = _pick_alias(rng, HUB_ALIASES[row["destination"]], messy)
        orig_alias_bol = _pick_alias(rng, HUB_ALIASES[row["origin"]], False)
        dest_alias_bol = _pick_alias(rng, HUB_ALIASES[row["destination"]], False)

        # 1. Bill of Lading (BoL)
        bol_path = pkt_dir / "bol.pdf"
        _generate_pdf_doc(
            bol_path,
            title="BILL OF LADING (BoL)",
            subtitle=f"FreightGuard Synthetic Logistics Corpus | Carrier Copy | {row['contract_id']}",
            header_pairs=[
                ("BOL_NUMBER", row["bol_number"]),
                ("SHIPMENT_ID", sid),
                ("CARRIER", carrier_alias_bol),
                ("CONTRACT_ID", row["contract_id"]),
                ("ORIGIN", orig_alias_bol),
                ("DESTINATION", dest_alias_bol),
                ("MODE", row["mode"]),
                ("SHIP_DATE", row["ship_date"]),
            ],
            table_rows=[
                ["Commodity Description", "Packages (Qty)", "Gross Weight (kg)", "Distance (km)"],
                [row["commodity"], str(int(row["bol_qty"])), f"{row['bol_weight_kg']:.1f}", str(int(row["distance_km"]))],
            ],
            footer_note="Certified by shipper dispatch officer. Gross weight verified at origin weighbridge.",
            accent_hex="#0F4C81",
        )

        # 2. Proof of Delivery (POD)
        pod_path = pkt_dir / "pod.pdf"
        _generate_pdf_doc(
            pod_path,
            title="PROOF OF DELIVERY (POD)",
            subtitle="Receiving Dock Acknowledgment & Detention Timestamp Log",
            header_pairs=[
                ("POD_NUMBER", row["pod_number"]),
                ("BOL_NUMBER", row["bol_number"]),
                ("SHIPMENT_ID", sid),
                ("CARRIER", carrier_alias_bol),
                ("GATE_IN", row["gate_in"]),
                ("GATE_OUT", row["gate_out"]),
                ("ACTUAL_WAIT_HRS", f"{row['actual_wait_hrs']:.2f}"),
                ("RECEIVED_QTY", str(int(row["pod_qty"]))),
            ],
            table_rows=[
                ["Receiving Check", "Expected", "Actual / Recorded"],
                ["Package Count", str(int(row["bol_qty"])), str(int(row["pod_qty"]))],
                ["Free Detention Allowance (hrs)", f"{row['free_detention_hrs']:.1f}", f"{row['actual_wait_hrs']:.2f}"],
                ["Condition Remarks", "Intact / Seal OK", row["pod_note"]],
            ],
            footer_note=f"REMARKS: {row['pod_note']}",
            accent_hex="#065F46",
        )

        # 3. Freight Invoice
        inv_path = pkt_dir / "invoice.pdf"
        inv_rows = [
            ["Charge Line Item", "Basis / Units", "Rate", "Amount (INR)"],
            ["Base Freight", f"{row['origin']}-{row['destination']} ({row['mode']})", f"{row['billed_weight_kg']:.1f} kg", f"{row['billed_base_inr']:.2f}"],
            ["Fuel Surcharge (FSC)", f"{row['billed_fsc_pct']*100:.2f}% of base", "Index", f"{row['billed_fsc_inr']:.2f}"],
            ["Detention Charge", f"{row['billed_det_hrs']:.2f} hrs", f"{row['detention_rate_per_hr']:.2f}/hr", f"{row['billed_det_inr']:.2f}"],
        ]
        if row["accessorial_code"] != "NONE" and row["billed_accessorial_inr"] > 0:
            inv_rows.append(
                [f"Accessorial ({row['accessorial_code']})", "1 unit", "Flat", f"{row['billed_accessorial_inr']:.2f}"]
            )
        inv_rows.append(["TOTAL BILLED", "", "", f"{row['billed_total_inr']:.2f}"])

        _generate_pdf_doc(
            inv_path,
            title="FREIGHT TAX INVOICE",
            subtitle=f"Submitted by {carrier_alias_inv} | Due in 30 days",
            header_pairs=[
                ("INVOICE_ID", row["invoice_id"]),
                ("BOL_NUMBER", row["bol_number"]),
                ("POD_NUMBER", row["pod_number"]),
                ("CONTRACT_ID", row["contract_id"]),
                ("CARRIER", carrier_alias_inv),
                ("INVOICE_DATE", row["invoice_date"]),
                ("ORIGIN", orig_alias_inv),
                ("DESTINATION", dest_alias_inv),
                ("MODE", row["mode"]),
                ("BILLED_WEIGHT_KG", f"{row['billed_weight_kg']:.1f}"),
                ("BILLED_FSC_PCT", f"{row['billed_fsc_pct']*100:.2f}"),
                ("BILLED_DET_HRS", f"{row['billed_det_hrs']:.2f}"),
                ("ACCESSORIAL_CODE", row["accessorial_code"]),
                ("ACCESSORIAL_INR", f"{row['billed_accessorial_inr']:.2f}"),
            ],
            table_rows=inv_rows,
            footer_note=f"TOTAL_BILLED_INR: {row['billed_total_inr']:.2f} | Payment Terms: Net 30 | Duplicate ref check applies.",
            accent_hex="#7C2D12",
        )

        manifest_packets.append(
            {
                "shipment_id": sid,
                "files": {
                    "bol": (bol_path.relative_to(Path.cwd()) if bol_path.is_relative_to(Path.cwd()) else bol_path).as_posix(),
                    "pod": (pod_path.relative_to(Path.cwd()) if pod_path.is_relative_to(Path.cwd()) else pod_path).as_posix(),
                    "invoice": (inv_path.relative_to(Path.cwd()) if inv_path.is_relative_to(Path.cwd()) else inv_path).as_posix(),
                },
                "ground_truth": row,
                "messy_aliases": messy,
            }
        )

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest_packets, f, indent=2)

    return {
        "n_shipments": len(df),
        "n_discrepancies": int(df["is_discrepancy"].sum()),
        "total_billed_inr": round(float(df["billed_total_inr"].sum()), 2),
        "total_overcharge_inr": round(float(df["overcharge_inr"].sum()), 2),
        "n_pdf_packets": len(manifest_packets),
        "error_distribution": df["error_type"].value_counts().to_dict(),
    }


if __name__ == "__main__":
    summary = generate_all()
    print(json.dumps(summary, indent=2))
