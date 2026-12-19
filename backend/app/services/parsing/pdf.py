"""PDF text extraction with automatic OCR fallback and regex question parser."""

import re
from typing import Any

import pdfplumber

from app.services.parsing.ocr import ocr_pdf_file

# Matches lines starting with "Q1", "Q.1(a)", "Q2 (b)", etc.
_Q_START_RE = re.compile(
    r"^\s*(Q\.?\s*\d+(?:\s*\([a-zA-Z0-9]+\))?)\s*[.):\-]?\s*(.+)$",
    re.IGNORECASE,
)
# Matches trailing marks like "[5]", "[10 marks]", "(5)", "(10 marks)", "(5M)"
_MARKS_RE = re.compile(
    r"(?:\[\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)?\s*\]|\(\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)\s*\))\s*$",
    re.IGNORECASE,
)


def extract_pdf_text(pdf_path: str) -> dict[str, Any]:
    """Extract PDF text via pdfplumber; fall back to OCR when mean chars/page < 100."""
    pages_text: list[str] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                pages_text.append((page.extract_text() or "").strip())
    except Exception as exc:
        return {
            "text": "",
            "page_count": 0,
            "used_ocr": False,
            "warning": f"PDF_EXTRACT_FAILED: {exc}",
        }

    text = "\n\n".join(p for p in pages_text if p)
    avg_chars = (len(text) / page_count) if page_count > 0 else 0

    if avg_chars < 100:
        ocr_text, ocr_pages, ocr_warning = ocr_pdf_file(pdf_path)
        if len(ocr_text) > len(text):
            return {
                "text": ocr_text,
                "page_count": ocr_pages or page_count,
                "used_ocr": True,
                "warning": ocr_warning,
            }
        return {
            "text": text,
            "page_count": page_count,
            "used_ocr": False,
            "warning": ocr_warning or "LOW_TEXT_PDF",
        }

    return {
        "text": text,
        "page_count": page_count,
        "used_ocr": False,
        "warning": None,
    }


def parse_questions_from_text(text: str) -> list[dict[str, Any]]:
    """Heuristic regex parser for Indian engineering exam question papers."""
    questions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _Q_START_RE.match(line)
        if match:
            if current is not None:
                questions.append(_finalize_question(current))
            q_label = re.sub(r"\s+", "", match.group(1)).replace(".", "").upper()
            body = match.group(2).strip()
            current = {"q_no": q_label, "text_parts": [body]}
        elif current is not None:
            current["text_parts"].append(line)

    if current is not None:
        questions.append(_finalize_question(current))

    return questions


def _finalize_question(item: dict[str, Any]) -> dict[str, Any]:
    joined = " ".join(item["text_parts"]).strip()
    marks: float | None = None
    m = _MARKS_RE.search(joined)
    if m:
        marks = float(m.group(1) or m.group(2))
        joined = joined[: m.start()].strip()
    return {
        "q_no": item["q_no"],
        "text": joined,
        "max_marks": marks if marks and marks > 0 else 5.0,
    }
