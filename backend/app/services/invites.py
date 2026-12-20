import html
import logging
import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import generate_invite_token, hash_invite_token
from app.models.enums import InviteStatus, UserRole
from app.models.org import Department, Institution, Invite, User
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


def _try_send_invite_email(
    *,
    email: str,
    invite_link: str,
    role: UserRole,
    recipient_name: str | None = None,
    department_name: str | None = None,
    institution_name: str | None = None,
    inviter_name: str | None = None,
    inviter_email: str | None = None,
    expires_at: datetime | None = None,
) -> tuple[bool, str | None]:
    if not settings.smtp_enabled:
        logger.info("Invite link for %s (%s): %s", email, role.value, invite_link)
        return False, "SMTP disabled. Share the invite link manually."
    try:
        role_label = "Head of Department" if role == UserRole.hod else "Faculty Member"
        org_name = institution_name or "Pune Institute of Computer Technology"
        dept_text = f" ({department_name})" if department_name else ""
        greeting_name = recipient_name.strip() if recipient_name and recipient_name.strip() else ""
        greeting = f"Hello {greeting_name}," if greeting_name else "Hello,"
        inviter_line = f"{inviter_name}" if inviter_name else "an administrator"
        expiry_text = (
            _ensure_aware(expires_at).strftime("%d %b %Y")
            if expires_at
            else f"{settings.invite_expiry_days} days"
        )
        sender_domain = (
            settings.smtp_from.split("@", 1)[1].strip()
            if "@" in settings.smtp_from
            else "localhost"
        )

        msg = EmailMessage()
        msg["Subject"] = f"Invitation to join {org_name} on POORNA"
        msg["From"] = formataddr((f"POORNA · {org_name}", settings.smtp_from))
        msg["To"] = email
        msg["Reply-To"] = inviter_email or settings.smtp_from
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=sender_domain)
        msg["Auto-Submitted"] = "auto-generated"
        msg["X-Entity-Ref-ID"] = uuid.uuid4().hex

        plain_body = (
            f"{greeting}\n\n"
            f"{inviter_line} has invited you to join {org_name}{dept_text} "
            f"as a {role_label} on POORNA (Outcome-Based Education & Attainment Portal).\n\n"
            f"To set up your password and activate your account, open the link below:\n"
            f"{invite_link}\n\n"
            f"This personal invitation link expires on {expiry_text} and can only be used once.\n\n"
            f"If you were not expecting this invitation, you can safely ignore this email.\n\n"
            f"—\n"
            f"POORNA · {org_name}\n"
            f"AI suggests. Faculty approves. Every action is logged.\n"
        )
        msg.set_content(plain_body)

        esc_greeting = html.escape(greeting)
        esc_inviter = html.escape(inviter_line)
        esc_org = html.escape(org_name)
        esc_dept = html.escape(dept_text)
        esc_role = html.escape(role_label)
        esc_expiry = html.escape(expiry_text)
        esc_link = html.escape(invite_link, quote=True)

        html_body = f"""<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px;background:#faf8f3;font-family:Arial,sans-serif;
               color:#1b1f2a;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
      style="max-width:560px;margin:0 auto;background:#fff;border:1px solid #ddd7ca;
             border-radius:6px;overflow:hidden;">
      <tr>
        <td style="background:#17253f;padding:18px 24px;border-bottom:3px solid #c9a227;">
          <div style="font-size:18px;font-weight:bold;color:#fff;letter-spacing:0.03em;">
            POORNA
          </div>
          <div style="font-size:12px;color:#d6dce8;margin-top:2px;">{esc_org}</div>
        </td>
      </tr>
      <tr>
        <td style="padding:24px;font-size:14px;line-height:1.6;">
          <p style="margin:0 0 12px 0;">{esc_greeting}</p>
          <p style="margin:0 0 16px 0;">
            <strong>{esc_inviter}</strong> has invited you to join
            <strong>{esc_org}{esc_dept}</strong> as a <strong>{esc_role}</strong>
            on POORNA, our Outcome-Based Education &amp; Attainment Portal.
          </p>
          <p style="margin:20px 0;">
            <a href="{esc_link}"
              style="display:inline-block;background:#17253f;color:#fff;text-decoration:none;
                     font-weight:bold;padding:10px 20px;border-radius:4px;">
              Accept Invitation &amp; Set Password
            </a>
          </p>
          <p style="margin:0 0 8px 0;font-size:12px;color:#4a5160;">
            Or copy and paste this link into your browser:<br />
            <a href="{esc_link}" style="color:#17253f;word-break:break-all;">{esc_link}</a>
          </p>
          <p style="margin:16px 0 0 0;font-size:12px;color:#4a5160;">
            This personal invitation expires on <strong>{esc_expiry}</strong>
            and can only be used once.
          </p>
        </td>
      </tr>
      <tr>
        <td style="background:#faf8f3;border-top:1px solid #ddd7ca;padding:14px 24px;
                   font-size:11px;color:#6c7382;">
          If you were not expecting this invitation, you can safely ignore this message.<br />
          POORNA &middot; {esc_org}
        </td>
      </tr>
    </table>
  </body>
</html>"""
        msg.add_alternative(html_body, subtype="html")

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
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

    inst = db.get(Institution, department.institution_id)
    link = build_invite_link(raw_token)
    email_sent, email_note = _try_send_invite_email(
        email=normalized_email,
        invite_link=link,
        role=role,
        recipient_name=full_name,
        department_name=department.name,
        institution_name=inst.name if inst else None,
        inviter_name=invited_by.full_name,
        inviter_email=invited_by.email,
        expires_at=expires_at,
    )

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

    dept = db.get(Department, invite.department_id)
    inst = db.get(Institution, invite.institution_id)
    link = build_invite_link(raw_token)
    email_sent, email_note = _try_send_invite_email(
        email=invite.email,
        invite_link=link,
        role=invite.role,
        recipient_name=invite.full_name,
        department_name=dept.name if dept else None,
        institution_name=inst.name if inst else None,
        inviter_name=actor.full_name,
        inviter_email=actor.email,
        expires_at=new_expiry,
    )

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
