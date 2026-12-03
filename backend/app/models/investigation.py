import uuid
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import InvestigationStatus


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    investigation_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=InvestigationStatus.PENDING.value,
    )
    context_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    probable_root_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence_indicator: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_support_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evidence_support_label: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    confidence_explanation: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    primary_hypothesis: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    alternative_hypotheses: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    observed_symptoms: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    evidence_references: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    supporting_evidence: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    missing_evidence: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    contradictory_evidence: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    recommended_diagnostic_checks: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    recovery_recommendations: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    uncertainties: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    similar_incidents: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    blast_radius_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    timeline_events: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    usage_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    recommended_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    escalation_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    ai_provider: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    ai_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    error_category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    incident = relationship("Incident", back_populates="investigations")

    __table_args__ = (
        CheckConstraint(
            "confidence_indicator IS NULL OR (confidence_indicator >= 0.0 AND confidence_indicator <= 1.0)",
            name="ck_investigations_confidence_range",
        ),
        CheckConstraint(
            "evidence_support_score IS NULL OR (evidence_support_score >= 0 AND evidence_support_score <= 100)",
            name="ck_investigations_support_score_range",
        ),
        Index("ix_investigations_incident_id", "incident_id"),
        Index("ix_investigations_organization_id", "organization_id"),
        Index("ix_investigations_status", "investigation_status"),
        Index("ix_investigations_incident_latest", "incident_id", "is_latest"),
    )
