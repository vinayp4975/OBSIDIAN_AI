# OBSIDIAN AI — API Contracts (Stage 1B)

Base URL: `http://localhost:5000/api`

All responses use standard JSON envelopes:
- Success: `{ "success": true, "data": ... }`
- Error: `{ "success": false, "error": { "code": "...", "message": "...", "details"?: ... } }`

All operational, client-management, and state-changing endpoints require an authenticated HTTP-only `obsidian_session` cookie. State-changing requests (`POST`, `PATCH`) also require `X-CSRF-Token`. Legacy `X-Operator-Token` bypasses are rejected (`401`).

## Authentication
- `POST /api/v1/auth/login` — Normalize email, rate-limit, verify Argon2id password, issue HTTP-only cookie + `csrf_token`
- `POST /api/v1/auth/logout` — Revoke active session & clear cookie (`X-CSRF-Token` required)
- `GET /api/v1/auth/me` — Return authenticated user, role, and active organizations
- `GET /api/v1/auth/csrf` — Issue/rotate CSRF token for active session
- `POST /api/v1/auth/change-password` — Update Argon2id password & revoke other sessions

## Client & Environment Management (`PROJECT_ADMIN` unless noted)
- `GET /api/v1/organizations` — Search & paginate client organizations
- `POST /api/v1/organizations` — Register client organization (`201`)
- `GET /api/v1/organizations/me` — Return caller's authorized active organizations
- `GET /api/v1/organizations/{organization_id}` — Organization details (`PROJECT_ADMIN` or active member)
- `PATCH /api/v1/organizations/{organization_id}` — Update/activate/deactivate organization
- `GET /api/v1/organizations/{organization_id}/members` — List organization members
- `POST /api/v1/organizations/{organization_id}/members` — Create `CLIENT_ADMIN` account + membership (`201`)
- `PATCH /api/v1/organizations/{organization_id}/members/{membership_id}` — Activate/deactivate membership
- `GET /api/v1/organizations/{organization_id}/environments` — List target environments
- `POST /api/v1/organizations/{organization_id}/environments` — Register target environment (`201`)
- `PATCH /api/v1/environments/{environment_id}` — Update target environment

## System & Health
- `GET /api/health` — Backend process liveness (`200`)
- `GET /api/ready` — PostgreSQL readiness (`200` or `503`)
- `GET /api/v1/system/status` — Backend, PostgreSQL, AI provider, and target environment status (`200`)

## Services & Topology
- `GET /api/v1/services` — Filters: `service_type`, `health_status`, `is_active`, `include_seed`; Pagination: `limit` (1..100), `offset`; Sort: `sort_by`, `sort_order`
- `POST /api/v1/services` — Register service (`health_status` defaults to `unknown`; `201`, `409` on duplicate `service_key`)
- `GET /api/v1/services/{service_id}` — Fetch service (`200`, `404`)
- `PATCH /api/v1/services/{service_id}` — Update allowed metadata (`200`, `400`, `404`)
- `GET /api/v1/services/{service_id}/dependencies` — Upstream & downstream dependencies (`200`, `404`)
- `POST /api/v1/services/{service_id}/dependencies` — Create dependency (`201`, `400` self-dependency, `409` duplicate)
- `GET /api/v1/topology` — Registered services and dependency edges (`200`)

## Monitoring, Telemetry & Detection (Stage 3)
- `GET /api/v1/monitoring/status` — Engine status, interval, freshness (`PROJECT_ADMIN` full diagnostics; `CLIENT_ADMIN` org-scoped count)
- `POST /api/v1/monitoring/cycle` — Manual cycle trigger (`PROJECT_ADMIN` + CSRF)
- `GET /api/v1/services/{service_id}/monitoring` & `PUT /api/v1/services/{service_id}/monitoring` — Service collector config, maintenance mode, allowlist approval (`is_approved` requires `PROJECT_ADMIN`)
- `GET /api/v1/services/{service_id}/health-checks`, `GET /api/v1/services/{service_id}/metrics`, `GET /api/v1/services/{service_id}/logs` — Org-scoped telemetry history
- `POST /api/v1/telemetry/metrics` & `POST /api/v1/telemetry/logs` — Authenticated CSRF-protected ingestion with secret redaction & control-char sanitization
- `GET /api/v1/incidents/{incident_id}/correlations` & `GET /api/v1/incidents/{incident_id}/priority-breakdown` — Related incidents & transparent 0–100 priority breakdown

## AI Investigation & Blast Radius (Stage 4)
- `GET /api/v1/investigations/status` — Investigation counts (`PROJECT_ADMIN` also sees `ai_provider` status; `CLIENT_ADMIN` sees org-scoped counts only)
- `POST /api/v1/incidents/{incident_id}/investigations` — Queue/re-run investigation (`202` if queued, `200` if deduplicated/cached; CSRF required)
- `GET /api/v1/incidents/{incident_id}/investigations` — List investigation revisions for incident
- `GET /api/v1/investigations/{investigation_id}` & `GET /api/v1/investigations/{investigation_id}/evidence` — Investigation details & `E###` evidence catalog
- `GET /api/v1/incidents/{incident_id}/blast-radius` & `GET /api/v1/incidents/{incident_id}/similar-incidents` — Deterministic blast radius graph & historical matches

## Incidents, Events & Evidence
- `GET /api/v1/incidents` — Filters: `severity`, `status`, `category`, `service_id`, `source`, `include_seed`; Pagination & sorting
- `POST /api/v1/incidents` — Manual incident creation (`201`, concurrency-safe `INC-XXXX`, auto `incident_created` event + audit event)
- `GET /api/v1/incidents/{incident_id}` — Fetch incident (`200`, `404`)
- `PATCH /api/v1/incidents/{incident_id}` — Metadata updates & Stage 1B supported transitions (`422` for unsupported/invalid transitions)
- `GET /api/v1/incidents/{incident_id}/events` — Paginated timeline events (`200`)
- `GET /api/v1/incidents/{incident_id}/evidence` — Paginated technical evidence (`200`)
- `POST /api/v1/incidents/{incident_id}/evidence` — Attach evidence (`201`, auto `evidence_collected` event + audit event)

## Dashboard & Audit
- `GET /api/v1/dashboard/summary` — Database-backed counts (`active_clients`, `total_services`, `active_incidents`, `severity_breakdown`, `incident_trend_7d`, `recovery_stats`, `recent_incidents`; unavailable metrics return `null`)
- `GET /api/v1/audit/events` — Read-only paginated audit trail (filters: `entity_type`, `action`, `incident_id`)

## Stage 3 Monitoring, Telemetry & Prioritization
- `GET /api/v1/monitoring/status` — Scheduler diagnostics (`PROJECT_ADMIN`) or org-scoped monitoring summary (`CLIENT_ADMIN`) + `freshness_status`
- `POST /api/v1/monitoring/cycle` — Manual monitoring cycle trigger (`PROJECT_ADMIN` + `X-CSRF-Token`)
- `GET /api/v1/services/{service_id}/monitoring` — Service monitoring configuration (`200`)
- `PUT /api/v1/services/{service_id}/monitoring` — Configure/pause/maintenance monitoring target (`X-CSRF-Token`, allowlist validated; `is_approved` restricted to `PROJECT_ADMIN`)
- `GET /api/v1/services/{service_id}/health-checks` — Paginated health check history (`200`)
- `GET /api/v1/services/{service_id}/metrics` — Paginated metrics + latest summary (`cpu_utilization`, `memory_utilization`, `response_latency`, `availability_pct`, `error_rate_pct`)
- `GET /api/v1/services/{service_id}/logs` — Paginated structured logs (`level` filter)
- `POST /api/v1/telemetry/metrics` — Authenticated org-scoped metric ingestion (`201`, `X-CSRF-Token`)
- `POST /api/v1/telemetry/logs` — Authenticated org-scoped log ingestion with control-char sanitization & secret redaction (`201`, `X-CSRF-Token`)
- `GET /api/v1/incidents/{incident_id}/correlations` — Related active incidents (`200`)
- `GET /api/v1/incidents/{incident_id}/priority-breakdown` — Deterministic 0–100 priority score, band, and factor breakdown (`200`)
- `GET /api/v1/dev/test-target/health` & `POST /api/v1/dev/test-target/mode` — Temporary local Stage 3 test fixture (disabled in production)

## Stage 4A Hybrid Infrastructure Integration & Notifications
- `GET /api/v1/connections` — List organization-scoped Quick/Advanced Connect applications (`200`)
- `POST /api/v1/connections/quick` — Create Quick Connect URL monitor, auto-provision environment/service, and run initial HTTP probe (`201`, `X-CSRF-Token`)
- `POST /api/v1/connections/advanced/test` — Validate Advanced Connect integration API `/manifest` and preview discovered services/dependencies (`200`, `X-CSRF-Token`)
- `POST /api/v1/connections/advanced/confirm` — Persist Advanced Connect connection, import services/dependencies, and issue one-time `X-Obsidian-Integration-Key` (`201`, `X-CSRF-Token`)
- `POST /api/v1/connections/{connection_id}/pause` & `/resume` — Pause or resume connected monitoring (`200`, `X-CSRF-Token`)
- `DELETE /api/v1/connections/{connection_id}` — Disconnect integration (`200`, `X-CSRF-Token`)
- `POST /api/v1/ingest/webhooks`, `/heartbeat`, `/logs` — Scoped `X-Obsidian-Integration-Key` inbound telemetry ingestion with `ingestion_event_receipts` idempotency (`200`/`201`)
- `GET /api/v1/notifications`, `POST /api/v1/notifications/{notification_id}/read`, `POST /api/v1/notifications/read-all` — Persistent in-app notifications (`200`)
- `GET /api/v1/notifications/preferences` & `PUT /api/v1/notifications/preferences` — Notification preferences + honest SMTP provider status (`200`)
- `GET /api/v1/dev/mock-client/manifest` — Local development fixture manifest for Advanced Connect testing (disabled in production)

## Stage 5 Runbook Intelligence, Recovery Planning & What-If Simulator
- `GET /api/v1/runbooks`, `GET /api/v1/runbooks/{runbook_id}`, `GET /api/v1/runbooks/{runbook_key}/versions` — Approved runbook library & version history (`200`)
- `PATCH /api/v1/runbooks/{runbook_id}/status` — Activate/deactivate approved runbook (`PROJECT_ADMIN` + `X-CSRF-Token`, `200`)
- `GET /api/v1/recovery-plans` — Organization-scoped active recovery queue (`200`)
- `GET /api/v1/incidents/{incident_id}/recovery-candidates` — Deterministic 100-point runbook matching & capability validation (`200`)
- `POST /api/v1/incidents/{incident_id}/recovery-plans/evaluate` — Generate/save or reassess versioned recovery plan (`X-CSRF-Token`, `201` new revision / `200` unchanged context)
- `GET /api/v1/incidents/{incident_id}/recovery-plan` & `/history` — Active recovery plan & revision history (`200`)
- `POST /api/v1/incidents/{incident_id}/what-if` — Non-mutating What-If dependency analysis & dry-run preview (`X-CSRF-Token`, `200`)

## Stage 6 Safety Gate, Policies, Agent Control & Approvals
- `GET /api/v1/policies/global` & `PUT /api/v1/policies/global` — Global safety policy retrieval & update (`PROJECT_ADMIN` + `X-CSRF-Token`, `200`)
- `GET /api/v1/policies/effective` & `PUT /api/v1/policies/organization` — Effective policy resolution & stricter-only org policy updates (`422` if weaker than global)
- `GET /api/v1/agent-control/status` & `POST /api/v1/agent-control/mode` — Persisted environment operating mode (`observe`/`assisted`/`autonomous`)
- `POST /api/v1/agent-control/pause` & `/resume` — Global (`PROJECT_ADMIN`) or organization/environment automation pause/resume (`X-CSRF-Token`)
- `POST /api/v1/agent-control/takeover` & `/release` — Environment-level human takeover activation & release (`X-CSRF-Token`)
- `POST /api/v1/recovery-plans/{plan_id}/safety-evaluate`, `GET .../safety-decision`, `GET .../execution-authorization` — Safety Gate evaluation & Stage 7 authorization contract
- `GET /api/v1/approvals`, `GET /api/v1/approvals/{approval_id}`, `POST /api/v1/approvals/{approval_id}/decide` — Approval queue, snapshot review, and transactional approve/reject (`CLIENT_ADMIN` only, `X-CSRF-Token`)
- `GET /api/v1/safety/activity` — Platform-wide safety evaluation metrics (`PROJECT_ADMIN`)

## Stage 7 Controlled Recovery Execution & Rollback
- `GET /api/v1/executions` & `GET /api/v1/executions/{execution_id}` — Organization-scoped execution queue, timelines, and step outcomes (`200`)
- `POST /api/v1/recovery-plans/{plan_id}/execute` — Atomic reservation + controlled sandbox execution (`CLIENT_ADMIN` only, `X-CSRF-Token`, revalidates Stage 6 authorization)
- `POST /api/v1/executions/{execution_id}/rollback` — Controlled rollback for eligible reversible sandbox executions (`CLIENT_ADMIN` only, `X-CSRF-Token`)
- `GET /api/v1/executions/budgets/status` — Active execution counts, concurrency limits, and persistent circuit breaker states (`200`)
- `POST /api/v1/dev/test-target/mock-client/recover` & `GET .../recover/status/{idempotency_key}` — Controlled Stage 7 local sandbox fixture (disabled in production)

### Stage 8 Verification & Escalation Endpoints (`/api/v1`)
- `GET /api/v1/verifications` — List verification runs scoped to the caller's organization
- `GET /api/v1/verifications/metrics/summary` — Verification & escalation summary metrics (including verified recovery attribution and `automation_success_rate`)
- `GET /api/v1/verifications/{id}` — Retrieve detailed verification state, check outcomes, stabilization progress, and before/after comparison
- `POST /api/v1/incidents/{id}/verifications/start` — Start or retrieve an active independent verification run for an incident
- `POST /api/v1/verifications/{id}/reassess` — Trigger immediate reassessment of an active verification against fresh observations

### Stage 9 Failure Simulator Endpoints (`/api/v1/simulator`)
- `GET /api/v1/simulator/status` — Retrieve connected demonstration sandbox status, service states, predefined scenarios (A–J), and OBSIDIAN's independently observed incidents
- `POST /api/v1/simulator/activate` — Activate a predefined sandbox scenario on a verified `demonstration` connection (`X-CSRF-Token`, `403` on `production`)
- `POST /api/v1/simulator/reset` — Reset sandbox application state to healthy while preserving OBSIDIAN incident/audit history (`X-CSRF-Token`)


## Stage 10 Analytics, Business Impact & Reporting Endpoints

- `GET /api/v1/analytics/overview` — Scoped operational KPIs (MTTD, MTTA, MTTR, Verified Automation Success Rate, Action Completion Rate, Recurrence Rate, Sampled Observed Availability).
- `GET /api/v1/analytics/reliability` — Service reliability breakdown and sampled availability.
- `GET /api/v1/analytics/incidents` — Incident volume trend, severity/category/source distributions, and top recurring/affected services.
- `GET /api/v1/analytics/recovery` — Recovery funnel, runbook performance, and before/after verification comparisons.
- `GET /api/v1/analytics/business-impact` — Overlapping-interval merged downtime minutes, direct vs. potential downstream business function impacts, and explicit cost-model status.
- `GET/PUT /api/v1/analytics/business-impact/mappings` — List and upsert `BusinessServiceMapping` (`X-CSRF-Token`).
- `GET/PUT /api/v1/analytics/business-impact/cost-model` — List and upsert `BusinessCostModel` (`X-CSRF-Token`).
- `GET/PUT /api/v1/analytics/objectives` — List and upsert `ReliabilityObjective` (`X-CSRF-Token`).
- `GET /api/v1/analytics/platform` — `PROJECT_ADMIN` cross-organization platform analytics.
- `GET /api/v1/analytics/incidents/{incident_id}/timeline` — Chronological Incident Audit Timeline.
- `GET /api/v1/analytics/reports/incident/{incident_id}` — 27-section Incident Resolution Report (JSON).
- `GET /api/v1/analytics/reports/incident/{incident_id}/pdf` — Downloadable `fpdf2` Incident Resolution PDF.
- `GET /api/v1/analytics/reports/operations` & `/pdf` — Executive Operations Report (JSON & PDF).
- `GET /api/v1/analytics/exports/csv` — Formula-injection-safe CSV export (`incidents`, `executions`, `audit`, `business_impact`).
- `GET /api/v1/audit` — Extended with `actor_type`, `outcome`, `start_date`, `end_date`, and case-insensitive `action` substring filter.
