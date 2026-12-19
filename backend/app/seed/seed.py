"""Idempotent synthetic seed generator for POORNA (docs/10_SEED_DATA_SPEC.md, Decision D9).

Usage:
    python -m app.seed.seed
"""

import json
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.api.routes.hod_monitoring import recompute_programme_snapshots
from app.core.constants import NBA_STANDARD_POS
from app.core.db import SessionLocal
from app.core.security import generate_invite_token, hash_password
from app.models.assessments import (
    Assessment,
    AttendanceRecord,
    Enrollment,
    FeedbackEntry,
    ProgramSurveyResponse,
    Question,
    QuestionCoMap,
    Student,
    StudentMark,
    SurveyResponse,
)
from app.models.curriculum import (
    CoPoMapping,
    CoPsoMapping,
    CourseOutcome,
    Subject,
    SubjectAssignment,
    SyllabusUnit,
    UnitCoLink,
)
from app.models.enums import (
    AssessmentStatus,
    AssessmentType,
    CoStatus,
    InviteStatus,
    MappingSource,
    ProgrammeLevel,
    RemedialSource,
    RemedialStatus,
    RemedialType,
    ReportFormat,
    ReportKind,
    ReportStatus,
    RollupWeighting,
    SubjectDeliveryType,
    UploadKind,
    UploadStatus,
    UserRole,
    ValidationSeverity,
)
from app.models.org import AcademicYear, Department, Institution, Invite, User
from app.models.programme import (
    AttainmentSetting,
    Programme,
    ProgramOutcome,
    ProgramSpecificOutcome,
)
from app.models.remedial import RemedialAction, RemedialOutcome
from app.models.reports import GeneratedReport, SubjectReport
from app.models.uploads import TeachingMaterial, UploadBatch, ValidationError
from app.services.ai.tasks import run_analysis_tasks
from app.services.attainment.engine import compute
from app.services.attainment.loader import (
    load_engine_inputs,
    load_settings_for_department,
    persist_attainment_run,
)
from app.services.audit import write_audit_log

DEMO_PASSWORD = "Poorna@2027"
FIXTURES_DIR = Path(__file__).parent / "fixtures"

FIRST_NAMES = [
    "Aarav",
    "Isha",
    "Rohan",
    "Ananya",
    "Siddharth",
    "Sneha",
    "Kunal",
    "Tanvi",
    "Omkar",
    "Pranjal",
    "Nikhil",
    "Rutuja",
    "Aditya",
    "Mitali",
    "Harsh",
    "Sakshi",
    "Tejas",
    "Gauri",
    "Yash",
    "Manasi",
    "Saurabh",
    "Aishwarya",
    "Pranav",
    "Neha",
    "Vikram",
    "Diya",
    "Shubham",
    "Riya",
    "Akash",
    "Pooja",
]
LAST_NAMES = [
    "Kulkarni",
    "Deshmukh",
    "Joshi",
    "Patil",
    "Kale",
    "Shinde",
    "Chavan",
    "Pawar",
    "Bhosale",
    "Jadhav",
    "More",
    "Kadam",
    "Salunkhe",
    "Sawant",
    "Gaikwad",
    "Naik",
]

DBMS_GROUND_TRUTH = [
    {
        "q_no": "Q1(a)",
        "text": "Design an ER diagram and relational schema for a hospital system.",
        "max_marks": 10,
        "bloom_level": 6,
        "co_code": "CO1",
    },
    {
        "q_no": "Q1(b)",
        "text": "Write SQL queries using inner joins, subqueries and aggregates.",
        "max_marks": 10,
        "bloom_level": 3,
        "co_code": "CO2",
    },
    {
        "q_no": "Q2(a)",
        "text": "Decompose the given relation using functional dependencies up to BCNF.",
        "max_marks": 10,
        "bloom_level": 3,
        "co_code": "CO3",
    },
    {
        "q_no": "Q2(b)",
        "text": "Analyze transaction schedules for conflict serializability and recoverability.",
        "max_marks": 15,
        "bloom_level": 4,
        "co_code": "CO4",
    },
    {
        "q_no": "Q3(a)",
        "text": "Evaluate concurrency control using two-phase locking and deadlock handling.",
        "max_marks": 15,
        "bloom_level": 5,
        "co_code": "CO4",
    },
    {
        "q_no": "Q3(b)",
        "text": "Explain when to choose NoSQL databases over relational databases.",
        "max_marks": 10,
        "bloom_level": 2,
        "co_code": "CO5",
    },
]


def _write_demo_fixtures() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / "dbms_ground_truth.json").write_text(
        json.dumps(DBMS_GROUND_TRUTH, indent=2), encoding="utf-8"
    )
    headers = ["roll_no", "is_absent", "Q1(a)", "Q1(b)", "Q2(a)", "Q2(b)", "Q3(a)", "Q3(b)"]
    clean_rows = [
        ["IT5001", "N", 8.5, 7.5, 6.0, 7.0, 6.5, 7.0],
        ["IT5002", "N", 7.0, 6.5, 5.5, 6.0, 5.5, 6.0],
        ["IT5003", "Y", "", "", "", "", "", ""],
    ]
    error_rows = [
        ["IT5001", "N", 12.0, 7.5, 6.0, 7.0, 6.5, 7.0],  # MARKS_EXCEED_MAX (12 > 10)
        ["IT5001", "N", 7.0, 6.5, 5.5, 6.0, 5.5, 6.0],  # DUPLICATE_ROLL_NO
        ["IT5002", "N", 8.0, 7.0, 6.0, 8.0, 7.0, 7.0],
    ]
    for fname, rows in [
        ("dbms_endsem_marks.xlsx", clean_rows),
        ("dbms_endsem_marks_with_errors.xlsx", error_rows),
    ]:
        wb = Workbook()
        ws = wb.active
        ws.append(headers)
        for r in rows:
            ws.append(r)
        wb.save(FIXTURES_DIR / fname)


def _generate_marks(
    db: Session,
    *,
    assessment: Assessment,
    students: list[Student],
    questions: list[tuple[Question, str]],
    difficulty_by_co: dict[str, float],
    rng: random.Random,
    attendance_map: dict[str, float] | None = None,
) -> None:
    absent_indices = set(rng.sample(range(len(students)), k=min(3, len(students) // 10)))
    for idx, stu in enumerate(students):
        ability = max(0.25, min(0.95, rng.gauss(0.62, 0.14)))
        if attendance_map and str(stu.id) in attendance_map:
            att_bonus = (attendance_map[str(stu.id)] - 75.0) * 0.004
        else:
            att_bonus = 0.0
        for q, co_code in questions:
            if idx in absent_indices:
                db.add(
                    StudentMark(
                        assessment_id=assessment.id,
                        student_id=stu.id,
                        question_id=q.id,
                        marks_obtained=None,
                        is_absent=True,
                    )
                )
                continue
            diff = difficulty_by_co.get(co_code, 0.0)
            bonus = att_bonus if co_code == "CO4" else 0.0
            ratio = max(0.0, min(1.0, ability + diff + bonus + rng.gauss(0.0, 0.09)))
            raw_score = round(float(q.max_marks) * ratio * 2) / 2.0
            raw_score = max(0.0, min(float(q.max_marks), raw_score))
            db.add(
                StudentMark(
                    assessment_id=assessment.id,
                    student_id=stu.id,
                    question_id=q.id,
                    marks_obtained=Decimal(f"{raw_score:.1f}"),
                    is_absent=False,
                )
            )


def _create_default_settings(db: Session, dept_id) -> AttainmentSetting:
    row = AttainmentSetting(
        department_id=dept_id,
        target_marks_pct=Decimal("60.00"),
        level3_min_pct=Decimal("70.00"),
        level2_min_pct=Decimal("60.00"),
        level1_min_pct=Decimal("50.00"),
        direct_weight=Decimal("0.800"),
        indirect_weight=Decimal("0.200"),
        co_target_level=Decimal("2.00"),
        po_target_level=Decimal("2.00"),
        default_internal_weight=Decimal("0.300"),
        default_end_sem_weight=Decimal("0.700"),
        rollup_weighting=RollupWeighting.credits,
    )
    db.add(row)
    db.flush()
    return row


def _seed_programme_pos_psos(db: Session, dept_id, name: str, psos: list[tuple[str, str, str]]):
    prog = Programme(
        department_id=dept_id, name=name, level=ProgrammeLevel.UG, duration_years=4, intake=120
    )
    db.add(prog)
    db.flush()
    po_map: dict[str, ProgramOutcome] = {}
    for idx, p in enumerate(NBA_STANDARD_POS, start=1):
        po = ProgramOutcome(
            programme_id=prog.id,
            code=p["code"],
            title=p["title"],
            description=p["description"],
            sort_order=idx,
        )
        db.add(po)
        po_map[p["code"]] = po
    pso_map: dict[str, ProgramSpecificOutcome] = {}
    for code, title, desc in psos:
        pso = ProgramSpecificOutcome(programme_id=prog.id, code=code, title=title, description=desc)
        db.add(pso)
        pso_map[code] = pso
    db.flush()
    return prog, po_map, pso_map


def _seed_standard_subject(
    db: Session,
    *,
    dept: Department,
    prog: Programme,
    po_map: dict[str, ProgramOutcome],
    pso_map: dict[str, ProgramSpecificOutcome],
    ay: AcademicYear,
    teacher: User,
    hod: User,
    code: str,
    name: str,
    semester: int,
    credits: float,
    co_defs: list[tuple[str, str, int, str]],
    students: list[Student],
    difficulty_in: dict[str, float],
    difficulty_end: dict[str, float],
    survey_means: dict[str, float],
    rng: random.Random,
    report_status: ReportStatus | None = None,
    run_attainment: bool = True,
) -> tuple[Subject, dict[str, CourseOutcome], list[tuple[Question, str]]]:
    subj = Subject(
        department_id=dept.id,
        programme_id=prog.id,
        code=code,
        name=name,
        semester=semester,
        year_of_study=max(1, (semester + 1) // 2),
        credits=Decimal(f"{credits:.1f}"),
        theory_practical=SubjectDeliveryType.theory,
    )
    db.add(subj)
    db.flush()

    db.add(
        SubjectAssignment(
            subject_id=subj.id,
            teacher_user_id=teacher.id,
            academic_year_id=ay.id,
            division="A",
            assigned_by=hod.id,
        )
    )
    now = datetime.now(UTC)
    cos: dict[str, CourseOutcome] = {}
    for idx, (c_code, stmt, b_lvl, b_verb) in enumerate(co_defs, start=1):
        co = CourseOutcome(
            subject_id=subj.id,
            academic_year_id=ay.id,
            code=c_code,
            statement=stmt,
            bloom_level=b_lvl,
            bloom_verb=b_verb,
            target_level=Decimal("2.00"),
            sort_order=idx,
            version=1,
            is_current=True,
            status=CoStatus.verified,
            approved_by=teacher.id,
            approved_at=now,
        )
        db.add(co)
        cos[c_code] = co
    db.flush()

    # Map COs to POs/PSOs deterministically
    for idx, (_c_code, co) in enumerate(cos.items()):
        targets = [f"PO{((idx) % 5) + 1}", f"PO{((idx + 1) % 5) + 1}"]
        for pos_idx, p_code in enumerate(targets):
            if p_code in po_map:
                db.add(
                    CoPoMapping(
                        course_outcome_id=co.id,
                        po_id=po_map[p_code].id,
                        strength=3 if pos_idx == 0 else 2,
                        source=MappingSource.faculty,
                        approved_by=teacher.id,
                        approved_at=now,
                    )
                )
        pso_key = f"PSO{(idx % len(pso_map)) + 1}" if pso_map else None
        if pso_key and pso_key in pso_map:
            db.add(
                CoPsoMapping(
                    course_outcome_id=co.id,
                    pso_id=pso_map[pso_key].id,
                    strength=2,
                    source=MappingSource.faculty,
                    approved_by=teacher.id,
                    approved_at=now,
                )
            )

    insem = Assessment(
        subject_id=subj.id,
        academic_year_id=ay.id,
        division="A",
        name="In-Sem Exam",
        type=AssessmentType.internal,
        max_marks=Decimal("30"),
        weight=Decimal("0.300"),
        status=AssessmentStatus.marks_loaded,
    )
    endsem = Assessment(
        subject_id=subj.id,
        academic_year_id=ay.id,
        division="A",
        name="End-Sem Exam",
        type=AssessmentType.end_sem,
        max_marks=Decimal("70"),
        weight=Decimal("0.700"),
        status=AssessmentStatus.marks_loaded,
    )
    db.add_all([insem, endsem])
    db.flush()

    in_qs: list[tuple[Question, str]] = []
    end_qs: list[tuple[Question, str]] = []
    co_keys = list(cos.keys())
    each_in = round(30.0 / len(co_keys), 2)
    each_end = round(70.0 / len(co_keys), 2)
    for i, c_code in enumerate(co_keys, start=1):
        qi = Question(
            assessment_id=insem.id,
            q_no=f"Q{i}",
            text=f"In-Sem question assessing {c_code}: {cos[c_code].statement[:60]}",
            max_marks=Decimal(f"{each_in:.2f}"),
            bloom_level=cos[c_code].bloom_level,
            sort_order=i,
        )
        qe = Question(
            assessment_id=endsem.id,
            q_no=f"Q{i}(a)",
            text=f"End-Sem question assessing {c_code}: {cos[c_code].statement[:60]}",
            max_marks=Decimal(f"{each_end:.2f}"),
            bloom_level=cos[c_code].bloom_level,
            sort_order=i,
        )
        db.add_all([qi, qe])
        db.flush()
        db.add(
            QuestionCoMap(
                question_id=qi.id,
                course_outcome_id=cos[c_code].id,
                weight=Decimal("1.000"),
                source=MappingSource.faculty,
                approved_by=teacher.id,
                approved_at=now,
            )
        )
        db.add(
            QuestionCoMap(
                question_id=qe.id,
                course_outcome_id=cos[c_code].id,
                weight=Decimal("1.000"),
                source=MappingSource.faculty,
                approved_by=teacher.id,
                approved_at=now,
            )
        )
        in_qs.append((qi, c_code))
        end_qs.append((qe, c_code))

    # Enroll students
    att_map: dict[str, float] = {}
    for stu in students:
        db.add(
            Enrollment(student_id=stu.id, subject_id=subj.id, academic_year_id=ay.id, division="A")
        )
        att_pct = round(max(40.0, min(100.0, rng.gauss(78.0, 12.0))), 1)
        att_map[str(stu.id)] = att_pct
        db.add(
            AttendanceRecord(
                subject_id=subj.id,
                student_id=stu.id,
                academic_year_id=ay.id,
                attendance_pct=Decimal(str(att_pct)),
            )
        )
    db.flush()

    _generate_marks(
        db,
        assessment=insem,
        students=students,
        questions=in_qs,
        difficulty_by_co=difficulty_in,
        rng=rng,
        attendance_map=att_map,
    )
    _generate_marks(
        db,
        assessment=endsem,
        students=students,
        questions=end_qs,
        difficulty_by_co=difficulty_end,
        rng=rng,
        attendance_map=att_map,
    )

    for stu in students[:40]:
        for c_code, co in cos.items():
            mean = survey_means.get(c_code, 4.0)
            rating = max(1, min(5, round(rng.gauss(mean, 0.7))))
            db.add(
                SurveyResponse(
                    subject_id=subj.id,
                    academic_year_id=ay.id,
                    student_id=stu.id,
                    course_outcome_id=co.id,
                    rating=rating,
                )
            )
    db.flush()

    if run_attainment:
        settings_in = load_settings_for_department(db, dept.id)
        eng_in, _ = load_engine_inputs(db, subject=subj, academic_year_id=ay.id)
        res = compute(eng_in, settings_in)
        run = persist_attainment_run(
            db,
            subject=subj,
            academic_year_id=ay.id,
            division="A",
            run_by=teacher.id,
            inputs=eng_in,
            settings=settings_in,
            result=res,
        )
        if report_status is not None:
            rep = SubjectReport(
                subject_id=subj.id,
                academic_year_id=ay.id,
                division="A",
                attainment_run_id=run.id,
                status=report_status,
                submitted_by=teacher.id,
                submitted_at=now,
                reviewed_by=hod.id if report_status == ReportStatus.approved else None,
                reviewed_at=now if report_status == ReportStatus.approved else None,
                hod_remarks="Approved for academic year roll-up."
                if report_status == ReportStatus.approved
                else None,
                version=1,
            )
            db.add(rep)
            db.flush()
    return subj, cos, end_qs


def seed_database(db: Session) -> dict[str, str]:
    """Idempotent seed entry point. Returns summary dict."""
    existing = db.execute(select(Institution)).scalar_one_or_none()
    if existing is not None:
        return {"status": "skipped", "reason": "Database already seeded."}

    rng = random.Random(2027)
    _write_demo_fixtures()
    pw_hash = hash_password(DEMO_PASSWORD)
    now = datetime.now(UTC)

    inst = Institution(
        name="Pune Institute of Computer Technology",
        short_name="PICT",
        city="Pune",
        state="Maharashtra",
        affiliating_university="Savitribai Phule Pune University",
        established_year=1998,
    )
    db.add(inst)
    db.flush()

    ay_prev = AcademicYear(
        institution_id=inst.id,
        label="2025-26",
        start_date=date(2025, 7, 1),
        end_date=date(2026, 6, 30),
        is_current=False,
    )
    ay_curr = AcademicYear(
        institution_id=inst.id,
        label="2026-27",
        start_date=date(2026, 7, 1),
        end_date=date(2027, 6, 30),
        is_current=True,
    )
    db.add_all([ay_prev, ay_curr])
    db.flush()
    inst.current_academic_year_id = ay_curr.id

    admin = User(
        institution_id=inst.id,
        full_name="Dr. Meera Kulkarni",
        email="admin@pict.edu",
        password_hash=pw_hash,
        role=UserRole.super_admin,
        designation="Principal",
    )
    db.add(admin)
    db.flush()

    dept_it = Department(
        institution_id=inst.id, name="Information Technology", code="IT", established_year=2001
    )
    dept_ce = Department(
        institution_id=inst.id, name="Computer Engineering", code="CE", established_year=1998
    )
    dept_entc = Department(
        institution_id=inst.id,
        name="Electronics & Telecommunication",
        code="ENTC",
        established_year=2000,
    )
    db.add_all([dept_it, dept_ce, dept_entc])
    db.flush()

    for d in (dept_it, dept_ce, dept_entc):
        _create_default_settings(db, d.id)

    hod_it = User(
        institution_id=inst.id,
        full_name="Dr. Rajendra Patwardhan",
        email="hod.it@pict.edu",
        password_hash=pw_hash,
        role=UserRole.hod,
        department_id=dept_it.id,
        designation="Professor & HoD",
    )
    hod_ce = User(
        institution_id=inst.id,
        full_name="Dr. Sunanda Deshpande",
        email="hod.ce@pict.edu",
        password_hash=pw_hash,
        role=UserRole.hod,
        department_id=dept_ce.id,
        designation="Professor & HoD",
    )
    db.add_all([hod_it, hod_ce])
    db.flush()
    dept_it.hod_user_id = hod_it.id
    dept_ce.hod_user_id = hod_ce.id

    # Pending HoD invite for ENTC
    _, entc_hash = generate_invite_token()
    db.add(
        Invite(
            institution_id=inst.id,
            email="hod.entc@pict.edu",
            full_name="Dr. Sanjay Joshi",
            role=UserRole.hod,
            department_id=dept_entc.id,
            token_hash=entc_hash,
            expires_at=now + timedelta(days=7),
            status=InviteStatus.pending,
            invited_by=admin.id,
        )
    )

    anita = User(
        institution_id=inst.id,
        full_name="Prof. Anita Joshi",
        email="anita.joshi@pict.edu",
        password_hash=pw_hash,
        role=UserRole.teacher,
        department_id=dept_it.id,
        designation="Associate Professor",
    )
    vivek = User(
        institution_id=inst.id,
        full_name="Prof. Vivek Sathe",
        email="vivek.sathe@pict.edu",
        password_hash=pw_hash,
        role=UserRole.teacher,
        department_id=dept_it.id,
        designation="Assistant Professor",
    )
    nilesh = User(
        institution_id=inst.id,
        full_name="Prof. Nilesh Gokhale",
        email="nilesh.gokhale@pict.edu",
        password_hash=pw_hash,
        role=UserRole.teacher,
        department_id=dept_ce.id,
        designation="Associate Professor",
    )
    kavita = User(
        institution_id=inst.id,
        full_name="Prof. Kavita More",
        email="kavita.more@pict.edu",
        password_hash=pw_hash,
        role=UserRole.teacher,
        department_id=dept_ce.id,
        designation="Assistant Professor",
    )
    db.add_all([anita, vivek, nilesh, kavita])
    db.flush()

    # Pending teacher invite for Prof. Pooja Ranade (IT)
    _, pooja_hash = generate_invite_token()
    db.add(
        Invite(
            institution_id=inst.id,
            email="pooja.ranade@pict.edu",
            full_name="Prof. Pooja Ranade",
            role=UserRole.teacher,
            department_id=dept_it.id,
            token_hash=pooja_hash,
            expires_at=now + timedelta(days=7),
            status=InviteStatus.pending,
            invited_by=hod_it.id,
        )
    )

    prog_it, po_it, pso_it = _seed_programme_pos_psos(
        db,
        dept_it.id,
        "B.E. Information Technology",
        [
            ("PSO1", "Software Systems", "Design and develop software systems using modern tools."),
            (
                "PSO2",
                "Data & Networking",
                "Apply data management, networking, and security principles.",
            ),
            (
                "PSO3",
                "Industry Practices",
                "Adopt industry practices to deliver quality IT solutions.",
            ),
        ],
    )
    prog_ce, po_ce, pso_ce = _seed_programme_pos_psos(
        db,
        dept_ce.id,
        "B.E. Computer Engineering",
        [
            ("PSO1", "Computing Systems", "Build reliable systems software and algorithms."),
            ("PSO2", "Intelligent Applications", "Design data-driven computing solutions."),
        ],
    )

    # 60 synthetic IT students & 60 synthetic CE students
    it_students: list[Student] = []
    ce_students: list[Student] = []
    for i in range(1, 61):
        name = f"{FIRST_NAMES[(i - 1) % len(FIRST_NAMES)]} {LAST_NAMES[(i * 3) % len(LAST_NAMES)]}"
        it_s = Student(
            institution_id=inst.id,
            roll_no=f"IT50{i:02d}",
            pseudonym_name=name,
            department_id=dept_it.id,
            programme_id=prog_it.id,
            year_of_study=3,
            division="A",
            admission_year=2024,
        )
        ce_s = Student(
            institution_id=inst.id,
            roll_no=f"CE50{i:02d}",
            pseudonym_name=name,
            department_id=dept_ce.id,
            programme_id=prog_ce.id,
            year_of_study=3,
            division="A",
            admission_year=2024,
        )
        it_students.append(it_s)
        ce_students.append(ce_s)
    db.add_all(it_students + ce_students)
    db.flush()

    # IT301 DBMS — Primary demo subject (deliberately weak CO wording + CO4 critical!)
    # Attainment NOT run yet so teacher runs it live in demo, AI suggestions staged!
    dbms, dbms_cos, _ = _seed_standard_subject(
        db,
        dept=dept_it,
        prog=prog_it,
        po_map=po_it,
        pso_map=pso_it,
        ay=ay_curr,
        teacher=anita,
        hod=hod_it,
        code="IT301",
        name="Database Management Systems",
        semester=5,
        credits=4,
        co_defs=[
            (
                "CO1",
                "Design ER diagrams and relational schemas for given requirements",
                6,
                "design",
            ),
            ("CO2", "Write SQL queries including joins, subqueries and aggregates", 3, "write"),
            ("CO3", "Understand normalization", 2, "understand"),
            ("CO4", "Know transaction management and concurrency control", 2, "know"),
            ("CO5", "Use NoSQL databases and explain when to choose them", 3, "use"),
        ],
        students=it_students,
        difficulty_in={"CO1": 0.14, "CO2": 0.08, "CO3": -0.05, "CO4": -0.14, "CO5": 0.03},
        difficulty_end={"CO1": 0.12, "CO2": 0.06, "CO3": -0.07, "CO4": -0.18, "CO5": 0.02},
        survey_means={"CO1": 4.4, "CO2": 4.2, "CO3": 3.8, "CO4": 2.9, "CO5": 4.0},
        rng=rng,
        report_status=None,
        run_attainment=False,
    )
    run_analysis_tasks(
        db,
        subject=dbms,
        academic_year_id=ay_curr.id,
        user_id=anita.id,
        tasks=["co_quality"],
        force_mode="mock",
    )

    # IT302 Computer Networks — Submitted to HoD
    cn_subj, cn_cos, _ = _seed_standard_subject(
        db,
        dept=dept_it,
        prog=prog_it,
        po_map=po_it,
        pso_map=pso_it,
        ay=ay_curr,
        teacher=vivek,
        hod=hod_it,
        code="IT302",
        name="Computer Networks",
        semester=5,
        credits=3,
        co_defs=[
            ("CO1", "Explain OSI and TCP/IP layered architectures", 2, "explain"),
            ("CO2", "Analyze IP addressing and subnetting schemes", 4, "analyze"),
            ("CO3", "Apply routing algorithms to compute shortest paths", 3, "apply"),
            ("CO4", "Evaluate transport layer congestion control mechanisms", 5, "evaluate"),
        ],
        students=it_students,
        difficulty_in={"CO1": 0.10, "CO2": 0.06, "CO3": -0.10, "CO4": 0.04},
        difficulty_end={"CO1": 0.09, "CO2": 0.05, "CO3": -0.12, "CO4": 0.02},
        survey_means={"CO1": 4.2, "CO2": 4.0, "CO3": 3.2, "CO4": 3.9},
        rng=rng,
        report_status=ReportStatus.submitted,
    )

    # IT303 Operating Systems — Approved (rolls up to programme PO attainment!)
    os_subj, os_cos, _ = _seed_standard_subject(
        db,
        dept=dept_it,
        prog=prog_it,
        po_map=po_it,
        pso_map=pso_it,
        ay=ay_curr,
        teacher=vivek,
        hod=hod_it,
        code="IT303",
        name="Operating Systems",
        semester=5,
        credits=4,
        co_defs=[
            (
                "CO1",
                "Compare process scheduling algorithms for throughput and latency",
                4,
                "compare",
            ),
            ("CO2", "Apply synchronization primitives to solve concurrency problems", 3, "apply"),
            ("CO3", "Analyze memory paging and replacement policies", 4, "analyze"),
            ("CO4", "Evaluate file system allocation and disk scheduling methods", 5, "evaluate"),
        ],
        students=it_students,
        difficulty_in={"CO1": 0.12, "CO2": 0.09, "CO3": 0.07, "CO4": 0.05},
        difficulty_end={"CO1": 0.10, "CO2": 0.08, "CO3": 0.06, "CO4": 0.04},
        survey_means={"CO1": 4.3, "CO2": 4.2, "CO3": 4.0, "CO4": 4.0},
        rng=rng,
        report_status=ReportStatus.approved,
    )

    # IT304 Software Engineering — Unassigned (HoD demos Step 8 live!)
    db.add(
        Subject(
            department_id=dept_it.id,
            programme_id=prog_it.id,
            code="IT304",
            name="Software Engineering",
            semester=5,
            year_of_study=3,
            credits=3,
            theory_practical=SubjectDeliveryType.theory,
        )
    )

    # IT201 Data Structures (2025-26 previous cycle) with completed remedial outcome 1.1 -> 2.2
    ds_subj, ds_cos, _ = _seed_standard_subject(
        db,
        dept=dept_it,
        prog=prog_it,
        po_map=po_it,
        pso_map=pso_it,
        ay=ay_prev,
        teacher=anita,
        hod=hod_it,
        code="IT201",
        name="Data Structures",
        semester=3,
        credits=4,
        co_defs=[
            ("CO1", "Implement linear data structures including stacks and queues", 3, "implement"),
            ("CO2", "Apply tree traversal algorithms to solve search problems", 3, "apply"),
            ("CO3", "Analyze graph algorithms for shortest path and spanning trees", 4, "analyze"),
            ("CO4", "Evaluate sorting algorithms using time complexity", 5, "evaluate"),
        ],
        students=it_students,
        difficulty_in={"CO1": 0.12, "CO2": 0.08, "CO3": -0.11, "CO4": 0.06},
        difficulty_end={"CO1": 0.11, "CO2": 0.07, "CO3": -0.13, "CO4": 0.05},
        survey_means={"CO1": 4.2, "CO2": 4.0, "CO3": 3.1, "CO4": 4.0},
        rng=rng,
        report_status=ReportStatus.approved,
    )
    from app.models.attainment import AttainmentRun, WeakCoFlag

    ds_run = db.execute(
        select(AttainmentRun).where(AttainmentRun.subject_id == ds_subj.id)
    ).scalar_one()
    ds_wf = db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == ds_run.id)).scalars().first()
    if ds_wf is not None:
        rem = RemedialAction(
            weak_co_flag_id=ds_wf.id,
            subject_id=ds_subj.id,
            course_outcome_id=ds_wf.course_outcome_id,
            title="Graph Algorithms Lab Clinic",
            description="Conducted two hands-on sessions on Dijkstra and Kruskal implementations.",
            type=RemedialType.remedial_session,
            source=RemedialSource.faculty,
            status=RemedialStatus.completed,
            planned_date=date(2026, 2, 10),
            completed_date=date(2026, 3, 5),
            created_by=anita.id,
        )
        db.add(rem)
        db.flush()
        db.add(
            RemedialOutcome(
                remedial_action_id=rem.id,
                pre_level=Decimal("1.10"),
                post_level=Decimal("2.20"),
                measured_on=date(2026, 3, 20),
                notes="Re-test showed measurable improvement above target 2.00.",
            )
        )

    # CE department — 2 approved subjects for multi-department roll-up
    ce_seeded: list[tuple[Subject, dict[str, CourseOutcome], User]] = []
    for c_code, c_name, t_user in [
        ("CE301", "Theory of Computation", nilesh),
        ("CE302", "Machine Learning", kavita),
    ]:
        c_subj, c_cos, _ = _seed_standard_subject(
            db,
            dept=dept_ce,
            prog=prog_ce,
            po_map=po_ce,
            pso_map=pso_ce,
            ay=ay_curr,
            teacher=t_user,
            hod=hod_ce,
            code=c_code,
            name=c_name,
            semester=5,
            credits=4,
            co_defs=[
                ("CO1", "Formulate formal models for computational problems", 6, "formulate"),
                ("CO2", "Apply algorithmic techniques to evaluate solutions", 3, "apply"),
                ("CO3", "Analyze complexity and model generalization", 4, "analyze"),
            ],
            students=ce_students,
            difficulty_in={"CO1": 0.10, "CO2": 0.08, "CO3": 0.05},
            difficulty_end={"CO1": 0.09, "CO2": 0.06, "CO3": 0.04},
            survey_means={"CO1": 4.2, "CO2": 4.1, "CO3": 3.9},
            rng=rng,
            report_status=ReportStatus.approved,
        )
        ce_seeded.append((c_subj, c_cos, t_user))

    # --- Rich supplementary demo data across every remaining table ---

    # 1. Programme structure for ENTC (with pending HoD invite kept intact)
    _seed_programme_pos_psos(
        db,
        dept_entc.id,
        "B.E. Electronics & Telecommunication",
        [
            (
                "PSO1",
                "Signal & Communication Systems",
                "Analyze and design analog, digital, and wireless communication systems.",
            ),
            (
                "PSO2",
                "Embedded & VLSI Systems",
                "Develop embedded firmware and integrated hardware solutions.",
            ),
        ],
    )

    # 2. Syllabus units & CO links across seeded subjects
    syllabus_specs: list[
        tuple[Subject, dict[str, CourseOutcome], list[tuple[int, str, str, int, list[str]]]]
    ] = [
        (
            dbms,
            dbms_cos,
            [
                (
                    1,
                    "Introduction & ER Modeling",
                    "DBMS architecture, data models, ER/EER diagrams, relational model",
                    8,
                    ["CO1"],
                ),
                (
                    2,
                    "SQL & Relational Algebra",
                    "DDL, DML, joins, subqueries, views, triggers, relational calculus",
                    10,
                    ["CO2"],
                ),
                (
                    3,
                    "Relational Database Design",
                    "Functional dependencies, normalization (1NF–BCNF), lossless decomposition",
                    9,
                    ["CO3"],
                ),
                (
                    4,
                    "Transactions & Concurrency",
                    "ACID properties, serializability, 2PL, deadlock handling, recovery logs",
                    10,
                    ["CO4"],
                ),
                (
                    5,
                    "Indexing & NoSQL Databases",
                    "B+ trees, hashing, document & key-value stores, CAP theorem",
                    8,
                    ["CO5"],
                ),
            ],
        ),
        (
            cn_subj,
            cn_cos,
            [
                (
                    1,
                    "Reference Models & Physical Layer",
                    "OSI, TCP/IP, transmission media, switching",
                    8,
                    ["CO1"],
                ),
                (
                    2,
                    "Data Link & IP Addressing",
                    "Framing, error detection, IPv4/IPv6, CIDR subnetting",
                    9,
                    ["CO2"],
                ),
                (
                    3,
                    "Network Layer Routing",
                    "Distance vector, link state, Dijkstra, OSPF, BGP",
                    10,
                    ["CO3"],
                ),
                (
                    4,
                    "Transport Layer Protocols",
                    "TCP flow & congestion control, UDP, socket programming",
                    9,
                    ["CO4"],
                ),
            ],
        ),
        (
            os_subj,
            os_cos,
            [
                (
                    1,
                    "Processes & CPU Scheduling",
                    "Process states, threads, FCFS, SJF, Round Robin, priority scheduling",
                    9,
                    ["CO1"],
                ),
                (
                    2,
                    "Synchronization & Deadlocks",
                    "Mutexes, semaphores, monitors, banker's algorithm",
                    10,
                    ["CO2"],
                ),
                (
                    3,
                    "Memory Management",
                    "Paging, segmentation, virtual memory, LRU/OPT replacement",
                    10,
                    ["CO3"],
                ),
                (
                    4,
                    "Storage & File Systems",
                    "Directory structures, allocation methods, disk scheduling",
                    8,
                    ["CO4"],
                ),
            ],
        ),
        (
            ds_subj,
            ds_cos,
            [
                (
                    1,
                    "Linear Data Structures",
                    "Arrays, linked lists, stacks, queues, applications",
                    9,
                    ["CO1"],
                ),
                (
                    2,
                    "Trees & Heaps",
                    "Binary trees, BST, AVL rotations, traversals, heaps",
                    10,
                    ["CO2"],
                ),
                (
                    3,
                    "Graph Algorithms",
                    "BFS, DFS, Dijkstra, Prim, Kruskal, topological sort",
                    10,
                    ["CO3"],
                ),
                (
                    4,
                    "Sorting & Complexity",
                    "Merge sort, quick sort, heap sort, asymptotic analysis",
                    8,
                    ["CO4"],
                ),
            ],
        ),
    ]
    for c_subj, c_cos, _t_user in ce_seeded:
        syllabus_specs.append(
            (
                c_subj,
                c_cos,
                [
                    (
                        1,
                        "Formal Foundations",
                        "Mathematical preliminaries, models, and problem definitions",
                        10,
                        ["CO1"],
                    ),
                    (
                        2,
                        "Core Algorithms & Techniques",
                        "Design patterns, implementation workflows, and evaluation",
                        12,
                        ["CO2"],
                    ),
                    (
                        3,
                        "Analysis & Generalization",
                        "Complexity bounds, error analysis, and case studies",
                        10,
                        ["CO3"],
                    ),
                ],
            )
        )
    for subj_obj, cos_map, units in syllabus_specs:
        for u_no, u_title, u_topics, u_hours, co_codes in units:
            su = SyllabusUnit(
                subject_id=subj_obj.id,
                unit_no=u_no,
                title=u_title,
                topics=u_topics,
                hours=u_hours,
            )
            db.add(su)
            db.flush()
            for cc in co_codes:
                if cc in cos_map:
                    db.add(UnitCoLink(syllabus_unit_id=su.id, course_outcome_id=cos_map[cc].id))

    # 3. Upload batches, teaching materials & validation errors
    upload_specs = [
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.syllabus,
            "IT301_DBMS_Syllabus_2026.pdf",
            "application/pdf",
            248320,
            UploadStatus.validated,
            {"pages": 4, "units": 5},
            0,
        ),
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.teaching_material,
            "Unit1_ER_Modeling.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            1542100,
            UploadStatus.parsed,
            {"slides": 28, "unit": 1},
            0,
        ),
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.teaching_material,
            "Unit4_Transactions_2PL.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            1834500,
            UploadStatus.parsed,
            {"slides": 32, "unit": 4},
            0,
        ),
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.question_paper,
            "IT301_EndSem_Paper.pdf",
            "application/pdf",
            192400,
            UploadStatus.validated,
            {"questions": 6, "total_marks": 70},
            0,
        ),
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.marks,
            "IT301_EndSem_Marks_Draft.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            42800,
            UploadStatus.validated,
            {"rows": 60, "absent": 3},
            2,
        ),
        (
            dbms,
            ay_curr,
            anita,
            UploadKind.attendance,
            "IT301_Attendance_Sem5.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            21400,
            UploadStatus.validated,
            {"rows": 60, "avg_pct": 78.4},
            0,
        ),
        (
            cn_subj,
            ay_curr,
            vivek,
            UploadKind.marks,
            "IT302_EndSem_Marks.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            39600,
            UploadStatus.validated,
            {"rows": 60, "absent": 2},
            1,
        ),
        (
            os_subj,
            ay_curr,
            vivek,
            UploadKind.teaching_material,
            "OS_Scheduling_Notes.pdf",
            "application/pdf",
            864200,
            UploadStatus.parsed,
            {"pages": 18, "unit": 1},
            0,
        ),
    ]
    created_uploads: dict[str, UploadBatch] = {}
    for (
        subj_obj,
        ay_obj,
        uploader,
        kind,
        fname,
        mime,
        size,
        u_status,
        summary,
        err_cnt,
    ) in upload_specs:
        ub = UploadBatch(
            subject_id=subj_obj.id,
            academic_year_id=ay_obj.id,
            uploaded_by=uploader.id,
            kind=kind,
            original_filename=fname,
            stored_path=f"/data/uploads/{subj_obj.code.lower()}/{fname}",
            mime=mime,
            size_bytes=size,
            status=u_status,
            parsed_summary=summary,
            error_count=err_cnt,
        )
        db.add(ub)
        db.flush()
        created_uploads[fname] = ub

    db.add_all(
        [
            TeachingMaterial(
                subject_id=dbms.id,
                upload_batch_id=created_uploads["Unit1_ER_Modeling.pptx"].id,
                title="Unit 1 — ER & EER Modeling Lecture Deck",
                unit_no=1,
                extracted_text=(
                    "Entity sets, relationships, cardinality constraints, weak entities, "
                    "specialization, and mapping ER diagrams to relational schemas."
                ),
                slide_count=28,
                inferred_topics=["ER Diagrams", "Cardinality", "Relational Mapping"],
                inferred_bloom_levels=[2, 3, 6],
            ),
            TeachingMaterial(
                subject_id=dbms.id,
                upload_batch_id=created_uploads["Unit4_Transactions_2PL.pptx"].id,
                title="Unit 4 — Transactions, Serializability & 2PL",
                unit_no=4,
                extracted_text=(
                    "ACID properties, conflict and view serializability, precedence graphs, "
                    "strict two-phase locking, deadlock prevention and recovery."
                ),
                slide_count=32,
                inferred_topics=["ACID", "Serializability", "Two-Phase Locking", "Deadlocks"],
                inferred_bloom_levels=[2, 4, 5],
            ),
            TeachingMaterial(
                subject_id=os_subj.id,
                upload_batch_id=created_uploads["OS_Scheduling_Notes.pdf"].id,
                title="Unit 1 — CPU Scheduling Algorithms Notes",
                unit_no=1,
                extracted_text=(
                    "Comparison of FCFS, SJF, SRTF, Round Robin, and multilevel feedback "
                    "queue scheduling with turnaround and waiting time examples."
                ),
                slide_count=18,
                inferred_topics=["CPU Scheduling", "Gantt Charts", "Turnaround Time"],
                inferred_bloom_levels=[3, 4],
            ),
        ]
    )

    db.add_all(
        [
            ValidationError(
                upload_batch_id=created_uploads["IT301_EndSem_Marks_Draft.xlsx"].id,
                subject_id=dbms.id,
                row_ref="row 14",
                field="Q1(a)",
                error_code="MARKS_EXCEED_MAX",
                message="Entered marks 12.0 exceeded maximum 10.0; corrected to 9.5 before commit.",
                severity=ValidationSeverity.error,
                resolved=True,
                resolved_by=anita.id,
                resolved_at=now - timedelta(days=2),
            ),
            ValidationError(
                upload_batch_id=created_uploads["IT301_EndSem_Marks_Draft.xlsx"].id,
                subject_id=dbms.id,
                row_ref="row 37",
                field="is_absent",
                error_code="ABSENT_WITH_MARKS",
                message=(
                    "Student marked absent but cell Q2(b) had 0.0; "
                    "blanked for absent exclusion."
                ),
                severity=ValidationSeverity.warning,
                resolved=False,
            ),
            ValidationError(
                upload_batch_id=created_uploads["IT302_EndSem_Marks.xlsx"].id,
                subject_id=cn_subj.id,
                row_ref="row 22",
                field="roll_no",
                error_code="LOW_GRANULARITY",
                message="Single question total imported; CO weights distributed evenly.",
                severity=ValidationSeverity.warning,
                resolved=False,
            ),
        ]
    )

    # 4. Programme Exit Survey Responses (indirect PO ratings across PO1–PO12)
    for prog_obj, po_dict, ay_obj, base_mean in [
        (prog_it, po_it, ay_prev, 3.8),
        (prog_it, po_it, ay_curr, 4.1),
        (prog_ce, po_ce, ay_curr, 4.2),
    ]:
        for po_code, po_obj in po_dict.items():
            po_num = int(po_code.replace("PO", ""))
            mean = max(3.2, min(4.7, base_mean + (0.2 if po_num <= 5 else -0.15)))
            for _ in range(15):
                db.add(
                    ProgramSurveyResponse(
                        programme_id=prog_obj.id,
                        academic_year_id=ay_obj.id,
                        po_id=po_obj.id,
                        rating=max(1, min(5, round(rng.gauss(mean, 0.7)))),
                    )
                )

    # 5. Student qualitative feedback entries
    feedback_samples = [
        (
            dbms,
            ay_curr,
            it_students[0],
            "ER modeling and SQL lab exercises were very practical and easy to follow.",
            "positive",
        ),
        (
            dbms,
            ay_curr,
            it_students[5],
            "Transaction serializability and 2PL examples felt rushed before the exam.",
            "negative",
        ),
        (
            dbms,
            ay_curr,
            it_students[12],
            "Need more worked numericals on precedence graphs and BCNF decomposition.",
            "negative",
        ),
        (
            dbms,
            ay_curr,
            it_students[19],
            "NoSQL comparison lecture was helpful for understanding real-world trade-offs.",
            "positive",
        ),
        (
            cn_subj,
            ay_curr,
            it_students[3],
            "Packet tracer demos clarified TCP/IP layering and subnetting well.",
            "positive",
        ),
        (
            cn_subj,
            ay_curr,
            it_students[11],
            "Routing algorithms needed an extra tutorial session on Dijkstra edge cases.",
            "neutral",
        ),
        (
            os_subj,
            ay_curr,
            it_students[7],
            "Scheduling Gantt chart problems and synchronization labs were well paced.",
            "positive",
        ),
        (
            ce_seeded[0][0],
            ay_curr,
            ce_students[2],
            "Formal grammar proofs are clear when paired with state diagrams.",
            "positive",
        ),
        (
            ce_seeded[1][0],
            ay_curr,
            ce_students[4],
            "Hands-on model evaluation notebooks helped link theory to metrics.",
            "positive",
        ),
    ]
    for f_subj, f_ay, f_stu, f_text, f_sent in feedback_samples:
        db.add(
            FeedbackEntry(
                subject_id=f_subj.id,
                academic_year_id=f_ay.id,
                student_id=f_stu.id,
                text=f_text,
                sentiment=f_sent,
                submitted_at=now - timedelta(days=rng.randint(1, 20)),
            )
        )

    # 6. Active planned remedial action on IT302 (CN) weak CO (if flagged)
    cn_run = db.execute(
        select(AttainmentRun).where(AttainmentRun.subject_id == cn_subj.id)
    ).scalar_one()
    cn_wf = db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == cn_run.id)).scalars().first()
    if cn_wf is not None:
        db.add(
            RemedialAction(
                weak_co_flag_id=cn_wf.id,
                subject_id=cn_subj.id,
                course_outcome_id=cn_wf.course_outcome_id,
                title="Routing Algorithms Problem-Solving Workshop",
                description=(
                    "Targeted practice session on shortest-path computation "
                    "and routing tables before end-term."
                ),
                type=RemedialType.targeted_assignment,
                source=RemedialSource.ai_suggested,
                status=RemedialStatus.planned,
                planned_date=date(2027, 1, 18),
                created_by=vivek.id,
            )
        )

    # 7. Generated report metadata rows (PDF & XLSX)
    db.add_all(
        [
            GeneratedReport(
                kind=ReportKind.subject,
                scope_id=os_subj.id,
                academic_year_id=ay_curr.id,
                file_path="/data/uploads/reports/IT303_OS_NBA_2026-27.pdf",
                format=ReportFormat.pdf,
                generated_by=vivek.id,
            ),
            GeneratedReport(
                kind=ReportKind.department_nba,
                scope_id=dept_it.id,
                academic_year_id=ay_curr.id,
                file_path="/data/uploads/reports/PICT_IT_Department_NBA_2026-27.xlsx",
                format=ReportFormat.xlsx,
                generated_by=hod_it.id,
            ),
            GeneratedReport(
                kind=ReportKind.institution_nba,
                scope_id=inst.id,
                academic_year_id=ay_curr.id,
                file_path="/data/uploads/reports/PICT_Institution_NBA_2026-27.pdf",
                format=ReportFormat.pdf,
                generated_by=admin.id,
            ),
        ]
    )

    # 8. Representative audit log entries across all roles
    audit_events = [
        (admin, "institution.create", "institution", inst.id, {"short_name": "PICT"}),
        (admin, "department.create", "department", dept_it.id, {"code": "IT"}),
        (admin, "department.create", "department", dept_ce.id, {"code": "CE"}),
        (admin, "invite.create", "invite", None, {"email": "hod.entc@pict.edu", "role": "hod"}),
        (
            hod_it,
            "invite.create",
            "invite",
            None,
            {"email": "pooja.ranade@pict.edu", "role": "teacher"},
        ),
        (
            hod_it,
            "subject.assign",
            "subject",
            dbms.id,
            {"code": "IT301", "teacher": "anita.joshi@pict.edu"},
        ),
        (
            anita,
            "upload.validate",
            "upload_batch",
            created_uploads["IT301_EndSem_Marks_Draft.xlsx"].id,
            {"rows": 60},
        ),
        (anita, "ai.co_quality.suggest", "subject", dbms.id, {"suggestions": 5, "mode": "mock"}),
        (vivek, "report.submit", "subject", cn_subj.id, {"code": "IT302", "status": "submitted"}),
        (hod_it, "report.approve", "subject", os_subj.id, {"code": "IT303", "status": "approved"}),
        (
            hod_ce,
            "report.approve",
            "subject",
            ce_seeded[0][0].id,
            {"code": "CE301", "status": "approved"},
        ),
    ]
    for actor, action, ent_type, ent_id, after_data in audit_events:
        write_audit_log(
            db,
            action=action,
            entity_type=ent_type,
            entity_id=ent_id,
            actor=actor,
            after=after_data,
        )

    # Recompute programme snapshots from approved reports
    recompute_programme_snapshots(db, programme=prog_it, academic_year_id=ay_prev.id)
    recompute_programme_snapshots(db, programme=prog_it, academic_year_id=ay_curr.id)
    recompute_programme_snapshots(db, programme=prog_ce, academic_year_id=ay_curr.id)

    write_audit_log(
        db,
        action="seed.complete",
        entity_type="institution",
        entity_id=inst.id,
        actor=admin,
        after={"departments": ["IT", "CE", "ENTC"], "primary_demo": "IT301"},
    )
    db.commit()
    return {"status": "seeded", "institution": inst.name}


def main() -> None:
    db = SessionLocal()
    try:
        print(seed_database(db))
    finally:
        db.close()


if __name__ == "__main__":
    main()
