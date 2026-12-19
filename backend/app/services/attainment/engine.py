"""Pure deterministic NBA attainment computation engine (Pandas, zero AI).

Implements docs/07_ATTAINMENT_ENGINE.md Steps A through G verbatim.
"""

import hashlib
import json
import math
from typing import Literal

import pandas as pd

from app.services.attainment.config import (
    ENGINE_VERSION,
    EPS,
    AssessmentItem,
    AttainmentSettingsInput,
    CoResult,
    CoTrace,
    EngineInputs,
    EngineResult,
    OutcomeResult,
    ToolCoMetric,
)


def compute_input_fingerprint(inputs: EngineInputs, settings: AttainmentSettingsInput) -> str:
    """Stable SHA-256 hash over settings, mappings, assessments, marks, and surveys."""
    canonical = {
        "engine_version": ENGINE_VERSION,
        "settings": settings.model_dump(mode="json"),
        "cos": sorted(
            [c.model_dump(mode="json") for c in inputs.cos],
            key=lambda x: x["code"],
        ),
        "co_po_matrix": inputs.co_po_matrix,
        "co_pso_matrix": inputs.co_pso_matrix,
        "assessments": sorted(
            [
                {
                    "id": a.assessment_id,
                    "weight": round(a.weight, 6),
                    "max_marks": round(a.max_marks, 6),
                    "questions": sorted(
                        [
                            {
                                "id": q.question_id,
                                "max_marks": round(q.max_marks, 6),
                                "bloom": q.bloom_level,
                                "co_weights": {
                                    k: round(v, 6) for k, v in sorted(q.co_weights.items())
                                },
                            }
                            for q in a.questions
                        ],
                        key=lambda x: x["id"],
                    ),
                }
                for a in inputs.assessments
            ],
            key=lambda x: x["id"],
        ),
        "marks": sorted(
            [
                (
                    m.assessment_id,
                    m.student_id,
                    m.question_id or "",
                    None if m.marks_obtained is None else round(m.marks_obtained, 4),
                    m.is_absent,
                )
                for m in inputs.marks
            ]
        ),
        "surveys": sorted([(s.co_id, s.rating) for s in inputs.surveys]),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _level_from_pct(pct: float, settings: AttainmentSettingsInput) -> int:
    if pct >= settings.level3_min_pct - EPS:
        return 3
    if pct >= settings.level2_min_pct - EPS:
        return 2
    if pct >= settings.level1_min_pct - EPS:
        return 1
    return 0


def _severity(
    final_level: float, target_level: float
) -> Literal["mild", "moderate", "critical"] | None:
    if final_level >= target_level - EPS:
        return None
    if final_level < 1.0 - EPS:
        return "critical"
    if final_level < 1.5 - EPS:
        return "moderate"
    return "mild"


def _compute_tool_allocated_max(assessment: AssessmentItem) -> dict[str, float]:
    """Return max_k(t) = Σ_q q.max_marks × weight(q, k) for each CO in assessment."""
    max_by_co: dict[str, float] = {}
    for q in assessment.questions:
        for co_id, w in q.co_weights.items():
            if w > 0:
                max_by_co[co_id] = max_by_co.get(co_id, 0.0) + q.max_marks * w
    return max_by_co


def _pearson_corr(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 20 or len(ys) != n:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    den_x = sum((x - mean_x) ** 2 for x in xs)
    den_y = sum((y - mean_y) ** 2 for y in ys)
    if den_x <= EPS or den_y <= EPS:
        return None
    r = num / math.sqrt(den_x * den_y)
    return r if abs(r) >= 0.3 else None


def compute(inputs: EngineInputs, settings: AttainmentSettingsInput) -> EngineResult:
    """Pure deterministic NBA attainment engine (zero DB or LLM dependencies)."""
    warnings: list[str] = []
    co_by_id = {c.co_id: c for c in inputs.cos}

    # Build long marks DataFrame
    marks_records = [m.model_dump() for m in inputs.marks]
    marks_df = (
        pd.DataFrame(marks_records)
        if marks_records
        else pd.DataFrame(
            columns=[
                "assessment_id",
                "student_id",
                "roll_no",
                "question_id",
                "marks_obtained",
                "is_absent",
            ]
        )
    )

    # Total allocated marks per CO across all assessments (for share/coverage metrics)
    total_allocated_per_co: dict[str, float] = {c.co_id: 0.0 for c in inputs.cos}
    per_assessment_max: dict[str, dict[str, float]] = {}
    for assess in inputs.assessments:
        max_map = _compute_tool_allocated_max(assess)
        per_assessment_max[assess.assessment_id] = max_map
        for co_id, val in max_map.items():
            if co_id in total_allocated_per_co:
                total_allocated_per_co[co_id] += val
    grand_total_allocated = sum(total_allocated_per_co.values())

    # Survey ratings grouped by CO
    survey_by_co: dict[str, list[int]] = {}
    for s in inputs.surveys:
        survey_by_co.setdefault(s.co_id, []).append(s.rating)
    if not inputs.surveys:
        warnings.append("SURVEY_MISSING: No indirect survey data; direct weight raised to 100%.")

    # Step A & B: Compute per-assessment, per-CO metrics using vectorized Pandas operations
    tool_metrics_by_co: dict[str, list[ToolCoMetric]] = {c.co_id: [] for c in inputs.cos}
    excluded_rolls_by_co: dict[str, set[str]] = {c.co_id: set() for c in inputs.cos}
    student_pct_accum: dict[str, dict[str, list[float]]] = {c.co_id: {} for c in inputs.cos}
    co_granularity: dict[str, Literal["question", "total"]] = {
        c.co_id: "question" for c in inputs.cos
    }

    for assess in inputs.assessments:
        aid = assess.assessment_id
        max_by_co = per_assessment_max.get(aid, {})
        if not max_by_co:
            continue
        assess_marks = marks_df[marks_df["assessment_id"] == aid].copy()
        if assess_marks.empty:
            continue

        # Detect whether marks for this assessment are total-only (all question_id is null)
        has_q_marks = assess_marks["question_id"].notna().any()
        granularity: Literal["question", "total"] = "question" if has_q_marks else "total"
        if granularity == "total":
            warnings.append(
                f"LOW_GRANULARITY: {assess.name} supplied as totals; "
                "split proportionally by CO marks."
            )

        roll_lookup: dict[str, str] = {}
        for _, r in assess_marks[["student_id", "roll_no"]].drop_duplicates().iterrows():
            if r["roll_no"]:
                roll_lookup[str(r["student_id"])] = str(r["roll_no"])

        if granularity == "total":
            total_max_sum = sum(max_by_co.values())
            for co_id, max_k in max_by_co.items():
                if co_id not in co_by_id or max_k <= EPS or total_max_sum <= EPS:
                    continue
                co_granularity[co_id] = "total"
                share = max_k / total_max_sum
                tot_rows = assess_marks[assess_marks["question_id"].isna()]
                evaluated_pcts: list[float] = []
                excluded_count = 0
                for _, row in tot_rows.iterrows():
                    sid = str(row["student_id"])
                    if bool(row["is_absent"]) or pd.isna(row["marks_obtained"]):
                        excluded_count += 1
                        if sid in roll_lookup:
                            excluded_rolls_by_co[co_id].add(roll_lookup[sid])
                        continue
                    got_k = float(row["marks_obtained"]) * share
                    pct = (got_k / max_k) * 100.0
                    evaluated_pcts.append(pct)
                    student_pct_accum[co_id].setdefault(sid, []).append(pct)

                if not evaluated_pcts:
                    continue
                attained_n = sum(1 for p in evaluated_pcts if p >= settings.target_marks_pct - EPS)
                pct_attained = (attained_n / len(evaluated_pcts)) * 100.0
                tool_metrics_by_co[co_id].append(
                    ToolCoMetric(
                        assessment_id=aid,
                        assessment_name=assess.name,
                        assessment_type=assess.type,
                        weight=assess.weight,
                        max_co_marks=max_k,
                        students_evaluated=len(evaluated_pcts),
                        students_attained=attained_n,
                        students_excluded=excluded_count,
                        pct_attained=pct_attained,
                        level=_level_from_pct(pct_attained, settings),
                        granularity="total",
                    )
                )
        else:
            # Build question -> CO weight long DataFrame
            qw_rows = [
                {"question_id": q.question_id, "co_id": co_id, "co_weight": float(w)}
                for q in assess.questions
                for co_id, w in q.co_weights.items()
                if w > 0 and co_id in co_by_id
            ]
            if not qw_rows:
                continue
            qw_df = pd.DataFrame(qw_rows)
            q_marks = assess_marks[assess_marks["question_id"].notna()].copy()

            # Track students marked absent on any row of this assessment
            absent_students = set(
                q_marks.loc[q_marks["is_absent"].astype(bool), "student_id"].astype(str).tolist()
            )
            valid_marks = q_marks[
                (~q_marks["is_absent"].astype(bool)) & q_marks["marks_obtained"].notna()
            ].copy()
            valid_marks["marks_obtained"] = valid_marks["marks_obtained"].astype(float)

            merged = valid_marks.merge(qw_df, on="question_id", how="inner")
            if not merged.empty:
                merged["weighted_score"] = merged["marks_obtained"] * merged["co_weight"]
                grouped = merged.groupby(["co_id", "student_id"], as_index=False)[
                    "weighted_score"
                ].sum()
            else:
                grouped = pd.DataFrame(columns=["co_id", "student_id", "weighted_score"])

            all_students = set(q_marks["student_id"].astype(str).tolist())
            for co_id, max_k in max_by_co.items():
                if co_id not in co_by_id or max_k <= EPS:
                    continue
                co_scores = grouped[grouped["co_id"] == co_id]
                scored_students = set(co_scores["student_id"].astype(str).tolist())
                excluded_students = (all_students - scored_students) | absent_students
                for sid in excluded_students:
                    if sid in roll_lookup:
                        excluded_rolls_by_co[co_id].add(roll_lookup[sid])

                evaluated_pcts = []
                for _, srow in co_scores.iterrows():
                    sid = str(srow["student_id"])
                    if sid in absent_students:
                        continue
                    pct = (float(srow["weighted_score"]) / max_k) * 100.0
                    evaluated_pcts.append(pct)
                    student_pct_accum[co_id].setdefault(sid, []).append(pct)

                if not evaluated_pcts:
                    continue
                attained_n = sum(1 for p in evaluated_pcts if p >= settings.target_marks_pct - EPS)
                pct_attained = (attained_n / len(evaluated_pcts)) * 100.0
                tool_metrics_by_co[co_id].append(
                    ToolCoMetric(
                        assessment_id=aid,
                        assessment_name=assess.name,
                        assessment_type=assess.type,
                        weight=assess.weight,
                        max_co_marks=max_k,
                        students_evaluated=len(evaluated_pcts),
                        students_attained=attained_n,
                        students_excluded=len(excluded_students),
                        pct_attained=pct_attained,
                        level=_level_from_pct(pct_attained, settings),
                        granularity="question",
                    )
                )

    # Steps C, D, E: Aggregate direct, indirect, final CO attainment
    co_results: list[CoResult] = []
    final_by_co: dict[str, float] = {}
    student_co_pcts: dict[str, dict[str, float]] = {}

    all_roll_lookup = {str(m.student_id): m.roll_no for m in inputs.marks if m.roll_no}

    for co in inputs.cos:
        target = co.target_level if co.target_level is not None else settings.co_target_level
        tools = tool_metrics_by_co.get(co.co_id, [])
        share_pct = (
            (total_allocated_per_co.get(co.co_id, 0.0) / grand_total_allocated) * 100.0
            if grand_total_allocated > EPS
            else 0.0
        )

        # Average student CO percentage across assessed tools
        stu_avg_pcts: dict[str, float] = {
            sid: sum(vals) / len(vals) for sid, vals in student_pct_accum[co.co_id].items() if vals
        }
        student_co_pcts[co.co_id] = stu_avg_pcts

        mapped_questions = [
            {
                "assessment_name": a.name,
                "q_no": q.q_no,
                "max_marks": q.max_marks,
                "weight": q.co_weights[co.co_id],
                "bloom_level": q.bloom_level,
            }
            for a in inputs.assessments
            for q in a.questions
            if co.co_id in q.co_weights and q.co_weights[co.co_id] > 0
        ]

        # Direct level (Step C)
        direct_level: float | None = None
        if tools:
            w_sum = sum(t.weight for t in tools)
            if w_sum > EPS:
                direct_level = sum(t.weight * t.level for t in tools) / w_sum

        # Indirect level (Step D)
        ratings = survey_by_co.get(co.co_id, [])
        survey_mean = (sum(ratings) / len(ratings)) if ratings else None
        indirect_level = ((survey_mean / 5.0) * 3.0) if survey_mean is not None else None

        # Final level (Step E)
        final_level: float | None = None
        if direct_level is not None and indirect_level is not None:
            final_level = (
                settings.direct_weight * direct_level + settings.indirect_weight * indirect_level
            )
        elif direct_level is not None:
            final_level = direct_level
        elif indirect_level is not None:
            final_level = indirect_level

        if final_level is not None:
            final_by_co[co.co_id] = final_level

        internal_tool = next((t for t in tools if t.assessment_type == "internal"), None)
        end_sem_tool = next((t for t in tools if t.assessment_type == "end_sem"), None)
        other_tools = [
            t.model_dump() for t in tools if t.assessment_type not in {"internal", "end_sem"}
        ]

        max_eval = max((t.students_evaluated for t in tools), default=0)
        if 0 < max_eval < 10:
            warnings.append(
                f"LOW_SAMPLE_SIZE: {co.code} evaluated on only {max_eval} students (< 10)."
            )

        # Cohort bands for students below target
        bands = {"lt_30": 0, "b_30_45": 0, "b_45_60": 0}
        below_rolls: list[str] = []
        for sid, pct in stu_avg_pcts.items():
            if pct < settings.target_marks_pct - EPS:
                if sid in all_roll_lookup:
                    below_rolls.append(all_roll_lookup[sid])
                if pct < 30.0:
                    bands["lt_30"] += 1
                elif pct < 45.0:
                    bands["b_30_45"] += 1
                else:
                    bands["b_45_60"] += 1

        # Attendance correlation (only if N >= 20 and |r| >= 0.3)
        att_xs: list[float] = []
        att_ys: list[float] = []
        for sid, pct in stu_avg_pcts.items():
            if sid in inputs.attendance_by_student:
                att_xs.append(inputs.attendance_by_student[sid])
                att_ys.append(pct)
        att_corr = _pearson_corr(att_xs, att_ys)

        sev = _severity(final_level, target) if final_level is not None else None
        is_weak = sev is not None
        gap = (target - final_level) if (is_weak and final_level is not None) else 0.0

        trace = CoTrace(
            co_id=co.co_id,
            co_code=co.code,
            tools_used=tools,
            questions_mapped=mapped_questions,
            students_evaluated=max_eval,
            students_excluded=len(excluded_rolls_by_co[co.co_id]),
            excluded_roll_nos=sorted(excluded_rolls_by_co[co.co_id]),
            thresholds_used=settings.model_dump(),
            survey_count=len(ratings),
            survey_mean=survey_mean,
            direct_level=direct_level,
            indirect_level=indirect_level,
            final_level=final_level,
            cohort_bands=bands,
            below_target_roll_nos=sorted(below_rolls),
            attendance_correlation=att_corr,
        )

        co_results.append(
            CoResult(
                co_id=co.co_id,
                co_code=co.code,
                students_evaluated=max_eval,
                internal_pct_attained=internal_tool.pct_attained if internal_tool else None,
                internal_level=float(internal_tool.level) if internal_tool else None,
                end_sem_pct_attained=end_sem_tool.pct_attained if end_sem_tool else None,
                end_sem_level=float(end_sem_tool.level) if end_sem_tool else None,
                other_tools=other_tools,
                direct_level=direct_level,
                indirect_level=indirect_level,
                final_level=final_level,
                target_level=target,
                is_weak=is_weak,
                severity=sev,
                gap=gap,
                granularity=co_granularity[co.co_id],
                is_assessed=bool(tools),
                marks_share_pct=share_pct,
                trace=trace,
            )
        )

    # Step F: Course-level PO and PSO attainment
    def _compute_outcomes(outcomes, matrix) -> list[OutcomeResult]:
        res: list[OutcomeResult] = []
        for out in outcomes:
            num = 0.0
            den = 0
            contribs: list[str] = []
            weights_used: dict[str, int] = {}
            for co in inputs.cos:
                strength = matrix.get(co.co_id, {}).get(out.outcome_id, 0)
                if strength in (1, 2, 3) and co.co_id in final_by_co:
                    num += final_by_co[co.co_id] * strength
                    den += strength
                    contribs.append(co.code)
                    weights_used[co.code] = strength
            if den > 0:
                res.append(
                    OutcomeResult(
                        outcome_id=out.outcome_id,
                        code=out.code,
                        course_level=num / den,
                        contributing_cos=contribs,
                        weights_used=weights_used,
                    )
                )
        return res

    po_results = _compute_outcomes(inputs.pos, inputs.co_po_matrix)
    pso_results = _compute_outcomes(inputs.psos, inputs.co_pso_matrix)

    return EngineResult(
        engine_version=ENGINE_VERSION,
        co_results=co_results,
        po_results=po_results,
        pso_results=pso_results,
        warnings=list(dict.fromkeys(warnings)),
        student_co_pcts=student_co_pcts,
    )


def compute_programme_rollup(
    subject_outcomes: list[tuple[float, float]],  # list of (course_level, credits)
    *,
    weighting: Literal["credits", "equal"] = "credits",
    program_survey_mean: float | None = None,
    direct_weight: float = 0.8,
    indirect_weight: float = 0.2,
) -> tuple[float, float | None, float]:
    """Step G: Programme-level direct, indirect, and final attainment roll-up."""
    if not subject_outcomes:
        return 0.0, None, 0.0
    if weighting == "credits":
        total_w = sum(c for _, c in subject_outcomes if c > 0)
        direct = (
            sum(lvl * c for lvl, c in subject_outcomes if c > 0) / total_w
            if total_w > EPS
            else sum(lvl for lvl, _ in subject_outcomes) / len(subject_outcomes)
        )
    else:
        direct = sum(lvl for lvl, _ in subject_outcomes) / len(subject_outcomes)

    if program_survey_mean is not None:
        indirect = (program_survey_mean / 5.0) * 3.0
        final = direct_weight * direct + indirect_weight * indirect
        return direct, indirect, final
    return direct, None, direct
