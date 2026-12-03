"""demo_environment_integration

Revision ID: 0011_demo_environment_integration
Revises: 0010_independent_recovery_verification
Create Date: 2026-12-03 16:56:40.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0011_demo_environment_integration"
down_revision: Union[str, None] = "0010_independent_recovery_verification"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("infrastructure_connections", sa.Column("recovery_credential_encrypted", sa.Text(), nullable=True))
    op.add_column("infrastructure_connections", sa.Column("simulator_credential_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("infrastructure_connections", "simulator_credential_encrypted")
    op.drop_column("infrastructure_connections", "recovery_credential_encrypted")
