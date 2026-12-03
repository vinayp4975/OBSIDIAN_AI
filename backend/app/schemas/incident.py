import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.enums import EvidenceType, IncidentSeverity, IncidentSource, IncidentStatus


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, max_length=4000)
    source: IncidentSource = IncidentSource.MANUAL
    category: Optional[str] = Field(default=None, min_length=1, max_length=100)
    severity: IncidentSeverity = IncidentSeverity.MEDIUM
    priority_score: Optional[int] = Field(default=None, ge=0, le=100)
    primary_service_id: Optional[uuid.UUID] = None
    correlation_group_id: Optional[uuid.UUID] = None


class IncidentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, max_length=4000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=100)
    severity: Optional[IncidentSeverity] = None
    priority_score: Optional[int] = Field(default=None, ge=0, le=100)
    primary_service_id: Optional[uuid.UUID] = None
    status: Optional[IncidentStatus] = None


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    environment_id: Optional[uuid.UUID]
    incident_number: str
    title: str
    description: Optional[str]
    source: IncidentSource
    category: Optional[str]
    severity: IncidentSeverity
    priority_score: Optional[int]
    status: IncidentStatus
    primary_service_id: Optional[uuid.UUID]
    correlation_group_id: Optional[uuid.UUID]
    detection_source: Optional[str] = None
    detection_rule: Optional[str] = None
    deduplication_key: Optional[str] = None
    occurrence_count: int = 1
    first_observed_at: Optional[datetime] = None
    last_observed_at: Optional[datetime] = None
    severity_explanation: Optional[str] = None
    priority_breakdown: dict[str, Any] = Field(default_factory=dict)
    is_seed: bool
    detected_at: datetime
    resolved_at: Optional[datetime]
    escalated_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class IncidentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    event_type: str
    title: str
    description: Optional[str]
    actor_type: str
    actor_id: Optional[str]
    event_data: dict[str, Any]
    created_at: datetime


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_id: Optional[uuid.UUID] = None
    evidence_type: EvidenceType
    source: str = Field(..., min_length=1, max_length=150)
    content: str = Field(..., min_length=1, max_length=32768)
    structured_data: dict[str, Any] = Field(default_factory=dict)
    observed_at: datetime


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    service_id: Optional[uuid.UUID]
    evidence_type: EvidenceType
    source: str
    content: str
    structured_data: dict[str, Any]
    observed_at: datetime
    collected_at: datetime
