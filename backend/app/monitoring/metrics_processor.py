from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.models.execution import HealthCheck
from app.models.monitoring import MetricSample, ServiceLog
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation


def record_observation_metrics(
    db: Session,
    service: Service,
    observation: CollectorObservation,
) -> list[MetricSample]:
    if observation.collector_error or not observation.metrics:
        return []

    created: list[MetricSample] = []
    for metric_name, value, unit in observation.metrics:
        if value < 0:
            continue
        sample = MetricSample(
            service_id=service.id,
            organization_id=service.organization_id,
            environment_id=service.environment_id,
            metric_name=metric_name,
            value=float(value),
            unit=unit,
            source=observation.source,
            is_seed=service.is_seed,
            recorded_at=observation.observed_at,
        )
        db.add(sample)
        created.append(sample)
    return created


def compute_service_availability_stats(
    db: Session,
    service_id: uuid.UUID,
    *,
    window_minutes: int = 30,
    min_samples: int = 3,
) -> dict[str, Optional[float] | int]:
    """Compute availability % and error rate % only when sufficient samples exist."""
    since = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
    rows = db.scalars(
        select(MetricSample)
        .where(
            MetricSample.service_id == service_id,
            MetricSample.metric_name == "service_availability",
            MetricSample.recorded_at >= since,
        )
        .order_by(MetricSample.recorded_at.desc())
        .limit(200)
    ).all()

    count = len(rows)
    if count < min_samples:
        return {
            "sample_count": count,
            "availability_pct": None,
            "error_rate_pct": None,
        }

    up_count = sum(1 for row in rows if row.value >= 1.0)
    availability = round((up_count / count) * 100.0, 2)
    error_rate = round(((count - up_count) / count) * 100.0, 2)
    return {
        "sample_count": count,
        "availability_pct": availability,
        "error_rate_pct": error_rate,
    }


def enforce_monitoring_retention(db: Session, retention_days: int = 7) -> dict[str, int]:
    """Delete expired raw monitoring observations, metrics, and logs.

    Never deletes incident-linked Evidence or AuditEvent rows.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))
    deleted_checks = db.execute(delete(HealthCheck).where(HealthCheck.checked_at < cutoff)).rowcount or 0
    deleted_metrics = db.execute(delete(MetricSample).where(MetricSample.recorded_at < cutoff)).rowcount or 0
    deleted_logs = db.execute(delete(ServiceLog).where(ServiceLog.logged_at < cutoff)).rowcount or 0
    return {
        "deleted_health_checks": int(deleted_checks),
        "deleted_metric_samples": int(deleted_metrics),
        "deleted_service_logs": int(deleted_logs),
    }
