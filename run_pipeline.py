"""End-to-end reproducible runner for FreightGuard AI.

Executes:
  1. Synthetic dataset + realistic BoL/POD/Invoice PDF packet generation
  2. Document extraction field-level F1 benchmark
  3. Entity resolution & 3-way matching benchmark
  4. ML anomaly detection training + Rules vs. ML vs. Hybrid evaluation + plots
"""

from __future__ import annotations

import json
from pathlib import Path

from src.config import BASE_DIR, MANIFEST_PATH
from src.data_generator import generate_all
from src.extraction.evaluator import evaluate_extraction
from src.extraction.pdf_parser import extract_packet
from src.matching.entity_resolver import EntityResolver
from src.ml.train_evaluate import train_and_benchmark


def _resolve_path(p: str) -> Path:
    path = Path(str(p).replace("\\", "/"))
    return path if path.is_absolute() else BASE_DIR / path


def evaluate_matching() -> dict:
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        packets = json.load(f)
    resolver = EntityResolver()
    c_ok = o_ok = d_ok = full_ok = 0
    confs = []

    for pkt in packets:
        gt = pkt["ground_truth"]
        ext = extract_packet(
            _resolve_path(pkt["files"]["bol"]),
            _resolve_path(pkt["files"]["pod"]),
            _resolve_path(pkt["files"]["invoice"]),
        )
        m = resolver.match_packet(ext)
        confs.append(m["match_confidence"])
        if m["entity_resolution"]["carrier"]["carrier_id"] == gt["carrier_id"]:
            c_ok += 1
        if m["entity_resolution"]["origin"]["hub_code"] == gt["origin"]:
            o_ok += 1
        if m["entity_resolution"]["destination"]["hub_code"] == gt["destination"]:
            d_ok += 1
        if m["matched"]:
            full_ok += 1

    n = max(len(packets), 1)
    return {
        "n_packets": len(packets),
        "carrier_accuracy": round(c_ok / n, 4),
        "origin_accuracy": round(o_ok / n, 4),
        "dest_accuracy": round(d_ok / n, 4),
        "full_match_rate": round(full_ok / n, 4),
        "mean_confidence": round(sum(confs) / n, 4),
    }


def main() -> None:
    print("[1/4] Generating synthetic freight corpus & PDF packets...")
    data_summary = generate_all(n_shipments=1500, n_pdf_packets=40)
    print(
        f"      Shipments: {data_summary['n_shipments']} | Discrepancies: {data_summary['n_discrepancies']} "
        f"| PDF Packets: {data_summary['n_pdf_packets']} ({data_summary['n_pdf_packets']*3} PDFs)"
    )

    print("[2/4] Benchmarking PDF document extraction (field-level F1)...")
    ext_metrics = evaluate_extraction()
    print(
        f"      Precision: {ext_metrics['micro_precision']:.4f} | Recall: {ext_metrics['micro_recall']:.4f} "
        f"| F1: {ext_metrics['micro_f1']:.4f}"
    )

    print("[3/4] Benchmarking hybrid entity resolution & 3-way matching...")
    match_metrics = evaluate_matching()
    print(
        f"      Carrier: {match_metrics['carrier_accuracy']:.1%} | Lane: "
        f"{min(match_metrics['origin_accuracy'], match_metrics['dest_accuracy']):.1%} "
        f"| 3-Way Match: {match_metrics['full_match_rate']:.1%}"
    )

    print("[4/4] Training ML anomaly models & generating benchmark report/plots...")
    report = train_and_benchmark(extraction_metrics=ext_metrics, matching_metrics=match_metrics)
    print("\n=== HOLD-OUT MODEL COMPARISON ===")
    for r in report["model_comparison"]:
        print(
            f"  {r['model']:22s} | P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f} "
            f"PR-AUC={r['pr_auc']:.3f} | Recovered={r['recovery_rate_pct']:5.1f}% (INR {r['recovered_inr']:,.0f})"
        )
    print("\n=== KEY DIFF: SUBTLE_MARGIN_CREEP ===")
    sm = report["per_error_type"].get("SUBTLE_MARGIN_CREEP", {})
    if sm:
        print(
            f"  Rules-Only Recall: {sm['rules_recall']:.1%}  vs.  Hybrid (Rules+ML) Recall: {sm['hybrid_recall']:.1%}"
        )
    print("\nDone! Artifacts saved to artifacts/ and PDFs to data/packets/.")


if __name__ == "__main__":
    main()
