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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import ApprovalStatus, PolicyType, RecoveryPlanStatus, RiskLevel


class Runbook(Base):
    __tablename__ = "runbooks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_key: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False, default=RiskLevel.MEDIUM.value)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    approval_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    supported_incident_categories: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    supported_service_types: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    required_capabilities: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    required_evidence_types: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    preconditions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    expected_outcome: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verification_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    rollback_available: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    rollback_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    estimated_duration_range: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    is_diagnostic_only: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    steps: Mapped[list["RunbookStep"]] = relationship(
        "RunbookStep",
        back_populates="runbook",
        cascade="all, delete-orphan",
        order_by="RunbookStep.step_order.asc()",
    )

    __table_args__ = (
        UniqueConstraint("runbook_key", "version", name="uq_runbooks_key_version"),
        CheckConstraint("version >= 1", name="ck_runbooks_version_positive"),
        Index("ix_runbooks_category", "category"),
        Index("ix_runbooks_is_enabled", "is_enabled"),
    )


class RunbookStep(Base):
    __tablename__ = "runbook_steps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    runbook_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action_key: Mapped[str] = mapped_column(String(120), nullable=False)
    action_parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approval_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    runbook: Mapped["Runbook"] = relationship("Runbook", back_populates="steps")

    __table_args__ = (
        UniqueConstraint("runbook_id", "step_order", name="uq_runbook_steps_order"),
        CheckConstraint("step_order >= 1", name="ck_runbook_steps_order_positive"),
        CheckConstraint("timeout_seconds >= 1", name="ck_runbook_steps_timeout_positive"),
        CheckConstraint("max_retries >= 0 AND max_retries <= 10", name="ck_runbook_steps_retries_bounded"),
        Index("ix_runbook_steps_runbook_id", "runbook_id"),
    )


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"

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
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
    )
    investigation_revision: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    runbook_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("runbooks.id", ondelete="SET NULL"),
        nullable=True,
    )
    runbook_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    plan_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    context_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    rollback_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    duration_source: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=RecoveryPlanStatus.DRAFT.value,
    )
    strategy_summary: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False, default=RiskLevel.MEDIUM.value)
    readiness_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estimated_impact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rollback_available: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    plan_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("plan_revision >= 1", name="ck_recovery_plans_revision_positive"),
        CheckConstraint(
            "readiness_score IS NULL OR (readiness_score >= 0 AND readiness_score <= 100)",
            name="ck_recovery_plans_readiness_range",
        ),
        UniqueConstraint("incident_id", "plan_revision", name="uq_recovery_plans_incident_revision"),
        Index("ix_recovery_plans_incident_id", "incident_id"),
        Index("ix_recovery_plans_organization_id", "organization_id"),
        Index("ix_recovery_plans_status", "status"),
        Index(
            "uq_recovery_plans_active_incident",
            "incident_id",
            unique=True,
            postgresql_where="is_active = true",
        ),
    )


class AgentPolicy(Base):
    __tablename__ = "agent_policies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    policy_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(30), nullable=False, default="global", server_default="global")
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
    )
    environment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("target_environments.id", ondelete="CASCADE"),
        nullable=True,
    )
    policy_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    pause_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paused_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    paused_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    policy_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=PolicyType.OBSERVE.value,
    )
    policy_configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_agent_policies_policy_type", "policy_type"),
        Index("ix_agent_policies_is_enabled", "is_enabled"),
    )


class Approval(Base):
    __tablename__ = "approvals"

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
    recovery_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recovery_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    policy_revision: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    requested_action: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    risk_level: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    readiness_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    approval_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ApprovalStatus.PENDING.value,
    )
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    decided_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("plan_revision >= 1", name="ck_approvals_plan_revision_positive"),
        Index("ix_approvals_incident_id", "incident_id"),
        Index("ix_approvals_status", "status"),
        Index(
            "uq_approvals_pending_plan_revision",
            "recovery_plan_id",
            "plan_revision",
            unique=True,
            postgresql_where="status = 'pending'",
        ),
    )


class SafetyDecision(Base):
    __tablename__ = "safety_decisions"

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
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.id", ondelete="CASCADE"),
        nullable=False,
    )
    recovery_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recovery_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    policy_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    agent_mode: Mapped[str] = mapped_column(String(30), nullable=False, default=PolicyType.OBSERVE.value)
    decision: Mapped[str] = mapped_column(String(50), nullable=False)
    readiness_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    readiness_label: Mapped[str] = mapped_column(String(60), nullable=False, default="Insufficient readiness")
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False, default=RiskLevel.MEDIUM.value)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint("readiness_score >= 0 AND readiness_score <= 100", name="ck_safety_decisions_readiness_range"),
        Index("ix_safety_decisions_incident_id", "incident_id"),
        Index("ix_safety_decisions_organization_id", "organization_id"),
        Index("ix_safety_decisions_decision", "decision"),
        Index(
            "uq_safety_decisions_active_plan",
            "recovery_plan_id",
            unique=True,
            postgresql_where="is_active = true",
        ),
    )
