import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AssessmentStatus,
    AssessmentType,
    CoStatus,
    UploadKind,
    UploadStatus,
    ValidationSeverity,
)


class SyllabusUnitInput(BaseModel):
    unit_no: int = Field(ge=1, le=20)
    title: str = Field(min_length=2, max_length=200)
    topics: str = Field(min_length=2, max_length=4000)
    hours: int | None = Field(default=None, ge=1, le=100)
    co_ids: list[uuid.UUID] = Field(default_factory=list)


class SyllabusUnitResponse(BaseModel):
    id: uuid.UUID
    unit_no: int
    title: str
    topics: str
    hours: int | None
    co_ids: list[uuid.UUID] = Field(default_factory=list)


class CoCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=16)
    statement: str = Field(min_length=5, max_length=1000)
    bloom_level: int = Field(ge=1, le=6)
    bloom_verb: str | None = Field(default=None, max_length=60)


class CoUpdateRequest(BaseModel):
    statement: str | None = Field(default=None, min_length=5, max_length=1000)
    bloom_level: int | None = Field(default=None, ge=1, le=6)
    bloom_verb: str | None = Field(default=None, max_length=60)


class CoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    statement: str
    bloom_level: int
    bloom_verb: str
    target_level: Decimal
    version: int
    status: CoStatus
    is_current: bool


class AssessmentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    type: AssessmentType
    max_marks: Decimal = Field(gt=0, le=500)
    weight: Decimal = Field(gt=0, le=1)
    division: str = Field(default="All", min_length=1, max_length=20)
    conducted_on: date | None = None


class AssessmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    type: AssessmentType | None = None
    max_marks: Decimal | None = Field(default=None, gt=0, le=500)
    weight: Decimal | None = Field(default=None, gt=0, le=1)
    conducted_on: date | None = None


class AssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    academic_year_id: uuid.UUID
    division: str
    name: str
    type: AssessmentType
    max_marks: Decimal
    weight: Decimal
    conducted_on: date | None
    paper_upload_id: uuid.UUID | None
    marks_upload_id: uuid.UUID | None
    status: AssessmentStatus
    question_count: int = 0


class QuestionCoLinkInput(BaseModel):
    course_outcome_id: uuid.UUID
    weight: Decimal = Field(default=Decimal("1.000"), gt=0, le=1)


class QuestionInput(BaseModel):
    q_no: str = Field(min_length=1, max_length=30)
    text: str = Field(min_length=2, max_length=4000)
    max_marks: Decimal = Field(gt=0, le=500)
    bloom_level: int | None = Field(default=None, ge=1, le=6)
    co_links: list[QuestionCoLinkInput] = Field(default_factory=list)


class QuestionResponse(BaseModel):
    id: uuid.UUID
    q_no: str
    text: str
    max_marks: Decimal
    bloom_level: int | None
    sort_order: int
    co_links: list[dict] = Field(default_factory=list)


class ValidationErrorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    upload_batch_id: uuid.UUID | None
    subject_id: uuid.UUID | None
    row_ref: str
    field: str | None
    error_code: str
    message: str
    severity: ValidationSeverity
    resolved: bool
    resolved_at: datetime | None


class UploadBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    kind: UploadKind
    original_filename: str
    size_bytes: int
    status: UploadStatus
    parsed_summary: dict | None
    error_count: int
    created_at: datetime
    validation_errors: list[ValidationErrorResponse] = Field(default_factory=list)
    duplicate_warning: bool = False
