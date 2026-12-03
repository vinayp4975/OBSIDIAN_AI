"""business_impact_analytics_reporting

Revision ID: 0012_business_impact_analytics_reporting
Revises: 0011_demo_environment_integration
Create Date: 2026-12-03 18:35:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0012_business_impact_analytics_reporting"
down_revision: Union[str, None] = "0011_demo_environment_integration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "business_service_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "environment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("target_environments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("business_function_name", sa.String(length=200), nullable=False),
        sa.Column("business_criticality", sa.String(length=30), nullable=False, server_default="high"),
        sa.Column("impact_description", sa.Text(), nullable=True),
        sa.Column("operating_hours", sa.String(length=80), nullable=False, server_default="24x7"),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("service_id", name="uq_business_mapping_service"),
    )
    op.create_index("ix_business_mapping_org", "business_service_mappings", ["organization_id"])

    op.create_table(
        "business_cost_models",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "environment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("target_environments.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="USD"),
        sa.Column("cost_per_minute", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost_per_transaction", sa.Float(), nullable=True),
        sa.Column("assumptions", sa.Text(), nullable=True),
        sa.Column("is_demo_estimate", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "environment_id", name="uq_cost_model_org_env"),
    )
    op.create_index("ix_cost_model_org", "business_cost_models", ["organization_id"])

    op.create_table(
        "reliability_objectives",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "environment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("target_environments.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("target_availability_pct", sa.Float(), nullable=True),
        sa.Column("target_mttd_seconds", sa.Integer(), nullable=True),
        sa.Column("target_mttr_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "environment_id", name="uq_reliability_obj_org_env"),
    )
    op.create_index("ix_reliability_obj_org", "reliability_objectives", ["organization_id"])

    op.create_table(
        "report_audit_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "environment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("target_environments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("report_type", sa.String(length=60), nullable=False),
        sa.Column("export_format", sa.String(length=20), nullable=False),
        sa.Column("summary_source", sa.String(length=30), nullable=False, server_default="rule_based"),
        sa.Column("generated_by", sa.String(length=150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_report_audit_org_time", "report_audit_records", ["organization_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_report_audit_org_time", table_name="report_audit_records")
    op.drop_table("report_audit_records")
    op.drop_index("ix_reliability_obj_org", table_name="reliability_objectives")
    op.drop_table("reliability_objectives")
    op.drop_index("ix_cost_model_org", table_name="business_cost_models")
    op.drop_table("business_cost_models")
    op.drop_index("ix_business_mapping_org", table_name="business_service_mappings")
    op.drop_table("business_service_mappings")
