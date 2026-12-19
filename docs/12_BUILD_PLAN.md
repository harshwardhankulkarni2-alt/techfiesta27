# 12 · Build Plan, Prompts for Antigravity, Demo Script & Jury Checklist

Build in **vertical phases**. After each phase the app must run via `docker compose up` and pass the phase's acceptance checks before moving on. Tell Antigravity at the start of each phase: *"Read docs/00_START_HERE.md and the files listed for this phase. Implement only this phase. Then run the acceptance checks and report results."*

## Phase 0 · Scaffold (≈1 hr)
**Read:** 02, 03 (overview only), 08 (tokens).
**Do:** repo layout, Docker Compose (db, backend, frontend), FastAPI skeleton with `/health`, Alembic init, Vite + React + TS + Tailwind, font packages, design tokens, base layout shell (sidebar/topbar/footer), `Makefile`, `.env.example`.
**Accept:** `docker compose up` serves frontend and `/api/v1/health` returns OK; fonts load offline; shell renders with token palette.

## Phase 1 · Data model, auth, audit (≈2 hr)
**Read:** 03, 04 §1, 05 §2.
**Do:** all SQLAlchemy models + first Alembic migration; JWT login; bcrypt; RBAC dependencies; audit service and decorator; `/setup/bootstrap`; invite create/validate/accept (link-based, optional SMTP); `/auth/me`.
**Accept:** `pytest test_rbac.py` passes (Super Admin has no route to marks/mappings/approvals; teacher gets 404 on unassigned subjects); audit rows are written for login, invite, accept.

## Phase 2 · Super Admin and HoD flows (Steps 1–5, 7, 8) (≈3 hr)
**Read:** 04 §2–3, 05 §1, 09 §1, §3, §4.
**Do:** setup screen, login, accept-invite page, admin dashboard shell, departments, invite HoD, invitations list; HoD setup (programmes, POs with 12 NBA defaults, PSOs, settings), teachers + invites, subjects CRUD, assignment dialogs/matrix.
**Accept:** the Step 1→8 path works click by click; invite links copy and work in a private window; every control in 09 §3–4 for those screens leads somewhere.

## Phase 3 · Uploads and parsing (≈3 hr)
**Read:** 04 §4 (setup/assessments), 02 §8, 06 §4, 11 (F4, F5, F9).
**Do:** upload endpoint with type/size validation, templates download (marks, roster, survey, COs, questions), Excel/CSV parsers with validators and **Validation Error Log**, PDF/PPT text extraction, OCR fallback, question parser + manual question editor, roster and survey import, marks preview/commit.
**Accept:** error-laden marks file produces the 2 expected errors with row refs; clean file commits; scanned paper yields questions (or opens the manual editor); templates download.

## Phase 4 · Attainment engine (≈2 hr) — do this before AI so it is rock solid
**Read:** 07 entirely.
**Do:** `engine.py`, `gaps.py`, settings model, runs/results persistence, trace endpoint, golden tests including the worked example (final = 1.76, PO1 = 2.056).
**Accept:** `pytest test_attainment_golden.py` all green; run on seed DBMS yields the expected story (CO4 critical); trace returns consistent numbers.

## Phase 5 · AI pipeline with fallback (≈3 hr)
**Read:** 06 entirely, 05 §4.
**Do:** Gemini client, prompts v1, Pydantic output schemas, code-existence validation, cache (DB + files), mock engine (real heuristics), mode switching and auto fallback, `ai_suggestions` staging, approve/edit/reject/bulk endpoints promoting to verified tables, agreement metrics, `make prewarm-ai`, `make eval-ai`.
**Accept:** with `AI_MODE=mock` and no key the whole flow works with "Sample response (offline)" badge; with a deliberately broken key `live` falls back to cache; agreement rate computes; unknown CO codes in model output are rejected (`test_ai_fallback.py`).

## Phase 6 · Teacher workspace UI (Steps 9, 10) (≈5 hr)
**Read:** 09 §5, 08, 05 §3.
**Do:** all subject workspace tabs (outcomes, mapping matrix workbench, materials, assessments/questions/marks, students, review, coverage, attainment, remedial, report), stepper, trace drawer, charts with data-table toggles, report preview + PDF/Excel export (ReportLab/openpyxl), submit flow with preconditions.
**Accept:** teacher completes DBMS flow from the demo script without console errors; stepper reflects real state; submit blocked with linked reasons when prerequisites are missing.

## Phase 7 · HoD monitoring and Super Admin roll-up (Steps 11, 12) (≈3 hr)
**Read:** 09 §3–4, 07 §2G, §5.
**Do:** approvals queue/review/approve/return, programme attainment (radar, table, drill-down), weak COs, improvement tracker, department report export; admin dashboard with real aggregates, NBA roll-up and export, audit viewers, department attainment view.
**Accept:** approving the DBMS report updates programme PO values and institution roll-up; returning unlocks the teacher; Super Admin sees only approved data.

## Phase 8 · Seed, polish, QA (≈3 hr)
**Read:** 10, 08 §9–11, 11.
**Do:** seed script and fixtures per 10; demo accounts helper; Assumptions page; empty/loading/error states everywhere; print stylesheet for reports; Playwright **no-dead-ends crawler**; README with architecture diagram, `k8s/` manifests with dry-run verification note; `make demo-reset` timing under 60 s.
**Accept:** the full demo script (10 §7) runs end to end from a fresh `make demo-reset`.

## Phase 9 · Hardening and rehearsal (≈2 hr)
Run all test suites; fix console errors; test with Wi-Fi off (`AI_MODE=cache`); take DB snapshot for quick restore; time the demo (target 5–7 min); prepare screenshots as a backup deck.

---

## Reusable prompts for Antigravity

**Kickoff:**
> You are building POORNA, an OBE analytics platform. Read every file in `docs/`. Follow `00_START_HERE.md` global rules exactly. Start with Phase 0 of `12_BUILD_PLAN.md` only. Do not generate UI that violates `08_UI_DESIGN_SYSTEM.md`. Show me the plan before coding.

**Phase prompt:**
> Implement Phase N from `docs/12_BUILD_PLAN.md`, reading the files it lists. List the files you will create or change. After implementing, run the acceptance checks and report each as pass/fail with evidence. Do not start the next phase.

**UI review prompt (run after Phases 2, 6, 7):**
> Audit every screen in `docs/09_SCREENS_AND_NAVIGATION.md` against the code. For each row, confirm the route exists, each control has a working handler and destination, and loading/empty/error states exist. List any control that leads nowhere and remove or fix it. Then check the design against the "Anti-AI look" rules in `08_UI_DESIGN_SYSTEM.md`.

**Bug-fix prompt:**
> Reproduce this bug first with a failing test or a described click path, fix the root cause, re-run related tests, and state what changed. Do not alter attainment formulas without updating `07_ATTAINMENT_ENGINE.md` and its golden tests.

## Testing strategy
| Layer | Tool | Must cover |
|---|---|---|
| Engine | pytest golden | Worked example, boundaries 70/60/50, absentees, multi-CO weights, no-survey, total-only, unassessed CO |
| RBAC | pytest | Every role × forbidden route returns 403/404 |
| Parsing | pytest | Good file, bad rows, missing columns, scanned PDF |
| AI | pytest | Fallback chain, schema rejection, unknown codes |
| API | pytest + httpx | Invite lifecycle, approval/return, locks |
| UI | Vitest | Mapping matrix, level cell, forms |
| E2E | Playwright | Demo path per role; **crawler**: visit all routes in 09, click all visible links/buttons on safe screens, fail on 404/console error/no-op |

## Demo script (condensed from `10 §7`)
1. Super Admin: institution dashboard → invite ENTC HoD → copy link.
2. HoD: assign IT304; show pending teacher invite.
3. Teacher: DBMS → CO quality (AI) → accept/edit → mapping workbench → upload erroneous marks → fix → commit → question mapping → coverage gaps.
4. Run attainment → CO4 critical → "How was this calculated?" → remedial plan → submit.
5. HoD: approve report → PO radar updates.
6. Super Admin: roll-up → export PDF → audit trail.
Closing line: *"AI suggests. Faculty approves. Every approval and assignment is logged."*

## Jury checklist (tick before presenting)
- [ ] **CO quality analysis**: Outcomes tab → AI Review, with rewrite suggestions.
- [ ] **CO–PO–PSO mapping assistance**: workbench with confidence.
- [ ] **Question-to-CO mapping**: per-question CO selector and AI suggestions.
- [ ] **Bloom's taxonomy analysis**: CO and question Bloom levels; distribution chart.
- [ ] **Assessment coverage analysis**: marks share per CO, gap findings.
- [ ] **CO attainment calculation**: NBA method, traceable.
- [ ] **Weak-CO identification**: severity, probable causes.
- [ ] **PO/PSO visualization**: radar + tables at subject, programme, institution level.
- [ ] **Gap identification**: rule-based inconsistencies list.
- [ ] **Suggested remedial interventions**: AI suggestions + tracking + before/after.
- [ ] **End-to-end workflow** across all 3 roles with synthetic data.
- [ ] **Measurable evidence**: agreement rate, precision/recall, attainment values, improvement delta.
- [ ] **Assumptions, limitations, failure cases**: in-app page + README.
- [ ] Works offline (cache/mock mode) and from a clean reset.
- [ ] No dead-end controls (crawler passes); no AI-look design tells.
- [ ] Docker Compose works from scratch; K8s manifests present.

## Risk register for build time
| Risk | Mitigation |
|---|---|
| Too much scope for hackathon time | Follow phase order; Phases 4 and 5 core before polish; drop optional items (feedback summary T8, SMTP, Excel export of department report) first |
| Gemini rate limits or Wi-Fi at venue | Cache and mock modes; prewarm cache; badge honesty |
| PDF/OCR parsing brittle | Manual question editor + Excel question list fallback; seed both text and scanned paper |
| UI inconsistency | Build `components/ui` first and forbid ad-hoc styling in features |
| Demo data surprises | Seeded RNG; `make demo-reset`; snapshot restore |
