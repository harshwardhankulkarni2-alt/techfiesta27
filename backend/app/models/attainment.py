import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import Granularity, Severity, WeakCoStatus, pg_enum
from app.models.mixins import JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class AttainmentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "attainment_runs"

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
    division: Mapped[str] = mapped_column(String(20), nullable=False, default="All")
    run_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    settings_snapshot: Mapped[dict] = mapped_column(JSONType, nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(30), nullable=False)


class CoAttainmentResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "co_attainment_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("attainment_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    students_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    internal_pct_attained: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    internal_level: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    end_sem_pct_attained: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    end_sem_level: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    other_tools: Mapped[dict | list | None] = mapped_column(JSONType, nullable=True)
    direct_level: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    indirect_level: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    final_level: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    target_level: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    is_weak: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    severity: Mapped[Severity | None] = mapped_column(
        pg_enum(Severity, "severity"),
        nullable=True,
    )
    granularity: Mapped[Granularity] = mapped_column(
        pg_enum(Granularity, "granularity"),
        nullable=False,
        default=Granularity.question,
    )


class PoAttainmentResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "po_attainment_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("attainment_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    po_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_level: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    contributing_cos: Mapped[list] = mapped_column(JSONType, nullable=False)


class PsoAttainmentResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pso_attainment_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("attainment_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pso_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_specific_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_level: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    contributing_cos: Mapped[list] = mapped_column(JSONType, nullable=False)


class ProgramAttainmentSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "program_attainment_snapshots"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN po_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN pso_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_snapshot_exactly_one_outcome",
        ),
    )

    programme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("programmes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    po_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_outcomes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    pso_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("program_specific_outcomes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    direct_level: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    indirect_level: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    final_level: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    subjects_counted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class WeakCoFlag(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "weak_co_flags"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("attainment_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    severity: Mapped[Severity] = mapped_column(pg_enum(Severity, "severity"), nullable=False)
    gap: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    probable_causes: Mapped[list | dict] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[WeakCoStatus] = mapped_column(
        pg_enum(WeakCoStatus, "weak_co_status"),
        nullable=False,
        default=WeakCoStatus.open,
    )
