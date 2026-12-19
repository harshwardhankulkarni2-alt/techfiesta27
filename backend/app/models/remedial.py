import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import RemedialSource, RemedialStatus, RemedialType, pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class RemedialAction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "remedial_actions"

    weak_co_flag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("weak_co_flags.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_outcome_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("course_outcomes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[RemedialType] = mapped_column(
        pg_enum(RemedialType, "remedial_type"),
        nullable=False,
    )
    source: Mapped[RemedialSource] = mapped_column(
        pg_enum(RemedialSource, "remedial_source"),
        nullable=False,
        default=RemedialSource.faculty,
    )
    status: Mapped[RemedialStatus] = mapped_column(
        pg_enum(RemedialStatus, "remedial_status"),
        nullable=False,
        default=RemedialStatus.planned,
    )
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_student_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )


class RemedialOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "remedial_outcomes"

    remedial_action_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("remedial_actions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pre_level: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    post_level: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    measured_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
