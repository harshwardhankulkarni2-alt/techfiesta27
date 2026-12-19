"""Super Admin read-only department attainment & approved-only NBA roll-up APIs."""

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_super_admin
from app.core.errors import AppError
from app.models.attainment import ProgramAttainmentSnapshot
from app.models.curriculum import Subject
from app.models.enums import ReportStatus
from app.models.org import AcademicYear, Department, Institution, User
from app.models.programme import Programme, ProgramOutcome, ProgramSpecificOutcome
from app.models.reports import SubjectReport
from app.services.reports.excel_export import build_rollup_xlsx
from app.services.reports.nba_pdf import build_rollup_pdf

router = APIRouter(prefix="/admin", tags=["admin-rollup"])


def _current_year(db: Session, institution_id: uuid.UUID) -> AcademicYear:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    ay = db.get(AcademicYear, inst.current_academic_year_id)
    if ay is None:
        raise AppError("NO_ACADEMIC_YEAR", "Current academic year not found.", 400)
    return ay


def _dept_approved_attainment(
    db: Session, *, dept: Department, academic_year_id: uuid.UUID
) -> dict:
    approved_reports = db.execute(
        select(SubjectReport, Subject)
        .join(Subject, Subject.id == SubjectReport.subject_id)
        .where(
            Subject.department_id == dept.id,
            SubjectReport.academic_year_id == academic_year_id,
            SubjectReport.status == ReportStatus.approved,
        )
    ).all()
    total_subjects = len(
        db.execute(
            select(Subject.id).where(Subject.department_id == dept.id, Subject.is_active.is_(True))
        )
        .scalars()
        .all()
    )
    progs = db.execute(select(Programme).where(Programme.department_id == dept.id)).scalars().all()
    po_levels: dict[str, list[float]] = {}
    pso_levels: dict[str, list[float]] = {}
    for prog in progs:
        po_map = {
            p.id: p.code
            for p in db.execute(
                select(ProgramOutcome).where(ProgramOutcome.programme_id == prog.id)
            ).scalars()
        }
        pso_map = {
            p.id: p.code
            for p in db.execute(
                select(ProgramSpecificOutcome).where(ProgramSpecificOutcome.programme_id == prog.id)
            ).scalars()
        }
        for s in db.execute(
            select(ProgramAttainmentSnapshot).where(
                ProgramAttainmentSnapshot.programme_id == prog.id,
                ProgramAttainmentSnapshot.academic_year_id == academic_year_id,
            )
        ).scalars():
            if s.po_id and s.po_id in po_map:
                po_levels.setdefault(po_map[s.po_id], []).append(float(s.final_level))
            elif s.pso_id and s.pso_id in pso_map:
                pso_levels.setdefault(pso_map[s.pso_id], []).append(float(s.final_level))

    po_summary = {k: round(sum(v) / len(v), 2) for k, v in sorted(po_levels.items())}
    pso_summary = {k: round(sum(v) / len(v), 2) for k, v in sorted(pso_levels.items())}
    mean_po = round(sum(po_summary.values()) / len(po_summary), 2) if po_summary else None
    return {
        "department_id": str(dept.id),
        "department_code": dept.code,
        "department_name": dept.name,
        "approved_subjects": len(approved_reports),
        "total_subjects": total_subjects,
        "po_attainment": po_summary,
        "pso_attainment": pso_summary,
        "mean_po": mean_po,
        "has_approved_reports": len(approved_reports) > 0,
    }


@router.get("/departments/{department_id}/attainment")
def get_admin_department_attainment(
    department_id: uuid.UUID,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict:
    dept = db.get(Department, department_id)
    if dept is None or dept.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Department not found.", 404)
    ay = _current_year(db, current_user.institution_id)
    data = _dept_approved_attainment(db, dept=dept, academic_year_id=ay.id)
    data["academic_year"] = ay.label
    return data


@router.get("/nba-rollup")
def get_nba_rollup(
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict:
    ay = _current_year(db, current_user.institution_id)
    depts = (
        db.execute(
            select(Department)
            .where(Department.institution_id == current_user.institution_id)
            .order_by(Department.code)
        )
        .scalars()
        .all()
    )
    dept_rows = [_dept_approved_attainment(db, dept=d, academic_year_id=ay.id) for d in depts]

    po_bucket: dict[str, list[float]] = {}
    for row in dept_rows:
        for po_code, val in row["po_attainment"].items():
            po_bucket.setdefault(po_code, []).append(val)
    institution_po = {k: round(sum(v) / len(v), 2) for k, v in sorted(po_bucket.items())}
    mean_po_vals = [r["mean_po"] for r in dept_rows if r["mean_po"] is not None]
    institution_mean_po = round(sum(mean_po_vals) / len(mean_po_vals), 2) if mean_po_vals else None
    return {
        "academic_year": ay.label,
        "approved_total": sum(r["approved_subjects"] for r in dept_rows),
        "subjects_total": sum(r["total_subjects"] for r in dept_rows),
        "institution_mean_po": institution_mean_po,
        "institution_po": institution_po,
        "departments": dept_rows,
    }


@router.post("/nba-rollup/export")
def export_nba_rollup(
    format: str = Query(default="pdf", pattern="^(pdf|xlsx)$"),
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Response:
    data = get_nba_rollup(current_user, db)
    rows = [
        {
            "Department": f"{d['department_name']} ({d['department_code']})",
            "Approved / Total": f"{d['approved_subjects']} / {d['total_subjects']}",
            "Mean PO": f"{d['mean_po']:.2f}" if d["mean_po"] is not None else "No approved reports",
        }
        for d in data["departments"]
    ]
    if format == "xlsx":
        return Response(
            content=build_rollup_xlsx("NBA_Rollup", rows),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="POORNA_NBA_Rollup.xlsx"'},
        )
    return Response(
        content=build_rollup_pdf(
            "POORNA — Institution NBA Roll-up Report",
            f"Academic Year {data['academic_year']} · Approved reports: "
            f"{data['approved_total']} / {data['subjects_total']}",
            rows,
        ),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="POORNA_NBA_Rollup.pdf"'},
    )
