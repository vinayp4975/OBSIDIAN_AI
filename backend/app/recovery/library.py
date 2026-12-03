from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.enums import RiskLevel
from app.models.recovery import Runbook, RunbookStep

ALLOWED_ACTION_KEYS: set[str] = {
    "verify_upstream_dependencies",
    "check_application_logs",
    "restart_application_service",
    "verify_http_health",
    "inspect_api_error_logs",
    "verify_downstream_dependencies",
    "restart_api_service",
    "verify_api_health",
    "verify_db_reachability",
    "inspect_db_connection_pool",
    "reset_db_connection_pool",
    "verify_db_query_health",
    "inspect_worker_heartbeat",
    "check_queue_backlog",
    "restart_worker_process",
    "verify_worker_heartbeat",
    "collect_resource_metrics",
    "inspect_slow_dependencies",
    "correlate_error_logs",
    "prepare_escalation_brief",
}

PREDEFINED_RUNBOOKS: list[dict[str, Any]] = [
    {
        "runbook_key": "web-app-availability-recovery",
        "name": "Web Application Availability Recovery",
        "description": "Prepare recovery for an unavailable customer web application using dependency checks and supported application restart.",
        "category": "availability",
        "version": 1,
        "risk_level": RiskLevel.MEDIUM.value,
        "approval_required": True,
        "is_diagnostic_only": False,
        "supported_incident_categories": ["availability", "http_5xx", "reachability"],
        "supported_service_types": ["application", "gateway"],
        "required_capabilities": ["app_restart"],
        "required_evidence_types": ["health_check"],
        "preconditions": [
            {"key": "environment_active", "label": "Target environment is active", "mandatory": True},
            {"key": "service_active", "label": "Target web application service exists and is active", "mandatory": True},
            {"key": "capability_app_restart", "label": "Authorized 'app_restart' integration capability is validated", "mandatory": True},
            {"key": "evidence_present", "label": "Availability or HTTP health-check evidence is recorded", "mandatory": True},
        ],
        "expected_outcome": "Web application responds with HTTP 2xx/3xx health checks and active incident is ready for Stage 8 verification.",
        "verification_requirements": [
            {"check": "http_health", "target": "primary_service", "expected": "HTTP 200-399 within latency SLA"},
            {"check": "dependency_health", "target": "upstream_dependencies", "expected": "No critical upstream failures"},
        ],
        "rollback_available": True,
        "rollback_metadata": {
            "status": "available",
            "conditions": ["Previous healthy release/process state is retained by the host orchestrator."],
            "objective": "Revert web application process state if post-restart health degrades.",
            "limitations": ["Does not revert external database schema or persistent session state."],
            "data_preservation": "Stateless web tier; in-flight HTTP requests may briefly drop during restart.",
        },
        "estimated_duration_range": {
            "min_seconds": 30,
            "max_seconds": 120,
            "source": "configured_estimate",
            "label": "30–120s (configured estimate)",
        },
        "steps": [
            {
                "step_order": 1,
                "title": "Verify upstream dependencies",
                "description": "Check whether upstream API or database dependencies are healthy before restarting the web tier.",
                "action_key": "verify_upstream_dependencies",
                "action_parameters": {"scope": "upstream", "read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 2,
                "title": "Inspect recent web application logs",
                "description": "Review bounded recent error logs to confirm process crash or hung worker symptoms.",
                "action_key": "check_application_logs",
                "action_parameters": {"window_minutes": 15, "read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 3,
                "title": "Restart web application service",
                "description": "Execute authorized application restart via the client integration adapter.",
                "action_key": "restart_application_service",
                "action_parameters": {"capability": "app_restart", "graceful": True},
                "timeout_seconds": 90,
                "max_retries": 1,
                "approval_required": True,
            },
            {
                "step_order": 4,
                "title": "Verify post-recovery HTTP health",
                "description": "Confirm sustained HTTP 2xx health probe responses before marking recovery verified.",
                "action_key": "verify_http_health",
                "action_parameters": {"consecutive_successes": 2},
                "timeout_seconds": 45,
                "max_retries": 2,
                "approval_required": False,
            },
        ],
    },
    {
        "runbook_key": "api-service-recovery",
        "name": "API Service Recovery",
        "description": "Prepare recovery for an unavailable or severely degraded API service with error-log inspection and dependency checks.",
        "category": "availability",
        "version": 1,
        "risk_level": RiskLevel.MEDIUM.value,
        "approval_required": True,
        "is_diagnostic_only": False,
        "supported_incident_categories": ["availability", "http_5xx", "error_spike", "reachability"],
        "supported_service_types": ["api", "gateway"],
        "required_capabilities": ["api_restart"],
        "required_evidence_types": ["health_check", "log"],
        "preconditions": [
            {"key": "environment_active", "label": "Target environment is active", "mandatory": True},
            {"key": "service_active", "label": "Target API service exists and is active", "mandatory": True},
            {"key": "capability_api_restart", "label": "Authorized 'api_restart' integration capability is validated", "mandatory": True},
            {"key": "evidence_present", "label": "API health or error-log evidence is recorded", "mandatory": True},
        ],
        "expected_outcome": "API service resumes healthy request handling with reduced 5xx error rates.",
        "verification_requirements": [
            {"check": "api_health", "target": "primary_service", "expected": "HTTP 200 health endpoint & error rate < 5%"},
            {"check": "downstream_check", "target": "dependent_services", "expected": "Dependent callers recover"},
        ],
        "rollback_available": True,
        "rollback_metadata": {
            "status": "available",
            "conditions": ["Graceful worker drain is supported by the client API adapter."],
            "objective": "Abort restart and restore prior worker pool configuration if errors spike.",
            "limitations": ["Active requests during restart may receive 503 and require client retry."],
            "data_preservation": "API tier is stateless; transactional writes remain guarded by database ACID boundaries.",
        },
        "estimated_duration_range": {
            "min_seconds": 30,
            "max_seconds": 90,
            "source": "configured_estimate",
            "label": "30–90s (configured estimate)",
        },
        "steps": [
            {
                "step_order": 1,
                "title": "Inspect API error logs",
                "description": "Verify 5xx stack traces, timeout spikes, or unhandled exceptions.",
                "action_key": "inspect_api_error_logs",
                "action_parameters": {"window_minutes": 15, "read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 2,
                "title": "Verify downstream dependencies",
                "description": "Ensure database or cache dependencies are reachable before restarting the API.",
                "action_key": "verify_downstream_dependencies",
                "action_parameters": {"scope": "upstream", "read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 3,
                "title": "Restart API service",
                "description": "Trigger graceful API service restart through the validated client integration endpoint.",
                "action_key": "restart_api_service",
                "action_parameters": {"capability": "api_restart", "graceful": True},
                "timeout_seconds": 60,
                "max_retries": 1,
                "approval_required": True,
            },
            {
                "step_order": 4,
                "title": "Verify API health and latency",
                "description": "Confirm health endpoint returns 200 OK and latency stabilizes.",
                "action_key": "verify_api_health",
                "action_parameters": {"consecutive_successes": 2},
                "timeout_seconds": 45,
                "max_retries": 2,
                "approval_required": False,
            },
        ],
    },
    {
        "runbook_key": "database-connectivity-recovery",
        "name": "Database Connectivity Recovery",
        "description": "Prepare a cautious recovery strategy for database connectivity failures with pool diagnostics, data integrity safeguards, and mandatory human approval.",
        "category": "database_connectivity",
        "version": 1,
        "risk_level": RiskLevel.HIGH.value,
        "approval_required": True,
        "is_diagnostic_only": False,
        "supported_incident_categories": ["database_connectivity", "connectivity", "availability"],
        "supported_service_types": ["database"],
        "required_capabilities": ["db_pool_reset"],
        "required_evidence_types": ["health_check", "metric"],
        "preconditions": [
            {"key": "environment_active", "label": "Target environment is active", "mandatory": True},
            {"key": "service_active", "label": "Target database service exists and is active", "mandatory": True},
            {"key": "capability_db_pool_reset", "label": "Authorized 'db_pool_reset' capability is validated (no blind DB restart)", "mandatory": True},
            {"key": "evidence_present", "label": "Database connectivity or latency observations are recorded", "mandatory": True},
        ],
        "expected_outcome": "Stale connection pool slots are recycled safely without forced database engine termination.",
        "verification_requirements": [
            {"check": "db_connectivity", "target": "primary_service", "expected": "SELECT 1 / connection latency within threshold"},
            {"check": "dependent_services", "target": "downstream_services", "expected": "API/application database queries succeed"},
        ],
        "rollback_available": False,
        "rollback_metadata": {
            "status": "unavailable",
            "conditions": ["Connection pool resets terminate idle/broken sockets and cannot be undone."],
            "objective": "No automatic rollback; escalate to DBA if pool reset does not restore connectivity.",
            "limitations": ["In-flight uncommitted transactions on reset connections will roll back cleanly at DB level."],
            "data_preservation": "Preserves committed data; avoids destructive database server restart.",
        },
        "estimated_duration_range": {
            "min_seconds": 45,
            "max_seconds": 180,
            "source": "configured_estimate",
            "label": "45–180s (configured estimate)",
        },
        "steps": [
            {
                "step_order": 1,
                "title": "Verify database reachability",
                "description": "Test network reachability and handshake latency without modifying database state.",
                "action_key": "verify_db_reachability",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 2,
                "title": "Inspect connection pool saturation",
                "description": "Review active connections, lock waits, and pool exhaustion telemetry.",
                "action_key": "inspect_db_connection_pool",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 3,
                "title": "Reset stale database connection pool",
                "description": "Recycle stale client connection pools rather than restarting the database engine.",
                "action_key": "reset_db_connection_pool",
                "action_parameters": {"capability": "db_pool_reset", "preserve_committed_data": True},
                "timeout_seconds": 60,
                "max_retries": 0,
                "approval_required": True,
            },
            {
                "step_order": 4,
                "title": "Verify database query health",
                "description": "Confirm connection latency and dependent API health checks recover.",
                "action_key": "verify_db_query_health",
                "action_parameters": {"consecutive_successes": 2},
                "timeout_seconds": 45,
                "max_retries": 2,
                "approval_required": False,
            },
        ],
    },
    {
        "runbook_key": "background-worker-recovery",
        "name": "Background Worker Recovery",
        "description": "Prepare recovery for missing worker heartbeats or stalled background job queues with duplicate-task safeguards.",
        "category": "worker_heartbeat",
        "version": 1,
        "risk_level": RiskLevel.MEDIUM.value,
        "approval_required": True,
        "is_diagnostic_only": False,
        "supported_incident_categories": ["worker_heartbeat", "queue_stall", "availability"],
        "supported_service_types": ["worker"],
        "required_capabilities": ["worker_restart"],
        "required_evidence_types": ["health_check"],
        "preconditions": [
            {"key": "environment_active", "label": "Target environment is active", "mandatory": True},
            {"key": "service_active", "label": "Target worker service exists and is active", "mandatory": True},
            {"key": "capability_worker_restart", "label": "Authorized 'worker_restart' integration capability is validated", "mandatory": True},
            {"key": "evidence_present", "label": "Worker heartbeat staleness or failure evidence is recorded", "mandatory": True},
        ],
        "expected_outcome": "Background worker resumes periodic heartbeats and drains queued jobs without duplicate execution.",
        "verification_requirements": [
            {"check": "worker_heartbeat", "target": "primary_service", "expected": "Fresh heartbeat age < configured threshold"},
        ],
        "rollback_available": False,
        "rollback_metadata": {
            "status": "unavailable",
            "conditions": ["Worker process restart cannot un-trigger already dequeued non-idempotent tasks."],
            "objective": "Halt worker via human escalation if duplicate-task or crash-loop behavior occurs.",
            "limitations": ["Requires idempotent job handlers or lease expiry on target queue."],
            "data_preservation": "Graceful shutdown waits briefly for active job lease release.",
        },
        "estimated_duration_range": {
            "min_seconds": 20,
            "max_seconds": 90,
            "source": "configured_estimate",
            "label": "20–90s (configured estimate)",
        },
        "steps": [
            {
                "step_order": 1,
                "title": "Inspect worker heartbeat telemetry",
                "description": "Confirm last recorded heartbeat timestamp and process exit signals.",
                "action_key": "inspect_worker_heartbeat",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 20,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 2,
                "title": "Check background queue backlog",
                "description": "Inspect queue depth and in-flight job leases to minimize duplicate task execution.",
                "action_key": "check_queue_backlog",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 30,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 3,
                "title": "Restart background worker process",
                "description": "Restart worker process safely via the authorized client integration adapter.",
                "action_key": "restart_worker_process",
                "action_parameters": {"capability": "worker_restart", "wait_for_lease_drain": True},
                "timeout_seconds": 60,
                "max_retries": 1,
                "approval_required": True,
            },
            {
                "step_order": 4,
                "title": "Verify post-recovery worker heartbeat",
                "description": "Confirm fresh worker heartbeat is received within expected interval.",
                "action_key": "verify_worker_heartbeat",
                "action_parameters": {"consecutive_heartbeats": 2},
                "timeout_seconds": 45,
                "max_retries": 2,
                "approval_required": False,
            },
        ],
    },
    {
        "runbook_key": "performance-degradation-assessment",
        "name": "Performance Degradation Assessment",
        "description": "Diagnostic-only runbook for sustained latency, CPU/memory pressure, or environments lacking mutating recovery capabilities.",
        "category": "performance",
        "version": 1,
        "risk_level": RiskLevel.LOW.value,
        "approval_required": False,
        "is_diagnostic_only": True,
        "supported_incident_categories": [
            "latency",
            "cpu_pressure",
            "memory_pressure",
            "performance",
            "error_spike",
            "availability",
            "database_connectivity",
            "worker_heartbeat",
        ],
        "supported_service_types": ["application", "api", "database", "worker", "cache", "gateway", "other"],
        "required_capabilities": [],
        "required_evidence_types": ["metric"],
        "preconditions": [
            {"key": "environment_active", "label": "Target environment is active", "mandatory": True},
            {"key": "service_active", "label": "Target service exists and is active", "mandatory": True},
        ],
        "expected_outcome": "Structured diagnostic brief and human escalation criteria compiled without mutating infrastructure.",
        "verification_requirements": [
            {"check": "diagnostic_completeness", "target": "primary_service", "expected": "Metrics, dependency health, and error logs reviewed"},
        ],
        "rollback_available": False,
        "rollback_metadata": {
            "status": "not_applicable",
            "conditions": ["Diagnostic-only strategy performs zero infrastructure mutations."],
            "objective": "No rollback required.",
            "limitations": ["Does not resolve underlying resource exhaustion automatically."],
            "data_preservation": "Read-only observations only.",
        },
        "estimated_duration_range": {
            "min_seconds": 15,
            "max_seconds": 45,
            "source": "configured_estimate",
            "label": "15–45s (configured estimate)",
        },
        "steps": [
            {
                "step_order": 1,
                "title": "Collect CPU, memory, and latency metrics",
                "description": "Aggregate recent utilization and response latency trends for the affected service.",
                "action_key": "collect_resource_metrics",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 20,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 2,
                "title": "Inspect slow upstream dependencies",
                "description": "Identify dependency bottlenecks contributing to cascading latency.",
                "action_key": "inspect_slow_dependencies",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 20,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 3,
                "title": "Correlate structured error logs",
                "description": "Check for OOM warnings, GC pauses, or thread-pool exhaustion in sanitized logs.",
                "action_key": "correlate_error_logs",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 20,
                "max_retries": 1,
                "approval_required": False,
            },
            {
                "step_order": 4,
                "title": "Prepare operator escalation brief",
                "description": "Package diagnostic findings and escalation thresholds for engineering review.",
                "action_key": "prepare_escalation_brief",
                "action_parameters": {"read_only": True},
                "timeout_seconds": 15,
                "max_retries": 0,
                "approval_required": False,
            },
        ],
    },
]


def ensure_default_runbooks(db: Session) -> list[Runbook]:
    """Idempotently ensure the 5 predefined Stage 5 runbook templates exist."""
    existing_rows = db.scalars(select(Runbook)).all()
    by_key_version = {(r.runbook_key, r.version): r for r in existing_rows}
    created_or_updated = False

    for tpl in PREDEFINED_RUNBOOKS:
        key_ver = (tpl["runbook_key"], tpl["version"])
        rb = by_key_version.get(key_ver)
        if rb is None:
            rb = Runbook(
                runbook_key=tpl["runbook_key"],
                name=tpl["name"],
                description=tpl["description"],
                category=tpl["category"],
                version=tpl["version"],
                risk_level=tpl["risk_level"],
                is_enabled=True,
                approval_required=tpl["approval_required"],
                supported_incident_categories=tpl["supported_incident_categories"],
                supported_service_types=tpl["supported_service_types"],
                required_capabilities=tpl["required_capabilities"],
                required_evidence_types=tpl["required_evidence_types"],
                preconditions=tpl["preconditions"],
                expected_outcome=tpl["expected_outcome"],
                verification_requirements=tpl["verification_requirements"],
                rollback_available=tpl["rollback_available"],
                rollback_metadata=tpl["rollback_metadata"],
                estimated_duration_range=tpl["estimated_duration_range"],
                is_diagnostic_only=tpl["is_diagnostic_only"],
            )
            db.add(rb)
            db.flush()
            for step in tpl["steps"]:
                db.add(
                    RunbookStep(
                        runbook_id=rb.id,
                        step_order=step["step_order"],
                        title=step["title"],
                        description=step["description"],
                        action_key=step["action_key"],
                        action_parameters=step["action_parameters"],
                        timeout_seconds=step["timeout_seconds"],
                        max_retries=step["max_retries"],
                        approval_required=step["approval_required"],
                    )
                )
            created_or_updated = True
        elif not rb.supported_service_types:
            # Backfill Stage 5 metadata on existing v1 rows without touching is_enabled
            rb.supported_incident_categories = tpl["supported_incident_categories"]
            rb.supported_service_types = tpl["supported_service_types"]
            rb.required_capabilities = tpl["required_capabilities"]
            rb.required_evidence_types = tpl["required_evidence_types"]
            rb.preconditions = tpl["preconditions"]
            rb.expected_outcome = tpl["expected_outcome"]
            rb.verification_requirements = tpl["verification_requirements"]
            rb.rollback_available = tpl["rollback_available"]
            rb.rollback_metadata = tpl["rollback_metadata"]
            rb.estimated_duration_range = tpl["estimated_duration_range"]
            rb.is_diagnostic_only = tpl["is_diagnostic_only"]
            created_or_updated = True

    if created_or_updated:
        db.flush()

    return list(db.scalars(select(Runbook).order_by(Runbook.runbook_key.asc(), Runbook.version.desc())).all())
