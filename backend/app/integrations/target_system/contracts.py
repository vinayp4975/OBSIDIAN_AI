"""Target-system integration contract for the future independent Demo IT Environment.

Target system failures must remain isolated and must not affect OBSIDIAN AI availability.
"""

from typing import Any, Literal, Optional, Protocol
from pydantic import BaseModel


class TargetServiceDescriptor(BaseModel):
    id: str
    name: str
    type: str
    endpoint: str


class TargetHealthSnapshot(BaseModel):
    service_id: str
    status: Literal["healthy", "degraded", "unhealthy", "unknown"]
    checked_at: str
    details: Optional[dict[str, Any]] = None


class TargetSystemAdapter(Protocol):
    async def register_environment(self, base_url: str) -> None: ...

    async def discover_services(self) -> list[TargetServiceDescriptor]: ...

    async def fetch_service_health(self, service_id: str) -> TargetHealthSnapshot: ...
