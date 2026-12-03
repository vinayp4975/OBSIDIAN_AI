import uuid
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class MonitoringConfigUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collector_type: Literal["http", "database", "worker"] = "http"
    target_url: Optional[str] = Field(default=None, max_length=500)
    health_endpoint: Optional[str] = Field(default=None, max_length=255)
    check_interval_seconds: int = Field(default=10, ge=5, le=300)
    timeout_seconds: int = Field(default=3, ge=1, le=30)
    failure_threshold: int = Field(default=3, ge=1, le=20)
    recovery_threshold: int = Field(default=2, ge=1, le=20)
    latency_threshold_ms: int = Field(default=1500, ge=50, le=30000)
    cpu_threshold_pct: float = Field(default=85.0, ge=10.0, le=100.0)
    memory_threshold_pct: float = Field(default=85.0, ge=10.0, le=100.0)
    heartbeat_ttl_seconds: int = Field(default=60, ge=10, le=3600)
    grace_period_seconds: int = Field(default=30, ge=0, le=3600)
    cooldown_seconds: int = Field(default=60, ge=0, le=3600)
    maintenance_mode: bool = False
    is_enabled: bool = True
    is_approved: Optional[bool] = None


class MonitoringConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    collector_type: str
    target_url: Optional[str]
    health_endpoint: Optional[str]
    check_interval_seconds: int
    timeout_seconds: int
    failure_threshold: int
    recovery_threshold: int
    latency_threshold_ms: int
    cpu_threshold_pct: float
    memory_threshold_pct: float
    heartbeat_ttl_seconds: int
    grace_period_seconds: int
    cooldown_seconds: int
    maintenance_mode: bool
    is_enabled: bool
    is_approved: bool
    last_run_at: Optional[datetime]
    last_error: Optional[str]
    created_at: datetime
    updated_at: datetime


class HealthCheckResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    incident_id: Optional[uuid.UUID]
    check_type: str
    status: str
    response_time_ms: Optional[int]
    result_data: dict[str, Any]
    checked_at: datetime


class MetricSampleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_id: uuid.UUID
    metric_name: Literal[
        "cpu_utilization",
        "memory_utilization",
        "response_latency",
        "service_availability",
        "http_status",
        "error_rate",
        "worker_heartbeat",
        "worker_heartbeat_age",
        "db_connection_latency",
    ]
    value: float = Field(..., ge=0.0, le=1_000_000.0)
    unit: str = Field(..., min_length=1, max_length=24)
    source: str = Field(default="telemetry_ingest", min_length=1, max_length=80)
    is_seed: bool = False
    recorded_at: Optional[datetime] = None


class MetricSampleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    metric_name: str
    value: float
    unit: str
    source: str
    is_seed: bool
    recorded_at: datetime


class ServiceLogCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_id: uuid.UUID
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    component: str = Field(..., min_length=1, max_length=120)
    message: str = Field(..., min_length=1, max_length=4000)
    error_code: Optional[str] = Field(default=None, max_length=80)
    correlation_id: Optional[str] = Field(default=None, max_length=120)
    request_id: Optional[str] = Field(default=None, max_length=120)
    source: str = Field(default="telemetry_ingest", min_length=1, max_length=80)
    is_seed: bool = False
    logged_at: Optional[datetime] = None


class ServiceLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    level: str
    component: str
    message: str
    error_code: Optional[str]
    correlation_id: Optional[str]
    request_id: Optional[str]
    source: str
    is_seed: bool
    logged_at: datetime


class IncidentCorrelationResponse(BaseModel):
    id: uuid.UUID
    correlation_group_id: uuid.UUID
    incident_id: uuid.UUID
    related_incident_id: uuid.UUID
    related_incident_number: Optional[str] = None
    related_incident_title: Optional[str] = None
    related_incident_severity: Optional[str] = None
    related_incident_status: Optional[str] = None
    relationship_type: str
    reason: str
    created_at: datetime
