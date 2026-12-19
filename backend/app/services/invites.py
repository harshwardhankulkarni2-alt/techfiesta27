import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import generate_invite_token, hash_invite_token
from app.models.enums import InviteStatus, UserRole
from app.models.org import Department, Invite, User
from app.services.audit import write_audit_log

logger = logging.getLogger(__name__)


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def effective_invite_status(invite: Invite) -> InviteStatus:
    if invite.status == InviteStatus.pending and _ensure_aware(invite.expires_at) < datetime.now(
        UTC
    ):
        return InviteStatus.expired
    return invite.status


def build_invite_link(raw_token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/invite/{raw_token}"


def _try_send_invite_email(email: str, invite_link: str, role: UserRole) -> tuple[bool, str | None]:
    if not settings.smtp_enabled:
        logger.info("Invite link for %s (%s): %s", email, role.value, invite_link)
        return False, "SMTP disabled. Share the invite link manually."
    try:
        msg = EmailMessage()
        msg["Subject"] = "POORNA — Account Invitation"
        msg["From"] = settings.smtp_from
        msg["To"] = email
        msg.set_content(
            f"You have been invited as {role.value.replace('_', ' ').title()} on POORNA.\n\n"
            f"Accept your invitation here: {invite_link}\n"
        )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if settings.smtp_user and settings.smtp_password:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
        return True, None
    except Exception as exc:  # pragma: no cover - SMTP optional
        logger.warning("Failed to send invite email to %s: %s", email, exc)
        return False, "Email not sent, share link manually."


def create_invite(
    db: Session,
    *,
    department: Department,
    email: str,
    full_name: str | None,
    role: UserRole,
    invited_by: User,
    ip: str | None = None,
) -> tuple[Invite, str, bool, str | None]:
    normalized_email = email.strip().lower()
    now = datetime.now(UTC)

    # Check if an active user with this email already exists
    existing_user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    if existing_user is not None:
        raise AppError("USER_EXISTS", "A user with this email already exists.", 409)

    # D4: Transition any past-due pending HoD invites for this department to expired
    if role == UserRole.hod:
        stale_hod_invites = (
            db.execute(
                select(Invite).where(
                    Invite.department_id == department.id,
                    Invite.role == UserRole.hod,
                    Invite.status == InviteStatus.pending,
                )
            )
            .scalars()
            .all()
        )
        for existing in stale_hod_invites:
            if _ensure_aware(existing.expires_at) < now:
                existing.status = InviteStatus.expired
            else:
                raise AppError(
                    "ACTIVE_HOD_INVITE_EXISTS",
                    "This department already has an active pending HoD invitation.",
                    409,
                )

    raw_token, token_hash = generate_invite_token()
    expires_at = now + timedelta(days=settings.invite_expiry_days)

    invite = Invite(
        institution_id=department.institution_id,
        email=normalized_email,
        full_name=full_name,
        role=role,
        department_id=department.id,
        token_hash=token_hash,
        expires_at=expires_at,
        status=InviteStatus.pending,
        invited_by=invited_by.id,
    )
    db.add(invite)
    db.flush()

    link = build_invite_link(raw_token)
    email_sent, email_note = _try_send_invite_email(normalized_email, link, role)

    write_audit_log(
        db,
        action="invite.send",
        entity_type="invite",
        entity_id=invite.id,
        actor=invited_by,
        after={
            "email": normalized_email,
            "role": role.value,
            "department_id": str(department.id),
            "expires_at": expires_at.isoformat(),
        },
        ip=ip,
    )
    return invite, link, email_sent, email_note


def resend_invite(
    db: Session,
    *,
    invite: Invite,
    actor: User,
    ip: str | None = None,
) -> tuple[Invite, str, bool, str | None]:
    if invite.status == InviteStatus.accepted:
        raise AppError("INVITE_ALREADY_ACCEPTED", "Accepted invites cannot be resent.", 409)
    if invite.status == InviteStatus.revoked:
        raise AppError("INVITE_REVOKED", "Revoked invites cannot be resent.", 409)

    raw_token, token_hash = generate_invite_token()
    new_expiry = datetime.now(UTC) + timedelta(days=settings.invite_expiry_days)
    invite.token_hash = token_hash
    invite.expires_at = new_expiry
    invite.status = InviteStatus.pending

    link = build_invite_link(raw_token)
    email_sent, email_note = _try_send_invite_email(invite.email, link, invite.role)

    write_audit_log(
        db,
        action="invite.resend",
        entity_type="invite",
        entity_id=invite.id,
        actor=actor,
        after={"expires_at": new_expiry.isoformat(), "status": InviteStatus.pending.value},
        ip=ip,
    )
    return invite, link, email_sent, email_note


def revoke_invite(
    db: Session,
    *,
    invite: Invite,
    actor: User,
    ip: str | None = None,
) -> Invite:
    if invite.status == InviteStatus.accepted:
        raise AppError("INVITE_ALREADY_ACCEPTED", "Accepted invites cannot be revoked.", 409)
    before = {"status": invite.status.value}
    invite.status = InviteStatus.revoked
    write_audit_log(
        db,
        action="invite.revoke",
        entity_type="invite",
        entity_id=invite.id,
        actor=actor,
        before=before,
        after={"status": invite.status.value},
        ip=ip,
    )
    return invite


def get_invite_by_raw_token(db: Session, raw_token: str) -> Invite:
    token_hash = hash_invite_token(raw_token)
    invite = db.execute(select(Invite).where(Invite.token_hash == token_hash)).scalar_one_or_none()
    if invite is None:
        raise AppError("INVITE_NOT_FOUND", "Invitation link is invalid.", 404)
    return invite


def ensure_invite_acceptable(invite: Invite) -> None:
    status_now = effective_invite_status(invite)
    if status_now == InviteStatus.accepted:
        raise AppError("INVITE_ALREADY_ACCEPTED", "This invitation has already been used.", 409)
    if status_now == InviteStatus.revoked:
        raise AppError("INVITE_REVOKED", "This invitation has been revoked.", 410)
    if status_now == InviteStatus.expired:
        raise AppError("INVITE_EXPIRED", "This invitation has expired.", 410)
