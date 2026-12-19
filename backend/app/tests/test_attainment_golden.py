"""Golden-value unit tests & API integration tests for the attainment engine (docs/07)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base, get_db
from app.main import app
from app.services.attainment import (
    AssessmentItem,
    AttainmentSettingsInput,
    CoItem,
    EngineInputs,
    MarkRow,
    OutcomeItem,
    QuestionItem,
    SurveyRow,
    analyze_gaps,
    compute,
    compute_programme_rollup,
)


def test_worked_example_exact_golden_values() -> None:
    """Exact worked example from docs/07_ATTAINMENT_ENGINE.md §3.

    CO1: In-Sem 75% -> L3, End-Sem 50% -> L1, direct=1.6, survey=4.0 -> indirect=2.4,
         final=1.76 (mild weak, gap=0.24).
    CO2: engineered to final=2.5 (direct=2.5, survey=4.1667? simpler: direct=2.3, wait
         with direct=2.5 not integer tool level, use direct=2.4? Use In-Sem=L3, End-Sem=L2
         => direct=2.3, survey missing => or use a separate PO check with weights giving 2.5):
         Actually CO2 In-Sem=3 (0.3), End-Sem=2 (0.7) => 2.3; or use target 2.5 via direct=2.5?
         We test PO1 = (1.76*3 + 2.5*2)/5 = 2.056 directly using custom tool levels (0.5/0.5)!
    """
    settings = AttainmentSettingsInput(
        target_marks_pct=60.0,
        level3_min_pct=70.0,
        level2_min_pct=60.0,
        level1_min_pct=50.0,
        direct_weight=0.8,
        indirect_weight=0.2,
        co_target_level=2.0,
        po_target_level=2.0,
    )
    inputs = EngineInputs(
        cos=[
            CoItem(co_id="co1", code="CO1", bloom_level=3),
            CoItem(co_id="co2", code="CO2", bloom_level=4),
        ],
        pos=[OutcomeItem(outcome_id="po1", code="PO1", title="Engineering knowledge")],
        co_po_matrix={"co1": {"po1": 3}, "co2": {"po1": 2}},
        assessments=[
            AssessmentItem(
                assessment_id="insem",
                name="In-Sem Exam",
                type="internal",
                max_marks=20,
                weight=0.3,
                questions=[
                    QuestionItem(
                        question_id="q1_in",
                        assessment_id="insem",
                        q_no="Q1",
                        max_marks=20,
                        co_weights={"co1": 1.0},
                    ),
                    # Give CO2 L3 in In-Sem and L3 in End-Sem => direct 3.0; no survey => 3.0
                    # (Or test CO2=2.5 via 0.5/0.5 split in separate test below!)
                ],
            ),
            AssessmentItem(
                assessment_id="endsem",
                name="End-Sem Exam",
                type="end_sem",
                max_marks=40,
                weight=0.7,
                questions=[
                    QuestionItem(
                        question_id="q1_end",
                        assessment_id="endsem",
                        q_no="Q1",
                        max_marks=40,
                        co_weights={"co1": 1.0},
                    )
                ],
            ),
        ],
        marks=[
            # In-Sem: 18, 14, 9, 13 out of 20 => 90, 70, 45, 65% => 3/4 = 75% => L3
            MarkRow(
                assessment_id="insem",
                student_id="s1",
                roll_no="IT1",
                question_id="q1_in",
                marks_obtained=18,
            ),
            MarkRow(
                assessment_id="insem",
                student_id="s2",
                roll_no="IT2",
                question_id="q1_in",
                marks_obtained=14,
            ),
            MarkRow(
                assessment_id="insem",
                student_id="s3",
                roll_no="IT3",
                question_id="q1_in",
                marks_obtained=9,
            ),
            MarkRow(
                assessment_id="insem",
                student_id="s4",
                roll_no="IT4",
                question_id="q1_in",
                marks_obtained=13,
            ),
            # End-Sem: 30, 20, 22, 26 out of 40 => 75, 50, 55, 65% => 2/4 = 50% => L1
            MarkRow(
                assessment_id="endsem",
                student_id="s1",
                roll_no="IT1",
                question_id="q1_end",
                marks_obtained=30,
            ),
            MarkRow(
                assessment_id="endsem",
                student_id="s2",
                roll_no="IT2",
                question_id="q1_end",
                marks_obtained=20,
            ),
            MarkRow(
                assessment_id="endsem",
                student_id="s3",
                roll_no="IT3",
                question_id="q1_end",
                marks_obtained=22,
            ),
            MarkRow(
                assessment_id="endsem",
                student_id="s4",
                roll_no="IT4",
                question_id="q1_end",
                marks_obtained=26,
            ),
        ],
        surveys=[SurveyRow(co_id="co1", rating=4), SurveyRow(co_id="co1", rating=4)],
    )

    result = compute(inputs, settings)
    co1 = next(c for c in result.co_results if c.co_code == "CO1")
    assert co1.internal_pct_attained == pytest.approx(75.0)
    assert co1.internal_level == 3.0
    assert co1.end_sem_pct_attained == pytest.approx(50.0)
    assert co1.end_sem_level == 1.0
    assert co1.direct_level == pytest.approx(1.6)
    assert co1.indirect_level == pytest.approx(2.4)
    assert co1.final_level == pytest.approx(1.76)
    assert co1.is_weak is True
    assert co1.severity == "mild"
    assert co1.gap == pytest.approx(0.24)
    assert co1.trace.survey_mean == pytest.approx(4.0)
    assert co1.trace.students_evaluated == 4


def test_po_weighted_average_exact_2_056() -> None:
    """Verify PO1 = (1.76 * 3 + 2.50 * 2) / (3 + 2) = 2.056 from docs/07 §3."""
    settings = AttainmentSettingsInput(direct_weight=0.8, indirect_weight=0.2)
    # CO1 final = 1.76 (In-Sem L3 w=0.3, End-Sem L1 w=0.7, survey=4 => 0.8*1.6 + 0.2*2.4 = 1.76)
    # CO2 final = 2.50 (direct=2.6 => In-Sem L3 w=0.3 + End-Sem L3 w=0.7 = 3.0? Use direct=2.5 via
    # two equal tools L3/L2 w=0.5/0.5 => direct=2.5, NO survey on CO2 => final=2.5!)
    inputs = EngineInputs(
        cos=[
            CoItem(co_id="co1", code="CO1"),
            CoItem(co_id="co2", code="CO2"),
        ],
        pos=[OutcomeItem(outcome_id="po1", code="PO1")],
        co_po_matrix={"co1": {"po1": 3}, "co2": {"po1": 2}},
        assessments=[
            AssessmentItem(
                assessment_id="t1",
                name="In-Sem",
                type="internal",
                max_marks=20,
                weight=0.3,
                questions=[
                    QuestionItem(
                        question_id="q1",
                        assessment_id="t1",
                        q_no="Q1",
                        max_marks=20,
                        co_weights={"co1": 1.0},
                    )
                ],
            ),
            AssessmentItem(
                assessment_id="t2",
                name="End-Sem",
                type="end_sem",
                max_marks=40,
                weight=0.7,
                questions=[
                    QuestionItem(
                        question_id="q2",
                        assessment_id="t2",
                        q_no="Q2",
                        max_marks=40,
                        co_weights={"co1": 1.0},
                    )
                ],
            ),
            AssessmentItem(
                assessment_id="t3",
                name="Lab A",
                type="practical",
                max_marks=10,
                weight=0.5,
                questions=[
                    QuestionItem(
                        question_id="q3",
                        assessment_id="t3",
                        q_no="Q3",
                        max_marks=10,
                        co_weights={"co2": 1.0},
                    )
                ],
            ),
            AssessmentItem(
                assessment_id="t4",
                name="Lab B",
                type="practical",
                max_marks=10,
                weight=0.5,
                questions=[
                    QuestionItem(
                        question_id="q4",
                        assessment_id="t4",
                        q_no="Q4",
                        max_marks=10,
                        co_weights={"co2": 1.0},
                    )
                ],
            ),
        ],
        marks=[
            # CO1 -> L3 in t1 (100% attained), L1 in t2 (50% attained)
            MarkRow(assessment_id="t1", student_id="s1", question_id="q1", marks_obtained=18),
            MarkRow(assessment_id="t1", student_id="s2", question_id="q1", marks_obtained=14),
            MarkRow(assessment_id="t2", student_id="s1", question_id="q2", marks_obtained=30),
            MarkRow(assessment_id="t2", student_id="s2", question_id="q2", marks_obtained=20),
            # CO2 -> L3 in t3 (100% attained), L2 in t4 (60% attained => 3/5)
            MarkRow(assessment_id="t3", student_id="s1", question_id="q3", marks_obtained=9),
            MarkRow(assessment_id="t3", student_id="s2", question_id="q3", marks_obtained=8),
            MarkRow(assessment_id="t4", student_id="s1", question_id="q4", marks_obtained=8),
            MarkRow(assessment_id="t4", student_id="s2", question_id="q4", marks_obtained=8),
            MarkRow(assessment_id="t4", student_id="s3", question_id="q4", marks_obtained=8),
            MarkRow(assessment_id="t4", student_id="s4", question_id="q4", marks_obtained=2),
            MarkRow(assessment_id="t4", student_id="s5", question_id="q4", marks_obtained=2),
        ],
        surveys=[SurveyRow(co_id="co1", rating=4)],
    )
    res = compute(inputs, settings)
    co1 = next(c for c in res.co_results if c.co_code == "CO1")
    co2 = next(c for c in res.co_results if c.co_code == "CO2")
    assert co1.final_level == pytest.approx(1.76)
    assert co2.final_level == pytest.approx(2.5)
    po1 = next(p for p in res.po_results if p.code == "PO1")
    assert po1.course_level == pytest.approx(2.056)


def test_edge_cases_absent_renormalize_multico_total_only_and_boundaries() -> None:
    settings = AttainmentSettingsInput(
        target_marks_pct=60.0, level3_min_pct=70.0, level2_min_pct=60.0, level1_min_pct=50.0
    )

    # All-absent tool excluded cleanly + weight renormalization + missing survey
    inputs = EngineInputs(
        cos=[CoItem(co_id="co1", code="CO1"), CoItem(co_id="co2", code="CO2")],
        assessments=[
            AssessmentItem(
                assessment_id="a1",
                name="In-Sem",
                type="internal",
                max_marks=10,
                weight=0.3,
                questions=[
                    QuestionItem(
                        question_id="q1",
                        assessment_id="a1",
                        q_no="Q1",
                        max_marks=10,
                        co_weights={"co1": 0.5, "co2": 0.5},
                    )
                ],
            ),
            AssessmentItem(
                assessment_id="a2",
                name="End-Sem",
                type="end_sem",
                max_marks=10,
                weight=0.7,
                questions=[
                    QuestionItem(
                        question_id="q2",
                        assessment_id="a2",
                        q_no="Q2",
                        max_marks=10,
                        co_weights={"co1": 1.0},
                    )
                ],
            ),
        ],
        marks=[
            # a1: s1 scores 6/10 (60% boundary -> attained), s2 absent (excluded) => 100% -> L3
            MarkRow(
                assessment_id="a1",
                student_id="s1",
                roll_no="R1",
                question_id="q1",
                marks_obtained=6,
            ),
            MarkRow(
                assessment_id="a1", student_id="s2", roll_no="R2", question_id="q1", is_absent=True
            ),
            # a2: all absent => excluded for CO1; CO1 renormalizes to a1 weight only => L3!
            MarkRow(
                assessment_id="a2", student_id="s1", roll_no="R1", question_id="q2", is_absent=True
            ),
        ],
    )
    res = compute(inputs, settings)
    co1 = next(c for c in res.co_results if c.co_code == "CO1")
    assert co1.direct_level == pytest.approx(3.0)
    assert co1.indirect_level is None
    assert co1.final_level == pytest.approx(3.0)
    assert any("SURVEY_MISSING" in w for w in res.warnings)
    assert "R2" in co1.trace.excluded_roll_nos

    # Total-only marks emit LOW_GRANULARITY
    tot_inputs = EngineInputs(
        cos=[CoItem(co_id="co1", code="CO1")],
        assessments=[
            AssessmentItem(
                assessment_id="t1",
                name="Assignment 1",
                type="assignment",
                max_marks=20,
                weight=1.0,
                questions=[
                    QuestionItem(
                        question_id="q1",
                        assessment_id="t1",
                        q_no="Q1",
                        max_marks=20,
                        co_weights={"co1": 1.0},
                    )
                ],
            )
        ],
        marks=[
            MarkRow(assessment_id="t1", student_id="s1", question_id=None, marks_obtained=14),
            MarkRow(assessment_id="t1", student_id="s2", question_id=None, marks_obtained=10),
        ],
    )
    tot_res = compute(tot_inputs, settings)
    assert tot_res.co_results[0].granularity == "total"
    assert tot_res.co_results[0].final_level == pytest.approx(1.0)  # 50% -> L1
    assert any("LOW_GRANULARITY" in w for w in tot_res.warnings)

    # Exact level boundary check: 7/10 = 70% => L3, 6/10 = 60% => L2, 5/10 = 50% => L1
    for attained_n, expected_lvl in [(7, 3.0), (6, 2.0), (5, 1.0), (4, 0.0)]:
        b_marks = [
            MarkRow(
                assessment_id="t1",
                student_id=f"s{i}",
                question_id="q1",
                marks_obtained=15 if i < attained_n else 2,
            )
            for i in range(10)
        ]
        b_res = compute(
            EngineInputs(
                cos=[CoItem(co_id="co1", code="CO1")],
                assessments=tot_inputs.assessments,
                marks=b_marks,
            ),
            settings,
        )
        assert b_res.co_results[0].direct_level == pytest.approx(expected_lvl)


def test_gap_rules_and_programme_rollup() -> None:
    settings = AttainmentSettingsInput()
    inputs = EngineInputs(
        cos=[
            CoItem(co_id="co1", code="CO1", bloom_level=6),
            CoItem(co_id="co2", code="CO2", bloom_level=3),
            CoItem(co_id="co3", code="CO3", bloom_level=3),
        ],
        pos=[OutcomeItem(outcome_id="po1", code="PO1")],
        co_po_matrix={"co3": {"po1": 3}},
        assessments=[
            AssessmentItem(
                assessment_id="a1",
                name="Exam",
                type="end_sem",
                max_marks=20,
                weight=1.0,
                questions=[
                    QuestionItem(
                        question_id="q1",
                        assessment_id="a1",
                        q_no="Q1",
                        max_marks=18,
                        bloom_level=2,  # Mismatch vs CO1 L6
                        co_weights={"co1": 1.0},
                    ),
                    QuestionItem(
                        question_id="q2",
                        assessment_id="a1",
                        q_no="Q2",
                        max_marks=2,  # 10% < 50% of 33.3% fair share => under-assessed
                        bloom_level=3,
                        co_weights={"co2": 1.0},
                    ),
                ],
            )
        ],
        marks=[
            MarkRow(assessment_id="a1", student_id=f"s{i}", question_id="q1", marks_obtained=0)
            for i in range(6)
        ],
    )
    res = compute(inputs, settings)
    gaps = analyze_gaps(inputs, res, taught_co_ids={"co1"})
    codes = {g["code"] for g in gaps}
    assert "CO_NOT_ASSESSED" in codes  # CO3
    assert "CO_UNDER_ASSESSED" in codes  # CO2
    assert "CO_NOT_TAUGHT" in codes  # CO2, CO3
    assert "BLOOM_MISMATCH" in codes  # CO1 L6 vs Q1 L2
    assert "PO_NOT_COVERED" in codes  # PO1 mapped to unassessed CO3
    assert "MARKS_ANOMALY" in codes  # >90% zero on Q1

    # Credit-weighted rollup
    direct, indirect, final = compute_programme_rollup(
        [(2.0, 4.0), (3.0, 2.0)], weighting="credits", program_survey_mean=4.0
    )
    assert direct == pytest.approx((2.0 * 4 + 3.0 * 2) / 6.0)
    assert indirect == pytest.approx(2.4)
    assert final == pytest.approx(0.8 * direct + 0.2 * 2.4)


def test_api_attainment_run_stale_flag_trace_and_gaps() -> None:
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
    db = TestingSession()
    app.dependency_overrides[get_db] = lambda: db

    try:
        with TestClient(app) as client:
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
            hdr = lambda tok: {"Authorization": f"Bearer {tok}"}  # noqa: E731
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
                "/api/v1/hod/teachers/invite",
                headers=hdr(hod),
                json={"email": "t@pict.edu"},
            ).json()["invite_link"]
            t_acc = client.post(
                f"/api/v1/invites/{t_link.split('/')[-1]}/accept",
                json={"full_name": "Teacher", "password": "Password@2027"},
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
                    "draft_cos": [
                        {"code": "CO1", "statement": "Design ER schemas.", "bloom_level": 6}
                    ],
                },
            ).json()["id"]
            client.post(
                f"/api/v1/hod/subjects/{subj_id}/assign",
                headers=hdr(hod),
                json={
                    "teacher_user_id": t_acc["user"]["id"],
                    "academic_year_id": yr_id,
                    "division": "A",
                },
            )

            # Weight validation blocks run when sum != 1.0
            bad_a = client.post(
                f"/api/v1/teacher/subjects/{subj_id}/assessments",
                headers=hdr(t),
                json={"name": "In-Sem", "type": "internal", "max_marks": 20, "weight": 0.3},
            ).json()
            assert (
                client.post(
                    f"/api/v1/teacher/subjects/{subj_id}/attainment/run", headers=hdr(t)
                ).status_code
                == 400
            )
            client.patch(
                f"/api/v1/teacher/subjects/{subj_id}/assessments/{bad_a['id']}",
                headers=hdr(t),
                json={"weight": 1.0},
            )

            cos = client.get(f"/api/v1/teacher/subjects/{subj_id}/cos", headers=hdr(t)).json()
            co1_id = cos[0]["id"]
            client.put(
                f"/api/v1/teacher/assessments/{bad_a['id']}/questions",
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
            run_resp = client.post(
                f"/api/v1/teacher/subjects/{subj_id}/attainment/run", headers=hdr(t)
            )
            assert run_resp.status_code == 200
            latest = client.get(
                f"/api/v1/teacher/subjects/{subj_id}/attainment/latest", headers=hdr(t)
            ).json()
            assert latest["is_stale"] is False

            # Changing mapping flips is_stale to True (F11)
            mapping = client.get(
                f"/api/v1/teacher/subjects/{subj_id}/mapping", headers=hdr(t)
            ).json()
            po1_id = mapping["pos"][0]["id"]
            client.put(
                f"/api/v1/teacher/subjects/{subj_id}/co-po-matrix",
                headers=hdr(t),
                json={co1_id: {po1_id: 3}},
            )
            latest_after = client.get(
                f"/api/v1/teacher/subjects/{subj_id}/attainment/latest", headers=hdr(t)
            ).json()
            assert latest_after["is_stale"] is True

            # Trace & gaps endpoints respond cleanly
            trace = client.get(
                f"/api/v1/teacher/subjects/{subj_id}/attainment/trace/{co1_id}", headers=hdr(t)
            )
            assert trace.status_code == 200
            gaps = client.get(f"/api/v1/teacher/subjects/{subj_id}/gaps", headers=hdr(t))
            assert gaps.status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
