# 00 · START HERE — POORNA Build Guide for Antigravity

> **POORNA** — Platform for Outcome Optimization, Review, Navigation and Analytics
> Techfiesta'27 · PICT Pune · Team BugMafias (ID 33) · Problem Statement **EE-04: Intelligent OBE & CO–PO–PSO Analytics**

## How to use these files in Antigravity

1. Create a repo folder `poorna/` and put all these files in `poorna/docs/`.
2. Copy the **"Global Rules"** section below into your workspace rules (or an `AGENTS.md` at the repo root).
3. Ask the agent to build **phase by phase** following `12_BUILD_PLAN.md`. Do **not** ask it to build everything in one shot.
4. After every phase, ask it to run the **Acceptance Checks** listed for that phase.
5. Keep `09_SCREENS_AND_NAVIGATION.md` open as the source of truth for the UI. Every control must map to a row in that file.

## Reading order

| # | File | Purpose |
|---|------|---------|
| 01 | `01_PROJECT_OVERVIEW.md` | What we are building and why, scope, glossary |
| 02 | `02_TECH_STACK_AND_ARCHITECTURE.md` | Stack, repo layout, Docker, env vars |
| 03 | `03_DATABASE_SCHEMA.md` | All tables, enums, relations, audit log |
| 04 | `04_API_SPEC.md` | REST endpoints grouped by role |
| 05 | `05_ROLES_AND_WORKFLOW.md` | 12-step workflow, permission matrix, state machines |
| 06 | `06_AI_PIPELINE.md` | Gemini tasks, schemas, confidence, fallback modes |
| 07 | `07_ATTAINMENT_ENGINE.md` | Deterministic NBA formulas with worked example |
| 08 | `08_UI_DESIGN_SYSTEM.md` | Look & feel, tokens, anti-"AI look" rules |
| 09 | `09_SCREENS_AND_NAVIGATION.md` | Every screen, control and destination |
| 10 | `10_SEED_DATA_SPEC.md` | Synthetic dataset and demo scenario |
| 11 | `11_ASSUMPTIONS_AND_LIMITATIONS.md` | Jury-required documentation |
| 12 | `12_BUILD_PLAN.md` | Phased tasks, acceptance checks, demo script |

## Global Rules (paste into Antigravity workspace rules)

1. **AI suggests, faculty approves.** No AI output is ever written to the Verified OBE DB without an explicit human approval event. Approval is logged.
2. **Attainment math is deterministic.** No LLM is involved in any attainment number. Pure Python/Pandas, unit-tested with golden values (`07_ATTAINMENT_ENGINE.md`).
3. **Every write is audited.** Create/update/delete/approve/assign/invite/upload actions write an `audit_logs` row (who, role, action, entity, before/after, timestamp).
4. **Role scoping is enforced on the server**, not just hidden in the UI. Super Admin cannot edit marks, mappings or approvals. Teachers only see assigned subjects.
5. **No dead ends in the UI.** No button, link, tab, menu item, or card may exist unless it navigates to a built screen or performs a real action. Unbuilt features are omitted, not disabled or greyed out. No "Coming soon", no `href="#"`, no empty `onClick`.
6. **UI must look hand-designed for an educational institute**, following `08_UI_DESIGN_SYSTEM.md`. No purple/blue gradients, no glassmorphism, no emoji as icons, no generic "hero + three feature cards" layouts.
7. **AI must degrade gracefully.** Support `AI_MODE=live | cache | mock`, with automatic fallback (`06_AI_PIPELINE.md`). The demo must work with no internet.
8. **Type safety end to end.** Pydantic models on the backend; TypeScript types on the frontend generated from the OpenAPI schema.
9. **Seed data must make the demo work in one command** (`make seed`). See `10_SEED_DATA_SPEC.md`.
10. **Document assumptions and failure cases** in-app (Assumptions & Limitations page) and in `11_ASSUMPTIONS_AND_LIMITATIONS.md`.
11. Prefer small, working vertical slices over broad scaffolding. After each slice, the app must run with `docker compose up`.
12. When a spec is ambiguous, pick the simplest option consistent with these docs, note it in `docs/DECISIONS.md`, and move on.
