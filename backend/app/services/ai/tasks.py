"""AI analysis task orchestrator: builds anonymized inputs & stages ai_suggestions."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai import AISuggestion
from app.models.assessments import Assessment, Question
from app.models.attainment import AttainmentRun, WeakCoFlag
from app.models.curriculum import CourseOutcome, Subject
from app.models.enums import AISource, ReviewStatus, SuggestionKind
from app.models.programme import ProgramOutcome, ProgramSpecificOutcome
from app.services.ai.client import check_ai_rate_limit, invoke_ai_task
from app.services.ai.schemas import (
    PROMPT_VERSION,
    CoPoMapOutput,
    CoQualityOutput,
    CoverageOutput,
    QuestionCoMapOutput,
    RemedialOutput,
    TeachingOutput,
    validate_and_filter_co_po_map,
    validate_and_filter_co_quality,
    validate_and_filter_question_map,
)
from app.services.attainment.engine import compute
from app.services.attainment.gaps import analyze_gaps
from app.services.attainment.loader import load_engine_inputs, load_settings_for_department


def _stage_suggestion(
    db: Session,
    *,
    subject_id: uuid.UUID,
    kind: SuggestionKind,
    target_type: str,
    target_id: uuid.UUID | None,
    payload: dict[str, Any],
    confidence: float,
    rationale: str,
    source: AISource,
    model: str,
    batch_id: uuid.UUID,
) -> AISuggestion:
    row = AISuggestion(
        subject_id=subject_id,
        kind=kind,
        target_type=target_type,
        target_id=target_id,
        payload=payload,
        confidence=Decimal(f"{max(0.0, min(1.0, confidence)):.2f}"),
        rationale=rationale,
        source=source,
        model=model,
        prompt_version=PROMPT_VERSION,
        review_status=ReviewStatus.pending,
        batch_id=batch_id,
    )
    db.add(row)
    return row


def run_analysis_tasks(
    db: Session,
    *,
    subject: Subject,
    academic_year_id: uuid.UUID,
    user_id: uuid.UUID,
    tasks: list[str],
    assessment_id: uuid.UUID | None = None,
    force_mode: str | None = None,
) -> dict[str, Any]:
    check_ai_rate_limit(db, user_id)

    batch_id = uuid.uuid4()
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
    co_by_code = {c.code.upper(): c for c in cos}
    co_list_payload = [
        {"code": c.code, "statement": c.statement, "bloom_level": c.bloom_level} for c in cos
    ]

    pos = (
        db.execute(
            select(ProgramOutcome)
            .where(ProgramOutcome.programme_id == subject.programme_id)
            .order_by(ProgramOutcome.sort_order)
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
    po_by_code = {p.code.upper(): p for p in pos}
    pso_by_code = {p.code.upper(): p for p in psos}

    created_suggestions: list[AISuggestion] = []
    rejected_notes: list[str] = []
    used_sources: list[AISource] = []
    any_fallback = False

    for task in tasks:
        if task == "co_quality" and cos:
            payload = {"subject": subject.name, "cos": co_list_payload}
            model_out, source, fb, model_name, _ = invoke_ai_task(
                db,
                task="co_quality",
                input_payload=payload,
                user_id=user_id,
                subject_id=subject.id,
                force_mode=force_mode,
            )
            used_sources.append(source)
            any_fallback = any_fallback or fb
            assert isinstance(model_out, CoQualityOutput)
            valid_items, rejected = validate_and_filter_co_quality(
                model_out, valid_co_codes=set(co_by_code)
            )
            rejected_notes.extend(rejected)
            for item in valid_items:
                co = co_by_code[item.co_code]
                created_suggestions.append(
                    _stage_suggestion(
                        db,
                        subject_id=subject.id,
                        kind=SuggestionKind.co_quality,
                        target_type="course_outcome",
                        target_id=co.id,
                        payload=item.model_dump(),
                        confidence=item.confidence,
                        rationale=item.rationale,
                        source=source,
                        model=model_name,
                        batch_id=batch_id,
                    )
                )

        elif task == "co_po_map" and cos:
            payload = {
                "subject": subject.name,
                "cos": co_list_payload,
                "pos": [{"code": p.code, "description": p.description} for p in pos],
                "psos": [{"code": p.code, "description": p.description} for p in psos],
            }
            model_out, source, fb, model_name, _ = invoke_ai_task(
                db,
                task="co_po_map",
                input_payload=payload,
                user_id=user_id,
                subject_id=subject.id,
                force_mode=force_mode,
            )
            used_sources.append(source)
            any_fallback = any_fallback or fb
            assert isinstance(model_out, CoPoMapOutput)
            valid_targets = set(po_by_code) | set(pso_by_code)
            groups, rejected = validate_and_filter_co_po_map(
                model_out, valid_co_codes=set(co_by_code), valid_target_codes=valid_targets
            )
            rejected_notes.extend(rejected)
            for grp in groups:
                co = co_by_code[grp.co_code]
                for m in grp.mappings:
                    is_pso = m.target in pso_by_code
                    created_suggestions.append(
                        _stage_suggestion(
                            db,
                            subject_id=subject.id,
                            kind=SuggestionKind.co_pso_map if is_pso else SuggestionKind.co_po_map,
                            target_type="co_pso_pair" if is_pso else "co_po_pair",
                            target_id=co.id,
                            payload={
                                "co_code": grp.co_code,
                                "target": m.target,
                                "strength": m.strength,
                                "target_id": str(
                                    pso_by_code[m.target].id if is_pso else po_by_code[m.target].id
                                ),
                            },
                            confidence=m.confidence,
                            rationale=m.rationale,
                            source=source,
                            model=model_name,
                            batch_id=batch_id,
                        )
                    )

        elif task == "question_co_map" and cos:
            q_stmt = (
                select(Question)
                .join(Assessment, Assessment.id == Question.assessment_id)
                .where(
                    Assessment.subject_id == subject.id,
                    Assessment.academic_year_id == academic_year_id,
                )
            )
            if assessment_id is not None:
                q_stmt = q_stmt.where(Question.assessment_id == assessment_id)
            questions = db.execute(q_stmt.order_by(Question.sort_order)).scalars().all()
            if not questions:
                continue
            q_by_no = {q.q_no: q for q in questions}
            payload = {
                "subject": subject.name,
                "cos": co_list_payload,
                "questions": [
                    {"q_no": q.q_no, "text": q.text, "max_marks": float(q.max_marks)}
                    for q in questions
                ],
            }
            model_out, source, fb, model_name, _ = invoke_ai_task(
                db,
                task="question_co_map",
                input_payload=payload,
                user_id=user_id,
                subject_id=subject.id,
                force_mode=force_mode,
            )
            used_sources.append(source)
            any_fallback = any_fallback or fb
            assert isinstance(model_out, QuestionCoMapOutput)
            valid_items, rejected = validate_and_filter_question_map(
                model_out, valid_q_nos=set(q_by_no), valid_co_codes=set(co_by_code)
            )
            rejected_notes.extend(rejected)
            for item in valid_items:
                q = q_by_no[item.q_no]
                created_suggestions.append(
                    _stage_suggestion(
                        db,
                        subject_id=subject.id,
                        kind=SuggestionKind.question_co_map,
                        target_type="question",
                        target_id=q.id,
                        payload={
                            "q_no": item.q_no,
                            "co_codes": [c.model_dump() for c in item.co_codes],
                            "bloom_level": item.bloom_level,
                        },
                        confidence=item.confidence,
                        rationale=item.rationale,
                        source=source,
                        model=model_name,
                        batch_id=batch_id,
                    )
                )

        elif task in {"coverage", "teaching"} and cos:
            settings_in = load_settings_for_department(db, subject.department_id)
            eng_in, taught_ids = load_engine_inputs(
                db, subject=subject, academic_year_id=academic_year_id
            )
            eng_res = compute(eng_in, settings_in)
            gaps = analyze_gaps(eng_in, eng_res, taught_co_ids=taught_ids)
            payload = {"subject": subject.name, "cos": co_list_payload, "gaps": gaps}
            model_out, source, fb, model_name, _ = invoke_ai_task(
                db,
                task=task,
                input_payload=payload,
                user_id=user_id,
                subject_id=subject.id,
                force_mode=force_mode,
            )
            used_sources.append(source)
            any_fallback = any_fallback or fb
            if task == "coverage":
                assert isinstance(model_out, CoverageOutput)
                created_suggestions.append(
                    _stage_suggestion(
                        db,
                        subject_id=subject.id,
                        kind=SuggestionKind.coverage,
                        target_type="subject",
                        target_id=subject.id,
                        payload=model_out.model_dump(),
                        confidence=0.82,
                        rationale=model_out.summary,
                        source=source,
                        model=model_name,
                        batch_id=batch_id,
                    )
                )
            else:
                assert isinstance(model_out, TeachingOutput)
                for item in model_out.items:
                    co = co_by_code.get(item.co_code.upper())
                    created_suggestions.append(
                        _stage_suggestion(
                            db,
                            subject_id=subject.id,
                            kind=SuggestionKind.teaching,
                            target_type="course_outcome",
                            target_id=co.id if co else subject.id,
                            payload=item.model_dump(),
                            confidence=item.confidence,
                            rationale=item.rationale,
                            source=source,
                            model=model_name,
                            batch_id=batch_id,
                        )
                    )

        elif task == "remedial":
            latest_run = db.execute(
                select(AttainmentRun)
                .where(
                    AttainmentRun.subject_id == subject.id,
                    AttainmentRun.academic_year_id == academic_year_id,
                )
                .order_by(AttainmentRun.run_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if latest_run is None:
                continue
            weak_flags = (
                db.execute(select(WeakCoFlag).where(WeakCoFlag.run_id == latest_run.id))
                .scalars()
                .all()
            )
            co_by_id = {c.id: c for c in cos}
            for wf in weak_flags:
                co = co_by_id.get(wf.course_outcome_id)
                if co is None:
                    continue
                payload = {
                    "subject": subject.name,
                    "co_code": co.code,
                    "co_statement": co.statement,
                    "bloom_level": co.bloom_level,
                    "gap": float(wf.gap),
                    "severity": wf.severity.value,
                    "probable_causes": wf.probable_causes,
                }
                model_out, source, fb, model_name, _ = invoke_ai_task(
                    db,
                    task="remedial",
                    input_payload=payload,
                    user_id=user_id,
                    subject_id=subject.id,
                    force_mode=force_mode,
                )
                assert isinstance(model_out, RemedialOutput)
                if not model_out.interventions:
                    model_out, source, fb, model_name, _ = invoke_ai_task(
                        db,
                        task="remedial",
                        input_payload=payload,
                        user_id=user_id,
                        subject_id=subject.id,
                        force_mode="mock",
                    )
                    fb = True
                    assert isinstance(model_out, RemedialOutput)
                used_sources.append(source)
                any_fallback = any_fallback or fb
                for intv in model_out.interventions:
                    created_suggestions.append(
                        _stage_suggestion(
                            db,
                            subject_id=subject.id,
                            kind=SuggestionKind.remedial,
                            target_type="weak_co_flag",
                            target_id=wf.id,
                            payload={**intv.model_dump(), "co_code": co.code},
                            confidence=intv.confidence,
                            rationale=intv.expected_impact,
                            source=source,
                            model=model_name,
                            batch_id=batch_id,
                        )
                    )

    db.flush()
    primary_source = used_sources[0].value if used_sources else "mock"
    return {
        "batch_id": str(batch_id),
        "source": primary_source,
        "fallback_used": any_fallback,
        "rejected_items": rejected_notes,
        "suggestions": created_suggestions,
    }
