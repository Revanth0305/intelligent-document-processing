import cv2
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas import HealthResponse
from app.services.ocr_engine import PDFIUM_AVAILABLE, get_tesseract_status

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    tess_ok, tess_ver = get_tesseract_status()
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        database=db_status,
        tesseract_available=tess_ok,
        tesseract_version=tess_ver,
        opencv_version=cv2.__version__,
        pdfium_available=PDFIUM_AVAILABLE,
        ai_fallback_enabled=settings.ai_enabled,
        ai_fallback_provider=settings.ai_fallback_provider.strip().lower() if settings.ai_enabled else None,
    )
