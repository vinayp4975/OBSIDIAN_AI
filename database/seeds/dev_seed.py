"""Optional, idempotent development seed script for OBSIDIAN AI.

Run explicitly via: npm run db:seed
Never executed automatically on application startup.
All seeded records are explicitly flagged with is_seed=True so they can be
excluded from real operational analytics.
"""

import os
import secrets
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from app.config.settings import get_settings  # noqa: E402
from app.core.security import hash_password, normalize_email  # noqa: E402
from app.database.session import get_session_factory  # noqa: E402
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User  # noqa: E402
from app.models.enums import (  # noqa: E402
    Criticality,
    DependencyType,
    EnvironmentConnectionStatus,
    EnvironmentType,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    ServiceType,
    UserRole,
)
from app.models.incident import Incident, IncidentEvent  # noqa: E402
from app.models.service import Service, ServiceDependency  # noqa: E402
from app.services.incident_lifecycle import generate_incident_number  # noqa: E402


def run_seed() -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    if session_factory is None:
        raise RuntimeError("DATABASE_URL is not configured in backend/.env")

    dev_password = os.environ.get("OBSIDIAN_DEV_PASSWORD", "").strip() or secrets.token_urlsafe(32)

    with session_factory() as db:
        dev_org = db.scalar(select(Organization).where(Organization.org_key == settings.dev_org_key))
        if dev_org is None:
            dev_org = Organization(
                org_key=settings.dev_org_key,
                name="[DEV] Sandbox Corp",
                description="Dedicated local development test organization.",
                contact_email=settings.dev_client_email,
                is_active=True,
            )
            db.add(dev_org)
            db.flush()

        dev_env = db.scalar(
            select(TargetEnvironment).where(
                TargetEnvironment.organization_id == dev_org.id,
                TargetEnvironment.environment_key == "dev-sandbox-env",
            )
        )
        if dev_env is None:
            db.add(
                TargetEnvironment(
                    organization_id=dev_org.id,
                    environment_key="dev-sandbox-env",
                    name="[DEV] Sandbox Environment",
                    environment_type=EnvironmentType.DEVELOPMENT.value,
                    connection_status=EnvironmentConnectionStatus.NOT_CONNECTED.value,
                    is_active=True,
                )
            )

        admin_email = normalize_email(settings.dev_admin_email)
        dev_admin = db.scalar(select(User).where(User.email == admin_email))
        if dev_admin is None:
            dev_admin = User(
                email=admin_email,
                display_name="Dev Project Admin",
                password_hash=hash_password(dev_password),
                role=UserRole.PROJECT_ADMIN.value,
                is_active=True,
            )
            db.add(dev_admin)
            db.flush()

        client_email = normalize_email(settings.dev_client_email)
        dev_client = db.scalar(select(User).where(User.email == client_email))
        if dev_client is None:
            dev_client = User(
                email=client_email,
                display_name="Dev Client Admin",
                password_hash=hash_password(dev_password),
                role=UserRole.CLIENT_ADMIN.value,
                is_active=True,
            )
            db.add(dev_client)
            db.flush()

        membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == dev_client.id,
                OrganizationMembership.organization_id == dev_org.id,
            )
        )
        if membership is None:
            db.add(OrganizationMembership(user_id=dev_client.id, organization_id=dev_org.id, is_active=True))

        seed_services = [
            {
                "service_key": "seed-api-gateway",
                "name": "[DEV SEED] API Gateway",
                "description": "Development fixture representing an edge API gateway.",
                "service_type": ServiceType.GATEWAY.value,
                "environment": "development",
                "criticality": Criticality.HIGH.value,
            },
            {
                "service_key": "seed-orders-api",
                "name": "[DEV SEED] Orders Service",
                "description": "Development fixture representing an application API.",
                "service_type": ServiceType.API.value,
                "environment": "development",
                "criticality": Criticality.CRITICAL.value,
            },
            {
                "service_key": "seed-orders-db",
                "name": "[DEV SEED] Orders PostgreSQL",
                "description": "Development fixture representing a primary database.",
                "service_type": ServiceType.DATABASE.value,
                "environment": "development",
                "criticality": Criticality.CRITICAL.value,
            },
        ]

        service_map: dict[str, Service] = {}
        created_services = 0
        for item in seed_services:
            existing = db.scalar(select(Service).where(Service.service_key == item["service_key"]))
            if existing is None:
                svc = Service(
                    **item,
                    organization_id=dev_org.id,
                    health_status=HealthStatus.UNKNOWN.value,
                    metadata_json={"fixture": True, "label": "development_seed"},
                    is_active=True,
                    is_seed=True,
                )
                db.add(svc)
                db.flush()
                service_map[item["service_key"]] = svc
                created_services += 1
            else:
                if existing.organization_id is None:
                    existing.organization_id = dev_org.id
                service_map[item["service_key"]] = existing

        dependency_pairs = [
            ("seed-api-gateway", "seed-orders-api", DependencyType.HARD.value, Criticality.HIGH.value),
            ("seed-orders-api", "seed-orders-db", DependencyType.DATA.value, Criticality.CRITICAL.value),
        ]
        created_deps = 0
        for src_key, dst_key, dep_type, crit in dependency_pairs:
            src = service_map[src_key]
            dst = service_map[dst_key]
            existing_dep = db.scalar(
                select(ServiceDependency).where(
                    ServiceDependency.service_id == src.id,
                    ServiceDependency.depends_on_service_id == dst.id,
                )
            )
            if existing_dep is None:
                db.add(
                    ServiceDependency(
                        service_id=src.id,
                        depends_on_service_id=dst.id,
                        dependency_type=dep_type,
                        criticality=crit,
                    )
                )
                created_deps += 1

        seed_incident_title = "[DEV SEED] Example Latency Spike Fixture"
        existing_incident = db.scalar(
            select(Incident).where(Incident.title == seed_incident_title, Incident.is_seed.is_(True))
        )
        created_incidents = 0
        if existing_incident is None:
            inc = Incident(
                incident_number=generate_incident_number(db),
                title=seed_incident_title,
                description="Explicitly labelled development fixture. Not a real monitored incident.",
                source=IncidentSource.MANUAL.value,
                category="latency",
                severity=IncidentSeverity.MEDIUM.value,
                status=IncidentStatus.DETECTED.value,
                primary_service_id=service_map["seed-orders-api"].id,
                organization_id=dev_org.id,
                is_seed=True,
            )
            db.add(inc)
            db.flush()
            db.add(
                IncidentEvent(
                    incident_id=inc.id,
                    event_type="incident_created",
                    title=f"Development fixture {inc.incident_number} seeded",
                    actor_type="system",
                    actor_id="dev-seed",
                    event_data={"is_seed": True},
                )
            )
            created_incidents += 1

        db.commit()
        print(
            f"Development seed complete: {created_services} services, "
            f"{created_deps} dependencies, {created_incidents} incidents added."
        )


if __name__ == "__main__":
    run_seed()
