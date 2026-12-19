from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.constants import BLOOMS_LEVELS
from app.models.org import AcademicYear, User
from app.schemas.org import AcademicYearResponse
from app.services.parsing.templates import build_template_xlsx

router = APIRouter(tags=["shared"])

ASSUMPTIONS_PAYLOAD = {
    "data_notice": (
        "All seeded records represent synthetic, anonymized data for Pune Institute of "
        "Computer Technology (PICT), Pune (demo accounts, faculty, students, and marks)."
    ),
    "assumptions": [
        {
            "id": "A1",
            "category": "Data",
            "text": (
                "All demo data is synthetic "
                "(demo accounts, faculty, students, and marks)."
            ),
        },
        {
            "id": "A2",
            "category": "Data",
            "text": (
                "Marks are supplied per question where possible; "
                "otherwise as totals (flagged LOW_GRANULARITY)."
            ),
        },
        {
            "id": "A3",
            "category": "Data",
            "text": "Roll numbers are unique within an institution; names are pseudonymous.",
        },
        {
            "id": "M1",
            "category": "Method",
            "text": "Default target: student attains a CO at ≥ 60% marks (HoD configurable).",
        },
        {
            "id": "M2",
            "category": "Method",
            "text": "Level bands: ≥70% → L3, ≥60% → L2, ≥50% → L1, else L0 (HoD configurable).",
        },
        {
            "id": "M3",
            "category": "Method",
            "text": (
                "Final CO attainment = 80% direct + 20% indirect (course-exit survey). "
                "Missing survey raises direct to 100%."
            ),
        },
        {
            "id": "M4",
            "category": "Method",
            "text": "Survey ratings (1–5) scale linearly to 0–3 via (mean / 5) × 3.",
        },
        {
            "id": "M7",
            "category": "Method",
            "text": (
                "Absent students and blank marks are excluded from the denominator, "
                "never counted as zero."
            ),
        },
        {
            "id": "AI1",
            "category": "AI",
            "text": (
                "AI output is strictly advisory. Faculty review is mandatory "
                "before data enters verified tables."
            ),
        },
        {
            "id": "AI2",
            "category": "AI",
            "text": (
                "Supports live (Gemini), cached, and offline heuristic mock modes "
                "with automatic fallback."
            ),
        },
    ],
    "limitations": [
        "Follows a generic NBA SAR-style format; university-specific templates vary.",
        "Single-institution tenancy; no co-teaching or elective cohort merging.",
        "No student-facing portal; remedial support runs via faculty action plans.",
        (
            "Question paper parsing and OCR are heuristic; "
            "manual question editor fallback is provided."
        ),
        "Attendance–score correlations are shown only when N ≥ 20 and |r| ≥ 0.3 (non-causal).",
        (
            "Kubernetes manifests are provided for deployment readiness "
            "(dry-run only; no live cluster claimed)."
        ),
    ],
    "failure_cases": [
        {
            "id": "F1",
            "case": "Gemini unreachable/timeout",
            "handling": "Auto-fallback to cache, then heuristic mock; UI badge shows source.",
        },
        {
            "id": "F2",
            "case": "Invalid JSON or unknown CO/PO codes",
            "handling": "One retry with error feedback, then schema/code filtering & fallback.",
        },
        {
            "id": "F3",
            "case": "Low-confidence suggestion (< 0.50)",
            "handling": "Excluded from bulk approve; requires individual faculty review.",
        },
        {
            "id": "F5",
            "case": "Bad marks file rows",
            "handling": (
                "Logged with row refs in Validation Error Log; error-level issues block commit."
            ),
        },
        {
            "id": "F6",
            "case": "Assessment weights != 100%",
            "handling": "Attainment run blocked with explicit message.",
        },
        {
            "id": "F11",
            "case": "Data changed after attainment run",
            "handling": (
                "Input fingerprint mismatch marks run stale; submission blocked until re-run."
            ),
        },
    ],
}


@router.get("/shared/blooms")
def list_blooms_levels() -> list[dict]:
    return BLOOMS_LEVELS


@router.get("/shared/assumptions")
def get_assumptions() -> dict:
    return ASSUMPTIONS_PAYLOAD


@router.get("/shared/academic-years", response_model=list[AcademicYearResponse])
def list_academic_years(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AcademicYearResponse]:
    years = db.execute(
        select(AcademicYear)
        .where(AcademicYear.institution_id == current_user.institution_id)
        .order_by(AcademicYear.start_date.desc())
    ).scalars().all()
    return [AcademicYearResponse.model_validate(y) for y in years]


@router.get("/templates/{kind}.xlsx")
def download_template(kind: str) -> Response:
    safe_kind = kind.strip().lower()
    xlsx_bytes = build_template_xlsx(safe_kind)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_kind}_template.xlsx"'},
    )
