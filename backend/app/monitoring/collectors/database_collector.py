import time
from urllib.parse import urlparse
import psycopg
from app.models.enums import HealthStatus
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.base import (
    BaseCollector,
    CollectorObservation,
    validate_target_host,
)


class DatabaseServiceCollector(BaseCollector):
    collector_type = "database"

    async def collect(
        self,
        service: Service,
        config: MonitoringConfiguration,
        allowed_hosts: set[str],
    ) -> CollectorObservation:
        dsn = config.target_url
        if not dsn or not (dsn.startswith("postgresql://") or dsn.startswith("postgres://")):
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="database_collector",
                error_category="invalid_dsn",
                details={"reason": "Monitored PostgreSQL DSN is missing or invalid"},
                is_fresh=False,
                collector_error=True,
            )

        parsed = urlparse(dsn)
        ok, reason = validate_target_host(parsed.hostname, allowed_hosts)
        if not ok:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="database_collector",
                error_category="target_not_allowed",
                details={"reason": reason},
                is_fresh=False,
                collector_error=True,
            )

        started = time.perf_counter()
        try:
            async with await psycopg.AsyncConnection.connect(
                dsn,
                connect_timeout=config.timeout_seconds,
                autocommit=True,
            ) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()

            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            health = HealthStatus.DEGRADED if latency_ms > config.latency_threshold_ms else HealthStatus.HEALTHY
            err_cat = "high_db_latency" if health == HealthStatus.DEGRADED else None
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=health,
                source="database_collector",
                response_latency_ms=latency_ms,
                error_category=err_cat,
                details={
                    "host": parsed.hostname,
                    "port": parsed.port or 5432,
                    "database": parsed.path.lstrip("/") or "default",
                    "latency_ms": latency_ms,
                },
                metrics=[
                    ("db_connection_latency", float(latency_ms), "ms"),
                    ("service_availability", 1.0, "ratio"),
                ],
            )
        except psycopg.OperationalError as exc:
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            msg = str(exc).lower()
            err_cat = "db_auth_failed" if "password" in msg or "authentication" in msg else "db_connection_failed"
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNREACHABLE,
                source="database_collector",
                response_latency_ms=latency_ms,
                error_category=err_cat,
                details={"host": parsed.hostname, "port": parsed.port or 5432, "error_category": err_cat},
                metrics=[("service_availability", 0.0, "ratio")],
            )
        except Exception as exc:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="database_collector",
                error_category="collector_exception",
                details={"error": type(exc).__name__},
                is_fresh=False,
                collector_error=True,
            )
