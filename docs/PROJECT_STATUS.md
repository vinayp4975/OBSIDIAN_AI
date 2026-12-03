# OBSIDIAN AI — Project Status

**Current Stage:** Stage 4 — Explainable AI Investigation, Incident Memory & Blast Radius Intelligence (Implemented; Live External LLM Key & Post-Restart Browser Re-Check Pending)
**Last Updated:** 2026-12-03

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

- `npm run backend:check`, `npm run typecheck`, `npm run lint`, `npm run build`: All passing.
- `npm run test`: **22/22** Pytest backend tests + **6/6** Vitest frontend tests passing.

## Deliberately Deferred Features

- Stage 5 Runbook Intelligence & What-If Recovery Simulator
- Separate Demo IT Environment, runbook execution, safety policy enforcement, and full analytics (Stages 5–10)
