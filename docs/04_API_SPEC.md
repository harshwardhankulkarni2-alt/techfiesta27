# 04 · API Specification (FastAPI, prefix `/api/v1`)

Auth: `Authorization: Bearer <JWT>`. JWT claims: `sub` (user id), `role`, `institution_id`, `department_id`, `exp`.
Errors: `{ "error": { "code", "message", "details" } }`. Pagination: `?page=1&page_size=20` → `{ items, total, page, page_size }`.
RBAC is enforced by dependencies `require_role(...)`, `require_department_scope`, `require_subject_access`. A teacher requesting an unassigned subject gets `404` (not 403) to avoid leaking existence.

Legend: **SA** Super Admin · **HoD** · **T** Teacher · **All** any authenticated.

## 1. Auth and invites
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/setup/status` | public | `{ needs_setup: bool }` (true when no users exist) |
| POST | `/setup/bootstrap` | public (only if no users) | Creates institution + first Super Admin + academic year (**Step 1**) |
| POST | `/auth/login` | public | email + password → token + user |
| GET | `/auth/me` | All | Current user, role, scope |
| POST | `/auth/logout` | All | Client discards token; logs audit event |
| GET | `/invites/{token}` | public | Validates token, returns invite details (email, role, department, institution) |
| POST | `/invites/{token}/accept` | public | Body: full_name, password, designation, employee_id → creates user, marks invite accepted (**Steps 4, 6**) |
| POST | `/auth/change-password` | All | Body: old, new |
| PATCH | `/me/profile` | All | Update name, designation |

## 2. Super Admin (`/admin/*`)
| Method | Path | Notes |
|---|---|---|
| GET/PATCH | `/admin/institution` | View/edit institution profile |
| GET/POST | `/admin/academic-years` | List/create; `POST /admin/academic-years/{id}/set-current` |
| GET/POST | `/admin/departments` | **Step 2**: name, code |
| GET/PATCH | `/admin/departments/{id}` | Includes HoD status and summary stats |
| POST | `/admin/departments/{id}/invite-hod` | **Step 3**: email, full_name → invite with link |
| GET | `/admin/invites` | All invites in the institution; filter by status/role |
| POST | `/admin/invites/{id}/resend`, `/revoke` | |
| GET | `/admin/dashboard` | **Step 12**: KPIs per department, institution PO/PSO attainment, pending approvals count |
| GET | `/admin/departments/{id}/attainment` | Read-only attainment for a department |
| GET | `/admin/nba-rollup` | Approved-only roll-up across departments for the current year |
| POST | `/admin/nba-rollup/export?format=pdf|xlsx` | Generates and returns file |
| GET | `/admin/audit-logs` | Institution-wide, filters: actor, action, entity, date |
No endpoint under `/admin` mutates marks, mappings, assessments or report approvals.

## 3. HoD (`/hod/*`) — scoped to own `department_id`
### Department setup (**Step 4**)
| Method | Path | Notes |
|---|---|---|
| GET/POST/PATCH | `/hod/programmes` | |
| GET/POST/PATCH/DELETE | `/hod/programmes/{id}/pos` | PO list (pre-seeded with the 12 NBA POs) |
| GET/POST/PATCH/DELETE | `/hod/programmes/{id}/psos` | |
| GET/PUT | `/hod/attainment-settings` | Thresholds, weights, targets |
### Teachers (**Step 5**)
| GET | `/hod/teachers` | Teachers + invite status + assigned subject count |
| POST | `/hod/teachers/invite` | email, full_name |
| POST | `/hod/invites/{id}/resend`, `/revoke` | |
| PATCH | `/hod/teachers/{id}/deactivate` | Blocks if assigned subjects exist (must reassign first) |
### Subjects (**Step 7**) and assignments (**Step 8**)
| GET/POST/PATCH | `/hod/subjects` | code, name, semester, year, credits, programme |
| GET | `/hod/subjects/{id}` | Includes COs, mapping, assessments, latest run, report status (read-only) |
| POST | `/hod/subjects/{id}/assign` | teacher_id, academic_year_id, division |
| DELETE | `/hod/assignments/{id}` | Reassign |
| GET | `/hod/assignments` | Matrix of subjects × teachers |
### Monitoring and approval (**Step 11**)
| GET | `/hod/dashboard` | KPIs, PO/PSO radar data, subject status table |
| GET | `/hod/attainment/pos`, `/hod/attainment/psos` | Programme-level, by year |
| GET | `/hod/weak-cos` | All weak COs in department, severity-sorted |
| GET | `/hod/reports?status=submitted` | Approval queue |
| GET | `/hod/reports/{id}` | Full report preview data |
| POST | `/hod/reports/{id}/approve` | Optional remarks; triggers department snapshot recompute |
| POST | `/hod/reports/{id}/return` | Remarks required |
| POST | `/hod/department-report/export?format=pdf|xlsx` | NBA-style department report (approved subjects only) |
| GET | `/hod/audit-logs` | Department scope |
| GET | `/hod/improvement/{subject_id}` | Cycle-over-cycle comparison and remedial outcomes |

## 4. Teacher (`/teacher/*`) — scoped to assigned subjects
### Subjects (**Step 9**)
| GET | `/teacher/subjects` | Only own, with workflow progress |
| GET | `/teacher/subjects/{id}/workspace` | Header, progress checklist, counts |
### Setup data
| PUT | `/teacher/subjects/{id}/syllabus-units` | Manual entry of units |
| GET/POST/PATCH/DELETE | `/teacher/subjects/{id}/cos` | Draft COs (become verified on approval) |
| POST | `/teacher/subjects/{id}/uploads` | multipart: `kind`, file. Parses synchronously and returns summary + validation errors |
| GET | `/teacher/subjects/{id}/uploads` | History |
| GET | `/teacher/subjects/{id}/validation-errors` | Validation error log (filter by batch, resolved) |
| PATCH | `/teacher/validation-errors/{id}` | Mark resolved |
| GET | `/templates/{kind}.xlsx` | Downloadable upload templates: `marks`, `roster`, `survey`, `cos`, `questions` |
| POST | `/teacher/subjects/{id}/roster` | Student roster upload (csv/xlsx) |
### Assessments
| GET/POST/PATCH | `/teacher/subjects/{id}/assessments` | name, type, max_marks, weight |
| GET/PUT | `/teacher/assessments/{id}/questions` | Questions list (manual entry or from parsed paper) |
| POST | `/teacher/assessments/{id}/marks` | Marks file (question-wise or total) |
| GET | `/teacher/assessments/{id}/marks-preview` | Parsed table before commit |
| POST | `/teacher/assessments/{id}/marks/commit` | Promote validated marks to verified |
### AI analysis (see `06_AI_PIPELINE.md`)
| POST | `/teacher/subjects/{id}/ai/analyze` | Body: `tasks: [co_quality, co_po_map, question_co_map, coverage, teaching]`, `assessment_id?`. Returns `batch_id` and suggestions |
| GET | `/teacher/subjects/{id}/ai/suggestions?kind=&status=` | |
| POST | `/teacher/ai/suggestions/{id}/approve` | Promotes as-is to verified |
| POST | `/teacher/ai/suggestions/{id}/edit-approve` | Body: `final_payload`; promotes edited version |
| POST | `/teacher/ai/suggestions/{id}/reject` | Reason optional |
| POST | `/teacher/ai/suggestions/bulk-approve` | ids[], only those with confidence ≥ 0.8 allowed |
| GET | `/teacher/subjects/{id}/ai/status` | Current `ai_source` mode and last fallback event |
### Manual override workbench (verified data edits)
| PUT | `/teacher/cos/{id}` | Edit CO statement/Bloom (creates version) |
| PUT | `/teacher/subjects/{id}/co-po-matrix` | Full matrix `{co_id: {po_id: 0|1|2|3}}`, same for PSOs |
| PUT | `/teacher/questions/{id}/co-map` | `[{co_id, weight}]` |
### Attainment (deterministic)
| POST | `/teacher/subjects/{id}/attainment/run` | Runs engine; blocks with explicit errors if prerequisites missing |
| GET | `/teacher/subjects/{id}/attainment/latest` | CO results, PO/PSO results, weak COs |
| GET | `/teacher/subjects/{id}/attainment/trace/{co_id}` | Explain how a CO value was computed (students, questions, thresholds) |
| GET | `/teacher/subjects/{id}/gaps` | Gap and inconsistency report (see §6) |
### Remedial and improvement
| GET | `/teacher/subjects/{id}/remedial` | Suggestions + actions |
| POST | `/teacher/subjects/{id}/remedial` | Create action (from suggestion or manual) |
| PATCH | `/teacher/remedial/{id}` | Status, dates |
| POST | `/teacher/remedial/{id}/outcome` | Record post-intervention level |
### Report
| GET | `/teacher/subjects/{id}/report/preview` | Preview data |
| POST | `/teacher/subjects/{id}/report/submit` | Preconditions: latest run exists, no unreviewed critical AI suggestions pending, no unresolved error-level validation errors |
| GET | `/teacher/subjects/{id}/report/download?format=pdf|xlsx` | |
| GET | `/teacher/audit-logs` | Own actions on own subjects |

## 5. Shared
| GET | `/shared/blooms` | Bloom's levels with verbs (used by pickers) |
| GET | `/shared/academic-years` | |
| GET | `/health` | Health check |
| GET | `/shared/assumptions` | Content for in-app Assumptions & Limitations page |

## 6. Gap and inconsistency checks (`GET /teacher/subjects/{id}/gaps`)
Rule-based (deterministic) findings, each with `code`, `severity`, `message`, `entity`:
| Code | Rule |
|---|---|
| `CO_NOT_ASSESSED` | CO has no questions mapped in any assessment |
| `CO_UNDER_ASSESSED` | CO's share of total marks < 50% of its fair share (1/N COs) |
| `CO_NOT_TAUGHT` | CO has no linked syllabus unit or teaching material |
| `BLOOM_MISMATCH` | Highest Bloom level of questions mapped to a CO is lower than the CO's stated level (e.g. CO says "Design" L6; questions are L2) |
| `PO_NOT_COVERED` | A PO the subject claims (mapping strength ≥ 2) has no assessed CO contributing |
| `MAPPING_INCONSISTENT` | CO mapped to PO with strength 3 yet its attainment is far lower than the PO's other contributors, or two similar COs have contradictory mappings |
| `MARKS_ANOMALY` | Question where > 90% students scored zero or > 90% scored full marks |
| `LOW_GRANULARITY` | Marks supplied only as totals |
| `SURVEY_MISSING` | No indirect data; direct weight raised to 100% |

## 7. Response shape examples

`POST /teacher/subjects/{id}/attainment/run` → 200
```json
{
  "run_id": "…",
  "subject": {"code": "214453", "name": "Database Management Systems"},
  "co_results": [
    {"co": "CO1", "internal_pct": 78.3, "internal_level": 3, "end_sem_pct": 71.7, "end_sem_level": 3,
     "direct_level": 3.0, "indirect_level": 2.4, "final_level": 2.88, "target": 2.0, "is_weak": false}
  ],
  "po_results": [{"po": "PO1", "course_level": 2.61, "contributing_cos": ["CO1","CO2","CO4"]}],
  "pso_results": [{"pso": "PSO1", "course_level": 2.4}],
  "weak_cos": [{"co": "CO4", "final_level": 1.3, "severity": "moderate", "gap": 0.7}],
  "warnings": ["LOW_GRANULARITY: Assignment 1 supplied as totals"]
}
```

`POST /teacher/subjects/{id}/ai/analyze` → 200
```json
{
  "batch_id": "…", "source": "live", "fallback_used": false,
  "suggestions": [
    {"id": "…", "kind": "co_quality", "target": "CO3", "confidence": 0.86,
     "payload": {"score": 62, "issues": ["Uses vague verb 'understand'"], "bloom_level": 2,
                 "rewrite": "Apply normalization rules to decompose relations up to BCNF."},
     "rationale": "…", "review_status": "pending"}
  ]
}
```

## 8. Audit on every mutating endpoint
A `@audited(action=…, entity=…)` decorator or service call must wrap each POST/PUT/PATCH/DELETE listed above. Approval and assignment events are mandatory.
