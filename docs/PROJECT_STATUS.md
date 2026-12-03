# OBSIDIAN AI — Project Status

**Current Stage:** Stage 9B — Development Access Regression Fix & Workspace Availability (Completed & Verified)
**Last Updated:** 2026-12-03

## Completed Tasks (Stage 9B)

- Fixed recurring workspace-locking root causes: updated Vite `/api` proxy target to `http://127.0.0.1:5000`, added `503 DATABASE_UNAVAILABLE` handling and deterministic `dev-sandbox-org` ordering in `/api/v1/auth/dev-session`, and updated `AuthContext` + `ProtectedRoute` + `RootRoute` to distinguish backend/DB/dev-session errors with Retry instead of silently locking workspaces to `/login`.
- Added `npm run dev:check` (`app/cli/dev_check.py`) and `backend/tests/test_stage9b_dev_access_regression.py` (`31/31` Pytest, `13/13` Vitest).

## Completed Tasks (Stage 9 & Stage 9A)

- Built **NOVA STORE** and relocated it to its own standalone project root and independent Git repository at `E:\DEMO TEST - [NOVA STORE]\` (with dedicated `.venv`, `package.json`, `nova_store` PostgreSQL database, 16 synthetic products, cart/demo checkout, background order-processing worker, and independent Integration Service `:8001`).
- Applied incremental Alembic migration `0011_demo_environment_integration` adding `recovery_credential_encrypted` and `simulator_credential_encrypted` on `infrastructure_connections`.
- Implemented `ClientApiCollector` (`client_api_collector.py`) for continuous Client Integration API `/observations` polling, separated recovery credential usage in `client_adapter.py`, `external_service_key` dispatch in `execution/engine.py`, `service_unavailability` policy category + `recovery_actions` capability validation, and elapsed stabilization time enforcement (`VERIFICATION_STABILIZATION_SECONDS`).
- Implemented sandbox-restricted `/api/v1/simulator/*` (`simulator.py`) and `ClientFailureSimulatorPage.tsx` supporting 10 controlled scenarios (A–J) and non-destructive demonstration reset.
- Verified `30/30` Pytest tests (including inter-process Stage 9 OBSIDIAN ↔ NOVA STORE tests), `12/12` Vitest tests, `2/2` NOVA STORE tests, `demo:check`, `typecheck`, `lint`, and `build`.

## Completed Tasks (Stage 8)

- Applied Alembic migration `0010_independent_recovery_verification` extending `verification_results` (`organization_id`, `environment_id`, `service_id`, `verification_score`, `recovery_attribution`, `stabilization_required_count`, `stabilization_observed_count`, `seen_observation_ids`, `verification_deadline`, `is_active`, `uq_verification_results_active_incident`, nullable `execution_id`) and `incidents` (`recurrence_of_incident_id`, `recurrence_count`, `recovery_attribution`, `escalation_reason`).
- Implemented `VERIFICATION_CHECK_REGISTRY` (`check_registry.py`) and `verification_engine.py` (`start_or_get_verification`, `evaluate_verification`, `escalate_incident`, `run_verification_worker_cycle`) hooked into `InvestigationScheduler`.
- Implemented 30-minute recurrence detection in `deduplication.py`, verified-only Automation Success Rate & MTTR calculations in `dashboard.py` & `verifications.py`, and `VerificationPanel.tsx` in `ClientRecoveryPage.tsx`.
- Verified `28/28` Pytest tests and `11/11` Vitest tests passing.

## Completed Tasks (Stage 7)

- Applied Alembic migration `0009_controlled_recovery_execution` extending `executions` (`uq_executions_active_incident`, `plan_revision`, `plan_content_hash`, `policy_revision`, `rollback_eligible`, `parent_execution_id`, `pre_action_state`, `verification_handoff`), `execution_steps` (`idempotency_key`, `dispatched`, `uncertain_outcome`, `duration_ms`), and `infrastructure_connections` (`circuit_state`, `consecutive_failures`).
- Implemented `ACTION_REGISTRY` (`action_registry.py`), `client_adapter.py` (with SSRF allowlist & status reconciliation), persistent `circuit_breaker.py` (threshold 3, cooldown 60s), and `engine.py` (atomic `reserve_execution`, `run_execution`, `execute_rollback`, `reconcile_interrupted_executions`, `run_execution_worker_cycle`).
- Enforced strict sandbox-only boundary (`PRODUCTION_EXECUTION_FORBIDDEN`), idempotency, bounded retries, uncertain-outcome classification, Stage 8 verification handoff (`awaiting_verification`), and zero auto-resolution of incidents.
- Extended `dev_fixtures.py` (`/mock-client/recover`), `executions.py` (`/api/v1/executions/*`, `/recovery-plans/{id}/execute`, `/executions/{id}/rollback`), `ClientRecoveryPage.tsx`, `ClientAgentControlPage.tsx`, and `ExecutionTimelinePanel.tsx`.
- Verified `27/27` Pytest tests and `10/10` Vitest tests passing.

## Completed Tasks (Stage 6)

- Applied Alembic migration `0008_safety_gate_and_approvals` adding `safety_decisions` and extending `agent_policies` (`scope`, `policy_revision`, `is_paused`), `approvals` (`plan_content_hash`, `policy_revision`, `approval_snapshot`, `uq_approvals_pending_plan_revision`), and `target_environments` (`agent_mode`, `human_takeover_*`).
- Implemented centralized deterministic Safety Gate (`safety_gate.py`), 0–100 engineering readiness scoring (`readiness_engine.py`), hierarchical Policy Engine (`policy_engine.py`), immutable Approval Engine + Stage 7 authorization contract (`approval_engine.py`), and automatic approval expiry cleanup in `InvestigationScheduler`.
- Built Project Admin Global Safety Policy & Pause controls (`RunbooksPoliciesPage.tsx`), Client Admin `ClientAgentControlPage.tsx`, `ClientApprovalsPage.tsx` (with immutable Review Dialog), live `ClientOverviewPage.tsx` Pending Approval panel, `ClientRecoveryPage.tsx` Safety Gate banner, and `TopBar` persisted operating mode pill.
- Fixed `current_user.is_project_admin()` method-call bug across `runbooks.py`, `safety.py`, and `approval_engine.py`.
- Verified `26/26` Pytest tests and `9/9` Vitest tests passing.

## Completed Tasks (Stage 5)

- Applied Alembic migration `0007_runbook_intelligence_recovery_planning` extending `runbooks` with compatibility/capability/precondition/rollback/duration metadata and `recovery_plans` with organization/environment/service scoping, `content_hash`, `context_hash`, `is_active`, `uq_recovery_plans_incident_revision`, and `uq_recovery_plans_active_incident`.
- Implemented the 5 predefined versioned runbook templates (`backend/app/recovery/library.py`) restricted to `ALLOWED_ACTION_KEYS`.
- Implemented deterministic 100-point matching (`matching_engine.py`), Stage 4A capability validation (`capability_validator.py`, keeping Quick Connect strictly read-only), cycle-safe non-mutating What-If Simulator (`what_if_simulator.py`), conservative risk/precondition/rollback/duration evaluation (`risk_preconditions.py`), and versioned `RecoveryPlan` persistence + Stage 5 notification triggers (`planner.py`).
- Built `RunbooksPoliciesPage` (`/admin/runbooks`) and `ClientRecoveryPage` + `WhatIfVisualizer` (`/client/recovery`), with zero infrastructure-mutating actions.
- Verified `25/25` Pytest tests (including 12 controlled scenarios) and `8/8` Vitest tests passing.

## Completed Tasks (Stage 4A)

- Fixed Stage 4 `evidence_validator.py` gap so `primary_hypothesis.cause_type` downgrades to `"unknown"` when all LLM-cited evidence references are invalid (`supporting_evidence` empty).
- Refined `PROJECT_ADMIN_NAV` to 6 platform-level items (`/admin/monitoring` `PlatformMonitoringPage`) and expanded `CLIENT_ADMIN_NAV` to 10 organization-level items (`/client/failure-simulator` `ClientFailureSimulatorPage` displaying `"Sandbox environment not connected"`).
- Applied Alembic migration `0006_hybrid_integration_notifications` adding `infrastructure_connections`, `ingestion_event_receipts`, `notifications`, `notification_preferences`, and `notification_delivery_attempts`.
- Implemented Quick Connect, Advanced Connect (`manifest` discovery + Fernet-encrypted outbound credential + hashed `X-Obsidian-Integration-Key`), Pause/Resume/Disconnect lifecycle, and idempotent inbound webhook/heartbeat/structured-log ingestion feeding Stage 3 detection/deduplication/correlation.
- Implemented persistent in-app Notification Engine (`emit_notification`, bell + unread badge in `TopBar`, notification preferences + SMTP provider status in `ClientSettingsPage`).
- Verified `24/24` Pytest tests and `7/7` Vitest tests passing, plus clean `backend:check`, `typecheck`, `lint`, and `vite build`.

## Completed Tasks (Stage 4)

- Applied Alembic migration `0005_ai_investigation_and_blast_radius` extending `investigations` with revisioning, `context_hash`, structured hypotheses, `E###` evidence references, evidence-support score/label, blast radius snapshot, similar incidents, timeline, usage metadata, and partial unique index `uq_investigations_active_incident`.
- Implemented `GeminiLlmProvider`, `OpenAILlmProvider`, and `LlmClient` with bounded retries, timeouts, concurrency semaphore, and `stage4_v1` untrusted-data prompt isolation.
- Implemented deterministic `calculate_blast_radius`, `retrieve_similar_incidents`, `build_investigation_context` (with secret redaction), `validate_evidence_citations`, `assess_evidence_support`, `InvestigationScheduler`, and `/api/v1/investigations/*` + `/blast-radius` + `/similar-incidents` APIs.
- Built shared `InvestigationWorkspaceShared` & `@xyflow/react` `BlastRadiusGraph` for `/admin/investigation` and `/client/investigation`, plus AI Investigation summaries in Incident drawers.
- Verified `22/22` Pytest tests (including 10-scenario mocked AI evaluation) and `6/6` Vitest tests.

## Completed Tasks (Stage 3)

- Applied Alembic migration `0004_monitoring_and_detection` adding `monitoring_configurations`, `metric_samples`, `service_logs`, `incident_correlations`, service monitoring columns, incident detection/priority columns, and partial unique index `uq_incidents_active_dedup_key`.
- Implemented `MonitoringScheduler` with PostgreSQL advisory leader lock, bounded concurrency (`5`), `10s` interval, and clean lifespan startup/shutdown.
- Implemented `HttpServiceCollector`, `DatabaseServiceCollector`, and `WorkerHeartbeatCollector` with `MONITORING_ALLOWED_HOSTS` allowlist validation and 7-day retention enforcement.
- Implemented false-positive prevention (`failure_threshold=3`, `recovery_threshold=2`, grace period, maintenance suppression), deterministic deduplication, cycle-safe dependency correlation, explainable severity, and 0–100 priority scoring (`P0`–`P3`).
- Integrated `5s` live dashboard polling, `ServiceMonitoringPanel`, `IncidentDetectionPanel`, and Project Admin Monitoring Diagnostics.
- Verified live end-to-end detection, deduplication, priority reassessment, and recovery hysteresis in headless Chromium across `/admin/*` and `/client/*` with 0 console errors.

## Completed Tasks (Development Access Mode)

- Added `DEV_ACCESS_ENABLED` (default `false`), `DEV_ADMIN_EMAIL`, `DEV_CLIENT_EMAIL`, and `DEV_ORG_KEY` in `backend/app/config/settings.py` with startup rejection if `APP_ENV=production` and `DEV_ACCESS_ENABLED=true`.
- Added local loopback-only `POST /api/v1/auth/dev-session` (returns `404` when disabled, `403` for non-loopback requests) issuing normal HTTP-only `obsidian_session` cookies, CSRF tokens, and `auth.dev_login_success` audit events.
- Updated `database/seeds/dev_seed.py` to seed `dev-admin@obsidian.local`, `dev-client@obsidian.local`, `[DEV] Sandbox Corp` (`dev-sandbox-org`), and linked sample services/incidents.
- Added `DevWorkspaceSelectPage` (`/`), automatic dev session establishment in `ProtectedRoute` for `/admin` and `/client`, and a development-only workspace switcher in `TopBar` (hidden when disabled).

## Completed Tasks (Stage 2C)

- Extended `AuthContext`, `TopBar`, `Sidebar`, `RecoveryMeter`, and `systemService` to support organization-scoped `CLIENT_ADMIN` sessions, multi-organization switching (for authorized memberships only), and `Infrastructure connected` status indicator.
- Built `ClientOverviewPage` (`/client/overview`) matching `docs/CLIENT_ADMIN_UI.png` (`CLIENT OPERATIONS` / `Your infrastructure. In focus.`, 5 KPI cards, `@xyflow/react` Infrastructure Overview, Pending Approval panel, Recent Incidents, 7-day Incident Trend, and Recovery Performance meter).
- Built all 9 Client Admin sections: `My Infrastructure`, `Incidents` (with manual reporting + observation attachment), `AI Investigation` (evidence explorer), `Recovery & Runbooks`, `Approvals` (with reusable `ApprovalCard` / `ApprovalReviewDialog`), `Agent Control` (`Observe Mode` read-only), `Reports & Analytics` (org-scoped trends & audit trail), and `Client Settings` (org profile, authorized environments, password change, sign out).
- Removed obsolete `WorkspacePlaceholderPage`.
- Verified live in headless Chromium across `/client/overview`, `/client/infrastructure`, `/client/incidents`, `/client/approvals`, `/client/settings`, unauthorized `/admin/overview` redirect, and mobile (`390x844`) layout with 0 console errors.

## Verified Functionality

- `npm run backend:check`, `npm run typecheck`, `npm run lint`, `npm run build`, `npm run demo:check`: All passing (0 errors, 0 warnings).
- `npm run test` + `npm run demo:test`: **30/30** Pytest backend tests + **12/12** Vitest frontend tests + **2/2** NOVA STORE tests passing.

## Deliberately Deferred Features

- Stage 10 Audit, Analytics, Business Impact & Reporting


## Stage 10 Completed (Business Impact Intelligence, Operational Analytics, Audit & Reporting)

- **Alembic Revision:** `0012_business_impact_analytics_reporting (head)` adding `business_service_mappings`, `business_cost_models`, `reliability_objectives`, and `report_audit_records`.
- **Analytics & Reporting Backend (`backend/app/analytics/`):** Centralized KPI computation (MTTD, MTTA, MTTR, Verified Automation Success Rate, Action Completion Rate, Recurrence Rate, Sampled Observed Availability), overlapping-interval business impact engine, 27-section Incident Resolution Report & Executive Operations Report builders, genuine `fpdf2` PDF rendering, formula-safe CSV exports, and chronological Incident Audit Timeline.
- **APIs (`backend/app/api/routes/analytics.py`, `audit.py`):** Added `/api/v1/analytics/*` endpoints (overview, reliability, incidents, recovery, business-impact, mappings, cost-models, objectives, platform, reports, exports, incident timeline) and extended `/api/v1/audit` with `actor_type`, `outcome`, `start_date`, `end_date`, and `action` search.
- **Frontend:** Upgraded `ClientReportsPage` (`/client/reports`, 7 tabs + business mapping + cost model + PDF/CSV downloads + incident timeline) and `AnalyticsPage` (`/admin/analytics`, platform overview + audit search).
- **Verified:** `dev:check`, `backend:check`, `typecheck`, `lint` (0 errors/warnings), **32/32** Pytest tests, **14/14** Vitest tests, `vite build`, `demo:check`, and **2/2** NOVA STORE tests passing.


## Stage 11 Completed (Complete System Integration, Accuracy Validation, Regression Testing & Optimization)

- **Resolved 8 P1 Defects (`DEF-01`–`DEF-08`):** Fixed detached PostgreSQL 18 persistence (`start-postgres.ps1`), NOVA STORE `main.py` `sys.path`, `trust_env=False` for local integration `httpx` clients in both repos, `bootstrap_obsidian_connection.py` CSRF fetch, `simulator.py` `IncidentStatus.CLOSED` `500`, `reporting.py` `Investigation` field mismatches (`ai_model`, `evidence_support_score`, `blast_radius_snapshot`), and `test_stage9_demo_integration.py` isolated env handling.
- **Verified Live Stack & Browser UI:** Verified all 6 components (`:5173`, `:5000`, `:5433`, `:5174`, `:8000`, `:8001` + worker), all 10 Failure Simulator scenarios (A–J), and Playwright (`msedge`) desktop + mobile UI rendering with 0 `5xx` errors.
- **Automated Regression Suite:** **33/33** Backend Pytest + **14/14** Frontend Vitest + **2/2** NOVA STORE Pytest (**49/49** total), `typecheck`, `lint`, `vite build`, `dev:check`, `backend:check`, and `demo:check` all passing.
- **Remaining Configuration Blockers:** External LLM (`LLM_ENABLED=False`) and external SMTP (`SMTP_HOST` unset) remain blocked by local configuration; Development Access Mode remains active until Stage 12.


## Stage 12 Completed (Final Authentication, Security Hardening, Deployment Readiness & Jury Preparation)

- **Mandatory Authentication:** Permanently removed `POST /api/v1/auth/dev-session`, `DevWorkspaceSelectPage`, and frontend dev-access switches; `is_dev_access_active()` always returns `False` even if `DEV_ACCESS_ENABLED=true`.
- **Authenticated Bootstrap & Readiness:** Added `npm run readiness:check` (`app.cli.readiness_check`), updated `E:\DEMO TEST - [NOVA STORE]\scripts\bootstrap_obsidian_connection.py` to authenticate via `POST /api/v1/auth/login`, and verified `app.cli.bootstrap_admin`.
- **Verified:** `npm run readiness:check`, **34/34** Backend Pytest (including `test_stage12_final_auth_security.py`), **14/14** Frontend Vitest, **2/2** NOVA STORE Pytest (**50/50** total), `typecheck`, `lint` (`0` errors/warnings), both production builds (`vite build`), `npm audit --omit=dev` (`0` vulnerabilities), and live Playwright (`msedge`) authentication/RBAC verification (`0` `5xx` errors).
- **Overall Acceptance Status:** **Ready for Jury Demonstration; Pending Final External LLM & SMTP Configuration.**
