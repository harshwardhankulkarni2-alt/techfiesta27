"""Verify idempotent seed script, DBMS IT301 story (CO4 critical), and AI ground-truth eval."""

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base
from app.models.curriculum import Subject
from app.models.org import AcademicYear
from app.seed.eval_ai import evaluate
from app.seed.seed import seed_database
from app.services.attainment.engine import compute
from app.services.attainment.loader import load_engine_inputs, load_settings_for_department


def test_seed_is_idempotent_and_dbms_story_holds() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    db = SessionLocal()
    try:
        first = seed_database(db)
        assert first["status"] == "seeded"

        second = seed_database(db)
        assert second["status"] == "skipped"

        # Confirm IT301 DBMS attainment produces weak CO4 (hero weak CO)
        ay_curr = db.execute(
            select(AcademicYear).where(AcademicYear.label == "2026-27")
        ).scalar_one()
        dbms = db.execute(select(Subject).where(Subject.code == "IT301")).scalar_one()
        settings = load_settings_for_department(db, dbms.department_id)
        inputs, _ = load_engine_inputs(db, subject=dbms, academic_year_id=ay_curr.id)
        result = compute(inputs, settings)

        by_co = {c.co_code: c for c in result.co_results}
        assert by_co["CO1"].final_level is not None and by_co["CO1"].final_level >= 2.0
        assert by_co["CO4"].is_weak is True
        assert by_co["CO4"].severity == "critical"

        # Ground-truth evaluation script runs cleanly
        ev = evaluate()
        assert ev["total"] == 6
        assert ev["accuracy"] >= 0.8
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
