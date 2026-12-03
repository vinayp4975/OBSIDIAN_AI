import uuid
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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
from app.models.enums import (
    CheckType,
    ExecutionStatus,
    ExecutionStepStatus,
    HealthStatus,
    VerificationStatus,
)


class Execution(Base):
    __tablename__ = "executions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    recovery_plan_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recovery_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    plan_revision: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    plan_content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    policy_revision: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    agent_mode: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    trigger_source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual", server_default="manual")
    parent_execution_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("executions.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_rollback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    rollback_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    pre_action_state: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    authorization_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    verification_handoff: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    runbook_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runbooks.id", ondelete="SET NULL"),
        nullable=True,
    )
    approval_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approvals.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ExecutionStatus.PENDING.value,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    steps: Mapped[list["ExecutionStep"]] = relationship(
        "ExecutionStep",
        back_populates="execution",
        cascade="all, delete-orphan",
        order_by="ExecutionStep.step_order.asc()",
    )

    __table_args__ = (
        Index("ix_executions_incident_id", "incident_id"),
        Index("ix_executions_organization_id", "organization_id"),
        Index("ix_executions_status", "status"),
        Index(
            "uq_executions_active_incident",
            "incident_id",
            unique=True,
            postgresql_where="is_active = true AND is_rollback = false",
        ),
    )


class ExecutionStep(Base):
    __tablename__ = "execution_steps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    execution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    runbook_step_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runbook_steps.id", ondelete="SET NULL"),
        nullable=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    action_key: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    external_operation_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    dispatched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    uncertain_outcome: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ExecutionStepStatus.PENDING.value,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    result_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    execution: Mapped["Execution"] = relationship("Execution", back_populates="steps")

    __table_args__ = (
        CheckConstraint("step_order >= 1", name="ck_execution_steps_order_positive"),
        CheckConstraint("attempt_number >= 1", name="ck_execution_steps_attempt_positive"),
        Index("ix_execution_steps_execution_id", "execution_id"),
    )


class HealthCheck(Base):
    __tablename__ = "health_checks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="SET NULL"),
        nullable=True,
    )
    check_type: Mapped[str] = mapped_column(String(40), nullable=False, default=CheckType.HTTP.value)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=HealthStatus.UNKNOWN.value,
    )
    response_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    result_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "response_time_ms IS NULL OR response_time_ms >= 0",
            name="ck_health_checks_response_time_non_negative",
        ),
        Index("ix_health_checks_service_id_checked_at", "service_id", "checked_at"),
        Index("ix_health_checks_incident_id", "incident_id"),
    )


class VerificationResult(Base):
    __tablename__ = "verification_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="SET NULL"),
        nullable=True,
    )
    service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    execution_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=VerificationStatus.PENDING.value,
    )
    verification_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    recovery_attribution: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="obsidian_executed_recovery",
        server_default="obsidian_executed_recovery",
    )
    stabilization_required_count: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    stabilization_observed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    stabilization_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_observation_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    seen_observation_ids: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    verification_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("verification_score >= 0 AND verification_score <= 100", name="ck_verification_score_range"),
        Index("ix_verification_results_incident_id", "incident_id"),
        Index("ix_verification_results_execution_id", "execution_id"),
        Index("ix_verification_results_organization_id", "organization_id"),
        Index("ix_verification_results_status", "verification_status"),
        Index(
            "uq_verification_results_active_incident",
            "incident_id",
            unique=True,
            postgresql_where="is_active = true",
        ),
    )
