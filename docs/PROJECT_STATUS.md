# OBSIDIAN AI — Project Status

**Current Stage:** Stage 2A — Authentication, Role-Based Access & Client Management (Complete)
**Last Updated:** 2026-12-03

## Completed Tasks (Stage 2A)

- Implemented `users`, `organizations`, `organization_memberships`, `target_environments`, and `auth_sessions` SQLAlchemy models + `organization_id`/`environment_id` ownership on `services`, `incidents`, and `audit_events`.
- Applied Alembic migration `0003_authentication_and_organizations` (head) after pre-migration backup (`obsidian_ai_20261203_113359.dump`).
- Implemented Argon2id password hashing (`argon2-cffi`), HTTP-only `obsidian_session` cookies, SHA-256 hashed tokens, `X-CSRF-Token` validation, sliding-window login rate limiting, and `PROJECT_ADMIN` / `CLIENT_ADMIN` RBAC.
- Removed legacy `OPERATOR_API_TOKEN` bypass from `backend/.env` and all endpoints.
- Implemented Auth APIs (`/api/v1/auth/*`), Client & Environment Management APIs (`/api/v1/organizations/*`, `/api/v1/environments/*`), and strict organization data isolation across Services, Dependencies, Topology, Incidents, Evidence, Dashboard Summary, and Audit APIs.
- Added secure Project Admin bootstrap CLI (`app/cli/bootstrap_admin.py`) and optional isolation fixtures (`database/seeds/stage2a_isolation_seed.py`).
- Implemented minimalist light-mode `/login` page, `AuthContext`, CSRF-aware `apiClient`, Vite `/api` same-origin proxy, `ProtectedRoute`, and role-specific `/admin/*` & `/client/*` workspace shells.

## Verified Functionality

- `alembic -c database/alembic.ini current`: `0003_authentication_and_organizations (head)`
- `npm run test`: **15/15** Pytest backend tests + **3/3** Vitest frontend tests passing
- `npm run backend:check`, `npm run typecheck`, `npm run lint`, and `npm run build`: All passing
- Live FastAPI probe: `/api/health`, `/api/ready`, `/api/v1/system/status` return `200 OK`; unauthenticated `/api/v1/auth/me`, `/api/v1/organizations`, `/api/v1/services`, `/api/v1/incidents` return `401 Unauthorized`.

## Remaining Dependencies & Blockers

- **Stage 2B / 2C Dependency (Not a Stage 2A Blocker):** Approved UI reference images `docs/design/PROJECT_ADMIN_UI.png` and `docs/design/CLIENT_ADMIN_UI.png` are not yet present in the repository.

## Deliberately Deferred Features

- Stage 2B Project Admin UI & Stage 2C Client Admin UI (Recharts / `@xyflow/react`)
- Separate Demo IT Environment, LLM investigation, monitoring, runbook execution, safety engine, and analytics (Stages 3–10)
