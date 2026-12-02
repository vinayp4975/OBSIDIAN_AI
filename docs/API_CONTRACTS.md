# OBSIDIAN AI — API Contracts (Stage 1B)

Base URL: `http://localhost:5000/api`

All responses use standard JSON envelopes:
- Success: `{ "success": true, "data": ... }`
- Error: `{ "success": false, "error": { "code": "...", "message": "...", "details"?: ... } }`

Mutation endpoints (`POST`, `PATCH`) require `X-Operator-Token` (or `Authorization: Bearer <token>`) matching server `OPERATOR_API_TOKEN`.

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
- `GET /api/v1/dashboard/summary` — Database-backed counts (`include_seed` defaults to `false`; `mttr_seconds`, `automation_success_rate`, `ai_accuracy` return `null` with `metrics_status: "unavailable_in_stage_1b"`)
- `GET /api/v1/audit/events` — Read-only paginated audit trail (filters: `entity_type`, `action`, `incident_id`)
