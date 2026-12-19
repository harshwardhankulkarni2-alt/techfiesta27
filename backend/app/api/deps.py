from app.core.db import get_db
from app.core.rbac import (
    get_current_user,
    require_department_scope,
    require_role,
    require_subject_access,
)
from app.models.enums import UserRole

require_super_admin = require_role(UserRole.super_admin)
require_hod = require_role(UserRole.hod)
require_teacher = require_role(UserRole.teacher)

__all__ = [
    "get_db",
    "get_current_user",
    "require_role",
    "require_super_admin",
    "require_hod",
    "require_teacher",
    "require_department_scope",
    "require_subject_access",
]
