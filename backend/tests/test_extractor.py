from app.services.extractor import extract_structured_fields
from app.services.gstin import make_valid_gstin


def test_extracts_header_totals_and_pipe_line_items():
    v_gstin = make_valid_gstin("29AABCT1332L1Z")
    b_gstin = make_valid_gstin("29AADCB2230M1Z")
    sample_text = f"""
    TAX INVOICE
    Vendor: TechNova Cloud Systems Pvt Ltd
    Vendor GSTIN: {v_gstin}
    Invoice No: INV-2026-500
    Invoice Date: 2026-12-15
    Due Date: 2027-01-14
    Buyer: Bangalore Retail LLP
    Buyer GSTIN: {b_gstin}
    Place of Supply: Karnataka (29)
    PO Reference: PO-2026-044
    Payment Terms: Net 30
    Cloud Server Hosting | 998315 | 2 | 15000.00 | 18 | 30000.00
    Subtotal: 30000.00
    CGST @ 9%: 2700.00
    SGST @ 9%: 2700.00
    Grand Total: 35400.00
    """
    extracted = extract_structured_fields(sample_text, base_ocr_confidence=94.0)
    assert extracted.doc_type == "INVOICE"
    assert extracted.invoice_number == "INV-2026-500"
    assert extracted.vendor_gstin == v_gstin
    assert extracted.buyer_gstin == b_gstin
    assert extracted.po_reference == "PO-2026-044"
    assert extracted.subtotal == 30000.0
    assert extracted.cgst == 2700.0
    assert extracted.sgst == 2700.0
    assert extracted.grand_total == 35400.0
    assert len(extracted.line_items) == 1
    assert extracted.line_items[0]["hsn_sac"] == "998315"
    assert extracted.line_items[0]["line_amount"] == 30000.0


def test_trims_adjacent_two_column_pdf_labels():
    sample_text = """
    TAX INVOICE
    SUPPLIER DETAILS BUYER & ORDER DETAILS
    Vendor: Apex Office Equipments Date: 2026-12-19
    Place of Supply: Karnataka (29) Due Date: 2027-01-03
    Payment Terms: Net 15 PO Reference: PO-2026-999
    """
    extracted = extract_structured_fields(sample_text, base_ocr_confidence=95.0)
    assert extracted.vendor_name == "Apex Office Equipments"
    assert extracted.buyer_name is None
    assert extracted.place_of_supply == "Karnataka (29)"
    assert extracted.payment_terms == "Net 15"
    assert extracted.po_reference == "PO-2026-999"
