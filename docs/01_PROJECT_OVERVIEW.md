# 01 · Project Overview

## 1. One-line pitch
POORNA is an Outcome-Based Education platform where **AI suggests, faculty approves, and attainment is calculated deterministically**, turning NBA/NAAC accreditation from a yearly paperwork exercise into a continuous improvement loop.

## 2. Problem (Problem Statement EE-04)
Engineering institutions invest substantial effort in defining Course Outcomes (COs), Program Outcomes (POs), PSOs, assessments and attainment. The jury wants an intelligent OBE platform that analyses:

**Curriculum → COs → Teaching Activities → Assessment → Student Performance → PO/PSO Attainment**

and **identifies gaps or inconsistencies**, supporting *continuous academic improvement* rather than merely generating accreditation documents.

### Pain points we address (from our slides)
| # | Current situation | POORNA answer |
|---|---|---|
| 1 | COs are vague, not aligned to Bloom's taxonomy | AI CO-quality analysis + Bloom's level detection + rewrite suggestions |
| 2 | Question-to-CO and CO-PO-PSO mapping is manual and inconsistent | AI-suggested mappings with confidence scores, editable in a workbench |
| 3 | Marks/rubrics/attainment data fragmented, no real-time view | Unified upload (PPT/PDF/Excel/CSV), central verified DB, live dashboards |
| 4 | Weak audit trail, delayed remedial action | Immutable audit log, weak-CO detection, tracked remedial interventions |

## 3. Core philosophy
- **AI suggests. Faculty approves. Every approval and assignment is logged.**
- Explainable numbers: every attainment value can be traced back to students, questions and mappings.
- Continuous improvement: remedial actions are tracked and the next cycle shows measurable change.

## 4. Roles (three, all fully built)
| Role | Scope | Can | Cannot |
|---|---|---|---|
| **Super Admin** | Institution-wide | Add institution, create departments, invite HoDs, view all departments' attainment, NBA roll-up, audit log | Edit marks, mappings, or approvals |
| **HoD** | Department-wide | Set up department (programmes, POs, PSOs, thresholds), invite teachers, create subjects, assign subjects, monitor attainment and weak COs, approve or return reports | Edit a teacher's marks directly; see other departments |
| **Teacher** | Assigned subjects only | Upload syllabus/COs/materials/papers/marks, review AI suggestions, edit mappings, run attainment, log remedial actions, submit subject report | See unassigned subjects; approve own report |

## 5. Scope

### In scope (prototype must demonstrate end to end)
1. Role-based onboarding: institution → departments → HoD invites → teacher invites → subjects → assignments.
2. Plug-and-play upload: syllabus/CO list, PPT/PDF teaching material, exam papers (PDF/image via OCR), student-wise marks (Excel/CSV), attendance/feedback, course-exit survey.
3. **All 11 capabilities required by the jury:**
   CO quality analysis · CO-PO-PSO mapping assistance · Question-to-CO mapping · Bloom's taxonomy analysis · Assessment coverage analysis · CO attainment calculation · Weak-CO identification · PO/PSO visualization · Gap identification · Suggested remedial interventions · (plus) assessment-vs-teaching coverage suggestions.
4. Faculty Review gate with Approve / Edit / Invalid-data paths and a validation error log.
5. Deterministic NBA-style attainment engine (direct 80% + indirect 20%).
6. Dashboards at subject, department and institution level.
7. PDF and Excel NBA-style reports; HoD approval; institution roll-up.
8. Remedial intervention tracking and next-cycle comparison (continuous improvement loop).
9. Audit log viewer per role scope.
10. In-app Assumptions & Limitations page.

### Out of scope (do not build, do not show as UI)
Student-facing portal, fee/timetable/admission modules, real-time chat, mobile apps, SSO/LDAP, forgot-password email flow, notification bell, payments, live Kubernetes deployment (manifests only).

## 6. Glossary
| Term | Meaning |
|---|---|
| OBE | Outcome-Based Education |
| CO | Course Outcome (per subject, usually 4–6) |
| PO | Program Outcome (NBA defines PO1–PO12 for engineering) |
| PSO | Program Specific Outcome (department defined, typically 2–3) |
| BTL | Bloom's Taxonomy Level: L1 Remember, L2 Understand, L3 Apply, L4 Analyze, L5 Evaluate, L6 Create |
| CIA / In-Sem | Continuous/Internal assessment |
| ESE / End-Sem | End semester examination |
| Direct attainment | Computed from student marks |
| Indirect attainment | Computed from surveys (course-exit survey) |
| Target level | Minimum acceptable attainment (default 2.0 on a 0–3 scale) |
| NBA / NAAC | Indian accreditation bodies |
| Verified OBE DB | Only human-approved records (the single source of truth for attainment) |

## 7. Standard NBA PO list (seed for every programme, editable by HoD)
PO1 Engineering knowledge · PO2 Problem analysis · PO3 Design/development of solutions · PO4 Conduct investigations of complex problems · PO5 Modern tool usage · PO6 The engineer and society · PO7 Environment and sustainability · PO8 Ethics · PO9 Individual and team work · PO10 Communication · PO11 Project management and finance · PO12 Life-long learning.

## 8. Success criteria (what the jury will look for)
- A full working workflow with synthetic, anonymized data, not static mockups.
- Measurable evidence: mapping confidence, AI-vs-faculty agreement rate, attainment numbers, before/after improvement.
- Documented assumptions, limitations and failure cases.
- Clear separation of AI judgement and deterministic computation.
