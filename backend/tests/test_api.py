from io import BytesIO
from openpyxl import load_workbook


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "opencv_version" in body


def test_demo_pack_end_to_end_and_live_revalidation(client):
    # Load all 5 demo documents
    resp = client.post("/api/documents/demo-pack")
    assert resp.status_code == 200
    data = resp.json()
    assert data["uploaded_count"] == 5

    docs = client.get("/api/documents").json()
    assert len(docs) == 5

    by_tag = {d["demo_tag"]: d for d in docs}
    assert by_tag["clean_gst"]["status"] == "VERIFIED"
    assert by_tag["clean_gst"]["matched_po_id"] == by_tag["po_match"]["id"]
    assert by_tag["tampered_error"]["fail_count"] >= 2
    assert by_tag["fuzzy_duplicate"]["status"] == "DUPLICATE"
    assert by_tag["fuzzy_duplicate"]["duplicate_of_id"] == by_tag["clean_gst"]["id"]

    # Check Before/After preview images for scanned skewed PNG
    scanned_id = by_tag["scanned_skewed"]["id"]
    prev_orig = client.get(f"/api/documents/{scanned_id}/preview/original")
    prev_proc = client.get(f"/api/documents/{scanned_id}/preview/processed")
    assert prev_orig.status_code == 200
    assert prev_proc.status_code == 200
    assert prev_orig.headers["content-type"] == "image/png"

    # Human-in-the-loop edit flips tampered invoice math rule
    err_id = by_tag["tampered_error"]["id"]
    patched = client.patch(
        f"/api/documents/{err_id}",
        json={"cgst": 3150.0, "sgst": 3150.0, "igst": 0.0, "grand_total": 41300.0},
    )
    assert patched.status_code == 200
    p_body = patched.json()
    assert any(r["rule_code"] == "GRAND_TOTAL_MATCH" for r in p_body["validations"])
    assert any(r["action"] == "FIELD_EDIT" for r in p_body["audit_logs"])

    # Duplicate override workflow
    dup_id = by_tag["fuzzy_duplicate"]["id"]
    dup_res = client.post(
        f"/api/documents/{dup_id}/duplicate-action",
        json={"action": "ALLOW_OVERRIDE", "note": "Legitimate re-issue"},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["duplicate_override"] is True

    # Dashboard metrics
    metrics = client.get("/api/dashboard/metrics")
    assert metrics.status_code == 200
    m = metrics.json()
    assert m["total_processed"] == 5
    assert len(m["vendor_spend"]) >= 1

    # Excel 4-sheet export
    xlsx_resp = client.get("/api/exports/excel?scope=all")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(BytesIO(xlsx_resp.content))
    assert wb.sheetnames == ["Summary & KPIs", "Documents", "Line Items", "Exceptions & Duplicates"]


def test_upload_rejects_bad_extension(client):
    resp = client.post(
        "/api/documents/upload",
        files=[("files", ("malware.exe", b"MZ1234", "application/octet-stream"))],
    )
    assert resp.status_code == 400
