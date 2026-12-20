import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_subject_access, require_teacher
from app.core.constants import BLOOMS_LEVELS
from app.core.errors import AppError
from app.models.assessments import (
    Assessment,
    AttendanceRecord,
    Enrollment,
    FeedbackEntry,
    Question,
    QuestionCoMap,
    Student,
    StudentMark,
    SurveyResponse,
)
from app.models.audit import AuditLog
from app.models.curriculum import (
    CourseOutcome,
    Subject,
    SubjectAssignment,
    SyllabusUnit,
    UnitCoLink,
)
from app.models.enums import (
    AssessmentStatus,
    CoStatus,
    MappingSource,
    UploadKind,
    UploadStatus,
    ValidationSeverity,
)
from app.models.org import Department, Institution, User
from app.models.programme import AttainmentSetting
from app.models.uploads import TeachingMaterial, UploadBatch, ValidationError
from app.schemas.teacher import (
    AssessmentCreateRequest,
    AssessmentResponse,
    AssessmentUpdateRequest,
    CoCreateRequest,
    CoResponse,
    CoUpdateRequest,
    QuestionInput,
    QuestionResponse,
    SyllabusUnitInput,
    SyllabusUnitResponse,
    UploadBatchResponse,
    ValidationErrorResponse,
)
from app.services.audit import write_audit_log
from app.services.parsing.excel import (
    load_tabular,
    parse_attendance_file,
    parse_cos_file,
    parse_marks_file,
    parse_questions_file,
    parse_roster_file,
    parse_survey_file,
)
from app.services.parsing.ocr import ocr_image_bytes
from app.services.parsing.pdf import extract_pdf_text, parse_questions_from_text
from app.services.parsing.pptx import extract_pptx_content
from app.services.parsing.storage import delete_stored_file, read_and_store_upload
from app.services.parsing.validators import ValidationIssue

router = APIRouter(prefix="/teacher", tags=["teacher"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _current_year_id(db: Session, institution_id: uuid.UUID) -> uuid.UUID:
    inst = db.get(Institution, institution_id)
    if inst is None or inst.current_academic_year_id is None:
        raise AppError("NO_ACADEMIC_YEAR", "No current academic year configured.", 400)
    return inst.current_academic_year_id


def _default_bloom_verb(level: int) -> str:
    for item in BLOOMS_LEVELS:
        if item["level"] == level:
            return item["verbs"][0]
    return "apply"


def _persist_issues(
    db: Session,
    *,
    batch: UploadBatch,
    issues: list[ValidationIssue],
) -> list[ValidationError]:
    rows: list[ValidationError] = []
    for issue in issues:
        err = ValidationError(
            upload_batch_id=batch.id,
            subject_id=batch.subject_id,
            row_ref=issue.row_ref,
            field=issue.field,
            error_code=issue.error_code,
            message=issue.message,
            severity=issue.severity,
            resolved=False,
        )
        db.add(err)
        rows.append(err)
    batch.error_count = sum(1 for i in issues if i.severity == ValidationSeverity.error)
    db.flush()
    return rows


def _serialize_batch(batch: UploadBatch, errors: list[ValidationError], dup: bool = False):
    return UploadBatchResponse(
        id=batch.id,
        subject_id=batch.subject_id,
        kind=batch.kind,
        original_filename=batch.original_filename,
        size_bytes=batch.size_bytes,
        status=batch.status,
        parsed_summary=batch.parsed_summary,
        error_count=batch.error_count,
        created_at=batch.created_at,
        validation_errors=[ValidationErrorResponse.model_validate(e) for e in errors],
        duplicate_warning=dup,
    )


def _apply_roster_rows(
    db: Session,
    *,
    subject: Subject,
    academic_year_id: uuid.UUID,
    rows: list[dict],
) -> int:
    count = 0
    dept = db.get(Department, subject.department_id)
    if dept is None:
        return 0
    for row in rows:
        student_row = db.execute(
            select(Student).where(
                Student.institution_id == dept.institution_id,
                Student.roll_no == row["roll_no"],
            )
        ).scalar_one_or_none()
        if student_row is None:
            student_row = Student(
                institution_id=dept.institution_id,
                roll_no=row["roll_no"],
                pseudonym_name=row["pseudonym_name"],
                department_id=subject.department_id,
                programme_id=subject.programme_id,
                year_of_study=row["year_of_study"],
                division=row["division"],
                admission_year=row["admission_year"],
            )
            db.add(student_row)
            db.flush()
        else:
            student_row.pseudonym_name = row["pseudonym_name"]
            student_row.division = row["division"]

        enrolled = db.execute(
            select(Enrollment).where(
                Enrollment.student_id == student_row.id,
                Enrollment.subject_id == subject.id,
                Enrollment.academic_year_id == academic_year_id,
            )
        ).scalar_one_or_none()
        if enrolled is None:
            db.add(
                Enrollment(
                    student_id=student_row.id,
                    subject_id=subject.id,
                    academic_year_id=academic_year_id,
                    division=row["division"],
                )
            )
        count += 1
    return count


# ── Subjects & Workspace ──
@router.get("/subjects")
def list_my_subjects(
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = (
        select(Subject)
        .join(SubjectAssignment, SubjectAssignment.subject_id == Subject.id)
        .where(SubjectAssignment.teacher_user_id == current_user.id)
        .distinct()
        .order_by(Subject.code)
    )
    subjects = db.execute(stmt).scalars().all()
    return [
        {
            "id": str(s.id),
            "code": s.code,
            "name": s.name,
            "semester": s.semester,
            "credits": float(s.credits),
        }
        for s in subjects
    ]


@router.get("/subjects/{subject_id}/workspace")
def get_subject_workspace(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    co_count = db.execute(
        select(func.count(CourseOutcome.id)).where(
            CourseOutcome.subject_id == subject.id,
            CourseOutcome.academic_year_id == ay_id,
            CourseOutcome.is_current.is_(True),
        )
    ).scalar_one()
    enrolled_count = db.execute(
        select(func.count(Enrollment.id)).where(
            Enrollment.subject_id == subject.id,
            Enrollment.academic_year_id == ay_id,
        )
    ).scalar_one()
    assessment_count = db.execute(
        select(func.count(Assessment.id)).where(
            Assessment.subject_id == subject.id,
            Assessment.academic_year_id == ay_id,
        )
    ).scalar_one()
    material_count = db.execute(
        select(func.count(TeachingMaterial.id)).where(TeachingMaterial.subject_id == subject.id)
    ).scalar_one()
    return {
        "subject": {
            "id": str(subject.id),
            "code": subject.code,
            "name": subject.name,
            "semester": subject.semester,
            "credits": float(subject.credits),
        },
        "counts": {
            "course_outcomes": co_count,
            "students_enrolled": enrolled_count,
            "assessments": assessment_count,
            "teaching_materials": material_count,
        },
    }


# ── Syllabus Units & COs ──
@router.put("/subjects/{subject_id}/syllabus-units", response_model=list[SyllabusUnitResponse])
def replace_syllabus_units(
    subject_id: uuid.UUID,
    units: list[SyllabusUnitInput],
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[SyllabusUnitResponse]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    existing = (
        db.execute(select(SyllabusUnit).where(SyllabusUnit.subject_id == subject.id))
        .scalars()
        .all()
    )
    for row in existing:
        db.delete(row)
    db.flush()

    valid_co_ids = set(
        db.execute(
            select(CourseOutcome.id).where(
                CourseOutcome.subject_id == subject.id, CourseOutcome.is_current.is_(True)
            )
        )
        .scalars()
        .all()
    )
    created: list[SyllabusUnitResponse] = []
    for item in units:
        unit = SyllabusUnit(
            subject_id=subject.id,
            unit_no=item.unit_no,
            title=item.title.strip(),
            topics=item.topics.strip(),
            hours=item.hours,
        )
        db.add(unit)
        db.flush()
        linked_ids: list[uuid.UUID] = []
        for co_id in item.co_ids:
            if co_id in valid_co_ids:
                db.add(UnitCoLink(syllabus_unit_id=unit.id, course_outcome_id=co_id))
                linked_ids.append(co_id)
        created.append(
            SyllabusUnitResponse(
                id=unit.id,
                unit_no=unit.unit_no,
                title=unit.title,
                topics=unit.topics,
                hours=unit.hours,
                co_ids=linked_ids,
            )
        )

    write_audit_log(
        db,
        action="syllabus.update",
        entity_type="subject",
        entity_id=subject.id,
        actor=current_user,
        after={"units_count": len(created)},
        ip=_client_ip(request),
    )
    db.commit()
    return created


@router.get("/subjects/{subject_id}/cos", response_model=list[CoResponse])
def list_cos(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[CoResponse]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    cos = (
        db.execute(
            select(CourseOutcome)
            .where(
                CourseOutcome.subject_id == subject.id,
                CourseOutcome.academic_year_id == ay_id,
                CourseOutcome.is_current.is_(True),
            )
            .order_by(CourseOutcome.sort_order, CourseOutcome.code)
        )
        .scalars()
        .all()
    )
    return [CoResponse.model_validate(c) for c in cos]


@router.post("/subjects/{subject_id}/cos", response_model=CoResponse, status_code=201)
def create_co(
    subject_id: uuid.UUID,
    payload: CoCreateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> CoResponse:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    code = payload.code.strip().upper()
    existing = db.execute(
        select(CourseOutcome).where(
            CourseOutcome.subject_id == subject.id,
            CourseOutcome.academic_year_id == ay_id,
            CourseOutcome.code == code,
            CourseOutcome.is_current.is_(True),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("CO_EXISTS", f"{code} already exists for this subject.", 409)

    settings_row = db.execute(
        select(AttainmentSetting).where(AttainmentSetting.department_id == subject.department_id)
    ).scalar_one_or_none()
    target = settings_row.co_target_level if settings_row else Decimal("2.00")
    max_order = db.execute(
        select(func.coalesce(func.max(CourseOutcome.sort_order), 0)).where(
            CourseOutcome.subject_id == subject.id, CourseOutcome.academic_year_id == ay_id
        )
    ).scalar_one()

    co = CourseOutcome(
        subject_id=subject.id,
        academic_year_id=ay_id,
        code=code,
        statement=payload.statement.strip(),
        bloom_level=payload.bloom_level,
        bloom_verb=payload.bloom_verb.strip()
        if payload.bloom_verb
        else _default_bloom_verb(payload.bloom_level),
        target_level=target,
        sort_order=max_order + 1,
        version=1,
        is_current=True,
        status=CoStatus.draft,
    )
    db.add(co)
    db.flush()
    write_audit_log(
        db,
        action="co.create",
        entity_type="course_outcome",
        entity_id=co.id,
        actor=current_user,
        after={"code": co.code, "statement": co.statement},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(co)
    return CoResponse.model_validate(co)


@router.patch("/subjects/{subject_id}/cos/{co_id}", response_model=CoResponse)
def update_co(
    subject_id: uuid.UUID,
    co_id: uuid.UUID,
    payload: CoUpdateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> CoResponse:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    co = db.get(CourseOutcome, co_id)
    if co is None or co.subject_id != subject.id:
        raise AppError("NOT_FOUND", "Course outcome not found.", 404)
    before = {"statement": co.statement, "bloom_level": co.bloom_level}
    if payload.statement is not None:
        co.statement = payload.statement.strip()
    if payload.bloom_level is not None:
        co.bloom_level = payload.bloom_level
    if payload.bloom_verb is not None:
        co.bloom_verb = payload.bloom_verb.strip()
    write_audit_log(
        db,
        action="co.update",
        entity_type="course_outcome",
        entity_id=co.id,
        actor=current_user,
        before=before,
        after={"statement": co.statement, "bloom_level": co.bloom_level},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(co)
    return CoResponse.model_validate(co)


@router.delete("/subjects/{subject_id}/cos/{co_id}", status_code=204)
def delete_co(
    subject_id: uuid.UUID,
    co_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> None:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    co = db.get(CourseOutcome, co_id)
    if co is None or co.subject_id != subject.id:
        raise AppError("NOT_FOUND", "Course outcome not found.", 404)
    write_audit_log(
        db,
        action="co.delete",
        entity_type="course_outcome",
        entity_id=co.id,
        actor=current_user,
        before={"code": co.code},
        ip=_client_ip(request),
    )
    db.delete(co)
    db.commit()


# ── Uploads & Validation Error Log ──
@router.post("/subjects/{subject_id}/uploads", response_model=UploadBatchResponse, status_code=201)
def upload_subject_file(
    subject_id: uuid.UUID,
    request: Request,
    kind: UploadKind = Form(...),
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    unit_no: int | None = Form(default=None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> UploadBatchResponse:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    original, stored_path, sha256, size_bytes, mime, raw_bytes = read_and_store_upload(file)

    dup = (
        db.execute(
            select(UploadBatch.id)
            .where(
                UploadBatch.subject_id == subject.id,
                UploadBatch.kind == kind,
                UploadBatch.sha256 == sha256,
            )
            .limit(1)
        ).scalar_one_or_none()
        is not None
    )

    batch = UploadBatch(
        subject_id=subject.id,
        academic_year_id=ay_id,
        uploaded_by=current_user.id,
        kind=kind,
        original_filename=original,
        stored_path=stored_path,
        sha256=sha256,
        mime=mime,
        size_bytes=size_bytes,
        status=UploadStatus.uploaded,
    )
    db.add(batch)
    db.flush()

    issues: list[ValidationIssue] = []
    if dup:
        issues.append(
            ValidationIssue(
                row_ref="file",
                field="sha256",
                error_code="DUPLICATE_FILE",
                message="An identical file was already uploaded earlier for this subject.",
                severity=ValidationSeverity.warning,
            )
        )

    ext = Path(original).suffix.lower()
    summary: dict = {"filename": original}

    if kind == UploadKind.teaching_material:
        if ext == ".pptx":
            info = extract_pptx_content(stored_path)
            mat = TeachingMaterial(
                subject_id=subject.id,
                upload_batch_id=batch.id,
                title=(title or Path(original).stem).strip(),
                unit_no=unit_no,
                extracted_text=info["extracted_text"],
                slide_count=info["slide_count"],
            )
            db.add(mat)
            summary = {"slide_count": info["slide_count"], "chars": len(info["extracted_text"])}
            batch.status = UploadStatus.validated
        elif ext == ".pdf":
            info = extract_pdf_text(stored_path)
            mat = TeachingMaterial(
                subject_id=subject.id,
                upload_batch_id=batch.id,
                title=(title or Path(original).stem).strip(),
                unit_no=unit_no,
                extracted_text=info["text"],
                slide_count=info["page_count"],
            )
            db.add(mat)
            summary = {
                "page_count": info["page_count"],
                "used_ocr": info["used_ocr"],
                "chars": len(info["text"]),
            }
            if info["warning"]:
                issues.append(
                    ValidationIssue(
                        "document",
                        "LOW_TEXT_EXTRACT",
                        info["warning"],
                        severity=ValidationSeverity.warning,
                    )
                )
            batch.status = UploadStatus.validated
        else:
            issues.append(
                ValidationIssue(
                    "file",
                    "INVALID_MATERIAL_FORMAT",
                    "Teaching material must be .pptx or .pdf.",
                )
            )
            batch.status = UploadStatus.failed

    elif kind == UploadKind.question_paper:
        if ext == ".pdf":
            info = extract_pdf_text(stored_path)
            parsed_qs = parse_questions_from_text(info["text"])
            summary = {
                "page_count": info["page_count"],
                "used_ocr": info["used_ocr"],
                "questions_found": len(parsed_qs),
                "questions": parsed_qs,
                "manual_editor_recommended": len(parsed_qs) == 0,
            }
            if info["warning"] or len(parsed_qs) == 0:
                issues.append(
                    ValidationIssue(
                        "document",
                        "OCR_OR_PARSE_WARNING",
                        info["warning"]
                        or "No questions matched automatic patterns; use the manual editor.",
                        severity=ValidationSeverity.warning,
                    )
                )
            batch.status = UploadStatus.parsed
        elif ext in {".png", ".jpg", ".jpeg"}:
            text, warn = ocr_image_bytes(raw_bytes)
            parsed_qs = parse_questions_from_text(text)
            summary = {
                "used_ocr": True,
                "questions_found": len(parsed_qs),
                "questions": parsed_qs,
                "manual_editor_recommended": len(parsed_qs) == 0,
            }
            if warn or len(parsed_qs) == 0:
                issues.append(
                    ValidationIssue(
                        "image",
                        "OCR_OR_PARSE_WARNING",
                        warn or "No questions matched OCR output; use the manual editor.",
                        severity=ValidationSeverity.warning,
                    )
                )
            batch.status = UploadStatus.parsed
        elif ext in {".xlsx", ".csv"}:
            parsed = parse_questions_file(raw_bytes, original)
            issues.extend(parsed.issues)
            summary = {**parsed.summary, "questions": parsed.rows}
            batch.status = UploadStatus.validated if parsed.can_commit else UploadStatus.failed
        else:
            issues.append(
                ValidationIssue(
                    "file",
                    "INVALID_PAPER_FORMAT",
                    "Question paper must be .pdf, .png, .jpg, .xlsx, or .csv.",
                )
            )
            batch.status = UploadStatus.failed

    elif kind == UploadKind.syllabus:
        if ext in {".xlsx", ".csv"}:
            parsed = parse_cos_file(raw_bytes, original)
            issues.extend(parsed.issues)
            imported = 0
            if parsed.can_commit:
                settings_row = db.execute(
                    select(AttainmentSetting).where(
                        AttainmentSetting.department_id == subject.department_id
                    )
                ).scalar_one_or_none()
                target = settings_row.co_target_level if settings_row else Decimal("2.00")
                for idx, row in enumerate(parsed.rows, start=1):
                    ex = db.execute(
                        select(CourseOutcome).where(
                            CourseOutcome.subject_id == subject.id,
                            CourseOutcome.academic_year_id == ay_id,
                            CourseOutcome.code == row["code"],
                            CourseOutcome.is_current.is_(True),
                        )
                    ).scalar_one_or_none()
                    if ex is None:
                        db.add(
                            CourseOutcome(
                                subject_id=subject.id,
                                academic_year_id=ay_id,
                                code=row["code"],
                                statement=row["statement"],
                                bloom_level=row["bloom_level"],
                                bloom_verb=row["bloom_verb"],
                                target_level=target,
                                sort_order=idx,
                                version=1,
                                is_current=True,
                                status=CoStatus.draft,
                            )
                        )
                        imported += 1
            summary = {**parsed.summary, "imported_cos": imported}
            batch.status = UploadStatus.validated if parsed.can_commit else UploadStatus.failed
        elif ext == ".pdf":
            info = extract_pdf_text(stored_path)
            summary = {"page_count": info["page_count"], "chars": len(info["text"])}
            batch.status = UploadStatus.parsed
        else:
            issues.append(
                ValidationIssue("file", "INVALID_SYLLABUS_FORMAT", "Use .pdf, .xlsx, or .csv.")
            )
            batch.status = UploadStatus.failed

    elif kind == UploadKind.roster:
        parsed = parse_roster_file(raw_bytes, original)
        issues.extend(parsed.issues)
        imported = 0
        if parsed.can_commit:
            imported = _apply_roster_rows(
                db, subject=subject, academic_year_id=ay_id, rows=parsed.rows
            )
        summary = {**parsed.summary, "enrolled_rows": imported}
        batch.status = UploadStatus.validated if parsed.can_commit else UploadStatus.failed

    elif kind == UploadKind.survey:
        cos = (
            db.execute(
                select(CourseOutcome).where(
                    CourseOutcome.subject_id == subject.id,
                    CourseOutcome.academic_year_id == ay_id,
                    CourseOutcome.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        )
        co_by_code = {c.code.upper(): c for c in cos}
        parsed = parse_survey_file(raw_bytes, original, valid_co_codes=set(co_by_code))
        issues.extend(parsed.issues)
        inserted = 0
        if parsed.can_commit:
            for row in parsed.rows:
                stu_id = None
                if row["roll_no"]:
                    stu = db.execute(
                        select(Student).where(
                            Student.institution_id == current_user.institution_id,
                            Student.roll_no == row["roll_no"],
                        )
                    ).scalar_one_or_none()
                    stu_id = stu.id if stu else None
                for co_code, rating in row["ratings"].items():
                    db.add(
                        SurveyResponse(
                            subject_id=subject.id,
                            academic_year_id=ay_id,
                            student_id=stu_id,
                            course_outcome_id=co_by_code[co_code].id,
                            rating=rating,
                        )
                    )
                    inserted += 1
        summary = {**parsed.summary, "responses_inserted": inserted}
        batch.status = UploadStatus.validated if parsed.can_commit else UploadStatus.failed

    elif kind == UploadKind.attendance:
        parsed = parse_attendance_file(raw_bytes, original)
        issues.extend(parsed.issues)
        saved = 0
        if parsed.can_commit:
            for row in parsed.rows:
                stu = db.execute(
                    select(Student).where(
                        Student.institution_id == current_user.institution_id,
                        Student.roll_no == row["roll_no"],
                    )
                ).scalar_one_or_none()
                if stu is None:
                    issues.append(
                        ValidationIssue(
                            "attendance",
                            "UNKNOWN_ROLL_NO",
                            f"Roll number '{row['roll_no']}' not found in roster.",
                            "roll_no",
                            ValidationSeverity.warning,
                        )
                    )
                    continue
                rec = db.execute(
                    select(AttendanceRecord).where(
                        AttendanceRecord.subject_id == subject.id,
                        AttendanceRecord.student_id == stu.id,
                        AttendanceRecord.academic_year_id == ay_id,
                    )
                ).scalar_one_or_none()
                if rec is None:
                    db.add(
                        AttendanceRecord(
                            subject_id=subject.id,
                            student_id=stu.id,
                            academic_year_id=ay_id,
                            attendance_pct=Decimal(str(row["attendance_pct"])),
                        )
                    )
                else:
                    rec.attendance_pct = Decimal(str(row["attendance_pct"]))
                saved += 1
        summary = {**parsed.summary, "attendance_saved": saved}
        batch.status = UploadStatus.validated if parsed.can_commit else UploadStatus.failed

    elif kind == UploadKind.feedback:
        df = load_tabular(raw_bytes, original)
        col_map = {c.lower(): c for c in df.columns}
        text_col = col_map.get("text") or col_map.get("feedback")
        if not text_col:
            issues.append(
                ValidationIssue(
                    "header", "MISSING_COLUMNS", "Column 'text' or 'feedback' required."
                )
            )
            batch.status = UploadStatus.failed
        else:
            count = 0
            for _, row in df.iterrows():
                val = str(row[text_col] or "").strip()
                if val and val.lower() not in {"nan", "none"}:
                    db.add(
                        FeedbackEntry(
                            subject_id=subject.id,
                            academic_year_id=ay_id,
                            text=val,
                        )
                    )
                    count += 1
            summary = {"feedback_entries": count}
            batch.status = UploadStatus.validated

    batch.parsed_summary = summary
    err_rows = _persist_issues(db, batch=batch, issues=issues)

    write_audit_log(
        db,
        action="file.upload",
        entity_type="upload_batch",
        entity_id=batch.id,
        actor=current_user,
        after={
            "kind": kind.value,
            "filename": original,
            "status": batch.status.value,
            "error_count": batch.error_count,
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(batch)
    return _serialize_batch(batch, err_rows, dup=dup)


@router.post("/subjects/{subject_id}/roster", response_model=UploadBatchResponse, status_code=201)
def upload_roster_alias(
    subject_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> UploadBatchResponse:
    return upload_subject_file(
        subject_id=subject_id,
        request=request,
        kind=UploadKind.roster,
        file=file,
        title=None,
        unit_no=None,
        current_user=current_user,
        db=db,
    )


@router.get("/subjects/{subject_id}/uploads", response_model=list[UploadBatchResponse])
def list_uploads(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[UploadBatchResponse]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    batches = (
        db.execute(
            select(UploadBatch)
            .where(UploadBatch.subject_id == subject.id)
            .order_by(UploadBatch.created_at.desc())
        )
        .scalars()
        .all()
    )
    results: list[UploadBatchResponse] = []
    for b in batches:
        errs = (
            db.execute(select(ValidationError).where(ValidationError.upload_batch_id == b.id))
            .scalars()
            .all()
        )
        results.append(_serialize_batch(b, errs))
    return results


@router.delete("/materials/{material_id}", status_code=204)
def delete_material(
    material_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> None:
    mat = db.get(TeachingMaterial, material_id)
    if mat is None:
        raise AppError("NOT_FOUND", "Material not found.", 404)
    require_subject_access(db, subject_id=mat.subject_id, current_user=current_user)
    batch = db.get(UploadBatch, mat.upload_batch_id)
    stored_path = batch.stored_path if batch else None
    write_audit_log(
        db,
        action="material.delete",
        entity_type="teaching_material",
        entity_id=mat.id,
        actor=current_user,
        before={"title": mat.title},
        ip=_client_ip(request),
    )
    db.delete(mat)
    if batch is not None:
        db.delete(batch)
    db.commit()
    delete_stored_file(stored_path)


@router.get(
    "/subjects/{subject_id}/validation-errors",
    response_model=list[ValidationErrorResponse],
)
def list_subject_validation_errors(
    subject_id: uuid.UUID,
    batch_id: uuid.UUID | None = Query(default=None),
    resolved: bool | None = Query(default=None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[ValidationErrorResponse]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    stmt = select(ValidationError).where(ValidationError.subject_id == subject.id)
    if batch_id is not None:
        stmt = stmt.where(ValidationError.upload_batch_id == batch_id)
    if resolved is not None:
        stmt = stmt.where(ValidationError.resolved.is_(resolved))
    rows = db.execute(stmt.order_by(ValidationError.created_at.desc())).scalars().all()
    return [ValidationErrorResponse.model_validate(r) for r in rows]


@router.patch("/validation-errors/{error_id}", response_model=ValidationErrorResponse)
def resolve_validation_error(
    error_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ValidationErrorResponse:
    err = db.get(ValidationError, error_id)
    if err is None or err.subject_id is None:
        raise AppError("NOT_FOUND", "Validation error not found.", 404)
    require_subject_access(db, subject_id=err.subject_id, current_user=current_user)
    err.resolved = True
    err.resolved_by = current_user.id
    err.resolved_at = datetime.now(UTC)
    write_audit_log(
        db,
        action="validation_error.resolve",
        entity_type="validation_error",
        entity_id=err.id,
        actor=current_user,
        after={"error_code": err.error_code, "resolved": True},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(err)
    return ValidationErrorResponse.model_validate(err)


# ── Assessments, Questions & Marks Preview/Commit ──
@router.get("/subjects/{subject_id}/assessments", response_model=list[AssessmentResponse])
def list_assessments(
    subject_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[AssessmentResponse]:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    rows = (
        db.execute(
            select(Assessment)
            .where(Assessment.subject_id == subject.id, Assessment.academic_year_id == ay_id)
            .order_by(Assessment.created_at)
        )
        .scalars()
        .all()
    )
    out: list[AssessmentResponse] = []
    for a in rows:
        q_count = db.execute(
            select(func.count(Question.id)).where(Question.assessment_id == a.id)
        ).scalar_one()
        item = AssessmentResponse.model_validate(a)
        item.question_count = q_count
        out.append(item)
    return out


@router.post(
    "/subjects/{subject_id}/assessments",
    response_model=AssessmentResponse,
    status_code=201,
)
def create_assessment(
    subject_id: uuid.UUID,
    payload: AssessmentCreateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> AssessmentResponse:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    ay_id = _current_year_id(db, current_user.institution_id)
    row = Assessment(
        subject_id=subject.id,
        academic_year_id=ay_id,
        division=payload.division.strip(),
        name=payload.name.strip(),
        type=payload.type,
        max_marks=payload.max_marks,
        weight=payload.weight,
        conducted_on=payload.conducted_on,
        status=AssessmentStatus.draft,
    )
    db.add(row)
    db.flush()
    write_audit_log(
        db,
        action="assessment.create",
        entity_type="assessment",
        entity_id=row.id,
        actor=current_user,
        after={"name": row.name, "max_marks": float(row.max_marks), "weight": float(row.weight)},
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return AssessmentResponse.model_validate(row)


@router.patch(
    "/subjects/{subject_id}/assessments/{assessment_id}", response_model=AssessmentResponse
)
def update_assessment(
    subject_id: uuid.UUID,
    assessment_id: uuid.UUID,
    payload: AssessmentUpdateRequest,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> AssessmentResponse:
    subject = require_subject_access(db, subject_id=subject_id, current_user=current_user)
    row = db.get(Assessment, assessment_id)
    if row is None or row.subject_id != subject.id:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    before = {
        "name": row.name,
        "type": row.type.value if hasattr(row.type, "value") else str(row.type),
        "max_marks": float(row.max_marks),
        "weight": float(row.weight),
    }
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("name") is not None:
        row.name = payload.name.strip()
    if updates.get("type") is not None and payload.type is not None:
        row.type = payload.type
    if updates.get("max_marks") is not None and payload.max_marks is not None:
        row.max_marks = payload.max_marks
    if updates.get("weight") is not None and payload.weight is not None:
        row.weight = payload.weight
    if "conducted_on" in updates:
        row.conducted_on = payload.conducted_on
    write_audit_log(
        db,
        action="assessment.update",
        entity_type="assessment",
        entity_id=row.id,
        actor=current_user,
        before=before,
        after={
            "name": row.name,
            "type": row.type.value if hasattr(row.type, "value") else str(row.type),
            "max_marks": float(row.max_marks),
            "weight": float(row.weight),
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    item = AssessmentResponse.model_validate(row)
    item.question_count = db.execute(
        select(func.count(Question.id)).where(Question.assessment_id == row.id)
    ).scalar_one()
    return item


@router.get("/assessments/{assessment_id}/questions", response_model=list[QuestionResponse])
def list_questions(
    assessment_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[QuestionResponse]:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    require_subject_access(db, subject_id=assessment.subject_id, current_user=current_user)
    questions = (
        db.execute(
            select(Question)
            .where(Question.assessment_id == assessment.id)
            .order_by(Question.sort_order, Question.q_no)
        )
        .scalars()
        .all()
    )
    out: list[QuestionResponse] = []
    for q in questions:
        links = (
            db.execute(select(QuestionCoMap).where(QuestionCoMap.question_id == q.id))
            .scalars()
            .all()
        )
        out.append(
            QuestionResponse(
                id=q.id,
                q_no=q.q_no,
                text=q.text,
                max_marks=q.max_marks,
                bloom_level=q.bloom_level,
                sort_order=q.sort_order,
                co_links=[
                    {"course_outcome_id": str(lnk.course_outcome_id), "weight": float(lnk.weight)}
                    for lnk in links
                ],
            )
        )
    return out


@router.put("/assessments/{assessment_id}/questions", response_model=list[QuestionResponse])
def replace_questions(
    assessment_id: uuid.UUID,
    questions_in: list[QuestionInput],
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[QuestionResponse]:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    require_subject_access(db, subject_id=assessment.subject_id, current_user=current_user)

    old_qs = (
        db.execute(select(Question).where(Question.assessment_id == assessment.id)).scalars().all()
    )
    for oq in old_qs:
        db.delete(oq)
    db.flush()

    now = datetime.now(UTC)
    valid_cos = set(
        db.execute(
            select(CourseOutcome.id).where(CourseOutcome.subject_id == assessment.subject_id)
        )
        .scalars()
        .all()
    )
    any_mapped = False
    for idx, q_in in enumerate(questions_in, start=1):
        q = Question(
            assessment_id=assessment.id,
            q_no=q_in.q_no.strip(),
            text=q_in.text.strip(),
            max_marks=q_in.max_marks,
            bloom_level=q_in.bloom_level,
            sort_order=idx,
        )
        db.add(q)
        db.flush()
        for link in q_in.co_links:
            if link.course_outcome_id in valid_cos:
                db.add(
                    QuestionCoMap(
                        question_id=q.id,
                        course_outcome_id=link.course_outcome_id,
                        weight=link.weight,
                        source=MappingSource.faculty,
                        approved_by=current_user.id,
                        approved_at=now,
                    )
                )
                any_mapped = True

    if any_mapped and assessment.status == AssessmentStatus.draft:
        assessment.status = AssessmentStatus.mapped

    write_audit_log(
        db,
        action="questions.update",
        entity_type="assessment",
        entity_id=assessment.id,
        actor=current_user,
        after={"question_count": len(questions_in)},
        ip=_client_ip(request),
    )
    db.commit()
    return list_questions(assessment_id, current_user, db)


@router.post(
    "/assessments/{assessment_id}/marks", response_model=UploadBatchResponse, status_code=201
)
def upload_marks(
    assessment_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> UploadBatchResponse:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    subject = require_subject_access(
        db, subject_id=assessment.subject_id, current_user=current_user
    )
    original, stored_path, sha256, size_bytes, mime, raw_bytes = read_and_store_upload(file)

    questions = (
        db.execute(select(Question).where(Question.assessment_id == assessment.id)).scalars().all()
    )
    q_max_map = {q.q_no: q.max_marks for q in questions}

    enrolled_rolls = set(
        db.execute(
            select(Student.roll_no)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(
                Enrollment.subject_id == subject.id,
                Enrollment.academic_year_id == assessment.academic_year_id,
            )
        )
        .scalars()
        .all()
    )

    parsed = parse_marks_file(
        raw_bytes,
        original,
        question_max_marks=q_max_map,
        assessment_max_marks=assessment.max_marks,
        known_roll_nos=enrolled_rolls if enrolled_rolls else None,
    )

    batch = UploadBatch(
        subject_id=subject.id,
        academic_year_id=assessment.academic_year_id,
        uploaded_by=current_user.id,
        kind=UploadKind.marks,
        original_filename=original,
        stored_path=stored_path,
        sha256=sha256,
        mime=mime,
        size_bytes=size_bytes,
        status=UploadStatus.validated if parsed.can_commit else UploadStatus.failed,
        parsed_summary={
            **parsed.summary,
            "assessment_id": str(assessment.id),
            "preview_rows": parsed.rows,
            "committed": False,
        },
    )
    db.add(batch)
    db.flush()

    assessment.marks_upload_id = batch.id
    err_rows = _persist_issues(db, batch=batch, issues=parsed.issues)

    write_audit_log(
        db,
        action="marks.upload",
        entity_type="upload_batch",
        entity_id=batch.id,
        actor=current_user,
        after={
            "assessment_id": str(assessment.id),
            "filename": original,
            "error_count": batch.error_count,
            "granularity": parsed.summary.get("granularity"),
        },
        ip=_client_ip(request),
    )
    db.commit()
    db.refresh(batch)
    return _serialize_batch(batch, err_rows)


@router.get("/assessments/{assessment_id}/marks-preview")
def get_marks_preview(
    assessment_id: uuid.UUID,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    require_subject_access(db, subject_id=assessment.subject_id, current_user=current_user)
    if assessment.marks_upload_id is None:
        return {"batch_id": None, "can_commit": False, "rows": [], "errors": []}

    batch = db.get(UploadBatch, assessment.marks_upload_id)
    if batch is None:
        return {"batch_id": None, "can_commit": False, "rows": [], "errors": []}
    errs = (
        db.execute(select(ValidationError).where(ValidationError.upload_batch_id == batch.id))
        .scalars()
        .all()
    )
    unresolved_errors = sum(
        1 for e in errs if e.severity == ValidationSeverity.error and not e.resolved
    )
    summary = batch.parsed_summary or {}
    return {
        "batch_id": str(batch.id),
        "filename": batch.original_filename,
        "status": batch.status.value,
        "granularity": summary.get("granularity", "question"),
        "can_commit": unresolved_errors == 0 and bool(summary.get("preview_rows")),
        "rows": summary.get("preview_rows", []),
        "errors": [ValidationErrorResponse.model_validate(e).model_dump(mode="json") for e in errs],
    }


@router.post("/assessments/{assessment_id}/marks/commit")
def commit_marks(
    assessment_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise AppError("NOT_FOUND", "Assessment not found.", 404)
    require_subject_access(db, subject_id=assessment.subject_id, current_user=current_user)
    if assessment.marks_upload_id is None:
        raise AppError("NO_MARKS_UPLOAD", "Upload a marks file before committing.", 400)

    batch = db.get(UploadBatch, assessment.marks_upload_id)
    if batch is None:
        raise AppError("NOT_FOUND", "Marks upload batch not found.", 404)

    unresolved_errors = db.execute(
        select(func.count(ValidationError.id)).where(
            ValidationError.upload_batch_id == batch.id,
            ValidationError.severity == ValidationSeverity.error,
            ValidationError.resolved.is_(False),
        )
    ).scalar_one()
    if unresolved_errors > 0:
        raise AppError(
            "VALIDATION_ERRORS_BLOCK_COMMIT",
            (
                f"Cannot commit marks while {unresolved_errors} "
                "error-level validation issue(s) remain."
            ),
            409,
        )

    summary = dict(batch.parsed_summary or {})
    preview_rows: list[dict] = summary.get("preview_rows", [])
    granularity = summary.get("granularity", "question")

    questions = (
        db.execute(select(Question).where(Question.assessment_id == assessment.id)).scalars().all()
    )
    q_by_no = {q.q_no: q for q in questions}

    # Clear existing marks for this assessment before committing the clean batch
    old_marks = (
        db.execute(select(StudentMark).where(StudentMark.assessment_id == assessment.id))
        .scalars()
        .all()
    )
    for m in old_marks:
        db.delete(m)
    db.flush()

    committed_cells = 0
    for row in preview_rows:
        stu = db.execute(
            select(Student).where(
                Student.institution_id == current_user.institution_id,
                Student.roll_no == row["roll_no"],
            )
        ).scalar_one_or_none()
        if stu is None:
            continue
        is_absent = bool(row.get("is_absent", False))
        scores: dict = row.get("scores", {})
        if granularity == "total":
            val = scores.get("total")
            db.add(
                StudentMark(
                    assessment_id=assessment.id,
                    student_id=stu.id,
                    question_id=None,
                    marks_obtained=Decimal(str(val)) if val is not None else None,
                    is_absent=is_absent,
                )
            )
            committed_cells += 1
        else:
            for q_no, val in scores.items():
                q = q_by_no.get(q_no)
                if q is None:
                    continue
                db.add(
                    StudentMark(
                        assessment_id=assessment.id,
                        student_id=stu.id,
                        question_id=q.id,
                        marks_obtained=Decimal(str(val)) if val is not None else None,
                        is_absent=is_absent,
                    )
                )
                committed_cells += 1

    assessment.status = AssessmentStatus.marks_loaded
    summary["committed"] = True
    batch.parsed_summary = summary

    write_audit_log(
        db,
        action="marks.commit",
        entity_type="assessment",
        entity_id=assessment.id,
        actor=current_user,
        after={
            "batch_id": str(batch.id),
            "committed_cells": committed_cells,
            "granularity": granularity,
        },
        ip=_client_ip(request),
    )
    db.commit()
    return {
        "assessment_id": str(assessment.id),
        "committed_cells": committed_cells,
        "granularity": granularity,
        "status": assessment.status.value,
    }


@router.get("/audit-logs")
def list_teacher_audit_logs(
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    logs = (
        db.execute(
            select(AuditLog)
            .where(AuditLog.actor_user_id == current_user.id)
            .order_by(AuditLog.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(log.id),
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
