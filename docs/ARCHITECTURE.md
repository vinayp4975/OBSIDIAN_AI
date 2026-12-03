# OBSIDIAN AI — System Architecture

## 1. Architectural Style

OBSIDIAN AI is structured as a **modular monolith** with four clearly separated top-level directories—`frontend/`, `backend/`, `database/`, and `docs/`—backed by a dedicated standalone **PostgreSQL 18** database stored at `database/data/`.

## 2. Frontend Architecture (`frontend/`)

- **Framework:** React 19 + TypeScript + Vite
- **Styling & Visualization:** Tailwind CSS v4 + Apple-inspired minimalist light-mode design tokens (`src/styles/tokens.css`), Recharts (`IncidentTrendChart`), and `@xyflow/react` (`TopologyGraph`)
- **Workspaces:** Shared React + FastAPI codebase serving `/login`, `/admin/*` (`PROJECT_ADMIN` — 10 operational sections), and `/client/*` (`CLIENT_ADMIN` — 9 organization-scoped sections) with strict server-side organization isolation
- **Routing:** React Router v7 with seven operational routes (`/`, `/incidents`, `/investigation`, `/runbooks`, `/failure-simulator`, `/agent-control`, `/audit`)
- **API Integration:** Centralized `apiGet` client (`src/services/apiClient.ts`) with `AbortController` timeouts, structured error envelopes (`ApiClientError`), and live status polling (`useSystemStatus`)

## 3. Backend Architecture (`backend/`)

- **Runtime & Framework:** Python 3.12 + FastAPI + Uvicorn
- **Configuration:** Pydantic Settings (`app/config/settings.py`) loading `backend/.env` with strict validation of `DATABASE_URL` and zero secret leakage
- **Middleware & Error Handling:** `CORSMiddleware` (`FRONTEND_ORIGIN`), `SecurityHeadersMiddleware`, `RequestLoggingMiddleware` (with `X-Request-ID` correlation), and centralized exception handlers (`app/core/exceptions.py`) returning standard `{ "success": false, "error": ... }` envelopes
- **Authentication & RBAC:** Argon2id password hashing (`app/core/security.py`), HTTP-only `obsidian_session` cookies with SHA-256 hashed tokens in `auth_sessions`, `X-CSRF-Token` validation, sliding-window login rate limiting, and FastAPI role/organization guards (`app/core/auth.py`, `app/services/org_scope.py`)
- **Workspaces:** Shared React + FastAPI codebase serving `/login`, `/admin/*` (`PROJECT_ADMIN`), and `/client/*` (`CLIENT_ADMIN`) with strict server-side organization isolation
- **Operational Services:** Atomic audit event recording with sensitive-key redaction (`app/services/audit_service.py`) and deterministic incident lifecycle transition enforcement (`app/services/incident_lifecycle.py`)
- **Monitoring & Detection Pipeline (Stage 3):**
  - `app/monitoring/scheduler.py` — Independent background `MonitoringScheduler` with PostgreSQL advisory lock (`84729103`), `asyncio.Lock` overlap guard, bounded concurrency (`5`), and `10s` interval
  - `app/monitoring/collectors/` — `HttpServiceCollector`, `DatabaseServiceCollector`, `WorkerHeartbeatCollector` with `MONITORING_ALLOWED_HOSTS` allowlist SSRF validation
  - `app/monitoring/health_evaluator.py` & `metrics_processor.py` — Failure/recovery hysteresis (`3`/`2`), availability stats (only when `>= 3` samples), and 7-day retention cleanup (preserving `evidence` and `audit_events`)
  - `app/detection/` — `detection_engine.py`, `severity_engine.py`, `priority_engine.py` (0–100 `P0–P3`), `deduplication.py`, and cycle-safe `correlation.py`
- **AI Investigation & Blast Radius (Stage 4):**
  - `app/integrations/llm/` — Provider-independent `GeminiLlmProvider` & `OpenAILlmProvider` structured JSON clients with `stage4_v1` untrusted-data prompt isolation
  - `app/investigation/` — Persistent `InvestigationScheduler` (advisory lock `84729104`), `engine.py`, `context_builder.py` (`E001...` redaction & context hashing), `evidence_validator.py`, `confidence_engine.py` (0–100 evidence-support score), and `incident_memory.py`
  - `app/services/blast_radius.py` — Cycle-safe downstream dependency traversal distinguishing origin, observed affected, potentially affected, and unknown services
- **Future Module Boundaries:**
  - `app/integrations/ai/contracts.py` — Provider-independent `AiProviderAdapter` protocol
  - `app/integrations/target_system/contracts.py` — `TargetSystemAdapter` protocol for the future independent Demo IT Environment

## 4. PostgreSQL Database Architecture

- **Engine:** Standalone PostgreSQL 18 (`database/data/`, port `5433`, database `obsidian_ai`, role `obsidian_user`, backups in `database/backups/`)
- **Isolation:** Runs independently of any host `C:` PostgreSQL instance on port `5432`; data directory lives outside the Git repository
- **ORM & Migrations:** SQLAlchemy 2.0 + Psycopg 3 (`backend/app/database/session.py`) + Alembic (`database/alembic.ini` & `database/migrations/`)
- **Lifecycle & Backups:** Configurable PowerShell scripts in `database/scripts/` (`start-postgres.ps1`, `stop-postgres.ps1`, `status-postgres.ps1`, `backup-postgres.ps1`)
- **Resilience:** If `DATABASE_URL` is unconfigured or PostgreSQL is unreachable, FastAPI boots cleanly and reports `unconfigured` or `unhealthy` on `/api/ready` and `/api/v1/system/status`

## 5. Planned AI & Operational Safety Principles

1. **AI Advisory Only:** Future AI integrations (Gemini / OpenAI) will produce structured investigation outputs via Pydantic schemas.
2. **Deterministic Safety Gate:** All authorization, blast-radius thresholds, and execution approvals are enforced deterministically in Python backend policies—never delegated to LLM output.
3. **Target Environment Isolation:** The future Demo IT Environment will run as a separate service with its own database.

## 6. Stage 3 Monitoring, Detection & Prioritization Architecture

- **Scheduler (`app/monitoring/scheduler.py`):** Runs in FastAPI lifespan with `asyncio.Lock` overlap prevention, PostgreSQL advisory leader lock (`84729103`) to prevent duplicate schedulers under Uvicorn reload/multi-worker, bounded concurrency (`MONITORING_MAX_CONCURRENT_CHECKS=5`), per-service exception isolation, and configurable `MONITORING_INTERVAL_SECONDS=10`.
- **Collectors (`app/monitoring/collectors/`):** `HttpServiceCollector`, `DatabaseServiceCollector`, and `WorkerHeartbeatCollector` emit `CollectorObservation` records. Targets must be approved (`is_approved=True`) and match `MONITORING_ALLOWED_HOSTS` (SSRF protection).
- **Health & Metrics (`health_evaluator.py`, `metrics_processor.py`):** Hysteresis (`failure_threshold=3`, `recovery_threshold=2`), grace period, maintenance suppression, honest `Unavailable` reporting when telemetry is absent, and 7-day retention on raw `health_checks`, `metric_samples`, and `service_logs` (preserving `evidence` and `audit_events`).
- **Detection & Prioritization (`app/detection/`):** Evaluates 6 detection categories + log-based security anomalies, deduplicates via deterministic `deduplication_key` + partial unique index `uq_incidents_active_dedup_key`, correlates via cycle-safe BFS over `service_dependencies`, and computes explainable `severity_explanation` + 0–100 `priority_breakdown` (`P0`–`P3`).
- **Stage 4 / Stage 8 / Stage 9 Contracts:** Stage 4 reads `Incident`, `Evidence`, `IncidentCorrelation`, `MetricSample`, and `ServiceLog` without re-collecting raw probes; Stage 8 independently verifies recovery before transitioning `detected` -> `resolved`; Stage 9 replaces `/api/v1/dev/test-target/*` with the isolated Demo IT Environment.

## 7. Stage 4A Hybrid Infrastructure Integration & Notification Architecture

- **Workspace Separation (`frontend/src/config/navigation.ts`):** `PROJECT_ADMIN` is scoped strictly to 6 platform-level views (`/admin/overview`, `/admin/clients`, `/admin/monitoring`, `/admin/runbooks`, `/admin/analytics`, `/admin/settings`), while `CLIENT_ADMIN` operates 10 organization-scoped views including `Failure Simulator` (`/client/failure-simulator`, displaying `"Sandbox environment not connected"` until Stage 9).
- **Hybrid Onboarding (`app/api/routes/connections.py`):**
  - **Quick Connect:** Accepts an approved `website_url`, provisions an `Environment` + `Service` + `MonitoringConfiguration`, executes an initial `HttpServiceCollector` probe, and records an `InfrastructureConnection`.
  - **Advanced Connect:** Validates an `integration_api_url` against `MONITORING_ALLOWED_HOSTS`, fetches `/manifest` (`services`, `dependencies`, `capabilities`), encrypts outbound credentials using `INTEGRATION_ENCRYPTION_KEY`, and issues a one-time `X-Obsidian-Integration-Key` (stored as SHA-256 hash).
- **Scoped Ingestion (`app/api/routes/ingest.py`):** Validates `X-Obsidian-Integration-Key`, checks `ingestion_event_receipts` for idempotency, normalizes inbound webhooks, worker heartbeats, and structured logs, and feeds `evaluate_and_record_health` / `detect_and_prioritize_for_service`.
- **Notification Engine (`app/services/notification_service.py`):** Persists deduplicated in-app `Notification` records on incident detection, severity escalation, recovery resolution, investigation completion, and connection errors; evaluates per-user `NotificationPreference` rules; and logs `NotificationDeliveryAttempt` rows (`in_app: sent`, `smtp: unconfigured` when SMTP settings are absent).

## 8. Stage 5 Runbook Intelligence, What-If Simulator & Recovery Planning Architecture

- **Predefined Runbook Library (`app/recovery/library.py`):** Seeds 5 versioned templates (`web-app-availability-recovery`, `api-service-recovery`, `database-connectivity-recovery`, `background-worker-recovery`, `performance-degradation-assessment`) using strictly `ALLOWED_ACTION_KEYS`.
- **Capability Validation (`app/recovery/capability_validator.py`):** Validates `InfrastructureConnection` capabilities (`advertised`, `validated`, `permitted_by_policy=False` in Stage 5, `unavailable`). Quick Connect environments remain strictly read-only.
- **Matching Engine (`app/recovery/matching_engine.py`):** Deterministic 100-point heuristic (`Category 25 + Service Type 20 + Evidence 25 + Capability 20 + Verified History 10`). Only `VerificationResult(verified)` records contribute to historical success counts.
- **What-If Simulator & Dry-Run (`app/recovery/what_if_simulator.py`, `planner.py`):** Cycle-safe dependency impact analysis over `calculate_blast_radius` + upstream `ServiceDependency`, distinguishing Current Infrastructure observations from Predicted Scenario potential effects (`purple_outline`, `verification_required`). Zero infrastructure mutations.
- **Versioned Plans (`app/recovery/planner.py`):** Computes SHA-256 `context_hash` (duplicate prevention) and `content_hash` (immutable revision binding), automatically triggered after completed investigations (`engine.py`) and via `/api/v1/incidents/{id}/recovery-plans/evaluate`.
- **Stage 6–9 Contracts:** Stage 6 binds approvals to `(recovery_plan_id, plan_revision, content_hash)` and enforces `AgentPolicy`; Stage 7 executes `ALLOWED_ACTION_KEYS` via validated Stage 4A capabilities; Stage 8 writes `VerificationResult` independently; Stage 9 Demo IT Environment connects via Advanced Connect.

## 9. Stage 6 Safety Gate, Policy Engine & Approval Architecture

- **Centralized Safety Gate (`app/safety/safety_gate.py`):** Evaluates organization/environment ownership, active service, plan `content_hash` integrity, `ALLOWED_ACTION_KEYS`, non-Quick-Connect validated capabilities, evidence freshness/sufficiency, mandatory preconditions (fail-closed on `unknown`), human takeover, automation pause, global/org policy limits, and execution budgets.
- **Readiness Engine (`app/safety/readiness_engine.py`):** Computes deterministic 0–100 engineering readiness (Evidence 25 + Runbook 15 + Preconditions 20 + Capability 15 + Impact 15 + Rollback/Verification 10). Never authorizes execution by score alone.
- **Policy Precedence (`app/safety/policy_engine.py`):** Mandatory System Hard-Blocks > Global Policy > Organization Policy > Environment Policy > Active Human Controls. Client preferences cannot weaken global limits.
- **Human Approvals & Stage 7 Contract (`app/safety/approval_engine.py`):** Locks `Approval` rows via `SELECT ... FOR UPDATE`, enforces 15-minute UTC expiration (`expire_outdated_approvals` in `InvestigationScheduler`), binds to exact `(recovery_plan_id, plan_revision, content_hash, policy_revision)`, and exposes `check_stage7_execution_authorization` for future Stage 7 execution.

## 10. Stage 7 Controlled Recovery Execution, Circuit Breaker & Rollback Architecture

- **Action Registry (`app/execution/action_registry.py`):** Maps every `ALLOWED_ACTION_KEY` to `is_mutating`, `required_capability`, `supported_service_types`, `retry_safe`, `max_retries`, and `rollback_action_key`. Rejects unregistered actions (`UNREGISTERED_ACTION_KEY`).
- **Client Recovery Adapter (`app/execution/client_adapter.py`):** Enforces `MONITORING_ALLOWED_HOSTS` SSRF allowlist, attaches `X-Obsidian-Idempotency-Key` & `X-Obsidian-Execution-Id`, reconciles timeouts via `/recover/status/{idempotency_key}`, and classifies unresolved timeouts as `uncertain`.
- **Execution Engine & Worker (`app/execution/engine.py`, `InvestigationScheduler`):** Atomically reserves `Execution` (`uq_executions_active_incident`), blocks `production` targets (`PRODUCTION_EXECUTION_FORBIDDEN`), re-checks pause/takeover/circuit breaker before every step, bounds transient retries (`max_retries <= 2`), reconciles interrupted `running` executions on restart, supports controlled rollback (`execute_rollback`), and hands off completed actions to Stage 8 (`awaiting_verification`; `Incident.status` -> `verifying`).
- **Circuit Breaker (`app/execution/circuit_breaker.py`):** Persists `circuit_state` (`closed`/`open`/`half_open`) and `consecutive_failures` on `InfrastructureConnection`, opening after 3 consecutive failures with a 60s cooldown.

### Stage 8: Independent Recovery Verification, Intelligent Escalation & Recurrence Detection
- **Verification Check Registry (`app/verification/check_registry.py`):** Defines `VERIFICATION_CHECK_REGISTRY` and `get_required_checks_for_incident` so incidents require evidence-based clearance checks (e.g., original failure clearance, dependent service health, and stabilization observations) rather than treating execution completion as recovery.
- **Verification Engine & Worker (`app/verification/verification_engine.py`, `app/investigation/scheduler.py`):** Implements `start_or_get_verification`, `evaluate_verification`, `escalate_incident`, and `run_verification_worker_cycle`. Enforces fresh post-execution observation filtering (`seen_observation_ids`), 3-observation stabilization (`stabilization_required_count = 3`, resetting on unhealthy observations), before-and-after comparison, dependency health checks, 0-100 coverage scoring (`verification_score`), and rollback verification without falsely resolving the original incident.
- **Recurrence Detection (`app/detection/deduplication.py`):** Links new incidents occurring within a 30-minute window after a verified-resolved incident via `recurrence_of_incident_id` and `recurrence_count`, emitting `incident_recurrence` notifications.
- **Verified Automation Metrics (`app/api/routes/dashboard.py`):** Computes `automation_success_rate` strictly from `obsidian_executed_recovery` verified non-rollback executions divided by determinate non-rollback executions.

### Stage 9 & 9A: Independent Customer Application (NOVA STORE) & Failure Simulator
- **Independent Customer Project (`E:\DEMO TEST - [NOVA STORE]\`):** Runs as a standalone repository and runtime (`:5174` storefront, `:8000` API, `:8001` integration service, background worker) against an isolated `nova_store` PostgreSQL database.
- **Continuous Client API Collector (`app/monitoring/collectors/client_api_collector.py`):** Polls `integration_api_url/observations` using `outbound_credential_encrypted` and feeds health, latency, and synthetic-labelled sandbox metrics into the standard detection pipeline.
- **Sandbox Failure Simulator (`app/api/routes/simulator.py`, `ClientFailureSimulatorPage.tsx`):** Restricted strictly to `environment_type == "demonstration"` connections with `simulator` capability and `simulator_credential_encrypted`. Mutates only NOVA STORE's isolated sandbox state; OBSIDIAN detects incidents independently.


## Stage 10 — Analytics, Business Impact & Reporting Architecture

- **`backend/app/analytics/engine.py`:** Centralized deterministic KPI, reliability, incident intelligence, recovery effectiveness, business impact (overlapping downtime interval merging + direct/downstream dependency classification), and platform analytics computation.
- **`backend/app/analytics/reporting.py`:** Chronological Incident Audit Timeline aggregator, 27-section Incident Resolution Report, Executive Operations Report, `fpdf2` PDF renderer, and formula-safe CSV exporter.
- **`backend/app/models/analytics.py`:** `BusinessServiceMapping`, `BusinessCostModel`, `ReliabilityObjective`, and `ReportAuditRecord` (`0012_business_impact_analytics_reporting`).
