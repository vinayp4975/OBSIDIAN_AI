from typing import Literal, Optional
from pydantic import BaseModel


class BackendStatusInfo(BaseModel):
    status: Literal["healthy"]
    service: str
    uptimeSeconds: int


class DatabaseStatusInfo(BaseModel):
    status: Literal["healthy", "unhealthy", "unconfigured"]
    provider: Literal["postgresql"]
    latencyMs: Optional[int] = None
    message: str


class AiProviderStatusInfo(BaseModel):
    status: Literal["configured", "disabled", "unconfigured"]
    provider: Optional[str] = None
    model: Optional[str] = None
    reachable: Optional[bool] = None
    modelAvailable: Optional[bool] = None
    endpoint: Optional[str] = None
    message: Optional[str] = None


class TargetEnvironmentStatusInfo(BaseModel):
    status: Literal["connected", "unreachable", "not_connected", "unconfigured"]
    configured: bool
    reachable: Optional[bool] = None
    evidenceCollection: Optional[Literal["ok", "failed", "unconfigured"]] = None
    endpoint: Optional[str] = None
    message: Optional[str] = None


class SystemStatusPayload(BaseModel):
    application: str
    version: str
    environment: str
    backend: BackendStatusInfo
    database: DatabaseStatusInfo
    aiProvider: AiProviderStatusInfo
    targetEnvironment: TargetEnvironmentStatusInfo
    devAccessEnabled: bool = False
    timestamp: str
