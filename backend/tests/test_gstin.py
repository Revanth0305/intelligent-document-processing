from app.services.gstin import compute_gstin_checksum, make_valid_gstin, validate_gstin


def test_valid_karnataka_gstin():
    g = make_valid_gstin("29AABCT1332L1Z")
    res = validate_gstin(g)
    assert res.is_valid is True
    assert res.state_code == "29"
    assert res.state_name == "Karnataka"
    assert res.expected_checksum == res.actual_checksum


def test_invalid_checksum_returns_error_and_hint():
    valid = make_valid_gstin("29AABCT1332L1Z")
    wrong_char = "0" if valid[14] != "0" else "1"
    bad = valid[:14] + wrong_char
    res = validate_gstin(bad)
    assert res.is_valid is False
    assert "checksum" in (res.error_reason or "").lower()
    assert res.state_name == "Karnataka"
    assert res.ocr_hint is not None


def test_ocr_confusion_hint_suggests_exact_fix():
    # Construct a GSTIN whose check digit is '0', then swap to 'O'
    base = "29AABCT1332L1Z"
    chk = compute_gstin_checksum(base)
    # Find a base where checksum is '0', '1', '5', '8', or '2'
    found = None
    for digit in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        cand = f"29AABCT1332L{digit}Z"
        c = compute_gstin_checksum(cand)
        if c == "0":
            found = cand + "O"
            expected = cand + "0"
            break
    assert found is not None
    res = validate_gstin(found)
    assert res.is_valid is False
    assert expected in (res.ocr_hint or "")


def test_invalid_state_code():
    bad = make_valid_gstin("95AABCT1332L1Z")
    res = validate_gstin(bad)
    assert res.is_valid is False
    assert "state code" in (res.error_reason or "").lower()


def test_missing_and_wrong_length():
    assert validate_gstin("").is_valid is False
    assert validate_gstin("29AABCT").is_valid is False
