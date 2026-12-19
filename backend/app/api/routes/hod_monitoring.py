"""HoD approvals queue, report approve/return/reopen, snapshot roll-up & monitoring APIs."""

import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_hod
from app.api.routes.teacher_workflow import build_subject_report_data
from app.core.errors import AppError
from app.models.attainment import (
    AttainmentRun,
    PoAttainmentResult,
    ProgramAttainmentSnapshot,
    PsoAttainmentResult,
    WeakCoFlag,
)
from app.models.curriculum import CourseOutcome, Subject
from app.models.enums import ReportStatus, Severity
from app.models.org import AcademicYear, Department, Institution, User
from app.models.programme import Programme, ProgramOutcome, ProgramSpecificOutcome
from app.models.remedial import RemedialAction, RemedialOutcome
from app.models.reports import SubjectReport
from app.services.attainment.engine import compute_programme_rollup
from app.services.attainment.loader import load_settings_for_department
from app.services.audit import write_audit_log
from app.services.reports.excel_export import build_rollup_xlsx, build_subject_report_xlsx
from app.services.reports.nba_pdf import build_rollup_pdf, build_subject_report_pdf

router = APIRouter(prefix="/hod", tags=["hod-monitoring"])


class ApproveRequest(BaseModel):
    remarks: str | None = Field(default=None, max_length=1000)


class RemarksRequiredRequest(BaseModel):
    remarks: str = Field(min_length=3, max_length=1000)


def _require_hod_dept(db: Session, current_user: User) -> Department:
    if current_user.department_id is None:
        raise AppError("NO_DEPARTMENT", "HoD account is not linked to a department.", 400)
    dept = db.get(Department, current_user.department_id)
    if dept is None:
        raise AppError("NOT_FOUND", "Department not found.", 404)
    return dept


def _current_year(db: Session, institution_id: uuid.UUID) -> AcademicYear:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    ay = db.get(AcademicYear, inst.current_academic_year_id)
    if ay is None:
        raise AppError("NO_ACADEMIC_YEAR", "Current academic year not found.", 400)
    return ay


def recompute_programme_snapshots(
    db: Session,
    *,
    programme: Programme,
    academic_year_id: uuid.UUID,
) -> None:
    """Recompute program_attainment_snapshots strictly from APPROVED subject reports."""
    settings_in = load_settings_for_department(db, programme.department_id)

    old_snaps = (
        db.execute(
            select(ProgramAttainmentSnapshot).where(
                ProgramAttainmentSnapshot.programme_id == programme.id,
                ProgramAttainmentSnapshot.academic_year_id == academic_year_id,
            )
        )
        .scalars()
        .all()
    )
    for row in old_snaps:
        db.delete(row)
    db.flush()

    approved_reports = db.execute(
        select(SubjectReport, Subject)
        .join(Subject, Subject.id == SubjectReport.subject_id)
        .where(
            Subject.programme_id == programme.id,
            SubjectReport.academic_year_id == academic_year_id,
            SubjectReport.status == ReportStatus.approved,
        )
    ).all()
    if not approved_reports:
        return

    po_values: dict[uuid.UUID, list[tuple[float, float]]] = {}
    pso_values: dict[uuid.UUID, list[tuple[float, float]]] = {}

    for report, subject in approved_reports:
        credits = float(subject.credits)
        for pr in db.execute(
            select(PoAttainmentResult).where(PoAttainmentResult.run_id == report.attainment_run_id)
        ).scalars():
            po_values.setdefault(pr.po_id, []).append((float(pr.course_level), credits))
        for psr in db.execute(
            select(PsoAttainmentResult).where(
                PsoAttainmentResult.run_id == report.attainment_run_id
            )
        ).scalars():
            pso_values.setdefault(psr.pso_id, []).append((float(psr.course_level), credits))

    now = datetime.now(UTC)
    for po_id, pairs in po_values.items():
        direct, indirect, final = compute_programme_rollup(
            pairs,
            weighting=settings_in.rollup_weighting,
            direct_weight=settings_in.direct_weight,
            indirect_weight=settings_in.indirect_weight,
        )
        db.add(
            ProgramAttainmentSnapshot(
                programme_id=programme.id,
                academic_year_id=academic_year_id,
                po_id=po_id,
                pso_id=None,
                direct_level=Decimal(f"{direct:.3f}"),
                indirect_level=Decimal(f"{indirect:.3f}") if indirect is not None else None,
                final_level=Decimal(f"{final:.3f}"),
                subjects_counted=len(pairs),
                computed_at=now,
            )
        )
    for pso_id, pairs in pso_values.items():
        direct, indirect, final = compute_programme_rollup(
            pairs,
            weighting=settings_in.rollup_weighting,
            direct_weight=settings_in.direct_weight,
            indirect_weight=settings_in.indirect_weight,
        )
        db.add(
            ProgramAttainmentSnapshot(
                programme_id=programme.id,
                academic_year_id=academic_year_id,
                po_id=None,
                pso_id=pso_id,
                direct_level=Decimal(f"{direct:.3f}"),
                indirect_level=Decimal(f"{indirect:.3f}") if indirect is not None else None,
                final_level=Decimal(f"{final:.3f}"),
                subjects_counted=len(pairs),
                computed_at=now,
            )
        )
    db.flush()


@router.get("/reports")
def list_department_reports(
    status: ReportStatus | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[dict]:
    dept = _require_hod_dept(db, current_user)
    stmt = (
        select(SubjectReport, Subject, User)
        .join(Subject, Subject.id == SubjectReport.subject_id)
        .join(User, User.id == SubjectReport.submitted_by)
        .where(Subject.department_id == dept.id)
    )
    if status is not None:
        stmt = stmt.where(SubjectReport.status == status)
    rows = db.execute(stmt.order_by(SubjectReport.updated_at.desc())).all()
    items: list[dict] = []
    for rep, subj, teacher in rows:
        weak_count = len(
            db.execute(select(WeakCoFlag.id).where(WeakCoFlag.run_id == rep.attainment_run_id))
            .scalars()
            .all()
        )
        items.append(
            {
                "id": str(rep.id),
                "subject_id": str(subj.id),
                "subject_code": subj.code,
                "subject_name": subj.name,
                "teacher_name": teacher.full_name,
                "status": rep.status.value,
                "version": rep.version,
                "weak_cos_count": weak_count,
                "submitted_at": rep.submitted_at.isoformat() if rep.submitted_at else None,
                "reviewed_at": rep.reviewed_at.isoformat() if rep.reviewed_at else None,
                "hod_remarks": rep.hod_remarks,
            }
        )
    return items


@router.get("/reports/{report_id}")
def get_report_detail(
    report_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    rep = db.get(SubjectReport, report_id)
    if rep is None:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    subj = db.get(Subject, rep.subject_id)
    if subj is None or subj.department_id != dept.id:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    ay = db.get(AcademicYear, rep.academic_year_id)
    teacher = db.get(User, rep.submitted_by)
    if ay is None:
        raise AppError("NOT_FOUND", "Academic year not found.", 404)
    return build_subject_report_data(
        db, subject=subj, academic_year=ay, faculty_name=teacher.full_name if teacher else "—"
    )


@router.get("/reports/{report_id}/download")
def download_hod_report(
    report_id: uuid.UUID,
    format: str = Query(default="pdf", pattern="^(pdf|xlsx)$"),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> Response:
    data = get_report_detail(report_id, current_user, db)
    code = re.sub(r"[^A-Za-z0-9._-]+", "_", str(data.get("subject", {}).get("code", "subject")))
    if format == "xlsx":
        return Response(
            content=build_subject_report_xlsx(data),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{code}_OBE_Report.xlsx"'},
        )
    return Response(
        content=build_subject_report_pdf(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{code}_OBE_Report.pdf"'},
    )


@router.post("/reports/{report_id}/approve")
def approve_report(
    report_id: uuid.UUID,
    payload: ApproveRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    rep = db.get(SubjectReport, report_id)
    if rep is None:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    subj = db.get(Subject, rep.subject_id)
    if subj is None or subj.department_id != dept.id:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    if rep.status != ReportStatus.submitted:
        raise AppError("INVALID_STATE", "Only submitted reports can be approved.", 409)

    rep.status = ReportStatus.approved
    rep.reviewed_by = current_user.id
    rep.reviewed_at = datetime.now(UTC)
    if payload.remarks is not None:
        rep.hod_remarks = payload.remarks.strip() or None
    db.flush()

    prog = db.get(Programme, subj.programme_id)
    if prog is not None:
        recompute_programme_snapshots(db, programme=prog, academic_year_id=rep.academic_year_id)

    write_audit_log(
        db,
        action="report.approve",
        entity_type="subject_report",
        entity_id=rep.id,
        actor=current_user,
        after={"subject_code": subj.code, "status": "approved", "remarks": rep.hod_remarks},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": str(rep.id), "status": rep.status.value}


@router.post("/reports/{report_id}/return")
def return_report(
    report_id: uuid.UUID,
    payload: RemarksRequiredRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    rep = db.get(SubjectReport, report_id)
    if rep is None:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    subj = db.get(Subject, rep.subject_id)
    if subj is None or subj.department_id != dept.id:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    if rep.status != ReportStatus.submitted:
        raise AppError("INVALID_STATE", "Only submitted reports can be returned.", 409)

    rep.status = ReportStatus.returned
    rep.reviewed_by = current_user.id
    rep.reviewed_at = datetime.now(UTC)
    rep.hod_remarks = payload.remarks.strip()
    write_audit_log(
        db,
        action="report.return",
        entity_type="subject_report",
        entity_id=rep.id,
        actor=current_user,
        after={"subject_code": subj.code, "status": "returned", "remarks": rep.hod_remarks},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": str(rep.id), "status": rep.status.value}


@router.post("/reports/{report_id}/reopen")
def reopen_report(
    report_id: uuid.UUID,
    payload: RemarksRequiredRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    rep = db.get(SubjectReport, report_id)
    if rep is None:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    subj = db.get(Subject, rep.subject_id)
    if subj is None or subj.department_id != dept.id:
        raise AppError("NOT_FOUND", "Report not found.", 404)
    if rep.status != ReportStatus.approved:
        raise AppError("INVALID_STATE", "Only approved reports can be reopened.", 409)

    rep.status = ReportStatus.returned
    rep.reviewed_by = current_user.id
    rep.reviewed_at = datetime.now(UTC)
    rep.hod_remarks = payload.remarks.strip()
    db.flush()

    prog = db.get(Programme, subj.programme_id)
    if prog is not None:
        recompute_programme_snapshots(db, programme=prog, academic_year_id=rep.academic_year_id)

    write_audit_log(
        db,
        action="report.reopen",
        entity_type="subject_report",
        entity_id=rep.id,
        actor=current_user,
        after={"subject_code": subj.code, "status": "returned", "remarks": rep.hod_remarks},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": str(rep.id), "status": rep.status.value}


def _programme_attainment_rows(
    db: Session,
    *,
    dept: Department,
    programme_id: uuid.UUID | None,
    academic_year_id: uuid.UUID,
    outcome_kind: str,  # "po" | "pso"
) -> dict[str, Any]:
    prog = (
        db.get(Programme, programme_id)
        if programme_id
        else db.execute(
            select(Programme).where(Programme.department_id == dept.id).limit(1)
        ).scalar_one_or_none()
    )
    if prog is None or prog.department_id != dept.id:
        return {"programme": None, "items": [], "approved_subjects_count": 0}

    snaps = (
        db.execute(
            select(ProgramAttainmentSnapshot).where(
                ProgramAttainmentSnapshot.programme_id == prog.id,
                ProgramAttainmentSnapshot.academic_year_id == academic_year_id,
                (
                    ProgramAttainmentSnapshot.po_id.is_not(None)
                    if outcome_kind == "po"
                    else ProgramAttainmentSnapshot.pso_id.is_not(None)
                ),
            )
        )
        .scalars()
        .all()
    )

    meta_map = (
        {
            p.id: (p.code, p.title)
            for p in db.execute(
                select(ProgramOutcome).where(ProgramOutcome.programme_id == prog.id)
            ).scalars()
        }
        if outcome_kind == "po"
        else {
            p.id: (p.code, p.title)
            for p in db.execute(
                select(ProgramSpecificOutcome).where(ProgramSpecificOutcome.programme_id == prog.id)
            ).scalars()
        }
    )

    approved_count = len(
        db.execute(
            select(SubjectReport.id)
            .join(Subject, Subject.id == SubjectReport.subject_id)
            .where(
                Subject.programme_id == prog.id,
                SubjectReport.academic_year_id == academic_year_id,
                SubjectReport.status == ReportStatus.approved,
            )
        )
        .scalars()
        .all()
    )

    items = []
    for s in snaps:
        oid = s.po_id if outcome_kind == "po" else s.pso_id
        code, title = meta_map.get(oid, ("", "")) if oid else ("", "")
        items.append(
            {
                "id": str(oid),
                "code": code,
                "title": title,
                "direct_level": float(s.direct_level),
                "indirect_level": float(s.indirect_level) if s.indirect_level is not None else None,
                "final_level": float(s.final_level),
                "subjects_counted": s.subjects_counted,
            }
        )
    items.sort(key=lambda x: x["code"])
    return {
        "programme": {"id": str(prog.id), "name": prog.name},
        "approved_subjects_count": approved_count,
        "items": items,
    }


@router.get("/attainment/pos")
def get_hod_po_attainment(
    programme_id: uuid.UUID | None = Query(default=None),
    academic_year_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    if academic_year_id is not None:
        ay = db.get(AcademicYear, academic_year_id)
        if ay is None or ay.institution_id != current_user.institution_id:
            raise AppError("NOT_FOUND", "Academic year not found.", 404)
        ay_id = ay.id
    else:
        ay_id = _current_year(db, current_user.institution_id).id
    return _programme_attainment_rows(
        db, dept=dept, programme_id=programme_id, academic_year_id=ay_id, outcome_kind="po"
    )


@router.get("/attainment/psos")
def get_hod_pso_attainment(
    programme_id: uuid.UUID | None = Query(default=None),
    academic_year_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    if academic_year_id is not None:
        ay = db.get(AcademicYear, academic_year_id)
        if ay is None or ay.institution_id != current_user.institution_id:
            raise AppError("NOT_FOUND", "Academic year not found.", 404)
        ay_id = ay.id
    else:
        ay_id = _current_year(db, current_user.institution_id).id
    return _programme_attainment_rows(
        db, dept=dept, programme_id=programme_id, academic_year_id=ay_id, outcome_kind="pso"
    )


@router.get("/weak-cos")
def list_department_weak_cos(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[dict]:
    dept = _require_hod_dept(db, current_user)
    subjects = db.execute(select(Subject).where(Subject.department_id == dept.id)).scalars().all()
    if not subjects:
        return []
    sev_order = {Severity.critical: 0, Severity.moderate: 1, Severity.mild: 2}
    out: list[dict] = []
    for subj in subjects:
        run = db.execute(
            select(AttainmentRun)
            .where(AttainmentRun.subject_id == subj.id)
            .order_by(AttainmentRun.run_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if run is None:
            continue
        co_map = {
            c.id: c.code
            for c in db.execute(
                select(CourseOutcome).where(CourseOutcome.subject_id == subj.id)
            ).scalars()
        }
        for w in db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == run.id)).scalars():
            out.append(
                {
                    "flag_id": str(w.id),
                    "subject_id": str(subj.id),
                    "subject_code": subj.code,
                    "subject_name": subj.name,
                    "co_code": co_map.get(w.course_outcome_id, ""),
                    "severity": w.severity.value,
                    "gap": float(w.gap),
                    "probable_causes": w.probable_causes,
                    "status": w.status.value,
                    "_order": sev_order.get(w.severity, 3),
                }
            )
    out.sort(key=lambda x: (x["_order"], -x["gap"]))
    for row in out:
        row.pop("_order", None)
    return out


@router.get("/improvement")
def list_improvement_subjects(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[dict]:
    dept = _require_hod_dept(db, current_user)
    rows = db.execute(
        select(RemedialAction, Subject)
        .join(Subject, Subject.id == RemedialAction.subject_id)
        .where(Subject.department_id == dept.id)
    ).all()
    grouped: dict[uuid.UUID, dict] = {}
    for act, subj in rows:
        item = grouped.setdefault(
            subj.id,
            {
                "subject_id": str(subj.id),
                "subject_code": subj.code,
                "subject_name": subj.name,
                "actions_count": 0,
                "completed_count": 0,
            },
        )
        item["actions_count"] += 1
        if act.status.value == "completed":
            item["completed_count"] += 1
    return list(grouped.values())


@router.get("/improvement/{subject_id}")
def get_subject_improvement(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    subj = db.get(Subject, subject_id)
    if subj is None or subj.department_id != dept.id:
        raise AppError("NOT_FOUND", "Subject not found.", 404)
    co_map = {
        c.id: c.code
        for c in db.execute(select(CourseOutcome).where(CourseOutcome.subject_id == subj.id))
        .scalars()
        .all()
    }
    actions = (
        db.execute(select(RemedialAction).where(RemedialAction.subject_id == subj.id))
        .scalars()
        .all()
    )
    items = []
    for a in actions:
        outcomes = (
            db.execute(select(RemedialOutcome).where(RemedialOutcome.remedial_action_id == a.id))
            .scalars()
            .all()
        )
        items.append(
            {
                "id": str(a.id),
                "co_code": co_map.get(a.course_outcome_id, ""),
                "title": a.title,
                "type": a.type.value,
                "status": a.status.value,
                "outcomes": [
                    {
                        "pre_level": float(o.pre_level),
                        "post_level": float(o.post_level),
                        "measured_on": o.measured_on.isoformat(),
                        "notes": o.notes,
                    }
                    for o in outcomes
                ],
            }
        )
    return {"subject": {"id": str(subj.id), "code": subj.code, "name": subj.name}, "actions": items}


@router.post("/department-report/export")
def export_department_report(
    format: str = Query(default="pdf", pattern="^(pdf|xlsx)$"),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> Response:
    dept = _require_hod_dept(db, current_user)
    ay = _current_year(db, current_user.institution_id)
    po_data = _programme_attainment_rows(
        db, dept=dept, programme_id=None, academic_year_id=ay.id, outcome_kind="po"
    )
    rows = [
        {
            "Code": r["code"],
            "Outcome": r["title"],
            "Direct": f"{r['direct_level']:.2f}",
            "Final": f"{r['final_level']:.2f}",
            "Subjects Counted": r["subjects_counted"],
        }
        for r in po_data["items"]
    ]
    if format == "xlsx":
        return Response(
            content=build_rollup_xlsx(f"{dept.code}_NBA", rows),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{dept.code}_NBA_Report.xlsx"'},
        )
    return Response(
        content=build_rollup_pdf(
            f"{dept.name} ({dept.code}) — NBA Attainment Report",
            (
                f"Academic Year {ay.label} · Approved subjects counted: "
                f"{po_data['approved_subjects_count']}"
            ),
            rows,
        ),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dept.code}_NBA_Report.pdf"'},
    )
