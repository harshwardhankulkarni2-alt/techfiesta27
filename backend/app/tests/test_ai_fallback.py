"""Tests for AI fallback chain, schema/code guardrails, and Faculty Review gate (docs/06)."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import settings
from app.core.db import Base, get_db
from app.main import app
from app.models.curriculum import CoPoMapping, CourseOutcome
from app.models.enums import AISource
from app.models.uploads import ValidationError
from app.services.ai.cache import compute_cache_key, save_cached_response
from app.services.ai.client import invoke_ai_task
from app.services.ai.schemas import (
    PROMPT_VERSION,
    CoPoMapOutput,
    CoQualityOutput,
    QuestionCoMapOutput,
    validate_and_filter_co_po_map,
    validate_and_filter_co_quality,
    validate_and_filter_question_map,
)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    monkeypatch.setattr(settings, "ai_cache_dir", str(tmp_path / "ai_cache"))
    monkeypatch.setattr(settings, "ai_mode", "mock")
    monkeypatch.setattr(settings, "ai_auto_fallback", True)
    monkeypatch.setattr(settings, "gemini_api_key", "")

    def _override() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_unknown_codes_rejected_by_guardrails() -> None:
    co_q = CoQualityOutput.model_validate(
        {
            "items": [
                {
                    "co_code": "CO1",
                    "quality_score": 88,
                    "bloom_level": 6,
                    "bloom_verb": "design",
                    "issues": [],
                    "rewrite": "Design ER diagrams.",
                    "confidence": 0.9,
                    "rationale": "ok",
                },
                {
                    "co_code": "CO99",
                    "quality_score": 50,
                    "bloom_level": 2,
                    "bloom_verb": "know",
                    "issues": [],
                    "rewrite": "Fake",
                    "confidence": 0.5,
                    "rationale": "hallucinated",
                },
            ]
        }
    )
    valid, rejected = validate_and_filter_co_quality(co_q, valid_co_codes={"CO1"})
    assert [v.co_code for v in valid] == ["CO1"]
    assert len(rejected) == 1

    co_po = CoPoMapOutput.model_validate(
        {
            "items": [
                {
                    "co_code": "CO1",
                    "mappings": [
                        {"target": "PO3", "strength": 3, "confidence": 0.85, "rationale": "ok"},
                        {"target": "PO99", "strength": 2, "confidence": 0.5, "rationale": "bad"},
                    ],
                }
            ]
        }
    )
    v_grp, r_po = validate_and_filter_co_po_map(
        co_po, valid_co_codes={"CO1"}, valid_target_codes={"PO1", "PO3"}
    )
    assert [m.target for m in v_grp[0].mappings] == ["PO3"]
    assert len(r_po) == 1

    qm = QuestionCoMapOutput.model_validate(
        {
            "items": [
                {
                    "q_no": "Q1",
                    "co_codes": [
                        {"co_code": "CO1", "weight": 0.6},
                        {"co_code": "CO2", "weight": 0.6},
                        {"co_code": "CO99", "weight": 0.5},
                    ],
                    "bloom_level": 3,
                    "confidence": 0.8,
                    "rationale": "ok",
                }
            ]
        }
    )
    v_q, r_q = validate_and_filter_question_map(
        qm, valid_q_nos={"Q1"}, valid_co_codes={"CO1", "CO2"}
    )
    assert len(r_q) == 1
    assert sum(c.weight for c in v_q[0].co_codes) == pytest.approx(1.0, abs=0.01)


def test_live_falls_back_to_cache_then_mock(
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ai_cache_dir", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "ai_mode", "live")
    monkeypatch.setattr(settings, "ai_auto_fallback", True)
    monkeypatch.setattr(settings, "gemini_api_key", "deliberately-broken-key")

    payload = {"subject": "DBMS", "cos": [{"code": "CO3", "statement": "Understand normalization"}]}

    # Make Gemini call fail immediately without hitting network
    def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated Gemini outage")

    monkeypatch.setattr("app.services.ai.client._call_gemini_raw", _boom)

    # Cold cache -> falls back to mock
    out, source, fallback_used, _, err = invoke_ai_task(
        db_session, task="co_quality", input_payload=payload
    )
    assert source == AISource.mock
    assert fallback_used is True
    assert err is not None
    assert "BCNF" in out.items[0].rewrite

    # Warm cache -> falls back to cache
    key = compute_cache_key("co_quality", PROMPT_VERSION, payload)
    save_cached_response(db_session, cache_key=key, task="co_quality", response=out.model_dump())
    out2, source2, fb2, _, _ = invoke_ai_task(db_session, task="co_quality", input_payload=payload)
    assert source2 == AISource.cache
    assert fb2 is True
    assert out2.items[0].co_code == "CO3"


def test_full_ai_staging_review_gate_and_agreement_rate(
    client: TestClient, db_session: Session
) -> None:
    hdr = lambda tok: {"Authorization": f"Bearer {tok}"}  # noqa: E731
    sa = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "PICT",
            "short_name": "PICT",
            "city": "Pune",
            "state": "MH",
            "affiliating_university": "SPPU",
            "academic_year_label": "2026-27",
            "academic_year_start": "2026-07-01",
            "academic_year_end": "2027-06-30",
            "admin_full_name": "Admin",
            "admin_email": "admin@pict.edu",
            "admin_password": "Password@2027",
        },
    ).json()["access_token"]
    yr_id = client.get("/api/v1/admin/academic-years", headers=hdr(sa)).json()[0]["id"]
    dept_id = client.post(
        "/api/v1/admin/departments", headers=hdr(sa), json={"name": "IT", "code": "IT"}
    ).json()["id"]
    hod_link = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=hdr(sa),
        json={"email": "hod@pict.edu"},
    ).json()["invite_link"]
    hod = client.post(
        f"/api/v1/invites/{hod_link.split('/')[-1]}/accept",
        json={"full_name": "HoD", "password": "Password@2027"},
    ).json()["access_token"]
    prog_id = client.post(
        "/api/v1/hod/programmes",
        headers=hdr(hod),
        json={"name": "B.E. IT", "level": "UG", "duration_years": 4},
    ).json()["id"]
    t_link = client.post(
        "/api/v1/hod/teachers/invite", headers=hdr(hod), json={"email": "t@pict.edu"}
    ).json()["invite_link"]
    t_acc = client.post(
        f"/api/v1/invites/{t_link.split('/')[-1]}/accept",
        json={"full_name": "Prof. Anita", "password": "Password@2027"},
    ).json()
    t = t_acc["access_token"]
    subj_id = client.post(
        "/api/v1/hod/subjects",
        headers=hdr(hod),
        json={
            "programme_id": prog_id,
            "code": "IT301",
            "name": "Database Management Systems",
            "semester": 5,
            "year_of_study": 3,
            "credits": 4,
            "draft_cos": [
                {"code": "CO1", "statement": "Design ER diagrams and schemas.", "bloom_level": 6},
                {"code": "CO3", "statement": "Understand normalization", "bloom_level": 2},
                {
                    "code": "CO4",
                    "statement": "Know transaction management and concurrency control",
                    "bloom_level": 2,
                },
                {
                    "code": "CO5",
                    "statement": "Use NoSQL databases and explain when to choose them",
                    "bloom_level": 3,
                },
            ],
        },
    ).json()["id"]
    client.post(
        f"/api/v1/hod/subjects/{subj_id}/assign",
        headers=hdr(hod),
        json={"teacher_user_id": t_acc["user"]["id"], "academic_year_id": yr_id, "division": "A"},
    )

    # Run AI analysis in mock mode (nothing promoted to verified DB yet)
    an = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/ai/analyze",
        headers=hdr(t),
        json={"tasks": ["co_quality", "co_po_map", "coverage", "teaching"]},
    )
    assert an.status_code == 200
    body = an.json()
    assert body["source"] == "mock"
    assert len(body["suggestions"]) > 0
    assert db_session.execute(select(CoPoMapping)).scalars().all() == []

    # Check vague verb heuristic caught CO3 and CO4 and multi-verb CO5
    co_q_sugs = [s for s in body["suggestions"] if s["kind"] == "co_quality"]
    co3_sug = next(s for s in co_q_sugs if s["payload"]["co_code"] == "CO3")
    co4_sug = next(s for s in co_q_sugs if s["payload"]["co_code"] == "CO4")
    co5_sug = next(s for s in co_q_sugs if s["payload"]["co_code"] == "CO5")
    assert any("vague" in i.lower() for i in co3_sug["payload"]["issues"])
    assert "BCNF" in co3_sug["payload"]["rewrite"]
    assert any("vague" in i.lower() for i in co4_sug["payload"]["issues"])
    assert any("multiple" in i.lower() for i in co5_sug["payload"]["issues"])

    # Approve CO3 -> promotes new version=2 to course_outcomes
    assert (
        client.post(
            f"/api/v1/teacher/ai/suggestions/{co3_sug['id']}/approve", headers=hdr(t)
        ).status_code
        == 200
    )
    co3_current = db_session.execute(
        select(CourseOutcome).where(CourseOutcome.code == "CO3", CourseOutcome.is_current.is_(True))
    ).scalar_one()
    assert co3_current.version == 2
    assert "BCNF" in co3_current.statement

    # Edit-approve CO4 -> saved as edited
    assert (
        client.post(
            f"/api/v1/teacher/ai/suggestions/{co4_sug['id']}/edit-approve",
            headers=hdr(t),
            json={
                "final_payload": {
                    "rewrite": "Analyze transaction schedules for serializability.",
                    "bloom_level": 4,
                    "bloom_verb": "analyze",
                }
            },
        ).status_code
        == 200
    )

    # Reject CO5 -> writes ai_rejected to validation_errors
    assert (
        client.post(
            f"/api/v1/teacher/ai/suggestions/{co5_sug['id']}/reject",
            headers=hdr(t),
            json={"reason": "Faculty prefers keeping combined outcome"},
        ).status_code
        == 200
    )
    ai_rej = (
        db_session.execute(
            select(ValidationError).where(ValidationError.error_code == "ai_rejected")
        )
        .scalars()
        .all()
    )
    assert len(ai_rej) == 1

    # Bulk approve blocks low confidence (< 0.80)
    low_conf = [
        s for s in body["suggestions"] if s["confidence"] < 0.80 and s["review_status"] == "pending"
    ]
    if low_conf:
        assert (
            client.post(
                "/api/v1/teacher/ai/suggestions/bulk-approve",
                headers=hdr(t),
                json={"ids": [low_conf[0]["id"]]},
            ).status_code
            == 400
        )

    # Agreement metrics: 1 approved, 1 edited, 1 rejected => agreement_rate = 1/3 = 0.333
    list_resp = client.get(
        f"/api/v1/teacher/subjects/{subj_id}/ai/suggestions", headers=hdr(t)
    ).json()
    m = list_resp["metrics"]
    assert m["approved"] == 1
    assert m["edited"] == 1
    assert m["rejected"] == 1
    assert m["agreement_rate"] == pytest.approx(0.333, abs=0.002)

    # Status endpoint responds cleanly
    status_resp = client.get(f"/api/v1/teacher/subjects/{subj_id}/ai/status", headers=hdr(t))
    assert status_resp.status_code == 200
    assert status_resp.json()["mode"] == "mock"
