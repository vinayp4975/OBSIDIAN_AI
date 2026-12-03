import uuid
from datetime import datetime
from typing import Optional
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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class MonitoringConfiguration(Base):
    __tablename__ = "monitoring_configurations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    collector_type: Mapped[str] = mapped_column(String(30), nullable=False, default="http")
    target_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    health_endpoint: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    check_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    failure_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    recovery_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    latency_threshold_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=1500, server_default="1500")
    cpu_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=85.0, server_default="85.0")
    memory_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=85.0, server_default="85.0")
    heartbeat_ttl_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    grace_period_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    maintenance_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("check_interval_seconds >= 5", name="ck_monitoring_cfg_interval_min"),
        CheckConstraint("timeout_seconds >= 1 AND timeout_seconds <= 30", name="ck_monitoring_cfg_timeout_range"),
        CheckConstraint("failure_threshold >= 1", name="ck_monitoring_cfg_failure_threshold_min"),
        CheckConstraint("recovery_threshold >= 1", name="ck_monitoring_cfg_recovery_threshold_min"),
        Index("ix_monitoring_configurations_org_id", "organization_id"),
        Index("ix_monitoring_configurations_enabled_approved", "is_enabled", "is_approved"),
    )


class MetricSample(Base):
    __tablename__ = "metric_samples"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("value >= 0", name="ck_metric_samples_value_non_negative"),
        Index("ix_metric_samples_service_metric_time", "service_id", "metric_name", "recorded_at"),
        Index("ix_metric_samples_org_time", "organization_id", "recorded_at"),
    )


class ServiceLog(Base):
    __tablename__ = "service_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    component: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_service_logs_service_time", "service_id", "logged_at"),
        Index("ix_service_logs_org_level_time", "organization_id", "level", "logged_at"),
    )


class IncidentCorrelation(Base):
    __tablename__ = "incident_correlations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    correlation_group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    related_incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    relationship_type: Mapped[str] = mapped_column(String(60), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("incident_id", "related_incident_id", name="uq_incident_correlation_pair"),
        CheckConstraint("incident_id <> related_incident_id", name="ck_incident_correlation_no_self"),
        Index("ix_incident_correlations_group_id", "correlation_group_id"),
        Index("ix_incident_correlations_incident_id", "incident_id"),
    )
