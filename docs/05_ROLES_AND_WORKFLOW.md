# 05 · Roles, Workflow & Permissions

## 1. The 12-step role-based workflow
(Matches the workflow diagram: Super Admin → HoD → Teacher → HoD → Super Admin.)

| # | Role | Step | Screen | Result |
|---|---|---|---|---|
| 1 | Super Admin | **Add Institution**: name, location, academic year | `/setup` (first run) then `/admin/institution` | Institution + first academic year exist |
| 2 | Super Admin | **Create Departments**: programmes and semesters context | `/admin/departments` | Departments created |
| 3 | Super Admin | **Invite HoDs**: one HoD per department, by email | `/admin/departments/:id` (Invite HoD dialog) and `/admin/invites` | Invite link generated, status `pending` |
| 4 | HoD | **Accept Invite & Set Up Department**: programmes, POs, PSOs | `/invite/:token` then `/hod/setup` | HoD account active, programme structure ready |
| 5 | HoD | **Add Teachers**: invite faculty to the department | `/hod/teachers` | Teacher invites sent |
| 6 | Teacher | **Accept Invite**: set password, view profile | `/invite/:token` then `/teacher` | Teacher active, sees "No subjects assigned yet" until step 8 |
| 7 | HoD | **Create Subjects**: course code, semester, COs | `/hod/subjects/new` | Subject exists (COs may be drafted by HoD or teacher) |
| 8 | HoD | **Assign Subjects to Teachers**: subject, teacher, year, division | `/hod/subjects/:id` (Assign) and `/hod/assignments` | Assignment logged |
| 9 | Teacher | **Receive Assigned Subjects**: only own subjects visible | `/teacher` | Subject cards appear |
| 10 | Teacher | **Run OBE & Submit Report**: upload, AI review, attainment, remedial, submit | `/teacher/subjects/:id/*` | `subject_reports.status = submitted` |
| 11 | HoD | **Monitor & Approve**: attainment, weak COs, reports | `/hod/approvals`, `/hod/attainment`, `/hod/weak-cos` | Report `approved` or `returned` |
| 12 | Super Admin | **Institution Dashboard**: all departments, NBA roll-up | `/admin` and `/admin/nba-rollup` | Approved reports roll up |

## 2. Permission matrix
✔ allowed · ◐ read only · ✖ not allowed · own = only records they own or are assigned to

| Capability | Super Admin | HoD | Teacher |
|---|---|---|---|
| Edit institution profile, academic years | ✔ | ✖ | ✖ |
| Create departments | ✔ | ✖ | ✖ |
| Invite HoD | ✔ | ✖ | ✖ |
| Invite teachers | ✖ | ✔ (own dept) | ✖ |
| Edit programmes, POs, PSOs, attainment settings | ✖ | ✔ (own dept) | ◐ |
| Create subjects, assign teachers | ✖ | ✔ (own dept) | ✖ |
| View subjects | ◐ all (summary) | ✔ dept | own only |
| Upload syllabus, materials, papers, marks | ✖ | ✖ | ✔ own |
| Run AI analysis | ✖ | ✖ | ✔ own |
| Approve/edit/reject AI suggestions | ✖ | ✖ | ✔ own |
| Edit COs and CO-PO-PSO mapping | ✖ | ✖ | ✔ own (HoD may draft COs when creating a subject) |
| Edit marks / question mappings | ✖ | ✖ | ✔ own |
| Run attainment | ✖ | ✖ | ✔ own |
| Log remedial actions | ✖ | ✖ | ✔ own |
| Submit subject report | ✖ | ✖ | ✔ own |
| Approve / return subject report | ✖ | ✔ dept | ✖ |
| View dept attainment, weak COs | ◐ all depts | ✔ dept | own subjects |
| View institution roll-up, export NBA report | ✔ | dept report only | ✖ |
| View audit log | ✔ institution | ✔ dept | own actions |

The Super Admin **cannot edit marks, mappings or approvals**. No endpoint exists for those. Verified by tests in `test_rbac.py`.

## 3. State machines

### Invite
`pending → accepted | expired | revoked`. `expired` is computed when `expires_at < now`. Resend issues a fresh token and extends expiry; the old token stops working.

### Subject setup progress (Teacher workspace checklist)
1. COs defined and approved
2. CO-PO-PSO mapping approved
3. Syllabus / teaching material uploaded (optional but flagged in gap report)
4. At least one assessment with questions mapped to COs (approved)
5. Marks uploaded and validated for every assessment included in weights
6. (Optional) Course-exit survey uploaded
7. Attainment run completed
8. Remedial plan recorded for each weak CO (required for submission)
9. Report submitted

### AI suggestion
`pending → approved | edited | rejected`. Only `approved` or `edited` promote into verified tables.

### Upload batch
`uploaded → parsed → validated | failed`. `validated` with zero error-level validation errors can be committed. Error-level rows block commit; warning-level rows allow commit with acknowledgement.

### Subject report
`draft → submitted → approved | returned`; `returned → submitted` after teacher revisions (version increments). `approved` is locked; a new cycle or a recall by HoD is needed to change.

## 4. Faculty Review gate (core mechanism)
Located between AI analysis and the Central Verified OBE DB (see technical approach slide).

```
Uploads → Parse → Validate ──error──▶ Validation Error Log ──▶ fix & re-upload
                      │
                      ▼ ok
                AI analysis (3 streams) → ai_suggestions (staging)
                      │
              Faculty Review
         ┌────────┬────────┴────────┐
      Approve    Edit             Invalid data
         │     (workbench)         (reject, log)
         └────────┴────────┐
                           ▼
                 Central Verified OBE DB
                           ▼
              Deterministic Attainment Engine
                           ▼
        PO/PSO dashboards · Weak CO & gap detection · Remedial suggestions
                           ▼
              Continuous improvement loop (next cycle)
```

Rules:
- Nothing reaches verified tables without a logged approval.
- Bulk approve only for suggestions with confidence ≥ 0.80; low-confidence (< 0.50) items always require individual review with a visible warning.
- Editing is always possible; the diff between AI payload and final payload is saved (`final_payload`).

## 5. Locking and concurrency
- When a report is `submitted`, the teacher's marks, mappings and COs for that subject-year are read-only until `returned`.
- When `approved`, locked for everyone; a Super Admin cannot unlock. HoD may `reopen` only with remarks (logged), which returns it to `returned`.
- Optimistic concurrency via `updated_at` check on edits to avoid silent overwrites.

## 6. Notifications (no bell, no email requirement)
Instead of a notification system, dashboards show **Action Items** panels computed from state:
- Teacher: "2 AI suggestions awaiting review", "Marks missing for End-Sem", "Report returned by HoD".
- HoD: "3 reports awaiting approval", "1 subject without teacher", "2 invites pending".
- Super Admin: "Department IT has no HoD", "1 invite expired".
Each action item is a link to the exact screen that resolves it.
