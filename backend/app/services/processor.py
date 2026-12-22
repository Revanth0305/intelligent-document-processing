import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog, Document, DuplicateMatch, LineItem, ValidationResult
from app.services.ai_fallback import try_ai_structured_extraction
from app.services.duplicate_detector import detect_duplicates, normalize_key
from app.services.extractor import extract_structured_fields
from app.services.ocr_engine import process_document_ocr
from app.services.storage import compute_sha256, save_upload
from app.services.validator import run_validation_rules


def _doc_to_dict(doc: Document) -> dict[str, Any]:
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_hash": doc.file_hash,
        "doc_type": doc.doc_type,
        "invoice_number": doc.invoice_number,
        "invoice_date": doc.invoice_date,
        "due_date": doc.due_date,
        "vendor_name": doc.vendor_name,
        "vendor_gstin": doc.vendor_gstin,
        "buyer_name": doc.buyer_name,
        "buyer_gstin": doc.buyer_gstin,
        "place_of_supply": doc.place_of_supply,
        "po_reference": doc.po_reference,
        "payment_terms": doc.payment_terms,
        "currency": doc.currency,
        "subtotal": doc.subtotal,
        "cgst": doc.cgst,
        "sgst": doc.sgst,
        "igst": doc.igst,
        "discount": doc.discount,
        "round_off": doc.round_off,
        "grand_total": doc.grand_total,
        "overall_confidence": doc.overall_confidence,
        "status": doc.status,
    }


def _find_matching_po(db: Session, doc: Document) -> Document | None:
    if doc.doc_type != "INVOICE" or not doc.po_reference:
        return None
    target_key = normalize_key(doc.po_reference)
    if not target_key:
        return None
    pos = db.query(Document).filter(Document.doc_type == "PURCHASE_ORDER", Document.id != doc.id).all()
    for po in pos:
        if normalize_key(po.invoice_number) == target_key or normalize_key(po.po_reference) == target_key:
            return po
    return None


def revalidate_document(db: Session, doc: Document, recompute_duplicates: bool = True) -> Document:
    """Re-runs duplicate detection, PO matching, and all compliance rules on a Document and persists results."""
    existing_docs = db.query(Document).filter(Document.id != doc.id).all()
    existing_dicts = [_doc_to_dict(d) for d in existing_docs]
    cur_dict = _doc_to_dict(doc)

    # Refresh duplicate matches (preserve user overrides/confirmations)
    if recompute_duplicates:
        prev_resolutions = {
            dm.matched_document_id: (dm.resolved, dm.resolution) for dm in doc.duplicate_matches
        }
        dup_candidates = detect_duplicates(cur_dict, existing_dicts)
        doc.duplicate_matches.clear()
        db.flush()
        for cand in dup_candidates:
            resolved, resolution = prev_resolutions.get(cand.matched_document_id, (False, None))
            if doc.duplicate_override and resolution is None:
                resolved, resolution = True, "OVERRIDDEN"
            doc.duplicate_matches.append(
                DuplicateMatch(
                    matched_document_id=cand.matched_document_id,
                    match_layer=cand.match_layer,
                    similarity_score=cand.similarity_score,
                    reason=cand.reason,
                    resolved=resolved,
                    resolution=resolution,
                )
            )
        unresolved = [m for m in doc.duplicate_matches if not m.resolved]
        doc.duplicate_of_id = unresolved[0].matched_document_id if unresolved else None

    # Find matching PO
    matched_po = _find_matching_po(db, doc)
    doc.matched_po_id = matched_po.id if matched_po else None

    line_items_data = [
        {
            "description": li.description,
            "hsn_sac": li.hsn_sac,
            "quantity": li.quantity,
            "unit_price": li.unit_price,
            "tax_percent": li.tax_percent,
            "line_amount": li.line_amount,
        }
        for li in doc.line_items
    ]
    dup_dicts = [
        {
            "match_layer": dm.match_layer,
            "reason": dm.reason,
            "resolved": dm.resolved,
        }
        for dm in doc.duplicate_matches
    ]

    outcomes, states = run_validation_rules(
        doc_data=cur_dict,
        line_items=line_items_data,
        matched_po=_doc_to_dict(matched_po) if matched_po else None,
        duplicate_matches=dup_dicts,
    )

    doc.vendor_state = states.get("vendor_state")
    doc.buyer_state = states.get("buyer_state")

    doc.validations.clear()
    db.flush()
    pass_c = warn_c = fail_c = 0
    for o in outcomes:
        doc.validations.append(
            ValidationResult(
                rule_code=o.rule_code,
                category=o.category,
                severity=o.severity,
                field_name=o.field_name,
                title=o.title,
                message=o.message,
                hint=o.hint,
            )
        )
        if o.severity == "PASS":
            pass_c += 1
        elif o.severity == "WARNING":
            warn_c += 1
        else:
            fail_c += 1

    doc.pass_count = pass_c
    doc.warning_count = warn_c
    doc.fail_count = fail_c

    db.commit()
    db.refresh(doc)
    return doc


def ingest_and_process_document(
    db: Session,
    filename: str,
    mime_type: str,
    data: bytes,
    is_demo: bool = False,
    demo_tag: str | None = None,
    ocr_text_override: str | None = None,
) -> Document:
    """End-to-end IDP pipeline: persist file -> hybrid OCR/OpenCV -> extract -> optional AI -> validate -> dedup."""
    t0 = time.perf_counter()
    file_hash = compute_sha256(data)
    stored_name, file_path = save_upload(filename, data)
    doc_key = uuid.uuid4().hex[:12]

    ocr = process_document_ocr(
        file_path=file_path,
        doc_key=doc_key,
        mime_type=mime_type,
        demo_ocr_text_override=ocr_text_override,
    )
    logs = list(ocr.logs)

    extracted = extract_structured_fields(
        text=ocr.text,
        tables=ocr.tables,
        base_ocr_confidence=ocr.ocr_confidence if ocr.ocr_confidence > 0 else 45.0,
    )

    # Optional AI structured extraction fallback (only runs when API key + provider configured)
    ai_data, ai_log = try_ai_structured_extraction(ocr.text)
    if ai_log:
        logs.append(ai_log)
    if ai_data:
        for field in (
            "doc_type", "invoice_number", "invoice_date", "due_date", "vendor_name",
            "vendor_gstin", "buyer_name", "buyer_gstin", "place_of_supply",
            "po_reference", "payment_terms", "currency", "subtotal", "cgst",
            "sgst", "igst", "discount", "round_off", "grand_total",
        ):
            if getattr(extracted, field, None) in (None, "") and ai_data.get(field) is not None:
                setattr(extracted, field, ai_data[field])
        if not extracted.line_items and isinstance(ai_data.get("line_items"), list):
            extracted.line_items = [
                {
                    "line_order": idx,
                    "description": str(li.get("description") or ""),
                    "hsn_sac": li.get("hsn_sac"),
                    "quantity": float(li.get("quantity") or 1.0),
                    "unit_price": float(li.get("unit_price") or 0.0),
                    "tax_percent": float(li.get("tax_percent") or 0.0),
                    "line_amount": float(li.get("line_amount") or 0.0),
                    "confidence": 86.0,
                }
                for idx, li in enumerate(ai_data["line_items"])
                if isinstance(li, dict)
            ]

    # Compute overall confidence from OCR + extracted key fields
    key_confs = [
        v for k, v in extracted.field_confidences.items()
        if k in ("invoice_number", "invoice_date", "vendor_gstin", "subtotal", "grand_total")
    ]
    if ocr.ocr_confidence > 0 and key_confs:
        overall_conf = round(0.55 * ocr.ocr_confidence + 0.45 * (sum(key_confs) / len(key_confs)), 1)
    else:
        overall_conf = round(ocr.ocr_confidence or (sum(key_confs) / len(key_confs) if key_confs else 0.0), 1)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    doc = Document(
        filename=filename,
        stored_filename=stored_name,
        mime_type=mime_type,
        file_size_bytes=len(data),
        file_hash=file_hash,
        page_count=ocr.page_count,
        status="PROCESSING",
        doc_route=ocr.doc_route,
        ocr_engine=ocr.ocr_engine,
        overall_confidence=overall_conf,
        raw_text=ocr.text,
        preprocessing_meta=ocr.preprocessing_meta,
        field_confidences=extracted.field_confidences,
        processing_logs=logs,
        preview_original_paths=ocr.original_previews,
        preview_processed_paths=ocr.processed_previews,
        processing_time_ms=elapsed_ms,
        is_demo=is_demo,
        demo_tag=demo_tag,
        doc_type=extracted.doc_type,
        invoice_number=extracted.invoice_number,
        invoice_date=extracted.invoice_date,
        due_date=extracted.due_date,
        vendor_name=extracted.vendor_name,
        vendor_gstin=extracted.vendor_gstin,
        buyer_name=extracted.buyer_name,
        buyer_gstin=extracted.buyer_gstin,
        place_of_supply=extracted.place_of_supply,
        po_reference=extracted.po_reference,
        payment_terms=extracted.payment_terms,
        currency=extracted.currency,
        subtotal=extracted.subtotal,
        cgst=extracted.cgst,
        sgst=extracted.sgst,
        igst=extracted.igst,
        discount=extracted.discount,
        round_off=extracted.round_off,
        grand_total=extracted.grand_total,
    )

    for li in extracted.line_items:
        doc.line_items.append(
            LineItem(
                line_order=li.get("line_order", 0),
                description=li.get("description", ""),
                hsn_sac=li.get("hsn_sac"),
                quantity=float(li.get("quantity", 1.0)),
                unit_price=float(li.get("unit_price", 0.0)),
                tax_percent=float(li.get("tax_percent", 0.0)),
                line_amount=float(li.get("line_amount", 0.0)),
                confidence=float(li.get("confidence", overall_conf)),
            )
        )

    doc.audit_logs.append(
        AuditLog(
            actor="system",
            action="CREATED",
            note=f"Processed via {ocr.doc_route} ({ocr.ocr_engine}) in {elapsed_ms} ms.",
        )
    )

    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Run validation + dedup + PO matching
    doc = revalidate_document(db, doc, recompute_duplicates=True)

    # Auto-assign initial workflow status
    unresolved_dups = [m for m in doc.duplicate_matches if not m.resolved]
    if unresolved_dups:
        doc.status = "DUPLICATE"
    elif doc.fail_count == 0 and doc.overall_confidence >= 85.0:
        doc.status = "VERIFIED"
    else:
        doc.status = "NEEDS_REVIEW"

    db.commit()
    db.refresh(doc)
    return doc
