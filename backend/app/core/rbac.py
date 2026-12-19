import uuid

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.models.curriculum import Subject, SubjectAssignment
from app.models.enums import UserRole
from app.models.org import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("UNAUTHORIZED", "Authentication required.", status.HTTP_401_UNAUTHORIZED)

    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub:
        raise AppError("INVALID_TOKEN", "Token subject missing.", status.HTTP_401_UNAUTHORIZED)

    try:
        user_id = uuid.UUID(str(sub))
    except ValueError as exc:
        raise AppError(
            "INVALID_TOKEN", "Invalid token subject.", status.HTTP_401_UNAUTHORIZED
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(
            "UNAUTHORIZED",
            "User account is inactive or does not exist.",
            status.HTTP_401_UNAUTHORIZED,
        )
    return user


def require_role(*allowed_roles: UserRole):
    allowed = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise AppError(
                "FORBIDDEN",
                "You do not have permission to perform this action.",
                status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _dependency


def require_department_scope(department_id: uuid.UUID, current_user: User) -> None:
    if current_user.role == UserRole.super_admin:
        return
    if current_user.department_id != department_id:
        raise AppError(
            "FORBIDDEN",
            "You do not have access to this department.",
            status.HTTP_403_FORBIDDEN,
        )


def is_teacher_assigned_to_subject(
    db: Session,
    *,
    teacher_user_id: uuid.UUID,
    subject_id: uuid.UUID,
) -> bool:
    stmt = (
        select(SubjectAssignment.id)
        .where(
            SubjectAssignment.subject_id == subject_id,
            SubjectAssignment.teacher_user_id == teacher_user_id,
        )
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none() is not None


def require_subject_access(
    db: Session,
    *,
    subject_id: uuid.UUID,
    current_user: User,
    allow_read_only_for_admin: bool = False,
) -> Subject:
    """Enforce server-side subject scoping.

    Teachers requesting an unassigned subject receive 404 (not 403) per docs/04_API_SPEC.md
    to avoid leaking subject existence.
    """
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise AppError("NOT_FOUND", "Subject not found.", status.HTTP_404_NOT_FOUND)

    if current_user.role == UserRole.super_admin:
        if allow_read_only_for_admin:
            return subject
        raise AppError(
            "FORBIDDEN",
            "Super Admin cannot access subject editing workflows.",
            status.HTTP_403_FORBIDDEN,
        )

    if current_user.role == UserRole.hod:
        if subject.department_id != current_user.department_id:
            raise AppError("NOT_FOUND", "Subject not found.", status.HTTP_404_NOT_FOUND)
        return subject

    if current_user.role == UserRole.teacher:
        if not is_teacher_assigned_to_subject(
            db, teacher_user_id=current_user.id, subject_id=subject.id
        ):
            # Explicitly return 404 per docs/04_API_SPEC.md
            raise AppError("NOT_FOUND", "Subject not found.", status.HTTP_404_NOT_FOUND)
        return subject

    raise AppError("FORBIDDEN", "Access denied.", status.HTTP_403_FORBIDDEN)
