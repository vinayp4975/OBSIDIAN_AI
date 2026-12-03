import uuid
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class QuickConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: Optional[uuid.UUID] = None
    application_name: str = Field(..., min_length=2, max_length=150)
    website_url: str = Field(..., min_length=7, max_length=500)
    environment_name: str = Field(default="production", min_length=2, max_length=100)
    environment_type: Literal["development", "testing", "demonstration", "production"] = "production"


class AdvancedConnectTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: Optional[uuid.UUID] = None
    application_name: str = Field(..., min_length=2, max_length=150)
    website_url: Optional[str] = Field(default=None, max_length=500)
    integration_api_url: str = Field(..., min_length=7, max_length=500)
    connection_credential: str = Field(..., min_length=4, max_length=256)
    recovery_credential: Optional[str] = Field(default=None, min_length=4, max_length=256)
    simulator_credential: Optional[str] = Field(default=None, min_length=4, max_length=256)
    environment_name: str = Field(default="production", min_length=2, max_length=100)
    environment_type: Literal["development", "testing", "demonstration", "production"] = "production"


class ConnectionActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["pause", "resume", "disconnect"]


class ConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    environment_id: Optional[uuid.UUID]
    name: str
    connection_mode: str
    website_url: Optional[str]
    integration_api_url: Optional[str]
    inbound_key_prefix: Optional[str]
    status: str
    capabilities: dict[str, Any]
    discovered_inventory: dict[str, Any]
    last_verified_at: Optional[datetime]
    last_observation_at: Optional[datetime]
    last_error: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WebhookIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., min_length=3, max_length=160)
    service_key: str = Field(..., min_length=2, max_length=120)
    event_type: Literal[
        "service_unavailable",
        "service_degraded",
        "application_error",
        "database_connectivity_error",
        "resource_threshold_exceeded",
        "worker_heartbeat",
        "service_recovery",
    ]
    observed_at: Optional[datetime] = None
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    message: str = Field(..., min_length=3, max_length=2000)
    details: dict[str, Any] = Field(default_factory=dict)
    metrics: list[dict[str, Any]] = Field(default_factory=list, max_length=10)


class HeartbeatIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_key: str = Field(..., min_length=2, max_length=120)
    observed_at: Optional[datetime] = None
    status: Literal["healthy", "degraded"] = "healthy"
    details: dict[str, Any] = Field(default_factory=dict)


class IntegrationLogIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_key: str = Field(..., min_length=2, max_length=120)
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    component: str = Field(..., min_length=1, max_length=120)
    message: str = Field(..., min_length=1, max_length=4000)
    error_code: Optional[str] = Field(default=None, max_length=80)
    request_id: Optional[str] = Field(default=None, max_length=120)
    logged_at: Optional[datetime] = None


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    incident_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    category: str
    severity: str
    title: str
    message: str
    is_read: bool
    read_at: Optional[datetime]
    delivery_status: str
    created_at: datetime


class NotificationPreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: Optional[uuid.UUID] = None
    in_app_enabled: bool = True
    email_enabled: bool = False
    email_address: Optional[str] = Field(default=None, max_length=255)
    min_severity: Literal["low", "medium", "high", "critical"] = "low"
    investigation_notifications: bool = True
    integration_notifications: bool = True
    recovery_notifications: bool = True


class NotificationPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    in_app_enabled: bool
    email_enabled: bool
    email_address: Optional[str]
    min_severity: str
    investigation_notifications: bool
    integration_notifications: bool
    recovery_notifications: bool
