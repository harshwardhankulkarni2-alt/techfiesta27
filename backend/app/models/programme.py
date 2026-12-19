import uuid
from decimal import Decimal

from sqlalchemy import (
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import ProgrammeLevel, RollupWeighting, pg_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Programme(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "programmes"

    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    level: Mapped[ProgrammeLevel] = mapped_column(
        pg_enum(ProgrammeLevel, "programme_level"),
        nullable=False,
        default=ProgrammeLevel.UG,
    )
    duration_years: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    intake: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ProgramOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "program_outcomes"
    __table_args__ = (
        UniqueConstraint("programme_id", "code", name="uq_program_outcomes_programme_code"),
    )

    programme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("programmes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ProgramSpecificOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "program_specific_outcomes"
    __table_args__ = (UniqueConstraint("programme_id", "code", name="uq_psos_programme_code"),)

    programme_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("programmes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class AttainmentSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "attainment_settings"

    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    target_marks_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("60.00")
    )
    level3_min_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("70.00")
    )
    level2_min_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("60.00")
    )
    level1_min_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("50.00")
    )
    direct_weight: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("0.800")
    )
    indirect_weight: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("0.200")
    )
    co_target_level: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("2.00")
    )
    po_target_level: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("2.00")
    )
    default_internal_weight: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("0.300")
    )
    default_end_sem_weight: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("0.700")
    )
    rollup_weighting: Mapped[RollupWeighting] = mapped_column(
        pg_enum(RollupWeighting, "rollup_weighting"),
        nullable=False,
        default=RollupWeighting.credits,
    )
