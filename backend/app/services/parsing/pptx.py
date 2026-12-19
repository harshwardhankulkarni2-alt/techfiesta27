"""PowerPoint (.pptx) text & slide count extractor (docs/06 §4)."""

from typing import Any

from pptx import Presentation


def extract_pptx_content(pptx_path: str) -> dict[str, Any]:
    prs = Presentation(pptx_path)
    slides_text: list[str] = []
    for idx, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = (shape.text_frame.text or "").strip()
                if txt:
                    parts.append(txt)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = (slide.notes_slide.notes_text_frame.text or "").strip()
            if notes:
                parts.append(f"[Notes] {notes}")
        if parts:
            slides_text.append(f"Slide {idx}: " + " | ".join(parts))

    return {
        "slide_count": len(prs.slides),
        "extracted_text": "\n".join(slides_text),
    }
