<div align="center">

# POORNA

### Platform for Outcome Optimization, Review, Navigation & Analytics

**Intelligent Outcome-Based Education (OBE) & CO–PO–PSO Analytics Platform**
*Techfiesta'27 · Team BugMafias (ID 33) · Problem Statement **EE-04***

![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-1D4ED8?style=flat-square&labelColor=0F2942&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-0284C7?style=flat-square&labelColor=0F2942&logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5-2563EB?style=flat-square&labelColor=0F2942&logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-0369A1?style=flat-square&labelColor=0F2942&logo=postgresql&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Gemini%20%2B%20Offline%20Fallback-3B82F6?style=flat-square&labelColor=0F2942)
![Docker](https://img.shields.io/badge/Docker-Compose-0EA5E9?style=flat-square&labelColor=0F2942&logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-18%20Passing-1E40AF?style=flat-square&labelColor=0F2942)

---

> **AI suggests. Faculty approves. Attainment is calculated deterministically. Every write is audited.**

</div>

---

## Why POORNA?

Accreditation audits (NBA / NAAC) often suffer from brittle spreadsheets, opaque AI-generated mappings, and untraceable edits. **POORNA** replaces ad-hoc workflows with an institutional ledger built around four non-negotiable guarantees:

| Pillar | How It Works |
|---|---|
| **Human-in-the-Loop AI** | AI outputs are staged in a review queue (`ai_suggestions`). Nothing enters verified OBE tables without an explicit faculty approval or edit. |
| **Deterministic Attainment Math** | Pure Python/Pandas engine — zero LLM involvement in any attainment number. Unit-tested against golden worked examples. |
| **Server-Side RBAC & Scoping** | Three roles (`super_admin`, `hod`, `teacher`) strictly enforced on the API. Teachers receive `404` on unassigned subjects; Super Admin has zero mutation routes for marks, mappings, or approvals. |
| **Immutable Audit Trail** | Every create, update, delete, upload, invite, assign, and approve writes an `audit_logs` row protected by a PostgreSQL immutability trigger (`trg_audit_logs_immutable`). |

---

## Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (Port 5173)"]
        UI["React 18 + TypeScript + Tailwind\nRecharts · TanStack Query\nOffline @fontsource Typography"]
        NGX["Nginx Reverse Proxy\n25 MB Upload Limit · Security Headers"]
        UI --> NGX
    end

    subgraph Server["Backend API (Port 8000)"]
        API["FastAPI + Pydantic v2\nRBAC · JWT (HS256) · bcrypt"]
        PARSE["Document Parsers\nExcel · CSV · PDF · PPTX · OCR"]
        ENG["Deterministic Attainment Engine\nPure Pandas · Fingerprint Stale Check"]
        AI["AI Pipeline (live → cache → mock)\nGemini · SHA-256 Cache · Schema Retry"]
        REP["NBA Report Generator\nReportLab PDF · openpyxl XLSX"]
        API --> PARSE
        API --> ENG
        API --> AI
        API --> REP
    end

    subgraph Data["Storage"]
        DB[("PostgreSQL 16\n44 Tables · Append-Only Audit Trigger")]
        VOL["Docker Volumes\nuploads · ai_cache · pgdata"]
    end

    NGX -->|/api/v1/*| API
    API --> DB
    PARSE --> VOL
    AI --> VOL

    style Client fill:#0F233D,stroke:#3B82F6,stroke-width:2px,color:#E0F2FE
    style Server fill:#0F233D,stroke:#38BDF8,stroke-width:2px,color:#E0F2FE
    style Data fill:#0F233D,stroke:#60A5FA,stroke-width:2px,color:#E0F2FE

    style UI fill:#17355C,stroke:#60A5FA,stroke-width:1.5px,color:#F0F9FF
    style NGX fill:#17355C,stroke:#60A5FA,stroke-width:1.5px,color:#F0F9FF
    style API fill:#1E4273,stroke:#38BDF8,stroke-width:1.5px,color:#F0F9FF
    style PARSE fill:#17355C,stroke:#3B82F6,stroke-width:1.5px,color:#F0F9FF
    style ENG fill:#17355C,stroke:#3B82F6,stroke-width:1.5px,color:#F0F9FF
    style AI fill:#17355C,stroke:#3B82F6,stroke-width:1.5px,color:#F0F9FF
    style REP fill:#17355C,stroke:#3B82F6,stroke-width:1.5px,color:#F0F9FF
    style DB fill:#1E3A8A,stroke:#60A5FA,stroke-width:1.5px,color:#F0F9FF
    style VOL fill:#17355C,stroke:#60A5FA,stroke-width:1.5px,color:#F0F9FF

    linkStyle default stroke:#60A5FA,stroke-width:1.5px
```

---

## Role-Based Capabilities

| Role | What They Can Do |
|---|---|
| **Super Admin** *(Principal)* | Institution & academic year setup, department management, HoD invitations (send/resend/revoke), read-only department attainment, **approved-only NBA roll-up** PDF/XLSX exports, full cross-role Audit Log. *(Zero access to edit marks, mappings, or approvals.)* |
| **Head of Department (HoD)** | Programme & PO1–PO12/PSO management, configurable attainment thresholds & weights, faculty invitations & subject assignments, report approval / return / reopen queue, weak-CO watchlist, remedial improvement tracking, department NBA reports. |
| **Faculty (Teacher)** | Assigned-subject workspace: Syllabus & CO editor, CO–PO–PSO mapping matrix, teaching material uploads (PDF/PPTX), question papers & marks upload with row-level validation log, **AI Review Gate** (approve / edit-approve / reject / bulk approve ≥ 0.80), deterministic attainment + full calculation trace, coverage & gap analysis, remedial plans & pre/post outcomes, subject NBA report export & submission. |

---

## AI Pipeline & Offline Resilience

POORNA runs seamlessly **with or without internet access**:

```text
AI_MODE=live   ──►  Google Gemini (structured JSON + 1 schema-error retry)
                         │  (on timeout / missing key / error)
                         ▼
AI_MODE=cache  ──►  SHA-256 DB & File Cache (prompt_version + payload hash)
                         │  (on cache miss)
                         ▼
AI_MODE=mock   ──►  Deterministic Offline Heuristic Engine
```

- **Prompt-injection protection:** All user-uploaded text is isolated inside `<untrusted_data>` delimiters.
- **Guardrails:** Unknown CO/PO/PSO codes and malformed items are filtered before staging.
- **Confidence gating:** Bulk approve is blocked for suggestions with confidence `< 0.80`.
- **Versioning:** Approving rewritten CO statements creates a new version while preserving existing mapping and question links.
- **Transparency:** UI badge always indicates the active source (`live`, `cache`, or offline mock) plus human-AI agreement rate and edit/rejection calibration metrics.

---

## Attainment Engine (Deterministic)

- **Student-level evaluation:** Absent students and blank marks are excluded from the denominator (never counted as zero).
- **Multi-CO question splitting:** Supports weighted links (e.g., `0.5 / 0.5`) and flags total-only imports as `LOW_GRANULARITY`.
- **Direct + Indirect blend:** Configurable `direct_weight` / `indirect_weight` (default `80% / 20%`); missing course-exit surveys automatically renormalize direct attainment to `100%` with a `SURVEY_MISSING` flag.
- **Traceability:** Every CO result exposes its exact step-by-step calculation trace and an **input fingerprint** that flips `is_stale = true` if marks, mappings, or settings change after a run (blocking submission until re-run).

---

## Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v3.4, TanStack Query, Recharts, Lucide Icons, offline-bundled `@fontsource` (`Source Serif 4`, `IBM Plex Sans`, `IBM Plex Mono`)
- **Backend:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL 16 (`psycopg` v3), Pandas, openpyxl, pdfplumber, python-pptx, pytesseract, ReportLab, PyJWT, bcrypt
- **AI:** `google-genai` SDK (`gemini-2.5-flash` default) with automatic cache & offline heuristic fallback
- **Infra:** Docker Compose, Nginx reverse proxy, deployment-ready Kubernetes manifests (`k8s/`)

---

## Quick Start (Docker Compose)

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
*(Set `AI_MODE=live` and `GEMINI_API_KEY` if you want live Gemini calls; otherwise `AI_MODE=mock` works completely offline.)*

### 2. Start Services, Migrate & Seed
```powershell
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.seed.seed
```

### 3. Open the App
| Service | URL |
|---|---|
| **Web Application** | http://localhost:5173 |
| **Interactive API Docs (OpenAPI)** | http://localhost:8000/api/v1/docs |
| **Health Check** | http://localhost:8000/api/v1/health |

> **Connecting a Postgres viewer (DBCode / DBeaver / pgAdmin):**
> Host `localhost` *(use `::1` if you already have a local Windows PostgreSQL service on port 5432)* · Port `5432` · Database `poorna` · User `poorna` · Password from `POSTGRES_PASSWORD` in `.env`.

---

## Seeded Demo Accounts

> **Synthetic Dataset Notice:** All accounts, faculty, students, and marks represent **synthetic, anonymized demo data** for **Pune Institute of Computer Technology (PICT), Pune**.
> **Password for all accounts:** `Poorna@2027`

| Role | Name | Email | Scope / Demo Story |
|---|---|---|---|
| **Super Admin** | Dr. Meera Kulkarni | `admin@pict.edu` | Institution-wide (`IT`, `CE`, `ENTC` departments & NBA roll-up) |
| **HoD** | Dr. Rajendra Patwardhan | `hod.it@pict.edu` | Information Technology (`IT`) |
| **HoD** | Dr. Sunanda Deshpande | `hod.ce@pict.edu` | Computer Engineering (`CE`) |
| **Faculty** | Prof. Anita Joshi | `anita.joshi@pict.edu` | `IT301` DBMS (**CO4 critical**, staged AI review) & `IT201` DS (`1.10 → 2.20` remedial) |
| **Faculty** | Prof. Vivek Sathe | `vivek.sathe@pict.edu` | `IT302` CN (submitted + planned workshop) & `IT303` OS (approved) |
| **Faculty** | Prof. Nilesh Gokhale | `nilesh.gokhale@pict.edu` | `CE301` Theory of Computation (approved) |
| **Faculty** | Prof. Kavita More | `kavita.more@pict.edu` | `CE302` Machine Learning (approved) |

### What the Idempotent Seed Populates (`43 / 44` tables)
- **3 Departments** (`IT`, `CE`, `ENTC`), **3 Programmes**, **36 POs**, **7 PSOs**, **2 Academic Years** (`2025-26`, `2026-27`)
- **7 Subjects** (incl. unassigned `IT304` for live HoD assignment demo) & **120 Synthetic Students**
- **2,760** student marks rows · **920** CO exit-survey ratings · **540** PO exit-survey ratings · **360** attendance records
- **23** syllabus units & CO links · **8** upload batches · **3** teaching materials · **3** validation log entries
- **9** anonymized feedback entries · **2** remedial actions · **3** generated report records · **12** audit log entries

*(Running `python -m app.seed.seed` a second time safely skips seeding.)*

---

## Security & Hardening

- **IDOR prevention:** Server-side ownership checks across subjects, programmes, academic years, course outcomes, weak-CO flags, questions, and validation errors.
- **Double-promotion guard:** AI suggestions can only transition from `pending` once (`409` on duplicate approve).
- **Safe exports:** ReportLab PDF text is XML-escaped; Excel exports neutralize formula injection (`=`, `+`, `-`, `@`); `Content-Disposition` filenames are sanitized.
- **Safe uploads:** Extension allowlist, `25 MB` cap enforced in both Nginx and FastAPI, UUID filenames on disk, and path-containment check before file deletion.
- **Production secret guard:** Refuses startup with the default placeholder `SECRET_KEY` when `APP_ENV=production`.
- **Browser headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.

---

## Project Structure

```text
TFProject/
├── backend/
│   ├── alembic/              # Database schema migrations + audit immutability trigger
│   └── app/
│       ├── api/routes/       # Role-scoped FastAPI routers (auth, admin, hod, teacher, shared)
│       ├── core/             # Config, DB session, JWT/bcrypt security, RBAC, error handling
│       ├── models/           # 44 SQLAlchemy 2.0 ORM tables
│       ├── schemas/          # Pydantic v2 request/response contracts
│       ├── seed/             # Idempotent seed generator & AI ground-truth evaluator
│       ├── services/
│       │   ├── ai/           # Gemini client, SHA-256 cache, prompts & offline heuristics
│       │   ├── attainment/   # Pure Pandas deterministic attainment engine & gap analysis
│       │   ├── parsing/      # Excel/CSV/PDF/PPTX/OCR ingestion & template builders
│       │   └── reports/      # ReportLab PDF & openpyxl XLSX NBA exporters
│       └── tests/            # Golden math, RBAC, parsing, AI fallback, roll-up & seed tests
├── frontend/
│   ├── nginx.conf            # Reverse proxy (25M upload limit + security headers)
│   └── src/
│       ├── api/              # Typed fetch client
│       ├── auth/             # Auth context & role guards
│       ├── components/       # AppShell, academic UI primitives & Recharts widgets
│       ├── features/         # Admin, HoD, Teacher workspace & shared Audit Log views
│       └── pages/            # Login, Setup, Accept Invite, Profile, Assumptions
├── k8s/                      # Deployment-ready Kubernetes manifests (templates)
├── docs/                     # Full architecture, API, math & design specifications
└── docker-compose.yml
```

---

## Development & Verification Commands

```powershell
# Backend lint & full test suite (18 tests: RBAC, golden math, parsing, AI fallback, roll-up, seed)
cd backend
ruff check app alembic
pytest -q

# Evaluate question -> CO mapping against ground truth
python -m app.seed.eval_ai

# Frontend lint, TypeScript check & production build
cd ../frontend
npm run lint
npm run build
```

---

## Documentation & Transparency

- **Assumptions, Limitations & Failure Cases:** Available in-app at `/assumptions` and in [docs/11_ASSUMPTIONS_AND_LIMITATIONS.md](docs/11_ASSUMPTIONS_AND_LIMITATIONS.md)
- **Attainment Engine Spec:** [docs/07_ATTAINMENT_ENGINE.md](docs/07_ATTAINMENT_ENGINE.md)
- **AI Pipeline Spec:** [docs/06_AI_PIPELINE.md](docs/06_AI_PIPELINE.md)
- **Design System Spec:** [docs/08_UI_DESIGN_SYSTEM.md](docs/08_UI_DESIGN_SYSTEM.md)
- **Decision Log:** [docs/DECISIONS.md](docs/DECISIONS.md)
- **Kubernetes Manifests:** Templates in `k8s/` (`config.yaml`, `backend.yaml`, `frontend.yaml`) — *no live cluster is claimed.*

---

<div align="center">
  <sub>Built for <b>Techfiesta'27</b> · Team BugMafias (ID 33) · Problem Statement EE-04 · Academic UI, zero dead ends, offline-ready.</sub>
</div>
