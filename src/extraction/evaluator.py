"""Field-level extraction Precision/Recall/F1 evaluator for PDF packets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import BASE_DIR, MANIFEST_PATH
from src.extraction.pdf_parser import extract_packet


def _resolve_path(rel_or_abs: str) -> Path:
    p = Path(str(rel_or_abs).replace("\\", "/"))
    return p if p.is_absolute() else BASE_DIR / p


def _values_match(field: str, pred: Any, gt: Any) -> bool:
    if pred is None or gt is None:
        return False
    if isinstance(gt, (int, float)):
        try:
            pf = float(pred)
            tol = 0.02 if "pct" in field else 0.5
            return abs(pf - float(gt)) <= max(tol, abs(float(gt)) * 0.005)
        except (ValueError, TypeError):
            return False
    return str(pred).strip().lower() == str(gt).strip().lower()


def evaluate_extraction(manifest_path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Benchmark StructuredPDFExtractor on ground-truth freight PDF packets."""
    with open(manifest_path, encoding="utf-8") as f:
        packets = json.load(f)

    # Core numeric & identifier fields (carrier/hub aliases are evaluated in matching stage)
    eval_fields = {
        "bol": ["bol_number", "shipment_id", "contract_id", "mode", "bol_qty", "bol_weight_kg"],
        "pod": ["pod_number", "bol_number", "actual_wait_hrs", "pod_qty"],
        "invoice": [
            "invoice_id",
            "bol_number",
            "pod_number",
            "contract_id",
            "mode",
            "billed_weight_kg",
            "billed_fsc_pct",
            "billed_det_hrs",
            "billed_base_inr",
            "billed_fsc_inr",
            "billed_det_inr",
            "billed_accessorial_inr",
            "billed_total_inr",
        ],
    }

    per_field: dict[str, dict[str, int]] = {}
    confidences: list[float] = []
    tp = fp = fn = 0

    for pkt in packets:
        gt = pkt["ground_truth"]
        extracted = extract_packet(
            _resolve_path(pkt["files"]["bol"]),
            _resolve_path(pkt["files"]["pod"]),
            _resolve_path(pkt["files"]["invoice"]),
        )
        for doc_type, field_list in eval_fields.items():
            ext_fields = extracted[doc_type]["fields"]
            confidences.append(extracted[doc_type]["mean_confidence"])
            for field in field_list:
                key = f"{doc_type}.{field}"
                per_field.setdefault(key, {"tp": 0, "fp": 0, "fn": 0})
                gt_val = gt.get(field)
                pred_val = ext_fields.get(field)
                if pred_val is None:
                    fn += 1
                    per_field[key]["fn"] += 1
                elif _values_match(field, pred_val, gt_val):
                    tp += 1
                    per_field[key]["tp"] += 1
                else:
                    fp += 1
                    fn += 1
                    per_field[key]["fp"] += 1
                    per_field[key]["fn"] += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    field_summary = {}
    for k, c in per_field.items():
        p = c["tp"] / (c["tp"] + c["fp"]) if (c["tp"] + c["fp"]) else 0.0
        r = c["tp"] / (c["tp"] + c["fn"]) if (c["tp"] + c["fn"]) else 0.0
        f = (2 * p * r / (p + r)) if (p + r) else 0.0
        field_summary[k] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}

    return {
        "n_packets": len(packets),
        "n_pdfs": len(packets) * 3,
        "micro_precision": round(precision, 4),
        "micro_recall": round(recall, 4),
        "micro_f1": round(f1, 4),
        "mean_extractor_confidence": round(sum(confidences) / len(confidences), 4) if confidences else 0.0,
        "per_field": field_summary,
    }
