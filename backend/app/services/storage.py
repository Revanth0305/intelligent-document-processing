import hashlib
import re
import uuid
from pathlib import Path

from fastapi import HTTPException

from app.config import settings

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
ALLOWED_MIME_PREFIXES = ("application/pdf", "image/")

MAGIC_SIGNATURES = {
    ".pdf": [b"%PDF"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".webp": [b"RIFF"],
    ".tif": [b"II*\x00", b"MM\x00*"],
    ".tiff": [b"II*\x00", b"MM\x00*"],
}


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(name: str) -> str:
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not cleaned:
        cleaned = "document.pdf"
    return cleaned[:180]


def validate_upload(filename: str, content_type: str | None, data: bytes) -> tuple[str, str]:
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: PDF, PNG, JPG, JPEG, WEBP, TIFF.",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.",
        )

    # Light magic-byte verification to block renamed executables/scripts
    signatures = MAGIC_SIGNATURES.get(ext, [])
    if signatures and not any(data.startswith(sig) for sig in signatures):
        raise HTTPException(
            status_code=400,
            detail=f"File content does not match extension '{ext}'.",
        )

    mime = content_type or ""
    if not mime or mime == "application/octet-stream":
        mime = "application/pdf" if ext == ".pdf" else f"image/{ext.lstrip('.').replace('jpg', 'jpeg')}"
    elif not mime.startswith(ALLOWED_MIME_PREFIXES):
        raise HTTPException(status_code=400, detail=f"Unsupported MIME type '{mime}'.")

    return safe_name, mime


def save_upload(filename: str, data: bytes) -> tuple[str, Path]:
    settings.ensure_dirs()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower() or ".bin"
    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = (settings.uploads_dir / stored_name).resolve()
    if not str(target).startswith(str(settings.uploads_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid storage path.")
    target.write_bytes(data)
    return stored_name, target


def resolve_preview_path(relative_or_name: str) -> Path:
    base = settings.previews_dir.resolve()
    candidate = (base / Path(relative_or_name).name).resolve()
    if not str(candidate).startswith(str(base)):
        raise HTTPException(status_code=400, detail="Invalid preview path.")
    return candidate


def delete_file_safely(path: Path) -> None:
    try:
        if path.exists() and path.is_file():
            path.unlink()
    except OSError:
        pass
