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
from app.models.enums import Criticality, DependencyType, HealthStatus, ServiceType


class Service(Base):
    __tablename__ = "services"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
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
    service_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    service_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default=ServiceType.APPLICATION.value,
    )
    environment: Mapped[str] = mapped_column(String(80), nullable=False, default="development")
    criticality: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=Criticality.MEDIUM.value,
    )
    health_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=HealthStatus.UNKNOWN.value,
    )
    monitoring_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unconfigured",
        server_default="unconfigured",
    )
    consecutive_failures: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    consecutive_successes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_health_transition_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_seed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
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

    dependencies: Mapped[list["ServiceDependency"]] = relationship(
        "ServiceDependency",
        foreign_keys="ServiceDependency.service_id",
        back_populates="service",
        cascade="all, delete-orphan",
    )
    dependents: Mapped[list["ServiceDependency"]] = relationship(
        "ServiceDependency",
        foreign_keys="ServiceDependency.depends_on_service_id",
        back_populates="depends_on_service",
        cascade="all, delete-orphan",
    )
    incidents: Mapped[list["Incident"]] = relationship(
        "Incident",
        back_populates="primary_service",
    )

    __table_args__ = (
        Index("ix_services_organization_id", "organization_id"),
        Index("ix_services_environment_id", "environment_id"),
        Index("ix_services_health_status", "health_status"),
        Index("ix_services_service_type", "service_type"),
        Index("ix_services_is_active", "is_active"),
    )


class ServiceDependency(Base):
    __tablename__ = "service_dependencies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )
    depends_on_service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )
    dependency_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=DependencyType.HARD.value,
    )
    criticality: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=Criticality.MEDIUM.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    service: Mapped["Service"] = relationship(
        "Service",
        foreign_keys=[service_id],
        back_populates="dependencies",
    )
    depends_on_service: Mapped["Service"] = relationship(
        "Service",
        foreign_keys=[depends_on_service_id],
        back_populates="dependents",
    )

    __table_args__ = (
        UniqueConstraint("service_id", "depends_on_service_id", name="uq_service_dependency_pair"),
        CheckConstraint("service_id <> depends_on_service_id", name="ck_service_dependency_no_self"),
        Index("ix_service_dependencies_service_id", "service_id"),
        Index("ix_service_dependencies_depends_on_id", "depends_on_service_id"),
    )
