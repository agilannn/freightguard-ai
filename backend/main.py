"""FastAPI server exposing FreightGuard AI extraction, matching, audit, ML, and dispute APIs."""

from __future__ import annotations

import json
import mimetypes
import uuid
from pathlib import Path
from typing import Any

# Ensure PWA manifest is served with the standard MIME type on all OS/Docker images
mimetypes.add_type("application/manifest+json", ".webmanifest")

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from src.audit.rule_engine import audit_record
from src.config import (
    BASE_DIR,
    BENCHMARK_JSON_PATH,
    MANIFEST_PATH,
    PLOTS_DIR,
    RATE_CARDS_PATH,
    UPLOADS_DIR,
)
from src.dispute.memo_generator import generate_dispute_memo, render_dispute_pdf_bytes
from src.extraction.pdf_parser import extract_packet
from src.matching.entity_resolver import EntityResolver
from src.ml.train_evaluate import load_model_bundle, score_single_record

app = FastAPI(
    title="FreightGuard AI API",
    description="AI-Powered Freight Audit & 3-Way Document Reconciliation Engine",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class _AppState:
    resolver: EntityResolver | None = None
    model_bundle: dict[str, Any] | None = None
    rate_cards: dict[str, Any] | None = None
    manifest_map: dict[str, dict[str, Any]] | None = None


_state = _AppState()


def _resolve_path(p: str) -> Path:
    normalized = str(p).replace("\\", "/")
    path = Path(normalized)
    return path if path.is_absolute() else BASE_DIR / path


def _ensure_loaded() -> None:
    if _state.rate_cards is None:
        with open(RATE_CARDS_PATH, encoding="utf-8") as f:
            _state.rate_cards = json.load(f)
    if _state.resolver is None:
        _state.resolver = EntityResolver(_state.rate_cards)
    if _state.model_bundle is None:
        _state.model_bundle = load_model_bundle()
    if _state.manifest_map is None:
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            packets = json.load(f)
        _state.manifest_map = {p["shipment_id"]: p for p in packets}


def _audit_single_packet(bol_path: Path, pod_path: Path, invoice_path: Path,
                         is_duplicate_ref: int = 0) -> dict[str, Any]:
    _ensure_loaded()
    assert _state.resolver is not None and _state.model_bundle is not None

    extracted = extract_packet(bol_path, pod_path, invoice_path)
    match_info = _state.resolver.match_packet(extracted)
    merged = dict(match_info["merged_record"])
    merged["is_duplicate_ref"] = is_duplicate_ref

    rule_result = audit_record(
        merged,
        allowed_accessorials=match_info["allowed_accessorials"],
        clauses=match_info["clauses"],
    )
    ml_result = score_single_record(merged, _state.model_bundle)
    memo = generate_dispute_memo(merged, rule_result, ml_result, match_info)

    # Combined hybrid decision
    hybrid_flagged = bool(rule_result["rule_flagged"] or ml_result["ml_flagged"])
    return {
        "shipment_id": merged["shipment_id"],
        "invoice_id": merged["invoice_id"],
        "hybrid_flagged": hybrid_flagged,
        "status": memo["status"],
        "record": merged,
        "extraction": {
            "bol": {
                "mean_confidence": extracted["bol"]["mean_confidence"],
                "fields": extracted["bol"]["fields"],
                "extractor": extracted["bol"]["extractor"],
            },
            "pod": {
                "mean_confidence": extracted["pod"]["mean_confidence"],
                "fields": extracted["pod"]["fields"],
                "extractor": extracted["pod"]["extractor"],
            },
            "invoice": {
                "mean_confidence": extracted["invoice"]["mean_confidence"],
                "fields": extracted["invoice"]["fields"],
                "extractor": extracted["invoice"]["extractor"],
            },
        },
        "matching": {
            "matched": match_info["matched"],
            "match_confidence": match_info["match_confidence"],
            "checks": match_info["checks"],
            "entity_resolution": match_info["entity_resolution"],
            "lane_key": match_info["lane_key"],
        },
        "rules": rule_result,
        "ml": ml_result,
        "dispute_memo": memo,
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "artifacts_ready": BENCHMARK_JSON_PATH.exists() and MANIFEST_PATH.exists(),
    }


@app.get("/api/overview")
def get_overview() -> dict[str, Any]:
    if not BENCHMARK_JSON_PATH.exists():
        raise HTTPException(status_code=503, detail="Benchmark report not generated yet. Run python run_pipeline.py.")
    with open(BENCHMARK_JSON_PATH, encoding="utf-8") as f:
        report = json.load(f)
    return report


@app.get("/api/rate-cards")
def get_rate_cards() -> dict[str, Any]:
    _ensure_loaded()
    assert _state.rate_cards is not None
    # Compact view with clause list and sample lanes
    summary = []
    for cid, card in _state.rate_cards.items():
        summary.append(
            {
                "carrier_id": cid,
                "carrier_name": card["carrier_name"],
                "contract_id": card["contract_id"],
                "aliases": card["aliases"],
                "lane_count": len(card["lanes"]),
                "clauses": card["clauses"],
                "allowed_accessorials": card["allowed_accessorials"],
            }
        )
    return {"carriers": summary}


@app.get("/api/packets")
def list_packets() -> dict[str, Any]:
    _ensure_loaded()
    assert _state.manifest_map is not None

    items = []
    for sid, pkt in _state.manifest_map.items():
        gt = pkt["ground_truth"]
        # Lightweight audit summary using ground-truth fields + live ML scoring for instant table load
        rule_res = audit_record(gt)
        ml_res = score_single_record(gt, _state.model_bundle)
        hybrid_flagged = bool(rule_res["rule_flagged"] or ml_res["ml_flagged"])
        items.append(
            {
                "shipment_id": sid,
                "invoice_id": gt["invoice_id"],
                "carrier_id": gt["carrier_id"],
                "carrier_name": gt["carrier_name"],
                "origin": gt["origin"],
                "destination": gt["destination"],
                "mode": gt["mode"],
                "billed_total_inr": gt["billed_total_inr"],
                "overcharge_inr": gt["overcharge_inr"],
                "disputed_inr": rule_res["total_disputed_inr"],
                "error_type": gt["error_type"],
                "rule_flagged": rule_res["rule_flagged"],
                "ml_flagged": ml_res["ml_flagged"],
                "ml_risk_score": ml_res["risk_score"],
                "hybrid_flagged": hybrid_flagged,
                "messy_aliases": pkt.get("messy_aliases", False),
            }
        )
    items.sort(key=lambda x: (not x["hybrid_flagged"], -x["ml_risk_score"]))
    return {"count": len(items), "packets": items}


@app.get("/api/packets/{shipment_id}")
def inspect_packet(shipment_id: str) -> dict[str, Any]:
    _ensure_loaded()
    assert _state.manifest_map is not None
    pkt = _state.manifest_map.get(shipment_id)
    if not pkt:
        raise HTTPException(status_code=404, detail=f"Packet {shipment_id} not found.")

    gt = pkt["ground_truth"]
    result = _audit_single_packet(
        _resolve_path(pkt["files"]["bol"]),
        _resolve_path(pkt["files"]["pod"]),
        _resolve_path(pkt["files"]["invoice"]),
        is_duplicate_ref=int(gt.get("is_duplicate_ref", 0)),
    )
    result["ground_truth_label"] = gt["error_type"]
    result["ground_truth_overcharge_inr"] = gt["overcharge_inr"]
    result["pdf_urls"] = {
        "bol": f"/api/packets/{shipment_id}/pdf/bol",
        "pod": f"/api/packets/{shipment_id}/pdf/pod",
        "invoice": f"/api/packets/{shipment_id}/pdf/invoice",
    }
    return result


@app.get("/api/packets/{shipment_id}/pdf/{doc_type}")
def serve_packet_pdf(shipment_id: str, doc_type: str) -> FileResponse:
    _ensure_loaded()
    assert _state.manifest_map is not None
    if doc_type not in ("bol", "pod", "invoice"):
        raise HTTPException(status_code=400, detail="doc_type must be bol, pod, or invoice.")
    pkt = _state.manifest_map.get(shipment_id)
    if not pkt:
        raise HTTPException(status_code=404, detail=f"Packet {shipment_id} not found.")
    pdf_path = _resolve_path(pkt["files"][doc_type])
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing.")
    return FileResponse(path=pdf_path, media_type="application/pdf", filename=f"{shipment_id}_{doc_type}.pdf")


@app.post("/api/audit/upload")
async def audit_uploaded_pdfs(
    bol: UploadFile = File(...),
    pod: UploadFile = File(...),
    invoice: UploadFile = File(...),
) -> dict[str, Any]:
    """Run live extraction -> 3-way match -> audit -> ML scoring -> dispute memo on uploaded PDFs."""
    run_id = uuid.uuid4().hex[:10]
    run_dir = UPLOADS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    saved: dict[str, Path] = {}
    for name, upload in (("bol", bol), ("pod", pod), ("invoice", invoice)):
        if not upload.filename or not upload.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"{name} file must be a PDF.")
        dest = run_dir / f"{name}.pdf"
        content = await upload.read()
        dest.write_bytes(content)
        saved[name] = dest

    try:
        return _audit_single_packet(saved["bol"], saved["pod"], saved["invoice"])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to audit uploaded PDFs: {exc}") from exc


@app.get("/api/packets/{shipment_id}/dispute-pdf")
def download_packet_dispute_pdf(shipment_id: str) -> Response:
    """Generate and download a formatted Dispute Letter PDF for a sample packet."""
    _ensure_loaded()
    assert _state.manifest_map is not None
    pkt = _state.manifest_map.get(shipment_id)
    if not pkt:
        raise HTTPException(status_code=404, detail=f"Packet {shipment_id} not found.")
    gt = pkt["ground_truth"]
    result = _audit_single_packet(
        _resolve_path(pkt["files"]["bol"]),
        _resolve_path(pkt["files"]["pod"]),
        _resolve_path(pkt["files"]["invoice"]),
        is_duplicate_ref=int(gt.get("is_duplicate_ref", 0)),
    )
    pdf_bytes = render_dispute_pdf_bytes(
        result["record"], result["dispute_memo"], result["rules"]["findings"]
    )
    filename = f"Dispute_{result['invoice_id']}.pdf".replace("/", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/audit/dispute-pdf")
def download_custom_dispute_pdf(payload: dict[str, Any] = Body(...)) -> Response:
    """Generate and download a Dispute Letter PDF from a live uploaded audit result."""
    record = payload.get("record") or {}
    memo = payload.get("dispute_memo") or {}
    findings = (payload.get("rules") or {}).get("findings") or []
    pdf_bytes = render_dispute_pdf_bytes(record, memo, findings)
    inv_id = str(record.get("invoice_id", "invoice")).replace("/", "_")
    filename = f"Dispute_{inv_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/plots/{filename}")
def serve_plot(filename: str) -> FileResponse:
    allowed = {"model_comparison.png", "error_type_recall.png", "financial_recovery.png"}
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="Plot not found.")
    path = PLOTS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Plot not generated yet.")
    return FileResponse(path=path, media_type="image/png")


# Serve built React frontend in production mode (if present)
_dist_dir = BASE_DIR / "frontend" / "dist"
if _dist_dir.exists():
    app.mount("/", StaticFiles(directory=str(_dist_dir), html=True), name="frontend")
