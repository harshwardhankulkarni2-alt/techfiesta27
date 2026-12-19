from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base, get_db
from app.main import app


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _conn_record):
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
    def _override() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _tok(link: str) -> str:
    return link.rstrip("/").split("/")[-1]


def test_steps_1_to_8_end_to_end(client: TestClient) -> None:
    # Step 1: Bootstrap institution & Super Admin
    boot = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "Pune Institute of Computer Technology",
            "short_name": "PICT",
            "city": "Pune",
            "state": "Maharashtra",
            "affiliating_university": "Savitribai Phule Pune University",
            "established_year": 1998,
            "academic_year_label": "2025-26",
            "academic_year_start": "2025-07-01",
            "academic_year_end": "2026-06-30",
            "admin_full_name": "Dr. Meera Kulkarni",
            "admin_email": "admin@pict.edu",
            "admin_password": "Password@2027",
        },
    )
    assert boot.status_code == 201
    sa = boot.json()["access_token"]

    # Edit institution & add/set current academic year
    upd = client.patch(
        "/api/v1/admin/institution",
        headers=_hdr(sa),
        json={"city": "Pune, Maharashtra"},
    )
    assert upd.status_code == 200
    yr = client.post(
        "/api/v1/admin/academic-years",
        headers=_hdr(sa),
        json={"label": "2026-27", "start_date": "2026-07-01", "end_date": "2027-06-30"},
    )
    assert yr.status_code == 201
    yr_id = yr.json()["id"]
    assert (
        client.post(f"/api/v1/admin/academic-years/{yr_id}/set-current", headers=_hdr(sa)).json()[
            "is_current"
        ]
        is True
    )

    # Step 2: Create departments
    it_dept = client.post(
        "/api/v1/admin/departments",
        headers=_hdr(sa),
        json={"name": "Information Technology", "code": "IT"},
    ).json()
    ce_dept = client.post(
        "/api/v1/admin/departments",
        headers=_hdr(sa),
        json={"name": "Computer Engineering", "code": "CE"},
    ).json()

    # Step 3: Invite HoDs
    it_inv = client.post(
        f"/api/v1/admin/departments/{it_dept['id']}/invite-hod",
        headers=_hdr(sa),
        json={"email": "hod.it@pict.edu", "full_name": "Dr. Rajendra Patwardhan"},
    ).json()
    ce_inv = client.post(
        f"/api/v1/admin/departments/{ce_dept['id']}/invite-hod",
        headers=_hdr(sa),
        json={"email": "hod.ce@pict.edu", "full_name": "Dr. Sunanda Deshpande"},
    ).json()

    dash = client.get("/api/v1/admin/dashboard", headers=_hdr(sa)).json()
    assert dash["kpis"]["departments"] == 2
    assert dash["kpis"]["hods_active"] == 0
    assert len(dash["action_items"]) == 2

    # Step 4: Accept HoD invites & set up IT department
    hod_it = client.post(
        f"/api/v1/invites/{_tok(it_inv['invite_link'])}/accept",
        json={"full_name": "Dr. Rajendra Patwardhan", "password": "Password@2027"},
    ).json()["access_token"]
    hod_ce = client.post(
        f"/api/v1/invites/{_tok(ce_inv['invite_link'])}/accept",
        json={"full_name": "Dr. Sunanda Deshpande", "password": "Password@2027"},
    ).json()["access_token"]

    prog = client.post(
        "/api/v1/hod/programmes",
        headers=_hdr(hod_it),
        json={
            "name": "B.E. Information Technology",
            "level": "UG",
            "duration_years": 4,
            "intake": 120,
        },
    )
    assert prog.status_code == 201
    prog_id = prog.json()["id"]
    assert prog.json()["po_count"] == 12

    # 12 NBA POs pre-seeded
    pos = client.get(f"/api/v1/hod/programmes/{prog_id}/pos", headers=_hdr(hod_it)).json()
    assert len(pos) == 12
    assert pos[0]["code"] == "PO1"

    # Cross-department isolation: CE HoD cannot see IT programme
    assert (
        client.get(f"/api/v1/hod/programmes/{prog_id}/pos", headers=_hdr(hod_ce)).status_code == 404
    )

    # Create PSO
    pso = client.post(
        f"/api/v1/hod/programmes/{prog_id}/psos",
        headers=_hdr(hod_it),
        json={
            "code": "PSO1",
            "title": "Software Systems",
            "description": "Design and develop software systems using modern tools.",
        },
    )
    assert pso.status_code == 201

    # Attainment settings validation & update
    bad_settings = client.put(
        "/api/v1/hod/attainment-settings",
        headers=_hdr(hod_it),
        json={
            "target_marks_pct": 60,
            "level3_min_pct": 70,
            "level2_min_pct": 60,
            "level1_min_pct": 50,
            "direct_weight": 0.7,
            "indirect_weight": 0.2,
            "co_target_level": 2.0,
            "po_target_level": 2.0,
            "default_internal_weight": 0.3,
            "default_end_sem_weight": 0.7,
            "rollup_weighting": "credits",
        },
    )
    assert bad_settings.status_code == 422

    ok_settings = client.put(
        "/api/v1/hod/attainment-settings",
        headers=_hdr(hod_it),
        json={
            "target_marks_pct": 60,
            "level3_min_pct": 75,
            "level2_min_pct": 60,
            "level1_min_pct": 50,
            "direct_weight": 0.8,
            "indirect_weight": 0.2,
            "co_target_level": 2.0,
            "po_target_level": 2.0,
            "default_internal_weight": 0.3,
            "default_end_sem_weight": 0.7,
            "rollup_weighting": "credits",
        },
    )
    assert ok_settings.status_code == 200

    # Step 5 & 6: Invite teacher & accept
    t_inv = client.post(
        "/api/v1/hod/teachers/invite",
        headers=_hdr(hod_it),
        json={"email": "anita.joshi@pict.edu", "full_name": "Prof. Anita Joshi"},
    ).json()
    t_accept = client.post(
        f"/api/v1/invites/{_tok(t_inv['invite_link'])}/accept",
        json={"full_name": "Prof. Anita Joshi", "password": "Password@2027"},
    ).json()
    teacher_token = t_accept["access_token"]
    teacher_id = t_accept["user"]["id"]

    # Step 7: Create subject with draft COs
    subj = client.post(
        "/api/v1/hod/subjects",
        headers=_hdr(hod_it),
        json={
            "programme_id": prog_id,
            "code": "IT301",
            "name": "Database Management Systems",
            "semester": 5,
            "year_of_study": 3,
            "credits": 4,
            "theory_practical": "both",
            "draft_cos": [
                {
                    "code": "CO1",
                    "statement": (
                        "Design ER diagrams and relational schemas for given requirements."
                    ),
                    "bloom_level": 6,
                    "bloom_verb": "design",
                }
            ],
        },
    )
    assert subj.status_code == 201
    subj_id = subj.json()["id"]
    assert subj.json()["co_count"] == 1

    # Step 8: Assign subject to teacher
    assign = client.post(
        f"/api/v1/hod/subjects/{subj_id}/assign",
        headers=_hdr(hod_it),
        json={"teacher_user_id": teacher_id, "academic_year_id": yr_id, "division": "A"},
    )
    assert assign.status_code == 201
    assign_id = assign.json()["id"]

    # Teacher cannot be deactivated while assigned
    assert (
        client.patch(
            f"/api/v1/hod/teachers/{teacher_id}/deactivate", headers=_hdr(hod_it)
        ).status_code
        == 409
    )

    # Teacher now sees IT301 in /teacher/subjects
    t_subjects = client.get("/api/v1/teacher/subjects", headers=_hdr(teacher_token)).json()
    assert len(t_subjects) == 1
    assert t_subjects[0]["code"] == "IT301"

    # Unassign & deactivate works cleanly
    assert (
        client.delete(f"/api/v1/hod/assignments/{assign_id}", headers=_hdr(hod_it)).status_code
        == 204
    )
    assert (
        client.patch(
            f"/api/v1/hod/teachers/{teacher_id}/deactivate", headers=_hdr(hod_it)
        ).status_code
        == 200
    )

    # Audit logs exist for admin and HoD
    assert len(client.get("/api/v1/admin/audit-logs", headers=_hdr(sa)).json()) >= 5
    assert len(client.get("/api/v1/hod/audit-logs", headers=_hdr(hod_it)).json()) >= 5
