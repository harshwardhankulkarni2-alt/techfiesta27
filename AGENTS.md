# POORNA — Workspace Rules (AGENTS.md)

> **POORNA** — Platform for Outcome Optimization, Review, Navigation and Analytics
> Techfiesta'27 · PICT Pune · Team BugMafias (ID 33) · Problem Statement **EE-04: Intelligent OBE & CO–PO–PSO Analytics**

All specification documents live in `docs/` (`00_START_HERE.md` through `12_BUILD_PLAN.md`) and recorded clarifications live in `docs/DECISIONS.md`.

## Global Rules

1. **AI suggests, faculty approves.** No AI output is ever written to the Verified OBE DB without an explicit human approval event. Approval is logged.
2. **Attainment math is deterministic.** No LLM is involved in any attainment number. Pure Python/Pandas, unit-tested with golden values (`docs/07_ATTAINMENT_ENGINE.md`).
3. **Every write is audited.** Create/update/delete/approve/assign/invite/upload actions write an `audit_logs` row (who, role, action, entity, before/after, timestamp).
4. **Role scoping is enforced on the server**, not just hidden in the UI. Super Admin cannot edit marks, mappings or approvals. Teachers only see assigned subjects (404 on unassigned).
5. **No dead ends in the UI.** No button, link, tab, menu item, or card may exist unless it navigates to a built screen or performs a real action. Unbuilt features are omitted, not disabled or greyed out. No "Coming soon", no `href="#"`, no empty `onClick`.
6. **UI must look hand-designed for an educational institute**, following `docs/08_UI_DESIGN_SYSTEM.md`. No purple/blue gradients, no glassmorphism, no emoji as icons, no generic "hero + three feature cards" layouts.
7. **AI must degrade gracefully.** Support `AI_MODE=live | cache | mock`, with automatic fallback (`docs/06_AI_PIPELINE.md`). The demo must work with no internet.
8. **Type safety end to end.** Pydantic models on the backend; TypeScript types on the frontend generated from the OpenAPI schema.
9. **Seed data must make the demo work in one command** (`make seed`). See `docs/10_SEED_DATA_SPEC.md`.
10. **Document assumptions and failure cases** in-app (Assumptions & Limitations page) and in `docs/11_ASSUMPTIONS_AND_LIMITATIONS.md`.
11. Prefer small, working vertical slices over broad scaffolding. After each slice, the app must run with `docker compose up`.
12. When a spec is ambiguous, pick the simplest option consistent with these docs, note it in `docs/DECISIONS.md`, and move on.

