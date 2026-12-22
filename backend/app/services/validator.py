from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from rapidfuzz import fuzz

from app.config import settings
from app.services.gstin import validate_gstin

DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
    "%d, %b %Y",
    "%d %b, %Y",
    "%d/%m/%y",
    "%d-%m-%y",
)


@dataclass
class RuleOutcome:
    rule_code: str
    category: str  # GSTIN | MATH | DATE | DUPLICATE | PO_MATCH | QUALITY
    severity: str  # PASS | WARNING | FAIL
    field_name: str | None
    title: str
    message: str
    hint: str | None = None


def parse_flexible_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    s = raw.strip().replace(",", "")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt.replace(",", "")).date()
        except ValueError:
            continue
    return None


def run_validation_rules(
    doc_data: dict[str, Any],
    line_items: list[dict[str, Any]],
    matched_po: dict[str, Any] | None = None,
    duplicate_matches: list[dict[str, Any]] | None = None,
    today: date | None = None,
) -> tuple[list[RuleOutcome], dict[str, str | None]]:
    """
    Runs transparent Pass / Warning / Fail compliance rules:
      - Vendor & Buyer Indian GSTIN (format, state lookup, Mod-36 checksum, OCR hints)
      - Line item sum vs Subtotal
      - Tax split sanity (intrastate CGST+SGST vs interstate IGST)
      - Grand total math reconciliation
      - Date parsing, due >= invoice, future/stale flags
      - OCR quality / confidence threshold
      - Invoice <-> Purchase Order 3-way match (vendor + total variance)
      - Duplicate invoice alert
    Returns (list[RuleOutcome], {"vendor_state": ..., "buyer_state": ...}).
    """
    today = today or date.today()
    tol = settings.math_tolerance
    outcomes: list[RuleOutcome] = []

    # 1. Vendor GSTIN
    v_check = validate_gstin(doc_data.get("vendor_gstin"))
    if not doc_data.get("vendor_gstin"):
        outcomes.append(
            RuleOutcome(
                rule_code="VENDOR_GSTIN_MISSING",
                category="GSTIN",
                severity="FAIL",
                field_name="vendor_gstin",
                title="Vendor GSTIN Missing",
                message="No Vendor GSTIN was extracted from the document.",
                hint="Enter the 15-character supplier GSTIN shown in the invoice header.",
            )
        )
    elif v_check.is_valid:
        outcomes.append(
            RuleOutcome(
                rule_code="VENDOR_GSTIN_VALID",
                category="GSTIN",
                severity="PASS",
                field_name="vendor_gstin",
                title="Vendor GSTIN Verified",
                message=f"Mod-36 checksum passed • State {v_check.state_code} ({v_check.state_name}).",
            )
        )
    else:
        outcomes.append(
            RuleOutcome(
                rule_code="VENDOR_GSTIN_INVALID",
                category="GSTIN",
                severity="FAIL",
                field_name="vendor_gstin",
                title="Vendor GSTIN Check Failed",
                message=v_check.error_reason or "Invalid Vendor GSTIN.",
                hint=v_check.ocr_hint,
            )
        )

    # 2. Buyer GSTIN (warning if missing, fail if invalid format/checksum)
    b_raw = doc_data.get("buyer_gstin")
    b_check = validate_gstin(b_raw) if b_raw else None
    if not b_raw:
        outcomes.append(
            RuleOutcome(
                rule_code="BUYER_GSTIN_MISSING",
                category="GSTIN",
                severity="WARNING",
                field_name="buyer_gstin",
                title="Buyer GSTIN Not Present",
                message="Buyer GSTIN was not detected (acceptable only for B2C/unregistered buyers).",
                hint="Add Buyer GSTIN to verify intrastate vs. interstate GST rules.",
            )
        )
    elif b_check and b_check.is_valid:
        outcomes.append(
            RuleOutcome(
                rule_code="BUYER_GSTIN_VALID",
                category="GSTIN",
                severity="PASS",
                field_name="buyer_gstin",
                title="Buyer GSTIN Verified",
                message=f"Mod-36 checksum passed • State {b_check.state_code} ({b_check.state_name}).",
            )
        )
    elif b_check:
        outcomes.append(
            RuleOutcome(
                rule_code="BUYER_GSTIN_INVALID",
                category="GSTIN",
                severity="FAIL",
                field_name="buyer_gstin",
                title="Buyer GSTIN Check Failed",
                message=b_check.error_reason or "Invalid Buyer GSTIN.",
                hint=b_check.ocr_hint,
            )
        )

    # 3. Line items vs Subtotal
    subtotal = doc_data.get("subtotal")
    cgst = float(doc_data.get("cgst") or 0.0)
    sgst = float(doc_data.get("sgst") or 0.0)
    igst = float(doc_data.get("igst") or 0.0)
    discount = float(doc_data.get("discount") or 0.0)
    round_off = float(doc_data.get("round_off") or 0.0)
    grand_total = doc_data.get("grand_total")

    if line_items:
        bad_lines = []
        line_sum = 0.0
        for idx, item in enumerate(line_items):
            qty = float(item.get("quantity") or 0.0)
            rate = float(item.get("unit_price") or 0.0)
            amt = float(item.get("line_amount") or 0.0)
            expected_amt = round(qty * rate, 2)
            if abs(amt - expected_amt) > tol:
                bad_lines.append(f"Row {idx + 1} ({qty}×{rate:.2f}={expected_amt:.2f} vs {amt:.2f})")
            line_sum += amt
        line_sum = round(line_sum, 2)

        if bad_lines:
            outcomes.append(
                RuleOutcome(
                    rule_code="LINE_ITEM_MATH_FAIL",
                    category="MATH",
                    severity="WARNING",
                    field_name="line_items",
                    title="Line Item Calculation Variance",
                    message=f"Check qty × unit price: {', '.join(bad_lines[:3])}.",
                    hint="Verify OCR digits on quantity, unit price, or line total.",
                )
            )

        if subtotal is not None:
            diff = round(line_sum - float(subtotal), 2)
            if abs(diff) <= tol:
                outcomes.append(
                    RuleOutcome(
                        rule_code="SUBTOTAL_MATCH",
                        category="MATH",
                        severity="PASS",
                        field_name="subtotal",
                        title="Line Items Match Subtotal",
                        message=f"Sum of {len(line_items)} line item(s) (₹{line_sum:,.2f}) matches Subtotal (₹{float(subtotal):,.2f}).",
                    )
                )
            else:
                outcomes.append(
                    RuleOutcome(
                        rule_code="SUBTOTAL_MISMATCH",
                        category="MATH",
                        severity="FAIL",
                        field_name="subtotal",
                        title="Subtotal Mismatch",
                        message=f"Line items sum to ₹{line_sum:,.2f}, but Subtotal is ₹{float(subtotal):,.2f} (variance ₹{diff:+,.2f}).",
                        hint=f"Allowed tolerance is ±₹{tol:.2f}. Review missing rows or OCR misreads.",
                    )
                )
    elif subtotal is not None:
        outcomes.append(
            RuleOutcome(
                rule_code="LINE_ITEMS_EMPTY",
                category="MATH",
                severity="WARNING",
                field_name="line_items",
                title="No Line Items Extracted",
                message="Could not detect itemized rows automatically; verify manually if needed.",
            )
        )

    # 4. Tax Split Sanity (intrastate CGST+SGST vs interstate IGST)
    if v_check.state_code and b_check and b_check.state_code:
        is_intrastate = v_check.state_code == b_check.state_code
        if is_intrastate:
            if igst > 0.01:
                outcomes.append(
                    RuleOutcome(
                        rule_code="TAX_SPLIT_MISMATCH",
                        category="GSTIN",
                        severity="FAIL",
                        field_name="igst",
                        title="Intrastate Supply Uses IGST",
                        message=(
                            f"Both Vendor & Buyer are in {v_check.state_name} ({v_check.state_code}), "
                            f"but IGST of ₹{igst:,.2f} is charged instead of CGST + SGST."
                        ),
                        hint="Intrastate transactions require equal CGST + SGST.",
                    )
                )
            elif abs(cgst - sgst) > tol:
                outcomes.append(
                    RuleOutcome(
                        rule_code="CGST_SGST_UNEQUAL",
                        category="MATH",
                        severity="FAIL",
                        field_name="cgst",
                        title="CGST and SGST Unequal",
                        message=f"CGST (₹{cgst:,.2f}) does not equal SGST (₹{sgst:,.2f}) for intrastate supply.",
                    )
                )
            elif cgst > 0 or sgst > 0:
                outcomes.append(
                    RuleOutcome(
                        rule_code="TAX_SPLIT_VALID",
                        category="GSTIN",
                        severity="PASS",
                        field_name="cgst",
                        title="Intrastate Tax Split Valid",
                        message=f"{v_check.state_name} → {b_check.state_name}: CGST (₹{cgst:,.2f}) + SGST (₹{sgst:,.2f}).",
                    )
                )
        else:
            if (cgst > 0.01 or sgst > 0.01) and igst <= 0.01:
                outcomes.append(
                    RuleOutcome(
                        rule_code="TAX_SPLIT_MISMATCH",
                        category="GSTIN",
                        severity="FAIL",
                        field_name="igst",
                        title="Interstate Supply Uses CGST/SGST",
                        message=(
                            f"Vendor is in {v_check.state_name} ({v_check.state_code}) and Buyer is in "
                            f"{b_check.state_name} ({b_check.state_code}), which requires IGST."
                        ),
                        hint="Interstate transactions must charge IGST instead of CGST + SGST.",
                    )
                )
            elif igst > 0:
                outcomes.append(
                    RuleOutcome(
                        rule_code="TAX_SPLIT_VALID",
                        category="GSTIN",
                        severity="PASS",
                        field_name="igst",
                        title="Interstate Tax Split Valid",
                        message=f"{v_check.state_name} → {b_check.state_name}: IGST (₹{igst:,.2f}).",
                    )
                )

    # 5. Grand Total Reconciliation
    if subtotal is not None and grand_total is not None:
        expected_total = round(float(subtotal) + cgst + sgst + igst - discount + round_off, 2)
        diff = round(float(grand_total) - expected_total, 2)
        if abs(diff) <= tol:
            outcomes.append(
                RuleOutcome(
                    rule_code="GRAND_TOTAL_MATCH",
                    category="MATH",
                    severity="PASS",
                    field_name="grand_total",
                    title="Grand Total Verified",
                    message=(
                        f"Subtotal (₹{float(subtotal):,.2f}) + GST (₹{cgst + sgst + igst:,.2f})"
                        f"{f' − Disc (₹{discount:,.2f})' if discount else ''}"
                        f"{f' + Round-off (₹{round_off:+.2f})' if round_off else ''} "
                        f"= ₹{expected_total:,.2f} (doc: ₹{float(grand_total):,.2f})."
                    ),
                )
            )
        else:
            outcomes.append(
                RuleOutcome(
                    rule_code="GRAND_TOTAL_MISMATCH",
                    category="MATH",
                    severity="FAIL",
                    field_name="grand_total",
                    title="Grand Total Math Mismatch",
                    message=(
                        f"Calculated total is ₹{expected_total:,.2f}, but document shows ₹{float(grand_total):,.2f} "
                        f"(variance ₹{diff:+,.2f})."
                    ),
                    hint="Check CGST/SGST/IGST, discount, round-off, or tampered grand total.",
                )
            )
    else:
        outcomes.append(
            RuleOutcome(
                rule_code="TOTALS_INCOMPLETE",
                category="MATH",
                severity="FAIL",
                field_name="grand_total",
                title="Missing Financial Totals",
                message="Subtotal or Grand Total is missing and cannot be reconciled.",
            )
        )

    # 6. Date Logic Checks
    inv_date = parse_flexible_date(doc_data.get("invoice_date"))
    due_date = parse_flexible_date(doc_data.get("due_date"))

    if not doc_data.get("invoice_date"):
        outcomes.append(
            RuleOutcome(
                rule_code="INVOICE_DATE_MISSING",
                category="DATE",
                severity="WARNING",
                field_name="invoice_date",
                title="Document Date Missing",
                message="Could not find an Invoice/PO Date.",
            )
        )
    elif not inv_date:
        outcomes.append(
            RuleOutcome(
                rule_code="INVOICE_DATE_INVALID",
                category="DATE",
                severity="FAIL",
                field_name="invoice_date",
                title="Unparseable Document Date",
                message=f"Could not parse '{doc_data.get('invoice_date')}'. Use DD/MM/YYYY, DD-MMM-YYYY, or YYYY-MM-DD.",
            )
        )
    else:
        age_days = (today - inv_date).days
        if age_days < 0:
            outcomes.append(
                RuleOutcome(
                    rule_code="FUTURE_DATE",
                    category="DATE",
                    severity="WARNING",
                    field_name="invoice_date",
                    title="Future-Dated Document",
                    message=f"Document date {inv_date.isoformat()} is {abs(age_days)} day(s) in the future.",
                )
            )
        elif age_days > settings.stale_days_threshold:
            outcomes.append(
                RuleOutcome(
                    rule_code="STALE_DOCUMENT",
                    category="DATE",
                    severity="WARNING",
                    field_name="invoice_date",
                    title="Stale Document (>180 Days)",
                    message=f"Document date {inv_date.isoformat()} is {age_days} days old.",
                    hint="Confirm this is not an overdue duplicate or wrongly parsed year.",
                )
            )
        else:
            outcomes.append(
                RuleOutcome(
                    rule_code="DATE_VALID",
                    category="DATE",
                    severity="PASS",
                    field_name="invoice_date",
                    title="Document Date Valid",
                    message=f"Parsed date: {inv_date.isoformat()} ({age_days} day(s) ago).",
                )
            )

    if doc_data.get("due_date") and due_date and inv_date:
        if due_date < inv_date:
            outcomes.append(
                RuleOutcome(
                    rule_code="DUE_BEFORE_INVOICE",
                    category="DATE",
                    severity="FAIL",
                    field_name="due_date",
                    title="Due Date Before Invoice Date",
                    message=f"Due date ({due_date.isoformat()}) precedes document date ({inv_date.isoformat()}).",
                )
            )
        else:
            outcomes.append(
                RuleOutcome(
                    rule_code="DUE_DATE_VALID",
                    category="DATE",
                    severity="PASS",
                    field_name="due_date",
                    title="Due Date Consistent",
                    message=f"Due date {due_date.isoformat()} is {(due_date - inv_date).days} day(s) after invoice date.",
                )
            )

    # 7. OCR Confidence Quality Check
    overall_conf = float(doc_data.get("overall_confidence") or 0.0)
    if overall_conf >= 85.0:
        outcomes.append(
            RuleOutcome(
                rule_code="OCR_CONFIDENCE_HIGH",
                category="QUALITY",
                severity="PASS",
                field_name=None,
                title="High Extraction Confidence",
                message=f"Average confidence {overall_conf:.1f}% (High ≥ 85%).",
            )
        )
    elif overall_conf >= 60.0:
        outcomes.append(
            RuleOutcome(
                rule_code="OCR_CONFIDENCE_MEDIUM",
                category="QUALITY",
                severity="WARNING",
                field_name=None,
                title="Medium Extraction Confidence",
                message=f"Average confidence {overall_conf:.1f}% — double-check scanned digits carefully.",
            )
        )
    else:
        outcomes.append(
            RuleOutcome(
                rule_code="OCR_CONFIDENCE_LOW",
                category="QUALITY",
                severity="FAIL",
                field_name=None,
                title="Low OCR Confidence",
                message=f"Average confidence {overall_conf:.1f}% (< 60%). Manual verification required.",
            )
        )

    # 8. Invoice <-> PO Reference Matching
    if doc_data.get("doc_type") == "INVOICE" and doc_data.get("po_reference"):
        if matched_po:
            po_num = matched_po.get("invoice_number") or doc_data.get("po_reference")
            po_vendor = (matched_po.get("vendor_name") or "").strip()
            inv_vendor = (doc_data.get("vendor_name") or "").strip()
            vendor_sim = fuzz.token_set_ratio(po_vendor.lower(), inv_vendor.lower()) if (po_vendor and inv_vendor) else 0
            gstin_match = (
                (matched_po.get("vendor_gstin") or "").upper() == (doc_data.get("vendor_gstin") or "").upper()
                if (matched_po.get("vendor_gstin") and doc_data.get("vendor_gstin"))
                else False
            )
            po_total = float(matched_po.get("grand_total") or 0.0)
            inv_total = float(grand_total or 0.0)
            amt_var = round(inv_total - po_total, 2)
            amt_pct = abs(amt_var) / po_total * 100.0 if po_total > 0 else 0.0

            if (gstin_match or vendor_sim >= 75) and abs(amt_var) <= max(tol, po_total * 0.01):
                outcomes.append(
                    RuleOutcome(
                        rule_code="PO_MATCH_PASS",
                        category="PO_MATCH",
                        severity="PASS",
                        field_name="po_reference",
                        title=f"PO Matched ({po_num})",
                        message=(
                            f"Vendor matches '{po_vendor}' and total variance is "
                            f"₹{amt_var:+,.2f} ({amt_pct:.2f}%) vs PO ₹{po_total:,.2f}."
                        ),
                    )
                )
            elif not (gstin_match or vendor_sim >= 75):
                outcomes.append(
                    RuleOutcome(
                        rule_code="PO_VENDOR_MISMATCH",
                        category="PO_MATCH",
                        severity="FAIL",
                        field_name="po_reference",
                        title=f"PO Vendor Mismatch ({po_num})",
                        message=f"Invoice vendor '{inv_vendor}' does not match PO vendor '{po_vendor}'.",
                    )
                )
            else:
                outcomes.append(
                    RuleOutcome(
                        rule_code="PO_AMOUNT_VARIANCE",
                        category="PO_MATCH",
                        severity="WARNING",
                        field_name="po_reference",
                        title=f"PO Amount Variance ({po_num})",
                        message=(
                            f"Invoice ₹{inv_total:,.2f} vs PO ₹{po_total:,.2f} "
                            f"(variance ₹{amt_var:+,.2f}, {amt_pct:.2f}%)."
                        ),
                        hint="Review price or quantity differences before approving payment.",
                    )
                )
        else:
            outcomes.append(
                RuleOutcome(
                    rule_code="PO_REF_NOT_FOUND",
                    category="PO_MATCH",
                    severity="WARNING",
                    field_name="po_reference",
                    title="Referenced PO Not in System",
                    message=f"PO reference '{doc_data.get('po_reference')}' is not uploaded yet — upload it to enable 3-way match.",
                )
            )

    # 9. Duplicate Check Summary Rule
    unresolved_dups = [d for d in (duplicate_matches or []) if not d.get("resolved")]
    if unresolved_dups:
        top = unresolved_dups[0]
        outcomes.append(
            RuleOutcome(
                rule_code=f"DUPLICATE_{top['match_layer']}",
                category="DUPLICATE",
                severity="FAIL",
                field_name="invoice_number",
                title="Potential Duplicate Detected",
                message=f"[{top['match_layer']}] {top['reason']}",
                hint="Inspect side-by-side comparison and Confirm Duplicate or Allow Override.",
            )
        )

    return outcomes, {
        "vendor_state": v_check.state_name,
        "buyer_state": b_check.state_name if b_check else None,
    }
