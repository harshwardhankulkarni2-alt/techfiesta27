# 02 · Tech Stack & Architecture

## 1. Stack

### From our slides (mandatory)
| Layer | Tech |
|---|---|
| Frontend | React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| Validation / schema | Pydantic |
| ORM / DB | SQLAlchemy, PostgreSQL |
| Batch analytics | Pandas, openpyxl |
| AI | Google Gemini (via `google-genai` SDK) |
| Deployment | Docker; Kubernetes manifests for scaling |

### Additions (essential)
| Need | Tool | Why |
|---|---|---|
| DB migrations | **Alembic** | Reproducible schema |
| Auth | **PyJWT + passlib[bcrypt]** | Role-based login, invite tokens |
| PDF parsing | **pdfplumber** (fallback PyMuPDF) | Extract text/tables from papers & syllabus |
| PPT parsing | **python-pptx** | Teaching materials |
| OCR | **pytesseract + pdf2image** (Tesseract in Docker image) | Scanned question papers |
| PDF reports | **ReportLab** | NBA-style report export (no heavy system libs) |
| Frontend routing | **React Router** | |
| Data fetching | **TanStack Query** | Caching, loading and error states |
| Forms | **React Hook Form + Zod** | Typed validation |
| Charts | **Recharts** | Radar (PO/PSO), bar (CO), line (trend) |
| Tables | **TanStack Table** | Sortable data tables, mapping matrix |
| Icons | **lucide-react** (sparingly, 1.5px stroke) | See design system |
| API types | **openapi-typescript** | TS types generated from FastAPI OpenAPI |
| Testing | **pytest**, **Vitest**, **Playwright** (smoke of the demo path) | |
| Tooling | **Vite**, ESLint, Ruff | |

Do not add more libraries unless essential; note any addition in `docs/DECISIONS.md`.

## 2. High-level architecture

```
┌──────────────────────────────┐
│ React + TS + Tailwind (Vite) │  role-based routes, dashboards, review workbench
└──────────────┬───────────────┘
               │ REST /api/v1  (JWT)
┌──────────────▼───────────────┐
│ FastAPI                       │
│  ├─ api/routes (by role)      │
│  ├─ services/parsing          │  PDF/PPT/Excel/CSV/OCR  → structured data
│  ├─ services/ai               │  Gemini client + cache + mock + prompts
│  ├─ services/attainment       │  deterministic NBA engine (Pandas)
│  ├─ services/reports          │  ReportLab PDF, openpyxl Excel
│  ├─ services/audit            │  audit log writer
│  └─ core (auth, rbac, config) │
└──────────────┬───────────────┘
               │ SQLAlchemy
┌──────────────▼───────────────┐
│ PostgreSQL                    │  Verified OBE DB + staging + audit
└──────────────────────────────┘
   Local volume /data/uploads (files)   ·   /data/ai_cache (cached AI responses)
```

### Key design principle: staging vs. verified
AI output and parsed uploads land in **staging** tables (`ai_suggestions`, `upload_batches`, `validation_errors`). Only after a faculty approval do they get promoted into **verified** tables (`course_outcomes`, `co_po_mapping`, `question_co_map`, `student_marks`, etc.). The attainment engine reads **verified tables only**.

## 3. Repo layout

```
poorna/
├─ docs/                         # these .md files
├─ docker-compose.yml
├─ Makefile                      # make up | down | seed | test | demo-reset
├─ .env.example
├─ k8s/                          # deployment, service, ingress, hpa, configmap, secret (manifests only)
├─ backend/
│  ├─ Dockerfile
│  ├─ pyproject.toml
│  ├─ alembic/
│  └─ app/
│     ├─ main.py
│     ├─ core/        (config.py, security.py, rbac.py, db.py, errors.py)
│     ├─ models/      (SQLAlchemy models, one file per domain)
│     ├─ schemas/     (Pydantic request/response models)
│     ├─ api/
│     │  ├─ deps.py
│     │  └─ routes/   (auth.py, admin.py, hod.py, teacher.py, shared.py, reports.py)
│     ├─ services/
│     │  ├─ ai/       (client.py, prompts/, schemas.py, cache.py, mock.py, tasks.py)
│     │  ├─ parsing/  (pdf.py, pptx.py, excel.py, ocr.py, validators.py)
│     │  ├─ attainment/ (engine.py, config.py)
│     │  ├─ reports/  (nba_pdf.py, excel_export.py)
│     │  └─ audit.py
│     ├─ seed/        (seed.py, generators.py, fixtures/)
│     └─ tests/       (test_attainment_golden.py, test_rbac.py, test_parsing.py, test_ai_fallback.py)
└─ frontend/
   ├─ Dockerfile
   ├─ package.json, vite.config.ts, tailwind.config.ts
   └─ src/
      ├─ main.tsx, App.tsx, routes.tsx
      ├─ api/         (client.ts, generated types, query hooks)
      ├─ auth/        (AuthProvider, RequireRole)
      ├─ components/  (ui/ primitives, layout/, charts/, tables/, review/)
      ├─ features/    (admin/, hod/, teacher/, shared/)
      ├─ lib/         (format.ts, constants.ts)
      └─ styles/      (tokens.css, fonts)
```

## 4. Environment variables (`.env.example`)

```
# App
APP_ENV=development
SECRET_KEY=change-me
ACCESS_TOKEN_EXPIRE_MINUTES=480
FRONTEND_URL=http://localhost:5173

# DB
POSTGRES_USER=poorna
POSTGRES_PASSWORD=poorna
POSTGRES_DB=poorna
DATABASE_URL=postgresql+psycopg://poorna:poorna@db:5432/poorna

# AI
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash      # keep configurable; use any available Gemini model
AI_MODE=live                        # live | cache | mock
AI_TIMEOUT_SECONDS=25
AI_AUTO_FALLBACK=true               # live -> cache -> mock on failure

# Files
UPLOAD_DIR=/data/uploads
AI_CACHE_DIR=/data/ai_cache
MAX_UPLOAD_MB=25

# Invites / email
INVITE_EXPIRY_DAYS=7
SMTP_ENABLED=false                  # true only if SMTP creds provided
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=poorna@example.edu
```

## 5. Invite decision (email)
Real email is **not required** for the demo. Behaviour:
1. Creating an invite generates a signed, expiring token and an **invite link shown in-app** with a **Copy link** button (works with no internet).
2. The backend also logs the link to console.
3. If `SMTP_ENABLED=true`, the same invite is also emailed. Failure to send never blocks the invite; the UI shows "Email not sent, share link manually".
4. Invite statuses: `pending`, `accepted`, `expired`, `revoked`. Revoke and Resend (regenerates token) are real actions.

## 6. Docker Compose (demo deployment)
Services: `db` (postgres:16), `backend` (uvicorn, runs `alembic upgrade head`, optional seed on first start), `frontend` (nginx serving built Vite app, proxying `/api` to backend).
- Backend image installs `tesseract-ocr`, `poppler-utils`.
- Volumes: `pgdata`, `uploads`, `ai_cache`.
- `make demo-reset` drops the DB, migrates, seeds, and pre-warms the AI cache.
- Healthchecks on `db` and `backend` (`/api/v1/health`).

## 7. Kubernetes (manifests only, shown in slides/README)
`k8s/` contains `Deployment` + `Service` for backend and frontend, `StatefulSet` or managed Postgres reference, `Ingress`, `HorizontalPodAutoscaler` for backend, `ConfigMap` and `Secret` templates. README states these were validated with `kubectl apply --dry-run=client`. Do not claim a live cluster.

## 8. Non-functional requirements
- First paint of any dashboard under 2s on seed data.
- Upload of 60-student marks file validated in under 3s; AI analysis of one question paper (~10 questions) in under 20s live, under 1s from cache.
- All list endpoints paginated (`page`, `page_size`).
- Consistent error shape: `{ "error": { "code": "...", "message": "...", "details": [...] } }`.
- CORS limited to `FRONTEND_URL`.
- File uploads: allow-list by extension (`pdf, pptx, xlsx, csv, png, jpg`), size limit, filename sanitized, stored under random UUID.
- Student data privacy: students are identified by roll number + pseudonymous display name in seed; role-based access; passwords hashed with bcrypt; uploads outside web root; optional at-rest encryption noted as production item.
