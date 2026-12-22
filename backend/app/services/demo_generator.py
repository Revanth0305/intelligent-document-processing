import io
from dataclasses import dataclass
from datetime import date, timedelta

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

from app.services.gstin import make_valid_gstin


@dataclass
class DemoSample:
    tag: str
    filename: str
    mime_type: str
    content: bytes
    ocr_text_override: str | None = None


def _build_pdf_bytes(
    title: str,
    vendor_name: str,
    vendor_gstin: str,
    buyer_name: str,
    buyer_gstin: str,
    doc_label: str,
    doc_number: str,
    doc_date: str,
    due_label: str,
    due_date: str,
    place_of_supply: str,
    po_ref: str | None,
    payment_terms: str,
    items: list[tuple[str, str, str, str, str, str]],
    subtotal: str,
    cgst: str | None,
    sgst: str | None,
    igst: str | None,
    round_off: str | None,
    grand_total: str,
) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    # Header bar
    c.setFillColor(colors.HexColor("#0F172A"))
    c.rect(0, height - 34 * mm, width, 34 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(18 * mm, height - 16 * mm, title)
    c.setFont("Helvetica", 10)
    c.drawString(18 * mm, height - 24 * mm, f"Vendor: {vendor_name}")
    c.drawRightString(width - 18 * mm, height - 16 * mm, f"{doc_label}: {doc_number}")
    c.drawRightString(width - 18 * mm, height - 24 * mm, f"Date: {doc_date}")

    # Meta boxes
    y = height - 48 * mm
    c.setFillColor(colors.HexColor("#1E293B"))
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(18 * mm, y, "SUPPLIER DETAILS")
    c.drawString(110 * mm, y, "BUYER & ORDER DETAILS")

    c.setFont("Helvetica", 9.5)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawString(18 * mm, y - 6 * mm, f"Vendor: {vendor_name}")
    c.drawString(18 * mm, y - 12 * mm, f"Vendor GSTIN: {vendor_gstin}")
    c.drawString(18 * mm, y - 18 * mm, f"Place of Supply: {place_of_supply}")
    c.drawString(18 * mm, y - 24 * mm, f"Payment Terms: {payment_terms}")

    c.drawString(110 * mm, y - 6 * mm, f"Buyer: {buyer_name}")
    c.drawString(110 * mm, y - 12 * mm, f"Buyer GSTIN: {buyer_gstin}")
    c.drawString(110 * mm, y - 18 * mm, f"{due_label}: {due_date}")
    if po_ref:
        c.drawString(110 * mm, y - 24 * mm, f"PO Reference: {po_ref}")

    # Line items table
    table_data = [["Description", "HSN/SAC", "Qty", "Rate", "Tax %", "Amount"]] + [list(row) for row in items]
    tbl = Table(table_data, colWidths=[68 * mm, 24 * mm, 16 * mm, 24 * mm, 16 * mm, 26 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    tw, th = tbl.wrapOn(c, width - 36 * mm, 120 * mm)
    table_y = y - 38 * mm - th
    tbl.drawOn(c, 18 * mm, table_y)

    # Totals block
    ty = table_y - 14 * mm
    rx_label = width - 78 * mm
    rx_val = width - 18 * mm
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#1E293B"))

    def draw_tot(label: str, val: str, bold: bool = False):
        nonlocal ty
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 11 if bold else 10)
        c.drawString(rx_label, ty, label)
        c.drawRightString(rx_val, ty, val)
        ty -= 7 * mm

    draw_tot("Subtotal:", subtotal)
    if cgst is not None:
        draw_tot("CGST @ 9%:", cgst)
    if sgst is not None:
        draw_tot("SGST @ 9%:", sgst)
    if igst is not None:
        draw_tot("IGST @ 18%:", igst)
    if round_off is not None:
        draw_tot("Round-off:", round_off)
    c.setStrokeColor(colors.HexColor("#0F172A"))
    c.line(rx_label, ty + 4 * mm, rx_val, ty + 4 * mm)
    draw_tot("Grand Total:", grand_total, bold=True)

    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(18 * mm, 18 * mm, "Generated demo document for DocuVerify IDP portfolio workbench.")

    c.showPage()
    c.save()
    return buf.getvalue()


def _build_skewed_scan_png(text_lines: list[str]) -> bytes:
    """Create a realistic slightly skewed, lightly noisy scanned invoice PNG image for OpenCV demo."""
    w, h = 1240, 1520
    img = Image.new("RGB", (w, h), color=(246, 243, 234))
    draw = ImageDraw.Draw(img)

    font_lg = None
    font_md = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "arial.ttf",
    ):
        try:
            font_lg = ImageFont.truetype(candidate, 36)
            font_md = ImageFont.truetype(candidate.replace("-Bold", ""), 26)
            break
        except OSError:
            continue
    if font_lg is None or font_md is None:
        try:
            font_lg = ImageFont.load_default(size=36)
            font_md = ImageFont.load_default(size=26)
        except TypeError:
            font_lg = ImageFont.load_default()
            font_md = ImageFont.load_default()

    # Subtle paper border
    draw.rectangle([50, 50, w - 50, h - 50], outline=(80, 80, 80), width=3)
    draw.rectangle([50, 50, w - 50, 165], fill=(35, 45, 65))
    draw.text((85, 86), "TAX INVOICE (SCANNED COPY)", fill=(255, 255, 255), font=font_lg)

    y = 215
    for line in text_lines:
        if line.startswith("---"):
            draw.line([(85, y + 12), (w - 85, y + 12)], fill=(90, 90, 90), width=2)
            y += 32
        elif line.startswith("TOTAL:"):
            draw.text((85, y), line, fill=(20, 20, 25), font=font_lg)
            y += 58
        else:
            draw.text((85, y), line, fill=(38, 38, 42), font=font_md)
            y += 44

    # Convert to OpenCV BGR, apply realistic slight skew (+4.2 deg) + uneven lighting + Gaussian noise
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    center = (w / 2.0, h / 2.0)
    m = cv2.getRotationMatrix2D(center, 4.2, 1.0)
    skewed = cv2.warpAffine(arr, m, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(228, 224, 214))

    # Subtle diagonal illumination gradient (phone camera look)
    grad_x = np.linspace(1.0, 0.84, w, dtype=np.float32)
    grad_y = np.linspace(1.0, 0.88, h, dtype=np.float32)
    illum = np.outer(grad_y, grad_x)[:, :, None]
    lit = np.clip(skewed.astype(np.float32) * illum, 0, 255)

    # Light sensor grain
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 7.5, lit.shape)
    noisy = np.clip(lit + noise, 0, 255).astype(np.uint8)

    ok, encoded = cv2.imencode(".png", noisy)
    if not ok:
        raise RuntimeError("Failed to encode skewed demo PNG")
    return encoded.tobytes()


def generate_demo_pack() -> list[DemoSample]:
    """
    Generates 5 realistic Indian GST demo documents covering every feature:
      1. Matching Purchase Order (digital PDF)
      2. Clean Karnataka GST Invoice referencing the PO (digital PDF — passes all rules + PO match)
      3. Scanned & Skewed Interstate Invoice Image (PNG — triggers OpenCV deskew + Before/After view!)
      4. Tampered / Error Invoice (digital PDF — bad Mod-36 GSTIN checksum + IGST on intrastate + grand total mismatch)
      5. Fuzzy Duplicate Re-upload (digital PDF — altered filename + OCR-like invoice # INV-2026-O101 vs INV-2026-0101)
    """
    today = date.today()
    d_po = (today - timedelta(days=18)).isoformat()
    d_po_due = (today + timedelta(days=12)).isoformat()
    d_inv = (today - timedelta(days=10)).isoformat()
    d_inv_due = (today + timedelta(days=20)).isoformat()
    d_scan = (today - timedelta(days=6)).isoformat()
    d_scan_due = (today + timedelta(days=24)).isoformat()

    # Deterministic, mathematically valid GSTINs (computed via real Mod-36 checksum)
    ka_vendor_gstin = make_valid_gstin("29AABCT1332L1Z")   # Karnataka
    ka_buyer_gstin = make_valid_gstin("29AADCB2230M1Z")    # Karnataka (intrastate)
    mh_vendor_gstin = make_valid_gstin("27AAACR5055K1Z")   # Maharashtra (interstate to KA)
    bad_gstin = ka_vendor_gstin[:14] + ("O" if ka_vendor_gstin[14] == "0" else "X")

    # 1. Purchase Order (PO-2026-044)
    po_pdf = _build_pdf_bytes(
        title="PURCHASE ORDER",
        vendor_name="TechNova Cloud Systems Pvt Ltd",
        vendor_gstin=ka_vendor_gstin,
        buyer_name="Bangalore Retail Analytics LLP",
        buyer_gstin=ka_buyer_gstin,
        doc_label="PO No",
        doc_number="PO-2026-044",
        doc_date=d_po,
        due_label="Delivery Date",
        due_date=d_po_due,
        place_of_supply="Karnataka (29)",
        po_ref=None,
        payment_terms="Net 30",
        items=[
            ("Managed Cloud GPU Nodes", "998314", "2", "18000.00", "18", "36000.00"),
            ("Vector DB Enterprise License", "998313", "1", "14000.00", "18", "14000.00"),
        ],
        subtotal="50000.00",
        cgst="4500.00",
        sgst="4500.00",
        igst=None,
        round_off=None,
        grand_total="59000.00",
    )

    # 2. Clean Karnataka GST Invoice matching PO-2026-044
    clean_inv_pdf = _build_pdf_bytes(
        title="TAX INVOICE",
        vendor_name="TechNova Cloud Systems Pvt Ltd",
        vendor_gstin=ka_vendor_gstin,
        buyer_name="Bangalore Retail Analytics LLP",
        buyer_gstin=ka_buyer_gstin,
        doc_label="Invoice No",
        doc_number="INV-2026-0101",
        doc_date=d_inv,
        due_label="Due Date",
        due_date=d_inv_due,
        place_of_supply="Karnataka (29)",
        po_ref="PO-2026-044",
        payment_terms="Net 30",
        items=[
            ("Managed Cloud GPU Nodes", "998314", "2", "18000.00", "18", "36000.00"),
            ("Vector DB Enterprise License", "998313", "1", "14000.00", "18", "14000.00"),
        ],
        subtotal="50000.00",
        cgst="4500.00",
        sgst="4500.00",
        igst=None,
        round_off=None,
        grand_total="59000.00",
    )

    # 3. Scanned & Skewed Interstate Invoice PNG (Maharashtra -> Karnataka, IGST)
    scan_lines = [
        "Vendor: Deccan Logistics Solutions Pvt Ltd",
        f"Vendor GSTIN: {mh_vendor_gstin}",
        "Invoice No: DL-2026-884",
        f"Invoice Date: {d_scan}",
        f"Due Date: {d_scan_due}",
        "Buyer: Bangalore Retail Analytics LLP",
        f"Buyer GSTIN: {ka_buyer_gstin}",
        "Place of Supply: Karnataka (29)",
        "Payment Terms: Net 30",
        "----------------------------------------------------------",
        "Description | HSN | Qty | Rate | Tax% | Amount",
        "Express Freight Corridor BLR-BOM | 996511 | 3 | 12000.00 | 18 | 36000.00",
        "Cold-Chain Pallet Handling | 996719 | 2 | 4500.00 | 18 | 9000.00",
        "----------------------------------------------------------",
        "Subtotal: 45000.00",
        "IGST @ 18%: 8100.00",
        "TOTAL: Grand Total: 53100.00",
    ]
    skewed_png = _build_skewed_scan_png(scan_lines)
    scan_transcript = "\n".join(
        [
            "TAX INVOICE",
            "Vendor: Deccan Logistics Solutions Pvt Ltd",
            f"Vendor GSTIN: {mh_vendor_gstin}",
            "Invoice No: DL-2026-884",
            f"Invoice Date: {d_scan}",
            f"Due Date: {d_scan_due}",
            "Buyer: Bangalore Retail Analytics LLP",
            f"Buyer GSTIN: {ka_buyer_gstin}",
            "Place of Supply: Karnataka (29)",
            "Payment Terms: Net 30",
            "Express Freight Corridor BLR-BOM | 996511 | 3 | 12000.00 | 18 | 36000.00",
            "Cold-Chain Pallet Handling | 996719 | 2 | 4500.00 | 18 | 9000.00",
            "Subtotal: 45000.00",
            "IGST @ 18%: 8100.00",
            "Grand Total: 53100.00",
        ]
    )

    # 4. Tampered / Error Invoice (invalid Mod-36 GSTIN + IGST on intrastate + grand total mismatch)
    tampered_pdf = _build_pdf_bytes(
        title="TAX INVOICE",
        vendor_name="Apex Office Equipments",
        vendor_gstin=bad_gstin,
        buyer_name="Bangalore Retail Analytics LLP",
        buyer_gstin=ka_buyer_gstin,
        doc_label="Invoice No",
        doc_number="INV-2026-ERR9",
        doc_date=(today - timedelta(days=3)).isoformat(),
        due_label="Due Date",
        due_date=(today + timedelta(days=15)).isoformat(),
        place_of_supply="Karnataka (29)",
        po_ref="PO-2026-999",
        payment_terms="Net 15",
        items=[
            ("Thermal Label Printers", "844332", "2", "11000.00", "18", "22000.00"),
            ("Barcode Scanners Pro", "847160", "2", "6500.00", "18", "13000.00"),
        ],
        subtotal="35000.00",
        cgst=None,
        sgst=None,
        igst="6300.00",       # Wrong! Same state (29 -> 29) should be CGST+SGST
        round_off=None,
        grand_total="43800.00",  # Tampered! Should be 41,300.00 (+₹2,500 discrepancy)
    )

    # 5. Fuzzy Duplicate Re-upload (INV-2026-O101 with letter O instead of digit 0)
    dup_pdf = _build_pdf_bytes(
        title="TAX INVOICE",
        vendor_name="TechNova Cloud Systems Pvt Ltd",
        vendor_gstin=ka_vendor_gstin,
        buyer_name="Bangalore Retail Analytics LLP",
        buyer_gstin=ka_buyer_gstin,
        doc_label="Invoice No",
        doc_number="INV-2026-O101",  # OCR noise: O instead of 0!
        doc_date=(today - timedelta(days=9)).isoformat(),  # 1 day off
        due_label="Due Date",
        due_date=d_inv_due,
        place_of_supply="Karnataka (29)",
        po_ref="PO-2026-044",
        payment_terms="Net 30",
        items=[
            ("Managed Cloud GPU Nodes", "998314", "2", "18000.00", "18", "36000.00"),
            ("Vector DB Enterprise License", "998313", "1", "14000.00", "18", "14000.00"),
        ],
        subtotal="50000.00",
        cgst="4500.00",
        sgst="4500.00",
        igst=None,
        round_off=None,
        grand_total="59000.00",
    )

    return [
        DemoSample("po_match", "PO-2026-044_TechNova_PO.pdf", "application/pdf", po_pdf),
        DemoSample("clean_gst", "INV-2026-0101_TechNova_Clean.pdf", "application/pdf", clean_inv_pdf),
        DemoSample(
            "scanned_skewed",
            "DL-2026-884_Deccan_Scanned_Skewed.png",
            "image/png",
            skewed_png,
            ocr_text_override=scan_transcript,
        ),
        DemoSample("tampered_error", "INV-2026-ERR9_Apex_Flagged.pdf", "application/pdf", tampered_pdf),
        DemoSample("fuzzy_duplicate", "INV-2026-O101_TechNova_Rescan.pdf", "application/pdf", dup_pdf),
    ]
