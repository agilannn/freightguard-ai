"""End-to-end automated tests for FreightGuard AI."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from src.audit.rule_engine import audit_record
from src.config import BASE_DIR, BENCHMARK_JSON_PATH, MANIFEST_PATH
from src.extraction.evaluator import evaluate_extraction
from src.extraction.pdf_parser import extract_packet
from src.matching.entity_resolver import EntityResolver
from src.ml.train_evaluate import score_single_record


def test_extraction_f1_above_threshold() -> None:
    metrics = evaluate_extraction(MANIFEST_PATH)
    assert metrics["micro_f1"] >= 0.995, f"Extraction F1 too low: {metrics}"
    assert metrics["per_field"]["invoice.billed_base_inr"]["recall"] == 1.0


def test_entity_resolution_handles_aliases() -> None:
    resolver = EntityResolver()
    c = resolver.resolve_carrier("SWIFTLINE INDIA")
    h = resolver.resolve_hub("JNPT Nhava Sheva")
    assert c["carrier_id"] == "CAR-06"
    assert h["hub_code"] == "INNSA"


def test_hybrid_catches_subtle_margin_creep() -> None:
    with open(BENCHMARK_JSON_PATH, encoding="utf-8") as f:
        report = json.load(f)
    sm = report["per_error_type"]["SUBTLE_MARGIN_CREEP"]
    assert sm["rules_recall"] < 0.25
    assert sm["hybrid_recall"] > sm["rules_recall"]


def test_fastapi_endpoints() -> None:
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["artifacts_ready"] is True

    r_ov = client.get("/api/overview")
    assert r_ov.status_code == 200
    assert "model_comparison" in r_ov.json()

    r_pk = client.get("/api/packets")
    assert r_pk.status_code == 200
    packets = r_pk.json()["packets"]
    assert len(packets) > 0

    sid = packets[0]["shipment_id"]
    r_detail = client.get(f"/api/packets/{sid}")
    assert r_detail.status_code == 200
    body = r_detail.json()
    assert body["matching"]["matched"] is True
    assert body["record"]["billed_base_inr"] > 0
    assert len(body["dispute_memo"]["memo_text"]) > 40

    r_pdf = client.get(f"/api/packets/{sid}/pdf/invoice")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"

    r_plot = client.get("/api/plots/error_type_recall.png")
    assert r_plot.status_code == 200


if __name__ == "__main__":
    test_extraction_f1_above_threshold()
    test_entity_resolution_handles_aliases()
    test_hybrid_catches_subtle_margin_creep()
    test_fastapi_endpoints()
    print("ALL TESTS PASSED!")
