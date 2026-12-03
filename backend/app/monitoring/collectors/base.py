import ipaddress
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse
from app.models.enums import HealthStatus
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service


@dataclass
class CollectorObservation:
    service_id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    collector_type: str
    health_result: HealthStatus
    source: str
    observation_id: uuid.UUID = field(default_factory=uuid.uuid4)
    observed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    response_latency_ms: Optional[int] = None
    http_status: Optional[int] = None
    error_category: Optional[str] = None
    details: dict[str, Any] = field(default_factory=dict)
    is_fresh: bool = True
    collector_error: bool = False
    metrics: list[tuple[str, float, str]] = field(default_factory=list)


def validate_target_host(host: Optional[str], allowed_hosts: set[str]) -> tuple[bool, Optional[str]]:
    if not host:
        return False, "Target host is missing"
    normalized = host.strip("[]").lower()
    if normalized in allowed_hosts:
        return True, None
    try:
        ip_obj = ipaddress.ip_address(normalized)
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            return False, f"Target IP '{normalized}' is blocked by collector security policy"
    except ValueError:
        pass
    return False, f"Target host '{normalized}' is not in the administrator monitoring allowlist"


def validate_http_target_url(target_url: Optional[str], allowed_hosts: set[str]) -> tuple[bool, Optional[str]]:
    if not target_url:
        return False, "Target URL is not configured"
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"}:
        return False, "Only http and https schemes are permitted"
    if parsed.username or parsed.password:
        return False, "Embedded credentials in target URL are prohibited"
    return validate_target_host(parsed.hostname, allowed_hosts)


class BaseCollector(ABC):
    collector_type: str

    @abstractmethod
    async def collect(
        self,
        service: Service,
        config: MonitoringConfiguration,
        allowed_hosts: set[str],
    ) -> CollectorObservation:
        raise NotImplementedError
