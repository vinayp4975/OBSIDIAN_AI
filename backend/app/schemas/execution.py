import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class ExecutePlanRequest(BaseModel):
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class ExecutionStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    execution_id: uuid.UUID
    runbook_step_id: Optional[uuid.UUID] = None
    step_order: int
    title: Optional[str] = None
    action_key: str
    idempotency_key: Optional[str] = None
    external_operation_id: Optional[str] = None
    status: str
    attempt_number: int
    duration_ms: Optional[int] = None
    dispatched: bool
    uncertain_outcome: bool
    result_data: dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class ExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    service_id: Optional[uuid.UUID] = None
    incident_id: uuid.UUID
    recovery_plan_id: Optional[uuid.UUID] = None
    runbook_id: Optional[uuid.UUID] = None
    approval_id: Optional[uuid.UUID] = None
    plan_revision: Optional[int] = None
    plan_content_hash: Optional[str] = None
    policy_revision: Optional[int] = None
    agent_mode: Optional[str] = None
    trigger_source: str
    parent_execution_id: Optional[uuid.UUID] = None
    is_rollback: bool
    rollback_eligible: bool
    is_active: bool
    status: str
    idempotency_key: str
    pre_action_state: dict[str, Any] = Field(default_factory=dict)
    authorization_snapshot: dict[str, Any] = Field(default_factory=dict)
    verification_handoff: dict[str, Any] = Field(default_factory=dict)
    error_summary: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    steps: list[ExecutionStepResponse] = Field(default_factory=list)
