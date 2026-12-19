from collections.abc import Callable
from datetime import UTC, datetime
from functools import wraps
from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.org import User


def _serialize(data: Any) -> dict[str, Any] | None:
    if data is None:
        return None
    encoded = jsonable_encoder(data)
    if isinstance(encoded, dict):
        return encoded
    return {"value": encoded}


def write_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | UUID | None = None,
    actor: User | None = None,
    actor_user_id: UUID | None = None,
    actor_role: str | None = None,
    institution_id: UUID | None = None,
    before: Any = None,
    after: Any = None,
    ip: str | None = None,
) -> AuditLog:
    """Append an immutable audit log entry inside the current DB transaction."""
    resolved_actor_id = actor.id if actor else actor_user_id
    resolved_role = (
        actor.role.value
        if (actor and hasattr(actor.role, "value"))
        else (str(actor.role) if actor else actor_role)
    )
    resolved_inst_id = actor.institution_id if actor else institution_id

    entry = AuditLog(
        institution_id=resolved_inst_id,
        actor_user_id=resolved_actor_id,
        actor_role=resolved_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=_serialize(before),
        after=_serialize(after),
        ip=ip,
        created_at=datetime.now(UTC),
    )
    db.add(entry)
    return entry


def audited(action: str, entity_type: str) -> Callable:
    """Decorator marking a mutating route/service for automatic audit logging.

    Routes with rich before/after state should call ``write_audit_log`` directly; this decorator
    logs the action automatically when ``db`` and ``current_user`` kwargs are available.
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            result = fn(*args, **kwargs)
            db: Session | None = kwargs.get("db")
            user: User | None = kwargs.get("current_user")
            if db is not None:
                entity_id = getattr(result, "id", None)
                if entity_id is None and isinstance(result, dict):
                    entity_id = result.get("id")
                write_audit_log(
                    db,
                    action=action,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    actor=user,
                    after=result if isinstance(result, dict) else None,
                )
            return result

        return wrapper

    return decorator
