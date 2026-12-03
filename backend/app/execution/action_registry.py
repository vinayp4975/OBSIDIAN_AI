from dataclasses import dataclass
from typing import Optional
from app.core.exceptions import AppError
from app.models.enums import RiskLevel, ServiceType


@dataclass(frozen=True)
class ActionDefinition:
    action_key: str
    is_mutating: bool
    required_capability: Optional[str]
    supported_service_types: tuple[str, ...]
    risk_level: str
    max_duration_seconds: int
    retry_safe: bool
    max_retries: int
    rollback_action_key: Optional[str] = None


_ALL_SVC = (
    ServiceType.APPLICATION.value,
    ServiceType.API.value,
    ServiceType.DATABASE.value,
    ServiceType.WORKER.value,
    ServiceType.CACHE.value,
    ServiceType.GATEWAY.value,
    ServiceType.OTHER.value,
)

ACTION_REGISTRY: dict[str, ActionDefinition] = {
    # Read-only diagnostic & verification actions
    "verify_upstream_dependencies": ActionDefinition("verify_upstream_dependencies", False, None, _ALL_SVC, RiskLevel.LOW.value, 30, True, 1),
    "check_application_logs": ActionDefinition("check_application_logs", False, None, ("application", "gateway"), RiskLevel.LOW.value, 30, True, 1),
    "verify_http_health": ActionDefinition("verify_http_health", False, None, ("application", "gateway"), RiskLevel.LOW.value, 30, True, 2),
    "inspect_api_error_logs": ActionDefinition("inspect_api_error_logs", False, None, ("api", "gateway"), RiskLevel.LOW.value, 30, True, 1),
    "verify_downstream_dependencies": ActionDefinition("verify_downstream_dependencies", False, None, _ALL_SVC, RiskLevel.LOW.value, 30, True, 1),
    "verify_api_health": ActionDefinition("verify_api_health", False, None, ("api", "gateway"), RiskLevel.LOW.value, 30, True, 2),
    "verify_db_reachability": ActionDefinition("verify_db_reachability", False, None, ("database",), RiskLevel.LOW.value, 30, True, 1),
    "inspect_db_connection_pool": ActionDefinition("inspect_db_connection_pool", False, None, ("database",), RiskLevel.LOW.value, 30, True, 1),
    "verify_db_query_health": ActionDefinition("verify_db_query_health", False, None, ("database",), RiskLevel.LOW.value, 30, True, 2),
    "inspect_worker_heartbeat": ActionDefinition("inspect_worker_heartbeat", False, None, ("worker",), RiskLevel.LOW.value, 20, True, 1),
    "check_queue_backlog": ActionDefinition("check_queue_backlog", False, None, ("worker",), RiskLevel.LOW.value, 30, True, 1),
    "verify_worker_heartbeat": ActionDefinition("verify_worker_heartbeat", False, None, ("worker",), RiskLevel.LOW.value, 30, True, 2),
    "collect_resource_metrics": ActionDefinition("collect_resource_metrics", False, None, _ALL_SVC, RiskLevel.LOW.value, 20, True, 1),
    "inspect_slow_dependencies": ActionDefinition("inspect_slow_dependencies", False, None, _ALL_SVC, RiskLevel.LOW.value, 20, True, 1),
    "correlate_error_logs": ActionDefinition("correlate_error_logs", False, None, _ALL_SVC, RiskLevel.LOW.value, 20, True, 1),
    "prepare_escalation_brief": ActionDefinition("prepare_escalation_brief", False, None, _ALL_SVC, RiskLevel.LOW.value, 15, True, 0),
    # Controlled mutating sandbox recovery actions
    "restart_application_service": ActionDefinition(
        "restart_application_service",
        True,
        "app_restart",
        ("application", "gateway"),
        RiskLevel.MEDIUM.value,
        60,
        True,
        2,
        rollback_action_key="rollback_application_service",
    ),
    "restart_api_service": ActionDefinition(
        "restart_api_service",
        True,
        "api_restart",
        ("api", "gateway"),
        RiskLevel.MEDIUM.value,
        60,
        True,
        2,
        rollback_action_key="rollback_api_service",
    ),
    "reset_db_connection_pool": ActionDefinition(
        "reset_db_connection_pool",
        True,
        "db_pool_reset",
        ("database",),
        RiskLevel.HIGH.value,
        60,
        False,
        0,
        rollback_action_key=None,
    ),
    "restart_worker_process": ActionDefinition(
        "restart_worker_process",
        True,
        "worker_restart",
        ("worker",),
        RiskLevel.MEDIUM.value,
        60,
        False,
        0,
        rollback_action_key=None,
    ),
}


def validate_action_for_execution(
    action_key: str,
    *,
    service_type: Optional[str],
    validated_capabilities: list[str],
) -> ActionDefinition:
    defn = ACTION_REGISTRY.get(action_key)
    if defn is None:
        raise AppError(
            f"Action '{action_key}' is not in the controlled Action Registry.",
            status_code=422,
            code="UNREGISTERED_ACTION_KEY",
        )
    if service_type and service_type not in defn.supported_service_types:
        raise AppError(
            f"Action '{action_key}' does not support service type '{service_type}'.",
            status_code=422,
            code="UNSUPPORTED_SERVICE_TYPE",
        )
    if defn.required_capability and defn.required_capability not in validated_capabilities:
        raise AppError(
            f"Required capability '{defn.required_capability}' is not validated for this environment.",
            status_code=422,
            code="MISSING_CAPABILITY",
        )
    return defn
