# 07 · Deterministic Attainment Engine (NBA approach)

Location: `backend/app/services/attainment/engine.py` (Pandas). **No AI calls.** Same inputs → same outputs. Every run stores a settings snapshot and an input fingerprint. Unit tests with golden values are mandatory (`test_attainment_golden.py`).

## 1. Settings (department-level defaults, HoD editable; per-subject override allowed)
| Setting | Default | Meaning |
|---|---|---|
| `target_marks_pct` | 60 | A student "attains" a CO in a tool if they score ≥ this % of the marks mapped to that CO |
| `level3_min_pct` | 70 | ≥ 70% of students attained → Level 3 |
| `level2_min_pct` | 60 | ≥ 60% → Level 2 |
| `level1_min_pct` | 50 | ≥ 50% → Level 1 (below → Level 0) |
| `direct_weight` | 0.8 | Share of direct attainment in final CO attainment |
| `indirect_weight` | 0.2 | Share of indirect (course-exit survey) |
| `co_target_level` | 2.0 | CO is weak if final level < this |
| `po_target_level` | 2.0 | PO/PSO gap if attainment < this |
| tool weights | In-Sem 0.3, End-Sem 0.7 (default) | Per assessment `weight`, sum to 1 within direct attainment |

All thresholds are editable and displayed on every report ("Method" section). Defaults follow the widely used NBA practice (80:20 direct/indirect, 60% target, 3-level scale); the UI states they are configurable per institutional policy.

## 2. Step-by-step computation

### Step A — Per-student CO score per assessment
For assessment `t`, student `s`, CO `k`:
```
allocated_marks(q, k) = q.max_marks × weight(q, k)       # weight from question_co_map, sums to 1 per question
max_k(t)  = Σ_q allocated_marks(q, k)
got_k(s,t)= Σ_q marks_obtained(s, q) × weight(q, k)
pct_k(s,t)= got_k(s,t) / max_k(t) × 100
```
- Absent students (`is_absent`) and blank marks are **excluded** from the denominator for that tool (not counted as zero, not counted as attained). Number evaluated is recorded.
- If a CO has `max_k(t) = 0` in a tool, that CO is not assessed in that tool (no contribution; flagged as gap).
- If only totals are supplied (no question-wise marks), spread the total proportionally to each CO's share of `max_k(t)`; mark `granularity = total` and raise `LOW_GRANULARITY`.

### Step B — Per-tool attainment level for each CO
```
attained(s,t,k) = 1 if pct_k(s,t) ≥ target_marks_pct else 0
pct_students_attained_k(t) = Σ_s attained / N_evaluated × 100
level_k(t) = 3 if pct ≥ level3_min_pct
           = 2 if pct ≥ level2_min_pct
           = 1 if pct ≥ level1_min_pct
           = 0 otherwise
```

### Step C — Direct CO attainment (weighted across tools)
Only tools in which the CO was assessed participate; renormalize the weights over those tools:
```
direct_k = Σ_t (w_t × level_k(t)) / Σ_t w_t         (over tools where CO k is assessed)
```

### Step D — Indirect CO attainment (course-exit survey)
Ratings are 1–5 per CO per student.
```
mean_rating_k = mean of ratings for CO k
indirect_k    = (mean_rating_k / 5) × 3          # scaled to the 0–3 range
```
If no survey exists: `indirect_k = None`, and final = direct (direct weight becomes 1.0). Raise `SURVEY_MISSING` warning and print "Indirect attainment not available" in the report.

### Step E — Final CO attainment
```
final_k = direct_weight × direct_k + indirect_weight × indirect_k
is_weak_k = final_k < co_target_level
gap_k     = co_target_level − final_k       (if weak)
severity:  critical  if final_k < 1.0
           moderate  if 1.0 ≤ final_k < 1.5
           mild      if 1.5 ≤ final_k < co_target_level
```
Round to 2 decimals only for display; keep full precision in calculations.

### Step F — Course-level PO / PSO attainment
For PO `j`, using the approved CO–PO strengths `m_kj ∈ {1,2,3}`:
```
PO_j(course) = Σ_k (final_k × m_kj) / Σ_k m_kj        (over COs with m_kj > 0)
```
Same for PSOs. If a PO has no mapped CO, it is "not addressed by this course" (excluded, not zero).

### Step G — Programme-level PO / PSO attainment (department roll-up)
Using **approved** subject reports only, for a programme and academic year:
```
PO_j(direct, programme) = mean over approved subjects that address PO j of PO_j(course)
    (optionally credit-weighted; default = credit-weighted, stored in settings as `rollup_weighting`: "credits" | "equal")
PO_j(final) = direct_weight × PO_j(direct) + indirect_weight × PO_j(program exit survey)   # if program survey exists
            = PO_j(direct)                                                                  # otherwise
gap_j = po_target_level − PO_j(final)
```
Institution roll-up = per-department values side by side plus institution-wide mean of department values; departments with zero approved reports are shown as "No approved reports" (never as zero).

## 3. Worked example (use as the first golden test)

Subject with 4 students, 1 In-Sem (weight 0.3), 1 End-Sem (weight 0.7), one CO (CO1), target 60%.

In-Sem: CO1 allocated max 20 marks. Student CO1 marks: 18, 14, 9, 13 → pct = 90, 70, 45, 65 → attained = 1, 1, 0, 1 → 75% attained → **Level 3** (≥ 70).
End-Sem: CO1 allocated max 40. Marks: 30, 20, 22, 26 → pct = 75, 50, 55, 65 → attained = 1, 0, 0, 1 → 50% → **Level 1**.
Direct = (0.3×3 + 0.7×1) / 1.0 = **1.6**.
Survey mean rating 4.0 → indirect = 4.0/5×3 = **2.4**.
Final = 0.8×1.6 + 0.2×2.4 = 1.28 + 0.48 = **1.76** → below target 2.0 → **weak (mild)**, gap 0.24.

PO check: CO1→PO1 strength 3, CO2→PO1 strength 2 with CO2 final 2.5 → PO1 = (1.76×3 + 2.5×2)/(3+2) = (5.28+5.0)/5 = **2.056**.

Add more golden cases: all-absent tool, CO unassessed in one tool (weight renormalization), question with two COs (0.5/0.5), total-only marks, missing survey, boundary values exactly at 70/60/50%.

## 4. Gap and weak-CO analysis (rule-based, deterministic)
For each weak CO, compute and store `probable_causes` rules (AI may add narrative later, but these are facts):
- Question-level failure: questions mapped to the CO with lowest mean score % (top 3).
- Bloom mismatch: questions' Bloom level much higher than the level taught (material Bloom vs question Bloom).
- Under-assessment: CO's marks share is small (high variance, poor evidence).
- Low attendance correlation: Pearson correlation between attendance % and CO score % for students (report only if |r| ≥ 0.3 and N ≥ 20).
- Cohort split: students below target grouped into bands (<30%, 30–45%, 45–60%) to size a remedial group; list of roll numbers is available to the teacher only.
- Trend: compared with previous cycle's final level if available (improved / declined / new).

Inconsistency checks listed in `04_API_SPEC.md §6` are implemented in `services/attainment/gaps.py`.

## 5. Improvement tracking
- Each remedial action links to a weak CO flag. After re-assessment, teacher records `post_level` (from a new run or a manual re-test upload) → `remedial_outcomes`.
- Charts: CO level before vs after intervention; cycle-over-cycle (2025-26 vs 2026-27) per CO and per PO.
- A weak CO flag becomes `closed` when `post_level ≥ co_target_level`; else it stays `open` and surfaces for the next cycle.

## 6. Traceability ("explain this number")
`GET /attainment/trace/{co_id}` returns: tools used and their weights, questions mapped (with weights), per-tool % attained and level, the students counted/excluded (counts, and roll numbers for teacher only), thresholds used, survey mean. The UI exposes this as an **"How was this calculated?"** drawer next to every CO attainment value. This is the explainability proof for the jury.

## 7. Performance and implementation notes
- Load marks into a Pandas long DataFrame `[student_id, question_id, marks]`, join with a question×CO weight table, pivot to student×CO, vectorize thresholds.
- Use `Decimal`-safe rounding only at the presentation layer; avoid float drift in threshold comparisons by comparing with a small epsilon (`>= threshold - 1e-9`).
- Engine is pure: `compute(inputs: EngineInputs, settings: AttainmentSettings) -> EngineResult` where both are Pydantic models. The route handler loads data, calls it, persists results.
- `ENGINE_VERSION = "1.0.0"` stored with each run.
