import csv
import io
import json
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document
from app.services.excel_export import build_excel_workbook

router = APIRouter(prefix="/api/exports", tags=["exports"])


def _query_docs(db: Session, scope: str, status: Optional[str] = None) -> list[Document]:
    q = db.query(Document)
    if scope.lower() == "verified":
        q = q.filter(Document.status == "VERIFIED")
    elif status and status.upper() != "ALL":
        q = q.filter(Document.status == status.upper())
    return q.order_by(Document.id.asc()).all()


@router.get("/excel")
def export_excel(
    scope: str = Query(default="all", pattern="^(verified|all)$"),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    docs = _query_docs(db, scope, status)
    label = "Verified Only" if scope == "verified" else "All Documents"
    xlsx_bytes = build_excel_workbook(docs, scope_label=label)
    filename = f"docuverify_{scope}_export.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/csv")
def export_csv(
    scope: str = Query(default="all", pattern="^(verified|all)$"),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    docs = _query_docs(db, scope, status)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id", "doc_type", "status", "invoice_number", "invoice_date", "due_date",
            "vendor_name", "vendor_gstin", "vendor_state", "buyer_gstin", "buyer_state",
            "po_reference", "currency", "subtotal", "cgst", "sgst", "igst", "discount",
            "round_off", "grand_total", "doc_route", "overall_confidence", "pass_count",
            "warning_count", "fail_count", "filename",
        ]
    )
    for d in docs:
        writer.writerow(
            [
                d.id, d.doc_type, d.status, d.invoice_number or "", d.invoice_date or "", d.due_date or "",
                d.vendor_name or "", d.vendor_gstin or "", d.vendor_state or "", d.buyer_gstin or "",
                d.buyer_state or "", d.po_reference or "", d.currency, d.subtotal or 0, d.cgst or 0,
                d.sgst or 0, d.igst or 0, d.discount or 0, d.round_off or 0, d.grand_total or 0,
                d.doc_route, d.overall_confidence, d.pass_count, d.warning_count, d.fail_count, d.filename,
            ]
        )
    filename = f"docuverify_{scope}_export.csv"
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/json")
def export_json(
    scope: str = Query(default="all", pattern="^(verified|all)$"),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    docs = _query_docs(db, scope, status)
    payload = [
        {
            "id": d.id,
            "filename": d.filename,
            "doc_type": d.doc_type,
            "status": d.status,
            "invoice_number": d.invoice_number,
            "invoice_date": d.invoice_date,
            "due_date": d.due_date,
            "vendor_name": d.vendor_name,
            "vendor_gstin": d.vendor_gstin,
            "vendor_state": d.vendor_state,
            "buyer_gstin": d.buyer_gstin,
            "buyer_state": d.buyer_state,
            "po_reference": d.po_reference,
            "currency": d.currency,
            "subtotal": d.subtotal,
            "cgst": d.cgst,
            "sgst": d.sgst,
            "igst": d.igst,
            "discount": d.discount,
            "round_off": d.round_off,
            "grand_total": d.grand_total,
            "doc_route": d.doc_route,
            "ocr_engine": d.ocr_engine,
            "overall_confidence": d.overall_confidence,
            "line_items": [
                {
                    "description": li.description,
                    "hsn_sac": li.hsn_sac,
                    "quantity": li.quantity,
                    "unit_price": li.unit_price,
                    "tax_percent": li.tax_percent,
                    "line_amount": li.line_amount,
                }
                for li in d.line_items
            ],
            "validations": [
                {
                    "rule_code": v.rule_code,
                    "category": v.category,
                    "severity": v.severity,
                    "title": v.title,
                    "message": v.message,
                }
                for v in d.validations
            ],
        }
        for d in docs
    ]
    filename = f"docuverify_{scope}_export.json"
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
