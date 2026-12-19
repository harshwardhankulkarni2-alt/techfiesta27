import enum

from sqlalchemy import Enum as SAEnum


class UserRole(str, enum.Enum):
    super_admin = "super_admin"
    hod = "hod"
    teacher = "teacher"


class InviteStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    expired = "expired"
    revoked = "revoked"


class ReviewStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    edited = "edited"
    rejected = "rejected"


class CoStatus(str, enum.Enum):
    draft = "draft"
    verified = "verified"


class ReportStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    returned = "returned"
    approved = "approved"


class AssessmentType(str, enum.Enum):
    internal = "internal"
    end_sem = "end_sem"
    assignment = "assignment"
    practical = "practical"
    oral = "oral"
    project = "project"


class AssessmentStatus(str, enum.Enum):
    draft = "draft"
    mapped = "mapped"
    marks_loaded = "marks_loaded"
    locked = "locked"


class SuggestionKind(str, enum.Enum):
    co_quality = "co_quality"
    bloom_level = "bloom_level"
    co_po_map = "co_po_map"
    co_pso_map = "co_pso_map"
    question_co_map = "question_co_map"
    coverage = "coverage"
    teaching = "teaching"
    remedial = "remedial"


class UploadKind(str, enum.Enum):
    syllabus = "syllabus"
    teaching_material = "teaching_material"
    question_paper = "question_paper"
    marks = "marks"
    attendance = "attendance"
    feedback = "feedback"
    survey = "survey"
    roster = "roster"


class UploadStatus(str, enum.Enum):
    uploaded = "uploaded"
    parsed = "parsed"
    validated = "validated"
    failed = "failed"


class ValidationSeverity(str, enum.Enum):
    error = "error"
    warning = "warning"


class RemedialStatus(str, enum.Enum):
    planned = "planned"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"


class RemedialType(str, enum.Enum):
    remedial_session = "remedial_session"
    targeted_assignment = "targeted_assignment"
    revised_teaching = "revised_teaching"
    re_assessment = "re_assessment"
    other = "other"


class Severity(str, enum.Enum):
    mild = "mild"
    moderate = "moderate"
    critical = "critical"


class WeakCoStatus(str, enum.Enum):
    open = "open"
    addressed = "addressed"
    closed = "closed"


class AISource(str, enum.Enum):
    live = "live"
    cache = "cache"
    mock = "mock"


class MappingSource(str, enum.Enum):
    ai = "ai"
    faculty = "faculty"
    ai_edited = "ai_edited"


class RollupWeighting(str, enum.Enum):
    credits = "credits"
    equal = "equal"


class Granularity(str, enum.Enum):
    question = "question"
    total = "total"


class ProgrammeLevel(str, enum.Enum):
    UG = "UG"
    PG = "PG"


class SubjectDeliveryType(str, enum.Enum):
    theory = "theory"
    practical = "practical"
    both = "both"


class ReportKind(str, enum.Enum):
    subject = "subject"
    department_nba = "department_nba"
    institution_nba = "institution_nba"


class ReportFormat(str, enum.Enum):
    pdf = "pdf"
    xlsx = "xlsx"


class RemedialSource(str, enum.Enum):
    ai_suggested = "ai_suggested"
    faculty = "faculty"


def pg_enum(enum_cls: type[enum.Enum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=True,
        create_constraint=True,
        values_callable=lambda obj: [member.value for member in obj],
    )
