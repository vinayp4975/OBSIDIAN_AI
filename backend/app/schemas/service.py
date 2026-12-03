import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.enums import Criticality, DependencyType, HealthStatus, ServiceType


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    service_key: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")
    name: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    service_type: ServiceType = ServiceType.APPLICATION
    environment: str = Field(default="development", min_length=1, max_length=80)
    criticality: Criticality = Criticality.MEDIUM
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    service_type: Optional[ServiceType] = None
    environment: Optional[str] = Field(default=None, min_length=1, max_length=80)
    criticality: Optional[Criticality] = None
    metadata: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    service_key: str
    name: str
    description: Optional[str]
    service_type: ServiceType
    environment: str
    criticality: Criticality
    health_status: HealthStatus
    monitoring_status: str = "unconfigured"
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    last_checked_at: Optional[datetime]
    last_health_transition_at: Optional[datetime] = None
    metadata: dict[str, Any] = Field(validation_alias="metadata_json")
    is_active: bool
    is_seed: bool
    created_at: datetime
    updated_at: datetime


class ServiceDependencyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    depends_on_service_id: uuid.UUID
    dependency_type: DependencyType = DependencyType.HARD
    criticality: Criticality = Criticality.MEDIUM


class ServiceDependencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    depends_on_service_id: uuid.UUID
    dependency_type: DependencyType
    criticality: Criticality
    created_at: datetime


class TopologyResponse(BaseModel):
    services: list[ServiceResponse]
    dependencies: list[ServiceDependencyResponse]
