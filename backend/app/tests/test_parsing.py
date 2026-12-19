from collections.abc import Generator
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pptx import Presentation
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import settings
from app.core.db import Base, get_db
from app.main import app
from app.models.assessments import StudentMark, SurveyResponse
from app.models.uploads import TeachingMaterial
from app.services.parsing.pdf import parse_questions_from_text


def _xlsx_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pptx_bytes() -> bytes:
    prs = Presentation()
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    slide.shapes.title.text = "Unit 3: Normalization"
    slide.placeholders[1].text = "Functional dependencies and BCNF decomposition."
    slide.notes_slide.notes_text_frame.text = "Focus on Bloom L2 examples."
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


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
def client(
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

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


def _setup_teacher_and_subject(client: TestClient) -> tuple[str, str, str, str]:
    sa = client.post(
        "/api/v1/setup/bootstrap",
        json={
            "institution_name": "PICT",
            "short_name": "PICT",
            "city": "Pune",
            "state": "Maharashtra",
            "affiliating_university": "SPPU",
            "academic_year_label": "2026-27",
            "academic_year_start": "2026-07-01",
            "academic_year_end": "2027-06-30",
            "admin_full_name": "Admin",
            "admin_email": "admin@pict.edu",
            "admin_password": "Password@2027",
        },
    ).json()["access_token"]
    yr_id = client.get("/api/v1/admin/academic-years", headers=_hdr(sa)).json()[0]["id"]
    dept_id = client.post(
        "/api/v1/admin/departments",
        headers=_hdr(sa),
        json={"name": "IT", "code": "IT"},
    ).json()["id"]
    hod_inv = client.post(
        f"/api/v1/admin/departments/{dept_id}/invite-hod",
        headers=_hdr(sa),
        json={"email": "hod@pict.edu", "full_name": "HoD"},
    ).json()
    hod = client.post(
        f"/api/v1/invites/{_tok(hod_inv['invite_link'])}/accept",
        json={"full_name": "HoD", "password": "Password@2027"},
    ).json()["access_token"]
    prog_id = client.post(
        "/api/v1/hod/programmes",
        headers=_hdr(hod),
        json={"name": "B.E. IT", "level": "UG", "duration_years": 4},
    ).json()["id"]
    t_inv = client.post(
        "/api/v1/hod/teachers/invite",
        headers=_hdr(hod),
        json={"email": "t1@pict.edu", "full_name": "Prof. Anita"},
    ).json()
    t1 = client.post(
        f"/api/v1/invites/{_tok(t_inv['invite_link'])}/accept",
        json={"full_name": "Prof. Anita", "password": "Password@2027"},
    ).json()
    t2_inv = client.post(
        "/api/v1/hod/teachers/invite",
        headers=_hdr(hod),
        json={"email": "t2@pict.edu", "full_name": "Prof. Other"},
    ).json()
    t2_token = client.post(
        f"/api/v1/invites/{_tok(t2_inv['invite_link'])}/accept",
        json={"full_name": "Prof. Other", "password": "Password@2027"},
    ).json()["access_token"]
    subj_id = client.post(
        "/api/v1/hod/subjects",
        headers=_hdr(hod),
        json={
            "programme_id": prog_id,
            "code": "IT301",
            "name": "DBMS",
            "semester": 5,
            "year_of_study": 3,
            "credits": 4,
        },
    ).json()["id"]
    client.post(
        f"/api/v1/hod/subjects/{subj_id}/assign",
        headers=_hdr(hod),
        json={"teacher_user_id": t1["user"]["id"], "academic_year_id": yr_id, "division": "A"},
    )
    return t1["access_token"], t2_token, subj_id, yr_id


def test_templates_download_and_question_regex() -> None:
    sample_paper = """
    Q1(a) Design an ER diagram for a library system. [10]
    Q1(b) Write SQL queries using JOIN and GROUP BY. (5 marks)
    Q.2 Explain normalization up to BCNF with example. [10]
    """
    qs = parse_questions_from_text(sample_paper)
    assert len(qs) == 3
    assert qs[0]["q_no"] == "Q1(A)"
    assert qs[0]["max_marks"] == 10.0
    assert qs[1]["max_marks"] == 5.0
    assert qs[2]["q_no"] == "Q2"


def test_all_excel_templates_download(client: TestClient) -> None:
    for kind in ("marks", "roster", "survey", "cos", "questions", "attendance"):
        resp = client.get(f"/api/v1/templates/{kind}.xlsx")
        assert resp.status_code == 200, kind
        assert len(resp.content) > 1000
    assert client.get("/api/v1/templates/unknown.xlsx").status_code == 404


def test_marks_validation_errors_block_commit_and_clean_commits(
    client: TestClient, db_session: Session
) -> None:
    t1, t2, subj_id, _ = _setup_teacher_and_subject(client)

    # Unassigned teacher gets 404
    assert (
        client.get(f"/api/v1/teacher/subjects/{subj_id}/cos", headers=_hdr(t2)).status_code == 404
    )

    # Import COs via CSV upload
    co_csv = (
        b"code,statement,bloom_level,bloom_verb\n"
        b"CO1,Design ER diagrams and schemas.,6,design\n"
        b"CO2,Write SQL queries with joins.,3,write\n"
    )
    up_cos = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/uploads",
        headers=_hdr(t1),
        data={"kind": "syllabus"},
        files={"file": ("cos.csv", co_csv, "text/csv")},
    )
    assert up_cos.status_code == 201
    assert up_cos.json()["parsed_summary"]["imported_cos"] == 2
    cos = client.get(f"/api/v1/teacher/subjects/{subj_id}/cos", headers=_hdr(t1)).json()

    # Upload Roster via xlsx
    roster = _xlsx_bytes(
        ["roll_no", "pseudonym_name", "division"],
        [["IT5001", "Aarav K", "A"], ["IT5002", "Isha D", "A"], ["IT5003", "Rohan P", "A"]],
    )
    up_roster = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/roster",
        headers=_hdr(t1),
        files={
            "file": (
                "roster.xlsx",
                roster,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_roster.status_code == 201
    assert up_roster.json()["parsed_summary"]["enrolled_rows"] == 3

    # Duplicate upload warns
    dup_roster = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/roster",
        headers=_hdr(t1),
        files={
            "file": (
                "roster.xlsx",
                roster,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert dup_roster.json()["duplicate_warning"] is True

    # Create assessment & questions
    assess = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/assessments",
        headers=_hdr(t1),
        json={"name": "End-Sem Exam", "type": "end_sem", "max_marks": 20, "weight": 1.0},
    ).json()
    aid = assess["id"]
    qs = client.put(
        f"/api/v1/teacher/assessments/{aid}/questions",
        headers=_hdr(t1),
        json=[
            {
                "q_no": "Q1",
                "text": "Design ER diagram.",
                "max_marks": 10,
                "bloom_level": 6,
                "co_links": [{"course_outcome_id": cos[0]["id"], "weight": 1}],
            },
            {
                "q_no": "Q2",
                "text": "Write SQL joins.",
                "max_marks": 10,
                "bloom_level": 3,
                "co_links": [{"course_outcome_id": cos[1]["id"], "weight": 1}],
            },
        ],
    )
    assert qs.status_code == 200

    # Error-laden marks file: 1) above max (12 > 10), 2) duplicate roll IT5001
    bad_marks = _xlsx_bytes(
        ["roll_no", "is_absent", "Q1", "Q2"],
        [
            ["IT5001", "N", 12, 8],
            ["IT5001", "N", 7, 6],
            ["IT5002", "N", 8, 9],
        ],
    )
    bad_up = client.post(
        f"/api/v1/teacher/assessments/{aid}/marks",
        headers=_hdr(t1),
        files={
            "file": (
                "bad.xlsx",
                bad_marks,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_up.status_code == 201
    bad_body = bad_up.json()
    assert bad_body["status"] == "failed"
    codes = {e["error_code"] for e in bad_body["validation_errors"]}
    assert "MARKS_EXCEED_MAX" in codes
    assert "DUPLICATE_ROLL_NO" in codes
    assert bad_body["error_count"] == 2
    assert any(e["row_ref"] == "row 2" for e in bad_body["validation_errors"])
    assert any(e["row_ref"] == "row 3" for e in bad_body["validation_errors"])

    # Commit is blocked
    assert (
        client.post(f"/api/v1/teacher/assessments/{aid}/marks/commit", headers=_hdr(t1)).status_code
        == 409
    )

    # Resolve one error via API (still 1 left so still blocked)
    err_id = bad_body["validation_errors"][0]["id"]
    assert (
        client.patch(f"/api/v1/teacher/validation-errors/{err_id}", headers=_hdr(t1)).json()[
            "resolved"
        ]
        is True
    )

    # Upload clean marks file & commit
    clean_marks = _xlsx_bytes(
        ["roll_no", "is_absent", "Q1", "Q2"],
        [
            ["IT5001", "N", 9, 8],
            ["IT5002", "N", 7, 6],
            ["IT5003", "Y", "", ""],
        ],
    )
    clean_up = client.post(
        f"/api/v1/teacher/assessments/{aid}/marks",
        headers=_hdr(t1),
        files={
            "file": (
                "clean.xlsx",
                clean_marks,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert clean_up.json()["status"] == "validated"
    commit = client.post(f"/api/v1/teacher/assessments/{aid}/marks/commit", headers=_hdr(t1))
    assert commit.status_code == 200
    assert commit.json()["committed_cells"] == 6
    assert commit.json()["status"] == "marks_loaded"

    marks_rows = db_session.execute(select(StudentMark)).scalars().all()
    assert len(marks_rows) == 6
    assert sum(1 for m in marks_rows if m.is_absent) == 2

    # Total-only marks file raises LOW_GRANULARITY warning and still commits
    total_marks = _xlsx_bytes(
        ["roll_no", "total"],
        [["IT5001", 17], ["IT5002", 14]],
    )
    tot_up = client.post(
        f"/api/v1/teacher/assessments/{aid}/marks",
        headers=_hdr(t1),
        files={
            "file": (
                "totals.xlsx",
                total_marks,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert tot_up.json()["parsed_summary"]["granularity"] == "total"
    assert any(e["error_code"] == "LOW_GRANULARITY" for e in tot_up.json()["validation_errors"])
    assert (
        client.post(f"/api/v1/teacher/assessments/{aid}/marks/commit", headers=_hdr(t1)).status_code
        == 200
    )

    # Survey upload with anonymous row
    survey = _xlsx_bytes(
        ["roll_no", "CO1", "CO2"],
        [["IT5001", 4, 3], ["", 5, 4]],
    )
    sv_up = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/uploads",
        headers=_hdr(t1),
        data={"kind": "survey"},
        files={
            "file": (
                "survey.xlsx",
                survey,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert sv_up.json()["parsed_summary"]["responses_inserted"] == 4
    assert len(db_session.execute(select(SurveyResponse)).scalars().all()) == 4

    # PPTX upload & delete material
    mat_up = client.post(
        f"/api/v1/teacher/subjects/{subj_id}/uploads",
        headers=_hdr(t1),
        data={"kind": "teaching_material", "title": "Unit 3", "unit_no": "3"},
        files={
            "file": (
                "unit3.pptx",
                _pptx_bytes(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert mat_up.status_code == 201
    assert mat_up.json()["parsed_summary"]["slide_count"] == 1
    mat = db_session.execute(select(TeachingMaterial)).scalar_one()
    assert "BCNF" in mat.extracted_text
    assert client.delete(f"/api/v1/teacher/materials/{mat.id}", headers=_hdr(t1)).status_code == 204
