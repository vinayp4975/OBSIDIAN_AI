import time
from typing import Any, Optional
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.enums import HealthStatus
from app.models.integrations import InfrastructureConnection
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation, validate_http_target_url


class ClientApiCollector:
    """Continuously polls an authorized Client Integration API (/observations) for service health & metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db

    async def collect(
        self,
        service: Service,
        config: MonitoringConfiguration,
        allowed_hosts: set[str],
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> CollectorObservation:
        conn_id = (service.metadata_json or {}).get("connection_id")
        conn = self.db.get(InfrastructureConnection, conn_id) if conn_id else None
        if conn is None and service.environment_id is not None:
            conn = self.db.scalar(
                select(InfrastructureConnection)
                .where(
                    InfrastructureConnection.environment_id == service.environment_id,
                    InfrastructureConnection.is_active.is_(True),
                    InfrastructureConnection.connection_mode == "advanced_connect",
                )
                .limit(1)
            )

        base_url = (conn.integration_api_url if conn else None) or config.target_url
        if not base_url:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNKNOWN,
                source="client_api",
                error_category="configuration_missing",
                collector_error=True,
                details={"reason": "No integration_api_url configured"},
            )

        obs_url = f"{base_url.rstrip('/')}/observations"
        ok, reason = validate_http_target_url(obs_url, allowed_hosts)
        if not ok:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNKNOWN,
                source="client_api",
                error_category="blocked_target",
                collector_error=True,
                details={"reason": reason},
            )

        headers: dict[str, str] = {"Accept": "application/json"}
        if conn and conn.outbound_credential_encrypted:
            headers["Authorization"] = f"Bearer {conn.outbound_credential_encrypted}"

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0), transport=transport, trust_env=False) as client:
                resp = await client.get(obs_url, headers=headers)
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        except httpx.TimeoutException as exc:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNREACHABLE,
                source="client_api",
                error_category="timeout",
                collector_error=True,
                details={"error": type(exc).__name__},
            )
        except httpx.RequestError as exc:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNREACHABLE,
                source="client_api",
                error_category="connection_error",
                collector_error=True,
                details={"error": type(exc).__name__},
            )

        if resp.status_code >= 400:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNHEALTHY,
                source="client_api",
                http_status=resp.status_code,
                response_latency_ms=latency_ms,
                error_category="http_error",
                details={"http_status": resp.status_code},
            )

        data = resp.json() if resp.content else {}
        ext_key = (service.metadata_json or {}).get("external_service_key") or service.service_key
        match: Optional[dict[str, Any]] = None
        for item in data.get("observations", []):
            if item.get("service_key") == ext_key:
                match = item
                break

        if match is None:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type="client_api",
                health_result=HealthStatus.UNKNOWN,
                source="client_api",
                response_latency_ms=latency_ms,
                details={"reason": f"Service '{ext_key}' absent from /observations"},
            )

        raw_status = str(match.get("health_status") or "unknown").lower()
        status_map = {
            "healthy": HealthStatus.HEALTHY,
            "degraded": HealthStatus.DEGRADED,
            "unhealthy": HealthStatus.UNHEALTHY,
            "unreachable": HealthStatus.UNREACHABLE,
        }
        health_enum = status_map.get(raw_status, HealthStatus.UNKNOWN)

        metrics_list: list[tuple[str, float, str]] = []
        synthetic_flags: dict[str, bool] = {}
        for m in match.get("metrics", []):
            m_name = m.get("metric_name")
            m_val = m.get("value")
            m_unit = m.get("unit") or "unit"
            if isinstance(m_name, str) and isinstance(m_val, (int, float)) and m_val >= 0:
                metrics_list.append((m_name[:80], float(m_val), str(m_unit)[:24]))
                if m.get("synthetic_sandbox_telemetry"):
                    synthetic_flags[m_name] = True

        obs_latency = match.get("latency_ms")
        effective_latency = int(obs_latency) if isinstance(obs_latency, (int, float)) and obs_latency > 0 else latency_ms

        return CollectorObservation(
            service_id=service.id,
            organization_id=service.organization_id,
            environment_id=service.environment_id,
            collector_type="client_api",
            health_result=health_enum,
            source="client_api",
            http_status=match.get("details", {}).get("http_status", 200),
            response_latency_ms=effective_latency,
            metrics=metrics_list,
            details={
                **(match.get("details") or {}),
                "synthetic_sandbox_telemetry": synthetic_flags,
            },
        )
