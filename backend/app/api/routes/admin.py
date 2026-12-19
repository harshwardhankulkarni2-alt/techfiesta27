import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_super_admin
from app.core.errors import AppError
from app.models.audit import AuditLog
from app.models.curriculum import Subject
from app.models.enums import InviteStatus, UserRole
from app.models.org import AcademicYear, Department, Institution, Invite, User
from app.models.programme import Programme
from app.schemas.auth import InviteCreateRequest, InviteResponse
from app.schemas.org import (
    AcademicYearCreateRequest,
    AcademicYearResponse,
    ActionItem,
    AdminInviteListItem,
    AuditLogItem,
    DepartmentCreateRequest,
    DepartmentSummaryResponse,
    DepartmentUpdateRequest,
    InstitutionResponse,
    InstitutionUpdateRequest,
    ProgrammeResponse,
)
from app.services.audit import write_audit_log
from app.services.invites import (
    create_invite,
    effective_invite_status,
    resend_invite,
    revoke_invite,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _build_department_summary(db: Session, dept: Department) -> DepartmentSummaryResponse:
    hod_user = db.get(User, dept.hod_user_id) if dept.hod_user_id else None
    teachers_count = db.execute(
        select(func.count(User.id)).where(
            User.department_id == dept.id,
            User.role == UserRole.teacher,
            User.is_active.is_(True),
        )
    ).scalar_one()
    subjects_count = db.execute(
        select(func.count(Subject.id)).where(
            Subject.department_id == dept.id,
            Subject.is_active.is_(True),
        )
    ).scalar_one()
    programmes_count = db.execute(
        select(func.count(Programme.id)).where(Programme.department_id == dept.id)
    ).scalar_one()

    hod_status = "not_invited"
    pending_invite_id = None
    pending_invite_email = None
    pending_invite_expires_at = None

    if hod_user is not None and hod_user.is_active:
        hod_status = "active"
    else:
        latest_hod_inv = db.execute(
            select(Invite)
            .where(
                Invite.department_id == dept.id,
                Invite.role == UserRole.hod,
                Invite.status.in_([InviteStatus.pending, InviteStatus.expired]),
            )
            .order_by(Invite.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest_hod_inv is not None:
            eff = effective_invite_status(latest_hod_inv)
            if eff == InviteStatus.pending:
                hod_status = "invite_pending"
                pending_invite_id = latest_hod_inv.id
                pending_invite_email = latest_hod_inv.email
                pending_invite_expires_at = latest_hod_inv.expires_at
            elif eff == InviteStatus.expired:
                hod_status = "invite_expired"
                pending_invite_id = latest_hod_inv.id
                pending_invite_email = latest_hod_inv.email
                pending_invite_expires_at = latest_hod_inv.expires_at

    return DepartmentSummaryResponse(
        id=dept.id,
        name=dept.name,
        code=dept.code,
        established_year=dept.established_year,
        hod_user_id=dept.hod_user_id,
        hod_name=hod_user.full_name if hod_user else None,
        hod_email=hod_user.email if hod_user else None,
        hod_status=hod_status,
        pending_invite_id=pending_invite_id,
        pending_invite_email=pending_invite_email,
        pending_invite_expires_at=pending_invite_expires_at,
        teachers_count=teachers_count,
        subjects_count=subjects_count,
        programmes_count=programmes_count,
    )


@router.get("/dashboard")
def get_admin_dashboard(
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict:
    institution = db.get(Institution, current_user.institution_id)
    current_year = (
        db.get(AcademicYear, institution.current_academic_year_id)
        if (institution and institution.current_academic_year_id)
        else None
    )
    departments = (
        db.execute(
            select(Department)
            .where(Department.institution_id == current_user.institution_id)
            .order_by(Department.code)
        )
        .scalars()
        .all()
    )
    summaries = [_build_department_summary(db, d) for d in departments]

    active_hods = sum(1 for s in summaries if s.hod_status == "active")
    total_teachers = sum(s.teachers_count for s in summaries)
    total_subjects = sum(s.subjects_count for s in summaries)

    action_items: list[ActionItem] = []
    for s in summaries:
        if s.hod_status == "not_invited":
            action_items.append(
                ActionItem(
                    label=f"Department {s.code} ({s.name}) has no HoD assigned",
                    severity="warn",
                    to=f"/admin/departments/{s.id}",
                )
            )
        elif s.hod_status == "invite_expired":
            action_items.append(
                ActionItem(
                    label=f"HoD invite expired for department {s.code}",
                    severity="bad",
                    to=f"/admin/departments/{s.id}",
                )
            )
        elif s.hod_status == "invite_pending":
            action_items.append(
                ActionItem(
                    label=f"HoD invite pending acceptance for {s.code} ({s.pending_invite_email})",
                    severity="info",
                    to=f"/admin/departments/{s.id}",
                )
            )
    if not departments:
        action_items.append(
            ActionItem(
                label="Create your first department to begin onboarding HoDs",
                severity="info",
                to="/admin/departments",
            )
        )

    return {
        "institution": InstitutionResponse.model_validate(institution) if institution else None,
        "current_academic_year": (
            AcademicYearResponse.model_validate(current_year) if current_year else None
        ),
        "kpis": {
            "departments": len(summaries),
            "hods_active": active_hods,
            "teachers_active": total_teachers,
            "subjects_total": total_subjects,
        },
        "departments": [s.model_dump(mode="json") for s in summaries],
        "action_items": [a.model_dump() for a in action_items],
    }


@router.get("/institution", response_model=InstitutionResponse)
def get_institution(
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InstitutionResponse:
    inst = db.get(Institution, current_user.institution_id)
    if inst is None:
        raise AppError("NOT_FOUND", "Institution not found.", 404)
    return InstitutionResponse.model_validate(inst)


@router.patch("/institution", response_model=InstitutionResponse)
def update_institution(
    payload: InstitutionUpdateRequest,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InstitutionResponse:
    inst = db.get(Institution, current_user.institution_id)
    if inst is None:
        raise AppError("NOT_FOUND", "Institution not found.", 404)

    before = {
        "name": inst.name,
        "short_name": inst.short_name,
        "city": inst.city,
        "state": inst.state,
        "affiliating_university": inst.affiliating_university,
        "established_year": inst.established_year,
    }
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(inst, field, value.strip() if isinstance(value, str) else value)

    after = {
        "name": inst.name,
        "short_name": inst.short_name,
        "city": inst.city,
        "state": inst.state,
        "affiliating_university": inst.affiliating_university,
        "established_year": inst.established_year,
    }
    write_audit_log(
        db,
        action="institution.update",
        entity_type="institution",
        entity_id=inst.id,
        actor=current_user,
        before=before,
        after=after,
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(inst)
    return InstitutionResponse.model_validate(inst)


@router.get("/academic-years", response_model=list[AcademicYearResponse])
def list_academic_years(
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AcademicYearResponse]:
    rows = (
        db.execute(
            select(AcademicYear)
            .where(AcademicYear.institution_id == current_user.institution_id)
            .order_by(AcademicYear.start_date.desc())
        )
        .scalars()
        .all()
    )
    return [AcademicYearResponse.model_validate(r) for r in rows]


@router.post("/academic-years", response_model=AcademicYearResponse, status_code=201)
def create_academic_year(
    payload: AcademicYearCreateRequest,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AcademicYearResponse:
    if payload.end_date <= payload.start_date:
        raise AppError("INVALID_DATES", "End date must be after start date.", 422)
    label = payload.label.strip()
    existing = db.execute(
        select(AcademicYear).where(
            AcademicYear.institution_id == current_user.institution_id,
            AcademicYear.label == label,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("YEAR_EXISTS", f"Academic year '{label}' already exists.", 409)

    row = AcademicYear(
        institution_id=current_user.institution_id,
        label=label,
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_current=False,
    )
    db.add(row)
    db.flush()
    write_audit_log(
        db,
        action="academic_year.create",
        entity_type="academic_year",
        entity_id=row.id,
        actor=current_user,
        after={"label": row.label},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return AcademicYearResponse.model_validate(row)


@router.post("/academic-years/{year_id}/set-current", response_model=AcademicYearResponse)
def set_current_academic_year(
    year_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AcademicYearResponse:
    target = db.get(AcademicYear, year_id)
    if target is None or target.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Academic year not found.", 404)

    all_years = (
        db.execute(
            select(AcademicYear).where(AcademicYear.institution_id == current_user.institution_id)
        )
        .scalars()
        .all()
    )
    prev_label = None
    for yr in all_years:
        if yr.is_current:
            prev_label = yr.label
        yr.is_current = yr.id == target.id

    inst = db.get(Institution, current_user.institution_id)
    if inst is not None:
        inst.current_academic_year_id = target.id

    write_audit_log(
        db,
        action="academic_year.set_current",
        entity_type="academic_year",
        entity_id=target.id,
        actor=current_user,
        before={"current": prev_label},
        after={"current": target.label},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(target)
    return AcademicYearResponse.model_validate(target)


@router.get("/departments", response_model=list[DepartmentSummaryResponse])
def list_departments(
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[DepartmentSummaryResponse]:
    depts = (
        db.execute(
            select(Department)
            .where(Department.institution_id == current_user.institution_id)
            .order_by(Department.code)
        )
        .scalars()
        .all()
    )
    return [_build_department_summary(db, d) for d in depts]


@router.post("/departments", response_model=DepartmentSummaryResponse, status_code=201)
def create_department(
    payload: DepartmentCreateRequest,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> DepartmentSummaryResponse:
    code = payload.code.strip().upper()
    existing = db.execute(
        select(Department).where(
            Department.institution_id == current_user.institution_id,
            Department.code == code,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("DEPARTMENT_EXISTS", f"Department code '{code}' already exists.", 409)

    dept = Department(
        institution_id=current_user.institution_id,
        name=payload.name.strip(),
        code=code,
        established_year=payload.established_year,
    )
    db.add(dept)
    db.flush()

    write_audit_log(
        db,
        action="department.create",
        entity_type="department",
        entity_id=dept.id,
        actor=current_user,
        after={"name": dept.name, "code": dept.code},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(dept)
    return _build_department_summary(db, dept)


@router.get("/departments/{department_id}")
def get_department_detail(
    department_id: uuid.UUID,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict:
    dept = db.get(Department, department_id)
    if dept is None or dept.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Department not found.", 404)

    summary = _build_department_summary(db, dept)
    programmes = (
        db.execute(
            select(Programme).where(Programme.department_id == dept.id).order_by(Programme.name)
        )
        .scalars()
        .all()
    )
    return {
        **summary.model_dump(mode="json"),
        "programmes": [
            ProgrammeResponse(
                id=p.id,
                department_id=p.department_id,
                name=p.name,
                level=p.level,
                duration_years=p.duration_years,
                intake=p.intake,
            ).model_dump(mode="json")
            for p in programmes
        ],
    }


@router.patch("/departments/{department_id}", response_model=DepartmentSummaryResponse)
def update_department(
    department_id: uuid.UUID,
    payload: DepartmentUpdateRequest,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> DepartmentSummaryResponse:
    dept = db.get(Department, department_id)
    if dept is None or dept.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Department not found.", 404)

    before = {"name": dept.name, "code": dept.code, "established_year": dept.established_year}
    if payload.code is not None:
        new_code = payload.code.strip().upper()
        if new_code != dept.code:
            exists = db.execute(
                select(Department).where(
                    Department.institution_id == current_user.institution_id,
                    Department.code == new_code,
                )
            ).scalar_one_or_none()
            if exists is not None:
                raise AppError("DEPARTMENT_EXISTS", f"Code '{new_code}' already exists.", 409)
            dept.code = new_code
    if payload.name is not None:
        dept.name = payload.name.strip()
    if "established_year" in payload.model_fields_set:
        dept.established_year = payload.established_year

    write_audit_log(
        db,
        action="department.update",
        entity_type="department",
        entity_id=dept.id,
        actor=current_user,
        before=before,
        after={"name": dept.name, "code": dept.code, "established_year": dept.established_year},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(dept)
    return _build_department_summary(db, dept)


@router.post(
    "/departments/{department_id}/invite-hod",
    response_model=InviteResponse,
    status_code=201,
)
def invite_hod(
    department_id: uuid.UUID,
    payload: InviteCreateRequest,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InviteResponse:
    dept = db.get(Department, department_id)
    if dept is None or dept.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Department not found.", 404)

    invite, link, email_sent, email_note = create_invite(
        db,
        department=dept,
        email=payload.email,
        full_name=payload.full_name,
        role=UserRole.hod,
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


@router.get("/invites", response_model=list[AdminInviteListItem])
def list_invites(
    status: InviteStatus | None = Query(default=None),
    role: UserRole | None = Query(default=None),
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AdminInviteListItem]:
    stmt = select(Invite).where(Invite.institution_id == current_user.institution_id)
    if role is not None:
        stmt = stmt.where(Invite.role == role)
    invites = db.execute(stmt.order_by(Invite.created_at.desc())).scalars().all()

    dept_map = {
        d.id: d
        for d in db.execute(
            select(Department).where(Department.institution_id == current_user.institution_id)
        )
        .scalars()
        .all()
    }
    user_map = {
        u.id: u.full_name
        for u in db.execute(select(User).where(User.institution_id == current_user.institution_id))
        .scalars()
        .all()
    }

    items: list[AdminInviteListItem] = []
    for inv in invites:
        eff = effective_invite_status(inv)
        if status is not None and eff != status:
            continue
        dept = dept_map.get(inv.department_id)
        items.append(
            AdminInviteListItem(
                id=inv.id,
                email=inv.email,
                full_name=inv.full_name,
                role=inv.role,
                department_id=inv.department_id,
                department_name=dept.name if dept else "",
                department_code=dept.code if dept else "",
                status=eff,
                expires_at=inv.expires_at,
                invited_by_name=user_map.get(inv.invited_by, "Unknown"),
            )
        )
    return items


@router.post("/invites/{invite_id}/resend", response_model=InviteResponse)
def resend_admin_invite(
    invite_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InviteResponse:
    invite = db.get(Invite, invite_id)
    if invite is None or invite.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Invite not found.", 404)
    invite, link, email_sent, email_note = resend_invite(
        db,
        invite=invite,
        actor=current_user,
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


@router.post("/invites/{invite_id}/revoke", response_model=InviteResponse)
def revoke_admin_invite(
    invite_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InviteResponse:
    invite = db.get(Invite, invite_id)
    if invite is None or invite.institution_id != current_user.institution_id:
        raise AppError("NOT_FOUND", "Invite not found.", 404)
    invite = revoke_invite(
        db,
        invite=invite,
        actor=current_user,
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
    )


@router.get("/audit-logs", response_model=list[AuditLogItem])
def list_admin_audit_logs(
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AuditLogItem]:
    stmt = select(AuditLog).where(AuditLog.institution_id == current_user.institution_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type.strip())
    logs = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(200)).scalars().all()
    user_map = {
        u.id: u.full_name
        for u in db.execute(select(User).where(User.institution_id == current_user.institution_id))
        .scalars()
        .all()
    }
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
