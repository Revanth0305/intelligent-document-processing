import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExtractedDocument:
    doc_type: str = "INVOICE"
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    vendor_name: str | None = None
    vendor_gstin: str | None = None
    buyer_name: str | None = None
    buyer_gstin: str | None = None
    place_of_supply: str | None = None
    po_reference: str | None = None
    payment_terms: str | None = None
    currency: str = "INR"
    subtotal: float | None = None
    cgst: float | None = None
    sgst: float | None = None
    igst: float | None = None
    discount: float | None = None
    round_off: float | None = None
    grand_total: float | None = None
    line_items: list[dict[str, Any]] = field(default_factory=list)
    field_confidences: dict[str, float] = field(default_factory=dict)


GSTIN_CANDIDATE_RE = re.compile(r"\b([0-9]{2}[A-Z0-9]{10}[A-Z0-9]{1}[A-Z0-9]{1}[A-Z0-9]{1})\b")
DATE_TOKEN = r"(\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{1,2}[-\s][A-Za-z]{3,9}[-\s,]*\d{4})"


def _parse_amount(raw: str | None) -> float | None:
    if raw is None:
        return None
    cleaned = raw.replace(",", "").replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "").strip()
    cleaned = cleaned.replace(" ", "")
    if not cleaned:
        return None
    m = re.search(r"-?\d+(?:\.\d{1,2})?", cleaned)
    if not m:
        return None
    try:
        return round(float(m.group(0)), 2)
    except ValueError:
        return None


def _search_first(text: str, patterns: list[str], flags: int = re.IGNORECASE | re.MULTILINE) -> str | None:
    for pat in patterns:
        m = re.search(pat, text, flags)
        if m:
            val = m.group(1).strip(" :#\t\r\n")
            if val:
                return val
    return None


def _extract_gstins(text: str) -> tuple[str | None, str | None]:
    vendor_gstin = _search_first(
        text,
        [
            r"(?:Vendor|Supplier|Seller)\s*GSTIN\s*[:#-]?\s*([0-9A-Z]{15})",
            r"GSTIN\s*(?:\(Vendor\)|\(Supplier\))?\s*[:#-]?\s*([0-9A-Z]{15})",
        ],
    )
    buyer_gstin = _search_first(
        text,
        [
            r"(?:Buyer|Customer|Bill\s*To|Recipient)\s*GSTIN\s*[:#-]?\s*([0-9A-Z]{15})",
        ],
    )

    all_found: list[str] = []
    for m in GSTIN_CANDIDATE_RE.finditer(text.upper()):
        cand = m.group(1)
        # Filter obvious pure numbers or invoice codes; GSTINs have digits+letters and length 15
        if len(cand) == 15 and cand[:2].isdigit() and any(ch.isalpha() for ch in cand):
            if cand not in all_found:
                all_found.append(cand)

    if not vendor_gstin and all_found:
        vendor_gstin = all_found[0]
    if not buyer_gstin:
        for cand in all_found:
            if cand != vendor_gstin:
                buyer_gstin = cand
                break

    return (vendor_gstin.upper() if vendor_gstin else None, buyer_gstin.upper() if buyer_gstin else None)


def _extract_line_items_from_tables(tables: list[list[list[str | None]]], base_conf: float) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for table in tables:
        if not table or len(table) < 2:
            continue
        header_row = " ".join((c or "").lower() for c in table[0])
        if not any(k in header_row for k in ("desc", "item", "particular", "service", "product")):
            continue

        # Map column indices loosely
        cols = [(c or "").lower().strip() for c in table[0]]
        idx_desc = next((i for i, c in enumerate(cols) if any(k in c for k in ("desc", "item", "particular", "product"))), 0)
        idx_hsn = next((i for i, c in enumerate(cols) if "hsn" in c or "sac" in c), -1)
        idx_qty = next((i for i, c in enumerate(cols) if "qty" in c or "quant" in c), -1)
        idx_rate = next((i for i, c in enumerate(cols) if any(k in c for k in ("rate", "unit", "price"))), -1)
        idx_tax = next((i for i, c in enumerate(cols) if "tax" in c or "gst" in c), -1)
        idx_amt = next((i for i, c in enumerate(cols) if any(k in c for k in ("amount", "total", "value"))), -1)

        for row in table[1:]:
            cells = [(c or "").replace("\n", " ").strip() for c in row]
            if not any(cells):
                continue
            desc = cells[idx_desc] if idx_desc < len(cells) else ""
            if not desc or any(k in desc.lower() for k in ("subtotal", "grand total", "total amount", "cgst", "sgst", "igst")):
                continue
            qty = _parse_amount(cells[idx_qty]) if 0 <= idx_qty < len(cells) else 1.0
            rate = _parse_amount(cells[idx_rate]) if 0 <= idx_rate < len(cells) else 0.0
            tax = _parse_amount(cells[idx_tax]) if 0 <= idx_tax < len(cells) else 0.0
            amt = _parse_amount(cells[idx_amt]) if 0 <= idx_amt < len(cells) else None
            if qty is None:
                qty = 1.0
            if rate is None:
                rate = 0.0
            if tax is None:
                tax = 0.0
            if amt is None:
                amt = round(qty * rate, 2)
            hsn = cells[idx_hsn].strip() if 0 <= idx_hsn < len(cells) and cells[idx_hsn].strip() else None

            items.append(
                {
                    "line_order": len(items),
                    "description": desc[:500],
                    "hsn_sac": hsn,
                    "quantity": qty,
                    "unit_price": rate,
                    "tax_percent": tax,
                    "line_amount": amt,
                    "confidence": round(base_conf, 1),
                }
            )
    return items


def _extract_line_items_from_text(text: str, base_conf: float) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    # Pattern: Description | optional HSN (4-8 digits) | Qty | Unit Price | optional Tax% | Amount
    line_re = re.compile(
        r"^(?P<desc>[A-Za-z][A-Za-z0-9\s\-&/().,]{2,65}?)\s+"
        r"(?:(?P<hsn>\d{4,8})\s+)?"
        r"(?P<qty>\d+(?:\.\d{1,2})?)\s+"
        r"(?:[₹Rs.\s]*)(?P<rate>\d[\d,]*\.\d{2})\s+"
        r"(?:(?P<tax>\d{1,2}(?:\.\d{1,2})?)\s*%?\s+)?"
        r"(?:[₹Rs.\s]*)(?P<amt>\d[\d,]*\.\d{2})\s*$"
    )
    skip_words = ("subtotal", "sub total", "taxable", "grand total", "total", "cgst", "sgst", "igst", "discount", "round off")
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or any(line.lower().startswith(w) for w in skip_words):
            continue
        # Handle pipe-delimited format if present
        if "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) >= 4 and not parts[0].lower().startswith(("description", "item")):
                desc = parts[0]
                if any(w in desc.lower() for w in skip_words):
                    continue
                nums = [_parse_amount(p) for p in parts[1:]]
                if len(parts) >= 6:
                    hsn = parts[1] if re.fullmatch(r"\d{4,8}", parts[1]) else None
                    qty = nums[1] if nums[1] is not None else 1.0
                    rate = nums[2] if nums[2] is not None else 0.0
                    tax = nums[3] if nums[3] is not None else 0.0
                    amt = nums[4] if nums[4] is not None else round(qty * rate, 2)
                else:
                    hsn = parts[1] if len(parts) >= 5 and re.fullmatch(r"\d{4,8}", parts[1]) else None
                    qty = nums[-3] if len(nums) >= 3 and nums[-3] is not None else 1.0
                    rate = nums[-2] if len(nums) >= 2 and nums[-2] is not None else 0.0
                    tax = 0.0
                    amt = nums[-1] if nums[-1] is not None else round(qty * rate, 2)
                items.append(
                    {
                        "line_order": len(items),
                        "description": desc,
                        "hsn_sac": hsn,
                        "quantity": qty,
                        "unit_price": rate,
                        "tax_percent": tax,
                        "line_amount": amt,
                        "confidence": round(max(50.0, base_conf - 3.0), 1),
                    }
                )
                continue

        m = line_re.match(line)
        if m:
            desc = m.group("desc").strip(" |-")
            if any(w in desc.lower() for w in skip_words):
                continue
            qty = _parse_amount(m.group("qty")) or 1.0
            rate = _parse_amount(m.group("rate")) or 0.0
            tax = _parse_amount(m.group("tax")) or 0.0
            amt = _parse_amount(m.group("amt")) or round(qty * rate, 2)
            items.append(
                {
                    "line_order": len(items),
                    "description": desc,
                    "hsn_sac": m.group("hsn"),
                    "quantity": qty,
                    "unit_price": rate,
                    "tax_percent": tax,
                    "line_amount": amt,
                    "confidence": round(max(45.0, base_conf - 5.0), 1),
                }
            )
    return items


def _trim_adjacent_label(value: str | None, stop_tokens: tuple[str, ...]) -> str | None:
    if not value:
        return None
    cleaned = value.split("\n")[0].strip(" ,:-")
    for token in stop_tokens:
        m = re.search(rf"\s+{token}\b.*$", cleaned, re.IGNORECASE)
        if m:
            cleaned = cleaned[: m.start()].strip(" ,:-")
    return cleaned or None


def extract_structured_fields(
    text: str,
    tables: list[list[list[str | None]]] | None = None,
    base_ocr_confidence: float = 90.0,
) -> ExtractedDocument:
    """
    Deterministic offline layout + regex extractor for Indian GST invoices & purchase orders.
    Populates header fields, totals, line items, and per-field confidence scores.
    """
    doc = ExtractedDocument()
    text_norm = text or ""

    def conf(boost: float = 0.0) -> float:
        return round(max(10.0, min(99.0, base_ocr_confidence + boost)), 1)

    # Document type detection
    if re.search(r"\bPURCHASE\s+ORDER\b", text_norm[:500], re.IGNORECASE) and not re.search(
        r"\bTAX\s+INVOICE\b", text_norm[:300], re.IGNORECASE
    ):
        doc.doc_type = "PURCHASE_ORDER"
    else:
        doc.doc_type = "INVOICE"
    doc.field_confidences["doc_type"] = conf(1.0)

    # Invoice / PO Number
    if doc.doc_type == "PURCHASE_ORDER":
        doc.invoice_number = _search_first(
            text_norm,
            [
                r"(?:PO|Purchase\s*Order)\s*(?:No\.?|Number|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
                r"Document\s*(?:No\.?|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
            ],
        )
    else:
        doc.invoice_number = _search_first(
            text_norm,
            [
                r"(?:Invoice|Inv)\s*(?:No\.?|Number|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
                r"Bill\s*(?:No\.?|Number|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
            ],
        )
    doc.field_confidences["invoice_number"] = conf(0.0) if doc.invoice_number else 0.0

    # Dates
    doc.invoice_date = _search_first(
        text_norm,
        [
            rf"(?:Invoice|PO|Order|Document)\s*Date\s*[:#-]?\s*{DATE_TOKEN}",
            rf"\bDate\s*[:#-]?\s*{DATE_TOKEN}",
        ],
    )
    doc.field_confidences["invoice_date"] = conf(-1.0) if doc.invoice_date else 0.0

    doc.due_date = _search_first(
        text_norm,
        [
            rf"(?:Due\s*Date|Delivery\s*Date|Valid\s*Until)\s*[:#-]?\s*{DATE_TOKEN}",
        ],
    )
    doc.field_confidences["due_date"] = conf(-2.0) if doc.due_date else 0.0

    # Vendor & Buyer Names
    doc.vendor_name = _search_first(
        text_norm,
        [
            r"(?:Vendor|Supplier|Seller|From)\s*[:#-]\s*([A-Za-z0-9&.,'()\- ]{3,80})",
        ],
    )
    if not doc.vendor_name:
        for ln in text_norm.splitlines()[:8]:
            clean = ln.strip()
            if (
                len(clean) >= 4
                and not any(k in clean.upper() for k in ("TAX INVOICE", "INVOICE", "PURCHASE ORDER", "GSTIN", "PAGE ", "SUPPLIER DETAILS", "BUYER"))
            ):
                doc.vendor_name = clean[:120]
                break
    doc.vendor_name = _trim_adjacent_label(
        doc.vendor_name,
        ("Date", "Invoice\\s*No", "PO\\s*No", "Buyer", "GSTIN", "Due\\s*Date", "Delivery", "Order", "Bill\\s*To"),
    )
    doc.field_confidences["vendor_name"] = conf(-1.5) if doc.vendor_name else 0.0

    doc.buyer_name = _search_first(
        text_norm,
        [
            r"(?:Buyer|Bill\s*To|Customer|Ship\s*To)\s*[:#-]\s*([A-Za-z0-9&.,'()\- ]{3,80})",
        ],
    )
    doc.buyer_name = _trim_adjacent_label(
        doc.buyer_name,
        ("Due\\s*Date", "Delivery", "PO\\s*Ref(?:erence)?", "Purchase\\s*Order", "Buyer\\s*GSTIN", "GSTIN", "Date", "Payment", "Place\\s*of"),
    )
    if doc.buyer_name and doc.buyer_name.upper().startswith(("& ORDER", "ORDER DETAILS", "DETAILS")):
        doc.buyer_name = None
    doc.field_confidences["buyer_name"] = conf(-2.0) if doc.buyer_name else 0.0

    # GSTINs
    vendor_gstin, buyer_gstin = _extract_gstins(text_norm)
    doc.vendor_gstin = vendor_gstin
    doc.buyer_gstin = buyer_gstin
    doc.field_confidences["vendor_gstin"] = conf(-2.0) if vendor_gstin else 0.0
    doc.field_confidences["buyer_gstin"] = conf(-2.0) if buyer_gstin else 0.0

    # Place of supply, PO reference, payment terms
    doc.place_of_supply = _search_first(
        text_norm,
        [r"Place\s*of\s*Supply\s*[:#-]\s*([A-Za-z0-9\s()\-]{2,50})"],
    )
    doc.place_of_supply = _trim_adjacent_label(
        doc.place_of_supply,
        ("Due\\s*Date", "Delivery", "PO\\s*Ref(?:erence)?", "Payment", "Buyer", "Date", "GSTIN"),
    )
    doc.field_confidences["place_of_supply"] = conf(-3.0) if doc.place_of_supply else 0.0

    if doc.doc_type == "INVOICE":
        doc.po_reference = _search_first(
            text_norm,
            [
                r"PO\s*(?:Ref(?:erence)?\.?|No\.?|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
                r"Purchase\s*Order\s*(?:Ref(?:erence)?\.?|No\.?|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,30})",
            ],
        )
    else:
        doc.po_reference = doc.invoice_number
    doc.field_confidences["po_reference"] = conf(-2.0) if doc.po_reference else 0.0

    doc.payment_terms = _search_first(
        text_norm,
        [r"Payment\s*Terms\s*[:#-]\s*([A-Za-z0-9\s\-]{2,40})"],
    )
    doc.payment_terms = _trim_adjacent_label(
        doc.payment_terms,
        ("PO\\s*Ref(?:erence)?", "Purchase\\s*Order", "Due\\s*Date", "Delivery", "Buyer", "Place\\s*of", "GSTIN", "Date"),
    )

    # Currency
    if re.search(r"\bUSD\b|\$", text_norm):
        doc.currency = "USD"
    elif re.search(r"\bEUR\b|€", text_norm):
        doc.currency = "EUR"
    else:
        doc.currency = "INR"

    # Monetary Totals
    amt_pat = r"(?:INR|Rs\.?|₹)?\s*([\d,]+\.\d{2}|[\d,]+)"
    doc.subtotal = _parse_amount(
        _search_first(
            text_norm,
            [
                rf"(?:Subtotal|Sub\s*Total|Taxable\s*(?:Value|Amount))\s*[:#-]?\s*{amt_pat}",
            ],
        )
    )
    doc.cgst = _parse_amount(_search_first(text_norm, [rf"CGST(?:\s*@?\s*[\d.]+%?)?\s*[:#-]?\s*{amt_pat}"]))
    doc.sgst = _parse_amount(_search_first(text_norm, [rf"SGST(?:\s*@?\s*[\d.]+%?)?\s*[:#-]?\s*{amt_pat}"]))
    doc.igst = _parse_amount(_search_first(text_norm, [rf"IGST(?:\s*@?\s*[\d.]+%?)?\s*[:#-]?\s*{amt_pat}"]))
    doc.discount = _parse_amount(_search_first(text_norm, [rf"Discount\s*[:#-]?\s*-?\s*{amt_pat}"]))
    doc.round_off = _parse_amount(_search_first(text_norm, [rf"Round\s*[- ]?Off\s*[:#-]?\s*(-?\s*(?:INR|Rs\.?|₹)?\s*[\d,]+\.\d{{2}}|-?[\d.]+)"]))
    doc.grand_total = _parse_amount(
        _search_first(
            text_norm,
            [
                rf"Grand\s*Total\s*[:#-]?\s*{amt_pat}",
                rf"Total\s*(?:Invoice\s*)?(?:Amount|Value|Payable)\s*[:#-]?\s*{amt_pat}",
                rf"Net\s*Payable\s*[:#-]?\s*{amt_pat}",
            ],
        )
    )

    for field_name in ("subtotal", "cgst", "sgst", "igst", "discount", "round_off", "grand_total"):
        val = getattr(doc, field_name)
        doc.field_confidences[field_name] = conf(-1.0) if val is not None else 0.0

    # Line items (prefer PDF table extraction when available)
    if tables:
        doc.line_items = _extract_line_items_from_tables(tables, base_ocr_confidence)
    if not doc.line_items:
        doc.line_items = _extract_line_items_from_text(text_norm, base_ocr_confidence)

    # Clean trailing commas/newlines from names
    if doc.vendor_name:
        doc.vendor_name = doc.vendor_name.split("\n")[0].strip(" ,")
    if doc.buyer_name:
        doc.buyer_name = doc.buyer_name.split("\n")[0].strip(" ,")
    if doc.place_of_supply:
        doc.place_of_supply = doc.place_of_supply.split("\n")[0].strip(" ,")
    if doc.payment_terms:
        doc.payment_terms = doc.payment_terms.split("\n")[0].strip(" ,")

    return doc
