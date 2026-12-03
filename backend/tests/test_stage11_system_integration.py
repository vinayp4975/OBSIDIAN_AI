"""Stage 11: System integration, defect regression, security isolation, and reporting completeness tests."""

import uuid
from datetime import datetime, timedelta, timezone
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import (
    Criticality,
    EnvironmentType,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    InvestigationStatus,
    ServiceType,
    UserRole,
)
from app.models.incident import Incident
from app.models.investigation import Investigation
from app.models.service import Service
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
import pytest
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app


@pytest.fixture()
def db_session():
    engine = get_engine()
    assert engine is not None
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection)
    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess, transaction):
        nonlocal nested
        if transaction.nested and not transaction._parent.nested:
            nested = connection.begin_nested()

    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _login(client, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["data"]["csrf_token"]


def test_stage11_regression_investigation_report_timeline_and_security_isolation(client, db_session):
    now = datetime.now(timezone.utc)
    org_a = Organization(name="Stage11 Org A", org_key=f"s11-a-{uuid.uuid4().hex[:6]}")
    org_b = Organization(name="Stage11 Org B", org_key=f"s11-b-{uuid.uuid4().hex[:6]}")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    user_a = User(
        email=f"s11a-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="S11 Client A",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    user_b = User(
        email=f"s11b-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="S11 Client B",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add_all([user_a, user_b])
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=user_a.id, organization_id=org_a.id))
    db_session.add(OrganizationMembership(user_id=user_b.id, organization_id=org_b.id))

    env_a = TargetEnvironment(
        organization_id=org_a.id,
        environment_key="nova-s11",
        name="NOVA S11 Sandbox",
        environment_type=EnvironmentType.DEMONSTRATION.value,
        is_active=True,
    )
    db_session.add(env_a)
    db_session.flush()

    svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key=f"api-{uuid.uuid4().hex[:6]}",
        name="NOVA Application API",
        service_type=ServiceType.API.value,
        environment="nova-s11",
        criticality=Criticality.CRITICAL.value,
        health_status=HealthStatus.UNHEALTHY.value,
    )
    db_session.add(svc)
    db_session.flush()

    inc = Incident(
        incident_number=f"INC-S11-{uuid.uuid4().hex[:5]}",
        organization_id=org_a.id,
        environment_id=env_a.id,
        primary_service_id=svc.id,
        title="API Unavailable",
        description="HTTP 503 observed",
        category="availability",
        severity=IncidentSeverity.CRITICAL.value,
        status=IncidentStatus.DETECTED.value,
        source=IncidentSource.MONITORING.value,
        detected_at=now - timedelta(minutes=5),
    )
    db_session.add(inc)
    db_session.flush()

    # Regression guard for DEF-06: Investigation uses ai_model, evidence_support_score, blast_radius_snapshot
    inv = Investigation(
        incident_id=inc.id,
        organization_id=org_a.id,
        revision=1,
        is_latest=True,
        investigation_status=InvestigationStatus.COMPLETED.value,
        summary="Deterministic root cause analysis completed.",
        probable_root_cause="Application API process unavailable",
        evidence_support_score=92,
        ai_provider=None,
        ai_model=None,
        blast_radius_snapshot={"direct": ["NOVA Application API"], "downstream": ["NOVA Storefront"]},
    )
    db_session.add(inv)
    db_session.commit()

    # 1. Unauthenticated request blocked
    assert client.get("/api/v1/analytics/overview").status_code == 401

    # 2. Client A can fetch timeline, report JSON, and PDF without AttributeError (DEF-06)
    csrf_a = _login(client, user_a.email, "Secret123!")
    tl = client.get(f"/api/v1/analytics/incidents/{inc.id}/timeline")
    assert tl.status_code == 200
    assert any(item["category"] == "investigation" for item in tl.json()["data"]["timeline"])

    rep = client.get(f"/api/v1/analytics/reports/incident/{inc.id}")
    assert rep.status_code == 200
    assert "92/100" in rep.json()["data"]["root_cause_hypothesis"]

    pdf = client.get(f"/api/v1/analytics/reports/incident/{inc.id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")

    # 3. Client A cannot trigger PROJECT_ADMIN-only endpoints
    assert client.get("/api/v1/analytics/platform").status_code == 403
    assert client.post("/api/v1/monitoring/cycle", headers={"X-CSRF-Token": csrf_a}).status_code == 403

    # 4. Simulator status does not crash when active incidents exist (DEF-05)
    sim = client.get("/api/v1/simulator/status", params={"organization_id": str(org_a.id)})
    assert sim.status_code == 200

    # 5. Cross-organization isolation: Client B blocked from Org A's incident report, PDF, and timeline
    _login(client, user_b.email, "Secret123!")
    assert client.get(f"/api/v1/analytics/reports/incident/{inc.id}").status_code in (403, 404)
    assert client.get(f"/api/v1/analytics/reports/incident/{inc.id}/pdf").status_code in (403, 404)
    assert client.get(f"/api/v1/analytics/incidents/{inc.id}/timeline").status_code in (403, 404)
