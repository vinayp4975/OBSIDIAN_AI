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
    investigation_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=InvestigationStatus.PENDING.value,
    )
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    probable_root_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence_indicator: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    supporting_evidence: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    missing_evidence: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    contradictory_evidence: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    recommended_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    escalation_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    ai_provider: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    ai_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    incident = relationship("Incident", back_populates="investigations")

    __table_args__ = (
        CheckConstraint(
            "confidence_indicator IS NULL OR (confidence_indicator >= 0.0 AND confidence_indicator <= 1.0)",
            name="ck_investigations_confidence_range",
        ),
        Index("ix_investigations_incident_id", "incident_id"),
        Index("ix_investigations_status", "investigation_status"),
    )
