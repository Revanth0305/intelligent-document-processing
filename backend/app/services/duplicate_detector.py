import re
from dataclasses import dataclass
from typing import Any

from rapidfuzz import fuzz

from app.config import settings
from app.services.validator import parse_flexible_date


@dataclass
class DuplicateCandidate:
    matched_document_id: int
    match_layer: str  # FILE_HASH | BUSINESS_KEY | FUZZY_NEAR
    similarity_score: float
    reason: str


def normalize_key(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _normalize_ocr_lookalikes(value: str) -> str:
    """Fold common OCR character confusions so INV-001 vs INV-O01 scores ~100."""
    table = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})
    return normalize_key(value).translate(table)


def detect_duplicates(
    current_doc: dict[str, Any],
    existing_docs: list[dict[str, Any]],
) -> list[DuplicateCandidate]:
    """
    3-layer duplicate invoice detector:
      Layer 1: Exact File Hash (SHA-256)
      Layer 2: Exact Business Key (Vendor GSTIN + normalized Invoice/PO #)
      Layer 3: Near-Duplicate / Fuzzy Match (same Vendor/GSTIN + total ±1% + date ±7d + similar invoice #)
    """
    candidates: list[DuplicateCandidate] = []
    seen_ids: set[int] = set()

    cur_id = current_doc.get("id")
    cur_hash = (current_doc.get("file_hash") or "").strip().lower()
    cur_gstin = normalize_key(current_doc.get("vendor_gstin"))
    cur_vendor = (current_doc.get("vendor_name") or "").strip().lower()
    cur_inv = normalize_key(current_doc.get("invoice_number"))
    cur_inv_folded = _normalize_ocr_lookalikes(current_doc.get("invoice_number") or "")
    cur_total = current_doc.get("grand_total")
    cur_date = parse_flexible_date(current_doc.get("invoice_date"))
    cur_type = (current_doc.get("doc_type") or "INVOICE").upper()

    for other in existing_docs:
        other_id = other.get("id")
        if other_id is None or other_id == cur_id or other.get("status") == "REJECTED":
            continue
        if other_id in seen_ids:
            continue

        # Layer 1: Exact SHA-256 file hash
        other_hash = (other.get("file_hash") or "").strip().lower()
        if cur_hash and other_hash and cur_hash == other_hash:
            candidates.append(
                DuplicateCandidate(
                    matched_document_id=other_id,
                    match_layer="FILE_HASH",
                    similarity_score=100.0,
                    reason=f"Identical file bytes (SHA-256) match document #{other_id} ({other.get('filename')}).",
                )
            )
            seen_ids.add(other_id)
            continue

        # Only compare invoice vs invoice (or PO vs PO) for business/fuzzy layers
        if (other.get("doc_type") or "INVOICE").upper() != cur_type:
            continue

        other_gstin = normalize_key(other.get("vendor_gstin"))
        other_vendor = (other.get("vendor_name") or "").strip().lower()
        other_inv = normalize_key(other.get("invoice_number"))
        other_inv_folded = _normalize_ocr_lookalikes(other.get("invoice_number") or "")

        # Layer 2: Exact Business Key
        if cur_gstin and other_gstin and cur_inv and other_inv:
            if cur_gstin == other_gstin and cur_inv == other_inv:
                candidates.append(
                    DuplicateCandidate(
                        matched_document_id=other_id,
                        match_layer="BUSINESS_KEY",
                        similarity_score=99.0,
                        reason=(
                            f"Exact Vendor GSTIN ({cur_gstin}) + normalized Invoice # ({current_doc.get('invoice_number')}) "
                            f"matches document #{other_id}."
                        ),
                    )
                )
                seen_ids.add(other_id)
                continue

        # Layer 3: Near-Duplicate / Fuzzy Match
        vendor_match = False
        if cur_gstin and other_gstin:
            vendor_match = cur_gstin == other_gstin or fuzz.ratio(cur_gstin, other_gstin) >= 86
        if not vendor_match and cur_vendor and other_vendor:
            vendor_match = fuzz.token_set_ratio(cur_vendor, other_vendor) >= 82

        if not vendor_match:
            continue

        other_total = other.get("grand_total")
        total_close = False
        if cur_total is not None and other_total is not None and float(other_total) > 0:
            pct_diff = abs(float(cur_total) - float(other_total)) / float(other_total)
            total_close = pct_diff <= 0.01

        other_date = parse_flexible_date(other.get("invoice_date"))
        date_close = True
        if cur_date and other_date:
            date_close = abs((cur_date - other_date).days) <= 7

        inv_sim = 0.0
        if cur_inv and other_inv:
            raw_sim = fuzz.ratio(cur_inv, other_inv)
            fold_sim = fuzz.ratio(cur_inv_folded, other_inv_folded)
            inv_sim = max(raw_sim, fold_sim)

        if total_close and date_close and inv_sim >= settings.fuzzy_dup_threshold:
            score = round(min(98.0, 0.65 * inv_sim + 35.0), 1)
            candidates.append(
                DuplicateCandidate(
                    matched_document_id=other_id,
                    match_layer="FUZZY_NEAR",
                    similarity_score=score,
                    reason=(
                        f"Near-duplicate of #{other_id} ({other.get('invoice_number')}): "
                        f"matching vendor, amount ₹{float(other_total):,.2f} (±1%), "
                        f"invoice # similarity {inv_sim:.0f}% (catches OCR noise like O↔0 / I↔1)."
                    ),
                )
            )
            seen_ids.add(other_id)

    candidates.sort(key=lambda c: c.similarity_score, reverse=True)
    return candidates
