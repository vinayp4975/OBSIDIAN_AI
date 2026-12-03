from datetime import datetime, timezone
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.enums import HealthStatus
from app.models.monitoring import MetricSample, MonitoringConfiguration, ServiceLog
from app.models.service import Service
from app.monitoring.collectors.base import BaseCollector, CollectorObservation


class WorkerHeartbeatCollector(BaseCollector):
    collector_type = "worker"

    def __init__(self, db: Session) -> None:
        self.db = db

    async def collect(
        self,
        service: Service,
        config: MonitoringConfiguration,
        allowed_hosts: set[str],
    ) -> CollectorObservation:
        now = datetime.now(timezone.utc)
        latest_metric = self.db.scalar(
            select(MetricSample)
            .where(
                MetricSample.service_id == service.id,
                MetricSample.metric_name == "worker_heartbeat",
            )
            .order_by(desc(MetricSample.recorded_at))
            .limit(1)
        )
        latest_log = self.db.scalar(
            select(ServiceLog)
            .where(
                ServiceLog.service_id == service.id,
                ServiceLog.component == "heartbeat",
            )
            .order_by(desc(ServiceLog.logged_at))
            .limit(1)
        )

        last_heartbeat_at = None
        if latest_metric and latest_log:
            last_heartbeat_at = max(latest_metric.recorded_at, latest_log.logged_at)
        elif latest_metric:
            last_heartbeat_at = latest_metric.recorded_at
        elif latest_log:
            last_heartbeat_at = latest_log.logged_at

        if last_heartbeat_at is None:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="worker_collector",
                error_category="no_heartbeat_received",
                details={"reason": "No worker heartbeat telemetry has been received yet"},
                is_fresh=False,
            )

        age_seconds = max(0, int((now - last_heartbeat_at).total_seconds()))
        if age_seconds > config.heartbeat_ttl_seconds:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNHEALTHY,
                source="worker_collector",
                error_category="stale_worker_heartbeat",
                details={
                    "last_heartbeat_at": last_heartbeat_at.isoformat(),
                    "heartbeat_age_seconds": age_seconds,
                    "ttl_seconds": config.heartbeat_ttl_seconds,
                },
                metrics=[
                    ("worker_heartbeat_age", float(age_seconds), "seconds"),
                    ("service_availability", 0.0, "ratio"),
                ],
            )

        return CollectorObservation(
            service_id=service.id,
            organization_id=service.organization_id,
            environment_id=service.environment_id,
            collector_type=self.collector_type,
            health_result=HealthStatus.HEALTHY,
            source="worker_collector",
            details={
                "last_heartbeat_at": last_heartbeat_at.isoformat(),
                "heartbeat_age_seconds": age_seconds,
                "ttl_seconds": config.heartbeat_ttl_seconds,
            },
            metrics=[
                ("worker_heartbeat_age", float(age_seconds), "seconds"),
                ("service_availability", 1.0, "ratio"),
            ],
        )
