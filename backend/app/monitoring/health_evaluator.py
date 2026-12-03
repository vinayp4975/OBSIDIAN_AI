from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.models.enums import CheckType, HealthStatus
from app.models.execution import HealthCheck
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification

_CHECK_TYPE_MAP = {
    "http": CheckType.HTTP.value,
    "database": CheckType.DATABASE.value,
    "worker": CheckType.PROCESS.value,
}


def evaluate_and_record_health(
    db: Session,
    service: Service,
    config: MonitoringConfiguration,
    observation: CollectorObservation,
) -> Optional[str]:
    """Persist HealthCheck and apply hysteresis to Service.health_status.

    Returns the new health_status if a transition occurred, else None.
    """
    now = observation.observed_at or datetime.now(timezone.utc)

    check_row = HealthCheck(
        service_id=service.id,
        check_type=_CHECK_TYPE_MAP.get(observation.collector_type, CheckType.HTTP.value),
        status=observation.health_result.value,
        response_time_ms=observation.response_latency_ms,
        result_data={
            "observation_id": str(observation.observation_id),
            "collector_type": observation.collector_type,
            "http_status": observation.http_status,
            "error_category": observation.error_category,
            "source": observation.source,
            "is_fresh": observation.is_fresh,
            "collector_error": observation.collector_error,
            **observation.details,
        },
        checked_at=now,
    )
    db.add(check_row)

    # Never interpret collector configuration/allowlist errors as target service failure
    if observation.collector_error:
        config.last_error = observation.error_category or "collector_error"
        config.last_run_at = now
        return None

    config.last_error = None
    config.last_run_at = now
    service.last_checked_at = now

    previous_status = service.health_status
    observed = observation.health_result
    new_status: Optional[str] = None

    if observed == HealthStatus.HEALTHY:
        service.consecutive_failures = 0
        service.consecutive_successes += 1
        if previous_status in {
            HealthStatus.UNKNOWN.value,
            HealthStatus.DEGRADED.value,
            HealthStatus.UNHEALTHY.value,
            HealthStatus.UNREACHABLE.value,
        }:
            if previous_status == HealthStatus.UNKNOWN.value or service.consecutive_successes >= config.recovery_threshold:
                new_status = HealthStatus.HEALTHY.value
    elif observed == HealthStatus.DEGRADED:
        service.consecutive_successes = 0
        service.consecutive_failures += 1
        if previous_status in {HealthStatus.HEALTHY.value, HealthStatus.UNKNOWN.value}:
            if service.consecutive_failures >= min(2, config.failure_threshold):
                new_status = HealthStatus.DEGRADED.value
    elif observed in {HealthStatus.UNHEALTHY, HealthStatus.UNREACHABLE}:
        service.consecutive_successes = 0
        service.consecutive_failures += 1
        if service.consecutive_failures >= config.failure_threshold:
            new_status = observed.value
    else:
        # UNKNOWN / stale
        service.consecutive_successes = 0

    if new_status and new_status != previous_status:
        service.health_status = new_status
        service.last_health_transition_at = now
        record_audit_event(
            db,
            actor_type="system",
            actor_id="monitoring_engine",
            action="service.health_transition",
            entity_type="service",
            entity_id=str(service.id),
            organization_id=service.organization_id,
            event_data={
                "service_key": service.service_key,
                "previous_status": previous_status,
                "new_status": new_status,
                "collector_type": observation.collector_type,
                "consecutive_failures": service.consecutive_failures,
                "consecutive_successes": service.consecutive_successes,
            },
        )
        if new_status == HealthStatus.HEALTHY.value and previous_status in {
            HealthStatus.UNHEALTHY.value,
            HealthStatus.UNREACHABLE.value,
            HealthStatus.DEGRADED.value,
        }:
            emit_notification(
                db,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                category="service_recovered",
                severity="low",
                title=f"{service.name} health restored",
                message=f"Observed health transitioned from {previous_status} to healthy.",
                fingerprint=f"service_recovered:{service.id}:{now.strftime('%Y%m%d%H%M')}",
            )
        return new_status

    return None
