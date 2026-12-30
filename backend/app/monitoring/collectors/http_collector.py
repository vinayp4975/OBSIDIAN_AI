import time
from typing import Optional
from urllib.parse import urljoin
import httpx
from app.models.enums import HealthStatus
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.base import (
    BaseCollector,
    CollectorObservation,
    validate_http_target_url,
)


class HttpServiceCollector(BaseCollector):
    collector_type = "http"

    async def collect(
        self,
        service: Service,
        config: MonitoringConfiguration,
        allowed_hosts: set[str],
        bearer_token: Optional[str] = None,
    ) -> CollectorObservation:
        base_url = config.target_url
        ok, reason = validate_http_target_url(base_url, allowed_hosts)
        if not ok:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="http_collector",
                error_category="target_not_allowed",
                details={"reason": reason},
                is_fresh=False,
                collector_error=True,
            )

        endpoint = config.health_endpoint or ""
        full_url = urljoin(base_url.rstrip("/") + "/", endpoint.lstrip("/")) if endpoint else base_url
        ok_full, reason_full = validate_http_target_url(full_url, allowed_hosts)
        if not ok_full:
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNKNOWN,
                source="http_collector",
                error_category="target_not_allowed",
                details={"reason": reason_full},
                is_fresh=False,
                collector_error=True,
            )

        headers = {"Accept": "application/json,text/plain"}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                follow_redirects=False,
                timeout=float(config.timeout_seconds),
                trust_env=False,
            ) as client:
                resp = await client.get(full_url, headers=headers)
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            metrics: list[tuple[str, float, str]] = [
                ("response_latency", float(latency_ms), "ms"),
                ("http_status", float(resp.status_code), "code"),
            ]

            reported_status = None
            content_type = (resp.headers.get("content-type") or "").lower()
            if "application/json" in content_type and len(resp.content) <= 4096:
                try:
                    body = resp.json()
                    if isinstance(body, dict):
                        raw = body.get("status")
                        if isinstance(raw, str):
                            reported_status = raw.strip().lower()
                except Exception:
                    reported_status = None

            if 200 <= resp.status_code < 400:
                if reported_status in {"unhealthy", "unavailable", "down", "error"}:
                    health = HealthStatus.UNHEALTHY
                    err_cat = "unhealthy_payload"
                    avail = 0.0
                elif reported_status == "degraded" or latency_ms > config.latency_threshold_ms:
                    health = HealthStatus.DEGRADED
                    err_cat = "high_latency" if latency_ms > config.latency_threshold_ms else "degraded_payload"
                    avail = 1.0
                else:
                    health = HealthStatus.HEALTHY
                    err_cat = None
                    avail = 1.0
            elif resp.status_code >= 500:
                health = HealthStatus.UNHEALTHY
                err_cat = f"http_{resp.status_code}"
                avail = 0.0
            else:
                health = HealthStatus.UNHEALTHY
                err_cat = f"unexpected_http_{resp.status_code}"
                avail = 0.0

            metrics.append(("service_availability", avail, "ratio"))
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=health,
                source="http_collector",
                response_latency_ms=latency_ms,
                http_status=resp.status_code,
                error_category=err_cat,
                details={
                    "url": full_url,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "reported_status": reported_status,
                },
                metrics=metrics,
            )
        except httpx.TimeoutException:
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNREACHABLE,
                source="http_collector",
                response_latency_ms=latency_ms,
                error_category="request_timeout",
                details={"url": full_url, "timeout_seconds": config.timeout_seconds},
                metrics=[
                    ("response_latency", float(latency_ms), "ms"),
                    ("service_availability", 0.0, "ratio"),
                ],
            )
        except httpx.RequestError as exc:
            latency_ms = max(0, int((time.perf_counter() - started) * 1000))
            return CollectorObservation(
                service_id=service.id,
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                collector_type=self.collector_type,
                health_result=HealthStatus.UNREACHABLE,
                source="http_collector",
                response_latency_ms=latency_ms,
                error_category="connection_error",
                details={"url": full_url, "error": type(exc).__name__},
                metrics=[("service_availability", 0.0, "ratio")],
            )
