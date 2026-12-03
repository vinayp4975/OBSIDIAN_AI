from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class PrimaryHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    cause_type: Literal["probable_root_cause", "contributing_factor", "unknown"] = "probable_root_cause"
    explanation: str = Field(..., min_length=10, max_length=2000)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=20)
    contradictory_evidence: list[str] = Field(default_factory=list, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class AlternativeHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    explanation: str = Field(..., min_length=5, max_length=1200)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=15)
    contradictory_evidence: list[str] = Field(default_factory=list, max_length=10)
    missing_evidence: list[str] = Field(default_factory=list, max_length=10)
    diagnostic_checks: list[str] = Field(default_factory=list, max_length=5)


class DiagnosticCheckRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    target_service: str = Field(..., min_length=1, max_length=120)
    rationale: str = Field(..., min_length=5, max_length=600)


class RecoveryRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objective: str = Field(..., min_length=3, max_length=240)
    affected_service: str = Field(..., min_length=1, max_length=120)
    justification: str = Field(..., min_length=5, max_length=1000)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=15)
    preconditions: list[str] = Field(default_factory=list, max_length=8)
    operational_risk: Literal["low", "medium", "high", "critical"] = "medium"
    additional_checks_required: list[str] = Field(default_factory=list, max_length=6)
    human_review_required: bool = True


class LlmInvestigationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=10, max_length=1500)
    primary_hypothesis: PrimaryHypothesis
    alternative_hypotheses: list[AlternativeHypothesis] = Field(default_factory=list, max_length=4)
    observed_symptoms: list[str] = Field(default_factory=list, max_length=12)
    missing_evidence: list[str] = Field(default_factory=list, max_length=10)
    recommended_diagnostic_checks: list[DiagnosticCheckRecommendation] = Field(default_factory=list, max_length=6)
    recovery_recommendations: list[RecoveryRecommendation] = Field(default_factory=list, max_length=5)
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
