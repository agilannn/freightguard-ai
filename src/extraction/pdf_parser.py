"""Structured PDF Document Extraction Pipeline.

Includes a clean BaseDocumentExtractor interface so M.Tech thesis experiments
can swap in LayoutLMv3, PaddleOCR, DocTR, or a Vision-Language Model (VLM)
without changing downstream matching, auditing, or dispute modules.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pypdf import PdfReader


class BaseDocumentExtractor(ABC):
    """Abstract interface for freight document extractors."""

    @abstractmethod
    def extract(self, pdf_path: Path, doc_type: str) -> dict[str, Any]:
        """Extract structured fields, confidence scores, and raw text."""


def _parse_float(raw: str | None) -> float | None:
    if not raw:
        return None
    cleaned = raw.replace(",", "").replace("₹", "").replace("INR", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(m.group(0)) if m else None


def _parse_kv_pairs(text: str) -> dict[str, str]:
    """Extract KEY: VALUE pairs from ReportLab/structured PDF text."""
    fields: dict[str, str] = {}
    # Known freight metadata keys
    keys = [
        "INVOICE_ID",
        "BOL_NUMBER",
        "POD_NUMBER",
        "SHIPMENT_ID",
        "CONTRACT_ID",
        "CARRIER",
        "INVOICE_DATE",
        "SHIP_DATE",
        "ORIGIN",
        "DESTINATION",
        "MODE",
        "BILLED_WEIGHT_KG",
        "BILLED_FSC_PCT",
        "BILLED_DET_HRS",
        "ACCESSORIAL_CODE",
        "ACCESSORIAL_INR",
        "GATE_IN",
        "GATE_OUT",
        "ACTUAL_WAIT_HRS",
        "RECEIVED_QTY",
        "TOTAL_BILLED_INR",
        "REMARKS",
    ]
    key_pattern = "|".join(re.escape(k) for k in keys)
    # Capture value until next known key, pipe, or newline
    pattern = re.compile(
        rf"\b({key_pattern})\s*:\s*([^\n|]+?)(?=\s+(?:{key_pattern})\s*:|\s*\||\s*$)",
        re.MULTILINE,
    )
    for match in pattern.finditer(text):
        k = match.group(1).strip()
        v = re.sub(r"\s+", " ", match.group(2)).strip()
        if v and k not in fields:
            fields[k] = v
    return fields


class StructuredPDFExtractor(BaseDocumentExtractor):
    """Fast baseline extractor using pypdf text extraction + regex/table parsing."""

    def extract(self, pdf_path: Path, doc_type: str) -> dict[str, Any]:
        reader = PdfReader(str(pdf_path))
        pages_text = [page.extract_text() or "" for page in reader.pages]
        raw_text = "\n".join(pages_text)
        flat_text = re.sub(r"\s+", " ", raw_text).strip()

        kv = _parse_kv_pairs(raw_text)
        kv_flat = _parse_kv_pairs(flat_text)
        for k, v in kv_flat.items():
            kv.setdefault(k, v)

        fields: dict[str, Any] = {}
        confidences: dict[str, float] = {}

        if doc_type == "bol":
            for src_key, dst_key in [
                ("BOL_NUMBER", "bol_number"),
                ("SHIPMENT_ID", "shipment_id"),
                ("CARRIER", "carrier_name"),
                ("CONTRACT_ID", "contract_id"),
                ("ORIGIN", "origin"),
                ("DESTINATION", "destination"),
                ("MODE", "mode"),
                ("SHIP_DATE", "ship_date"),
            ]:
                if src_key in kv:
                    fields[dst_key] = kv[src_key]
                    confidences[dst_key] = 0.96

            # Parse BoL line item row: commodity, qty, weight, distance
            m = re.search(
                r"Distance \(km\)\s+(.+?)\s+(\d{1,4})\s+(\d+(?:\.\d+)?)\s+(\d{2,5})",
                flat_text,
                re.IGNORECASE,
            )
            if m:
                fields["commodity"] = m.group(1).strip()
                fields["bol_qty"] = int(m.group(2))
                fields["bol_weight_kg"] = float(m.group(3))
                fields["distance_km"] = int(m.group(4))
                confidences.update(
                    {
                        "commodity": 0.90,
                        "bol_qty": 0.94,
                        "bol_weight_kg": 0.94,
                        "distance_km": 0.94,
                    }
                )

        elif doc_type == "pod":
            for src_key, dst_key in [
                ("POD_NUMBER", "pod_number"),
                ("BOL_NUMBER", "bol_number"),
                ("SHIPMENT_ID", "shipment_id"),
                ("CARRIER", "carrier_name"),
                ("GATE_IN", "gate_in"),
                ("GATE_OUT", "gate_out"),
            ]:
                if src_key in kv:
                    fields[dst_key] = kv[src_key]
                    confidences[dst_key] = 0.96

            if "ACTUAL_WAIT_HRS" in kv:
                val = _parse_float(kv["ACTUAL_WAIT_HRS"])
                if val is not None:
                    fields["actual_wait_hrs"] = val
                    confidences["actual_wait_hrs"] = 0.95
            if "RECEIVED_QTY" in kv:
                val = _parse_float(kv["RECEIVED_QTY"])
                if val is not None:
                    fields["pod_qty"] = int(val)
                    confidences["pod_qty"] = 0.95
            if "REMARKS" in kv:
                fields["pod_note"] = kv["REMARKS"]
                confidences["pod_note"] = 0.92

        elif doc_type == "invoice":
            for src_key, dst_key in [
                ("INVOICE_ID", "invoice_id"),
                ("BOL_NUMBER", "bol_number"),
                ("POD_NUMBER", "pod_number"),
                ("CONTRACT_ID", "contract_id"),
                ("CARRIER", "carrier_name"),
                ("INVOICE_DATE", "invoice_date"),
                ("ORIGIN", "origin"),
                ("DESTINATION", "destination"),
                ("MODE", "mode"),
                ("ACCESSORIAL_CODE", "accessorial_code"),
            ]:
                if src_key in kv:
                    fields[dst_key] = kv[src_key]
                    confidences[dst_key] = 0.96

            num_map = [
                ("BILLED_WEIGHT_KG", "billed_weight_kg"),
                ("BILLED_DET_HRS", "billed_det_hrs"),
                ("ACCESSORIAL_INR", "billed_accessorial_inr"),
                ("TOTAL_BILLED_INR", "billed_total_inr"),
            ]
            for src_key, dst_key in num_map:
                val = _parse_float(kv.get(src_key))
                if val is not None:
                    fields[dst_key] = val
                    confidences[dst_key] = 0.95

            if "BILLED_FSC_PCT" in kv:
                fsc_raw = _parse_float(kv["BILLED_FSC_PCT"])
                if fsc_raw is not None:
                    # PDF stores percentage like 13.45 -> convert to fraction 0.1345
                    fields["billed_fsc_pct"] = round(fsc_raw / 100.0, 5)
                    confidences["billed_fsc_pct"] = 0.95

            # Extract line-item amounts from table text
            m_base = re.search(
                r"Base Freight\s+.*?\s+kg\s+(\d+(?:\.\d+)?)",
                flat_text,
                re.IGNORECASE,
            )
            if m_base:
                fields["billed_base_inr"] = float(m_base.group(1))
                confidences["billed_base_inr"] = 0.92

            m_fsc = re.search(
                r"Fuel Surcharge \(FSC\)\s+[\d.]+%\s+of\s+base\s+Index\s+(\d+(?:\.\d+)?)",
                flat_text,
                re.IGNORECASE,
            )
            if m_fsc:
                fields["billed_fsc_inr"] = float(m_fsc.group(1))
                confidences["billed_fsc_inr"] = 0.92

            m_det = re.search(
                r"Detention Charge\s+([\d.]+)\s+hrs\s+([\d.]+)/hr\s+(\d+(?:\.\d+)?)",
                flat_text,
                re.IGNORECASE,
            )
            if m_det:
                fields.setdefault("billed_det_hrs", float(m_det.group(1)))
                fields["detention_rate_per_hr"] = float(m_det.group(2))
                fields["billed_det_inr"] = float(m_det.group(3))
                confidences["billed_det_inr"] = 0.92

            # Fallback total extraction
            if "billed_total_inr" not in fields:
                m_tot = re.search(r"TOTAL BILLED\s+(\d+(?:\.\d+)?)", flat_text, re.IGNORECASE)
                if m_tot:
                    fields["billed_total_inr"] = float(m_tot.group(1))
                    confidences["billed_total_inr"] = 0.90

        mean_conf = round(sum(confidences.values()) / len(confidences), 4) if confidences else 0.0
        return {
            "doc_type": doc_type,
            "file": pdf_path.name,
            "extractor": "StructuredPDFExtractor (pypdf baseline)",
            "fields": fields,
            "confidences": confidences,
            "mean_confidence": mean_conf,
            "char_count": len(flat_text),
            "raw_preview": flat_text[:500],
        }


def extract_packet(bol_path: Path, pod_path: Path, invoice_path: Path,
                   extractor: BaseDocumentExtractor | None = None) -> dict[str, Any]:
    """Extract all 3 documents in a freight audit packet."""
    ext = extractor or StructuredPDFExtractor()
    return {
        "bol": ext.extract(bol_path, "bol"),
        "pod": ext.extract(pod_path, "pod"),
        "invoice": ext.extract(invoice_path, "invoice"),
    }
