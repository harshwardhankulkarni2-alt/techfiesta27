"""Teacher endpoints for CO-PO-PSO matrix, deterministic attainment runs, trace & gaps."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_subject_access, require_teacher
from app.core.errors import AppError
from app.models.assessments import Question, QuestionCoMap
from app.models.attainment import (
    AttainmentRun,
    CoAttainmentResult,
    PoAttainmentResult,
    PsoAttainmentResult,
    WeakCoFlag,
)
from app.models.curriculum import CoPoMapping, CoPsoMapping, CourseOutcome
from app.models.enums import MappingSource
from app.models.org import Institution, User
from app.models.programme import ProgramOutcome, ProgramSpecificOutcome
from app.services.attainment.engine import compute, compute_input_fingerprint
from app.services.attainment.gaps import analyze_gaps
from app.services.attainment.loader import (
    load_engine_inputs,
    load_settings_for_department,
    persist_attainment_run,
)
from app.services.audit import write_audit_log

router = APIRouter(prefix="/teacher", tags=["teacher-attainment"])


class QuestionCoWeightInput(BaseModel):
    course_outcome_id: uuid.UUID
    weight: Decimal = Field(gt=0, le=1)


def _current_year_id(db: Session, institution_id: uuid.UUID) -> uuid.UUID:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    return inst.current_academic_year_id


@router.get("/subjects/{subject_id}/mapping")
def get_mapping_matrix(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    cos = (
        db.execute(
            select(CourseOutcome)
            .where(
                CourseOutcome.subject_id == subject.id,
                CourseOutcome.academic_year_id == ay_id,
                CourseOutcome.is_current.is_(True),
            )
            .order_by(CourseOutcome.sort_order, CourseOutcome.code)
        )
        .scalars()
        .all()
    )
    co_ids = [c.id for c in cos]
    pos = (
        db.execute(
            select(ProgramOutcome)
            .where(ProgramOutcome.programme_id == subject.programme_id)
            .order_by(ProgramOutcome.sort_order, ProgramOutcome.code)
        )
        .scalars()
        .all()
    )
    psos = (
        db.execute(
            select(ProgramSpecificOutcome)
            .where(ProgramSpecificOutcome.programme_id == subject.programme_id)
            .order_by(ProgramSpecificOutcome.code)
        )
        .scalars()
        .all()
    )

    co_po: dict[str, dict[str, int]] = {str(c.id): {} for c in cos}
    co_pso: dict[str, dict[str, int]] = {str(c.id): {} for c in cos}
    if co_ids:
        for row in db.execute(
            select(CoPoMapping).where(CoPoMapping.course_outcome_id.in_(co_ids))
        ).scalars():
            co_po.setdefault(str(row.course_outcome_id), {})[str(row.po_id)] = row.strength
        for row in db.execute(
            select(CoPsoMapping).where(CoPsoMapping.course_outcome_id.in_(co_ids))
        ).scalars():
            co_pso.setdefault(str(row.course_outcome_id), {})[str(row.pso_id)] = row.strength

    return {
        "cos": [
            {
                "id": str(c.id),
                "code": c.code,
                "statement": c.statement,
                "bloom_level": c.bloom_level,
            }
            for c in cos
        ],
        "pos": [{"id": str(p.id), "code": p.code, "title": p.title} for p in pos],
        "psos": [{"id": str(p.id), "code": p.code, "title": p.title} for p in psos],
        "co_po_matrix": co_po,
        "co_pso_matrix": co_pso,
    }


@router.put("/subjects/{subject_id}/co-po-matrix")
def save_co_po_matrix(
    subject_id: uuid.UUID,
    matrix: dict[str, dict[str, int]],
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    valid_co_ids = {
        str(cid)
        for cid in db.execute(
            select(CourseOutcome.id).where(CourseOutcome.subject_id == subject.id)
        ).scalars()
    }
    valid_po_ids = {
        str(pid)
        for pid in db.execute(
            select(ProgramOutcome.id).where(ProgramOutcome.programme_id == subject.programme_id)
        ).scalars()
    }

    now = datetime.now(UTC)
    if valid_co_ids:
        existing = (
            db.execute(
                select(CoPoMapping).where(
                    CoPoMapping.course_outcome_id.in_([uuid.UUID(c) for c in valid_co_ids])
                )
            )
            .scalars()
            .all()
        )
        for row in existing:
            db.delete(row)
        db.flush()

    saved = 0
    for co_id, po_map in matrix.items():
        if co_id not in valid_co_ids:
            continue
        for po_id, strength in po_map.items():
            if po_id not in valid_po_ids or strength not in (1, 2, 3):
                continue
            db.add(
                CoPoMapping(
                    course_outcome_id=uuid.UUID(co_id),
                    po_id=uuid.UUID(po_id),
                    strength=strength,
                    source=MappingSource.faculty,
                    approved_by=current_user.id,
                    approved_at=now,
                )
            )
            saved += 1

    write_audit_log(
        db,
        action="co_po_matrix.update",
        entity_type="subject",
        entity_id=subject.id,
        actor=current_user,
        after={"cells_saved": saved},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"saved": saved}


@router.put("/subjects/{subject_id}/co-pso-matrix")
def save_co_pso_matrix(
    subject_id: uuid.UUID,
    matrix: dict[str, dict[str, int]],
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    valid_co_ids = {
        str(cid)
        for cid in db.execute(
            select(CourseOutcome.id).where(CourseOutcome.subject_id == subject.id)
        ).scalars()
    }
    valid_pso_ids = {
        str(pid)
        for pid in db.execute(
            select(ProgramSpecificOutcome.id).where(
                ProgramSpecificOutcome.programme_id == subject.programme_id
            )
        ).scalars()
    }

    now = datetime.now(UTC)
    if valid_co_ids:
        existing = (
            db.execute(
                select(CoPsoMapping).where(
                    CoPsoMapping.course_outcome_id.in_([uuid.UUID(c) for c in valid_co_ids])
                )
            )
            .scalars()
            .all()
        )
        for row in existing:
            db.delete(row)
        db.flush()

    saved = 0
    for co_id, pso_map in matrix.items():
        if co_id not in valid_co_ids:
            continue
        for pso_id, strength in pso_map.items():
            if pso_id not in valid_pso_ids or strength not in (1, 2, 3):
                continue
            db.add(
                CoPsoMapping(
                    course_outcome_id=uuid.UUID(co_id),
                    pso_id=uuid.UUID(pso_id),
                    strength=strength,
                    source=MappingSource.faculty,
                    approved_by=current_user.id,
                    approved_at=now,
                )
            )
            saved += 1

    write_audit_log(
        db,
        action="co_pso_matrix.update",
        entity_type="subject",
        entity_id=subject.id,
        actor=current_user,
        after={"cells_saved": saved},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"saved": saved}


@router.put("/questions/{question_id}/co-map")
def update_question_co_map(
    question_id: uuid.UUID,
    links: list[QuestionCoWeightInput],
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    question = db.get(Question, question_id)
    if question is None:
        raise AppError("NOT_FOUND", "Question not found.", 404)
    from app.models.assessments import Assessment

    assessment = db.get(Assessment, question.assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    require_subject_access(db, subject_id=assessment.subject_id, current_user=current_user)

    if links:
        total_w = sum(float(lnk.weight) for lnk in links)
        if abs(total_w - 1.0) > 1e-2:
            raise AppError(
                "INVALID_CO_WEIGHTS",
                f"CO weights for {question.q_no} must sum to 1.0 (got {total_w:.2f}).",
                422,
            )
        valid_co_ids = set(
            db.execute(
                select(CourseOutcome.id).where(CourseOutcome.subject_id == assessment.subject_id)
            ).scalars()
        )
        for lnk in links:
            if lnk.course_outcome_id not in valid_co_ids:
                raise AppError(
                    "INVALID_COURSE_OUTCOME",
                    "Course outcome does not belong to this subject.",
                    400,
                )

    old_links = (
        db.execute(select(QuestionCoMap).where(QuestionCoMap.question_id == question.id))
        .scalars()
        .all()
    )
    for row in old_links:
        db.delete(row)
    db.flush()

    now = datetime.now(UTC)
    for lnk in links:
        db.add(
            QuestionCoMap(
                question_id=question.id,
                course_outcome_id=lnk.course_outcome_id,
                weight=lnk.weight,
                source=MappingSource.faculty,
                approved_by=current_user.id,
                approved_at=now,
            )
        )
    write_audit_log(
        db,
        action="question_co_map.update",
        entity_type="question",
        entity_id=question.id,
        actor=current_user,
        after={"links_count": len(links)},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"question_id": str(question.id), "links_count": len(links)}


@router.post("/subjects/{subject_id}/attainment/run")
def run_attainment(
    subject_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    settings = load_settings_for_department(db, subject.department_id)
    inputs, _ = load_engine_inputs(db, subject=subject, academic_year_id=ay_id)

    if not inputs.cos:
        raise AppError("NO_COS", "Define Course Outcomes before running attainment.", 400)
    if not inputs.assessments:
        raise AppError("NO_ASSESSMENTS", "Add at least one assessment before running.", 400)

    total_weight = sum(a.weight for a in inputs.assessments)
    if abs(total_weight - 1.0) > 1e-2:
        raise AppError(
            "INVALID_ASSESSMENT_WEIGHTS",
            f"Assessment weights must sum to 100% (currently {total_weight * 100:.1f}%).",
            400,
        )

    result = compute(inputs, settings)
    run = persist_attainment_run(
        db,
        subject=subject,
        academic_year_id=ay_id,
        division="All",
        run_by=current_user.id,
        inputs=inputs,
        settings=settings,
        result=result,
    )

    write_audit_log(
        db,
        action="attainment.run",
        entity_type="attainment_run",
        entity_id=run.id,
        actor=current_user,
        after={
            "subject_code": subject.code,
            "engine_version": result.engine_version,
            "weak_cos": sum(1 for c in result.co_results if c.is_weak),
        },
        ip=request.client.host if request.client else None,
    )
    db.commit()

    return {
        "run_id": str(run.id),
        "engine_version": result.engine_version,
        "input_fingerprint": run.input_fingerprint,
        "subject": {"id": str(subject.id), "code": subject.code, "name": subject.name},
        "co_results": [
            {
                "co_id": c.co_id,
                "co": c.co_code,
                "students_evaluated": c.students_evaluated,
                "internal_pct": round(c.internal_pct_attained, 2)
                if c.internal_pct_attained is not None
                else None,
                "internal_level": c.internal_level,
                "end_sem_pct": round(c.end_sem_pct_attained, 2)
                if c.end_sem_pct_attained is not None
                else None,
                "end_sem_level": c.end_sem_level,
                "direct_level": round(c.direct_level, 2) if c.direct_level is not None else None,
                "indirect_level": round(c.indirect_level, 2)
                if c.indirect_level is not None
                else None,
                "final_level": round(c.final_level, 2) if c.final_level is not None else None,
                "target": c.target_level,
                "is_weak": c.is_weak,
                "severity": c.severity,
                "gap": round(c.gap, 2),
                "granularity": c.granularity,
            }
            for c in result.co_results
        ],
        "po_results": [
            {
                "po_id": p.outcome_id,
                "po": p.code,
                "course_level": round(p.course_level, 3),
                "contributing_cos": p.contributing_cos,
            }
            for p in result.po_results
        ],
        "pso_results": [
            {
                "pso_id": p.outcome_id,
                "pso": p.code,
                "course_level": round(p.course_level, 3),
                "contributing_cos": p.contributing_cos,
            }
            for p in result.pso_results
        ],
        "weak_cos": [
            {
                "co_id": c.co_id,
                "co": c.co_code,
                "final_level": round(c.final_level, 2) if c.final_level is not None else None,
                "severity": c.severity,
                "gap": round(c.gap, 2),
            }
            for c in result.co_results
            if c.is_weak
        ],
        "warnings": result.warnings,
    }


@router.get("/subjects/{subject_id}/attainment/latest")
def get_latest_attainment(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    run = db.execute(
        select(AttainmentRun)
        .where(AttainmentRun.subject_id == subject.id, AttainmentRun.academic_year_id == ay_id)
        .order_by(AttainmentRun.run_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        return {
            "run_id": None,
            "is_stale": False,
            "co_results": [],
            "po_results": [],
            "pso_results": [],
            "weak_cos": [],
        }

    settings = load_settings_for_department(db, subject.department_id)
    inputs, _ = load_engine_inputs(db, subject=subject, academic_year_id=ay_id)
    is_stale = compute_input_fingerprint(inputs, settings) != run.input_fingerprint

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

    co_rows = (
        db.execute(select(CoAttainmentResult).where(CoAttainmentResult.run_id == run.id))
        .scalars()
        .all()
    )
    po_rows = (
        db.execute(select(PoAttainmentResult).where(PoAttainmentResult.run_id == run.id))
        .scalars()
        .all()
    )
    pso_rows = (
        db.execute(select(PsoAttainmentResult).where(PsoAttainmentResult.run_id == run.id))
        .scalars()
        .all()
    )
    weak_rows = db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == run.id)).scalars().all()

    return {
        "run_id": str(run.id),
        "run_at": run.run_at.isoformat(),
        "engine_version": run.engine_version,
        "is_stale": is_stale,
        "co_results": [
            {
                "co_id": str(r.course_outcome_id),
                "co": co_map.get(r.course_outcome_id, ""),
                "students_evaluated": r.students_evaluated,
                "internal_pct": float(r.internal_pct_attained)
                if r.internal_pct_attained is not None
                else None,
                "internal_level": float(r.internal_level) if r.internal_level is not None else None,
                "end_sem_pct": float(r.end_sem_pct_attained)
                if r.end_sem_pct_attained is not None
                else None,
                "end_sem_level": float(r.end_sem_level) if r.end_sem_level is not None else None,
                "direct_level": float(r.direct_level) if r.direct_level is not None else None,
                "indirect_level": float(r.indirect_level) if r.indirect_level is not None else None,
                "final_level": float(r.final_level) if r.final_level is not None else None,
                "target": float(r.target_level),
                "is_weak": r.is_weak,
                "severity": r.severity.value if r.severity else None,
                "granularity": r.granularity.value,
            }
            for r in co_rows
        ],
        "po_results": [
            {
                "po_id": str(r.po_id),
                "po": po_map.get(r.po_id, ""),
                "course_level": float(r.course_level),
                "contributing_cos": r.contributing_cos,
            }
            for r in po_rows
        ],
        "pso_results": [
            {
                "pso_id": str(r.pso_id),
                "pso": pso_map.get(r.pso_id, ""),
                "course_level": float(r.course_level),
                "contributing_cos": r.contributing_cos,
            }
            for r in pso_rows
        ],
        "weak_cos": [
            {
                "flag_id": str(w.id),
                "co_id": str(w.course_outcome_id),
                "co": co_map.get(w.course_outcome_id, ""),
                "severity": w.severity.value,
                "gap": float(w.gap),
                "probable_causes": w.probable_causes,
                "status": w.status.value,
            }
            for w in weak_rows
        ],
    }


@router.get("/subjects/{subject_id}/attainment/trace/{co_id}")
def get_co_trace(
    subject_id: uuid.UUID,
    co_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    settings = load_settings_for_department(db, subject.department_id)
    inputs, _ = load_engine_inputs(db, subject=subject, academic_year_id=ay_id)
    result = compute(inputs, settings)
    co_res = next((r for r in result.co_results if r.co_id == str(co_id)), None)
    if co_res is None:
        raise AppError("NOT_FOUND", "Course outcome not found for this subject.", 404)
    return co_res.trace.model_dump()


@router.get("/subjects/{subject_id}/gaps")
def get_subject_gaps(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    settings = load_settings_for_department(db, subject.department_id)
    inputs, taught_co_ids = load_engine_inputs(db, subject=subject, academic_year_id=ay_id)
    result = compute(inputs, settings)
    return analyze_gaps(inputs, result, taught_co_ids=taught_co_ids)
