# OBSIDIAN AI — System Requirements-to-Test Traceability Matrix (Stage 11)

| Capability | Status | Evidence / Test Coverage |
| :--- | :--- | :--- |
| PostgreSQL 18 Persistence (`:5433`) | **Implemented & Verified** | `database/scripts/start-postgres.ps1` (`Win32_Process.Create` + `pg_isready`), `npm run db:status` (`PID 660` persisted across tasks & restarts) |
| OBSIDIAN Full Stack (`:5173`, `:5000`) | **Implemented & Verified** | `npm run dev`, `GET /api/v1/system/status` (`200`, `18.0ms`), Playwright browser check |
| NOVA STORE Full Stack (`:5174`, `:8000`, `:8001`, worker) | **Implemented & Verified** | `npm run demo:dev`, `E:\DEMO TEST - [NOVA STORE]\tests\test_nova_store.py` (2/2), live shopping + worker order processing |
| Development Access Mode (`dev:check`) | **Implemented & Verified** | `npm run dev:check` PASS, `test_stage9b_dev_access_regression.py`, live Playwright `/`, `/admin/overview`, `/client/overview` |
| Hybrid Integration (Client API, Webhook, URL, Heartbeat, Logs) | **Implemented & Verified** | `bootstrap:obsidian` (4 services, 4 deps), live `POST /api/v1/ingest/heartbeat` (`202`), `/ingest/webhook` (`202`), `/ingest/logs` (`202`), `test_stage4a_hybrid_notifications.py` |
| Automatic Incident Detection & Correlation | **Implemented & Verified** | Live detection of `INC-0387`/`0388`/`0389`, `test_stage3_monitoring.py`, `test_stage9_demo_integration.py` |
| External LLM Provider Inference | **Blocked by Configuration** | `LLM_ENABLED=False`, `LLM_API_KEY` not configured in `backend/.env`; deterministic fallback verified in `test_stage4_investigation.py` & live rehearsal |
| AI Investigation & Evidence Grounding | **Implemented & Verified** | `test_stage4_investigation.py` (3/3), `test_stage11_system_integration.py`, live `POST /investigations` (`202`) |
| Blast Radius & Dependency Topology | **Implemented & Verified** | Live `GET /incidents/{id}/blast-radius` (`200`, `19–51ms`), `@xyflow/react` graph verified in Playwright |
| Runbook Matching & What-If (Non-Mutating) | **Implemented & Verified** | `test_stage5_recovery_planning.py`, live `POST /what-if` (`200`), `POST /recovery-plans/evaluate` (`201`) |
| Safety Gate & Policy Hierarchy | **Implemented & Verified** | `test_stage6_safety_approvals.py`, live `POST /safety-evaluate` enforcing `observe_only` & blocking unapproved execution (`422`) |
| Agent Modes (Observe, Assisted, Autonomous) | **Implemented & Verified** | `test_stage6_safety_approvals.py`, `test_stage7_controlled_execution.py`, `test_stage9_demo_integration.py` |
| Controlled Execution & Rollback | **Implemented & Verified** | `test_stage7_controlled_execution.py`, `test_stage9_demo_integration.py` |
| Independent Verification, False/Partial Recovery, Recurrence | **Implemented & Verified** | `test_stage8_verification_escalation.py`, `test_stage9_demo_integration.py`, live `verifications/start` & `reassess` |
| All 10 Failure Simulator Scenarios (A–J) | **Implemented & Verified** | Live activation & symptom verification against `:8000`/`:8001` (`200` on all 10 scenarios) + reset |
| In-App Notifications | **Implemented & Verified** | `test_stage4a_hybrid_notifications.py`, live `GET /api/v1/notifications` (`200`) |
| External SMTP Email Delivery | **Blocked by Configuration** | `SMTP_HOST` not configured in `backend/.env`; controlled error handling verified |
| Analytics, Business Impact, PDF & CSV Reporting | **Implemented & Verified** | `test_stage10_analytics_reporting.py`, `test_stage11_system_integration.py`, live PDF (`%PDF-`, `3507` bytes), CSV exports (`200`) |
| Audit Trail & Organization Isolation / Security | **Implemented & Verified** | `test_stage2a_auth_rbac.py`, `test_stage11_system_integration.py` (cross-org `403/404`, role checks `403`, unauth `401`) |
| Interactive Browser Verification | **Implemented & Verified** | Playwright (`msedge`) headless verification across `:5174` & `:5173` (desktop `1440x900` + mobile `390x844`), 0 `5xx` errors |
