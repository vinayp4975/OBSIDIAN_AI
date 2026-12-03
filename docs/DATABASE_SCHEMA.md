# OBSIDIAN AI — Database Schema & Storage Design

## Storage & Migration Status (Stage 1B)

- **Database Engine:** Standalone PostgreSQL 18 (`database/data/`, port `5433`, gitignored)
- **Backups:** Logical `pg_dump -F c` archives in `database/backups/` (gitignored); restoration verified against disposable database `obsidian_ai_restore_verify`.
- **Database / Role:** `obsidian_ai` owned by `obsidian_user` (`scram-sha-256`)
- **ORM & Migrations:** SQLAlchemy 2.0 + Psycopg 3 + Alembic (`database/alembic.ini` & `database/migrations/`)
- **Applied Revisions:**
  1. `0001_initial_foundation` — `system_metadata`
  2. `0002_core_operational_schema` — 15 operational tables + `incident_number_seq` sequence
  3. `0003_authentication_and_organizations` — `users`, `organizations`, `organization_memberships`, `target_environments`, `auth_sessions`, plus `organization_id` / `environment_id` ownership columns on `services`, `incidents`, and `audit_events`.
  4. `0004_monitoring_and_detection` — `monitoring_configurations`, `metric_samples`, `service_logs`, `incident_correlations`, plus monitoring/detection columns on `services` and `incidents` and partial unique index `uq_incidents_active_dedup_key`.
  5. `0005_ai_investigation_and_blast_radius` (head) — Extended `investigations` with `organization_id`, `revision`, `is_latest`, `context_hash`, `prompt_version`, `primary_hypothesis`, `alternative_hypotheses`, `evidence_references`, `evidence_support_score`, `evidence_support_label`, `confidence_explanation`, `recovery_recommendations`, `blast_radius_snapshot`, `similar_incidents`, `timeline_events`, `usage_metadata`, and partial unique index `uq_investigations_active_incident`.

## Entity-Relationship Overview

```mermaid
erDiagram
    services ||--o{ service_dependencies : "service_id"
    services ||--o{ service_dependencies : "depends_on_service_id"
    services ||--o{ incidents : "primary_service_id"
    services ||--o{ evidence : "service_id"
    services ||--o{ health_checks : "service_id"
    incidents ||--o{ incident_events : "incident_id"
    incidents ||--o{ evidence : "incident_id"
    incidents ||--o{ investigations : "incident_id"
    incidents ||--o{ recovery_plans : "incident_id"
    incidents ||--o{ approvals : "incident_id"
    incidents ||--o{ executions : "incident_id"
    incidents ||--o{ verification_results : "incident_id"
    incidents ||--o{ audit_events : "incident_id"
    runbooks ||--o{ runbook_steps : "runbook_id"
    runbooks ||--o{ recovery_plans : "runbook_id"
    investigations ||--o{ recovery_plans : "investigation_id"
    recovery_plans ||--o{ approvals : "recovery_plan_id"
    recovery_plans ||--o{ executions : "recovery_plan_id"
    executions ||--o{ execution_steps : "execution_id"
    executions ||--o{ verification_results : "execution_id"
```

## Implemented Tables (16 Application Tables)

1. **`system_metadata`** — Foundation key/value metadata (`key` unique).
2. **`services`** — Registered infrastructure components (`service_key` unique, `health_status` defaults to `unknown`, `is_seed` flag, JSONB `metadata`).
3. **`service_dependencies`** — Directed dependency edges (`uq_service_dependency_pair`, `ck_service_dependency_no_self`).
4. **`incidents`** — Operational incidents (`incident_number` unique via `incident_number_seq`, `priority_score` 0..100 check, `is_seed` flag, `detected_at`, `resolved_at`, `escalated_at`).
5. **`incident_events`** — Chronological incident lifecycle events (`incident_id` FK).
6. **`evidence`** — Untrusted technical observations (`observed_at` vs `collected_at`, JSONB `structured_data`).
7. **`investigations`** — Future AI investigation outputs (`confidence_indicator` 0.0..1.0 check, JSONB evidence references).
8. **`runbooks`** — Versioned remediation playbooks (`uq_runbooks_key_version`, `version >= 1`).
9. **`runbook_steps`** — Bounded deterministic steps (`uq_runbook_steps_order`, `timeout_seconds >= 1`, `max_retries` 0..10).
10. **`recovery_plans`** — Proposed recovery strategies & immutable `plan_revision` (`readiness_score` 0..100).
11. **`agent_policies`** — Safety authorization policies (`policy_key` unique, default `observe`).
12. **`approvals`** — Approval records bound to `recovery_plan_id` and `plan_revision`.
13. **`executions`** — Recovery execution records (`idempotency_key` unique).
14. **`execution_steps`** — Per-step execution outcomes & retry attempts.
15. **`health_checks`** — Actual service health probe observations (`response_time_ms >= 0`).
16. **`verification_results`** — Post-recovery verification outcomes linked to `incident_id` and `execution_id`.
17. **`audit_events`** — Operational audit trail (`request_id`, sanitized JSONB `event_data`, `created_at` indexed).
18. **`monitoring_configurations`** — Per-service collector type, approved target URL/DSN, thresholds, grace period, maintenance mode, and admin approval (`is_approved`).
19. **`metric_samples`** — Time-bounded numeric telemetry (`cpu_utilization`, `memory_utilization`, `response_latency`, `service_availability`, `db_connection_latency`, `worker_heartbeat_age`).
20. **`service_logs`** — Sanitized, size-bounded structured logs (`DEBUG`..`CRITICAL`) with secret redaction.
21. **`incident_correlations`** — Topology + temporal correlations (`correlation_group_id`, `relationship_type`, `reason`, `uq_incident_correlation_pair`).
22. **`infrastructure_connections`** — Hybrid Quick/Advanced Connect integration records (`connection_mode`, `inbound_key_hash`, `encrypted_credential`, `discovered_inventory`, `status`).
23. **`ingestion_event_receipts`** — Per-connection idempotency receipts (`uq_ingestion_receipt_conn_event`).
24. **`notifications`** — Persistent in-app operational notifications (`organization_id`, `incident_id`, `category`, `severity`, `fingerprint`, `is_read`).
25. **`notification_preferences`** — Per-user/organization channel and severity filters (`in_app_enabled`, `email_enabled`, `min_severity`, `uq_notification_pref_user_org`).
26. **`notification_delivery_attempts`** — Delivery audit log (`channel`, `status` including `sent`/`unconfigured`/`failed`, `error_message`).

### Stage 5 Extensions (`0007_runbook_intelligence_recovery_planning`)
- **`runbooks`:** Extended with `supported_incident_categories`, `supported_service_types`, `required_capabilities`, `required_evidence_types`, `preconditions`, `expected_outcome`, `verification_requirements`, `rollback_available`, `rollback_metadata`, `estimated_duration_range`, `is_diagnostic_only`.
- **`recovery_plans`:** Extended with `organization_id`, `environment_id`, `service_id`, `investigation_revision`, `runbook_version`, `content_hash`, `context_hash`, `rollback_status`, `duration_source`, `is_active`, `uq_recovery_plans_incident_revision`, and partial unique index `uq_recovery_plans_active_incident`.

### Stage 6 Additions & Extensions (`0008_safety_gate_and_approvals`)
27. **`safety_decisions`** — Persisted Safety Gate authorization decisions (`decision`, `readiness_score`, `readiness_label`, `plan_revision`, `plan_content_hash`, `policy_revision`, `agent_mode`, `valid_until`, `uq_safety_decisions_active_plan`).
- **`agent_policies`:** Extended with `scope` (`global`/`organization`/`environment`), `organization_id`, `environment_id`, `policy_revision`, `is_paused`, `pause_reason`, `paused_by`, `paused_at`.
- **`approvals`:** Extended with `organization_id`, `environment_id`, `service_id`, `plan_content_hash`, `policy_revision`, `requested_action`, `risk_level`, `readiness_score`, `approval_snapshot`, and `uq_approvals_pending_plan_revision`.
- **`target_environments`:** Extended with `agent_mode`, `human_takeover_active`, `human_takeover_reason`, `human_takeover_by`, `human_takeover_at`.

### Stage 7 Extensions (`0009_controlled_recovery_execution`)
- **`executions`:** Extended with `organization_id`, `environment_id`, `service_id`, `plan_revision`, `plan_content_hash`, `policy_revision`, `agent_mode`, `trigger_source`, `parent_execution_id`, `is_rollback`, `rollback_eligible`, `is_active`, `pre_action_state`, `authorization_snapshot`, `verification_handoff`, and partial unique index `uq_executions_active_incident`.
- **`execution_steps`:** Extended with `title`, `idempotency_key`, `external_operation_id`, `duration_ms`, `dispatched`, `uncertain_outcome`.
- **`infrastructure_connections`:** Extended with `circuit_state`, `consecutive_failures`, `circuit_opened_at`, `circuit_last_error`.

### Stage 8 Schema Additions (`0010_independent_recovery_verification`)
- **`VerificationStatus` enum (`app/models/enums.py`):** Extended with `partially_recovered`, `unstable`, and `inconclusive`.
- **`verification_results` (`app/models/execution.py`):** Extended with `organization_id`, `environment_id`, `service_id`, `verification_score`, `recovery_attribution`, `stabilization_required_count`, `stabilization_observed_count`, `stabilization_started_at`, `last_observation_at`, `seen_observation_ids`, `verification_deadline`, `is_active`, partial unique index `uq_verification_results_active_incident`, and nullable `execution_id`.
- **`incidents` (`app/models/incident.py`):** Extended with `recurrence_of_incident_id`, `recurrence_count`, `recovery_attribution`, and `escalation_reason`.

### Stage 9 Schema Additions (`0011_demo_environment_integration`)
- **`infrastructure_connections` (`app/models/integrations.py`):** Extended with `recovery_credential_encrypted` and `simulator_credential_encrypted` to separate recovery and sandbox simulator credentials from monitoring credentials.
- **Isolated `nova_store` Database (`E:\DEMO TEST - [NOVA STORE]\backend\app\models.py`):** Separate PostgreSQL database containing `nova_products`, `nova_orders`, `nova_order_items`, `nova_worker_heartbeats`, `nova_sandbox_state`, `nova_recovery_operations`, `nova_telemetry_counters`, and `nova_webhook_deliveries`.


## Stage 10 Tables (`0012_business_impact_analytics_reporting`)

- **`business_service_mappings`**: Maps technical `Service` records to `business_function_name`, `business_criticality`, `owner_team`, and `is_demo_data` per organization.
- **`business_cost_models`**: Configures per-organization/environment `currency`, `cost_per_minute`, `assumptions`, `is_active`, and `is_demo_estimate` (clearly separated from unconfigured financial impact).
- **`reliability_objectives`**: Stores organization/service `target_availability_pct`, `target_mttr_seconds`, and `evaluation_window_days`.
- **`report_audit_records`**: Persists audit metadata (`report_type`, `report_format`, `scope_json`, `generated_by_user_id`, `created_at`) for generated PDF/CSV/JSON reports.
