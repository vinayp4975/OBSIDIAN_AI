"""Stage 10 models: business function mappings, optional cost models, reliability objectives, and report audit metadata."""

import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class BusinessServiceMapping(Base):
    __tablename__ = "business_service_mappings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("target_environments.id", ondelete="SET NULL"), nullable=True
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    business_function_name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_criticality: Mapped[str] = mapped_column(String(30), nullable=False, default="high")
    impact_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    operating_hours: Mapped[str] = mapped_column(String(80), nullable=False, default="24x7")
    is_demo_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("service_id", name="uq_business_mapping_service"),
        Index("ix_business_mapping_org", "organization_id"),
    )


class BusinessCostModel(Base):
    __tablename__ = "business_cost_models"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("target_environments.id", ondelete="CASCADE"), nullable=True
    )
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    cost_per_minute: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cost_per_transaction: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assumptions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_demo_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "environment_id", name="uq_cost_model_org_env"),
        Index("ix_cost_model_org", "organization_id"),
    )


class ReliabilityObjective(Base):
    __tablename__ = "reliability_objectives"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("target_environments.id", ondelete="CASCADE"), nullable=True
    )
    target_availability_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_mttd_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    target_mttr_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "environment_id", name="uq_reliability_obj_org_env"),
        Index("ix_reliability_obj_org", "organization_id"),
    )


class ReportAuditRecord(Base):
    __tablename__ = "report_audit_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("target_environments.id", ondelete="SET NULL"), nullable=True
    )
    incident_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    report_type: Mapped[str] = mapped_column(String(60), nullable=False)
    export_format: Mapped[str] = mapped_column(String(20), nullable=False)
    summary_source: Mapped[str] = mapped_column(String(30), nullable=False, default="rule_based")
    generated_by: Mapped[str] = mapped_column(String(150), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (Index("ix_report_audit_org_time", "organization_id", "created_at"),)
