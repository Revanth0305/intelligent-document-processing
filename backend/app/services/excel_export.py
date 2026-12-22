import io
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.models import Document

NAVY = "0F172A"
SLATE_HEADER = "1E293B"
ACCENT = "2563EB"
LIGHT_BG = "F8FAFC"
PASS_BG = "DCFCE7"
PASS_FG = "166534"
WARN_BG = "FEF3C7"
WARN_FG = "92400E"
FAIL_BG = "FEE2E2"
FAIL_FG = "991B1B"
BORDER_COLOR = "CBD5E1"

thin_border = Border(
    left=Side(style="thin", color=BORDER_COLOR),
    right=Side(style="thin", color=BORDER_COLOR),
    top=Side(style="thin", color=BORDER_COLOR),
    bottom=Side(style="thin", color=BORDER_COLOR),
)


def _style_header_row(ws, row_idx: int, col_count: int) -> None:
    fill = PatternFill(start_color=SLATE_HEADER, end_color=SLATE_HEADER, fill_type="solid")
    font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[row_idx].height = 24


def _auto_width(ws, min_w: int = 12, max_w: int = 44) -> None:
    for col_idx in range(1, ws.max_column + 1):
        letter = get_column_letter(col_idx)
        longest = 0
        for row in range(1, ws.max_row + 1):
            val = ws.cell(row=row, column=col_idx).value
            if val is None:
                continue
            longest = max(longest, len(str(val)))
        ws.column_dimensions[letter].width = max(min_w, min(max_w, longest + 3))


def _apply_status_style(cell, status: str) -> None:
    s = (status or "").upper()
    if s in ("VERIFIED", "PASS"):
        cell.fill = PatternFill("solid", fgColor=PASS_BG)
        cell.font = Font(bold=True, color=PASS_FG)
    elif s in ("NEEDS_REVIEW", "WARNING"):
        cell.fill = PatternFill("solid", fgColor=WARN_BG)
        cell.font = Font(bold=True, color=WARN_FG)
    elif s in ("DUPLICATE", "REJECTED", "FAIL"):
        cell.fill = PatternFill("solid", fgColor=FAIL_BG)
        cell.font = Font(bold=True, color=FAIL_FG)


def build_excel_workbook(documents: Iterable[Document], scope_label: str = "Verified") -> bytes:
    docs = list(documents)
    wb = Workbook()

    # ---------- Sheet 1: Summary & KPIs ----------
    ws_sum = wb.active
    ws_sum.title = "Summary & KPIs"
    ws_sum.merge_cells("A1:D1")
    title = ws_sum["A1"]
    title.value = f"DocuVerify IDP — Compliance & Accounting Export ({scope_label})"
    title.font = Font(size=15, bold=True, color="FFFFFF")
    title.fill = PatternFill("solid", fgColor=NAVY)
    title.alignment = Alignment(horizontal="left", vertical="center")
    ws_sum.row_dimensions[1].height = 34

    total_docs = len(docs)
    verified = [d for d in docs if d.status == "VERIFIED"]
    needs_review = [d for d in docs if d.status == "NEEDS_REVIEW"]
    duplicates = [d for d in docs if d.status == "DUPLICATE"]
    rejected = [d for d in docs if d.status == "REJECTED"]

    sum_cgst = sum(float(d.cgst or 0) for d in docs)
    sum_sgst = sum(float(d.sgst or 0) for d in docs)
    sum_igst = sum(float(d.igst or 0) for d in docs)
    sum_subtotal = sum(float(d.subtotal or 0) for d in docs)
    sum_grand = sum(float(d.grand_total or 0) for d in docs)
    unique_vendors = len({(d.vendor_gstin or d.vendor_name or "").strip().upper() for d in docs if d.vendor_gstin or d.vendor_name})

    kpis = [
        ("Total Documents Exported", total_docs, "#,##0"),
        ("Unique Vendors", unique_vendors, "#,##0"),
        ("Verified Documents", len(verified), "#,##0"),
        ("Needs Review", len(needs_review), "#,##0"),
        ("Duplicates Blocked", len(duplicates), "#,##0"),
        ("Rejected", len(rejected), "#,##0"),
        ("Total Taxable Subtotal (₹)", sum_subtotal, "₹#,##0.00"),
        ("Total CGST (₹)", sum_cgst, "₹#,##0.00"),
        ("Total SGST (₹)", sum_sgst, "₹#,##0.00"),
        ("Total IGST (₹)", sum_igst, "₹#,##0.00"),
        ("Total GST (₹)", sum_cgst + sum_sgst + sum_igst, "₹#,##0.00"),
        ("Total Grand Value (₹)", sum_grand, "₹#,##0.00"),
    ]

    ws_sum.append([])
    ws_sum.append(["Metric", "Value", "Notes", ""])
    _style_header_row(ws_sum, 3, 4)

    for idx, (label, val, num_fmt) in enumerate(kpis, start=4):
        c1 = ws_sum.cell(row=idx, column=1, value=label)
        c2 = ws_sum.cell(row=idx, column=2, value=val)
        c3 = ws_sum.cell(row=idx, column=3, value=scope_label)
        c4 = ws_sum.cell(row=idx, column=4, value="")
        c1.font = Font(bold=True)
        c2.number_format = num_fmt
        c2.alignment = Alignment(horizontal="right")
        bg = LIGHT_BG if idx % 2 == 0 else "FFFFFF"
        for c in (c1, c2, c3, c4):
            c.border = thin_border
            c.fill = PatternFill("solid", fgColor=bg)

    ws_sum.freeze_panes = "A4"
    _auto_width(ws_sum, min_w=18, max_w=40)

    # ---------- Sheet 2: Verified Invoices / POs ----------
    ws_docs = wb.create_sheet("Documents")
    headers_docs = [
        "Doc ID",
        "Type",
        "Status",
        "Invoice / PO #",
        "Date",
        "Due Date",
        "Vendor Name",
        "Vendor GSTIN",
        "Vendor State",
        "Buyer GSTIN",
        "Buyer State",
        "PO Ref",
        "Currency",
        "Subtotal",
        "CGST",
        "SGST",
        "IGST",
        "Discount",
        "Round-Off",
        "Grand Total",
        "Route",
        "Confidence %",
        "Pass",
        "Warn",
        "Fail",
        "Filename",
    ]
    ws_docs.append(headers_docs)
    _style_header_row(ws_docs, 1, len(headers_docs))

    for r_idx, d in enumerate(docs, start=2):
        row = [
            d.id,
            d.doc_type,
            d.status,
            d.invoice_number or "",
            d.invoice_date or "",
            d.due_date or "",
            d.vendor_name or "",
            d.vendor_gstin or "",
            d.vendor_state or "",
            d.buyer_gstin or "",
            d.buyer_state or "",
            d.po_reference or "",
            d.currency,
            float(d.subtotal or 0),
            float(d.cgst or 0),
            float(d.sgst or 0),
            float(d.igst or 0),
            float(d.discount or 0),
            float(d.round_off or 0),
            float(d.grand_total or 0),
            d.doc_route,
            round(float(d.overall_confidence or 0), 1),
            d.pass_count,
            d.warning_count,
            d.fail_count,
            d.filename,
        ]
        ws_docs.append(row)
        for c_idx in range(1, len(row) + 1):
            cell = ws_docs.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if c_idx in (14, 15, 16, 17, 18, 19, 20):
                cell.number_format = "₹#,##0.00"
            elif c_idx == 22:
                cell.number_format = "0.0"
        _apply_status_style(ws_docs.cell(row=r_idx, column=3), d.status)

    ws_docs.freeze_panes = "A2"
    ws_docs.auto_filter.ref = f"A1:{get_column_letter(len(headers_docs))}{max(1, len(docs) + 1)}"
    _auto_width(ws_docs, min_w=11, max_w=34)

    # ---------- Sheet 3: Line Items ----------
    ws_items = wb.create_sheet("Line Items")
    headers_items = [
        "Doc ID",
        "Invoice / PO #",
        "Vendor",
        "Line #",
        "Description",
        "HSN / SAC",
        "Qty",
        "Unit Price",
        "Tax %",
        "Line Amount",
        "Confidence %",
    ]
    ws_items.append(headers_items)
    _style_header_row(ws_items, 1, len(headers_items))

    li_row = 2
    for d in docs:
        for idx, item in enumerate(d.line_items, start=1):
            ws_items.append(
                [
                    d.id,
                    d.invoice_number or "",
                    d.vendor_name or "",
                    idx,
                    item.description,
                    item.hsn_sac or "",
                    float(item.quantity),
                    float(item.unit_price),
                    float(item.tax_percent),
                    float(item.line_amount),
                    round(float(item.confidence), 1),
                ]
            )
            for c_idx in range(1, len(headers_items) + 1):
                cell = ws_items.cell(row=li_row, column=c_idx)
                cell.border = thin_border
                if c_idx in (8, 10):
                    cell.number_format = "₹#,##0.00"
            li_row += 1

    ws_items.freeze_panes = "A2"
    _auto_width(ws_items, min_w=10, max_w=42)

    # ---------- Sheet 4: Exceptions & Duplicates Log ----------
    ws_exc = wb.create_sheet("Exceptions & Duplicates")
    headers_exc = [
        "Doc ID",
        "Invoice / PO #",
        "Status",
        "Type",
        "Severity / Layer",
        "Rule / Match Code",
        "Message",
        "Hint / Resolution",
    ]
    ws_exc.append(headers_exc)
    _style_header_row(ws_exc, 1, len(headers_exc))

    ex_row = 2
    for d in docs:
        for v in d.validations:
            if v.severity in ("FAIL", "WARNING"):
                ws_exc.append(
                    [
                        d.id,
                        d.invoice_number or "",
                        d.status,
                        "RULE",
                        v.severity,
                        v.rule_code,
                        v.message,
                        v.hint or "",
                    ]
                )
                for c_idx in range(1, len(headers_exc) + 1):
                    ws_exc.cell(row=ex_row, column=c_idx).border = thin_border
                _apply_status_style(ws_exc.cell(row=ex_row, column=5), v.severity)
                ex_row += 1
        for dup in d.duplicate_matches:
            ws_exc.append(
                [
                    d.id,
                    d.invoice_number or "",
                    d.status,
                    "DUPLICATE",
                    dup.match_layer,
                    f"MATCH_DOC_{dup.matched_document_id}",
                    dup.reason,
                    dup.resolution or "OPEN",
                ]
            )
            for c_idx in range(1, len(headers_exc) + 1):
                ws_exc.cell(row=ex_row, column=c_idx).border = thin_border
            ex_row += 1

    ws_exc.freeze_panes = "A2"
    _auto_width(ws_exc, min_w=12, max_w=54)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
