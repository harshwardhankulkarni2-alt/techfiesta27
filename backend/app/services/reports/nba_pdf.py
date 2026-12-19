"""NBA-style PDF report generator using ReportLab (docs/02 §1, 04 §4)."""

from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#17253F")
MAROON = colors.HexColor("#7B1E2B")
RULE = colors.HexColor("#DDD7CA")
PAPER = colors.HexColor("#FAF8F3")
INK = colors.HexColor("#1B1F2A")


def _styled_table(data: list[list[Any]], col_widths: list[float] | None = None) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("GRID", (0, 0), (-1, -1), 0.4, RULE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def build_subject_report_pdf(report_data: dict[str, Any]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title=f"POORNA OBE Report - {report_data.get('subject', {}).get('code', '')}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleNavy", parent=styles["Heading1"], textColor=NAVY, fontSize=16, spaceAfter=4
    )
    sub_style = ParagraphStyle(
        "Sub", parent=styles["Normal"], textColor=colors.HexColor("#4A5160"), fontSize=9
    )
    h2_style = ParagraphStyle(
        "H2Navy",
        parent=styles["Heading2"],
        textColor=NAVY,
        fontSize=11,
        spaceBefore=12,
        spaceAfter=5,
    )

    inst = report_data.get("institution", {})
    subj = report_data.get("subject", {})
    method = report_data.get("method", {})
    story: list[Any] = [
        Paragraph(xml_escape(str(inst.get("name", "POORNA Institution"))), title_style),
        Paragraph(
            f"Subject OBE Attainment Report · {xml_escape(str(subj.get('code', '')))} — "
            f"{xml_escape(str(subj.get('name', '')))} · "
            f"Academic Year {xml_escape(str(report_data.get('academic_year', '')))}",
            sub_style,
        ),
        Spacer(1, 8),
        Paragraph(
            f"<b>Status:</b> "
            f"{xml_escape(str(report_data.get('report_status', 'draft')).upper())} · "
            f"<b>Faculty:</b> {xml_escape(str(report_data.get('faculty_name', '—')))} · "
            f"<b>Engine:</b> v{xml_escape(str(report_data.get('engine_version', '1.0.0')))}",
            sub_style,
        ),
        Spacer(1, 6),
        Paragraph("1. Method & Thresholds", h2_style),
        Paragraph(
            f"Student target: ≥ {method.get('target_marks_pct', 60)}% · "
            f"Level thresholds: L3 ≥ {method.get('level3_min_pct', 70)}%, "
            f"L2 ≥ {method.get('level2_min_pct', 60)}%, "
            f"L1 ≥ {method.get('level1_min_pct', 50)}% · "
            f"Weighting: Direct {int(float(method.get('direct_weight', 0.8)) * 100)}% / "
            f"Indirect {int(float(method.get('indirect_weight', 0.2)) * 100)}% · "
            f"Target level: {method.get('co_target_level', 2.0)}",
            sub_style,
        ),
    ]

    # CO Table
    story.append(Paragraph("2. Course Outcome (CO) Attainment", h2_style))
    co_rows: list[list[Any]] = [
        ["CO", "Students", "In-Sem %", "End-Sem %", "Direct", "Indirect", "Final", "Status"]
    ]
    for c in report_data.get("co_results", []):
        co_rows.append(
            [
                c.get("co", ""),
                str(c.get("students_evaluated", 0)),
                f"{c['internal_pct']:.1f}%" if c.get("internal_pct") is not None else "—",
                f"{c['end_sem_pct']:.1f}%" if c.get("end_sem_pct") is not None else "—",
                f"{c['direct_level']:.2f}" if c.get("direct_level") is not None else "—",
                f"{c['indirect_level']:.2f}" if c.get("indirect_level") is not None else "—",
                f"{c['final_level']:.2f}" if c.get("final_level") is not None else "—",
                f"Weak ({c.get('severity')})" if c.get("is_weak") else "Met",
            ]
        )
    story.append(_styled_table(co_rows))

    # PO/PSO Table
    po_results = report_data.get("po_results", [])
    pso_results = report_data.get("pso_results", [])
    if po_results or pso_results:
        story.append(Paragraph("3. Program Outcome (PO / PSO) Attainment", h2_style))
        po_rows: list[list[Any]] = [["Outcome", "Course Level (0–3)", "Contributing COs"]]
        for p in po_results:
            po_rows.append(
                [p["po"], f"{p['course_level']:.2f}", ", ".join(p.get("contributing_cos", []))]
            )
        for p in pso_results:
            po_rows.append(
                [p["pso"], f"{p['course_level']:.2f}", ", ".join(p.get("contributing_cos", []))]
            )
        story.append(_styled_table(po_rows, [3 * cm, 4 * cm, 10.5 * cm]))

    # Weak COs & Remedial Actions
    remedials = report_data.get("remedial_actions", [])
    if remedials:
        story.append(Paragraph("4. Remedial Action Plan", h2_style))
        rem_rows: list[list[Any]] = [["CO", "Type", "Title", "Status"]]
        for r in remedials:
            rem_rows.append(
                [r.get("co_code", ""), r.get("type", ""), r.get("title", ""), r.get("status", "")]
            )
        story.append(_styled_table(rem_rows, [2 * cm, 3.5 * cm, 9 * cm, 3 * cm]))

    # AI Oversight Summary
    ai_stats = report_data.get("ai_metrics", {})
    if ai_stats.get("total", 0) > 0:
        story.append(Paragraph("5. AI-Assisted Review Summary (Human Oversight)", h2_style))
        agr = ai_stats.get("agreement_rate")
        agr_txt = f"{agr * 100:.1f}%" if agr is not None else "—"
        story.append(
            Paragraph(
                f"Suggestions staged: {ai_stats.get('total', 0)} · "
                f"Approved unchanged: {ai_stats.get('approved', 0)} · "
                f"Edited: {ai_stats.get('edited', 0)} · "
                f"Rejected: {ai_stats.get('rejected', 0)} · "
                f"Agreement rate: {agr_txt}",
                sub_style,
            )
        )

    if report_data.get("hod_remarks"):
        story.append(Paragraph("HoD Remarks", h2_style))
        story.append(Paragraph(xml_escape(str(report_data["hod_remarks"])), sub_style))

    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            "POORNA — AI suggests. Faculty approves. Every approval and assignment is logged.",
            ParagraphStyle("Foot", parent=styles["Normal"], fontSize=7.5, textColor=MAROON),
        )
    )
    doc.build(story)
    return buf.getvalue()


def build_rollup_pdf(title: str, subtitle: str, rows: list[dict[str, Any]]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm)
    styles = getSampleStyleSheet()
    story: list[Any] = [
        Paragraph(
            xml_escape(str(title)),
            ParagraphStyle("T", parent=styles["Heading1"], textColor=NAVY, fontSize=16),
        ),
        Paragraph(
            xml_escape(str(subtitle)),
            ParagraphStyle("S", parent=styles["Normal"], fontSize=9, textColor=colors.grey),
        ),
        Spacer(1, 10),
    ]
    if rows:
        headers = list(rows[0].keys())
        data = [headers] + [[str(r.get(h, "—")) for h in headers] for r in rows]
        story.append(_styled_table(data))
    else:
        story.append(Paragraph("No approved reports available for roll-up.", styles["Normal"]))
    doc.build(story)
    return buf.getvalue()
