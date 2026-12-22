import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pdfplumber
from PIL import Image
import pytesseract

from app.config import settings
from app.services.image_preprocess import preprocess_page_image

try:
    import pypdfium2 as pdfium
    PDFIUM_AVAILABLE = True
except ImportError:
    pdfium = None
    PDFIUM_AVAILABLE = False


# Configure Tesseract binary if explicitly supplied or present in common Windows path
def _configure_tesseract() -> str | None:
    if settings.tesseract_cmd:
        p = Path(settings.tesseract_cmd)
        if p.exists():
            pytesseract.pytesseract.tesseract_cmd = str(p)
            return str(p)
    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return found
    for win_path in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if Path(win_path).exists():
            pytesseract.pytesseract.tesseract_cmd = win_path
            return win_path
    return None


def get_tesseract_status() -> tuple[bool, str | None]:
    binary = _configure_tesseract()
    if not binary:
        return False, None
    try:
        ver = pytesseract.get_tesseract_version()
        return True, str(ver)
    except Exception:
        return False, None


@dataclass
class OCRResult:
    text: str
    page_count: int
    doc_route: str  # digital_pdf | scanned_pdf | scanned_image
    ocr_engine: str
    ocr_confidence: float
    preprocessing_meta: dict[str, Any] = field(default_factory=dict)
    original_previews: list[str] = field(default_factory=list)
    processed_previews: list[str] = field(default_factory=list)
    tables: list[list[list[str | None]]] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)


def _render_pdf_page_to_bgr(file_path: Path, page_index: int = 0, scale: float = 2.0) -> np.ndarray | None:
    if not PDFIUM_AVAILABLE:
        return None
    pdf = pdfium.PdfDocument(str(file_path))
    try:
        page = pdf[page_index]
        bitmap = page.render(scale=scale)
        pil_img = bitmap.to_pil().convert("RGB")
        rgb = np.array(pil_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    finally:
        pdf.close()


def _run_tesseract_with_confidence(image_array: np.ndarray) -> tuple[str, float]:
    pil_img = Image.fromarray(image_array)
    data = pytesseract.image_to_data(
        pil_img,
        output_type=pytesseract.Output.DICT,
        config="--oem 3 --psm 6",
    )
    texts: list[str] = []
    confs: list[float] = []
    current_line = -1
    current_block = -1
    current_words: list[str] = []

    n = len(data.get("text", []))
    for i in range(n):
        word = (data["text"][i] or "").strip()
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0
        blk = data["block_num"][i]
        ln = data["line_num"][i]

        if (blk, ln) != (current_block, current_line):
            if current_words:
                texts.append(" ".join(current_words))
                current_words = []
            current_block, current_line = blk, ln

        if word:
            current_words.append(word)
            if conf >= 0:
                confs.append(conf)

    if current_words:
        texts.append(" ".join(current_words))

    avg_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
    return "\n".join(texts).strip(), avg_conf


def process_document_ocr(
    file_path: Path,
    doc_key: str,
    mime_type: str,
    demo_ocr_text_override: str | None = None,
) -> OCRResult:
    """
    Hybrid document router:
      - PDF with selectable text -> pdfplumber text & table extraction
      - Scanned PDF -> render pages with pypdfium2 -> OpenCV preprocess -> Tesseract OCR
      - Image (JPG/PNG/etc.) -> OpenCV preprocess -> Tesseract OCR
    Always saves Before/After preview PNGs under settings.previews_dir.
    """
    logs: list[str] = []
    ext = file_path.suffix.lower()
    is_pdf = ext == ".pdf" or mime_type == "application/pdf"
    tess_ok, tess_ver = get_tesseract_status()

    orig_out = settings.previews_dir / f"{doc_key}_p1_orig.png"
    proc_out = settings.previews_dir / f"{doc_key}_p1_proc.png"

    if is_pdf:
        logs.append("Detected PDF input — probing for selectable text layer via pdfplumber.")
        extracted_pages: list[str] = []
        extracted_tables: list[list[list[str | None]]] = []
        page_count = 1
        with pdfplumber.open(str(file_path)) as pdf:
            page_count = max(1, len(pdf.pages))
            for page in pdf.pages:
                txt = (page.extract_text() or "").strip()
                if txt:
                    extracted_pages.append(txt)
                try:
                    for table in page.extract_tables() or []:
                        if table:
                            extracted_tables.append(table)
                except Exception:
                    pass

        combined_text = "\n\n".join(extracted_pages).strip()

        # Digital PDF route
        if len(combined_text) >= 40:
            logs.append(
                f"Selectable text found ({len(combined_text)} chars across {page_count} page(s)) — routed to digital_pdf."
            )
            preview_meta: dict[str, Any] = {"steps": ["digital_text_extract"], "skew_angle_deg": 0.0}
            orig_previews: list[str] = []
            proc_previews: list[str] = []

            bgr = _render_pdf_page_to_bgr(file_path, 0, scale=1.7)
            if bgr is not None:
                # Save crisp original + lightly preprocessed view so preview toggle always works
                res = preprocess_page_image(bgr, orig_out, proc_out, run_full_pipeline=False)
                preview_meta = res.metadata
                orig_previews = [orig_out.name]
                proc_previews = [proc_out.name]
                logs.append("Rendered PDF page preview via pypdfium2.")
            else:
                logs.append("pypdfium2 unavailable; skipped PDF preview rendering.")

            return OCRResult(
                text=combined_text,
                page_count=page_count,
                doc_route="digital_pdf",
                ocr_engine="pdfplumber",
                ocr_confidence=97.0,
                preprocessing_meta=preview_meta,
                original_previews=orig_previews,
                processed_previews=proc_previews,
                tables=extracted_tables,
                logs=logs,
            )

        # Scanned PDF route (no selectable text)
        logs.append(f"Minimal/no text layer detected ({len(combined_text)} chars) — routed to scanned_pdf (OpenCV + OCR).")
        if not PDFIUM_AVAILABLE:
            logs.append("ERROR: pypdfium2 not available to rasterize scanned PDF.")
            return OCRResult(
                text="",
                page_count=page_count,
                doc_route="scanned_pdf",
                ocr_engine="unavailable",
                ocr_confidence=0.0,
                logs=logs,
            )

        page_texts: list[str] = []
        page_confs: list[float] = []
        first_meta: dict[str, Any] = {}
        orig_previews = []
        proc_previews = []
        engine_label = f"opencv+tesseract-{tess_ver}" if tess_ok else "opencv+tesseract_missing"

        for idx in range(min(page_count, 5)):
            bgr = _render_pdf_page_to_bgr(file_path, idx, scale=2.2)
            if bgr is None:
                continue
            p_orig = settings.previews_dir / f"{doc_key}_p{idx+1}_orig.png"
            p_proc = settings.previews_dir / f"{doc_key}_p{idx+1}_proc.png"
            prep = preprocess_page_image(bgr, p_orig, p_proc, run_full_pipeline=True)
            if idx == 0:
                first_meta = prep.metadata
                orig_previews = [p_orig.name]
                proc_previews = [p_proc.name]
                logs.append(
                    f"OpenCV preprocessed page 1 (skew={prep.metadata.get('skew_angle_deg')}°, "
                    f"steps={', '.join(prep.metadata.get('steps', []))})."
                )
            if tess_ok:
                txt, conf = _run_tesseract_with_confidence(prep.processed_image)
                page_texts.append(txt)
                page_confs.append(conf)
                logs.append(f"Tesseract OCR page {idx+1}: {len(txt)} chars, avg confidence {conf}%.")

        if not tess_ok:
            logs.append(
                "Tesseract OCR binary not found locally. Install tesseract-ocr (or run via Docker) for live scanned OCR."
            )

        avg_conf = round(sum(page_confs) / len(page_confs), 1) if page_confs else 0.0
        return OCRResult(
            text="\n\n".join(page_texts).strip(),
            page_count=page_count,
            doc_route="scanned_pdf",
            ocr_engine=engine_label,
            ocr_confidence=avg_conf,
            preprocessing_meta=first_meta,
            original_previews=orig_previews,
            processed_previews=proc_previews,
            logs=logs,
        )

    # Image route (PNG/JPG/WEBP/TIFF)
    logs.append("Detected image input — routed to scanned_image (OpenCV preprocessing + Tesseract OCR).")
    raw_bytes = file_path.read_bytes()
    np_buf = np.frombuffer(raw_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(np_buf, cv2.IMREAD_COLOR)
    if bgr is None:
        logs.append("ERROR: OpenCV failed to decode image.")
        return OCRResult(
            text="",
            page_count=1,
            doc_route="scanned_image",
            ocr_engine="opencv_decode_error",
            ocr_confidence=0.0,
            logs=logs,
        )

    prep = preprocess_page_image(bgr, orig_out, proc_out, run_full_pipeline=True)
    logs.append(
        f"OpenCV pipeline complete in {prep.metadata.get('preprocess_time_ms')} ms "
        f"(detected skew: {prep.metadata.get('skew_angle_deg'):+.2f}°, "
        f"deskew applied: {prep.metadata.get('deskew_applied')})."
    )

    if tess_ok:
        txt, conf = _run_tesseract_with_confidence(prep.processed_image)
        logs.append(f"Tesseract OCR ({tess_ver}) extracted {len(txt)} chars with avg confidence {conf}%.")
        return OCRResult(
            text=txt,
            page_count=1,
            doc_route="scanned_image",
            ocr_engine=f"opencv+tesseract-{tess_ver}",
            ocr_confidence=conf,
            preprocessing_meta=prep.metadata,
            original_previews=[orig_out.name],
            processed_previews=[proc_out.name],
            logs=logs,
        )

    # Graceful fallback specifically for the built-in scanned demo image when Tesseract binary isn't installed locally
    if demo_ocr_text_override and settings.enable_demo_ocr_fallback:
        logs.append(
            "Tesseract binary is not installed in this local Windows environment; "
            "OpenCV preprocessing ran live (see Before/After toggle). "
            "Used built-in demo OCR transcript fallback so you can test validation & review."
        )
        return OCRResult(
            text=demo_ocr_text_override,
            page_count=1,
            doc_route="scanned_image",
            ocr_engine="opencv+demo_ocr_fallback",
            ocr_confidence=79.5,
            preprocessing_meta=prep.metadata,
            original_previews=[orig_out.name],
            processed_previews=[proc_out.name],
            logs=logs,
        )

    logs.append(
        "Tesseract OCR binary not found locally. OpenCV preprocessing succeeded — "
        "install Tesseract or deploy via Docker (includes tesseract-ocr) to enable live OCR text extraction."
    )
    return OCRResult(
        text="",
        page_count=1,
        doc_route="scanned_image",
        ocr_engine="opencv+tesseract_missing",
        ocr_confidence=0.0,
        preprocessing_meta=prep.metadata,
        original_previews=[orig_out.name],
        processed_previews=[proc_out.name],
        logs=logs,
    )
