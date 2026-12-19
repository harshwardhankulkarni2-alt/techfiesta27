import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    CoStatus,
    InviteStatus,
    ProgrammeLevel,
    RollupWeighting,
    SubjectDeliveryType,
    UserRole,
)


# ── Institution & Academic Years ──
class InstitutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    short_name: str
    city: str
    state: str
    affiliating_university: str
    established_year: int | None
    current_academic_year_id: uuid.UUID | None


class InstitutionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    short_name: str | None = Field(default=None, min_length=2, max_length=40)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    affiliating_university: str | None = Field(default=None, min_length=2, max_length=200)
    established_year: int | None = Field(default=None, ge=1800, le=2100)


class AcademicYearCreateRequest(BaseModel):
    label: str = Field(min_length=4, max_length=20)
    start_date: date
    end_date: date


class AcademicYearResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    start_date: date
    end_date: date
    is_current: bool


# ── Departments (Admin) ──
class DepartmentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=20)
    established_year: int | None = Field(default=None, ge=1800, le=2100)


class DepartmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    code: str | None = Field(default=None, min_length=2, max_length=20)
    established_year: int | None = Field(default=None, ge=1800, le=2100)


class DepartmentSummaryResponse(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    established_year: int | None
    hod_user_id: uuid.UUID | None
    hod_name: str | None = None
    hod_email: str | None = None
    hod_status: str  # active | invite_pending | invite_expired | not_invited
    pending_invite_id: uuid.UUID | None = None
    pending_invite_email: str | None = None
    pending_invite_expires_at: datetime | None = None
    teachers_count: int = 0
    subjects_count: int = 0
    programmes_count: int = 0


# ── Programmes, POs, PSOs, Settings (HoD) ──
class ProgrammeCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    level: ProgrammeLevel = ProgrammeLevel.UG
    duration_years: int = Field(default=4, ge=1, le=6)
    intake: int | None = Field(default=None, ge=1, le=2000)


class ProgrammeUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    level: ProgrammeLevel | None = None
    duration_years: int | None = Field(default=None, ge=1, le=6)
    intake: int | None = Field(default=None, ge=1, le=2000)


class ProgrammeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    department_id: uuid.UUID
    name: str
    level: ProgrammeLevel
    duration_years: int
    intake: int | None
    po_count: int = 0
    pso_count: int = 0


class OutcomeCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=16)
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(min_length=5, max_length=2000)
    sort_order: int | None = None


class OutcomeUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=16)
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    sort_order: int | None = None


class POResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    programme_id: uuid.UUID
    code: str
    title: str
    description: str
    sort_order: int


class PSOResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    programme_id: uuid.UUID
    code: str
    title: str
    description: str


class AttainmentSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    department_id: uuid.UUID
    target_marks_pct: Decimal
    level3_min_pct: Decimal
    level2_min_pct: Decimal
    level1_min_pct: Decimal
    direct_weight: Decimal
    indirect_weight: Decimal
    co_target_level: Decimal
    po_target_level: Decimal
    default_internal_weight: Decimal
    default_end_sem_weight: Decimal
    rollup_weighting: RollupWeighting


class AttainmentSettingsUpdateRequest(BaseModel):
    target_marks_pct: Decimal = Field(ge=0, le=100)
    level3_min_pct: Decimal = Field(ge=0, le=100)
    level2_min_pct: Decimal = Field(ge=0, le=100)
    level1_min_pct: Decimal = Field(ge=0, le=100)
    direct_weight: Decimal = Field(ge=0, le=1)
    indirect_weight: Decimal = Field(ge=0, le=1)
    co_target_level: Decimal = Field(ge=0, le=3)
    po_target_level: Decimal = Field(ge=0, le=3)
    default_internal_weight: Decimal = Field(ge=0, le=1)
    default_end_sem_weight: Decimal = Field(ge=0, le=1)
    rollup_weighting: RollupWeighting = RollupWeighting.credits


# ── Subjects & Assignments (HoD) ──
class DraftCoInput(BaseModel):
    code: str | None = Field(default=None, max_length=16)
    statement: str = Field(min_length=5, max_length=1000)
    bloom_level: int = Field(ge=1, le=6)
    bloom_verb: str | None = Field(default=None, max_length=60)


class SubjectCreateRequest(BaseModel):
    programme_id: uuid.UUID
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    semester: int = Field(ge=1, le=8)
    year_of_study: int = Field(ge=1, le=4)
    credits: Decimal = Field(default=Decimal("3.0"), gt=0, le=20)
    theory_practical: SubjectDeliveryType = SubjectDeliveryType.theory
    syllabus_summary: str | None = None
    draft_cos: list[DraftCoInput] = Field(default_factory=list)


class SubjectUpdateRequest(BaseModel):
    programme_id: uuid.UUID | None = None
    code: str | None = Field(default=None, min_length=2, max_length=30)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    semester: int | None = Field(default=None, ge=1, le=8)
    year_of_study: int | None = Field(default=None, ge=1, le=4)
    credits: Decimal | None = Field(default=None, gt=0, le=20)
    theory_practical: SubjectDeliveryType | None = None
    syllabus_summary: str | None = None


class AssignmentCreateRequest(BaseModel):
    teacher_user_id: uuid.UUID
    academic_year_id: uuid.UUID
    division: str = Field(default="A", min_length=1, max_length=20)


class AssignmentResponse(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    semester: int
    teacher_user_id: uuid.UUID
    teacher_name: str
    teacher_email: str
    academic_year_id: uuid.UUID
    academic_year_label: str
    division: str
    assigned_at: datetime


class CourseOutcomeSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    statement: str
    bloom_level: int
    bloom_verb: str
    status: CoStatus
    version: int


class SubjectResponse(BaseModel):
    id: uuid.UUID
    department_id: uuid.UUID
    programme_id: uuid.UUID
    programme_name: str
    code: str
    name: str
    semester: int
    year_of_study: int
    credits: Decimal
    theory_practical: SubjectDeliveryType
    syllabus_summary: str | None
    is_active: bool
    assigned_teacher_name: str | None = None
    assigned_teacher_id: uuid.UUID | None = None
    assignments_count: int = 0
    co_count: int = 0


class SubjectDetailResponse(SubjectResponse):
    assignments: list[AssignmentResponse] = Field(default_factory=list)
    course_outcomes: list[CourseOutcomeSummary] = Field(default_factory=list)


# ── Teachers (HoD) ──
class TeacherListItem(BaseModel):
    id: uuid.UUID | None = None
    invite_id: uuid.UUID | None = None
    full_name: str | None = None
    email: str
    designation: str | None = None
    employee_id: str | None = None
    status: str  # active | inactive | invite_pending | invite_expired | invite_revoked
    assigned_subjects_count: int = 0
    expires_at: datetime | None = None


class AdminInviteListItem(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    department_id: uuid.UUID
    department_name: str
    department_code: str
    status: InviteStatus
    expires_at: datetime
    invited_by_name: str


class ActionItem(BaseModel):
    label: str
    severity: str  # info | warn | bad
    to: str


class AuditLogItem(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict | None = None
    after: dict | None = None
    ip: str | None = None
    created_at: datetime
