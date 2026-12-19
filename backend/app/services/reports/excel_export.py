"""NBA-style Excel report exporter using openpyxl."""

from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

HEADER_FILL = PatternFill(start_color="17253F", end_color="17253F", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _safe_cell(val: Any) -> Any:
    """Neutralize spreadsheet formula injection on string cells."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val}"
    return val


def _style_header(ws) -> None:
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        ws.column_dimensions[cell.column_letter].width = 18


def build_subject_report_xlsx(report_data: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws_co = wb.active
    ws_co.title = "CO Attainment"
    ws_co.append(
        [
            "CO",
            "Students",
            "In-Sem %",
            "In-Sem Level",
            "End-Sem %",
            "End-Sem Level",
            "Direct",
            "Indirect",
            "Final",
            "Target",
            "Weak",
            "Severity",
        ]
    )
    for c in report_data.get("co_results", []):
        ws_co.append(
            [
                c.get("co"),
                c.get("students_evaluated"),
                c.get("internal_pct"),
                c.get("internal_level"),
                c.get("end_sem_pct"),
                c.get("end_sem_level"),
                c.get("direct_level"),
                c.get("indirect_level"),
                c.get("final_level"),
                c.get("target"),
                "Yes" if c.get("is_weak") else "No",
                c.get("severity") or "",
            ]
        )
    _style_header(ws_co)

    ws_po = wb.create_sheet("PO-PSO Attainment")
    ws_po.append(["Outcome", "Course Level", "Contributing COs"])
    for p in report_data.get("po_results", []):
        ws_po.append([p["po"], p["course_level"], ", ".join(p.get("contributing_cos", []))])
    for p in report_data.get("pso_results", []):
        ws_po.append([p["pso"], p["course_level"], ", ".join(p.get("contributing_cos", []))])
    _style_header(ws_po)

    ws_rem = wb.create_sheet("Remedial Plan")
    ws_rem.append(["CO", "Type", "Title", "Status", "Description"])
    for r in report_data.get("remedial_actions", []):
        ws_rem.append(
            [
                _safe_cell(r.get("co_code")),
                _safe_cell(r.get("type")),
                _safe_cell(r.get("title")),
                _safe_cell(r.get("status")),
                _safe_cell(r.get("description")),
            ]
        )
    _style_header(ws_rem)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_rollup_xlsx(sheet_title: str, rows: list[dict[str, Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    if rows:
        headers = list(rows[0].keys())
        ws.append(headers)
        for r in rows:
            ws.append([_safe_cell(r.get(h)) for h in headers])
        _style_header(ws)
    else:
        ws.append(["Message"])
        ws.append(["No approved reports available for roll-up."])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
