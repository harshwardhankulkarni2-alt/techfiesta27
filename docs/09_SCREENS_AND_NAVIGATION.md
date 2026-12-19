# 09 · Screens & Navigation (the "No Dead Ends" Inventory)

Every screen, its route, who can see it, what it shows, and where **every** control leads. If a control is not in this file, it must not exist in the UI. Antigravity must verify each row.

Route guard: unauthenticated → `/login`. Wrong role → role home with "You don't have access to that page" message (not a blank page). Unknown URL → NotFound page with a link to the user's home.

## 1. Public screens
| Route | Screen | Content | Controls → destination |
|---|---|---|---|
| `/setup` | First-run setup (only if no users) | Institution name, short name, city, state, affiliating university; academic year; Super Admin name, email, password | **Create institution** → creates, logs in, → `/admin`. If setup is already complete, route redirects to `/login` |
| `/login` | Sign in | Email, password, error area | **Sign in** → role home (`/admin`, `/hod`, `/teacher`). Demo credentials helper (only when `APP_ENV=development`): "Use demo accounts" expands a table of seed accounts, each row has **Fill** that fills the form (real action) |
| `/invite/:token` | Accept invite | Shows institution, role, department, email (read-only); full name, designation, employee ID, password, confirm | **Activate account** → logs in → HoD to `/hod/setup`, Teacher to `/teacher`. Invalid/expired/revoked token shows a clear message and a link to `/login` |

## 2. Shared shell (all authenticated screens)
- Sidebar items (per role below). Active item highlighted. Sign-out at bottom of sidebar → `/login`.
- Top bar: breadcrumb; academic-year chip (non-interactive, styled flat); user menu → **Profile** (`/profile`), **Change password** (`/profile#password`), **Sign out**.
- `/profile`: edit name, designation; change password section. **Save** → toast; **Back** → previous page.
- `/assumptions` (all roles; link in footer and in sidebar "Reference" group): Assumptions & Limitations (content from `11_ASSUMPTIONS_AND_LIMITATIONS.md`, plus the live method card showing the active thresholds).

## 3. Super Admin (sidebar: Overview · Institution · Departments · Invitations · NBA Roll-up · Audit Log · Reference)

| Route | Screen | Content | Controls → destination |
|---|---|---|---|
| `/admin` | **Institution Dashboard** (Step 12) | Header with institution name + current year. KPI row: Departments, HoDs active, Subjects with approved reports (n/m), Institution mean PO attainment. Department table: name, HoD, subjects, reports approved/submitted, mean CO level, weak COs count. Institution PO/PSO radar (approved only). Action items. | Department row → `/admin/departments/:id`; KPI "Departments" → `/admin/departments`; KPI approvals → `/admin/nba-rollup`; action items → relevant screens; **Export NBA roll-up** → `/admin/nba-rollup` |
| `/admin/institution` | Institution profile | View/edit fields; academic years list with **Add academic year** dialog and **Set as current** | **Save** → saves + audit; dialog **Create** → adds row |
| `/admin/departments` | Departments list (Step 2) | Table: code, name, HoD (name/status), subjects, teachers. **Add department** | **Add department** → dialog (name, code) → on create row appears; row → `/admin/departments/:id` |
| `/admin/departments/:id` | Department detail | Summary, HoD card (status: Not invited / Invite pending / Active), programme list (read-only), approved attainment snapshot, weak CO count | **Invite HoD** (when none/expired) → dialog (name, email) → shows `InviteLinkBox` (copy link); **Resend/Revoke** on pending → real actions; **View attainment** → `/admin/departments/:id/attainment`; **Edit department** → dialog |
| `/admin/departments/:id/attainment` | Department attainment (read-only) | PO/PSO radar and table (approved reports only), subject-wise CO levels table, weak COs list | Subject row expands to CO levels (inline, no navigation). Breadcrumb → department |
| `/admin/invites` | Invitations | Table of all invites (email, role, department, status, expires, invited by) with filters | **Resend**, **Revoke**, **Copy link** (pending only) → real actions |
| `/admin/nba-rollup` | NBA Roll-up | Approved-only: PO and PSO attainment by department and institution mean; table + chart; coverage ("5 of 6 subjects approved"); method note | **Export PDF** / **Export Excel** → file download; Department name → `/admin/departments/:id/attainment` |
| `/admin/audit` | Audit log | Filterable ruled list (actor, role, action, entity, date) | Row → drawer with before/after; filters apply server-side |
Super Admin has **no** screens for marks, mappings, or approvals.

## 4. HoD (sidebar: Overview · Department Setup · Teachers · Subjects · Assignments · Approvals · Attainment · Weak COs · Improvement · Reports · Audit Log · Reference)

| Route | Screen | Content | Controls → destination |
|---|---|---|---|
| `/hod` | **HoD Dashboard** | KPIs: Teachers, Subjects, Assigned subjects, Reports awaiting approval, Weak COs open. PO/PSO radar, subject status table (subject, teacher, progress, report status, weak COs). Action items. | KPI tiles → corresponding lists; subject row → `/hod/subjects/:id`; action items → target screens |
| `/hod/setup` | **Department setup** (Step 4) | Tabs: **Programmes**, **Program Outcomes**, **PSOs**, **Attainment settings**. On first login, a progress banner "Step 1 of 3: add a programme" | Programme **Add/Edit** dialogs; PO table inline-edit (pre-filled PO1–PO12) with **Add PO**, **Save**; PSO **Add/Edit/Delete**; settings form **Save settings** with live explanation of formulas. After programme+PSOs exist the banner links to `/hod/teachers` |
| `/hod/teachers` | **Teachers** (Step 5) | Table: name, email, status (Invited/Active/Inactive), subjects assigned. **Invite teacher** | **Invite teacher** → dialog → `InviteLinkBox`; row **Resend/Revoke** (invites); **Deactivate** (blocked with explanation if subjects assigned); teacher row → `/hod/teachers/:id` |
| `/hod/teachers/:id` | Teacher detail | Profile, assigned subjects with report status, recent audit entries | Subject → `/hod/subjects/:id`; **Assign a subject** → `/hod/assignments?teacher=:id` |
| `/hod/subjects` | **Subjects** (Step 7) | Table: code, name, semester, programme, teacher, status. Filters by semester/programme. | **Create subject** → `/hod/subjects/new`; row → `/hod/subjects/:id` |
| `/hod/subjects/new` | Create subject | Form: programme, code, name, semester, year of study, credits, type; optional **Draft COs** repeater (statement + Bloom level, can be left empty for the teacher) | **Create** → `/hod/subjects/:id` with "Now assign a teacher" callout; **Cancel** → `/hod/subjects` |
| `/hod/subjects/:id` | Subject detail (Step 8 + monitoring) | Header; **Assignment** card (teacher, division, year; **Assign/Change**), COs list, CO–PO–PSO matrix (read-only), assessments summary, latest attainment (CO bar chart + PO table), weak COs, gap findings, report status | **Assign / Change teacher** → dialog (teacher, division, year) → logged; **View report** → `/hod/approvals/:reportId` (if exists); **Edit subject** → dialog; **Improvement history** → `/hod/improvement/:subjectId` |
| `/hod/assignments` | Assignments matrix | Subject × teacher table (division, year); unassigned subjects highlighted | **Assign** (dialog), **Reassign**, **Remove** (confirm) → real actions; filter by `?teacher=` |
| `/hod/approvals` | **Approvals queue** (Step 11) | Tabs: Submitted, Returned, Approved. Table: subject, teacher, submitted date, weak COs, gaps count, version | Row → `/hod/approvals/:reportId` |
| `/hod/approvals/:reportId` | **Report review** | Printable report preview: method, CO attainment table + chart, PO/PSO table, weak COs with remedial plan, AI suggestion agreement stats, gap findings, assessment coverage; side panel with remarks textbox | **Approve** (confirm → status approved, rolls up, audit) ; **Return to teacher** (remarks required); **Download PDF**; **Explain** drawer on any CO value (trace); breadcrumb back |
| `/hod/attainment` | **Programme attainment** | Programme and year selector; PO and PSO radar + table (approved subjects only), per-PO contributing subjects drill-down, gap vs target; direct/indirect columns | PO row expands to subject contributions (inline); subject name → `/hod/subjects/:id`; **Export Excel** → file |
| `/hod/weak-cos` | **Weak COs** | Table sorted by severity: subject, CO, final level, gap, probable causes, remedial status | Row → `/hod/subjects/:id#co-:coId`; filter by severity/status |
| `/hod/improvement/:subjectId` | **Improvement tracker** (accessed via `/hod/improvement` index listing subjects with remedial actions) | Cycle comparison chart (previous vs current year), remedial actions with before/after levels | Subject selector (real); links to subject detail |
| `/hod/reports` | Department report | Choose programme and year; preview NBA-style department report | **Export PDF/Excel** |
| `/hod/audit` | Audit log | Department-scope | Same as Super Admin audit |

## 5. Teacher (sidebar: My Subjects · Review Queue · Validation Log · Audit Log · Reference)

| Route | Screen | Content | Controls → destination |
|---|---|---|---|
| `/teacher` | **My Subjects** (Step 9) | Greeting-free header "My subjects · 2026-27". Subject cards/rows with: code, name, semester, division, workflow stepper progress (e.g. 5/9), report status badge. Empty state if none: "No subjects assigned yet. Your Head of Department will assign subjects to you." Action items panel. | Card → `/teacher/subjects/:id`; action items → exact tab |
| `/teacher/subjects/:id` | **Subject workspace** (Step 10) — layout with tabs and persistent header (code, name, status, Stepper, AI mode badge) | Tabs below. Each tab is a nested route `/teacher/subjects/:id/<tab>` | Stepper steps link to the tab that completes them |
| …`/overview` | Overview | Progress checklist, action items, key numbers once available | Items → tabs |
| …`/outcomes` | **Course Outcomes** | CO list/editor (statement, Bloom level, verb), syllabus units editor, CO↔unit links, upload syllabus (PDF/Excel) | **Add CO**, **Edit**, **Delete**; **Upload syllabus/COs** (dropzone, template link); **Analyze CO quality** → runs AI task and navigates to `/review?kind=co_quality`; **Approve COs** after review |
| …`/mapping` | **CO–PO–PSO mapping workbench** | Matrix (COs × POs + PSOs), cell cycle 0–3; AI-suggested cells shown with a confidence chip until accepted; legend and row/column coverage | **Suggest mapping (AI)** → fills suggestions state with source badge; **Accept all ≥ 80%**; **Save mapping** → verified + audit; **Reset to saved** |
| …`/materials` | **Teaching materials** | Upload PPT/PDF; list with slide counts, inferred topics (after analysis); attendance and feedback upload | **Upload**, **Analyze materials**, delete material; template download for attendance |
| …`/assessments` | **Assessments** | List of assessments (name, type, max marks, weight, status; weight total indicator must equal 100%) | **Add assessment** → dialog; row → `/assessments/:aid` |
| …`/assessments/:aid` | **Assessment detail** | Tabs: **Questions** (table: Q no., text, marks, Bloom, mapped CO(s), confidence/status), **Paper upload** (PDF/image + OCR; parse result; manual editor fallback), **Marks** (upload csv/xlsx, template download, preview table, validation results, **Commit**) | **Upload question paper**; **Add question**; **Map questions (AI)** → suggestions; inline **CO selector** per question; **Download marks template**; **Upload marks** → preview/validation; **Commit marks** (disabled only with visible reason when error-level issues exist, clickable link "View errors" → validation log) |
| …`/students` | Roster and survey | Roster upload (roll no., name), enrolled count, **Course-exit survey** upload (per CO ratings), attendance | Uploads with templates; **Download template** |
| …`/review` | **AI Review (Faculty Review gate)** | Filter by kind/status; list of `ReviewRow`s; summary: pending/approved/edited/rejected, agreement rate; source badge | **Approve**, **Edit & approve** (inline editor or jump to workbench with context), **Reject**; **Bulk approve high confidence**; **Re-run with live AI** (if configured) |
| …`/coverage` | **Assessment coverage & gaps** | Marks share per CO (stacked bar), Bloom distribution, unit coverage, rule-based gap findings (list with severity), teaching suggestions | Finding → relevant tab (e.g., CO_NOT_ASSESSED → `/assessments`); **Generate teaching suggestions (AI)** |
| …`/attainment` | **Attainment** | **Run attainment** button with prerequisite checklist (links to missing steps); results: CO table (internal, end-sem, direct, indirect, final, target, status) + bar chart; PO/PSO table + radar; weak COs; **How was this calculated?** drawer per CO | **Run attainment**; **Explain** drawer; **Go to remedial plan** → `/remedial` |
| …`/remedial` | **Weak COs & remedial plan** | Each weak CO: severity, probable causes (rule-based facts), AI-suggested interventions (Approve/Edit/Reject like review rows), planned actions list with status; outcome recording (post level) | **Add intervention**, **Accept suggestion**, **Update status**, **Record outcome**, **Re-run attainment** → `/attainment` |
| …`/report` | **Report & submission** | Preview of subject OBE report (printable), submission checklist (each unmet item links to its tab), HoD remarks (if returned) | **Download PDF**, **Download Excel**, **Submit to HoD** (confirm; disabled only with visible reasons + links); after submit, read-only banner |
| `/teacher/review` | Review queue (cross-subject) | All pending AI suggestions across the teacher's subjects grouped by subject | Row → `/teacher/subjects/:id/review` |
| `/teacher/validation` | Validation error log (cross-subject) | Errors by upload batch, filter resolved; **Mark resolved** | Row → relevant upload tab; **Re-upload** → the upload screen |
| `/teacher/audit` | Own audit trail | | Row → drawer |

## 6. Control inventory rules
1. Each button in the tables above must have an implemented handler and a visible result (navigation, dialog, download, toast, state change).
2. Sidebar items per role are exactly those listed. Nothing else.
3. KPI tiles are links only if they lead to a filtered list; otherwise render them as static figures with no hover affordance.
4. Dialogs always have a working **Cancel** and close (Esc / click outside).
5. Disabled buttons are allowed **only** when a visible adjacent reason is shown (e.g. "Marks not committed for End-Sem"), and the reason links to the fix.
6. After any create/approve/assign action, the user lands where the next step is obvious (callout or redirect), never on an empty page.

## 7. Navigation maps

**Super Admin:** `/admin` → Departments → Department detail → (Invite HoD | Attainment) ; Invitations ; NBA Roll-up → Export ; Audit ; Institution.
**HoD:** `/hod` → Setup → Teachers → Subjects (new) → Assign → Approvals → Report review → (Approve | Return) ; Attainment ; Weak COs ; Improvement ; Reports.
**Teacher:** `/teacher` → Subject → Outcomes → Mapping → Materials → Assessments (questions, paper, marks) → Review → Coverage → Attainment → Remedial → Report → Submit.

## 8. Subject workspace Stepper (the "guided path")
| Step | Completed when | Tab |
|---|---|---|
| 1 Course Outcomes | ≥ 3 COs approved | Outcomes |
| 2 CO–PO–PSO mapping | mapping saved, every CO mapped to ≥ 1 PO | Mapping |
| 3 Teaching material | ≥ 1 material uploaded (optional, shows as "Optional") | Materials |
| 4 Assessments | ≥ 1 assessment; weights total 100%; questions mapped | Assessments |
| 5 Marks | all weighted assessments have committed marks | Assessments → Marks |
| 6 Survey | exit survey uploaded (optional) | Students |
| 7 AI review | no pending suggestions | Review |
| 8 Attainment | run completed after latest data change | Attainment |
| 9 Remedial & submit | each weak CO has ≥ 1 action; report submitted | Remedial, Report |

## 9. Screen-level quality bar
- Every table has: loading, empty, error states; sortable headers where sensible; responsive horizontal scroll container.
- Forms: inline validation, preserve input on error, submit disabled while loading.
- Every mutation shows success/failure toast and updates the visible data without full-page reload.
