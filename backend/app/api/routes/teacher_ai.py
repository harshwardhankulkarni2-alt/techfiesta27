"""Faculty Review Gate & AI analysis endpoints (docs/04 §4, 06 §5-7)."""

import threading
import time
import urllib.request
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_subject_access, require_teacher
from app.core.config import settings
from app.core.errors import AppError
from app.models.ai import AICache, AICall, AISuggestion
from app.models.assessments import Question, QuestionCoMap
from app.models.attainment import WeakCoFlag
from app.models.curriculum import (
    CoPoMapping,
    CoPsoMapping,
    CourseOutcome,
    Subject,
    SubjectAssignment,
)
from app.models.enums import (
    CoStatus,
    MappingSource,
    RemedialSource,
    RemedialStatus,
    RemedialType,
    ReviewStatus,
    SuggestionKind,
    ValidationSeverity,
)
from app.models.org import Institution, User
from app.models.programme import ProgramOutcome, ProgramSpecificOutcome
from app.models.remedial import RemedialAction
from app.models.uploads import ValidationError
from app.services.ai.tasks import run_analysis_tasks
from app.services.audit import write_audit_log

router = APIRouter(prefix="/teacher", tags=["teacher-ai"])


class AnalyzeRequest(BaseModel):
    tasks: list[str] = Field(min_length=1)
    assessment_id: uuid.UUID | None = None
    force_mode: Literal["live", "cache", "mock"] | None = None


class EditApproveRequest(BaseModel):
    final_payload: dict[str, Any]


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class BulkApproveRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)


def _current_year_id(db: Session, institution_id: uuid.UUID) -> uuid.UUID:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    return inst.current_academic_year_id


def _serialize_suggestion(s: AISuggestion) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "subject_id": str(s.subject_id),
        "kind": s.kind.value,
        "target_type": s.target_type,
        "target_id": str(s.target_id) if s.target_id else None,
        "payload": s.payload,
        "final_payload": s.final_payload,
        "confidence": float(s.confidence),
        "rationale": s.rationale,
        "source": s.source.value,
        "model": s.model,
        "prompt_version": s.prompt_version,
        "review_status": s.review_status.value,
        "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
        "batch_id": str(s.batch_id),
    }


def _compute_metrics(suggestions: list[AISuggestion]) -> dict[str, Any]:
    reviewed = [s for s in suggestions if s.review_status != ReviewStatus.pending]
    approved = sum(1 for s in reviewed if s.review_status == ReviewStatus.approved)
    edited = sum(1 for s in reviewed if s.review_status == ReviewStatus.edited)
    rejected = sum(1 for s in reviewed if s.review_status == ReviewStatus.rejected)
    total_reviewed = len(reviewed)

    def _band_rate(pred) -> float | None:
        subset = [s for s in reviewed if pred(float(s.confidence))]
        if not subset:
            return None
        return round(
            sum(1 for s in subset if s.review_status == ReviewStatus.approved) / len(subset), 3
        )

    mean_conf = (
        round(sum(float(s.confidence) for s in suggestions) / len(suggestions), 3)
        if suggestions
        else 0.0
    )
    return {
        "total": len(suggestions),
        "pending": len(suggestions) - total_reviewed,
        "approved": approved,
        "edited": edited,
        "rejected": rejected,
        "agreement_rate": round(approved / total_reviewed, 3) if total_reviewed else None,
        "edit_rate": round(edited / total_reviewed, 3) if total_reviewed else None,
        "rejection_rate": round(rejected / total_reviewed, 3) if total_reviewed else None,
        "mean_confidence": mean_conf,
        "estimated_minutes_saved": round(
            len(suggestions) * 0.5, 1
        ),  # 30s per decision (docs/06 §7)
        "calibration": {
            "high_gte_80": _band_rate(lambda c: c >= 0.80),
            "review_50_79": _band_rate(lambda c: 0.50 <= c < 0.80),
            "low_lt_50": _band_rate(lambda c: c < 0.50),
        },
    }


def _promote_suggestion(
    db: Session,
    *,
    suggestion: AISuggestion,
    payload: dict[str, Any],
    source: MappingSource,
    actor: User,
) -> None:
    """Promote an approved/edited AI suggestion into the Verified OBE DB."""
    now = datetime.now(UTC)

    if suggestion.kind == SuggestionKind.co_quality and suggestion.target_id:
        old_co = db.get(CourseOutcome, suggestion.target_id)
        if old_co is None or old_co.subject_id != suggestion.subject_id:
            return
        new_stmt = str(payload.get("rewrite") or old_co.statement).strip()
        try:
            new_bloom = int(payload.get("bloom_level") or old_co.bloom_level)
        except (TypeError, ValueError) as exc:
            raise AppError("INVALID_PAYLOAD", "bloom_level must be an integer 1–6.", 422) from exc
        new_verb = str(payload.get("bloom_verb") or old_co.bloom_verb).strip()

        # Version safely (Decision D2): keep old version, migrate mapping & question FKs
        if new_stmt != old_co.statement or new_bloom != old_co.bloom_level:
            old_co.is_current = False
            db.flush()
            new_co = CourseOutcome(
                subject_id=old_co.subject_id,
                academic_year_id=old_co.academic_year_id,
                code=old_co.code,
                statement=new_stmt,
                bloom_level=max(1, min(6, new_bloom)),
                bloom_verb=new_verb,
                target_level=old_co.target_level,
                sort_order=old_co.sort_order,
                version=old_co.version + 1,
                is_current=True,
                status=CoStatus.verified,
                approved_by=actor.id,
                approved_at=now,
            )
            db.add(new_co)
            db.flush()
            # Carry forward CO-PO, CO-PSO, and Question-CO links
            for m in db.execute(
                select(CoPoMapping).where(CoPoMapping.course_outcome_id == old_co.id)
            ).scalars():
                m.course_outcome_id = new_co.id
            for m in db.execute(
                select(CoPsoMapping).where(CoPsoMapping.course_outcome_id == old_co.id)
            ).scalars():
                m.course_outcome_id = new_co.id
            for qm in db.execute(
                select(QuestionCoMap).where(QuestionCoMap.course_outcome_id == old_co.id)
            ).scalars():
                qm.course_outcome_id = new_co.id
        else:
            old_co.status = CoStatus.verified
            old_co.approved_by = actor.id
            old_co.approved_at = now

    elif suggestion.kind == SuggestionKind.co_po_map and suggestion.target_id:
        co = db.get(CourseOutcome, suggestion.target_id)
        subj = db.get(Subject, suggestion.subject_id)
        if co is None or subj is None or co.subject_id != subj.id:
            return
        po_id_str = payload.get("target_id")
        try:
            strength = int(payload.get("strength", 0))
            po_id = uuid.UUID(str(po_id_str)) if po_id_str else None
        except (TypeError, ValueError) as exc:
            raise AppError("INVALID_PAYLOAD", "Invalid PO mapping payload.", 422) from exc
        if po_id is None or strength not in (1, 2, 3):
            return
        po = db.get(ProgramOutcome, po_id)
        if po is None or po.programme_id != subj.programme_id:
            raise AppError("INVALID_PO", "Program Outcome does not belong to this programme.", 400)
        existing = db.execute(
            select(CoPoMapping).where(
                CoPoMapping.course_outcome_id == co.id,
                CoPoMapping.po_id == po.id,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                CoPoMapping(
                    course_outcome_id=co.id,
                    po_id=po.id,
                    strength=strength,
                    source=source,
                    approved_by=actor.id,
                    approved_at=now,
                )
            )
        else:
            existing.strength = strength
            existing.source = source
            existing.approved_by = actor.id
            existing.approved_at = now

    elif suggestion.kind == SuggestionKind.co_pso_map and suggestion.target_id:
        co = db.get(CourseOutcome, suggestion.target_id)
        subj = db.get(Subject, suggestion.subject_id)
        if co is None or subj is None or co.subject_id != subj.id:
            return
        pso_id_str = payload.get("target_id")
        try:
            strength = int(payload.get("strength", 0))
            pso_id = uuid.UUID(str(pso_id_str)) if pso_id_str else None
        except (TypeError, ValueError) as exc:
            raise AppError("INVALID_PAYLOAD", "Invalid PSO mapping payload.", 422) from exc
        if pso_id is None or strength not in (1, 2, 3):
            return
        pso = db.get(ProgramSpecificOutcome, pso_id)
        if pso is None or pso.programme_id != subj.programme_id:
            raise AppError("INVALID_PSO", "PSO does not belong to this programme.", 400)
        existing = db.execute(
            select(CoPsoMapping).where(
                CoPsoMapping.course_outcome_id == co.id,
                CoPsoMapping.pso_id == pso.id,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                CoPsoMapping(
                    course_outcome_id=co.id,
                    pso_id=pso.id,
                    strength=strength,
                    source=source,
                    approved_by=actor.id,
                    approved_at=now,
                )
            )
        else:
            existing.strength = strength
            existing.source = source
            existing.approved_by = actor.id
            existing.approved_at = now

    elif suggestion.kind == SuggestionKind.question_co_map and suggestion.target_id:
        q = db.get(Question, suggestion.target_id)
        if q is None:
            return
        if payload.get("bloom_level"):
            q.bloom_level = max(1, min(6, int(payload["bloom_level"])))
        co_map = {
            c.code.upper(): c.id
            for c in db.execute(
                select(CourseOutcome).where(
                    CourseOutcome.subject_id == suggestion.subject_id,
                    CourseOutcome.is_current.is_(True),
                )
            ).scalars()
        }
        old_links = (
            db.execute(select(QuestionCoMap).where(QuestionCoMap.question_id == q.id))
            .scalars()
            .all()
        )
        for row in old_links:
            db.delete(row)
        db.flush()
        for item in payload.get("co_codes", []):
            code = str(item.get("co_code", "")).upper()
            if code in co_map:
                db.add(
                    QuestionCoMap(
                        question_id=q.id,
                        course_outcome_id=co_map[code],
                        weight=Decimal(str(item.get("weight", 1.0))),
                        source=source,
                        approved_by=actor.id,
                        approved_at=now,
                    )
                )

    elif suggestion.kind == SuggestionKind.remedial and suggestion.target_id:
        wf = db.get(WeakCoFlag, suggestion.target_id)
        if wf is None:
            return
        r_type_raw = str(payload.get("type", "remedial_session"))
        r_type = (
            RemedialType(r_type_raw)
            if r_type_raw in {m.value for m in RemedialType}
            else RemedialType.remedial_session
        )
        db.add(
            RemedialAction(
                weak_co_flag_id=wf.id,
                subject_id=suggestion.subject_id,
                course_outcome_id=wf.course_outcome_id,
                title=str(payload.get("title", "Remedial intervention"))[:200],
                description=str(payload.get("description", "")),
                type=r_type,
                source=RemedialSource.ai_suggested,
                status=RemedialStatus.planned,
                created_by=actor.id,
            )
        )


@router.post("/subjects/{subject_id}/ai/analyze")
def analyze_subject(
    subject_id: uuid.UUID,
    payload: AnalyzeRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    effective_force_mode = payload.force_mode
    if effective_force_mode == "live" and settings.ai_mode != "live":
        raise AppError(
            "AI_LIVE_DISABLED",
            "Live AI mode is disabled by server configuration.",
            403,
        )
    result = run_analysis_tasks(
        db,
        subject=subject,
        academic_year_id=ay_id,
        user_id=current_user.id,
        tasks=payload.tasks,
        assessment_id=payload.assessment_id,
        force_mode=effective_force_mode,
    )
    write_audit_log(
        db,
        action="ai.analyze",
        entity_type="subject",
        entity_id=subject.id,
        actor=current_user,
        after={
            "tasks": payload.tasks,
            "source": result["source"],
            "fallback_used": result["fallback_used"],
            "staged_count": len(result["suggestions"]),
        },
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {
        "batch_id": result["batch_id"],
        "source": result["source"],
        "fallback_used": result["fallback_used"],
        "rejected_items": result["rejected_items"],
        "suggestions": [_serialize_suggestion(s) for s in result["suggestions"]],
    }


@router.get("/subjects/{subject_id}/ai/suggestions")
def list_ai_suggestions(
    subject_id: uuid.UUID,
    kind: SuggestionKind | None = Query(default=None),
    status: ReviewStatus | None = Query(default=None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    all_rows = (
        db.execute(
            select(AISuggestion)
            .where(AISuggestion.subject_id == subject.id)
            .order_by(AISuggestion.created_at.desc())
        )
        .scalars()
        .all()
    )
    filtered = [
        s
        for s in all_rows
        if (kind is None or s.kind == kind) and (status is None or s.review_status == status)
    ]
    return {
        "items": [_serialize_suggestion(s) for s in filtered],
        "metrics": _compute_metrics(all_rows),
    }


_LIVE_CHECK_TTL_SECONDS = 30.0
_live_check_lock = threading.Lock()
_live_check_cache: tuple[float, bool] = (0.0, False)


def _is_gemini_live_available() -> bool:
    """Zero-token reachability check for Gemini API with a 30s in-memory TTL cache."""
    if settings.ai_mode != "live" or not settings.gemini_api_key:
        return False
    now = time.monotonic()
    with _live_check_lock:
        checked_at, cached_ok = _live_check_cache
        if checked_at > 0 and (now - checked_at) < _LIVE_CHECK_TTL_SECONDS:
            return cached_ok

    ok = False
    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
            headers={"x-goog-api-key": settings.gemini_api_key},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            ok = 200 <= resp.status < 300
    except Exception:
        ok = False

    with _live_check_lock:
        globals()["_live_check_cache"] = (time.monotonic(), ok)
    return ok


@router.get("/subjects/{subject_id}/ai/status")
def get_ai_status(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_subject_access(db, subject_id=subject_id, current_user=current_user)
    last_call = db.execute(
        select(AICall)
        .where(AICall.subject_id == subject_id)
        .order_by(AICall.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    cache_entries = db.execute(select(func.count(AICache.id))).scalar_one()
    live_available = _is_gemini_live_available()
    return {
        "mode": settings.ai_mode,
        "gemini_configured": bool(settings.gemini_api_key),
        "live_available": live_available,
        "last_source": last_call.source.value if last_call else settings.ai_mode,
        "last_error": last_call.error_message if (last_call and not last_call.success) else None,
        "cache_entries": cache_entries,
    }


@router.post("/ai/suggestions/{suggestion_id}/approve")
def approve_suggestion(
    suggestion_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sug = db.get(AISuggestion, suggestion_id)
    if sug is None:
        raise AppError("NOT_FOUND", "Suggestion not found.", 404)
    require_subject_access(db, subject_id=sug.subject_id, current_user=current_user)
    if sug.review_status != ReviewStatus.pending:
        raise AppError(
            "ALREADY_REVIEWED",
            f"Suggestion has already been {sug.review_status.value}.",
            409,
        )

    _promote_suggestion(
        db, suggestion=sug, payload=sug.payload, source=MappingSource.ai, actor=current_user
    )
    sug.review_status = ReviewStatus.approved
    sug.final_payload = sug.payload
    sug.reviewed_by = current_user.id
    sug.reviewed_at = datetime.now(UTC)

    write_audit_log(
        db,
        action="ai_suggestion.approve",
        entity_type="ai_suggestion",
        entity_id=sug.id,
        actor=current_user,
        after={"kind": sug.kind.value, "status": "approved"},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return _serialize_suggestion(sug)


@router.post("/ai/suggestions/{suggestion_id}/edit-approve")
def edit_approve_suggestion(
    suggestion_id: uuid.UUID,
    payload: EditApproveRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sug = db.get(AISuggestion, suggestion_id)
    if sug is None:
        raise AppError("NOT_FOUND", "Suggestion not found.", 404)
    require_subject_access(db, subject_id=sug.subject_id, current_user=current_user)
    if sug.review_status != ReviewStatus.pending:
        raise AppError(
            "ALREADY_REVIEWED",
            f"Suggestion has already been {sug.review_status.value}.",
            409,
        )

    _promote_suggestion(
        db,
        suggestion=sug,
        payload=payload.final_payload,
        source=MappingSource.ai_edited,
        actor=current_user,
    )
    sug.review_status = ReviewStatus.edited
    sug.final_payload = payload.final_payload
    sug.reviewed_by = current_user.id
    sug.reviewed_at = datetime.now(UTC)

    write_audit_log(
        db,
        action="ai_suggestion.edit_approve",
        entity_type="ai_suggestion",
        entity_id=sug.id,
        actor=current_user,
        before=sug.payload,
        after=payload.final_payload,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return _serialize_suggestion(sug)


@router.post("/ai/suggestions/{suggestion_id}/reject")
def reject_suggestion(
    suggestion_id: uuid.UUID,
    payload: RejectRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sug = db.get(AISuggestion, suggestion_id)
    if sug is None:
        raise AppError("NOT_FOUND", "Suggestion not found.", 404)
    require_subject_access(db, subject_id=sug.subject_id, current_user=current_user)

    sug.review_status = ReviewStatus.rejected
    sug.reviewed_by = current_user.id
    sug.reviewed_at = datetime.now(UTC)

    db.add(
        ValidationError(
            upload_batch_id=None,
            subject_id=sug.subject_id,
            row_ref=sug.target_type,
            field=sug.kind.value,
            error_code="ai_rejected",
            message=payload.reason or f"Rejected AI {sug.kind.value} suggestion.",
            severity=ValidationSeverity.warning,
            resolved=True,
            resolved_by=current_user.id,
            resolved_at=datetime.now(UTC),
        )
    )
    write_audit_log(
        db,
        action="ai_suggestion.reject",
        entity_type="ai_suggestion",
        entity_id=sug.id,
        actor=current_user,
        after={"kind": sug.kind.value, "reason": payload.reason},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return _serialize_suggestion(sug)


@router.post("/ai/suggestions/bulk-approve")
def bulk_approve_suggestions(
    payload: BulkApproveRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    approved_ids: list[str] = []
    skipped_low_conf: list[str] = []
    now = datetime.now(UTC)

    for sid in payload.ids:
        sug = db.get(AISuggestion, sid)
        if sug is None:
            continue
        require_subject_access(db, subject_id=sug.subject_id, current_user=current_user)
        if float(sug.confidence) < 0.80:
            skipped_low_conf.append(str(sug.id))
            continue
        if sug.review_status != ReviewStatus.pending:
            continue
        _promote_suggestion(
            db, suggestion=sug, payload=sug.payload, source=MappingSource.ai, actor=current_user
        )
        sug.review_status = ReviewStatus.approved
        sug.final_payload = sug.payload
        sug.reviewed_by = current_user.id
        sug.reviewed_at = now
        approved_ids.append(str(sug.id))

    if not approved_ids and skipped_low_conf:
        raise AppError(
            "CONFIDENCE_TOO_LOW",
            "Bulk approve is allowed only for suggestions with confidence >= 0.80.",
            400,
        )

    write_audit_log(
        db,
        action="ai_suggestion.bulk_approve",
        entity_type="ai_suggestion",
        actor=current_user,
        after={"approved_count": len(approved_ids), "skipped_low_conf": len(skipped_low_conf)},
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return {"approved_ids": approved_ids, "skipped_low_confidence": skipped_low_conf}


@router.get("/review-queue")
def cross_subject_review_queue(
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assigned_subjects = (
        db.execute(
            select(Subject)
            .join(SubjectAssignment, SubjectAssignment.subject_id == Subject.id)
            .where(SubjectAssignment.teacher_user_id == current_user.id)
            .distinct()
        )
        .scalars()
        .all()
    )
    if not assigned_subjects:
        return []
    subj_map = {s.id: s for s in assigned_subjects}
    pending = (
        db.execute(
            select(AISuggestion)
            .where(
                AISuggestion.subject_id.in_(list(subj_map.keys())),
                AISuggestion.review_status == ReviewStatus.pending,
            )
            .order_by(AISuggestion.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        {
            **_serialize_suggestion(s),
            "subject_code": subj_map[s.subject_id].code,
            "subject_name": subj_map[s.subject_id].name,
        }
        for s in pending
    ]
