"""Deterministic gap & inconsistency checks (docs/04 §6, docs/07 §4)."""

from typing import Any

from app.services.attainment.config import EPS, EngineInputs, EngineResult


def analyze_gaps(
    inputs: EngineInputs,
    result: EngineResult,
    *,
    taught_co_ids: set[str] | None = None,
    material_max_bloom: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Return rule-based gap findings matching docs/04_API_SPEC.md §6."""
    findings: list[dict[str, Any]] = []
    co_by_id = {c.co_id: c for c in inputs.cos}
    co_result_by_id = {r.co_id: r for r in result.co_results}
    n_cos = max(len(inputs.cos), 1)
    fair_share_pct = 100.0 / n_cos

    # 1. CO_NOT_ASSESSED & CO_UNDER_ASSESSED & CO_NOT_TAUGHT & BLOOM_MISMATCH
    for co in inputs.cos:
        co_res = co_result_by_id.get(co.co_id)
        mapped_qs = [
            q
            for a in inputs.assessments
            for q in a.questions
            if co.co_id in q.co_weights and q.co_weights[co.co_id] > 0
        ]
        if not mapped_qs:
            findings.append(
                {
                    "code": "CO_NOT_ASSESSED",
                    "severity": "critical",
                    "entity": co.code,
                    "message": f"{co.code} has no questions mapped in any assessment.",
                }
            )
        elif co_res and co_res.marks_share_pct < 0.5 * fair_share_pct - EPS:
            findings.append(
                {
                    "code": "CO_UNDER_ASSESSED",
                    "severity": "moderate",
                    "entity": co.code,
                    "message": (
                        f"{co.code} carries {co_res.marks_share_pct:.1f}% of marks "
                        f"(below 50% of fair share {fair_share_pct:.1f}%)."
                    ),
                }
            )

        if taught_co_ids is not None and co.co_id not in taught_co_ids:
            findings.append(
                {
                    "code": "CO_NOT_TAUGHT",
                    "severity": "mild",
                    "entity": co.code,
                    "message": f"{co.code} has no linked syllabus unit or teaching material.",
                }
            )

        q_blooms = [q.bloom_level for q in mapped_qs if q.bloom_level is not None]
        if q_blooms and max(q_blooms) < co.bloom_level:
            findings.append(
                {
                    "code": "BLOOM_MISMATCH",
                    "severity": "moderate",
                    "entity": co.code,
                    "message": (
                        f"{co.code} targets Bloom L{co.bloom_level}, but highest assessed "
                        f"question is only L{max(q_blooms)}."
                    ),
                }
            )
        if material_max_bloom and co.co_id in material_max_bloom and q_blooms:
            mat_max = material_max_bloom[co.co_id]
            if max(q_blooms) > mat_max:
                findings.append(
                    {
                        "code": "BLOOM_MISMATCH",
                        "severity": "mild",
                        "entity": co.code,
                        "message": (
                            f"{co.code} teaching material reaches Bloom L{mat_max}, "
                            f"below question Bloom L{max(q_blooms)}."
                        ),
                    }
                )

    # 2. PO_NOT_COVERED & MAPPING_INCONSISTENT
    assessed_co_ids = {r.co_id for r in result.co_results if r.is_assessed}
    for po in inputs.pos:
        strong_cos = [
            co_id
            for co_id, po_map in inputs.co_po_matrix.items()
            if po_map.get(po.outcome_id, 0) >= 2 and co_id in co_by_id
        ]
        if strong_cos and not any(cid in assessed_co_ids for cid in strong_cos):
            findings.append(
                {
                    "code": "PO_NOT_COVERED",
                    "severity": "critical",
                    "entity": po.code,
                    "message": (
                        f"{po.code} is mapped with strength ≥ 2, but none of its "
                        "mapped COs are assessed."
                    ),
                }
            )

        # Inconsistency: CO mapped at strength 3 has attainment >= 1.0 lower than peers
        mapped_vals = [
            (
                co_id,
                inputs.co_po_matrix.get(co_id, {}).get(po.outcome_id, 0),
                co_result_by_id[co_id].final_level,
            )
            for co_id in co_by_id
            if inputs.co_po_matrix.get(co_id, {}).get(po.outcome_id, 0) > 0
            and co_id in co_result_by_id
            and co_result_by_id[co_id].final_level is not None
        ]
        if len(mapped_vals) >= 2:
            for co_id, strength, val in mapped_vals:
                if strength == 3 and val is not None:
                    peers = [v for cid, _, v in mapped_vals if cid != co_id and v is not None]
                    if peers and (sum(peers) / len(peers)) - val >= 1.0 - EPS:
                        findings.append(
                            {
                                "code": "MAPPING_INCONSISTENT",
                                "severity": "mild",
                                "entity": f"{co_by_id[co_id].code}→{po.code}",
                                "message": (
                                    f"{co_by_id[co_id].code} claims strength 3 on {po.code}, "
                                    f"yet attains {val:.2f} vs peer mean "
                                    f"{sum(peers) / len(peers):.2f}."
                                ),
                            }
                        )

    # 3. MARKS_ANOMALY (>90% zero or >90% full marks on a question)
    q_by_id = {q.question_id: q for a in inputs.assessments for q in a.questions}
    scores_by_q: dict[str, list[float]] = {}
    for m in inputs.marks:
        if m.question_id and not m.is_absent and m.marks_obtained is not None:
            scores_by_q.setdefault(m.question_id, []).append(m.marks_obtained)
    for q_id, vals in scores_by_q.items():
        q = q_by_id.get(q_id)
        if not q or len(vals) < 5:
            continue
        zero_ratio = sum(1 for v in vals if v <= EPS) / len(vals)
        full_ratio = sum(1 for v in vals if v >= q.max_marks - EPS) / len(vals)
        if zero_ratio > 0.9:
            findings.append(
                {
                    "code": "MARKS_ANOMALY",
                    "severity": "moderate",
                    "entity": q.q_no,
                    "message": f"Over 90% of students scored 0 on {q.q_no}.",
                }
            )
        elif full_ratio > 0.9:
            findings.append(
                {
                    "code": "MARKS_ANOMALY",
                    "severity": "mild",
                    "entity": q.q_no,
                    "message": f"Over 90% of students scored full marks on {q.q_no}.",
                }
            )

    # 4. LOW_GRANULARITY & SURVEY_MISSING from engine warnings
    for w in result.warnings:
        if w.startswith("LOW_GRANULARITY:"):
            findings.append(
                {
                    "code": "LOW_GRANULARITY",
                    "severity": "mild",
                    "entity": "marks",
                    "message": w.replace("LOW_GRANULARITY: ", ""),
                }
            )
        elif w.startswith("SURVEY_MISSING:"):
            findings.append(
                {
                    "code": "SURVEY_MISSING",
                    "severity": "mild",
                    "entity": "survey",
                    "message": w.replace("SURVEY_MISSING: ", ""),
                }
            )

    return findings


def build_probable_causes(
    co_id: str,
    inputs: EngineInputs,
    result: EngineResult,
) -> list[str]:
    """Deterministic factual probable causes for a weak CO (docs/07 §4)."""
    causes: list[str] = []
    co_res = next((r for r in result.co_results if r.co_id == co_id), None)
    if co_res is None:
        return causes

    # Lowest-scoring questions mapped to this CO
    q_scores: dict[str, list[float]] = {}
    q_meta = {q.question_id: q for a in inputs.assessments for q in a.questions}
    for m in inputs.marks:
        if (
            m.question_id
            and not m.is_absent
            and m.marks_obtained is not None
            and m.question_id in q_meta
            and co_id in q_meta[m.question_id].co_weights
        ):
            q_scores.setdefault(m.question_id, []).append(m.marks_obtained)

    q_avgs: list[tuple[str, float]] = []
    for q_id, vals in q_scores.items():
        q = q_meta[q_id]
        if q.max_marks > EPS and vals:
            q_avgs.append((q.q_no, (sum(vals) / len(vals)) / q.max_marks * 100.0))
    q_avgs.sort(key=lambda x: x[1])
    if q_avgs:
        top3 = ", ".join(f"{qno} ({pct:.0f}%)" for qno, pct in q_avgs[:3])
        causes.append(f"Lowest-scoring mapped questions: {top3}.")

    n_cos = max(len(inputs.cos), 1)
    if co_res.marks_share_pct < 0.5 * (100.0 / n_cos):
        causes.append(f"Under-assessed: carries only {co_res.marks_share_pct:.1f}% of total marks.")

    if co_res.trace.attendance_correlation is not None:
        r = co_res.trace.attendance_correlation
        causes.append(
            f"Attendance shows a correlation with CO performance (r = {r:.2f}, non-causal)."
        )

    prev = inputs.previous_co_levels.get(co_res.co_code)
    if prev is not None and co_res.final_level is not None:
        delta = co_res.final_level - prev
        trend = "improved" if delta > 0.05 else ("declined" if delta < -0.05 else "unchanged")
        causes.append(f"Trend vs previous cycle ({prev:.2f}): {trend} ({delta:+.2f}).")
    else:
        causes.append("Trend: new cycle baseline (no prior attainment record).")

    bands = co_res.trace.cohort_bands
    total_below = sum(bands.values())
    if total_below > 0:
        causes.append(
            f"{total_below} student(s) below target "
            f"(<30%: {bands.get('lt_30', 0)}, 30–45%: {bands.get('b_30_45', 0)}, "
            f"45–60%: {bands.get('b_45_60', 0)})."
        )
    return causes
