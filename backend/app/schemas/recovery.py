import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class RunbookStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_order: int
    title: str
    description: Optional[str] = None
    action_key: str
    action_parameters: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int
    max_retries: int
    approval_required: bool


class RunbookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    runbook_key: str
    name: str
    description: Optional[str] = None
    category: str
    version: int
    risk_level: str
    is_enabled: bool
    approval_required: bool
    supported_incident_categories: list[str] = Field(default_factory=list)
    supported_service_types: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    required_evidence_types: list[str] = Field(default_factory=list)
    preconditions: list[dict[str, Any]] = Field(default_factory=list)
    expected_outcome: Optional[str] = None
    verification_requirements: list[dict[str, Any]] = Field(default_factory=list)
    rollback_available: bool
    rollback_metadata: dict[str, Any] = Field(default_factory=dict)
    estimated_duration_range: dict[str, Any] = Field(default_factory=dict)
    is_diagnostic_only: bool
    created_at: datetime
    updated_at: datetime
    steps: list[RunbookStepResponse] = Field(default_factory=list)


class RunbookStatusUpdate(BaseModel):
    is_enabled: bool


class EvaluateRecoveryPlanRequest(BaseModel):
    runbook_id: Optional[uuid.UUID] = None
    force: bool = False


class WhatIfSimulationRequest(BaseModel):
    runbook_id: Optional[uuid.UUID] = None


class RecoveryPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    service_id: Optional[uuid.UUID] = None
    incident_id: uuid.UUID
    investigation_id: Optional[uuid.UUID] = None
    investigation_revision: Optional[int] = None
    runbook_id: Optional[uuid.UUID] = None
    runbook_version: Optional[int] = None
    plan_revision: int
    status: str
    strategy_summary: str
    estimated_duration_seconds: Optional[int] = None
    risk_level: str
    readiness_score: Optional[int] = None
    estimated_impact: Optional[str] = None
    rollback_available: bool
    rollback_status: Optional[str] = None
    duration_source: Optional[str] = None
    content_hash: Optional[str] = None
    is_active: bool
    plan_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
