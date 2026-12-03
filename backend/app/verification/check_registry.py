from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class VerificationCheckDefinition:
    check_id: str
    name: str
    applicable_service_types: tuple[str, ...]
    required_observation_type: str
    expected_condition: str
    mandatory: bool


VERIFICATION_CHECK_REGISTRY: dict[str, VerificationCheckDefinition] = {
    "http_availability": VerificationCheckDefinition(
        check_id="http_availability",
        name="HTTP Availability",
        applicable_service_types=("application", "api", "gateway"),
        required_observation_type="health_check",
        expected_condition="Fresh HTTP health probe returns healthy (2xx/3xx).",
        mandatory=True,
    ),
    "http_response_latency": VerificationCheckDefinition(
        check_id="http_response_latency",
        name="HTTP Response Latency",
        applicable_service_types=("application", "api", "gateway"),
        required_observation_type="health_check",
        expected_condition="Response latency <= 2000ms.",
        mandatory=False,
    ),
    "api_functionality": VerificationCheckDefinition(
        check_id="api_functionality",
        name="API Functionality",
        applicable_service_types=("api", "gateway"),
        required_observation_type="health_check",
        expected_condition="API health endpoint responds cleanly without active 5xx error spikes.",
        mandatory=True,
    ),
    "database_connectivity": VerificationCheckDefinition(
        check_id="database_connectivity",
        name="Database Connectivity",
        applicable_service_types=("database",),
        required_observation_type="health_check",
        expected_condition="Authorized database connectivity check succeeds.",
        mandatory=True,
    ),
    "worker_heartbeat_freshness": VerificationCheckDefinition(
        check_id="worker_heartbeat_freshness",
        name="Worker Heartbeat Freshness",
        applicable_service_types=("worker",),
        required_observation_type="health_check",
        expected_condition="Fresh worker heartbeat received within threshold.",
        mandatory=True,
    ),
    "resource_metric_recovery": VerificationCheckDefinition(
        check_id="resource_metric_recovery",
        name="Resource Metric Recovery",
        applicable_service_types=("application", "api", "database", "worker", "cache", "gateway", "other"),
        required_observation_type="metric_sample",
        expected_condition="Triggering CPU/memory/latency metric returned within acceptable range.",
        mandatory=True,
    ),
    "dependency_health": VerificationCheckDefinition(
        check_id="dependency_health",
        name="Dependency Health",
        applicable_service_types=("application", "api", "database", "worker", "cache", "gateway", "other"),
        required_observation_type="service_dependency",
        expected_condition="Critical upstream and dependent services are healthy.",
        mandatory=True,
    ),
    "sandbox_application_functionality": VerificationCheckDefinition(
        check_id="sandbox_application_functionality",
        name="Sandbox Functional Check",
        applicable_service_types=("application", "api"),
        required_observation_type="integration_health",
        expected_condition="Read-only functional health check succeeds (Quick Connect limited to URL availability).",
        mandatory=False,
    ),
}


def get_required_checks_for_incident(category: str, service_type: Optional[str]) -> list[str]:
    checks: list[str] = []
    if category in {"latency", "cpu_pressure", "memory_pressure", "performance"}:
        checks.append("resource_metric_recovery")
    if service_type == "database" or category == "database_connectivity":
        checks.append("database_connectivity")
    elif service_type == "worker" or category == "worker_heartbeat":
        checks.append("worker_heartbeat_freshness")
    elif service_type == "api" or category in {"http_5xx", "error_spike"}:
        checks.extend(["http_availability", "api_functionality", "http_response_latency"])
    else:
        checks.extend(["http_availability", "http_response_latency"])
    checks.extend(["dependency_health", "sandbox_application_functionality"])
    return list(dict.fromkeys(checks))
