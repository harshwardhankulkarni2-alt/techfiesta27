"""Downloadable Excel templates for teacher uploads (docs/04 §4, Decision D7)."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.core.errors import AppError

HEADER_FILL = PatternFill(start_color="17253F", end_color="17253F", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)

TEMPLATES: dict[str, tuple[list[str], list[list[object]], str]] = {
    "marks": (
        ["roll_no", "is_absent", "Q1(a)", "Q1(b)", "Q2(a)", "Q2(b)"],
        [
            ["IT5001", "N", 4.5, 4.0, 5.0, 3.5],
            ["IT5002", "N", 3.0, 2.5, 4.0, 3.0],
            ["IT5003", "Y", "", "", "", ""],
        ],
        "For total-only marks, replace question columns with a single 'total' column.",
    ),
    "roster": (
        ["roll_no", "pseudonym_name", "division", "admission_year", "year_of_study"],
        [
            ["IT5001", "Aarav Kulkarni", "A", 2024, 3],
            ["IT5002", "Isha Deshmukh", "A", 2024, 3],
        ],
        "Roll numbers must be unique within the institution.",
    ),
    "survey": (
        ["roll_no", "CO1", "CO2", "CO3", "CO4", "CO5"],
        [
            ["IT5001", 4, 4, 3, 3, 4],
            ["IT5002", 5, 4, 4, 2, 4],
        ],
        "Ratings must be integers between 1 and 5. Leave roll_no blank for anonymous rows.",
    ),
    "cos": (
        ["code", "statement", "bloom_level", "bloom_verb"],
        [
            [
                "CO1",
                "Design ER diagrams and relational schemas for given requirements.",
                6,
                "design",
            ],
            [
                "CO2",
                "Write SQL queries including joins, subqueries and aggregates.",
                3,
                "write",
            ],
        ],
        "bloom_level must be an integer from 1 (Remember) to 6 (Create).",
    ),
    "questions": (
        ["q_no", "text", "max_marks", "bloom_level", "co_codes"],
        [
            ["Q1(a)", "Design an ER diagram for a hospital management system.", 10, 6, "CO1"],
            ["Q1(b)", "Write SQL queries using INNER JOIN and GROUP BY.", 5, 3, "CO2"],
        ],
        "co_codes can contain multiple COs separated by commas (e.g. CO1,CO2).",
    ),
    "attendance": (
        ["roll_no", "attendance_pct"],
        [
            ["IT5001", 86.5],
            ["IT5002", 72.0],
        ],
        "attendance_pct must be between 0 and 100.",
    ),
}


def build_template_xlsx(kind: str) -> bytes:
    normalized = kind.strip().lower()
    if normalized not in TEMPLATES:
        allowed = ", ".join(sorted(TEMPLATES))
        raise AppError(
            "TEMPLATE_NOT_FOUND",
            f"Unknown template '{kind}'. Available templates: {allowed}.",
            404,
        )

    headers, sample_rows, note = TEMPLATES[normalized]
    wb = Workbook()
    ws = wb.active
    ws.title = normalized.capitalize()

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT

    for row in sample_rows:
        ws.append(row)

    for col_idx, header in enumerate(headers, start=1):
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = max(
            len(header) + 6, 16
        )

    notes_ws = wb.create_sheet(title="Instructions")
    notes_ws.append(["Template", normalized])
    notes_ws.append(["Note", note])
    notes_ws.column_dimensions["A"].width = 18
    notes_ws.column_dimensions["B"].width = 72

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
