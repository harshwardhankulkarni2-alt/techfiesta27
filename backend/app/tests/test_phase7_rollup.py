"""End-to-end Phase 6 & 7 verification: submit -> return -> approve -> NBA roll-up -> PDF/XLSX."""

from collections.abc import Generator
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base, get_db
from app.main import app


def _xlsx(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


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
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_steps_1_to_12_submit_return_approve_rollup_and_exports(client: TestClient) -> None:
    hdr = lambda tok: {"Authorization": f"Bearer {tok}"}  # noqa: E731
    sa = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "Pune Institute of Computer Technology",
            "short_name": "PICT",
            "city": "Pune",
            "state": "MH",
            "affiliating_university": "SPPU",
            "academic_year_label": "2026-27",
            "academic_year_start": "2026-07-01",
            "academic_year_end": "2027-06-30",
            "admin_full_name": "Dr. Meera Kulkarni",
            "admin_email": "admin@pict.edu",
            "admin_password": "Password@2027",
        },
    ).json()["access_token"]
    yr_id = client.get("/api/v1/admin/academic-years", headers=hdr(sa)).json()[0]["id"]
    it_id = client.post(
        "/api/v1/admin/departments", headers=hdr(sa), json={"name": "IT", "code": "IT"}
    ).json()["id"]
    client.post("/api/v1/admin/departments", headers=hdr(sa), json={"name": "ENTC", "code": "ENTC"})

    hod_link = client.post(
        f"/api/v1/admin/departments/{it_id}/invite-hod",
        headers=hdr(sa),
        json={"email": "hod.it@pict.edu"},
    ).json()["invite_link"]
    hod = client.post(
        f"/api/v1/invites/{hod_link.split('/')[-1]}/accept",
        json={"full_name": "HoD IT", "password": "Password@2027"},
    ).json()["access_token"]
    prog_id = client.post(
        "/api/v1/hod/programmes",
        headers=hdr(hod),
        json={"name": "B.E. IT", "level": "UG", "duration_years": 4},
    ).json()["id"]
    t_link = client.post(
        "/api/v1/hod/teachers/invite", headers=hdr(hod), json={"email": "anita@pict.edu"}
    ).json()["invite_link"]
    t_acc = client.post(
        f"/api/v1/invites/{t_link.split('/')[-1]}/accept",
        json={"full_name": "Prof. Anita Joshi", "password": "Password@2027"},
    ).json()
    t = t_acc["access_token"]
    subj_id = client.post(
        "/api/v1/hod/subjects",
        headers=hdr(hod),
        json={
            "programme_id": prog_id,
            "code": "IT301",
            "name": "DBMS",
            "semester": 5,
            "year_of_study": 3,
            "credits": 4,
            "draft_cos": [{"code": "CO1", "statement": "Design ER diagrams.", "bloom_level": 6}],
        },
    ).json()["id"]
    client.post(
        f"/api/v1/hod/subjects/{subj_id}/assign",
        headers=hdr(hod),
        json={"teacher_user_id": t_acc["user"]["id"], "academic_year_id": yr_id, "division": "A"},
    )

    cos = client.get(f"/api/v1/teacher/subjects/{subj_id}/cos", headers=hdr(t)).json()
    co1_id = cos[0]["id"]
    mapping = client.get(f"/api/v1/teacher/subjects/{subj_id}/mapping", headers=hdr(t)).json()
    po1_id = mapping["pos"][0]["id"]
    client.put(
        f"/api/v1/teacher/subjects/{subj_id}/co-po-matrix",
        headers=hdr(t),
        json={co1_id: {po1_id: 3}},
    )

    # Roster + assessment + marks (1 student fails -> CO1 weak)
    roster = _xlsx(["roll_no", "pseudonym_name"], [["IT5001", "Aarav"], ["IT5002", "Isha"]])
    client.post(
        f"/api/v1/teacher/subjects/{subj_id}/roster",
        headers=hdr(t),
        files={
            "file": (
                "roster.xlsx",
                roster,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    aid = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/assessments",
        headers=hdr(t),
        json={"name": "End-Sem", "type": "end_sem", "max_marks": 20, "weight": 1.0},
    ).json()["id"]
    client.put(
        f"/api/v1/teacher/assessments/{aid}/questions",
        headers=hdr(t),
        json=[
            {
                "q_no": "Q1",
                "text": "Design ER.",
                "max_marks": 20,
                "bloom_level": 6,
                "co_links": [{"course_outcome_id": co1_id, "weight": 1.0}],
            }
        ],
    )
    marks = _xlsx(["roll_no", "is_absent", "Q1"], [["IT5001", "N", 8], ["IT5002", "N", 6]])
    client.post(
        f"/api/v1/teacher/assessments/{aid}/marks",
        headers=hdr(t),
        files={
            "file": (
                "m.xlsx",
                marks,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    client.post(f"/api/v1/teacher/assessments/{aid}/marks/commit", headers=hdr(t))

    # Run attainment -> CO1 weak -> submit blocked until remedial plan added
    run = client.post(f"/api/v1/teacher/subjects/{subj_id}/attainment/run", headers=hdr(t)).json()
    assert len(run["weak_cos"]) == 1
    assert (
        client.post(f"/api/v1/teacher/subjects/{subj_id}/report/submit", headers=hdr(t)).status_code
        == 409
    )

    rem_data = client.get(f"/api/v1/teacher/subjects/{subj_id}/remedial", headers=hdr(t)).json()
    flag_id = rem_data["weak_cos"][0]["flag_id"]
    act_id = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/remedial",
        headers=hdr(t),
        json={
            "weak_co_flag_id": flag_id,
            "course_outcome_id": co1_id,
            "title": "ER Modelling Clinic",
            "description": "Guided schema design session.",
            "type": "remedial_session",
        },
    ).json()["id"]

    # Record outcome improving 0.0 -> 2.4
    out = client.post(
        f"/api/v1/teacher/remedial/{act_id}/outcome",
        headers=hdr(t),
        json={"pre_level": 0.0, "post_level": 2.4, "measured_on": "2026-12-10"},
    )
    assert out.status_code == 201

    # PDF & XLSX downloads work
    pdf_resp = client.get(
        f"/api/v1/teacher/subjects/{subj_id}/report/download?format=pdf", headers=hdr(t)
    )
    assert pdf_resp.status_code == 200 and pdf_resp.content[:4] == b"%PDF"
    xlsx_resp = client.get(
        f"/api/v1/teacher/subjects/{subj_id}/report/download?format=xlsx", headers=hdr(t)
    )
    assert xlsx_resp.status_code == 200 and len(xlsx_resp.content) > 1000

    # Submit report -> Admin rollup STILL shows 0 approved!
    sub = client.post(f"/api/v1/teacher/subjects/{subj_id}/report/submit", headers=hdr(t))
    assert sub.status_code == 200
    rep_id = sub.json()["report_id"]

    pre_rollup = client.get("/api/v1/admin/nba-rollup", headers=hdr(sa)).json()
    assert pre_rollup["approved_total"] == 0
    assert pre_rollup["institution_mean_po"] is None

    # HoD returns with remarks -> teacher can resubmit (version 2)
    ret = client.post(
        f"/api/v1/hod/reports/{rep_id}/return",
        headers=hdr(hod),
        json={"remarks": "Please double-check remedial date."},
    )
    assert ret.status_code == 200
    resub = client.post(f"/api/v1/teacher/subjects/{subj_id}/report/submit", headers=hdr(t))
    assert resub.status_code == 200 and resub.json()["version"] == 2

    # HoD approves -> programme PO snapshot AND Super Admin rollup update!
    app_resp = client.post(
        f"/api/v1/hod/reports/{rep_id}/approve",
        headers=hdr(hod),
        json={"remarks": "Verified and approved."},
    )
    assert app_resp.status_code == 200

    hod_pos = client.get("/api/v1/hod/attainment/pos", headers=hdr(hod)).json()
    assert hod_pos["approved_subjects_count"] == 1
    assert len(hod_pos["items"]) == 1

    post_rollup = client.get("/api/v1/admin/nba-rollup", headers=hdr(sa)).json()
    assert post_rollup["approved_total"] == 1
    entc_row = next(d for d in post_rollup["departments"] if d["department_code"] == "ENTC")
    assert entc_row["has_approved_reports"] is False
    assert entc_row["mean_po"] is None

    # Admin roll-up PDF & Excel export
    exp_pdf = client.post("/api/v1/admin/nba-rollup/export?format=pdf", headers=hdr(sa))
    assert exp_pdf.status_code == 200 and exp_pdf.content[:4] == b"%PDF"
    exp_xlsx = client.post("/api/v1/admin/nba-rollup/export?format=xlsx", headers=hdr(sa))
    assert exp_xlsx.status_code == 200 and len(exp_xlsx.content) > 1000
