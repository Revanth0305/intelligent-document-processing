# DocuVerify IDP — Intelligent Document Processing System

> **Live Demo:** [docuverify-idp.netlify.app](https://docuverify-idp.netlify.app) · **API:** [docuverify-idp-api-production.up.railway.app](https://docuverify-idp-api-production.up.railway.app) · **Swagger Docs:** [/docs](https://docuverify-idp-api-production.up.railway.app/docs)
>
> *Includes a 1-click 5-document Demo Pack (matching PO, clean Karnataka GST invoice, skewed scan with live OpenCV + Tesseract 5.5 OCR, tampered Mod-36/math invoice, and fuzzy duplicate).*

A full-stack Intelligent Document Processing (IDP) workbench combining **Hybrid PDF/OpenCV/Tesseract OCR**, **Indian GSTIN Mod-36 compliance validation**, **3-layer fuzzy duplicate detection**, **Invoice ↔ PO matching**, **Human-in-the-Loop split-screen review**, and **formatted multi-sheet Excel export**.

## Key Features

- **Hybrid Document Ingestion & OCR Pipeline**
  - Single or batch drag-and-drop upload (`PDF`, `PNG`, `JPG`, `JPEG`, `WEBP`, `TIFF`).
  - Automatic routing: digital PDFs extract exact text & tables via `pdfplumber`; scanned PDFs and photos run through **OpenCV preprocessing** (grayscale, denoising, CLAHE contrast boost, skew detection & deskew rotation, unsharp mask, adaptive thresholding) + **Tesseract OCR** (`pytesseract`).
  - **Before vs. After OpenCV Preview Toggle** in the review workbench with detected skew angle, contrast gain, and pipeline steps.
- **Compliance & Business Rule Validation Engine**
  - **Indian GSTIN Validator**: 15-character structure check, state code lookup (`01`–`38` → e.g. `29 → Karnataka`), official **Mod-36 checksum**, and single-character **OCR confusion hints** (`O↔0`, `I↔1`, `S↔5`, `B↔8`, `Z↔2`).
  - **Financial Math Verification**: line item `qty × rate`, sum vs. subtotal (±₹1.00 tolerance), intrastate (`CGST + SGST`) vs. interstate (`IGST`) sanity, and grand total reconciliation.
  - **Date Logic**: multi-format date parsing (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MMM-YYYY`), `Due Date >= Invoice Date`, future-dated & stale (`>180 days`) warnings.
  - **Invoice ↔ PO Matching**: automatic lookup by PO reference number checking vendor similarity and total variance.
- **3-Layer Duplicate Invoice Detection**
  1. Exact File Hash (`SHA-256`)
  2. Exact Business Key (Vendor GSTIN + normalized Invoice #)
  3. Near-Duplicate / Fuzzy Match (`RapidFuzz` + OCR lookalike folding `O↔0`/`I↔1`, total ±1%, date ±7 days)
  - Side-by-side comparison linking directly to the original record with **Confirm Duplicate** / **Allow Override**.
- **Human-in-the-Loop Review Workbench & Audit Trail**
  - Split-screen preview (zoom, rotate, Before/After OpenCV toggle) + editable structured form & line items.
  - Color-coded field borders (Green verified/high-conf, Amber warning/medium-conf, Red failed rule).
  - Live re-validation on save — fixing a typo immediately flips badges from `FAIL` → `PASS`.
  - Complete audit log recording `old_value → new_value` changes and status transitions.
- **Operations Dashboard & 1-Click Demo Pack**
  - KPI strip + 4 Recharts visualizations (Spend by Vendor, Validation Failure Reasons, Status Split, Monthly Trend).
  - Built-in 5-document demo generator (matching PO, clean Karnataka GST invoice, skewed/noisy scanned PNG, tampered invoice with bad Mod-36 GSTIN/IGST/math errors, fuzzy duplicate re-upload).
- **Multi-Sheet Excel Export (`openpyxl`)**
  - Formatted `.xlsx` workbook with 4 sheets: `Summary & KPIs`, `Documents`, `Line Items`, and `Exceptions & Duplicates`, plus CSV & JSON exports.
- **Zero-Cost Default + Optional AI Fallback**
  - Runs 100% offline/free by default. Optionally enable `AI_FALLBACK_PROVIDER=gemini|openai` with `GEMINI_API_KEY` or `OPENAI_API_KEY` to enrich extraction on tricky layouts.

## Architecture

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy (SQLite local default / PostgreSQL via `DATABASE_URL`), `pdfplumber`, `pypdfium2`, `opencv-python-headless`, `pytesseract`, `rapidfuzz`, `openpyxl`, `reportlab`
- **Frontend**: React 18, TypeScript, Vite, Recharts, Lucide Icons

## Local Quick Start

### 1. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (or: source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs` • Health: `http://localhost:8000/api/health`

> **Note on Tesseract OCR (Windows local dev):**
> OpenCV preprocessing runs natively on all OSes. For live Tesseract OCR on arbitrary uploaded photos locally, install [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (and optionally set `TESSERACT_CMD`). When Tesseract isn't installed locally, the built-in skewed demo PNG still runs live OpenCV deskew + adaptive thresholding and uses a labeled transcript fallback (`opencv+demo_ocr_fallback`) so you can demo every feature end to end. In Docker/Railway, `tesseract-ocr` is pre-installed automatically.

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` and click **Load 1-Click Demo Pack**.

### 3. Docker Compose (Full Stack with Tesseract OCR)
```bash
docker compose up --build
```

## Running Tests

```bash
# Backend
cd backend && .venv\Scripts\python.exe -m pytest

# Frontend
cd frontend && npm test && npm run build
```

## Deployment (Railway + Netlify)

### Backend → Railway
1. Connect this repo and set root directory to `backend/`.
2. Railway automatically detects `backend/Dockerfile` and `backend/railway.json` (includes `tesseract-ocr`, `tesseract-ocr-eng`, and `poppler-utils`).
3. Set environment variables:
   - `DATABASE_URL` (Railway PostgreSQL URL or `sqlite:////app/data/idp.db`)
   - `CORS_ORIGINS` (your Netlify site URL, e.g. `https://docuverify-idp.netlify.app`)
   - Optional: `AI_FALLBACK_PROVIDER`, `GEMINI_API_KEY` or `OPENAI_API_KEY`

### Frontend → Netlify
1. Connect this repo — `netlify.toml` sets `base = "frontend"`, `command = "npm run build"`, `publish = "dist"`, and SPA fallback redirects.
2. Set environment variable:
   - `VITE_API_BASE_URL` (your Railway backend URL, e.g. `https://your-idp-backend.up.railway.app`)
