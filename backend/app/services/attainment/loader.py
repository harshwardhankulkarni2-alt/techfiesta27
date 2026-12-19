"""Database loader & persistence adapter for the pure attainment engine."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assessments import (
    Assessment,
    AttendanceRecord,
    Question,
    QuestionCoMap,
    Student,
    StudentMark,
    SurveyResponse,
)
from app.models.attainment import (
    AttainmentRun,
    CoAttainmentResult,
    PoAttainmentResult,
    PsoAttainmentResult,
    WeakCoFlag,
)
from app.models.curriculum import (
    CoPoMapping,
    CoPsoMapping,
    CourseOutcome,
    Subject,
    SyllabusUnit,
    UnitCoLink,
)
from app.models.enums import Granularity, Severity, WeakCoStatus
from app.models.programme import AttainmentSetting, ProgramOutcome, ProgramSpecificOutcome
from app.models.uploads import TeachingMaterial
from app.services.attainment.config import (
    AssessmentItem,
    AttainmentSettingsInput,
    CoItem,
    EngineInputs,
    EngineResult,
    MarkRow,
    OutcomeItem,
    QuestionItem,
    SurveyRow,
)
from app.services.attainment.engine import compute_input_fingerprint
from app.services.attainment.gaps import build_probable_causes


def load_settings_for_department(db: Session, department_id: uuid.UUID) -> AttainmentSettingsInput:
    row = db.execute(
        select(AttainmentSetting).where(AttainmentSetting.department_id == department_id)
    ).scalar_one_or_none()
    if row is None:
        return AttainmentSettingsInput()
    return AttainmentSettingsInput(
        target_marks_pct=float(row.target_marks_pct),
        level3_min_pct=float(row.level3_min_pct),
        level2_min_pct=float(row.level2_min_pct),
        level1_min_pct=float(row.level1_min_pct),
        direct_weight=float(row.direct_weight),
        indirect_weight=float(row.indirect_weight),
        co_target_level=float(row.co_target_level),
        po_target_level=float(row.po_target_level),
        rollup_weighting=row.rollup_weighting.value,
    )


def load_engine_inputs(
    db: Session,
    *,
    subject: Subject,
    academic_year_id: uuid.UUID,
) -> tuple[EngineInputs, set[str]]:
    """Build pure EngineInputs from verified tables only.

    Returns (inputs, taught_co_ids).
    """
    cos = (
        db.execute(
            select(CourseOutcome)
            .where(
                CourseOutcome.subject_id == subject.id,
                CourseOutcome.academic_year_id == academic_year_id,
                CourseOutcome.is_current.is_(True),
            )
            .order_by(CourseOutcome.sort_order, CourseOutcome.code)
        )
        .scalars()
        .all()
    )
    co_ids = [c.id for c in cos]

    pos = (
        db.execute(
            select(ProgramOutcome)
            .where(ProgramOutcome.programme_id == subject.programme_id)
            .order_by(ProgramOutcome.sort_order, ProgramOutcome.code)
        )
        .scalars()
        .all()
    )
    psos = (
        db.execute(
            select(ProgramSpecificOutcome)
            .where(ProgramSpecificOutcome.programme_id == subject.programme_id)
            .order_by(ProgramSpecificOutcome.code)
        )
        .scalars()
        .all()
    )

    co_po_matrix: dict[str, dict[str, int]] = {}
    co_pso_matrix: dict[str, dict[str, int]] = {}
    if co_ids:
        for row in db.execute(
            select(CoPoMapping).where(CoPoMapping.course_outcome_id.in_(co_ids))
        ).scalars():
            co_po_matrix.setdefault(str(row.course_outcome_id), {})[str(row.po_id)] = row.strength
        for row in db.execute(
            select(CoPsoMapping).where(CoPsoMapping.course_outcome_id.in_(co_ids))
        ).scalars():
            co_pso_matrix.setdefault(str(row.course_outcome_id), {})[str(row.pso_id)] = row.strength

    assessments = (
        db.execute(
            select(Assessment)
            .where(
                Assessment.subject_id == subject.id,
                Assessment.academic_year_id == academic_year_id,
            )
            .order_by(Assessment.created_at)
        )
        .scalars()
        .all()
    )

    assess_items: list[AssessmentItem] = []
    mark_rows: list[MarkRow] = []
    if assessments:
        a_ids = [a.id for a in assessments]
        all_qs = (
            db.execute(
                select(Question)
                .where(Question.assessment_id.in_(a_ids))
                .order_by(Question.sort_order, Question.q_no)
            )
            .scalars()
            .all()
        )
        q_ids = [q.id for q in all_qs]
        q_weights: dict[uuid.UUID, dict[str, float]] = {}
        if q_ids:
            for link in db.execute(
                select(QuestionCoMap).where(QuestionCoMap.question_id.in_(q_ids))
            ).scalars():
                q_weights.setdefault(link.question_id, {})[str(link.course_outcome_id)] = float(
                    link.weight
                )
        qs_by_a: dict[uuid.UUID, list[QuestionItem]] = {}
        for q in all_qs:
            qs_by_a.setdefault(q.assessment_id, []).append(
                QuestionItem(
                    question_id=str(q.id),
                    assessment_id=str(q.assessment_id),
                    q_no=q.q_no,
                    max_marks=float(q.max_marks),
                    bloom_level=q.bloom_level,
                    co_weights=q_weights.get(q.id, {}),
                )
            )
        for a in assessments:
            assess_items.append(
                AssessmentItem(
                    assessment_id=str(a.id),
                    name=a.name,
                    type=a.type.value,
                    max_marks=float(a.max_marks),
                    weight=float(a.weight),
                    questions=qs_by_a.get(a.id, []),
                )
            )

        marks = (
            db.execute(select(StudentMark).where(StudentMark.assessment_id.in_(a_ids)))
            .scalars()
            .all()
        )
        stu_ids = {m.student_id for m in marks}
        roll_map: dict[uuid.UUID, str] = {}
        if stu_ids:
            roll_map = {
                s.id: s.roll_no
                for s in db.execute(select(Student).where(Student.id.in_(stu_ids))).scalars().all()
            }
        for m in marks:
            mark_rows.append(
                MarkRow(
                    assessment_id=str(m.assessment_id),
                    student_id=str(m.student_id),
                    roll_no=roll_map.get(m.student_id, ""),
                    question_id=str(m.question_id) if m.question_id else None,
                    marks_obtained=float(m.marks_obtained)
                    if m.marks_obtained is not None
                    else None,
                    is_absent=bool(m.is_absent),
                )
            )

    surveys = (
        db.execute(
            select(SurveyResponse).where(
                SurveyResponse.subject_id == subject.id,
                SurveyResponse.academic_year_id == academic_year_id,
            )
        )
        .scalars()
        .all()
    )
    survey_rows = [SurveyRow(co_id=str(s.course_outcome_id), rating=int(s.rating)) for s in surveys]

    attendance = {
        str(r.student_id): float(r.attendance_pct)
        for r in db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.subject_id == subject.id,
                AttendanceRecord.academic_year_id == academic_year_id,
            )
        ).scalars()
    }

    # Taught COs from syllabus unit links OR any teaching material uploaded for the subject
    taught_co_ids: set[str] = set()
    unit_ids = [
        u.id
        for u in db.execute(select(SyllabusUnit).where(SyllabusUnit.subject_id == subject.id))
        .scalars()
        .all()
    ]
    if unit_ids:
        for lnk in db.execute(
            select(UnitCoLink).where(UnitCoLink.syllabus_unit_id.in_(unit_ids))
        ).scalars():
            taught_co_ids.add(str(lnk.course_outcome_id))
    has_material = (
        db.execute(
            select(TeachingMaterial.id).where(TeachingMaterial.subject_id == subject.id).limit(1)
        ).scalar_one_or_none()
        is not None
    )
    if has_material and not taught_co_ids:
        taught_co_ids = {str(c.id) for c in cos}

    engine_inputs = EngineInputs(
        cos=[
            CoItem(
                co_id=str(c.id),
                code=c.code,
                statement=c.statement,
                bloom_level=c.bloom_level,
                target_level=float(c.target_level),
            )
            for c in cos
        ],
        pos=[OutcomeItem(outcome_id=str(p.id), code=p.code, title=p.title) for p in pos],
        psos=[OutcomeItem(outcome_id=str(p.id), code=p.code, title=p.title) for p in psos],
        co_po_matrix=co_po_matrix,
        co_pso_matrix=co_pso_matrix,
        assessments=assess_items,
        marks=mark_rows,
        surveys=survey_rows,
        attendance_by_student=attendance,
    )
    return engine_inputs, taught_co_ids


def persist_attainment_run(
    db: Session,
    *,
    subject: Subject,
    academic_year_id: uuid.UUID,
    division: str,
    run_by: uuid.UUID,
    inputs: EngineInputs,
    settings: AttainmentSettingsInput,
    result: EngineResult,
) -> AttainmentRun:
    fingerprint = compute_input_fingerprint(inputs, settings)
    run = AttainmentRun(
        subject_id=subject.id,
        academic_year_id=academic_year_id,
        division=division,
        run_by=run_by,
        settings_snapshot=settings.model_dump(mode="json"),
        input_fingerprint=fingerprint,
        engine_version=result.engine_version,
    )
    db.add(run)
    db.flush()

    for co_res in result.co_results:
        db.add(
            CoAttainmentResult(
                run_id=run.id,
                course_outcome_id=uuid.UUID(co_res.co_id),
                students_evaluated=co_res.students_evaluated,
                internal_pct_attained=(
                    Decimal(f"{co_res.internal_pct_attained:.2f}")
                    if co_res.internal_pct_attained is not None
                    else None
                ),
                internal_level=(
                    Decimal(f"{co_res.internal_level:.2f}")
                    if co_res.internal_level is not None
                    else None
                ),
                end_sem_pct_attained=(
                    Decimal(f"{co_res.end_sem_pct_attained:.2f}")
                    if co_res.end_sem_pct_attained is not None
                    else None
                ),
                end_sem_level=(
                    Decimal(f"{co_res.end_sem_level:.2f}")
                    if co_res.end_sem_level is not None
                    else None
                ),
                other_tools=co_res.other_tools,
                direct_level=(
                    Decimal(f"{co_res.direct_level:.2f}")
                    if co_res.direct_level is not None
                    else None
                ),
                indirect_level=(
                    Decimal(f"{co_res.indirect_level:.2f}")
                    if co_res.indirect_level is not None
                    else None
                ),
                final_level=(
                    Decimal(f"{co_res.final_level:.2f}") if co_res.final_level is not None else None
                ),
                target_level=Decimal(f"{co_res.target_level:.2f}"),
                is_weak=co_res.is_weak,
                severity=Severity(co_res.severity) if co_res.severity else None,
                granularity=Granularity(co_res.granularity),
            )
        )
        if co_res.is_weak and co_res.severity:
            causes = build_probable_causes(co_res.co_id, inputs, result)
            db.add(
                WeakCoFlag(
                    run_id=run.id,
                    course_outcome_id=uuid.UUID(co_res.co_id),
                    severity=Severity(co_res.severity),
                    gap=Decimal(f"{co_res.gap:.3f}"),
                    probable_causes=causes,
                    status=WeakCoStatus.open,
                )
            )

    for po_res in result.po_results:
        db.add(
            PoAttainmentResult(
                run_id=run.id,
                po_id=uuid.UUID(po_res.outcome_id),
                course_level=Decimal(f"{po_res.course_level:.3f}"),
                contributing_cos=po_res.contributing_cos,
            )
        )
    for pso_res in result.pso_results:
        db.add(
            PsoAttainmentResult(
                run_id=run.id,
                pso_id=uuid.UUID(pso_res.outcome_id),
                course_level=Decimal(f"{pso_res.course_level:.3f}"),
                contributing_cos=pso_res.contributing_cos,
            )
        )
    db.flush()
    return run
