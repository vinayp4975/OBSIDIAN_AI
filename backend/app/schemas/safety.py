import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class GlobalPolicyUpdateRequest(BaseModel):
    allowed_action_categories: Optional[list[str]] = None
    allowed_modes: Optional[list[str]] = None
    max_automation_risk: Optional[str] = None
    require_approval_for_medium_and_above: Optional[bool] = None
    min_evidence_count: Optional[int] = Field(default=None, ge=1, le=20)
    max_evidence_age_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    allow_production_autonomous: Optional[bool] = None
    require_rollback_for_autonomous: Optional[bool] = None
    approval_expiry_minutes: Optional[int] = Field(default=None, ge=1, le=120)
    max_authorizations_per_incident: Optional[int] = Field(default=None, ge=1, le=20)
    max_concurrent_recoveries_per_env: Optional[int] = Field(default=None, ge=1, le=10)
    cooldown_seconds: Optional[int] = Field(default=None, ge=0, le=3600)


class OrganizationPolicyUpdateRequest(BaseModel):
    organization_id: Optional[uuid.UUID] = None
    allowed_action_categories: Optional[list[str]] = None
    max_automation_risk: Optional[str] = None
    require_approval_for_medium_and_above: Optional[bool] = None
    min_evidence_count: Optional[int] = Field(default=None, ge=1, le=20)
    max_evidence_age_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    allow_production_autonomous: Optional[bool] = None
    require_rollback_for_autonomous: Optional[bool] = None
    approval_expiry_minutes: Optional[int] = Field(default=None, ge=1, le=120)
    max_authorizations_per_incident: Optional[int] = Field(default=None, ge=1, le=20)
    max_concurrent_recoveries_per_env: Optional[int] = Field(default=None, ge=1, le=10)


class AgentModeChangeRequest(BaseModel):
    environment_id: uuid.UUID
    agent_mode: str


class AutomationPauseRequest(BaseModel):
    scope: str = Field(default="organization")
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    reason: Optional[str] = Field(default=None, max_length=500)


class HumanTakeoverRequest(BaseModel):
    environment_id: uuid.UUID
    reason: Optional[str] = Field(default=None, max_length=500)


class ApprovalDecisionRequest(BaseModel):
    decision: str
    reason: Optional[str] = Field(default=None, max_length=1000)


class SafetyDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    incident_id: uuid.UUID
    recovery_plan_id: uuid.UUID
    plan_revision: int
    plan_content_hash: Optional[str] = None
    policy_revision: int
    agent_mode: str
    decision: str
    readiness_score: int
    readiness_label: str
    risk_level: str
    approval_required: bool
    is_active: bool
    valid_until: Optional[datetime] = None
    decision_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    service_id: Optional[uuid.UUID] = None
    incident_id: uuid.UUID
    recovery_plan_id: uuid.UUID
    plan_revision: int
    plan_content_hash: Optional[str] = None
    policy_revision: Optional[int] = None
    requested_action: Optional[str] = None
    risk_level: Optional[str] = None
    readiness_score: Optional[int] = None
    status: str
    requested_by: str
    decided_by: Optional[str] = None
    decision_reason: Optional[str] = None
    requested_at: datetime
    decided_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    approval_snapshot: dict[str, Any] = Field(default_factory=dict)
