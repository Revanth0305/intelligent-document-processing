from datetime import date, timedelta

from app.services.gstin import make_valid_gstin
from app.services.validator import parse_flexible_date, run_validation_rules


def test_flexible_date_parsing():
    assert parse_flexible_date("2026-12-20") == date(2026, 12, 20)
    assert parse_flexible_date("20/12/2026") == date(2026, 12, 20)
    assert parse_flexible_date("20-Dec-2026") == date(2026, 12, 20)
    assert parse_flexible_date("not-a-date") is None


def test_clean_intrastate_invoice_passes_all():
    today = date(2026, 12, 22)
    ka_v = make_valid_gstin("29AABCT1332L1Z")
    ka_b = make_valid_gstin("29AADCB2230M1Z")
    doc = {
        "doc_type": "INVOICE",
        "vendor_name": "TechNova Pvt Ltd",
        "vendor_gstin": ka_v,
        "buyer_gstin": ka_b,
        "invoice_date": (today - timedelta(days=5)).isoformat(),
        "due_date": (today + timedelta(days=25)).isoformat(),
        "subtotal": 10000.0,
        "cgst": 900.0,
        "sgst": 900.0,
        "igst": 0.0,
        "grand_total": 11800.0,
        "overall_confidence": 96.0,
        "po_reference": "PO-101",
    }
    items = [{"quantity": 2, "unit_price": 5000.0, "line_amount": 10000.0}]
    po = {"invoice_number": "PO-101", "vendor_name": "TechNova Pvt Ltd", "vendor_gstin": ka_v, "grand_total": 11800.0}

    rules, states = run_validation_rules(doc, items, matched_po=po, today=today)
    assert states["vendor_state"] == "Karnataka"
    assert all(r.severity != "FAIL" for r in rules)
    assert any(r.rule_code == "PO_MATCH_PASS" for r in rules)


def test_interstate_igst_mismatch_and_math_fail():
    today = date(2026, 12, 22)
    mh_v = make_valid_gstin("27AAACR5055K1Z")
    ka_b = make_valid_gstin("29AADCB2230M1Z")
    doc = {
        "doc_type": "INVOICE",
        "vendor_gstin": mh_v,
        "buyer_gstin": ka_b,
        "invoice_date": today.isoformat(),
        "due_date": (today - timedelta(days=2)).isoformat(),  # invalid: due before invoice
        "subtotal": 10000.0,
        "cgst": 900.0,  # invalid for interstate
        "sgst": 900.0,
        "igst": 0.0,
        "grand_total": 15000.0,  # invalid math
        "overall_confidence": 75.0,
    }
    rules, _ = run_validation_rules(doc, [], today=today)
    codes = {r.rule_code for r in rules}
    assert "TAX_SPLIT_MISMATCH" in codes
    assert "GRAND_TOTAL_MISMATCH" in codes
    assert "DUE_BEFORE_INVOICE" in codes


def test_stale_document_warning():
    today = date(2026, 12, 22)
    doc = {
        "vendor_gstin": make_valid_gstin("29AABCT1332L1Z"),
        "invoice_date": (today - timedelta(days=240)).isoformat(),
        "subtotal": 100.0,
        "grand_total": 100.0,
        "overall_confidence": 90.0,
    }
    rules, _ = run_validation_rules(doc, [], today=today)
    assert any(r.rule_code == "STALE_DOCUMENT" for r in rules)
