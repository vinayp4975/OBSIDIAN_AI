"""HTTP connector for independent target systems (e.g., NOVA STORE on LAN).

All communication happens strictly over HTTP/REST with Bearer token auth and
SSRF allowlist validation (MONITORING_ALLOWED_HOSTS). Target failures remain
isolated and never crash OBSIDIAN AI.
"""

from datetime import datetime, timezone
import time
from typing import Any, Optional
from urllib.parse import urljoin
import httpx
from app.config.settings import get_settings
from app.integrations.target_system.contracts import TargetHealthSnapshot, TargetServiceDescriptor
from app.monitoring.collectors.base import validate_http_target_url


class TargetConnectorError(Exception):
    def __init__(self, message: str, *, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NovaStoreHttpConnector:
    """Standardized HTTP adapter for remote NOVA STORE / target environments."""

    def __init__(
        self,
        base_url: str,
        api_token: Optional[str] = None,
        *,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._timeout = timeout_seconds

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._api_token:
            headers["Authorization"] = f"Bearer {self._api_token}"
        return headers

    def _validate_url(self, url: str) -> None:
        allowed_hosts = get_settings().get_allowed_monitoring_hosts()
        ok, reason = validate_http_target_url(url, allowed_hosts)
        if not ok:
            raise TargetConnectorError(reason or "Target URL blocked by MONITORING_ALLOWED_HOSTS")

    async def register_environment(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._validate_url(self.base_url)

    async def fetch_manifest(self) -> dict[str, Any]:
        manifest_url = urljoin(self.base_url + "/", "manifest")
        self._validate_url(manifest_url)
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=False, trust_env=False) as client:
                resp = await client.get(manifest_url, headers=self._headers())
        except httpx.RequestError as exc:
            raise TargetConnectorError(f"Unable to reach target manifest: {type(exc).__name__}") from exc

        if resp.status_code in {401, 403}:
            raise TargetConnectorError("Target API rejected credentials", status_code=resp.status_code)
        if resp.status_code >= 400:
            raise TargetConnectorError(f"Target manifest returned HTTP {resp.status_code}", status_code=resp.status_code)
        payload = resp.json() if resp.content else {}
        return payload.get("data", payload) if isinstance(payload, dict) else {}

    async def discover_services(self) -> list[TargetServiceDescriptor]:
        manifest = await self.fetch_manifest()
        raw_services = manifest.get("services") or []
        descriptors: list[TargetServiceDescriptor] = []
        for idx, svc in enumerate(raw_services):
            if not isinstance(svc, dict):
                continue
            svc_id = str(svc.get("service_key") or svc.get("id") or f"svc-{idx}")
            descriptors.append(
                TargetServiceDescriptor(
                    id=svc_id,
                    name=str(svc.get("name") or svc_id),
                    type=str(svc.get("service_type") or svc.get("type") or "api"),
                    endpoint=str(svc.get("health_endpoint") or svc.get("endpoint") or ""),
                )
            )
        return descriptors

    async def fetch_service_health(self, service_id: str) -> TargetHealthSnapshot:
        health_url = urljoin(self.base_url + "/", f"services/{service_id}/health")
        self._validate_url(health_url)
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=False, trust_env=False) as client:
                resp = await client.get(health_url, headers=self._headers())
            if resp.status_code >= 400:
                return TargetHealthSnapshot(
                    service_id=service_id,
                    status="unhealthy",
                    checked_at=now_iso,
                    details={"http_status": resp.status_code},
                )
            data = resp.json() if resp.content else {}
            body = data.get("data", data) if isinstance(data, dict) else {}
            raw_status = str(body.get("status") or "healthy").lower()
            mapped = raw_status if raw_status in {"healthy", "degraded", "unhealthy", "unknown"} else "unknown"
            return TargetHealthSnapshot(
                service_id=service_id,
                status=mapped,  # type: ignore[arg-type]
                checked_at=now_iso,
                details=body if isinstance(body, dict) else None,
            )
        except Exception as exc:
            return TargetHealthSnapshot(
                service_id=service_id,
                status="unknown",
                checked_at=now_iso,
                details={"error": f"{type(exc).__name__}: {exc}"},
            )


def check_target_system_health(
    base_url: str,
    *,
    api_token: Optional[str] = None,
    timeout_seconds: float = 2.0,
) -> dict[str, Any]:
    """Synchronously probe target system reachability and evidence endpoint without raising."""
    clean_base = base_url.rstrip("/")
    if clean_base.endswith("/manifest"):
        clean_base = clean_base[: -len("/manifest")]

    allowed_hosts = get_settings().get_allowed_monitoring_hosts()
    ok, reason = validate_http_target_url(clean_base, allowed_hosts)
    if not ok:
        return {
            "reachable": False,
            "evidence_collection": "failed",
            "latency_ms": 0,
            "error": reason or "Blocked by MONITORING_ALLOWED_HOSTS",
        }

    headers = {"Accept": "application/json"}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    manifest_url = f"{clean_base}/manifest"
    health_url = f"{clean_base}/health"
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_seconds, follow_redirects=False, trust_env=False) as client:
            resp = client.get(manifest_url, headers=headers)
            if resp.status_code == 404:
                resp = client.get(health_url, headers=headers)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        if resp.status_code in {401, 403}:
            return {
                "reachable": True,
                "evidence_collection": "failed",
                "latency_ms": latency_ms,
                "error": f"Target rejected credentials (HTTP {resp.status_code})",
            }
        if resp.status_code >= 400:
            return {
                "reachable": False,
                "evidence_collection": "failed",
                "latency_ms": latency_ms,
                "error": f"Target returned HTTP {resp.status_code}",
            }
        return {
            "reachable": True,
            "evidence_collection": "ok",
            "latency_ms": latency_ms,
            "error": None,
        }
    except Exception as exc:
        return {
            "reachable": False,
            "evidence_collection": "failed",
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "error": f"{type(exc).__name__}: {exc}",
        }
