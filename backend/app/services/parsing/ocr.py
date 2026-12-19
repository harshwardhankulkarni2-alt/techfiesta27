"""OCR helper using pytesseract + pdf2image with graceful fallback (docs/06 §4, 11 F4)."""

from io import BytesIO
from pathlib import Path


def ocr_image_bytes(raw_bytes: bytes) -> tuple[str, str | None]:
    """Run Tesseract OCR on a PNG/JPEG image. Returns (text, warning_or_none)."""
    try:
        import pytesseract
        from PIL import Image

        image = Image.open(BytesIO(raw_bytes))
        text = pytesseract.image_to_string(image) or ""
        return text.strip(), None if len(text.strip()) >= 20 else "LOW_OCR_TEXT"
    except Exception as exc:
        return "", f"OCR_UNAVAILABLE: {exc}"


def ocr_pdf_file(pdf_path: str) -> tuple[str, int, str | None]:
    """Convert PDF pages to images and OCR each page. Returns (text, page_count, warning)."""
    try:
        import pytesseract
        from pdf2image import convert_from_path

        images = convert_from_path(pdf_path, dpi=200)
        parts: list[str] = []
        for img in images:
            parts.append((pytesseract.image_to_string(img) or "").strip())
        combined = "\n\n".join(p for p in parts if p)
        warning = None if len(combined) >= 50 else "LOW_OCR_TEXT"
        return combined, len(images), warning
    except Exception as exc:
        # Check if file exists so callers know OCR binaries are missing rather than file missing.
        exists = Path(pdf_path).exists()
        return "", 0, f"OCR_UNAVAILABLE ({'file present' if exists else 'file missing'}): {exc}"
