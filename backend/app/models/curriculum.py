import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import (
    CoStatus,
    MappingSource,
    SubjectDeliveryType,
    pg_enum,
)
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Subject(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("department_id", "code", name="uq_subjects_department_code"),
    )

    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    programme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("programmes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    semester: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    year_of_study: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    credits: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False, default=Decimal("3.0"))
    theory_practical: Mapped[SubjectDeliveryType] = mapped_column(
        pg_enum(SubjectDeliveryType, "subject_delivery_type"),
        nullable=False,
        default=SubjectDeliveryType.theory,
    )
    syllabus_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SubjectAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subject_assignments"
    __table_args__ = (
        UniqueConstraint(
            "subject_id",
            "academic_year_id",
            "division",
            name="uq_subject_assignments_subject_year_div",
        ),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    division: Mapped[str] = mapped_column(String(20), nullable=False, default="All")
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class CourseOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "course_outcomes"
    __table_args__ = (
        CheckConstraint("bloom_level BETWEEN 1 AND 6", name="ck_course_outcomes_bloom_level"),
        Index(
            "uq_course_outcomes_current",
            "subject_id",
            "academic_year_id",
            "code",
            unique=True,
            postgresql_where=text("is_current = true"),
            sqlite_where=text("is_current = 1"),
        ),
    )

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
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    bloom_level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    bloom_verb: Mapped[str] = mapped_column(String(60), nullable=False)
    target_level: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("2.00")
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[CoStatus] = mapped_column(
        pg_enum(CoStatus, "co_status"),
        nullable=False,
        default=CoStatus.draft,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CoPoMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "co_po_mapping"
    __table_args__ = (
        UniqueConstraint("course_outcome_id", "po_id", name="uq_co_po_mapping_pair"),
        CheckConstraint("strength IN (1, 2, 3)", name="ck_co_po_mapping_strength"),
    )

    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    po_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    strength: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    source: Mapped[MappingSource] = mapped_column(
        pg_enum(MappingSource, "mapping_source"),
        nullable=False,
        default=MappingSource.faculty,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CoPsoMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "co_pso_mapping"
    __table_args__ = (
        UniqueConstraint("course_outcome_id", "pso_id", name="uq_co_pso_mapping_pair"),
        CheckConstraint("strength IN (1, 2, 3)", name="ck_co_pso_mapping_strength"),
    )

    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pso_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_specific_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    strength: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    source: Mapped[MappingSource] = mapped_column(
        pg_enum(MappingSource, "mapping_source"),
        nullable=False,
        default=MappingSource.faculty,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SyllabusUnit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "syllabus_units"
    __table_args__ = (
        UniqueConstraint("subject_id", "unit_no", name="uq_syllabus_units_subject_unit"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    unit_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    topics: Mapped[str] = mapped_column(Text, nullable=False)
    hours: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)


class UnitCoLink(Base):
    __tablename__ = "unit_co_link"

    syllabus_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_units.id", ondelete="CASCADE"),
        primary_key=True,
    )
    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        primary_key=True,
    )
