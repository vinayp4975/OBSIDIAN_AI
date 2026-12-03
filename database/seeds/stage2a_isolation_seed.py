"""Optional development fixture script for two isolated client organizations.

Requires OBSIDIAN_DEV_CLIENT_PASSWORD to be supplied via environment variable
so no default passwords are ever hardcoded in source control.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from app.core.security import hash_password, normalize_email  # noqa: E402
from app.database.session import get_session_factory  # noqa: E402
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User  # noqa: E402
from app.models.enums import EnvironmentConnectionStatus, EnvironmentType, UserRole  # noqa: E402


def run_isolation_seed() -> None:
    client_password = os.environ.get("OBSIDIAN_DEV_CLIENT_PASSWORD", "").strip()
    if len(client_password) < 8:
        raise RuntimeError(
            "Set OBSIDIAN_DEV_CLIENT_PASSWORD (>= 8 chars) before running stage2a_isolation_seed.py"
        )

    session_factory = get_session_factory()
    if session_factory is None:
        raise RuntimeError("DATABASE_URL is not configured in backend/.env")

    fixtures = [
        {
            "org_key": "seed-alpha-corp",
            "org_name": "[DEV SEED] Alpha Corp",
            "admin_email": "alpha-admin@seed.obsidian.local",
            "admin_name": "[DEV SEED] Alpha Client Admin",
            "env_key": "alpha-dev",
            "env_name": "[DEV SEED] Alpha Development Env",
        },
        {
            "org_key": "seed-beta-labs",
            "org_name": "[DEV SEED] Beta Labs",
            "admin_email": "beta-admin@seed.obsidian.local",
            "admin_name": "[DEV SEED] Beta Client Admin",
            "env_key": "beta-dev",
            "env_name": "[DEV SEED] Beta Development Env",
        },
    ]

    with session_factory() as db:
        for item in fixtures:
            org = db.scalar(select(Organization).where(Organization.org_key == item["org_key"]))
            if org is None:
                org = Organization(
                    org_key=item["org_key"],
                    name=item["org_name"],
                    description="Development fixture organization for isolation verification.",
                    contact_email=item["admin_email"],
                    is_active=True,
                )
                db.add(org)
                db.flush()

            email = normalize_email(item["admin_email"])
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    display_name=item["admin_name"],
                    password_hash=hash_password(client_password),
                    role=UserRole.CLIENT_ADMIN.value,
                    is_active=True,
                )
                db.add(user)
                db.flush()

            membership = db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.organization_id == org.id,
                )
            )
            if membership is None:
                db.add(OrganizationMembership(user_id=user.id, organization_id=org.id, is_active=True))

            env_row = db.scalar(
                select(TargetEnvironment).where(
                    TargetEnvironment.organization_id == org.id,
                    TargetEnvironment.environment_key == item["env_key"],
                )
            )
            if env_row is None:
                db.add(
                    TargetEnvironment(
                        organization_id=org.id,
                        environment_key=item["env_key"],
                        name=item["env_name"],
                        environment_type=EnvironmentType.DEVELOPMENT.value,
                        connection_status=EnvironmentConnectionStatus.NOT_CONNECTED.value,
                        is_active=True,
                    )
                )

        db.commit()
        print("Stage 2A isolation development fixtures verified.")


if __name__ == "__main__":
    run_isolation_seed()
