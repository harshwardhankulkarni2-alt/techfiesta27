from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import InviteStatus, UserRole
from app.models.org import AcademicYear, Department, Institution, User
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    InviteAcceptRequest,
    InviteDetailsResponse,
    LoginRequest,
    SetupBootstrapRequest,
    SetupStatusResponse,
    UpdateProfileRequest,
    UserResponse,
)
from app.services.audit import write_audit_log
from app.services.invites import (
    effective_invite_status,
    ensure_invite_acceptable,
    get_invite_by_raw_token,
)

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/setup/status", response_model=SetupStatusResponse)
def setup_status(db: Session = Depends(get_db)) -> SetupStatusResponse:
    user_count = db.execute(select(func.count(User.id))).scalar_one()
    return SetupStatusResponse(needs_setup=user_count == 0)


@router.post("/setup/bootstrap", response_model=AuthResponse, status_code=201)
def setup_bootstrap(
    payload: SetupBootstrapRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    user_count = db.execute(select(func.count(User.id))).scalar_one()
    if user_count > 0:
        raise AppError("SETUP_COMPLETE", "Initial setup has already been completed.", 409)

    if payload.academic_year_end <= payload.academic_year_start:
        raise AppError("INVALID_DATES", "Academic year end date must be after start date.", 422)

    institution = Institution(
        name=payload.institution_name.strip(),
        short_name=payload.short_name.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        affiliating_university=payload.affiliating_university.strip(),
        established_year=payload.established_year,
    )
    db.add(institution)
    db.flush()

    academic_year = AcademicYear(
        institution_id=institution.id,
        label=payload.academic_year_label.strip(),
        start_date=payload.academic_year_start,
        end_date=payload.academic_year_end,
        is_current=True,
    )
    db.add(academic_year)
    db.flush()

    institution.current_academic_year_id = academic_year.id

    admin_user = User(
        institution_id=institution.id,
        full_name=payload.admin_full_name.strip(),
        email=payload.admin_email.strip().lower(),
        password_hash=hash_password(payload.admin_password),
        role=UserRole.super_admin,
        department_id=None,
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    db.add(admin_user)
    db.flush()

    write_audit_log(
        db,
        action="institution.bootstrap",
        entity_type="institution",
        entity_id=institution.id,
        actor=admin_user,
        after={
            "institution": institution.name,
            "academic_year": academic_year.label,
            "admin_email": admin_user.email,
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(admin_user)

    token = create_access_token(
        user_id=admin_user.id,
        role=admin_user.role.value,
        institution_id=admin_user.institution_id,
        department_id=admin_user.department_id,
    )
    return AuthResponse(access_token=token, user=UserResponse.model_validate(admin_user))


@router.post("/auth/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        write_audit_log(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id if user else None,
            actor_user_id=user.id if user else None,
            actor_role=user.role.value if user else None,
            institution_id=user.institution_id if user else None,
            after={"email": email},
            ip=_client_ip(request),
        )
        db.commit()
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password.", 401)

    user.last_login_at = datetime.now(UTC)
    write_audit_log(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        after={"email": user.email},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(
        user_id=user.id,
        role=user.role.value,
        institution_id=user.institution_id,
        department_id=user.department_id,
    )
    return AuthResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/auth/me", response_model=UserResponse)
def auth_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post("/auth/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    write_audit_log(
        db,
        action="auth.logout",
        entity_type="user",
        entity_id=current_user.id,
        actor=current_user,
        ip=_client_ip(request),
    )
    db.commit()
    return {"message": "Signed out."}


@router.post("/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not verify_password(payload.old_password, current_user.password_hash):
        raise AppError("INVALID_PASSWORD", "Current password is incorrect.", 400)
    current_user.password_hash = hash_password(payload.new_password)
    write_audit_log(
        db,
        action="auth.change_password",
        entity_type="user",
        entity_id=current_user.id,
        actor=current_user,
        ip=_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated."}


@router.patch("/me/profile", response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    before = {"full_name": current_user.full_name, "designation": current_user.designation}
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.designation is not None:
        current_user.designation = payload.designation.strip() or None
    after = {"full_name": current_user.full_name, "designation": current_user.designation}
    write_audit_log(
        db,
        action="profile.update",
        entity_type="user",
        entity_id=current_user.id,
        actor=current_user,
        before=before,
        after=after,
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/invites/{token}", response_model=InviteDetailsResponse)
def get_invite_details(token: str, db: Session = Depends(get_db)) -> InviteDetailsResponse:
    invite = get_invite_by_raw_token(db, token)
    status_now = effective_invite_status(invite)
    dept = db.get(Department, invite.department_id)
    inst = db.get(Institution, invite.institution_id)
    return InviteDetailsResponse(
        email=invite.email,
        full_name=invite.full_name,
        role=invite.role,
        department_id=invite.department_id,
        department_name=dept.name if dept else "",
        institution_name=inst.name if inst else "",
        status=status_now,
        expires_at=invite.expires_at,
    )


@router.post("/invites/{token}/accept", response_model=AuthResponse, status_code=201)
def accept_invite(
    token: str,
    payload: InviteAcceptRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    invite = get_invite_by_raw_token(db, token)
    ensure_invite_acceptable(invite)

    existing = db.execute(select(User).where(User.email == invite.email)).scalar_one_or_none()
    if existing is not None:
        raise AppError("USER_EXISTS", "A user with this email already exists.", 409)

    now = datetime.now(UTC)
    new_user = User(
        institution_id=invite.institution_id,
        full_name=payload.full_name.strip(),
        email=invite.email,
        password_hash=hash_password(payload.password),
        role=invite.role,
        department_id=invite.department_id,
        designation=payload.designation.strip() if payload.designation else None,
        employee_id=payload.employee_id.strip() if payload.employee_id else None,
        is_active=True,
        last_login_at=now,
    )
    db.add(new_user)
    db.flush()

    invite.status = InviteStatus.accepted
    invite.accepted_user_id = new_user.id
    invite.accepted_at = now

    if invite.role == UserRole.hod:
        dept = db.get(Department, invite.department_id)
        if dept is not None:
            dept.hod_user_id = new_user.id

    write_audit_log(
        db,
        action="invite.accept",
        entity_type="invite",
        entity_id=invite.id,
        actor=new_user,
        after={
            "email": new_user.email,
            "role": new_user.role.value,
            "department_id": str(new_user.department_id),
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(new_user)

    access_token = create_access_token(
        user_id=new_user.id,
        role=new_user.role.value,
        institution_id=new_user.institution_id,
        department_id=new_user.department_id,
    )
    return AuthResponse(access_token=access_token, user=UserResponse.model_validate(new_user))
