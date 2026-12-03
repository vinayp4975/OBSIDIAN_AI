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
