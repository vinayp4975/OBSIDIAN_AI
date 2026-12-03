from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.detection.correlation import correlate_related_incidents
from app.detection.deduplication import upsert_detected_incident
from app.models.enums import EvidenceType, HealthStatus
from app.models.incident import Incident
from app.models.monitoring import MetricSample, MonitoringConfiguration, ServiceLog
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation
from app.monitoring.metrics_processor import compute_service_availability_stats
from app.services.audit_service import record_audit_event


def _in_grace_period(service: Service, config: MonitoringConfiguration, now: datetime) -> bool:
    if config.grace_period_seconds <= 0:
        return False
    age = (now - service.created_at).total_seconds()
    return age < config.grace_period_seconds


def evaluate_detection_rules(
    db: Session,
    service: Service,
    config: MonitoringConfiguration,
    observation: CollectorObservation,
) -> Optional[Incident]:
    """Evaluate 6 detection categories + security anomaly awareness with false-positive prevention."""
    now = observation.observed_at or datetime.now(timezone.utc)

    if observation.collector_error or not observation.is_fresh:
        return None

    if config.maintenance_mode:
        record_audit_event(
            db,
            actor_type="system",
            actor_id="detection_engine",
            action="detection.maintenance_suppressed",
            entity_type="service",
            entity_id=str(service.id),
            organization_id=service.organization_id,
            event_data={"service_key": service.service_key, "observed_health": observation.health_result.value},
        )
        return None

    if _in_grace_period(service, config, now):
        return None

    stats = compute_service_availability_stats(db, service.id, window_minutes=30, min_samples=3)
    error_rate_pct = stats["error_rate_pct"] if isinstance(stats["error_rate_pct"], float) else None

    detected_incident: Optional[Incident] = None

    # 1, 3, 5: Service unavailability / DB connectivity / Worker heartbeat failure
    if (
        observation.health_result in {HealthStatus.UNHEALTHY, HealthStatus.UNREACHABLE}
        and service.consecutive_failures >= config.failure_threshold
    ):
        if observation.collector_type == "database":
            category = "database_connectivity"
            rule = "consecutive_db_failures"
            title = f"{service.name}: Database connectivity failure"
        elif observation.collector_type == "worker":
            category = "worker_heartbeat"
            rule = "stale_worker_heartbeat"
            title = f"{service.name}: Worker heartbeat missing or stale"
        else:
            category = "service_unavailability"
            rule = "consecutive_health_failures"
            title = f"{service.name}: Service unavailable ({observation.error_category or 'health_check_failed'})"

        detected_incident, _ = upsert_detected_incident(
            db,
            service=service,
            category=category,
            detection_source=observation.source,
            detection_rule=rule,
            title=title,
            description=(
                f"Detected {service.consecutive_failures} consecutive failed {observation.collector_type} "
                f"observations (threshold={config.failure_threshold})."
            ),
            evidence_type=EvidenceType.HEALTH_CHECK,
            evidence_content=(
                f"{observation.collector_type} check returned {observation.health_result.value} "
                f"({observation.error_category or 'no_error_code'})."
            ),
            evidence_payload={
                "observation_id": str(observation.observation_id),
                "http_status": observation.http_status,
                "latency_ms": observation.response_latency_ms,
                "error_category": observation.error_category,
                "consecutive_failures": service.consecutive_failures,
                **observation.details,
            },
            observed_at=now,
            error_rate_pct=error_rate_pct,
        )

    # 2: API / response latency degradation (sustained >= 2 consecutive degraded checks)
    elif observation.health_result == HealthStatus.DEGRADED and service.consecutive_failures >= 2:
        latency = observation.response_latency_ms or 0
        ratio = (latency / max(1, config.latency_threshold_ms)) if latency > 0 else 1.1
        detected_incident, _ = upsert_detected_incident(
            db,
            service=service,
            category="latency",
            detection_source=observation.source,
            detection_rule="sustained_high_latency",
            title=f"{service.name}: Sustained API/service latency degradation",
            description=(
                f"Observed latency {latency}ms exceeded {config.latency_threshold_ms}ms threshold "
                f"across {service.consecutive_failures} consecutive observations."
            ),
            evidence_type=EvidenceType.METRIC,
            evidence_content=f"Response latency {latency}ms > {config.latency_threshold_ms}ms threshold.",
            evidence_payload={
                "latency_ms": latency,
                "threshold_ms": config.latency_threshold_ms,
                "consecutive_degraded": service.consecutive_failures,
            },
            observed_at=now,
            error_rate_pct=error_rate_pct,
            degradation_ratio=ratio,
        )

    # 4: Resource pressure (sustained high CPU or memory from actual target telemetry)
    if detected_incident is None:
        since_metrics = now - timedelta(minutes=10)
        for metric_name, threshold in (
            ("cpu_utilization", config.cpu_threshold_pct),
            ("memory_utilization", config.memory_threshold_pct),
        ):
            recent_samples = db.scalars(
                select(MetricSample)
                .where(
                    MetricSample.service_id == service.id,
                    MetricSample.metric_name == metric_name,
                    MetricSample.recorded_at >= since_metrics,
                )
                .order_by(desc(MetricSample.recorded_at))
                .limit(2)
            ).all()
            if len(recent_samples) >= 2 and all(s.value >= threshold for s in recent_samples):
                latest_val = recent_samples[0].value
                detected_incident, _ = upsert_detected_incident(
                    db,
                    service=service,
                    category="resource_pressure",
                    detection_source="metrics_processor",
                    detection_rule=f"sustained_{metric_name}",
                    title=f"{service.name}: Sustained high {metric_name.replace('_', ' ')}",
                    description=f"Observed {metric_name} at {latest_val:.1f}% (threshold {threshold:.1f}%).",
                    evidence_type=EvidenceType.METRIC,
                    evidence_content=f"{metric_name}={latest_val:.1f}% >= {threshold:.1f}% across consecutive samples.",
                    evidence_payload={
                        "metric_name": metric_name,
                        "value": latest_val,
                        "threshold": threshold,
                    },
                    observed_at=now,
                    degradation_ratio=latest_val / max(1.0, threshold),
                )
                break

    # 6: Repeated application errors & basic security anomaly awareness in ServiceLog
    if detected_incident is None:
        since_logs = now - timedelta(minutes=5)
        error_count = int(
            db.scalar(
                select(func.count(ServiceLog.id)).where(
                    ServiceLog.service_id == service.id,
                    ServiceLog.level.in_(["ERROR", "CRITICAL"]),
                    ServiceLog.logged_at >= since_logs,
                )
            )
            or 0
        )
        if error_count >= 5:
            auth_burst = int(
                db.scalar(
                    select(func.count(ServiceLog.id)).where(
                        ServiceLog.service_id == service.id,
                        ServiceLog.logged_at >= since_logs,
                        ServiceLog.error_code.in_(["AUTH_FAILED", "UNAUTHORIZED", "FORBIDDEN", "HTTP_401", "HTTP_403"]),
                    )
                )
                or 0
            )
            if auth_burst >= 5:
                cat, rule = "security_anomaly", "repeated_auth_failures"
                title = f"{service.name}: Potential authentication/authorization anomaly burst"
            else:
                cat, rule = "error_burst", "repeated_application_errors"
                title = f"{service.name}: Repeated application error burst ({error_count} errors/5m)"

            detected_incident, _ = upsert_detected_incident(
                db,
                service=service,
                category=cat,
                detection_source="log_ingestion",
                detection_rule=rule,
                title=title,
                description=f"Observed {error_count} error-level log events within 5 minutes.",
                evidence_type=EvidenceType.LOG,
                evidence_content=f"{error_count} ERROR/CRITICAL logs in 5m window (auth_anomalies={auth_burst}).",
                evidence_payload={"error_count_5m": error_count, "auth_anomaly_count_5m": auth_burst},
                observed_at=now,
            )

    if detected_incident is not None:
        correlate_related_incidents(db, detected_incident)

    return detected_incident
