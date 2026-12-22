from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Document, DuplicateMatch, LineItem
from app.schemas import (
    BatchUploadResponse,
    DocumentDetailOut,
    DocumentStatusRequest,
    DocumentSummaryOut,
    DocumentUpdateRequest,
    DuplicateActionRequest,
    DuplicateMatchOut,
)
from app.services.demo_generator import generate_demo_pack
from app.services.processor import ingest_and_process_document, revalidate_document
from app.services.storage import delete_file_safely, resolve_preview_path, validate_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])

EDITABLE_HEADER_FIELDS = (
    "doc_type",
    "invoice_number",
    "invoice_date",
    "due_date",
    "vendor_name",
    "vendor_gstin",
    "buyer_name",
    "buyer_gstin",
    "place_of_supply",
    "po_reference",
    "payment_terms",
    "currency",
    "subtotal",
    "cgst",
    "sgst",
    "igst",
    "discount",
    "round_off",
    "grand_total",
    "reviewer_notes",
)


def _serialize_detail(db: Session, doc: Document) -> DocumentDetailOut:
    dup_outs: list[DuplicateMatchOut] = []
    for dm in doc.duplicate_matches:
        matched = db.query(Document).filter(Document.id == dm.matched_document_id).first()
        dup_outs.append(
            DuplicateMatchOut(
                id=dm.id,
                document_id=dm.document_id,
                matched_document_id=dm.matched_document_id,
                match_layer=dm.match_layer,
                similarity_score=dm.similarity_score,
                reason=dm.reason,
                resolved=dm.resolved,
                resolution=dm.resolution,
                matched_filename=matched.filename if matched else None,
                matched_invoice_number=matched.invoice_number if matched else None,
                matched_vendor_name=matched.vendor_name if matched else None,
                matched_vendor_gstin=matched.vendor_gstin if matched else None,
                matched_invoice_date=matched.invoice_date if matched else None,
                matched_grand_total=matched.grand_total if matched else None,
                matched_status=matched.status if matched else None,
            )
        )

    return DocumentDetailOut(
        id=doc.id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        file_hash=doc.file_hash,
        page_count=doc.page_count,
        status=doc.status,
        doc_route=doc.doc_route,
        ocr_engine=doc.ocr_engine,
        overall_confidence=doc.overall_confidence,
        raw_text=doc.raw_text,
        preprocessing_meta=doc.preprocessing_meta or {},
        field_confidences=doc.field_confidences or {},
        processing_logs=doc.processing_logs or [],
        has_original_preview=bool(doc.preview_original_paths),
        has_processed_preview=bool(doc.preview_processed_paths),
        processing_time_ms=doc.processing_time_ms,
        is_demo=doc.is_demo,
        demo_tag=doc.demo_tag,
        doc_type=doc.doc_type,
        invoice_number=doc.invoice_number,
        invoice_date=doc.invoice_date,
        due_date=doc.due_date,
        vendor_name=doc.vendor_name,
        vendor_gstin=doc.vendor_gstin,
        vendor_state=doc.vendor_state,
        buyer_name=doc.buyer_name,
        buyer_gstin=doc.buyer_gstin,
        buyer_state=doc.buyer_state,
        place_of_supply=doc.place_of_supply,
        po_reference=doc.po_reference,
        payment_terms=doc.payment_terms,
        currency=doc.currency,
        subtotal=doc.subtotal,
        cgst=doc.cgst,
        sgst=doc.sgst,
        igst=doc.igst,
        discount=doc.discount,
        round_off=doc.round_off,
        grand_total=doc.grand_total,
        pass_count=doc.pass_count,
        warning_count=doc.warning_count,
        fail_count=doc.fail_count,
        duplicate_of_id=doc.duplicate_of_id,
        duplicate_override=doc.duplicate_override,
        matched_po_id=doc.matched_po_id,
        reviewer_notes=doc.reviewer_notes,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        line_items=doc.line_items,
        validations=doc.validations,
        audit_logs=doc.audit_logs,
        duplicate_matches=dup_outs,
    )


def _get_doc_or_404(db: Session, doc_id: int) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document #{doc_id} not found.")
    return doc


@router.get("", response_model=list[DocumentSummaryOut])
def list_documents(
    status: Optional[str] = Query(default=None),
    doc_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Document)
    if status and status.upper() != "ALL":
        q = q.filter(Document.status == status.upper())
    if doc_type and doc_type.upper() != "ALL":
        q = q.filter(Document.doc_type == doc_type.upper())
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Document.filename.ilike(like),
                Document.invoice_number.ilike(like),
                Document.vendor_name.ilike(like),
                Document.vendor_gstin.ilike(like),
                Document.po_reference.ilike(like),
            )
        )
    return q.order_by(Document.created_at.desc(), Document.id.desc()).all()


@router.post("/upload", response_model=BatchUploadResponse)
async def upload_documents(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")
    if len(files) > settings.max_batch_files:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {settings.max_batch_files} files allowed per batch.",
        )

    processed_docs: list[DocumentDetailOut] = []
    errors: list[dict[str, str]] = []

    for f in files:
        try:
            raw = await f.read()
            safe_name, mime = validate_upload(f.filename or "document.pdf", f.content_type, raw)
            doc = ingest_and_process_document(db, safe_name, mime, raw)
            processed_docs.append(_serialize_detail(db, doc))
        except HTTPException as exc:
            errors.append({"filename": f.filename or "unknown", "error": str(exc.detail)})
        except Exception as exc:
            errors.append({"filename": f.filename or "unknown", "error": f"Processing failed: {exc}"})

    if not processed_docs and errors:
        raise HTTPException(status_code=400, detail=errors[0]["error"])

    return BatchUploadResponse(uploaded_count=len(processed_docs), documents=processed_docs, errors=errors)


@router.post("/demo-pack", response_model=BatchUploadResponse)
def load_demo_pack(reset_existing_demos: bool = Query(default=False), db: Session = Depends(get_db)):
    if reset_existing_demos:
        old_demos = db.query(Document).filter(Document.is_demo.is_(True)).all()
        for d in old_demos:
            delete_file_safely(settings.uploads_dir / d.stored_filename)
            for p in (d.preview_original_paths or []) + (d.preview_processed_paths or []):
                delete_file_safely(settings.previews_dir / p)
            db.delete(d)
        db.commit()

    # Check if already loaded
    existing_tags = {
        r[0] for r in db.query(Document.demo_tag).filter(Document.is_demo.is_(True), Document.demo_tag.isnot(None)).all()
    }
    samples = generate_demo_pack()
    created: list[DocumentDetailOut] = []
    for sample in samples:
        if not reset_existing_demos and sample.tag in existing_tags:
            continue
        doc = ingest_and_process_document(
            db=db,
            filename=sample.filename,
            mime_type=sample.mime_type,
            data=sample.content,
            is_demo=True,
            demo_tag=sample.tag,
            ocr_text_override=sample.ocr_text_override,
        )
        created.append(_serialize_detail(db, doc))

    if not created:
        # Return existing demo docs so UI can jump right in
        existing = db.query(Document).filter(Document.is_demo.is_(True)).order_by(Document.id.desc()).all()
        created = [_serialize_detail(db, d) for d in existing]

    return BatchUploadResponse(uploaded_count=len(created), documents=created, errors=[])


@router.get("/{doc_id}", response_model=DocumentDetailOut)
def get_document(doc_id: int, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    return _serialize_detail(db, doc)


@router.get("/{doc_id}/preview/{variant}")
def get_document_preview(doc_id: int, variant: str, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    if variant == "original":
        paths = doc.preview_original_paths or []
    elif variant == "processed":
        paths = doc.preview_processed_paths or doc.preview_original_paths or []
    else:
        raise HTTPException(status_code=400, detail="Variant must be 'original' or 'processed'.")

    if not paths:
        raise HTTPException(status_code=404, detail="No preview image available for this document.")

    target = resolve_preview_path(paths[0])
    if not target.exists():
        raise HTTPException(status_code=404, detail="Preview file not found on disk.")
    return FileResponse(path=str(target), media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.get("/{doc_id}/file")
def download_original_file(doc_id: int, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    target = (settings.uploads_dir / doc.stored_filename).resolve()
    if not str(target).startswith(str(settings.uploads_dir.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Stored file not found.")
    return FileResponse(path=str(target), media_type=doc.mime_type, filename=doc.filename)


@router.patch("/{doc_id}", response_model=DocumentDetailOut)
def update_document_fields(doc_id: int, payload: DocumentUpdateRequest, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    data = payload.model_dump(exclude_unset=True)
    actor = data.pop("actor", "reviewer")
    line_items_payload = data.pop("line_items", None)

    changed_any = False
    for field in EDITABLE_HEADER_FIELDS:
        if field not in data:
            continue
        old_val = getattr(doc, field)
        new_val = data[field]
        if isinstance(new_val, str) and field in ("vendor_gstin", "buyer_gstin"):
            new_val = new_val.strip().upper() or None
        elif isinstance(new_val, str):
            new_val = new_val.strip() if new_val.strip() != "" else None
        if old_val != new_val:
            setattr(doc, field, new_val)
            doc.audit_logs.append(
                AuditLog(
                    actor=actor,
                    action="FIELD_EDIT",
                    field_name=field,
                    old_value="" if old_val is None else str(old_val),
                    new_value="" if new_val is None else str(new_val),
                    note=f"Updated {field} during human review.",
                )
            )
            changed_any = True

    if line_items_payload is not None:
        old_count = len(doc.line_items)
        doc.line_items.clear()
        db.flush()
        for idx, item in enumerate(line_items_payload):
            qty = float(item.get("quantity") or 0.0)
            rate = float(item.get("unit_price") or 0.0)
            amt = float(item.get("line_amount") if item.get("line_amount") is not None else round(qty * rate, 2))
            doc.line_items.append(
                LineItem(
                    line_order=idx,
                    description=str(item.get("description") or "").strip(),
                    hsn_sac=(item.get("hsn_sac") or None),
                    quantity=qty,
                    unit_price=rate,
                    tax_percent=float(item.get("tax_percent") or 0.0),
                    line_amount=amt,
                    confidence=100.0,
                )
            )
        doc.audit_logs.append(
            AuditLog(
                actor=actor,
                action="LINE_EDIT",
                field_name="line_items",
                old_value=f"{old_count} item(s)",
                new_value=f"{len(line_items_payload)} item(s)",
                note="Reviewer edited line items table.",
            )
        )
        changed_any = True

    if changed_any:
        db.commit()
        db.refresh(doc)

    # Always run live re-validation & duplicate refresh so UI immediately reflects Pass/Fail flips
    doc = revalidate_document(db, doc, recompute_duplicates=True)
    return _serialize_detail(db, doc)


@router.post("/{doc_id}/status", response_model=DocumentDetailOut)
def update_document_status(doc_id: int, payload: DocumentStatusRequest, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    old_status = doc.status
    doc.status = payload.status
    doc.audit_logs.append(
        AuditLog(
            actor=payload.actor,
            action="STATUS_CHANGE",
            field_name="status",
            old_value=old_status,
            new_value=payload.status,
            note=payload.note or f"Status transitioned from {old_status} to {payload.status}.",
        )
    )
    db.commit()
    db.refresh(doc)
    return _serialize_detail(db, doc)


@router.post("/{doc_id}/duplicate-action", response_model=DocumentDetailOut)
def resolve_duplicate(doc_id: int, payload: DuplicateActionRequest, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    matches = db.query(DuplicateMatch).filter(DuplicateMatch.document_id == doc_id).all()
    if payload.action == "CONFIRM_DUPLICATE":
        for m in matches:
            m.resolved = True
            m.resolution = "CONFIRMED_DUPLICATE"
        doc.status = "DUPLICATE"
        doc.duplicate_override = False
        note = payload.note or "Reviewer confirmed document as duplicate."
    else:
        for m in matches:
            m.resolved = True
            m.resolution = "OVERRIDDEN"
        doc.duplicate_override = True
        doc.duplicate_of_id = None
        if doc.status == "DUPLICATE":
            doc.status = "NEEDS_REVIEW"
        note = payload.note or "Reviewer allowed duplicate override."

    doc.audit_logs.append(
        AuditLog(
            actor=payload.actor,
            action="DUPLICATE_ACTION",
            field_name="duplicate_status",
            old_value="FLAGGED",
            new_value=payload.action,
            note=note,
        )
    )
    db.commit()
    db.refresh(doc)
    doc = revalidate_document(db, doc, recompute_duplicates=False)
    if payload.action == "ALLOW_OVERRIDE" and doc.fail_count == 0:
        doc.status = "VERIFIED"
        db.commit()
        db.refresh(doc)
    return _serialize_detail(db, doc)


@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    delete_file_safely(settings.uploads_dir / doc.stored_filename)
    for p in (doc.preview_original_paths or []) + (doc.preview_processed_paths or []):
        delete_file_safely(settings.previews_dir / p)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": doc_id}
