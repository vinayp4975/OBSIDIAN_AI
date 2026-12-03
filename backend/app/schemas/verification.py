import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class StartVerificationRequest(BaseModel):
    attribution: str = Field(default="human_reported_intervention")


class VerificationResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    service_id: Optional[uuid.UUID] = None
    incident_id: uuid.UUID
    execution_id: Optional[uuid.UUID] = None
    verification_status: str
    verification_score: int
    recovery_attribution: str
    stabilization_required_count: int
    stabilization_observed_count: int
    stabilization_started_at: Optional[datetime] = None
    last_observation_at: Optional[datetime] = None
    verification_deadline: Optional[datetime] = None
    is_active: bool
    summary: Optional[str] = None
    result_data: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    completed_at: Optional[datetime] = None
