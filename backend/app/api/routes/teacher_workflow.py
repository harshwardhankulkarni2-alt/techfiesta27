"""Teacher remedial actions, materials/students lists, validation log, and report submit/export."""

import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_subject_access, require_teacher
from app.core.config import settings
from app.core.errors import AppError
from app.models.ai import AISuggestion
from app.models.assessments import Enrollment, Student
from app.models.attainment import (
    AttainmentRun,
    CoAttainmentResult,
    PoAttainmentResult,
    PsoAttainmentResult,
    WeakCoFlag,
)
from app.models.curriculum import CourseOutcome, Subject, SubjectAssignment
from app.models.enums import (
    RemedialSource,
    RemedialStatus,
    RemedialType,
    ReportStatus,
    ReviewStatus,
    ValidationSeverity,
    WeakCoStatus,
)
from app.models.org import AcademicYear, Institution, User
from app.models.programme import ProgramOutcome, ProgramSpecificOutcome
from app.models.remedial import RemedialAction, RemedialOutcome
from app.models.reports import SubjectReport
from app.models.uploads import TeachingMaterial, UploadBatch, ValidationError
from app.services.attainment.engine import compute_input_fingerprint
from app.services.attainment.loader import load_engine_inputs, load_settings_for_department
from app.services.audit import write_audit_log
from app.services.reports.excel_export import build_subject_report_xlsx
from app.services.reports.nba_pdf import build_subject_report_pdf

router = APIRouter(prefix="/teacher", tags=["teacher-workflow"])


class RemedialCreateRequest(BaseModel):
    weak_co_flag_id: uuid.UUID
    course_outcome_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=2000)
    type: RemedialType = RemedialType.remedial_session
    planned_date: date | None = None
    target_student_count: int | None = Field(default=None, ge=0)


class RemedialUpdateRequest(BaseModel):
    status: RemedialStatus | None = None
    planned_date: date | None = None
    completed_date: date | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=2000)


class RemedialOutcomeRequest(BaseModel):
    pre_level: Decimal = Field(ge=0, le=3)
    post_level: Decimal = Field(ge=0, le=3)
    measured_on: date
    notes: str | None = Field(default=None, max_length=1000)


def _current_year(db: Session, institution_id: uuid.UUID) -> AcademicYear:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    ay = db.get(AcademicYear, inst.current_academic_year_id)
    if ay is None:
        raise AppError("NO_ACADEMIC_YEAR", "Current academic year not found.", 400)
    return ay


def build_subject_report_data(
    db: Session,
    *,
    subject: Subject,
    academic_year: AcademicYear,
    faculty_name: str,
) -> dict[str, Any]:
    inst = db.get(Institution, academic_year.institution_id)
    settings_in = load_settings_for_department(db, subject.department_id)
    latest_run = db.execute(
        select(AttainmentRun)
        .where(
            AttainmentRun.subject_id == subject.id,
            AttainmentRun.academic_year_id == academic_year.id,
        )
        .order_by(AttainmentRun.run_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    report = db.execute(
        select(SubjectReport)
        .where(
            SubjectReport.subject_id == subject.id,
            SubjectReport.academic_year_id == academic_year.id,
        )
        .order_by(SubjectReport.version.desc())
        .limit(1)
    ).scalar_one_or_none()

    co_map = {
        c.id: c.code
        for c in db.execute(select(CourseOutcome).where(CourseOutcome.subject_id == subject.id))
        .scalars()
        .all()
    }
    po_map = {
        p.id: p.code
        for p in db.execute(
            select(ProgramOutcome).where(ProgramOutcome.programme_id == subject.programme_id)
        )
        .scalars()
        .all()
    }
    pso_map = {
        p.id: p.code
        for p in db.execute(
            select(ProgramSpecificOutcome).where(
                ProgramSpecificOutcome.programme_id == subject.programme_id
            )
        )
        .scalars()
        .all()
    }

    co_results: list[dict] = []
    po_results: list[dict] = []
    pso_results: list[dict] = []
    weak_cos: list[dict] = []
    is_stale = False

    if latest_run is not None:
        inputs, _ = load_engine_inputs(db, subject=subject, academic_year_id=academic_year.id)
        is_stale = compute_input_fingerprint(inputs, settings_in) != latest_run.input_fingerprint

        for r in db.execute(
            select(CoAttainmentResult).where(CoAttainmentResult.run_id == latest_run.id)
        ).scalars():
            co_results.append(
                {
                    "co_id": str(r.course_outcome_id),
                    "co": co_map.get(r.course_outcome_id, ""),
                    "students_evaluated": r.students_evaluated,
                    "internal_pct": float(r.internal_pct_attained)
                    if r.internal_pct_attained is not None
                    else None,
                    "internal_level": float(r.internal_level)
                    if r.internal_level is not None
                    else None,
                    "end_sem_pct": float(r.end_sem_pct_attained)
                    if r.end_sem_pct_attained is not None
                    else None,
                    "end_sem_level": float(r.end_sem_level)
                    if r.end_sem_level is not None
                    else None,
                    "direct_level": float(r.direct_level) if r.direct_level is not None else None,
                    "indirect_level": float(r.indirect_level)
                    if r.indirect_level is not None
                    else None,
                    "final_level": float(r.final_level) if r.final_level is not None else None,
                    "target": float(r.target_level),
                    "is_weak": r.is_weak,
                    "severity": r.severity.value if r.severity else None,
                }
            )
        for p in db.execute(
            select(PoAttainmentResult).where(PoAttainmentResult.run_id == latest_run.id)
        ).scalars():
            po_results.append(
                {
                    "po_id": str(p.po_id),
                    "po": po_map.get(p.po_id, ""),
                    "course_level": float(p.course_level),
                    "contributing_cos": p.contributing_cos,
                }
            )
        for p in db.execute(
            select(PsoAttainmentResult).where(PsoAttainmentResult.run_id == latest_run.id)
        ).scalars():
            pso_results.append(
                {
                    "pso_id": str(p.pso_id),
                    "pso": pso_map.get(p.pso_id, ""),
                    "course_level": float(p.course_level),
                    "contributing_cos": p.contributing_cos,
                }
            )
        for w in db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == latest_run.id)).scalars():
            weak_cos.append(
                {
                    "flag_id": str(w.id),
                    "co_id": str(w.course_outcome_id),
                    "co": co_map.get(w.course_outcome_id, ""),
                    "severity": w.severity.value,
                    "gap": float(w.gap),
                    "probable_causes": w.probable_causes,
                    "status": w.status.value,
                }
            )

    remedials = (
        db.execute(select(RemedialAction).where(RemedialAction.subject_id == subject.id))
        .scalars()
        .all()
    )
    rem_items = [
        {
            "id": str(r.id),
            "co_code": co_map.get(r.course_outcome_id, ""),
            "type": r.type.value,
            "title": r.title,
            "description": r.description,
            "status": r.status.value,
            "source": r.source.value,
        }
        for r in remedials
    ]

    sugs = (
        db.execute(select(AISuggestion).where(AISuggestion.subject_id == subject.id))
        .scalars()
        .all()
    )
    reviewed = [s for s in sugs if s.review_status != ReviewStatus.pending]
    approved = sum(1 for s in reviewed if s.review_status == ReviewStatus.approved)
    edited = sum(1 for s in reviewed if s.review_status == ReviewStatus.edited)
    rejected = sum(1 for s in reviewed if s.review_status == ReviewStatus.rejected)
    pending_ai = len(sugs) - len(reviewed)

    unresolved_errors = (
        db.execute(
            select(ValidationError).where(
                ValidationError.subject_id == subject.id,
                ValidationError.severity == ValidationSeverity.error,
                ValidationError.resolved.is_(False),
            )
        )
        .scalars()
        .all()
    )

    covered_weak_flag_ids = {r.weak_co_flag_id for r in remedials}
    missing_remedial = [
        w["co"] for w in weak_cos if uuid.UUID(w["flag_id"]) not in covered_weak_flag_ids
    ]

    blockers: list[dict[str, str]] = []
    if latest_run is None:
        blockers.append(
            {"code": "NO_RUN", "message": "Attainment has not been run yet.", "tab": "attainment"}
        )
    elif is_stale:
        blockers.append(
            {
                "code": "STALE_RUN",
                "message": "Data changed since the last attainment run. Re-run attainment.",
                "tab": "attainment",
            }
        )
    if pending_ai > 0:
        blockers.append(
            {
                "code": "PENDING_AI",
                "message": f"{pending_ai} AI suggestion(s) awaiting review.",
                "tab": "review",
            }
        )
    if unresolved_errors:
        blockers.append(
            {
                "code": "VALIDATION_ERRORS",
                "message": f"{len(unresolved_errors)} unresolved error-level validation issue(s).",
                "tab": "assessments",
            }
        )
    if missing_remedial:
        blockers.append(
            {
                "code": "MISSING_REMEDIAL",
                "message": f"Add a remedial plan for weak CO(s): {', '.join(missing_remedial)}.",
                "tab": "remedial",
            }
        )

    return {
        "institution": {"name": inst.name if inst else "POORNA", "city": inst.city if inst else ""},
        "subject": {
            "id": str(subject.id),
            "code": subject.code,
            "name": subject.name,
            "semester": subject.semester,
        },
        "academic_year": academic_year.label,
        "faculty_name": faculty_name,
        "engine_version": latest_run.engine_version if latest_run else "1.0.0",
        "run_id": str(latest_run.id) if latest_run else None,
        "is_stale": is_stale,
        "report_id": str(report.id) if report else None,
        "report_status": report.status.value if report else "draft",
        "report_version": report.version if report else 0,
        "hod_remarks": report.hod_remarks if report else None,
        "method": settings_in.model_dump(),
        "co_results": co_results,
        "po_results": po_results,
        "pso_results": pso_results,
        "weak_cos": weak_cos,
        "remedial_actions": rem_items,
        "ai_metrics": {
            "total": len(sugs),
            "pending": pending_ai,
            "approved": approved,
            "edited": edited,
            "rejected": rejected,
            "agreement_rate": round(approved / len(reviewed), 3) if reviewed else None,
        },
        "submission_blockers": blockers,
        "can_submit": len(blockers) == 0
        and (report is None or report.status in {ReportStatus.draft, ReportStatus.returned}),
    }


def _material_file_path(batch: UploadBatch | None) -> Path | None:
    if batch is None or not batch.stored_path:
        return None
    try:
        root = Path(settings.upload_dir).resolve()
        candidate = Path(batch.stored_path).resolve()
        if candidate.is_relative_to(root) and candidate.exists() and candidate.is_file():
            return candidate
    except OSError:
        return None
    return None


# ── Materials & Students lists ──
@router.get("/subjects/{subject_id}/materials")
def list_materials(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    rows = (
        db.execute(
            select(TeachingMaterial)
            .where(TeachingMaterial.subject_id == subject.id)
            .order_by(TeachingMaterial.created_at.desc())
        )
        .scalars()
        .all()
    )
    batch_ids = [m.upload_batch_id for m in rows]
    batch_map = (
        {
            b.id: b
            for b in db.execute(select(UploadBatch).where(UploadBatch.id.in_(batch_ids))).scalars()
        }
        if batch_ids
        else {}
    )
    return [
        {
            "id": str(m.id),
            "title": m.title,
            "unit_no": m.unit_no,
            "slide_count": m.slide_count,
            "chars": len(m.extracted_text or ""),
            "original_filename": batch_map[m.upload_batch_id].original_filename
            if m.upload_batch_id in batch_map
            else None,
            "mime": batch_map[m.upload_batch_id].mime if m.upload_batch_id in batch_map else None,
            "has_file": _material_file_path(batch_map.get(m.upload_batch_id)) is not None,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.get("/materials/{material_id}")
def get_material_detail(
    material_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    mat = db.get(TeachingMaterial, material_id)
    if mat is None:
        raise AppError("NOT_FOUND", "Material not found.", 404)
    require_subject_access(db, subject_id=mat.subject_id, current_user=current_user)
    batch = db.get(UploadBatch, mat.upload_batch_id)
    return {
        "id": str(mat.id),
        "title": mat.title,
        "unit_no": mat.unit_no,
        "slide_count": mat.slide_count,
        "extracted_text": mat.extracted_text or "",
        "inferred_topics": mat.inferred_topics or [],
        "inferred_bloom_levels": mat.inferred_bloom_levels or [],
        "original_filename": batch.original_filename if batch else None,
        "mime": batch.mime if batch else None,
        "size_bytes": batch.size_bytes if batch else None,
        "has_file": _material_file_path(batch) is not None,
        "created_at": mat.created_at.isoformat(),
    }


@router.get("/materials/{material_id}/file")
def get_material_file(
    material_id: uuid.UUID,
    download: bool = Query(default=False),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> FileResponse:
    mat = db.get(TeachingMaterial, material_id)
    if mat is None:
        raise AppError("NOT_FOUND", "Material not found.", 404)
    require_subject_access(db, subject_id=mat.subject_id, current_user=current_user)
    batch = db.get(UploadBatch, mat.upload_batch_id)
    file_path = _material_file_path(batch)
    if file_path is None or batch is None:
        raise AppError(
            "FILE_NOT_AVAILABLE",
            "Original file is not stored on disk for this record.",
            404,
        )
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", batch.original_filename or file_path.name)
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type=batch.mime or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/subjects/{subject_id}/students")
def list_enrolled_students(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay = _current_year(db, current_user.institution_id)
    rows = (
        db.execute(
            select(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(Enrollment.subject_id == subject.id, Enrollment.academic_year_id == ay.id)
            .order_by(Student.roll_no)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(s.id),
            "roll_no": s.roll_no,
            "pseudonym_name": s.pseudonym_name,
            "division": s.division,
        }
        for s in rows
    ]


@router.get("/validation-errors")
def cross_subject_validation_errors(
    resolved: bool | None = Query(default=None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    assigned = (
        db.execute(
            select(Subject)
            .join(SubjectAssignment, SubjectAssignment.subject_id == Subject.id)
            .where(SubjectAssignment.teacher_user_id == current_user.id)
            .distinct()
        )
        .scalars()
        .all()
    )
    if not assigned:
        return []
    subj_map = {s.id: s for s in assigned}
    stmt = select(ValidationError).where(ValidationError.subject_id.in_(list(subj_map.keys())))
    if resolved is not None:
        stmt = stmt.where(ValidationError.resolved.is_(resolved))
    rows = db.execute(stmt.order_by(ValidationError.created_at.desc()).limit(200)).scalars().all()
    return [
        {
            "id": str(e.id),
            "subject_id": str(e.subject_id) if e.subject_id else None,
            "subject_code": subj_map[e.subject_id].code if e.subject_id in subj_map else "",
            "row_ref": e.row_ref,
            "field": e.field,
            "error_code": e.error_code,
            "message": e.message,
            "severity": e.severity.value,
            "resolved": e.resolved,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


# ── Remedial Actions & Outcomes ──
@router.get("/subjects/{subject_id}/remedial")
def list_remedial(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay = _current_year(db, current_user.institution_id)
    co_map = {
        c.id: c.code
        for c in db.execute(select(CourseOutcome).where(CourseOutcome.subject_id == subject.id))
        .scalars()
        .all()
    }
    latest_run = db.execute(
        select(AttainmentRun)
        .where(AttainmentRun.subject_id == subject.id, AttainmentRun.academic_year_id == ay.id)
        .order_by(AttainmentRun.run_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    weak_flags = (
        db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == latest_run.id)).scalars().all()
        if latest_run
        else []
    )
    actions = (
        db.execute(
            select(RemedialAction)
            .where(RemedialAction.subject_id == subject.id)
            .order_by(RemedialAction.created_at.desc())
        )
        .scalars()
        .all()
    )
    outcomes_by_action: dict[uuid.UUID, list[dict]] = {}
    if actions:
        for o in db.execute(
            select(RemedialOutcome).where(
                RemedialOutcome.remedial_action_id.in_([a.id for a in actions])
            )
        ).scalars():
            outcomes_by_action.setdefault(o.remedial_action_id, []).append(
                {
                    "id": str(o.id),
                    "pre_level": float(o.pre_level),
                    "post_level": float(o.post_level),
                    "measured_on": o.measured_on.isoformat(),
                    "notes": o.notes,
                }
            )
    return {
        "weak_cos": [
            {
                "flag_id": str(w.id),
                "co_id": str(w.course_outcome_id),
                "co_code": co_map.get(w.course_outcome_id, ""),
                "severity": w.severity.value,
                "gap": float(w.gap),
                "probable_causes": w.probable_causes,
                "status": w.status.value,
            }
            for w in weak_flags
        ],
        "actions": [
            {
                "id": str(a.id),
                "weak_co_flag_id": str(a.weak_co_flag_id),
                "course_outcome_id": str(a.course_outcome_id),
                "co_code": co_map.get(a.course_outcome_id, ""),
                "title": a.title,
                "description": a.description,
                "type": a.type.value,
                "source": a.source.value,
                "status": a.status.value,
                "planned_date": a.planned_date.isoformat() if a.planned_date else None,
                "completed_date": a.completed_date.isoformat() if a.completed_date else None,
                "outcomes": outcomes_by_action.get(a.id, []),
            }
            for a in actions
        ],
    }


@router.post("/subjects/{subject_id}/remedial", status_code=201)
def create_remedial(
    subject_id: uuid.UUID,
    payload: RemedialCreateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    wf = db.get(WeakCoFlag, payload.weak_co_flag_id)
    if wf is None:
        raise AppError("NOT_FOUND", "Weak CO flag not found.", 404)
    wf_run = db.get(AttainmentRun, wf.run_id)
    if wf_run is None or wf_run.subject_id != subject.id:
        raise AppError("NOT_FOUND", "Weak CO flag not found for this subject.", 404)
    co = db.get(CourseOutcome, payload.course_outcome_id)
    if co is None or co.subject_id != subject.id:
        raise AppError("NOT_FOUND", "Course outcome not found for this subject.", 404)

    action = RemedialAction(
        weak_co_flag_id=wf.id,
        subject_id=subject.id,
        course_outcome_id=co.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        type=payload.type,
        source=RemedialSource.faculty,
        status=RemedialStatus.planned,
        planned_date=payload.planned_date,
        target_student_count=payload.target_student_count,
        created_by=current_user.id,
    )
    db.add(action)
    db.flush()
    if wf.status == WeakCoStatus.open:
        wf.status = WeakCoStatus.addressed
    write_audit_log(
        db,
        action="remedial.create",
        entity_type="remedial_action",
        entity_id=action.id,
        actor=current_user,
        after={"title": action.title, "type": action.type.value},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": str(action.id), "status": action.status.value}


@router.patch("/remedial/{action_id}")
def update_remedial(
    action_id: uuid.UUID,
    payload: RemedialUpdateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    action = db.get(RemedialAction, action_id)
    if action is None:
        raise AppError("NOT_FOUND", "Remedial action not found.", 404)
    require_subject_access(db, subject_id=action.subject_id, current_user=current_user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(action, field, value)
    write_audit_log(
        db,
        action="remedial.update",
        entity_type="remedial_action",
        entity_id=action.id,
        actor=current_user,
        after={"status": action.status.value},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"id": str(action.id), "status": action.status.value}


@router.post("/remedial/{action_id}/outcome", status_code=201)
def record_remedial_outcome(
    action_id: uuid.UUID,
    payload: RemedialOutcomeRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    action = db.get(RemedialAction, action_id)
    if action is None:
        raise AppError("NOT_FOUND", "Remedial action not found.", 404)
    require_subject_access(db, subject_id=action.subject_id, current_user=current_user)
    outcome = RemedialOutcome(
        remedial_action_id=action.id,
        pre_level=payload.pre_level,
        post_level=payload.post_level,
        measured_on=payload.measured_on,
        notes=payload.notes,
    )
    db.add(outcome)
    action.status = RemedialStatus.completed
    action.completed_date = payload.measured_on

    # Close weak CO flag if target met (docs/07 §5)
    co = db.get(CourseOutcome, action.course_outcome_id)
    wf = db.get(WeakCoFlag, action.weak_co_flag_id)
    if wf and co and payload.post_level >= co.target_level:
        wf.status = WeakCoStatus.closed

    write_audit_log(
        db,
        action="remedial.outcome",
        entity_type="remedial_action",
        entity_id=action.id,
        actor=current_user,
        after={"pre": float(payload.pre_level), "post": float(payload.post_level)},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "id": str(outcome.id),
        "pre_level": float(outcome.pre_level),
        "post_level": float(outcome.post_level),
    }


# ── Report Preview, Submit & Export ──
@router.get("/subjects/{subject_id}/report/preview")
def preview_subject_report(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay = _current_year(db, current_user.institution_id)
    return build_subject_report_data(
        db, subject=subject, academic_year=ay, faculty_name=current_user.full_name
    )


@router.post("/subjects/{subject_id}/report/submit")
def submit_subject_report(
    subject_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay = _current_year(db, current_user.institution_id)
    preview = build_subject_report_data(
        db, subject=subject, academic_year=ay, faculty_name=current_user.full_name
    )
    if preview["submission_blockers"]:
        raise AppError(
            "SUBMIT_PRECONDITIONS_FAILED",
            "; ".join(b["message"] for b in preview["submission_blockers"]),
            409,
        )

    existing = db.execute(
        select(SubjectReport)
        .where(
            SubjectReport.subject_id == subject.id,
            SubjectReport.academic_year_id == ay.id,
        )
        .order_by(SubjectReport.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if existing and existing.status == ReportStatus.returned:
        existing.attainment_run_id = uuid.UUID(preview["run_id"])
        existing.status = ReportStatus.submitted
        existing.submitted_by = current_user.id
        existing.submitted_at = now
        existing.version += 1
        report = existing
    elif existing and existing.status in {ReportStatus.submitted, ReportStatus.approved}:
        raise AppError("ALREADY_SUBMITTED", "Report is already submitted or approved.", 409)
    else:
        report = SubjectReport(
            subject_id=subject.id,
            academic_year_id=ay.id,
            division="All",
            attainment_run_id=uuid.UUID(preview["run_id"]),
            status=ReportStatus.submitted,
            submitted_by=current_user.id,
            submitted_at=now,
            version=1,
        )
        db.add(report)
    db.flush()

    write_audit_log(
        db,
        action="report.submit",
        entity_type="subject_report",
        entity_id=report.id,
        actor=current_user,
        after={"subject_code": subject.code, "version": report.version, "status": "submitted"},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"report_id": str(report.id), "status": report.status.value, "version": report.version}


@router.get("/subjects/{subject_id}/report/download")
def download_subject_report(
    subject_id: uuid.UUID,
    format: str = Query(default="pdf", pattern="^(pdf|xlsx)$"),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Response:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay = _current_year(db, current_user.institution_id)
    data = build_subject_report_data(
        db, subject=subject, academic_year=ay, faculty_name=current_user.full_name
    )
    safe_code = re.sub(r"[^A-Za-z0-9._-]+", "_", subject.code or "subject")
    if format == "xlsx":
        content = build_subject_report_xlsx(data)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{safe_code}_OBE_Report.xlsx"'},
        )
    content = build_subject_report_pdf(data)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_code}_OBE_Report.pdf"'},
    )
