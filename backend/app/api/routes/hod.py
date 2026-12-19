import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_hod
from app.core.constants import BLOOMS_LEVELS, NBA_STANDARD_POS
from app.core.errors import AppError
from app.models.audit import AuditLog
from app.models.curriculum import CourseOutcome, Subject, SubjectAssignment
from app.models.enums import CoStatus, InviteStatus, RollupWeighting, UserRole
from app.models.org import AcademicYear, Department, Institution, Invite, User
from app.models.programme import (
    AttainmentSetting,
    Programme,
    ProgramOutcome,
    ProgramSpecificOutcome,
)
from app.schemas.auth import InviteCreateRequest, InviteResponse
from app.schemas.org import (
    ActionItem,
    AssignmentCreateRequest,
    AssignmentResponse,
    AttainmentSettingsResponse,
    AttainmentSettingsUpdateRequest,
    AuditLogItem,
    CourseOutcomeSummary,
    OutcomeCreateRequest,
    OutcomeUpdateRequest,
    POResponse,
    ProgrammeCreateRequest,
    ProgrammeResponse,
    ProgrammeUpdateRequest,
    PSOResponse,
    SubjectCreateRequest,
    SubjectDetailResponse,
    SubjectResponse,
    SubjectUpdateRequest,
    TeacherListItem,
)
from app.services.audit import write_audit_log
from app.services.invites import (
    create_invite,
    effective_invite_status,
    resend_invite,
    revoke_invite,
)

router = APIRouter(prefix="/hod", tags=["hod"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _require_hod_dept(db: Session, current_user: User) -> Department:
    if current_user.department_id is None:
        raise AppError("NO_DEPARTMENT", "HoD account is not linked to a department.", 400)
    dept = db.get(Department, current_user.department_id)
    if dept is None:
        raise AppError("NOT_FOUND", "Department not found.", 404)
    return dept


def _get_dept_programme(db: Session, programme_id: uuid.UUID, dept_id: uuid.UUID) -> Programme:
    prog = db.get(Programme, programme_id)
    if prog is None or prog.department_id != dept_id:
        raise AppError("NOT_FOUND", "Programme not found.", 404)
    return prog


def _get_dept_subject(db: Session, subject_id: uuid.UUID, dept_id: uuid.UUID) -> Subject:
    subj = db.get(Subject, subject_id)
    if subj is None or subj.department_id != dept_id:
        raise AppError("NOT_FOUND", "Subject not found.", 404)
    return subj


def _get_or_create_settings(db: Session, dept_id: uuid.UUID) -> AttainmentSetting:
    settings_row = db.execute(
        select(AttainmentSetting).where(AttainmentSetting.department_id == dept_id)
    ).scalar_one_or_none()
    if settings_row is None:
        settings_row = AttainmentSetting(
            department_id=dept_id,
            target_marks_pct=Decimal("60.00"),
            level3_min_pct=Decimal("70.00"),
            level2_min_pct=Decimal("60.00"),
            level1_min_pct=Decimal("50.00"),
            direct_weight=Decimal("0.800"),
            indirect_weight=Decimal("0.200"),
            co_target_level=Decimal("2.00"),
            po_target_level=Decimal("2.00"),
            default_internal_weight=Decimal("0.300"),
            default_end_sem_weight=Decimal("0.700"),
            rollup_weighting=RollupWeighting.credits,
        )
        db.add(settings_row)
        db.flush()
    return settings_row


def _default_bloom_verb(level: int) -> str:
    for item in BLOOMS_LEVELS:
        if item["level"] == level:
            return item["verbs"][0]
    return "apply"


def _build_assignment_responses(
    db: Session, assignments: list[SubjectAssignment]
) -> list[AssignmentResponse]:
    if not assignments:
        return []
    subj_map = {
        s.id: s
        for s in db.execute(
            select(Subject).where(Subject.id.in_({a.subject_id for a in assignments}))
        )
        .scalars()
        .all()
    }
    teacher_map = {
        u.id: u
        for u in db.execute(
            select(User).where(User.id.in_({a.teacher_user_id for a in assignments}))
        )
        .scalars()
        .all()
    }
    ay_map = {
        y.id: y
        for y in db.execute(
            select(AcademicYear).where(
                AcademicYear.id.in_({a.academic_year_id for a in assignments})
            )
        )
        .scalars()
        .all()
    }
    result: list[AssignmentResponse] = []
    for a in assignments:
        subj = subj_map.get(a.subject_id)
        teacher = teacher_map.get(a.teacher_user_id)
        ay = ay_map.get(a.academic_year_id)
        result.append(
            AssignmentResponse(
                id=a.id,
                subject_id=a.subject_id,
                subject_code=subj.code if subj else "",
                subject_name=subj.name if subj else "",
                semester=subj.semester if subj else 0,
                teacher_user_id=a.teacher_user_id,
                teacher_name=teacher.full_name if teacher else "",
                teacher_email=teacher.email if teacher else "",
                academic_year_id=a.academic_year_id,
                academic_year_label=ay.label if ay else "",
                division=a.division,
                assigned_at=a.assigned_at,
            )
        )
    return result


# ── Dashboard ──
@router.get("/dashboard")
def get_hod_dashboard(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    inst = db.get(Institution, dept.institution_id)
    current_year = (
        db.get(AcademicYear, inst.current_academic_year_id)
        if (inst and inst.current_academic_year_id)
        else None
    )

    programmes = (
        db.execute(select(Programme).where(Programme.department_id == dept.id)).scalars().all()
    )
    teachers = (
        db.execute(
            select(User).where(
                User.department_id == dept.id,
                User.role == UserRole.teacher,
                User.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )
    pending_invites = (
        db.execute(
            select(Invite).where(
                Invite.department_id == dept.id,
                Invite.role == UserRole.teacher,
                Invite.status == InviteStatus.pending,
            )
        )
        .scalars()
        .all()
    )
    subjects = (
        db.execute(
            select(Subject)
            .where(Subject.department_id == dept.id, Subject.is_active.is_(True))
            .order_by(Subject.semester, Subject.code)
        )
        .scalars()
        .all()
    )
    assignments = (
        db.execute(
            select(SubjectAssignment).where(
                SubjectAssignment.subject_id.in_([s.id for s in subjects])
            )
        )
        .scalars()
        .all()
        if subjects
        else []
    )
    assigned_subj_ids = {a.subject_id for a in assignments}
    teacher_by_id = {t.id: t for t in teachers}
    first_assignment_by_subj: dict[uuid.UUID, SubjectAssignment] = {}
    for a in assignments:
        first_assignment_by_subj.setdefault(a.subject_id, a)

    prog_map = {p.id: p.name for p in programmes}

    subject_rows = [
        {
            "id": str(s.id),
            "code": s.code,
            "name": s.name,
            "semester": s.semester,
            "programme_name": prog_map.get(s.programme_id, ""),
            "assigned_teacher_name": (
                teacher_by_id[first_assignment_by_subj[s.id].teacher_user_id].full_name
                if s.id in first_assignment_by_subj
                and first_assignment_by_subj[s.id].teacher_user_id in teacher_by_id
                else None
            ),
            "is_assigned": s.id in assigned_subj_ids,
        }
        for s in subjects
    ]

    action_items: list[ActionItem] = []
    if not programmes:
        action_items.append(
            ActionItem(
                label="Step 1: Add a programme to initialize PO1–PO12 and PSOs",
                severity="warn",
                to="/hod/setup",
            )
        )
    if not teachers and not pending_invites:
        action_items.append(
            ActionItem(
                label="Invite faculty teachers to your department",
                severity="info",
                to="/hod/teachers",
            )
        )
    active_pending_count = sum(
        1 for inv in pending_invites if effective_invite_status(inv) == InviteStatus.pending
    )
    if active_pending_count:
        action_items.append(
            ActionItem(
                label=f"{active_pending_count} teacher invite(s) pending acceptance",
                severity="info",
                to="/hod/teachers",
            )
        )
    unassigned_count = sum(1 for s in subjects if s.id not in assigned_subj_ids)
    if unassigned_count:
        action_items.append(
            ActionItem(
                label=f"{unassigned_count} subject(s) have no teacher assigned",
                severity="warn",
                to="/hod/assignments",
            )
        )

    return {
        "department": {"id": str(dept.id), "name": dept.name, "code": dept.code},
        "current_academic_year": current_year.label if current_year else None,
        "kpis": {
            "programmes": len(programmes),
            "teachers": len(teachers),
            "subjects": len(subjects),
            "assigned_subjects": len(assigned_subj_ids),
            "pending_invites": active_pending_count,
        },
        "subjects": subject_rows,
        "action_items": [a.model_dump() for a in action_items],
    }


# ── Programmes, POs, PSOs, Attainment Settings ──
@router.get("/programmes", response_model=list[ProgrammeResponse])
def list_programmes(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[ProgrammeResponse]:
    dept = _require_hod_dept(db, current_user)
    programmes = (
        db.execute(
            select(Programme).where(Programme.department_id == dept.id).order_by(Programme.name)
        )
        .scalars()
        .all()
    )
    results: list[ProgrammeResponse] = []
    for p in programmes:
        po_count = db.execute(
            select(func.count(ProgramOutcome.id)).where(ProgramOutcome.programme_id == p.id)
        ).scalar_one()
        pso_count = db.execute(
            select(func.count(ProgramSpecificOutcome.id)).where(
                ProgramSpecificOutcome.programme_id == p.id
            )
        ).scalar_one()
        results.append(
            ProgrammeResponse(
                id=p.id,
                department_id=p.department_id,
                name=p.name,
                level=p.level,
                duration_years=p.duration_years,
                intake=p.intake,
                po_count=po_count,
                pso_count=pso_count,
            )
        )
    return results


@router.post("/programmes", response_model=ProgrammeResponse, status_code=201)
def create_programme(
    payload: ProgrammeCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> ProgrammeResponse:
    dept = _require_hod_dept(db, current_user)
    prog = Programme(
        department_id=dept.id,
        name=payload.name.strip(),
        level=payload.level,
        duration_years=payload.duration_years,
        intake=payload.intake,
    )
    db.add(prog)
    db.flush()

    # Pre-seed the 12 standard NBA POs (docs/03 §3)
    for idx, po in enumerate(NBA_STANDARD_POS, start=1):
        db.add(
            ProgramOutcome(
                programme_id=prog.id,
                code=po["code"],
                title=po["title"],
                description=po["description"],
                sort_order=idx,
            )
        )

    write_audit_log(
        db,
        action="programme.create",
        entity_type="programme",
        entity_id=prog.id,
        actor=current_user,
        after={"name": prog.name, "level": prog.level.value, "seeded_pos": 12},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(prog)
    return ProgrammeResponse(
        id=prog.id,
        department_id=prog.department_id,
        name=prog.name,
        level=prog.level,
        duration_years=prog.duration_years,
        intake=prog.intake,
        po_count=12,
        pso_count=0,
    )


@router.patch("/programmes/{programme_id}", response_model=ProgrammeResponse)
def update_programme(
    programme_id: uuid.UUID,
    payload: ProgrammeUpdateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> ProgrammeResponse:
    dept = _require_hod_dept(db, current_user)
    prog = _get_dept_programme(db, programme_id, dept.id)
    before = {
        "name": prog.name,
        "level": prog.level.value,
        "duration_years": prog.duration_years,
        "intake": prog.intake,
    }
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(prog, field, value.strip() if isinstance(value, str) else value)
    write_audit_log(
        db,
        action="programme.update",
        entity_type="programme",
        entity_id=prog.id,
        actor=current_user,
        before=before,
        after={
            "name": prog.name,
            "level": prog.level.value,
            "duration_years": prog.duration_years,
            "intake": prog.intake,
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(prog)
    po_count = db.execute(
        select(func.count(ProgramOutcome.id)).where(ProgramOutcome.programme_id == prog.id)
    ).scalar_one()
    pso_count = db.execute(
        select(func.count(ProgramSpecificOutcome.id)).where(
            ProgramSpecificOutcome.programme_id == prog.id
        )
    ).scalar_one()
    return ProgrammeResponse(
        id=prog.id,
        department_id=prog.department_id,
        name=prog.name,
        level=prog.level,
        duration_years=prog.duration_years,
        intake=prog.intake,
        po_count=po_count,
        pso_count=pso_count,
    )


@router.get("/programmes/{programme_id}/pos", response_model=list[POResponse])
def list_pos(
    programme_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[POResponse]:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    rows = (
        db.execute(
            select(ProgramOutcome)
            .where(ProgramOutcome.programme_id == programme_id)
            .order_by(ProgramOutcome.sort_order, ProgramOutcome.code)
        )
        .scalars()
        .all()
    )
    return [POResponse.model_validate(r) for r in rows]


@router.post("/programmes/{programme_id}/pos", response_model=POResponse, status_code=201)
def create_po(
    programme_id: uuid.UUID,
    payload: OutcomeCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> POResponse:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    code = payload.code.strip().upper()
    existing = db.execute(
        select(ProgramOutcome).where(
            ProgramOutcome.programme_id == programme_id, ProgramOutcome.code == code
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("PO_EXISTS", f"{code} already exists for this programme.", 409)
    max_order = db.execute(
        select(func.coalesce(func.max(ProgramOutcome.sort_order), 0)).where(
            ProgramOutcome.programme_id == programme_id
        )
    ).scalar_one()
    po = ProgramOutcome(
        programme_id=programme_id,
        code=code,
        title=payload.title.strip(),
        description=payload.description.strip(),
        sort_order=payload.sort_order if payload.sort_order is not None else max_order + 1,
    )
    db.add(po)
    db.flush()
    write_audit_log(
        db,
        action="po.create",
        entity_type="program_outcome",
        entity_id=po.id,
        actor=current_user,
        after={"code": po.code, "title": po.title},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(po)
    return POResponse.model_validate(po)


@router.patch("/programmes/{programme_id}/pos/{po_id}", response_model=POResponse)
def update_po(
    programme_id: uuid.UUID,
    po_id: uuid.UUID,
    payload: OutcomeUpdateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> POResponse:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    po = db.get(ProgramOutcome, po_id)
    if po is None or po.programme_id != programme_id:
        raise AppError("NOT_FOUND", "Program Outcome not found.", 404)
    before = {"code": po.code, "title": po.title, "description": po.description}
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "code" and isinstance(value, str):
            po.code = value.strip().upper()
        elif isinstance(value, str):
            setattr(po, field, value.strip())
        elif value is not None:
            setattr(po, field, value)
    write_audit_log(
        db,
        action="po.update",
        entity_type="program_outcome",
        entity_id=po.id,
        actor=current_user,
        before=before,
        after={"code": po.code, "title": po.title, "description": po.description},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(po)
    return POResponse.model_validate(po)


@router.delete("/programmes/{programme_id}/pos/{po_id}", status_code=204)
def delete_po(
    programme_id: uuid.UUID,
    po_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> None:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    po = db.get(ProgramOutcome, po_id)
    if po is None or po.programme_id != programme_id:
        raise AppError("NOT_FOUND", "Program Outcome not found.", 404)
    write_audit_log(
        db,
        action="po.delete",
        entity_type="program_outcome",
        entity_id=po.id,
        actor=current_user,
        before={"code": po.code, "title": po.title},
        ip=_client_ip(request),
    )
    db.delete(po)
    db.commit()


@router.get("/programmes/{programme_id}/psos", response_model=list[PSOResponse])
def list_psos(
    programme_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[PSOResponse]:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    rows = (
        db.execute(
            select(ProgramSpecificOutcome)
            .where(ProgramSpecificOutcome.programme_id == programme_id)
            .order_by(ProgramSpecificOutcome.code)
        )
        .scalars()
        .all()
    )
    return [PSOResponse.model_validate(r) for r in rows]


@router.post("/programmes/{programme_id}/psos", response_model=PSOResponse, status_code=201)
def create_pso(
    programme_id: uuid.UUID,
    payload: OutcomeCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> PSOResponse:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    code = payload.code.strip().upper()
    existing = db.execute(
        select(ProgramSpecificOutcome).where(
            ProgramSpecificOutcome.programme_id == programme_id,
            ProgramSpecificOutcome.code == code,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("PSO_EXISTS", f"{code} already exists for this programme.", 409)
    pso = ProgramSpecificOutcome(
        programme_id=programme_id,
        code=code,
        title=payload.title.strip(),
        description=payload.description.strip(),
    )
    db.add(pso)
    db.flush()
    write_audit_log(
        db,
        action="pso.create",
        entity_type="pso",
        entity_id=pso.id,
        actor=current_user,
        after={"code": pso.code, "title": pso.title},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(pso)
    return PSOResponse.model_validate(pso)


@router.patch("/programmes/{programme_id}/psos/{pso_id}", response_model=PSOResponse)
def update_pso(
    programme_id: uuid.UUID,
    pso_id: uuid.UUID,
    payload: OutcomeUpdateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> PSOResponse:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    pso = db.get(ProgramSpecificOutcome, pso_id)
    if pso is None or pso.programme_id != programme_id:
        raise AppError("NOT_FOUND", "PSO not found.", 404)
    before = {"code": pso.code, "title": pso.title, "description": pso.description}
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "sort_order":
            continue
        if field == "code" and isinstance(value, str):
            pso.code = value.strip().upper()
        elif isinstance(value, str):
            setattr(pso, field, value.strip())
    write_audit_log(
        db,
        action="pso.update",
        entity_type="pso",
        entity_id=pso.id,
        actor=current_user,
        before=before,
        after={"code": pso.code, "title": pso.title, "description": pso.description},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(pso)
    return PSOResponse.model_validate(pso)


@router.delete("/programmes/{programme_id}/psos/{pso_id}", status_code=204)
def delete_pso(
    programme_id: uuid.UUID,
    pso_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> None:
    dept = _require_hod_dept(db, current_user)
    _get_dept_programme(db, programme_id, dept.id)
    pso = db.get(ProgramSpecificOutcome, pso_id)
    if pso is None or pso.programme_id != programme_id:
        raise AppError("NOT_FOUND", "PSO not found.", 404)
    write_audit_log(
        db,
        action="pso.delete",
        entity_type="pso",
        entity_id=pso.id,
        actor=current_user,
        before={"code": pso.code, "title": pso.title},
        ip=_client_ip(request),
    )
    db.delete(pso)
    db.commit()


@router.get("/attainment-settings", response_model=AttainmentSettingsResponse)
def get_attainment_settings(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> AttainmentSettingsResponse:
    dept = _require_hod_dept(db, current_user)
    row = _get_or_create_settings(db, dept.id)
    db.commit()
    db.refresh(row)
    return AttainmentSettingsResponse.model_validate(row)


@router.put("/attainment-settings", response_model=AttainmentSettingsResponse)
def update_attainment_settings(
    payload: AttainmentSettingsUpdateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> AttainmentSettingsResponse:
    if not (payload.level3_min_pct >= payload.level2_min_pct >= payload.level1_min_pct):
        raise AppError(
            "INVALID_THRESHOLDS",
            "Level thresholds must satisfy Level 3 >= Level 2 >= Level 1.",
            422,
        )
    if abs(float(payload.direct_weight + payload.indirect_weight) - 1.0) > 1e-3:
        raise AppError(
            "INVALID_WEIGHTS",
            "Direct and indirect weights must sum to 1.0.",
            422,
        )
    if abs(float(payload.default_internal_weight + payload.default_end_sem_weight) - 1.0) > 1e-3:
        raise AppError(
            "INVALID_TOOL_WEIGHTS",
            "Default internal and end-sem weights must sum to 1.0.",
            422,
        )

    dept = _require_hod_dept(db, current_user)
    row = _get_or_create_settings(db, dept.id)
    before = AttainmentSettingsResponse.model_validate(row).model_dump(mode="json")
    for field, value in payload.model_dump().items():
        setattr(row, field, value)
    after = AttainmentSettingsResponse.model_validate(row).model_dump(mode="json")
    write_audit_log(
        db,
        action="settings.update",
        entity_type="attainment_settings",
        entity_id=row.id,
        actor=current_user,
        before=before,
        after=after,
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return AttainmentSettingsResponse.model_validate(row)


# ── Teachers & Invites ──
@router.get("/teachers", response_model=list[TeacherListItem])
def list_teachers(
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[TeacherListItem]:
    dept = _require_hod_dept(db, current_user)
    users = (
        db.execute(
            select(User)
            .where(User.department_id == dept.id, User.role == UserRole.teacher)
            .order_by(User.full_name)
        )
        .scalars()
        .all()
    )
    items: list[TeacherListItem] = []
    for u in users:
        assigned_count = db.execute(
            select(func.count(SubjectAssignment.id)).where(
                SubjectAssignment.teacher_user_id == u.id
            )
        ).scalar_one()
        items.append(
            TeacherListItem(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                designation=u.designation,
                employee_id=u.employee_id,
                status="active" if u.is_active else "inactive",
                assigned_subjects_count=assigned_count,
            )
        )

    accepted_emails = {u.email for u in users}
    invites = (
        db.execute(
            select(Invite)
            .where(Invite.department_id == dept.id, Invite.role == UserRole.teacher)
            .order_by(Invite.created_at.desc())
        )
        .scalars()
        .all()
    )
    seen_invite_emails: set[str] = set()
    for inv in invites:
        if inv.email in accepted_emails or inv.email in seen_invite_emails:
            continue
        seen_invite_emails.add(inv.email)
        eff = effective_invite_status(inv)
        items.append(
            TeacherListItem(
                invite_id=inv.id,
                full_name=inv.full_name,
                email=inv.email,
                status=f"invite_{eff.value}",
                expires_at=inv.expires_at,
            )
        )
    return items


@router.get("/teachers/{teacher_id}")
def get_teacher_detail(
    teacher_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.department_id != dept.id or teacher.role != UserRole.teacher:
        raise AppError("NOT_FOUND", "Teacher not found.", 404)

    assignments = (
        db.execute(
            select(SubjectAssignment)
            .where(SubjectAssignment.teacher_user_id == teacher.id)
            .order_by(SubjectAssignment.assigned_at.desc())
        )
        .scalars()
        .all()
    )
    recent_logs = (
        db.execute(
            select(AuditLog)
            .where(AuditLog.actor_user_id == teacher.id)
            .order_by(AuditLog.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    return {
        "id": str(teacher.id),
        "full_name": teacher.full_name,
        "email": teacher.email,
        "designation": teacher.designation,
        "employee_id": teacher.employee_id,
        "is_active": teacher.is_active,
        "last_login_at": teacher.last_login_at.isoformat() if teacher.last_login_at else None,
        "assignments": [
            a.model_dump(mode="json") for a in _build_assignment_responses(db, assignments)
        ],
        "recent_audit": [
            AuditLogItem(
                id=log.id,
                actor_user_id=log.actor_user_id,
                actor_name=teacher.full_name,
                actor_role=log.actor_role,
                action=log.action,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                before=log.before,
                after=log.after,
                ip=log.ip,
                created_at=log.created_at,
            ).model_dump(mode="json")
            for log in recent_logs
        ],
    }


@router.post("/teachers/invite", response_model=InviteResponse, status_code=201)
def invite_teacher(
    payload: InviteCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> InviteResponse:
    dept = _require_hod_dept(db, current_user)
    invite, link, email_sent, email_note = create_invite(
        db,
        department=dept,
        email=payload.email,
        full_name=payload.full_name,
        role=UserRole.teacher,
        invited_by=current_user,
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(invite)
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        full_name=invite.full_name,
        role=invite.role,
        department_id=invite.department_id,
        status=effective_invite_status(invite),
        expires_at=invite.expires_at,
        invite_link=link,
        email_sent=email_sent,
        email_note=email_note,
    )


@router.post("/invites/{invite_id}/resend", response_model=InviteResponse)
def resend_teacher_invite(
    invite_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> InviteResponse:
    dept = _require_hod_dept(db, current_user)
    invite = db.get(Invite, invite_id)
    if invite is None or invite.department_id != dept.id or invite.role != UserRole.teacher:
        raise AppError("NOT_FOUND", "Invite not found.", 404)
    invite, link, email_sent, email_note = resend_invite(
        db, invite=invite, actor=current_user, ip=_client_ip(request)
    )
    db.commit()
    db.refresh(invite)
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        full_name=invite.full_name,
        role=invite.role,
        department_id=invite.department_id,
        status=effective_invite_status(invite),
        expires_at=invite.expires_at,
        invite_link=link,
        email_sent=email_sent,
        email_note=email_note,
    )


@router.post("/invites/{invite_id}/revoke", response_model=InviteResponse)
def revoke_teacher_invite(
    invite_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> InviteResponse:
    dept = _require_hod_dept(db, current_user)
    invite = db.get(Invite, invite_id)
    if invite is None or invite.department_id != dept.id or invite.role != UserRole.teacher:
        raise AppError("NOT_FOUND", "Invite not found.", 404)
    invite = revoke_invite(db, invite=invite, actor=current_user, ip=_client_ip(request))
    db.commit()
    db.refresh(invite)
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        full_name=invite.full_name,
        role=invite.role,
        department_id=invite.department_id,
        status=effective_invite_status(invite),
        expires_at=invite.expires_at,
    )


@router.patch("/teachers/{teacher_id}/deactivate")
def deactivate_teacher(
    teacher_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> dict:
    dept = _require_hod_dept(db, current_user)
    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.department_id != dept.id or teacher.role != UserRole.teacher:
        raise AppError("NOT_FOUND", "Teacher not found.", 404)
    assigned_count = db.execute(
        select(func.count(SubjectAssignment.id)).where(
            SubjectAssignment.teacher_user_id == teacher.id
        )
    ).scalar_one()
    if assigned_count > 0:
        raise AppError(
            "TEACHER_HAS_ASSIGNMENTS",
            (
                f"Cannot deactivate {teacher.full_name} while assigned to "
                f"{assigned_count} subject(s). Reassign first."
            ),
            409,
        )
    teacher.is_active = False
    write_audit_log(
        db,
        action="teacher.deactivate",
        entity_type="user",
        entity_id=teacher.id,
        actor=current_user,
        before={"is_active": True},
        after={"is_active": False},
        ip=_client_ip(request),
    )
    db.commit()
    return {"id": str(teacher.id), "is_active": False}


# ── Subjects & Assignments ──
@router.get("/subjects", response_model=list[SubjectResponse])
def list_subjects(
    semester: int | None = Query(default=None, ge=1, le=8),
    programme_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[SubjectResponse]:
    dept = _require_hod_dept(db, current_user)
    stmt = select(Subject).where(Subject.department_id == dept.id, Subject.is_active.is_(True))
    if semester is not None:
        stmt = stmt.where(Subject.semester == semester)
    if programme_id is not None:
        stmt = stmt.where(Subject.programme_id == programme_id)
    subjects = db.execute(stmt.order_by(Subject.semester, Subject.code)).scalars().all()
    if not subjects:
        return []

    prog_map = {
        p.id: p.name
        for p in db.execute(select(Programme).where(Programme.department_id == dept.id))
        .scalars()
        .all()
    }
    assignments = (
        db.execute(
            select(SubjectAssignment).where(
                SubjectAssignment.subject_id.in_([s.id for s in subjects])
            )
        )
        .scalars()
        .all()
    )
    teacher_map = {
        u.id: u.full_name
        for u in db.execute(select(User).where(User.department_id == dept.id)).scalars().all()
    }
    by_subj: dict[uuid.UUID, list[SubjectAssignment]] = {}
    for a in assignments:
        by_subj.setdefault(a.subject_id, []).append(a)

    items: list[SubjectResponse] = []
    for s in subjects:
        s_assignments = by_subj.get(s.id, [])
        first = s_assignments[0] if s_assignments else None
        co_count = db.execute(
            select(func.count(CourseOutcome.id)).where(
                CourseOutcome.subject_id == s.id,
                CourseOutcome.is_current.is_(True),
            )
        ).scalar_one()
        items.append(
            SubjectResponse(
                id=s.id,
                department_id=s.department_id,
                programme_id=s.programme_id,
                programme_name=prog_map.get(s.programme_id, ""),
                code=s.code,
                name=s.name,
                semester=s.semester,
                year_of_study=s.year_of_study,
                credits=s.credits,
                theory_practical=s.theory_practical,
                syllabus_summary=s.syllabus_summary,
                is_active=s.is_active,
                assigned_teacher_name=teacher_map.get(first.teacher_user_id) if first else None,
                assigned_teacher_id=first.teacher_user_id if first else None,
                assignments_count=len(s_assignments),
                co_count=co_count,
            )
        )
    return items


@router.post("/subjects", response_model=SubjectDetailResponse, status_code=201)
def create_subject(
    payload: SubjectCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> SubjectDetailResponse:
    dept = _require_hod_dept(db, current_user)
    prog = _get_dept_programme(db, payload.programme_id, dept.id)
    code = payload.code.strip().upper()
    existing = db.execute(
        select(Subject).where(Subject.department_id == dept.id, Subject.code == code)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("SUBJECT_EXISTS", f"Subject code '{code}' already exists.", 409)

    subj = Subject(
        department_id=dept.id,
        programme_id=prog.id,
        code=code,
        name=payload.name.strip(),
        semester=payload.semester,
        year_of_study=payload.year_of_study,
        credits=payload.credits,
        theory_practical=payload.theory_practical,
        syllabus_summary=payload.syllabus_summary.strip() if payload.syllabus_summary else None,
    )
    db.add(subj)
    db.flush()

    created_cos: list[CourseOutcome] = []
    inst = db.get(Institution, dept.institution_id)
    if payload.draft_cos and inst and inst.current_academic_year_id:
        settings_row = _get_or_create_settings(db, dept.id)
        for idx, co_in in enumerate(payload.draft_cos, start=1):
            co = CourseOutcome(
                subject_id=subj.id,
                academic_year_id=inst.current_academic_year_id,
                code=(co_in.code.strip().upper() if co_in.code else f"CO{idx}"),
                statement=co_in.statement.strip(),
                bloom_level=co_in.bloom_level,
                bloom_verb=(
                    co_in.bloom_verb.strip()
                    if co_in.bloom_verb
                    else _default_bloom_verb(co_in.bloom_level)
                ),
                target_level=settings_row.co_target_level,
                sort_order=idx,
                version=1,
                is_current=True,
                status=CoStatus.draft,
            )
            db.add(co)
            created_cos.append(co)
        db.flush()

    write_audit_log(
        db,
        action="subject.create",
        entity_type="subject",
        entity_id=subj.id,
        actor=current_user,
        after={
            "code": subj.code,
            "name": subj.name,
            "semester": subj.semester,
            "draft_cos": len(created_cos),
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(subj)
    return SubjectDetailResponse(
        id=subj.id,
        department_id=subj.department_id,
        programme_id=subj.programme_id,
        programme_name=prog.name,
        code=subj.code,
        name=subj.name,
        semester=subj.semester,
        year_of_study=subj.year_of_study,
        credits=subj.credits,
        theory_practical=subj.theory_practical,
        syllabus_summary=subj.syllabus_summary,
        is_active=subj.is_active,
        co_count=len(created_cos),
        assignments=[],
        course_outcomes=[CourseOutcomeSummary.model_validate(c) for c in created_cos],
    )


@router.get("/subjects/{subject_id}", response_model=SubjectDetailResponse)
def get_subject_detail(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> SubjectDetailResponse:
    dept = _require_hod_dept(db, current_user)
    subj = _get_dept_subject(db, subject_id, dept.id)
    prog = db.get(Programme, subj.programme_id)
    assignments = (
        db.execute(
            select(SubjectAssignment)
            .where(SubjectAssignment.subject_id == subj.id)
            .order_by(SubjectAssignment.assigned_at.desc())
        )
        .scalars()
        .all()
    )
    cos = (
        db.execute(
            select(CourseOutcome)
            .where(CourseOutcome.subject_id == subj.id, CourseOutcome.is_current.is_(True))
            .order_by(CourseOutcome.sort_order, CourseOutcome.code)
        )
        .scalars()
        .all()
    )
    a_items = _build_assignment_responses(db, assignments)
    return SubjectDetailResponse(
        id=subj.id,
        department_id=subj.department_id,
        programme_id=subj.programme_id,
        programme_name=prog.name if prog else "",
        code=subj.code,
        name=subj.name,
        semester=subj.semester,
        year_of_study=subj.year_of_study,
        credits=subj.credits,
        theory_practical=subj.theory_practical,
        syllabus_summary=subj.syllabus_summary,
        is_active=subj.is_active,
        assigned_teacher_name=a_items[0].teacher_name if a_items else None,
        assigned_teacher_id=a_items[0].teacher_user_id if a_items else None,
        assignments_count=len(a_items),
        co_count=len(cos),
        assignments=a_items,
        course_outcomes=[CourseOutcomeSummary.model_validate(c) for c in cos],
    )


@router.patch("/subjects/{subject_id}", response_model=SubjectDetailResponse)
def update_subject(
    subject_id: uuid.UUID,
    payload: SubjectUpdateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> SubjectDetailResponse:
    dept = _require_hod_dept(db, current_user)
    subj = _get_dept_subject(db, subject_id, dept.id)
    before = {"code": subj.code, "name": subj.name, "semester": subj.semester}
    updates = payload.model_dump(exclude_unset=True)
    if "programme_id" in updates and updates["programme_id"] is not None:
        _get_dept_programme(db, updates["programme_id"], dept.id)
    if "code" in updates and updates["code"] is not None:
        new_code = updates["code"].strip().upper()
        if new_code != subj.code:
            exists = db.execute(
                select(Subject).where(Subject.department_id == dept.id, Subject.code == new_code)
            ).scalar_one_or_none()
            if exists is not None:
                raise AppError("SUBJECT_EXISTS", f"Subject code '{new_code}' already exists.", 409)
            subj.code = new_code
        del updates["code"]
    for field, value in updates.items():
        setattr(subj, field, value.strip() if isinstance(value, str) else value)
    write_audit_log(
        db,
        action="subject.update",
        entity_type="subject",
        entity_id=subj.id,
        actor=current_user,
        before=before,
        after={"code": subj.code, "name": subj.name, "semester": subj.semester},
        ip=_client_ip(request),
    )
    db.commit()
    return get_subject_detail(subject_id, current_user, db)


@router.get("/assignments", response_model=list[AssignmentResponse])
def list_assignments(
    teacher_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[AssignmentResponse]:
    dept = _require_hod_dept(db, current_user)
    dept_subj_ids = select(Subject.id).where(Subject.department_id == dept.id)
    stmt = select(SubjectAssignment).where(SubjectAssignment.subject_id.in_(dept_subj_ids))
    if teacher_id is not None:
        stmt = stmt.where(SubjectAssignment.teacher_user_id == teacher_id)
    rows = db.execute(stmt.order_by(SubjectAssignment.assigned_at.desc())).scalars().all()
    return _build_assignment_responses(db, rows)


@router.post("/subjects/{subject_id}/assign", response_model=AssignmentResponse, status_code=201)
def assign_subject(
    subject_id: uuid.UUID,
    payload: AssignmentCreateRequest,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> AssignmentResponse:
    dept = _require_hod_dept(db, current_user)
    subj = _get_dept_subject(db, subject_id, dept.id)

    teacher = db.get(User, payload.teacher_user_id)
    if (
        teacher is None
        or teacher.department_id != dept.id
        or teacher.role != UserRole.teacher
        or not teacher.is_active
    ):
        raise AppError("INVALID_TEACHER", "Select an active teacher from your department.", 400)

    ay = db.get(AcademicYear, payload.academic_year_id)
    if ay is None or ay.institution_id != dept.institution_id:
        raise AppError("INVALID_YEAR", "Invalid academic year.", 400)

    division = payload.division.strip()
    existing = db.execute(
        select(SubjectAssignment).where(
            SubjectAssignment.subject_id == subj.id,
            SubjectAssignment.academic_year_id == ay.id,
            SubjectAssignment.division == division,
        )
    ).scalar_one_or_none()

    if existing is not None:
        prev_teacher_id = str(existing.teacher_user_id)
        existing.teacher_user_id = teacher.id
        existing.assigned_by = current_user.id
        assignment = existing
        action = "subject.reassign"
        before = {"teacher_user_id": prev_teacher_id}
    else:
        assignment = SubjectAssignment(
            subject_id=subj.id,
            teacher_user_id=teacher.id,
            academic_year_id=ay.id,
            division=division,
            assigned_by=current_user.id,
        )
        db.add(assignment)
        action = "subject.assign"
        before = None

    db.flush()
    write_audit_log(
        db,
        action=action,
        entity_type="subject_assignment",
        entity_id=assignment.id,
        actor=current_user,
        before=before,
        after={
            "subject_code": subj.code,
            "teacher_name": teacher.full_name,
            "division": division,
            "academic_year": ay.label,
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(assignment)
    return _build_assignment_responses(db, [assignment])[0]


@router.delete("/assignments/{assignment_id}", status_code=204)
def remove_assignment(
    assignment_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> None:
    dept = _require_hod_dept(db, current_user)
    assignment = db.get(SubjectAssignment, assignment_id)
    if assignment is None:
        raise AppError("NOT_FOUND", "Assignment not found.", 404)
    subj = _get_dept_subject(db, assignment.subject_id, dept.id)
    write_audit_log(
        db,
        action="subject.unassign",
        entity_type="subject_assignment",
        entity_id=assignment.id,
        actor=current_user,
        before={
            "subject_code": subj.code,
            "teacher_user_id": str(assignment.teacher_user_id),
            "division": assignment.division,
        },
        ip=_client_ip(request),
    )
    db.delete(assignment)
    db.commit()


# ── Audit Log ──
@router.get("/audit-logs", response_model=list[AuditLogItem])
def list_hod_audit_logs(
    action: str | None = Query(default=None),
    current_user: User = Depends(require_hod),
    db: Session = Depends(get_db),
) -> list[AuditLogItem]:
    dept = _require_hod_dept(db, current_user)
    dept_users = db.execute(select(User).where(User.department_id == dept.id)).scalars().all()
    user_map = {u.id: u.full_name for u in dept_users}
    stmt = select(AuditLog).where(
        AuditLog.institution_id == current_user.institution_id,
        AuditLog.actor_user_id.in_(list(user_map.keys())),
    )
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    logs = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(200)).scalars().all()
    return [
        AuditLogItem(
            id=log.id,
            actor_user_id=log.actor_user_id,
            actor_name=user_map.get(log.actor_user_id) if log.actor_user_id else "System",
            actor_role=log.actor_role,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            before=log.before,
            after=log.after,
            ip=log.ip,
            created_at=log.created_at,
        )
        for log in logs
    ]
