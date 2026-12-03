import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class TriggerInvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force: bool = False


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    organization_id: Optional[uuid.UUID]
    revision: int
    is_latest: bool
    investigation_status: str
    context_hash: Optional[str]
    prompt_version: Optional[str]
    summary: Optional[str]
    probable_root_cause: Optional[str]
    confidence_indicator: Optional[float]
    evidence_support_score: Optional[int]
    evidence_support_label: Optional[str]
    confidence_explanation: dict[str, Any]
    primary_hypothesis: dict[str, Any]
    alternative_hypotheses: list[Any]
    observed_symptoms: list[Any]
    evidence_references: list[Any]
    supporting_evidence: list[Any]
    missing_evidence: list[Any]
    contradictory_evidence: list[Any]
    recommended_diagnostic_checks: list[Any]
    recovery_recommendations: list[Any]
    uncertainties: list[Any]
    similar_incidents: list[Any]
    blast_radius_snapshot: dict[str, Any]
    timeline_events: list[Any]
    usage_metadata: dict[str, Any]
    recommended_category: Optional[str]
    escalation_required: bool
    ai_provider: Optional[str]
    ai_model: Optional[str]
    error_category: Optional[str]
    error_message: Optional[str]
    started_at: Optional[datetime]
    created_at: datetime
    completed_at: Optional[datetime]
