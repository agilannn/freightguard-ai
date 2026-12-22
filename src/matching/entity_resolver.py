"""Hybrid Entity Resolution & 3-Way Document Matcher.

Resolves noisy carrier names and hub/port aliases (e.g., "JNPT Nhava Sheva" -> "INNSA",
"SWIFTLINE INDIA" -> "CAR-06") using a hybrid score combining:
  - RapidFuzz token_sort_ratio
  - Character n-gram TF-IDF cosine similarity
"""

from __future__ import annotations

import json
from typing import Any

from rapidfuzz import fuzz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.config import HUB_ALIASES, RATE_CARDS_PATH


class EntityResolver:
    """Resolves carrier & logistics hub aliases and performs 3-way matching."""

    def __init__(self, rate_cards: dict[str, Any] | None = None):
        if rate_cards is None:
            with open(RATE_CARDS_PATH, encoding="utf-8") as f:
                rate_cards = json.load(f)
        self.rate_cards = rate_cards

        # Build carrier alias lookup corpus
        self._carrier_labels: list[str] = []
        self._carrier_ids: list[str] = []
        for cid, card in rate_cards.items():
            for alias in card.get("aliases", [card["carrier_name"]]):
                self._carrier_labels.append(alias)
                self._carrier_ids.append(cid)
        self._carrier_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        self._carrier_mat = self._carrier_vec.fit_transform([s.lower() for s in self._carrier_labels])

        # Build hub alias lookup corpus
        self._hub_labels: list[str] = []
        self._hub_codes: list[str] = []
        for code, aliases in HUB_ALIASES.items():
            for alias in aliases:
                self._hub_labels.append(alias)
                self._hub_codes.append(code)
        self._hub_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        self._hub_mat = self._hub_vec.fit_transform([s.lower() for s in self._hub_labels])

    def _hybrid_match(self, query: str, labels: list[str], ids: list[str],
                      vectorizer: TfidfVectorizer, matrix: Any) -> tuple[str, float, str]:
        q = (query or "").strip()
        if not q:
            return ("UNKNOWN", 0.0, "")
        q_low = q.lower()
        q_vec = vectorizer.transform([q_low])
        cos_scores = cosine_similarity(q_vec, matrix).ravel()

        best_score = -1.0
        best_id = "UNKNOWN"
        best_label = ""
        for label, ent_id, cos_s in zip(labels, ids, cos_scores):
            fuzzy_s = fuzz.token_sort_ratio(q_low, label.lower()) / 100.0
            score = 0.55 * float(cos_s) + 0.45 * fuzzy_s
            if score > best_score:
                best_score = score
                best_id = ent_id
                best_label = label
        return (best_id, round(best_score, 4), best_label)

    def resolve_carrier(self, raw_name: str) -> dict[str, Any]:
        cid, score, matched = self._hybrid_match(
            raw_name, self._carrier_labels, self._carrier_ids, self._carrier_vec, self._carrier_mat
        )
        return {"carrier_id": cid, "score": score, "matched_alias": matched, "raw": raw_name}

    def resolve_hub(self, raw_hub: str) -> dict[str, Any]:
        code, score, matched = self._hybrid_match(
            raw_hub, self._hub_labels, self._hub_codes, self._hub_vec, self._hub_mat
        )
        return {"hub_code": code, "score": score, "matched_alias": matched, "raw": raw_hub}

    def match_packet(self, extracted: dict[str, Any]) -> dict[str, Any]:
        """Reconcile extracted BoL, POD, Invoice, and Contract Rate Card."""
        bol = extracted["bol"]["fields"]
        pod = extracted["pod"]["fields"]
        inv = extracted["invoice"]["fields"]

        inv_carrier = self.resolve_carrier(inv.get("carrier_name", ""))
        bol_carrier = self.resolve_carrier(bol.get("carrier_name", ""))
        inv_orig = self.resolve_hub(inv.get("origin", ""))
        inv_dest = self.resolve_hub(inv.get("destination", ""))
        bol_orig = self.resolve_hub(bol.get("origin", ""))
        bol_dest = self.resolve_hub(bol.get("destination", ""))

        checks = {
            "bol_ref_match": (
                inv.get("bol_number", "") == bol.get("bol_number", "")
                and bol.get("bol_number", "") == pod.get("bol_number", "")
                and bool(inv.get("bol_number"))
            ),
            "pod_ref_match": (
                inv.get("pod_number", "") == pod.get("pod_number", "")
                and bool(inv.get("pod_number"))
            ),
            "carrier_match": (
                inv_carrier["carrier_id"] == bol_carrier["carrier_id"]
                and inv_carrier["carrier_id"] != "UNKNOWN"
            ),
            "lane_match": (
                inv_orig["hub_code"] == bol_orig["hub_code"]
                and inv_dest["hub_code"] == bol_dest["hub_code"]
                and inv_orig["hub_code"] != "UNKNOWN"
            ),
        }

        # Lookup contract lane rate
        cid = inv_carrier["carrier_id"]
        mode = inv.get("mode") or bol.get("mode") or "FTL"
        lane_key = f"{inv_orig['hub_code']}-{inv_dest['hub_code']}:{mode}"
        contract = self.rate_cards.get(cid)
        lane_rate = contract["lanes"].get(lane_key) if contract else None
        checks["contract_found"] = lane_rate is not None

        overall_score = round(
            sum(1.0 for v in checks.values() if v) / len(checks) * 0.65
            + (inv_carrier["score"] + inv_orig["score"] + inv_dest["score"]) / 3.0 * 0.35,
            4,
        )

        # Merge normalized shipment record ready for audit & ML scoring
        merged = {
            "shipment_id": bol.get("shipment_id") or pod.get("shipment_id") or "UNKNOWN",
            "invoice_id": inv.get("invoice_id", "UNKNOWN"),
            "bol_number": bol.get("bol_number") or inv.get("bol_number", "UNKNOWN"),
            "pod_number": pod.get("pod_number") or inv.get("pod_number", "UNKNOWN"),
            "contract_id": contract["contract_id"] if contract else inv.get("contract_id", "UNKNOWN"),
            "carrier_id": cid,
            "carrier_name": contract["carrier_name"] if contract else inv.get("carrier_name", "UNKNOWN"),
            "origin": inv_orig["hub_code"],
            "destination": inv_dest["hub_code"],
            "mode": mode,
            "distance_km": bol.get("distance_km") or (lane_rate["distance_km"] if lane_rate else 0),
            "commodity": bol.get("commodity", "General Cargo"),
            "ship_date": bol.get("ship_date", ""),
            "invoice_date": inv.get("invoice_date", ""),
            "gate_in": pod.get("gate_in", ""),
            "gate_out": pod.get("gate_out", ""),
            "contract_base_inr": float(lane_rate["base_freight_inr"]) if lane_rate else 0.0,
            "billed_base_inr": float(inv.get("billed_base_inr") or 0.0),
            "contract_fsc_pct": float(lane_rate["fsc_index_pct"]) if lane_rate else 0.0,
            "billed_fsc_pct": float(inv.get("billed_fsc_pct") or 0.0),
            "billed_fsc_inr": float(inv.get("billed_fsc_inr") or 0.0),
            "bol_weight_kg": float(bol.get("bol_weight_kg") or 0.0),
            "billed_weight_kg": float(inv.get("billed_weight_kg") or 0.0),
            "bol_qty": int(bol.get("bol_qty") or 0),
            "pod_qty": int(pod.get("pod_qty") or 0),
            "pod_note": pod.get("pod_note", ""),
            "free_detention_hrs": float(lane_rate["free_detention_hrs"]) if lane_rate else 4.0,
            "actual_wait_hrs": float(pod.get("actual_wait_hrs") or 0.0),
            "expected_det_hrs": max(
                0.0,
                round(float(pod.get("actual_wait_hrs") or 0.0) - (float(lane_rate["free_detention_hrs"]) if lane_rate else 4.0), 2),
            ),
            "billed_det_hrs": float(inv.get("billed_det_hrs") or 0.0),
            "detention_rate_per_hr": float(lane_rate["detention_rate_per_hr_inr"]) if lane_rate else 850.0,
            "billed_det_inr": float(inv.get("billed_det_inr") or 0.0),
            "accessorial_code": inv.get("accessorial_code", "NONE"),
            "billed_accessorial_inr": float(inv.get("billed_accessorial_inr") or 0.0),
            "billed_total_inr": float(inv.get("billed_total_inr") or 0.0),
        }

        return {
            "matched": all(checks.values()),
            "match_confidence": overall_score,
            "checks": checks,
            "entity_resolution": {
                "carrier": inv_carrier,
                "origin": inv_orig,
                "destination": inv_dest,
            },
            "lane_key": lane_key,
            "merged_record": merged,
            "clauses": contract["clauses"] if contract else {},
            "allowed_accessorials": contract["allowed_accessorials"] if contract else {},
        }
