# Architectural Decisions Record (ADR)

## ADR-001: Standalone PostgreSQL on Project Hard Disk (`E:\OBSIDIAN_DATABASE\data`)
- **Decision:** Use standalone PostgreSQL 18 with a dedicated data directory on `E:\OBSIDIAN_DATABASE\data` (port `5433`), avoiding Supabase and any host `C:` database storage.
- **Rationale:** Keeps persistent operational data co-located with the project drive, avoids disturbing the host's existing PostgreSQL instance on port `5432`, and keeps credentials strictly on the backend.

## ADR-002: Python + FastAPI Backend (Superseding Node.js/Express)
- **Decision:** Migrate the backend from Node.js/Express/TypeScript/Prisma to Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2.0, Psycopg 3, Alembic, Pydantic Settings, and Pytest.
- **Rationale:** Provides native Python ecosystem alignment for future AI investigation, structured Pydantic outputs, and clean async API ergonomics while preserving all existing frontend API contracts.

## ADR-003: Frontend Stack (React + Vite + TypeScript + Tailwind CSS)
- **Decision:** Keep React 19, Vite, TypeScript strict mode, Tailwind CSS v4, and React Router on the frontend.
- **Rationale:** Preserves the dark-mode operations command center shell and all seven navigation routes without disruption.

## ADR-004: Modular Monolith Architecture
- **Decision:** Organize the repository into four top-level components—`frontend/`, `backend/`, `database/`, and `docs/`—with clear internal module boundaries (`integrations/ai`, `integrations/target_system`).
- **Rationale:** Maximizes hackathon velocity and reliability while keeping database migrations, seeds, and lifecycle scripts cleanly separated from backend application logic.

## ADR-005: Independent Future Demo IT Environment
- **Decision:** Keep the future Demo IT Environment completely separate (own lifecycle and database) and defer its creation.
- **Rationale:** Ensures target-system failures or chaos scenarios cannot crash or corrupt OBSIDIAN AI itself.

## ADR-006: Deterministic Backend Safety Control
- **Decision:** Keep all safety-critical authorization and runbook execution gates in deterministic Python backend policies rather than AI prompts.
- **Rationale:** Guarantees explainable, auditable, and bounded autonomous behavior.

## ADR-007: Concurrency-Safe Incident Numbers & Fixture Isolation
- **Decision:** Generate `incident_number` (`INC-XXXX`) using PostgreSQL sequence `incident_number_seq`, and flag development seed records with `is_seed = true`.
- **Rationale:** Prevents race conditions under concurrent requests and keeps development fixtures excluded from operational dashboard totals by default.

## ADR-008: Session-Based Auth, Argon2id & Organization Isolation (Superseding Operator Token)
- **Decision:** Replace `OPERATOR_API_TOKEN` with Argon2id password hashing, HTTP-only `obsidian_session` cookies, `SHA-256` hashed server-side `auth_sessions`, `X-CSRF-Token` validation, and strict `PROJECT_ADMIN` / `CLIENT_ADMIN` organization scoping.
- **Rationale:** Prevents token bypasses, protects browser sessions against XSS/CSRF, and enforces multi-client data isolation in PostgreSQL and FastAPI.
