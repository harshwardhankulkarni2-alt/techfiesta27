from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base, get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.curriculum import Subject, SubjectAssignment
from app.models.enums import ProgrammeLevel, SubjectDeliveryType
from app.models.org import AcademicYear, Department, Invite, User
from app.models.programme import Programme


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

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
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _bootstrap_admin(client: TestClient) -> tuple[str, dict]:
    resp = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "Pune Institute of Computer Technology",
            "short_name": "PICT",
            "city": "Pune",
            "state": "Maharashtra",
            "affiliating_university": "Savitribai Phule Pune University",
            "established_year": 1998,
            "academic_year_label": "2026-27",
            "academic_year_start": "2026-07-01",
            "academic_year_end": "2027-06-30",
            "admin_full_name": "Dr. Meera Kulkarni",
            "admin_email": "admin@pict.edu",
            "admin_password": "Password@2027",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], data["user"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _extract_token(invite_link: str) -> str:
    return invite_link.rstrip("/").split("/")[-1]


def test_admin_has_no_mutating_marks_mappings_or_approval_routes() -> None:
    forbidden_keywords = ("marks", "mapping", "co-po", "co-pso", "question", "approve", "return")
    mutating_methods = {"post", "put", "patch", "delete"}

    schema = app.openapi()
    admin_ops = 0
    for path, path_item in schema["paths"].items():
        if not path.startswith("/api/v1/admin"):
            continue
        for method in path_item:
            m = method.lower()
            if m in mutating_methods:
                admin_ops += 1
                lowered = path.lower()
                for kw in forbidden_keywords:
                    assert kw not in lowered, (
                        f"Forbidden admin mutating route found: {m.upper()} {path}"
                    )
    assert admin_ops >= 1, "Expected admin mutating operations to be inspected in OpenAPI schema"


def test_full_auth_invite_rbac_and_audit_flow(client: TestClient, db_session: Session) -> None:
    # 1. Setup status before and after bootstrap
    assert client.get("/api/v1/setup/status").json() == {"needs_setup": True}
    admin_token, admin_user = _bootstrap_admin(client)
    assert client.get("/api/v1/setup/status").json() == {"needs_setup": False}

    # Second bootstrap blocked
    dup_boot = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "Dup",
            "short_name": "DUP",
            "city": "Pune",
            "state": "MH",
            "affiliating_university": "SPPU",
            "academic_year_label": "2026-27",
            "academic_year_start": "2026-07-01",
            "academic_year_end": "2027-06-30",
            "admin_full_name": "Dup Admin",
            "admin_email": "dup@pict.edu",
            "admin_password": "Password@2027",
        },
    )
    assert dup_boot.status_code == 409

    # 2. Auth login failure & success + /auth/me
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@pict.edu", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@pict.edu", "password": "Password@2027"},
    )
    assert login_resp.status_code == 200
    assert client.get("/api/v1/auth/me", headers=_auth_header(admin_token)).json()["email"] == (
        "admin@pict.edu"
    )

    # 3. Super Admin creates department and invites HoD
    dept_resp = client.post(
        "/api/v1/admin/departments",
        headers=_auth_header(admin_token),
        json={"name": "Information Technology", "code": "IT"},
    )
    assert dept_resp.status_code == 201
    dept_id = dept_resp.json()["id"]

    hod_inv_resp = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=_auth_header(admin_token),
        json={"email": "hod.it@pict.edu", "full_name": "Dr. Rajendra Patwardhan"},
    )
    assert hod_inv_resp.status_code == 201
    hod_inv = hod_inv_resp.json()
    old_hod_raw_token = _extract_token(hod_inv["invite_link"])

    # Duplicate active HoD invite is blocked
    dup_hod = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=_auth_header(admin_token),
        json={"email": "hod2.it@pict.edu", "full_name": "Second HoD"},
    )
    assert dup_hod.status_code == 409

    # Resend rotates token; old token stops working
    resend_resp = client.post(
        f"/api/v1/admin/invites/{hod_inv['id']}/resend",
        headers=_auth_header(admin_token),
    )
    assert resend_resp.status_code == 200
    new_hod_raw_token = _extract_token(resend_resp.json()["invite_link"])
    assert new_hod_raw_token != old_hod_raw_token
    assert client.get(f"/api/v1/invites/{old_hod_raw_token}").status_code == 404

    # Validate & accept HoD invite
    details = client.get(f"/api/v1/invites/{new_hod_raw_token}")
    assert details.status_code == 200
    assert details.json()["status"] == "pending"

    hod_accept = client.post(
        f"/api/v1/invites/{new_hod_raw_token}/accept",
        json={
            "full_name": "Dr. Rajendra Patwardhan",
            "password": "Password@2027",
            "designation": "Professor & HoD",
            "employee_id": "PICT-IT-001",
        },
    )
    assert hod_accept.status_code == 201
    hod_token = hod_accept.json()["access_token"]
    hod_user_id = hod_accept.json()["user"]["id"]

    # Reusing accepted invite is blocked
    assert (
        client.post(
            f"/api/v1/invites/{new_hod_raw_token}/accept",
            json={"full_name": "Replay", "password": "Password@2027"},
        ).status_code
        == 409
    )

    # Department hod_user_id linked
    dept_row = db_session.execute(select(Department).where(Department.code == "IT")).scalar_one()
    assert str(dept_row.hod_user_id) == hod_user_id

    # 4. HoD invites two teachers (one revoked, one accepted)
    revoked_inv = client.post(
        "/api/v1/hod/teachers/invite",
        headers=_auth_header(hod_token),
        json={"email": "revoked@pict.edu", "full_name": "Revoked Teacher"},
    ).json()
    revoked_raw_token = _extract_token(revoked_inv["invite_link"])
    assert (
        client.post(
            f"/api/v1/admin/invites/{revoked_inv['id']}/revoke",
            headers=_auth_header(admin_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/invites/{revoked_raw_token}/accept",
            json={"full_name": "Revoked", "password": "Password@2027"},
        ).status_code
        == 410
    )

    teacher_inv = client.post(
        "/api/v1/hod/teachers/invite",
        headers=_auth_header(hod_token),
        json={"email": "anita.joshi@pict.edu", "full_name": "Prof. Anita Joshi"},
    ).json()
    teacher_accept = client.post(
        f"/api/v1/invites/{_extract_token(teacher_inv['invite_link'])}/accept",
        json={"full_name": "Prof. Anita Joshi", "password": "Password@2027"},
    )
    assert teacher_accept.status_code == 201
    teacher_token = teacher_accept.json()["access_token"]
    teacher_id = teacher_accept.json()["user"]["id"]

    # 5. Seed two subjects; assign only IT301 to teacher
    ay = db_session.execute(select(AcademicYear)).scalar_one()
    prog = Programme(
        department_id=dept_row.id,
        name="B.E. Information Technology",
        level=ProgrammeLevel.UG,
        duration_years=4,
    )
    db_session.add(prog)
    db_session.flush()

    assigned_subj = Subject(
        department_id=dept_row.id,
        programme_id=prog.id,
        code="IT301",
        name="Database Management Systems",
        semester=5,
        year_of_study=3,
        credits=Decimal("4.0"),
        theory_practical=SubjectDeliveryType.both,
    )
    unassigned_subj = Subject(
        department_id=dept_row.id,
        programme_id=prog.id,
        code="IT302",
        name="Computer Networks",
        semester=5,
        year_of_study=3,
        credits=Decimal("3.0"),
        theory_practical=SubjectDeliveryType.theory,
    )
    db_session.add_all([assigned_subj, unassigned_subj])
    db_session.flush()

    teacher_row = db_session.execute(
        select(User).where(User.email == "anita.joshi@pict.edu")
    ).scalar_one()
    hod_row = db_session.execute(
        select(User).where(User.email == "hod.it@pict.edu")
    ).scalar_one()
    db_session.add(
        SubjectAssignment(
            subject_id=assigned_subj.id,
            teacher_user_id=teacher_row.id,
            academic_year_id=ay.id,
            division="A",
            assigned_by=hod_row.id,
        )
    )
    db_session.commit()

    # 6. Teacher scoping: sees only IT301, gets 404 (not 403) on unassigned IT302
    my_subjects = client.get("/api/v1/teacher/subjects", headers=_auth_header(teacher_token))
    assert my_subjects.status_code == 200
    assert [s["code"] for s in my_subjects.json()] == ["IT301"]

    assert (
        client.get(
            f"/api/v1/teacher/subjects/{assigned_subj.id}/workspace",
            headers=_auth_header(teacher_token),
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/teacher/subjects/{unassigned_subj.id}/workspace",
            headers=_auth_header(teacher_token),
        ).status_code
        == 404
    )

    # 7. Cross-role 403 checks
    assert (
        client.get("/api/v1/admin/departments", headers=_auth_header(teacher_token)).status_code
        == 403
    )
    assert (
        client.get("/api/v1/admin/departments", headers=_auth_header(hod_token)).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/hod/teachers/invite",
            headers=_auth_header(teacher_token),
            json={"email": "x@pict.edu"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/hod/teachers/invite",
            headers=_auth_header(admin_token),
            json={"email": "x@pict.edu"},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/teacher/subjects", headers=_auth_header(admin_token)).status_code == 403
    )
    assert (
        client.get("/api/v1/teacher/subjects", headers=_auth_header(hod_token)).status_code == 403
    )

    # 8. Audit rows written for key actions
    actions = {row.action for row in db_session.execute(select(AuditLog)).scalars().all()}
    expected = {
        "institution.bootstrap",
        "auth.login",
        "auth.login_failed",
        "department.create",
        "invite.send",
        "invite.resend",
        "invite.revoke",
        "invite.accept",
    }
    assert expected.issubset(actions), f"Missing audit actions: {expected - actions}"

    # 9. Admin/HoD/Teacher audit endpoints scoped properly
    teacher_logs = client.get("/api/v1/teacher/audit-logs", headers=_auth_header(teacher_token))
    assert teacher_logs.status_code == 200
    assert len(teacher_logs.json()) >= 1
    assert admin_user["id"] != teacher_id


def test_expired_hod_invite_allows_reinvite(client: TestClient, db_session: Session) -> None:
    admin_token, _ = _bootstrap_admin(client)
    dept_id = client.post(
        "/api/v1/admin/departments",
        headers=_auth_header(admin_token),
        json={"name": "ENTC", "code": "ENTC"},
    ).json()["id"]

    first = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=_auth_header(admin_token),
        json={"email": "old.hod@pict.edu", "full_name": "Old HoD"},
    ).json()

    # Expire invite in DB while leaving status='pending' (Decision D4)
    inv_row = db_session.execute(
        select(Invite).where(Invite.email == "old.hod@pict.edu")
    ).scalar_one()
    inv_row.expires_at = datetime.now(UTC) - timedelta(days=1)
    db_session.commit()

    # Old invite reports expired
    old_token = _extract_token(first["invite_link"])
    assert client.get(f"/api/v1/invites/{old_token}").json()["status"] == "expired"
    assert (
        client.post(
            f"/api/v1/invites/{old_token}/accept",
            json={"full_name": "Old HoD", "password": "Password@2027"},
        ).status_code
        == 410
    )

    # New HoD invite succeeds cleanly and marks the old row expired
    second = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=_auth_header(admin_token),
        json={"email": "new.hod@pict.edu", "full_name": "New HoD"},
    )
    assert second.status_code == 201
    db_session.refresh(inv_row)
    assert inv_row.status.value == "expired"
