# 03 · Database Schema (PostgreSQL via SQLAlchemy + Alembic)

Conventions: `id` = UUID PK (`gen_random_uuid()`), `created_at`/`updated_at` timestamptz on every table, snake_case, soft delete only where noted (`is_active`). All FKs indexed. All enums are PostgreSQL enums.

## 1. Enums
| Enum | Values |
|---|---|
| `user_role` | `super_admin`, `hod`, `teacher` |
| `invite_status` | `pending`, `accepted`, `expired`, `revoked` |
| `review_status` | `pending`, `approved`, `edited`, `rejected` |
| `report_status` | `draft`, `submitted`, `returned`, `approved` |
| `assessment_type` | `internal` (CIA/In-Sem), `end_sem`, `assignment`, `practical`, `oral`, `project` |
| `suggestion_kind` | `co_quality`, `bloom_level`, `co_po_map`, `co_pso_map`, `question_co_map`, `coverage`, `teaching`, `remedial` |
| `upload_kind` | `syllabus`, `teaching_material`, `question_paper`, `marks`, `attendance`, `feedback`, `survey`, `roster` |
| `upload_status` | `uploaded`, `parsed`, `validated`, `failed` |
| `remedial_status` | `planned`, `in_progress`, `completed`, `cancelled` |
| `severity` | `mild`, `moderate`, `critical` |
| `ai_source` | `live`, `cache`, `mock` |

## 2. Identity and organisation

### `institutions`
`name`, `short_name`, `city`, `state`, `affiliating_university`, `established_year`, `logo_path?`, `current_academic_year_id` FK → `academic_years` (nullable until set).

### `academic_years`
`institution_id`, `label` (e.g. `2026-27`), `start_date`, `end_date`, `is_current` bool. Unique (`institution_id`, `label`).

### `users`
`institution_id`, `full_name`, `email` (unique), `password_hash`, `role` (`user_role`), `department_id?` (null for super admin), `designation?`, `employee_id?`, `is_active`, `last_login_at?`.

### `departments`
`institution_id`, `name`, `code` (e.g. `IT`, `CE`), `hod_user_id?` FK → users, `established_year?`. Unique (`institution_id`, `code`).

### `invites`
`institution_id`, `email`, `full_name?`, `role` (`hod` | `teacher`), `department_id`, `token_hash`, `expires_at`, `status`, `invited_by` FK → users, `accepted_user_id?`, `accepted_at?`.
Rule: one active `pending` HoD invite per department.

## 3. Programme structure (HoD sets up)

### `programmes`
`department_id`, `name` (e.g. `B.E. Information Technology`), `level` (`UG`/`PG`), `duration_years`, `intake?`.

### `program_outcomes`
`programme_id`, `code` (`PO1`…), `title`, `description`, `sort_order`. Seeded with the 12 NBA POs when a programme is created; editable.

### `program_specific_outcomes`
`programme_id`, `code` (`PSO1`…), `title`, `description`.

### `attainment_settings`
One row per department (HoD editable), with defaults from `07_ATTAINMENT_ENGINE.md`:
`department_id`, `target_marks_pct` (60), `level3_min_pct` (70), `level2_min_pct` (60), `level1_min_pct` (50), `direct_weight` (0.8), `indirect_weight` (0.2), `co_target_level` (2.0), `po_target_level` (2.0), `default_internal_weight` (0.3), `default_end_sem_weight` (0.7).

## 4. Subjects and outcomes

### `subjects`
`department_id`, `programme_id`, `code` (e.g. `214453`), `name`, `semester` (1–8), `year_of_study` (1–4), `credits`, `theory_practical` (`theory`/`practical`/`both`), `syllabus_summary?`, `is_active`.

### `subject_assignments`
`subject_id`, `teacher_user_id`, `academic_year_id`, `division` (e.g. `A`, `B`, or `All`), `assigned_by`, `assigned_at`. Unique (`subject_id`, `academic_year_id`, `division`).
One teacher per subject-division-year. (Co-teaching out of scope.)

### `course_outcomes` (verified)
`subject_id`, `academic_year_id`, `code` (`CO1`…), `statement`, `bloom_level` (1–6), `bloom_verb`, `target_level` (default from settings), `sort_order`, `version` int, `approved_by`, `approved_at`.
Versioned: editing creates a new version and keeps the old (`is_current`).

### `co_po_mapping` (verified)
`course_outcome_id`, `po_id`, `strength` smallint CHECK in (1,2,3), `approved_by`, `approved_at`, `source` (`ai`|`faculty`|`ai_edited`). Unique (`course_outcome_id`, `po_id`). Absence of a row = no mapping.

### `co_pso_mapping` (verified)
Same as above with `pso_id`.

### `syllabus_units`
`subject_id`, `unit_no`, `title`, `topics` text, `hours`.
`unit_co_link`: (`syllabus_unit_id`, `course_outcome_id`), many-to-many.

## 5. Teaching materials and uploads

### `upload_batches`
`subject_id`, `academic_year_id`, `uploaded_by`, `kind` (`upload_kind`), `original_filename`, `stored_path`, `mime`, `size_bytes`, `status`, `parsed_summary` jsonb (rows found, pages, slides), `error_count`.

### `teaching_materials`
`subject_id`, `upload_batch_id`, `title`, `unit_no?`, `extracted_text` text, `slide_count?`, `inferred_topics` jsonb (AI, staging), `inferred_bloom_levels` jsonb.

### `validation_errors`
`upload_batch_id`, `row_ref` (e.g. `row 14` or `page 2`), `field`, `error_code`, `message`, `severity` (`error`|`warning`), `resolved` bool, `resolved_by?`, `resolved_at?`. This is the **Validation Error Log** from the technical approach.

## 6. Assessments, questions, marks

### `assessments`
`subject_id`, `academic_year_id`, `division`, `name` (e.g. `In-Sem Exam`), `type`, `max_marks`, `weight` numeric(4,3) (share within direct attainment, sums to 1 per subject-year), `conducted_on?`, `paper_upload_id?`, `marks_upload_id?`, `status` (`draft`, `mapped`, `marks_loaded`, `locked`).

### `questions`
`assessment_id`, `q_no` (`Q1(a)`), `text`, `max_marks` numeric(5,2), `bloom_level?` (verified), `sort_order`.

### `question_co_map` (verified)
`question_id`, `course_outcome_id`, `weight` numeric(4,3) default 1 (weights across one question's COs sum to 1), `source`, `approved_by`, `approved_at`.

### `students`
`institution_id`, `roll_no`, `pseudonym_name`, `department_id`, `programme_id`, `year_of_study`, `division`, `admission_year`. Unique (`institution_id`, `roll_no`). (Seed data uses synthetic names.)

### `enrollments`
`student_id`, `subject_id`, `academic_year_id`, `division`.

### `student_marks` (verified)
`assessment_id`, `student_id`, `question_id?` (null if only a total is available), `marks_obtained` numeric(5,2) nullable, `is_absent` bool. Unique (`assessment_id`, `student_id`, `question_id`).
Rule: if question-wise marks are missing, the engine falls back to assessment-level totals mapped through the assessment's CO weight split (see `07`), flagged as **low-granularity**.

### `attendance_records`
`subject_id`, `student_id`, `academic_year_id`, `attendance_pct`.

### `survey_responses` (indirect attainment)
`subject_id`, `academic_year_id`, `student_id?` (nullable for anonymity), `course_outcome_id`, `rating` smallint 1–5.
Program-level exit survey: `program_survey_responses` (`programme_id`, `academic_year_id`, `po_id`, `rating` 1–5).

### `feedback_entries`
`subject_id`, `academic_year_id`, `student_id?`, `text`, `sentiment?` (AI, staging only).

## 7. AI staging

### `ai_suggestions`
`subject_id`, `kind` (`suggestion_kind`), `target_type` (e.g. `course_outcome`, `question`, `co_po_pair`), `target_id?`, `payload` jsonb (validated against Pydantic schema), `confidence` numeric(3,2), `rationale` text, `source` (`ai_source`), `model`, `prompt_version`, `review_status`, `reviewed_by?`, `reviewed_at?`, `final_payload?` jsonb (what faculty actually accepted), `batch_id` uuid (groups one analysis run).
This table is the evidence for **AI-vs-faculty agreement rate**: `approved` unchanged = agree; `edited` = partial; `rejected` = disagree.

### `ai_cache`
`cache_key` (sha256 of task + prompt_version + normalized input), `task`, `response` jsonb, `created_at`. Mirrors the file cache; the DB version is authoritative.

## 8. Attainment results (computed, reproducible)

### `attainment_runs`
`subject_id`, `academic_year_id`, `division`, `run_by`, `run_at`, `settings_snapshot` jsonb, `input_fingerprint` (hash of marks + mappings), `engine_version`. Every run is stored so results are reproducible and auditable.

### `co_attainment_results`
`run_id`, `course_outcome_id`, `students_evaluated`, `internal_pct_attained`, `internal_level`, `end_sem_pct_attained`, `end_sem_level`, `other_tools` jsonb, `direct_level`, `indirect_level?`, `final_level`, `target_level`, `is_weak` bool, `severity?`, `granularity` (`question` | `total`).

### `po_attainment_results`
`run_id`, `po_id`, `course_level` numeric(3,2), `contributing_cos` jsonb.
`pso_attainment_results`: same with `pso_id`.

### `program_attainment_snapshots`
Department/programme-level roll-up: `programme_id`, `academic_year_id`, `po_id|pso_id`, `direct_level`, `indirect_level?`, `final_level`, `subjects_counted`, `computed_at`.

### `weak_co_flags`
`run_id`, `course_outcome_id`, `severity`, `gap` (target − final), `probable_causes` jsonb (rules + AI), `status` (`open`, `addressed`, `closed`).

## 9. Remedial and continuous improvement

### `remedial_actions`
`weak_co_flag_id`, `subject_id`, `course_outcome_id`, `title`, `description`, `type` (`remedial_session`, `targeted_assignment`, `revised_teaching`, `re_assessment`, `other`), `source` (`ai_suggested`|`faculty`), `status`, `planned_date?`, `completed_date?`, `target_student_count?`, `created_by`.
### `remedial_outcomes`
`remedial_action_id`, `pre_level`, `post_level`, `measured_on`, `notes`. Used for before/after charts.

## 10. Reports and approvals

### `subject_reports`
`subject_id`, `academic_year_id`, `division`, `attainment_run_id`, `status` (`report_status`), `submitted_by`, `submitted_at?`, `reviewed_by?`, `reviewed_at?`, `hod_remarks?`, `pdf_path?`, `version`.
Teacher submit → `submitted`. HoD approves → `approved` (rolls up); HoD returns with remarks → `returned`.

### `generated_reports`
`kind` (`subject`, `department_nba`, `institution_nba`), `scope_id`, `academic_year_id`, `file_path`, `format` (`pdf`|`xlsx`), `generated_by`.

## 11. Audit

### `audit_logs` (append-only)
`institution_id`, `actor_user_id`, `actor_role`, `action` (e.g. `department.create`, `invite.send`, `subject.assign`, `ai_suggestion.approve`, `marks.upload`, `report.submit`, `report.approve`, `report.return`, `auth.login`), `entity_type`, `entity_id`, `before` jsonb, `after` jsonb, `ip?`, `created_at`.
DB-level: revoke UPDATE/DELETE for the app role on this table (or trigger raising exception).

## 12. Key relationships (summary)
```
institutions 1─* departments 1─* programmes 1─* program_outcomes / psos
departments 1─* subjects 1─* course_outcomes 1─* co_po_mapping *─1 program_outcomes
subjects 1─* assessments 1─* questions 1─* question_co_map *─1 course_outcomes
assessments 1─* student_marks *─1 students
subjects 1─* subject_assignments *─1 users(teacher)
attainment_runs 1─* co_attainment_results / po_attainment_results
co_attainment_results 1─0..1 weak_co_flags 1─* remedial_actions 1─* remedial_outcomes
subject_reports *─1 attainment_runs ; HoD approval → program_attainment_snapshots
```

## 13. Indexes and constraints worth adding
- `users(email)` unique; `students(institution_id, roll_no)` unique.
- `student_marks(assessment_id, student_id)`; `question_co_map(question_id)`.
- Partial unique index: one `is_current` course outcome version per (subject, year, code).
- CHECK: `strength IN (1,2,3)`, `rating BETWEEN 1 AND 5`, `marks_obtained <= question.max_marks` (enforced in validator, soft in DB).
- A subject's `assessments.weight` must sum to 1.0 before a run is allowed (service-level validation).
