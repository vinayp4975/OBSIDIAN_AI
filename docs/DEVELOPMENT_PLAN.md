# OBSIDIAN AI — Master Development Roadmap (v2.0)

1. **STAGE 1 — FOUNDATION & SYSTEM ARCHITECTURE** *(Status: COMPLETED — Commit `15a12a5`)*
   - React + Vite + TypeScript + Tailwind CSS v4 frontend foundation, Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + Psycopg 3 backend, standalone PostgreSQL 18 (`database/data/`, port `5433`), 18 database tables, core operational APIs, local operator token auth, and automated tests.

2. **STAGE 2A — AUTHENTICATION, ROLE-BASED ACCESS & CLIENT MANAGEMENT** *(Status: COMPLETED — Commit `0840a10`)*
   - Secure common login (`/login`), `PROJECT_ADMIN` and `CLIENT_ADMIN` roles, organization registration, organization memberships, HTTP-only session cookies + CSRF protection, organization data isolation, environment ownership, incremental Alembic migrations, and security testing.

3. **STAGE 2B — PREMIUM PROJECT ADMIN UI** *(Status: COMPLETED)*
   - Implemented the approved Project Admin minimalist light-mode design (`docs/PROJECT_ADMIN_UI.png`), shared design system, role-specific navigation (`/admin/overview`), 5 KPI cards, `@xyflow/react` Infrastructure Overview, Recent Incidents, Recharts Incident Trend chart, Recovery & Automation meter, functional Clients/Infrastructure/Incidents/Analytics/Settings pages, and future module foundations.

4. **STAGE 2C — PREMIUM CLIENT ADMIN UI** *(Status: COMPLETED)*
   - Implemented the approved Client Admin design (`docs/CLIENT_ADMIN_UI.png`), organization-specific dashboard (`/client/overview`), My Infrastructure, Incidents, Pending Approvals, Recovery Performance visualization, permitted agent controls, and organization isolation verification.

5. **STAGE 3 — MONITORING, INCIDENT DETECTION & INTELLIGENT PRIORITIZATION** *(Status: COMPLETED)*
   - Background monitoring scheduler, HTTP/DB/worker collectors, SSRF allowlist, false-positive prevention, deduplication, dependency-aware correlation, explainable severity & 0–100 priority scoring, telemetry ingestion, and live 5s dashboard sync.

6. **STAGE 4 — LLM INTEGRATION, AI INVESTIGATION & BLAST RADIUS** *(Status: COMPLETED)*
   - Provider-independent Gemini/OpenAI structured JSON layer, persistent investigation scheduler, `E###` evidence citation validation, deterministic evidence-support scoring, historical incident memory, cycle-safe `@xyflow/react` Blast Radius UI, and advisory recovery recommendations.

6A. **STAGE 4A — CUSTOMER-CENTRIC PRODUCT ARCHITECTURE, HYBRID INFRASTRUCTURE INTEGRATION & INTELLIGENT NOTIFICATIONS** *(Status: COMPLETED)*
   - Refined 6-section Project Admin / 10-section Client Admin SaaS navigation (moving `Failure Simulator` to Client Admin), Quick Connect & Advanced Connect onboarding (`X-Obsidian-Integration-Key` + manifest discovery + inbound webhooks/heartbeats/logs), persistent in-app Notification Engine + preferences + SMTP status architecture, and `evidence_validator.py` unsupported-hypothesis downgrade fix.

7. **STAGE 5 — RUNBOOK INTELLIGENCE & WHAT-IF RECOVERY SIMULATOR** *(Status: COMPLETED)*
   - Five predefined versioned recovery runbooks, deterministic 100-point incident-to-runbook matching, Stage 4A capability validation, strategy comparison, non-mutating `@xyflow/react` What-If Simulator, dry-run preview, preconditions, conservative risk assessment, rollback readiness, and versioned `RecoveryPlan` persistence.

8. **STAGE 6 — AI DECISION ENGINE, SAFETY GATE & CLIENT APPROVALS** *(Status: COMPLETED)*
   - Centralized deterministic Safety Gate, 0–100 engineering readiness scoring, hierarchical global/organization/environment policies, persisted Observe/Assisted/Autonomous modes, immutable revision-bound client approvals with 15-minute UTC expiration, emergency automation pause, human takeover, and Stage 7 execution authorization contract.

9. **STAGE 7 — SAFE RECOVERY EXECUTION & RESILIENCE** *(Status: COMPLETED)*
   - Centralized `ACTION_REGISTRY`, restricted Client API recovery adapter, atomic execution reservation, step-by-step execution with pre-step pause/takeover/auth checks, idempotency, bounded retries, uncertain-outcome handling, persistent circuit breaker, restart reconciliation, controlled rollback, and Stage 8 verification handoff.

10. **STAGE 8 — RECOVERY VERIFICATION, ESCALATION & RECURRENCE DETECTION** *(Status: COMPLETED)*
    - Predefined verification check registry, fresh independent observation filtering, deduplicated stabilization window, false-recovery prevention, partial/unstable/inconclusive classification, intelligent escalation, 30m recurrence detection, accurate MTTR & Automation Success KPIs, and `VerificationPanel` UI.

11. **STAGE 9 — SEPARATE DEMO IT ENVIRONMENT & FAILURE SIMULATOR** *(Priority: P0 — Jury Showcase)*
    - Independently running demonstration application (web app, API service, separate PostgreSQL database, background worker) with actual health observations, structured logs, bounded metrics, controlled failure scenarios, restricted recovery operations, and repeatable reset.

12. **STAGE 10 — AUDIT, ANALYTICS, BUSINESS IMPACT & REPORTING** *(Priority: P0)*
    - Operational analytics, MTTR, verified automation success, incident trends, escalation & recurrence rates, service availability, labelled business impact estimates, complete audit history, automated incident reports, and organization-specific analytics.

13. **STAGE 11 — INTEGRATION, TESTING, DEPLOYMENT & JURY DEMONSTRATION** *(Priority: P0)*
    - End-to-end integration, RBAC & organization isolation testing, AI accuracy evaluation, recovery/rollback/approval/safety testing, database integrity, performance optimization, deployment, documentation, and repeatable jury demonstration.

14. **STAGE 12 — PRODUCTION RELEASE HARDENING & MANDATORY AUTHENTICATION** *(Priority: P0 — Mandatory Release Gate)*
- **Stage 9 & 9A — Independent Customer Application (NOVA STORE), Relocation & Failure Simulator (Completed):**
  - Built independent NOVA STORE storefront (`:5174`), Application API (`:8000`), Order Worker, and Integration Service (`:8001`) backed by isolated `nova_store` PostgreSQL, relocated into its own standalone repository at `E:\DEMO TEST - [NOVA STORE]\`.
  - Resolved Stage 9 integration gaps (`ClientApiCollector`, separated recovery/simulator credentials via `0011_demo_environment_integration`, `external_service_key` dispatch, stabilization elapsed-time check) and implemented sandbox-only `/api/v1/simulator/*` + `ClientFailureSimulatorPage.tsx`.
- **Stage 10–12 (Remaining):**
  - Stage 10: Full Business Impact & Reporting.
  - Stage 11: Hardening & Polish.
  - Stage 12: Disable and remove temporary local development access (`APP_ENV=production`, `DEV_ACCESS_ENABLED=false`), restore mandatory `/login` entry for all unauthenticated users, and verify production authentication, RBAC, and organization isolation end-to-end.


## Stage 10 — Completed
- Implemented Business Impact Intelligence, Operational Analytics, Incident Audit Timeline, and PDF/CSV Reporting (`0012_business_impact_analytics_reporting`, `backend/app/analytics/`, `/api/v1/analytics/*`, `ClientReportsPage`, `AnalyticsPage`).


## Stage 11 — Completed
- Completed full-stack integration verification, PostgreSQL persistence fix, live A–J scenario validation, Playwright interactive browser verification, performance baseline, and 8 P1 defect resolutions (`33/33` Pytest, `14/14` Vitest, `2/2` NOVA STORE tests).


## Stage 12 — Completed
- Enforced mandatory authentication, removed direct dev-session shortcuts, added `npm run readiness:check`, updated NOVA STORE bootstrap to genuine login, verified `50/50` automated tests + live Playwright auth, and prepared deployment & jury guides.
