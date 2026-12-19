import hashlib
import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import AppError

ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".xlsx", ".csv", ".png", ".jpg", ".jpeg"}

EXTENSION_MIME_FALLBACK = {
    ".pdf": "application/pdf",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(name: str) -> str:
    base = Path(name or "upload").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:180] or "upload"


def validate_extension(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise AppError(
            "UNSUPPORTED_FILE_TYPE",
            f"Unsupported file type '{ext or 'unknown'}'. Allowed: {allowed}.",
            400,
        )
    return ext


def read_and_store_upload(file: UploadFile) -> tuple[str, str, str, int, str, bytes]:
    """Validate extension & size, write under random UUID inside UPLOAD_DIR.

    Returns (original_filename, stored_path, sha256, size_bytes, mime, raw_bytes).
    """
    original = sanitize_filename(file.filename or "upload")
    ext = validate_extension(original)
    max_bytes = settings.max_upload_mb * 1024 * 1024

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                "FILE_TOO_LARGE",
                f"File exceeds the maximum allowed size of {settings.max_upload_mb} MB.",
                413,
            )
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if total == 0:
        raise AppError("EMPTY_FILE", "Uploaded file is empty.", 400)

    digest = hashlib.sha256(raw_bytes).hexdigest()
    upload_root = Path(settings.upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    stored_path = upload_root / stored_name
    stored_path.write_bytes(raw_bytes)

    mime = file.content_type or EXTENSION_MIME_FALLBACK.get(ext, "application/octet-stream")
    return original, str(stored_path), digest, total, mime, raw_bytes


def delete_stored_file(stored_path: str | None) -> None:
    if not stored_path:
        return
    try:
        root = Path(settings.upload_dir).resolve()
        p = Path(stored_path).resolve()
        if not p.is_relative_to(root):
            return
        if p.exists() and p.is_file():
            p.unlink()
    except OSError:
        pass
