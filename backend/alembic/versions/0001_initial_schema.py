"""Initial POORNA schema (43 tables, enums, constraints, append-only audit trigger).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable, DropTable

import app.models  # noqa: F401 - register all models on Base.metadata
from alembic import context, op
from app.core.db import Base

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AUDIT_TRIGGER_FN = """
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; UPDATE and DELETE are not allowed';
END;
$$ LANGUAGE plpgsql;
"""

AUDIT_TRIGGER_CREATE = """
CREATE TRIGGER trg_audit_logs_immutable
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
"""

AUDIT_TRIGGER_DROP = """
DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
DROP FUNCTION IF EXISTS prevent_audit_log_mutation();
"""


def _collect_enums() -> list[sa.Enum]:
    seen: dict[str, sa.Enum] = {}
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, sa.Enum) and col.type.name:
                seen[col.type.name] = col.type
    return list(seen.values())


def _enum_create_sql(enum_type: sa.Enum) -> str:
    quoted_values = ", ".join(f"'{v}'" for v in enum_type.enums)
    return f'CREATE TYPE "{enum_type.name}" AS ENUM ({quoted_values})'


def upgrade() -> None:
    if context.is_offline_mode():
        dialect = postgresql.dialect()
        for enum_type in _collect_enums():
            op.execute(sa.text(_enum_create_sql(enum_type)))
        alter_fks: list[sa.ForeignKeyConstraint] = []
        for table in Base.metadata.sorted_tables:
            stmt = CreateTable(table).compile(dialect=dialect)
            op.execute(sa.text(str(stmt)))
            for idx in table.indexes:
                idx_stmt = CreateIndex(idx).compile(dialect=dialect)
                op.execute(sa.text(str(idx_stmt)))
            for constraint in table.constraints:
                if isinstance(constraint, sa.ForeignKeyConstraint) and constraint.use_alter:
                    alter_fks.append(constraint)
        for fk in alter_fks:
            op.execute(sa.text(str(AddConstraint(fk).compile(dialect=dialect))))
        op.execute(sa.text(AUDIT_TRIGGER_FN))
        op.execute(sa.text(AUDIT_TRIGGER_CREATE))
        return

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        op.execute(sa.text(AUDIT_TRIGGER_FN))
        op.execute(sa.text(AUDIT_TRIGGER_CREATE))


def downgrade() -> None:
    if context.is_offline_mode():
        dialect = postgresql.dialect()
        op.execute(sa.text(AUDIT_TRIGGER_DROP))
        for table in reversed(Base.metadata.sorted_tables):
            op.execute(sa.text(str(DropTable(table, if_exists=True).compile(dialect=dialect))))
        for enum_type in _collect_enums():
            op.execute(sa.text(f'DROP TYPE IF EXISTS "{enum_type.name}"'))
        return

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text(AUDIT_TRIGGER_DROP))
    Base.metadata.drop_all(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for enum_type in _collect_enums():
            op.execute(sa.text(f'DROP TYPE IF EXISTS "{enum_type.name}"'))
