import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import UploadKind, UploadStatus, ValidationSeverity, pg_enum
from app.models.mixins import JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class UploadBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "upload_batches"

    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[UploadKind] = mapped_column(pg_enum(UploadKind, "upload_kind"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    mime: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[UploadStatus] = mapped_column(
        pg_enum(UploadStatus, "upload_status"),
        nullable=False,
        default=UploadStatus.uploaded,
    )
    parsed_summary: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TeachingMaterial(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "teaching_materials"

    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    upload_batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("upload_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    slide_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inferred_topics: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    inferred_bloom_levels: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)


class ValidationError(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "validation_errors"

    upload_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("upload_batches.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    row_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    field: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_code: Mapped[str] = mapped_column(String(80), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[ValidationSeverity] = mapped_column(
        pg_enum(ValidationSeverity, "validation_severity"),
        nullable=False,
        default=ValidationSeverity.error,
    )
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
