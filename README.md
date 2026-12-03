# OBSIDIAN AI

**Explainable, Safety-Aware Autonomous IT Incident Triage and Runbook Execution Agent**

## Overview

OBSIDIAN AI is a modular monolith platform designed to detect infrastructure incidents, correlate evidence, perform explainable AI-assisted root cause analysis, evaluate deterministic safety policies, and execute verified recovery runbooks against an isolated target IT environment.

## Current Status

**Stage 8 — Independent Recovery Verification, Intelligent Escalation & Recurrence Detection**

Implemented and verified:
- Predefined read-only Verification Check Registry (`app/verification/check_registry.py`) and Independent Verification Engine (`app/verification/verification_engine.py`) requiring fresh post-recovery observations, distinct-observation stabilization (`3` healthy observations), dependency checks, and before-and-after comparisons before resolving incidents
- False-recovery prevention, `partially_recovered` / `unstable` / `inconclusive` / `failed` classification, automatic escalation (`escalate_incident`), rollback verification without falsely resolving incidents, and natural/human-reported recovery attribution
- 30-minute incident recurrence detection (`app/detection/deduplication.py`), verified Automation Success Rate & MTTR KPIs (`dashboard.py`, `verifications.py`), and `VerificationPanel.tsx` in Client Admin `/client/recovery`

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS v4, React Router, Lucide React, Recharts, `@xyflow/react`
- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic, Pydantic Settings
- **Database & Migrations:** Standalone PostgreSQL 18, SQLAlchemy 2.0, Psycopg 3, Alembic
- **Testing & Quality:** Pytest, HTTPX, Vitest, Testing Library, ESLint, TypeScript strict mode

## Repository Structure

```text
OBSIDIAN AI/
├── frontend/               # React + Vite + TypeScript operations UI
├── backend/                # Python + FastAPI + SQLAlchemy API server
│   ├── app/
│   │   ├── api/routes/     # FastAPI endpoints (/api/health, /api/ready, /api/v1/system/status)
│   │   ├── config/         # Pydantic Settings environment configuration
│   │   ├── core/           # Middleware & centralized exception handlers
│   │   ├── database/       # SQLAlchemy engine, session factory, health checks
│   │   ├── integrations/   # Future AI & target-system interface contracts
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic response schemas
│   │   ├── utils/          # Standard JSON envelope helpers
│   │   └── main.py         # FastAPI application factory & lifespan
│   ├── tests/              # Pytest test suite
│   └── requirements.txt
├── database/               # Dedicated database management & migrations
│   ├── migrations/         # Alembic migration environment & versions
│   ├── seeds/              # Future seed scripts and fixtures
│   ├── scripts/            # Configurable PostgreSQL start/stop/status/backup scripts
│   ├── alembic.ini         # CWD-independent Alembic configuration
│   └── README.md
├── docs/                   # Architecture, roadmap, schema, API contracts, and ADRs
└── package.json            # Root convenience scripts
```

## Prerequisites

- **Python** >= 3.12 (`3.12.10` verified)
- **Node.js** >= 20.0.0 (`v24.15.0` verified) and **npm** >= 10.0.0
- **PostgreSQL 18** binaries on the host machine (default `C:\Program Files\PostgreSQL\18\bin`, configurable via `OBSIDIAN_PG_BIN`)

## Setup & Installation

1. **Frontend dependencies:**
   ```bash
   npm install
   ```

2. **Backend Python virtual environment:**
   ```bash
   python -m venv backend/.venv
   backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
   ```

3. **Dedicated PostgreSQL Instance (`database/data/`):**
   - Start PostgreSQL: `npm run db:start` (or `database/scripts/start-postgres.ps1`)
   - Check status: `npm run db:status`
   - Stop cleanly before disconnecting the drive: `npm run db:stop`

4. **Apply Alembic migrations:**
   ```bash
   npm run db:migrate
   ```

5. **Bootstrap initial Project Admin account (secure CLI, no hardcoded passwords):**
   ```bash
   cd backend
   .\.venv\Scripts\python.exe -m app.cli.bootstrap_admin
   ```

## Portability & Running on Another Computer

If moving the `OBSIDIAN AI` project directory or its hard disk to another Windows computer:
1. Ensure **PostgreSQL 18** (same major version `18.x` for binary data-directory compatibility), **Python 3.12+**, and **Node.js 20+** are installed on the host.
2. Database scripts resolve `database/data/`, `database/backups/`, and `database/logs/` relative to the repository root regardless of drive letter. Override with `OBSIDIAN_PG_DATA`, `OBSIDIAN_PG_LOG`, or `OBSIDIAN_PG_BIN` if needed.
3. Recreate `backend/.venv` if Python's host path changed, reinstall `frontend` dependencies (`npm install`) if needed, and verify `backend/.env` `DATABASE_URL` port (`5433`) matches `postgresql.conf`.
4. **Always run `npm run db:stop` before disconnecting the hard disk.** Never copy `database/data/` while PostgreSQL is running.

## Backup & Restoration

- **Backup:** Run `npm run db:backup` (uses `pg_dump -F c` into `database/backups/`).
- **Restore:** Create a target database and run `pg_restore -h localhost -p 5433 -U obsidian_user -d <target_db> --no-owner --no-privileges <backup.dump>`.

## Development Commands

| Command | Description |
|---|---|
| `npm run dev` | Run frontend (`:5173`) and FastAPI backend (`:5000`) concurrently |
| `npm run dev:frontend` | Start Vite dev server at `http://localhost:5173` |
| `npm run dev:backend` | Start Uvicorn FastAPI server at `http://localhost:5000` |
| `npm run dev:check` | Verify `DEV_ACCESS_ENABLED`, PostgreSQL health, and admin/client dev-session flows |
| `npm run build` | Type-check and build frontend for production |
| `npm run typecheck` | Run TypeScript strict type-checking on frontend |
| `npm run lint` | Run ESLint on frontend |
| `npm run test` | Run Pytest (backend) and Vitest (frontend) |
| `npm run db:start` | Start the dedicated PostgreSQL 18 instance on port `5433` |
| `npm run db:stop` | Safely stop the dedicated PostgreSQL 18 instance |
| `npm run db:status` | Check dedicated PostgreSQL 18 status |
| `npm run db:migrate` | Run `alembic -c database/alembic.ini upgrade head` |
| `npm run db:seed` | Run optional idempotent development seed script (`database/seeds/dev_seed.py`) |
| `npm run demo:setup` | Delegate setup to independent NOVA STORE root (`../DEMO TEST - [NOVA STORE]`) |
| `npm run demo:dev` | Start NOVA STORE from its independent project root (`:8000`, `:8001`, worker, `:5174`) |
| `npm run demo:check` | Run NOVA STORE compile-check and frontend typecheck |
| `npm run demo:test` | Run NOVA STORE independent test suite |

## Development Access Mode & Direct Workspace Routing

For local development convenience (Stages 2C–11), OBSIDIAN AI supports direct workspace routing without repeatedly entering credentials:

- **Enable locally (`backend/.env`):**
  ```env
  APP_ENV=development
  DEV_ACCESS_ENABLED=true
  ```
  Then seed the dedicated development accounts (`dev-admin@obsidian.local`, `dev-client@obsidian.local`) and `[DEV] Sandbox Corp` organization:
  ```bash
  npm run db:seed
  ```
- **Direct URLs:**
  - `http://localhost:5173/` — Development workspace selection page (`Project Admin`, `Client Admin`, `Sign In`)
  - `http://localhost:5173/admin` — Automatically establishes a `PROJECT_ADMIN` session and redirects to `/admin/overview`
  - `http://localhost:5173/client` — Automatically establishes a `CLIENT_ADMIN` session and redirects to `/client/overview`
  - `http://localhost:5173/login` — Standard email/password login page
- **Security & Limitations:**
  - Disabled by default when `DEV_ACCESS_ENABLED` is omitted or `false`, rejected at startup if `APP_ENV=production`, and restricted to local loopback interfaces.
  - Uses standard HTTP-only `obsidian_session` cookies, CSRF tokens, RBAC, organization isolation, and audit logging.
  - Because `obsidian_session` is a browser-wide cookie, simultaneous Project Admin and Client Admin sessions in the same browser require independent browser profiles (or use the profile menu's **Development Mode** switcher).
- **Production Configuration (Mandatory for Stage 12):**
  ```env
  APP_ENV=production
  DEV_ACCESS_ENABLED=false
  ```


## Stage 10 — Business Impact Intelligence, Operational Analytics, Audit & Reporting
- **Analytics & Reporting:** Centralized operational KPIs, infrastructure reliability, incident intelligence, recovery effectiveness, overlapping-interval business impact analysis, chronological incident timelines, `fpdf2` PDF reports, and formula-safe CSV exports under `/api/v1/analytics/*`, `/client/reports`, and `/admin/analytics`.
- **Metric Definitions:** See [`docs/ANALYTICS_METRIC_DEFINITIONS.md`](docs/ANALYTICS_METRIC_DEFINITIONS.md).


## Stage 11 — System Integration, Verification & Performance
- **System Verification Docs:** [`docs/SYSTEM_TEST_MATRIX.md`](docs/SYSTEM_TEST_MATRIX.md), [`docs/STAGE_11_DEFECT_REGISTER.md`](docs/STAGE_11_DEFECT_REGISTER.md), [`docs/PERFORMANCE_BASELINE.md`](docs/PERFORMANCE_BASELINE.md), [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).
- **Verified Baseline:** **33/33** OBSIDIAN backend tests, **14/14** OBSIDIAN frontend tests, **2/2** NOVA STORE tests (**49/49** total), TypeScript, ESLint, Vite build, and Playwright browser checks passing.


## Stage 12 — Mandatory Authentication, Security & Deployment Readiness
- **Mandatory Authentication:** Direct development-session bypass (`POST /api/v1/auth/dev-session`) is permanently removed; `npm run readiness:check` verifies PostgreSQL, migrations, and mandatory auth.
- **Guides:** [`docs/INSTALLATION_GUIDE.md`](docs/INSTALLATION_GUIDE.md), [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md), [`docs/SECURITY_ARCHITECTURE.md`](docs/SECURITY_ARCHITECTURE.md), [`docs/JURY_DEMO_SCRIPT.md`](docs/JURY_DEMO_SCRIPT.md), [`docs/TROUBLESHOOTING_GUIDE.md`](docs/TROUBLESHOOTING_GUIDE.md), [`docs/FINAL_READINESS_CHECKLIST.md`](docs/FINAL_READINESS_CHECKLIST.md).
