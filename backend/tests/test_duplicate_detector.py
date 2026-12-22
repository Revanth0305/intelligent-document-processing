from app.services.duplicate_detector import detect_duplicates
from app.services.gstin import make_valid_gstin


def _base_doc(**overrides):
    d = {
        "id": 1,
        "filename": "inv_01.pdf",
        "file_hash": "aaa111",
        "doc_type": "INVOICE",
        "vendor_name": "TechNova Cloud Pvt Ltd",
        "vendor_gstin": make_valid_gstin("29AABCT1332L1Z"),
        "invoice_number": "INV-2026-0101",
        "invoice_date": "2026-12-10",
        "grand_total": 59000.0,
        "status": "VERIFIED",
    }
    d.update(overrides)
    return d


def test_layer1_exact_file_hash():
    existing = [_base_doc(id=1, file_hash="deadbeef")]
    current = _base_doc(id=2, file_hash="deadbeef", invoice_number="DIFFERENT-99")
    dups = detect_duplicates(current, existing)
    assert len(dups) == 1
    assert dups[0].match_layer == "FILE_HASH"
    assert dups[0].similarity_score == 100.0


def test_layer2_exact_business_key_ignores_dashes_and_case():
    existing = [_base_doc(id=1, file_hash="h1", invoice_number="INV-2026-0101")]
    current = _base_doc(id=2, file_hash="h2", invoice_number="inv 2026/0101")
    dups = detect_duplicates(current, existing)
    assert len(dups) == 1
    assert dups[0].match_layer == "BUSINESS_KEY"


def test_layer3_fuzzy_near_duplicate_catches_ocr_noise():
    existing = [_base_doc(id=1, file_hash="h1", invoice_number="INV-2026-0101", grand_total=59000.0, invoice_date="2026-12-10")]
    current = _base_doc(
        id=2,
        file_hash="h2",
        invoice_number="INV-2026-O101",  # letter O vs zero 0
        grand_total=59000.50,            # within ±1%
        invoice_date="2026-12-12",       # within ±7 days
    )
    dups = detect_duplicates(current, existing)
    assert len(dups) == 1
    assert dups[0].match_layer == "FUZZY_NEAR"
    assert dups[0].similarity_score >= 90.0


def test_different_invoice_is_not_flagged():
    existing = [_base_doc(id=1, file_hash="h1", invoice_number="INV-2026-0101", grand_total=59000.0)]
    current = _base_doc(id=2, file_hash="h2", invoice_number="INV-2026-0999", grand_total=12000.0)
    assert detect_duplicates(current, existing) == []
