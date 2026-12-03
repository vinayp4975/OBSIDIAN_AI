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

## ADR-009: Temporary Local-Only Development Access Mode & Direct Workspace Routing
- **Decision:** Provide an opt-in local-only development access mode (`APP_ENV=development` and `DEV_ACCESS_ENABLED=true`, disabled by default and rejected at startup in `production`) that issues standard HTTP-only + CSRF `AuthSession` cookies for seeded dev identities (`dev-admin@obsidian.local` / `dev-client@obsidian.local`) via `POST /api/v1/auth/dev-session` on loopback interfaces.
- **Rationale:** Accelerates Stage 3–11 development and testing across `/`, `/admin`, and `/client` without weakening backend authorization, organization isolation, or audit logging. Simultaneous Admin and Client sessions in one browser require separate browser profiles due to shared `obsidian_session` cookies. Mandatory removal/disabling is enforced as a Stage 12 release gate.

## ADR-010: In-Process Background Monitoring Scheduler with PostgreSQL Advisory Lock
- **Decision:** Run `MonitoringScheduler` inside the FastAPI lifespan using `asyncio`, bounded `asyncio.Semaphore`, and PostgreSQL `pg_try_advisory_lock(84729103)` rather than introducing Celery/Redis/Prometheus.
- **Rationale:** Keeps the modular monolith lightweight for hackathon deployment, prevents duplicate schedulers during Uvicorn `--reload`, isolates per-service collector exceptions, and stores bounded 7-day telemetry directly in PostgreSQL 18.

## ADR-010: Single-Leader Background Monitoring & Deterministic Heuristic Scoring
- **Decision:** Run a lightweight in-process `MonitoringScheduler` guarded by a PostgreSQL advisory lock (`84729103`) and `asyncio.Lock` rather than Celery/Redis/Prometheus, enforce `MONITORING_ALLOWED_HOSTS` SSRF allowlisting on all collectors, and keep severity/priority scoring (`0–100`) deterministic and explainable without LLM calls.
- **Rationale:** Preserves modular monolith simplicity, prevents duplicate schedulers under Uvicorn reload, protects internal networks, and ensures Stage 4 AI investigation builds on auditable, evidence-backed incident records.

## ADR-011: Hybrid Deterministic + Structured LLM Investigation Architecture
- **Decision:** Keep evidence collection, redaction, `E###` citation validation, evidence-support scoring (`0–100`), historical similarity retrieval, and blast radius graph traversal in deterministic Python modules, while using Gemini/OpenAI solely for structured JSON root-cause reasoning and advisory recommendations.
- **Rationale:** Prevents prompt-injection execution, eliminates fabricated evidence citations, preserves deterministic behavior when external LLM providers are unavailable or unconfigured, and keeps safety/approval gates strictly outside LLM control.

## ADR-012: Hybrid Infrastructure Integration, Scoped Ingestion Keys & Demo IT Environment Contract (Stage 4A)
- **Context:** As a B2B SaaS platform, OBSIDIAN AI cannot rely on manual incident reporting or privileged shell/Docker access to customer environments. Customers need both zero-friction URL onboarding and deeper API/telemetry integration, while Stage 9 will connect an isolated Demo IT Environment through the same contract.
- **Decision:**
  1. **Two-Tier Onboarding:** Support **Quick Connect** (Website URL -> auto environment + HTTP `MonitoringConfiguration`) and **Advanced Connect** (Integration API URL + optional auth credential + manifest service/dependency discovery + SHA-256 hashed `X-Obsidian-Integration-Key`).
  2. **Scoped Ingestion & Idempotency:** Inbound `/api/v1/ingest/{webhooks,heartbeat,logs}` authenticate strictly via `X-Obsidian-Integration-Key` bound to a single `organization_id` + `environment_id` and deduplicate receipts using `ingestion_event_receipts`.
  3. **Demo IT Environment Contract (Stage 9):** Stage 9's Demo IT Environment will expose `GET /manifest`, `GET /health`, `POST /recover/{action}` (restricted allowlisted actions), and push webhooks/logs/heartbeats to OBSIDIAN using an Advanced Connect `X-Obsidian-Integration-Key`.
  4. **Honest Notification Delivery:** In-app notifications are persisted with fingerprint deduplication (`notifications`); email delivery attempts log `unconfigured` in `notification_delivery_attempts` whenever `SMTP_HOST`/`SMTP_FROM_EMAIL` are absent.
- **Rationale:** Establishes a realistic, secure SaaS onboarding boundary now and guarantees that Stage 9's Demo IT Environment integrates using the exact same customer-facing contract.

## ADR-013: Deterministic Runbook Intelligence, Non-Mutating What-If Simulation & Stage 6–9 Contracts (Stage 5)
- **Context:** Stage 5 introduces recovery planning without executing infrastructure changes, requiring deterministic safety boundaries, honest representation of unavailable capabilities/history, and immutable plan revisions for future approvals.
- **Decision:**
  1. **Predefined Action Identifiers Only:** `RunbookStep.action_key` is restricted to `ALLOWED_ACTION_KEYS`; arbitrary shell/DB/script commands are rejected.
  2. **Deterministic Heuristic Matching & Capability Gate:** Matching uses a documented 100-point heuristic (Category 25 + Service Type 20 + Evidence 25 + Capability 20 + Verified History 10). Missing mandatory capabilities or Quick Connect read-only environments block execution eligibility regardless of numerical score.
  3. **Non-Mutating What-If & Dry-Run:** Both `POST /api/v1/incidents/{id}/what-if` and dry-run previews perform zero infrastructure or incident-state mutations and never display predicted services as verified healthy.
  4. **Stage 6–9 Integration Contracts:** Stage 6 binds client approvals to exact `(recovery_plan_id, plan_revision, content_hash)` and enforces `AgentPolicy`; Stage 7 executes only `ALLOWED_ACTION_KEYS` against validated Stage 4A capabilities; Stage 8 independently writes `VerificationResult` rows before resolving incidents; Stage 9 Demo IT Environment integrates via Advanced Connect capabilities.
- **Rationale:** Preserves explainability, prevents LLM hallucination from authorizing actions, and guarantees clean stage separation.

## ADR-014: Deterministic Safety Gate, Policy Precedence & Immutable Approval Binding (Stage 6)
- **Context:** Stage 6 introduces the authorization boundary between recovery planning (Stage 5) and future execution (Stage 7). Neither AI confidence, readiness scores, nor human approval may bypass mandatory safety checks.
- **Decision:**
  1. **Fail-Closed Safety Gate:** Every `RecoveryPlan` passes through `evaluate_safety_gate` (`app/safety/safety_gate.py`). Any failed or unknown mandatory check results in `blocked` or `escalation_required`, regardless of readiness score or mode.
  2. **Strict Policy Precedence:** Effective policies resolve in order: Mandatory System Hard-Blocks > Global Policy > Organization Policy > Environment Policy > Active Human Controls. Client preferences can tighten but never weaken global limits (`422 POLICY_WEAKENING_FORBIDDEN`).
  3. **Immutable Approval Binding:** `Approval` rows bind to `(recovery_plan_id, plan_revision, plan_content_hash, policy_revision)` with `SELECT ... FOR UPDATE` concurrency safety and 15-minute UTC expiration. Plan or policy changes supersede prior approvals.
  4. **Stage 7 Authorization Contract:** `check_stage7_execution_authorization(db, recovery_plan_id)` re-evaluates all mandatory checks, plan integrity, pause/takeover state, budgets, and valid approval server-side immediately before Stage 7 execution.
- **Rationale:** Guarantees deterministic, auditable, non-bypassable operational safety.

## ADR-015: Controlled Sandbox Execution, Circuit Breaker & Stage 8 Handoff Contract (Stage 7)
- **Context:** Stage 7 activates actual recovery action dispatch while strictly isolating production infrastructure and preserving Stage 8's independent verification boundary.
- **Decision:**
  1. **Sandbox-Only & Registry-Only Execution:** `reserve_execution` rejects `production` environments (`PRODUCTION_EXECUTION_FORBIDDEN`), Quick Connect environments, and any action outside `ACTION_REGISTRY`.
  2. **Atomic Reservation vs. External Dispatch:** Database locks are never held across external HTTP calls; `ExecutionStep.dispatched` is persisted before calling the adapter so restart reconciliation marks in-flight mutating steps `outcome_uncertain` rather than blindly repeating them.
  3. **Persistent Circuit Breaker:** `InfrastructureConnection` tracks `circuit_state` (`closed`/`open`/`half_open`) and opens after 3 consecutive failures (60s cooldown).
  4. **Stage 8 Verification Handoff:** Successful execution transitions `Execution.status` to `awaiting_verification` and `Incident.status` to `verifying` (never `resolved`), persisting `verification_handoff` for Stage 8.
- **Rationale:** Prevents duplicate/unsafe mutations, contains failing integrations, and separates action completion from verified service health.

## ADR-016: Independent Recovery Verification, Stabilization & Verified Metrics (Stage 8)
- **Context:** Action completion does not prove infrastructure recovery. Resolving incidents on action response or stale telemetry creates false recovery and corrupts MTTR/automation metrics.
- **Decision:**
  1. **Fresh Deduplicated Observations:** `evaluate_verification` accepts only observations newer than `boundary_timestamp` and deduplicates by observation ID in `seen_observation_ids`.
  2. **Stabilization & Reset:** Verified resolution requires `stabilization_observed_count >= 3` distinct healthy observations; any fresh unhealthy observation resets stabilization to `0` (`unstable`).
  3. **Dependency & Attribution Separation:** Unhealthy hard dependencies yield `partially_recovered`; rollback verification does not resolve the original incident; natural/human recovery is attributed separately and excluded from `automation_success_rate` numerator.
  4. **Stage 9 Integration Contract:** Stage 9 Demo IT Environment will emit independent `/health` probes, structured logs, and metrics through Advanced Connect so Stage 8 verifies genuine external app recovery end-to-end.
- **Rationale:** Ensures closed-loop reliability, prevents false recovery, and keeps operational KPIs honest.

### ADR-017: Independent NOVA STORE Sandbox & Scoped Credentials (Stage 9)
- **Decision:** Run NOVA STORE (`E:\DEMO TEST - [NOVA STORE]\`) as a completely separate application stack (`:5174`, `:8000`, `:8001`, worker) with an isolated `nova_store` PostgreSQL database and strictly separated monitoring, recovery, and simulator bearer tokens, communicating with OBSIDIAN AI solely via documented integration/ingestion APIs.
- **Rationale:** Proves genuine multi-source incident awareness, prevents simulator shortcuts from bypassing OBSIDIAN's detection/investigation/verification pipeline, and enforces least-privilege credential boundaries.

### ADR-018: Explicit Infrastructure Error States Over Silent `/login` Redirects (Stage 9B)
- **Decision:** Distinguish backend/database unavailability and dev-session initialization failures in `AuthContext` and `ProtectedRoute` with an explicit diagnostic panel and Retry action, rather than falling back to `/login` when `DEV_ACCESS_ENABLED=true`.
- **Rationale:** Prevents transient DB/backend startup races or IPv6 proxy mismatches (`localhost` vs `127.0.0.1`) from locking developers out of workspaces during Stages 3–11 while keeping backend authentication and Stage 12 production enforcement intact.


### ADR-019: Centralized Analytics Engine, Honest Missing-Data & Sampled Availability (Stage 10)
- **Decision:** Centralize all KPI, reliability, incident intelligence, recovery effectiveness, business impact, and reporting calculations in `backend/app/analytics/engine.py` and `backend/app/analytics/reporting.py`, returning explicit `available: false` with `unavailable_reason` instead of fabricating zeros, merging overlapping downtime intervals per service, separating unconfigured cost models from sandbox demo estimates, and generating server-side PDFs (`fpdf2`) and formula-injection-safe CSV exports.
- **Rationale:** Ensures every UI panel, PDF report, and CSV export shares identical definitions, preserves organization isolation, and avoids misleading financial or uptime claims.


### ADR-020: Detached PostgreSQL Startup & Loopback Proxy Bypass (Stage 11)
- **Decision:** Launch `pg_ctl.exe start` via `Win32_Process.Create` with bounded `pg_isready` polling in `database/scripts/start-postgres.ps1`, and set `trust_env=False` on internal/client integration `httpx` clients while keeping `trust_env=True` on the external LLM provider adapter.
- **Rationale:** Prevents temporary terminal job objects from terminating PostgreSQL 18 on shell exit and prevents system `HTTP_PROXY` settings from intercepting `127.0.0.1` loopback integration traffic.


### ADR-021: Permanent Removal of Direct Development Access & Mandatory Authentication (Stage 12)
- **Decision:** Permanently remove `POST /api/v1/auth/dev-session`, `DevWorkspaceSelectPage`, and frontend workspace-switch shortcuts, and hardcode `Settings.is_dev_access_active()` to `False` so setting an obsolete `DEV_ACCESS_ENABLED=true` cannot restore unauthenticated privileged access.
- **Rationale:** Ensures every workspace and API boundary enforces genuine Argon2id + HTTP-only cookie + CSRF + RBAC + organization-membership authentication prior to hackathon demonstration and deployment.
