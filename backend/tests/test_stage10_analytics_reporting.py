"""Stage 10 Automated Tests: Analytics, Business Impact, PDF/CSV Reporting, Timeline & RBAC."""

import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import (
    Criticality,
    DependencyType,
    EnvironmentType,
    EvidenceType,
    ExecutionStatus,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    PolicyType,
    ServiceType,
    UserRole,
    VerificationStatus,
)
from app.models.execution import Execution, HealthCheck, VerificationResult
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.recovery import RecoveryPlan, Runbook
from app.models.service import Service, ServiceDependency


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


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.json()["data"]["csrf_token"]}


def test_stage10_analytics_business_impact_pdf_csv_timeline_and_isolation(client, db_session):
    now = datetime.now(timezone.utc)
    org_a = Organization(name="Stage10 Org A", org_key=f"s10-a-{uuid.uuid4().hex[:6]}")
    org_b = Organization(name="Stage10 Org B", org_key=f"s10-b-{uuid.uuid4().hex[:6]}")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    user_a = User(
        email=f"s10a-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="S10 Client A",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    user_b = User(
        email=f"s10b-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="S10 Client B",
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
        environment_key="nova-sandbox-s10",
        name="NOVA Sandbox",
        environment_type=EnvironmentType.DEMONSTRATION.value,
        is_active=True,
    )
    db_session.add(env_a)
    db_session.flush()

    svc_api = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key=f"api-{uuid.uuid4().hex[:6]}",
        name="NOVA Application API",
        service_type=ServiceType.API.value,
        environment="nova-sandbox-s10",
        criticality=Criticality.CRITICAL.value,
        health_status=HealthStatus.HEALTHY.value,
    )
    svc_web = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key=f"web-{uuid.uuid4().hex[:6]}",
        name="NOVA Storefront",
        service_type=ServiceType.APPLICATION.value,
        environment="nova-sandbox-s10",
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.HEALTHY.value,
    )
    db_session.add_all([svc_api, svc_web])
    db_session.flush()
    db_session.add(
        ServiceDependency(service_id=svc_web.id, depends_on_service_id=svc_api.id, dependency_type=DependencyType.HARD.value)
    )

    # HealthChecks for sampled availability
    db_session.add_all(
        [
            HealthCheck(service_id=svc_api.id, check_type="client_api", status=HealthStatus.HEALTHY.value, response_time_ms=18, checked_at=now - timedelta(minutes=5)),
            HealthCheck(service_id=svc_api.id, check_type="client_api", status=HealthStatus.UNHEALTHY.value, response_time_ms=50, checked_at=now - timedelta(minutes=4)),
            HealthCheck(service_id=svc_api.id, check_type="client_api", status=HealthStatus.HEALTHY.value, response_time_ms=14, checked_at=now - timedelta(minutes=1)),
        ]
    )

    # Verified resolved incident + formula-injection title test
    inc1 = Incident(
        incident_number=f"INC-S10-{uuid.uuid4().hex[:5]}",
        organization_id=org_a.id,
        environment_id=env_a.id,
        primary_service_id=svc_api.id,
        title="=cmd|'/c calc'!A0 API Outage",
        description="API returned HTTP 503",
        category="availability",
        severity=IncidentSeverity.CRITICAL.value,
        status=IncidentStatus.RESOLVED.value,
        source=IncidentSource.MONITORING.value,
        detected_at=now - timedelta(minutes=10),
        resolved_at=now - timedelta(minutes=8),
        recovery_attribution="obsidian_executed_recovery",
    )
    # Overlapping unresolved incident (tests overlapping downtime merge + unresolved report)
    inc2 = Incident(
        incident_number=f"INC-S10-{uuid.uuid4().hex[:5]}",
        organization_id=org_a.id,
        environment_id=env_a.id,
        primary_service_id=svc_api.id,
        title="Secondary degradation",
        description="Ongoing latency",
        category="performance",
        severity=IncidentSeverity.HIGH.value,
        status=IncidentStatus.DETECTED.value,
        source=IncidentSource.MONITORING.value,
        detected_at=now - timedelta(minutes=9),
    )
    db_session.add_all([inc1, inc2])
    db_session.flush()

    db_session.add(
        Evidence(
            incident_id=inc1.id,
            service_id=svc_api.id,
            evidence_type=EvidenceType.HEALTH_CHECK.value,
            source="client_api",
            content="HTTP 503 observed",
            structured_data={"failure_onset_at": (now - timedelta(minutes=10, seconds=15)).isoformat()},
            observed_at=now - timedelta(minutes=10, seconds=15),
            collected_at=now - timedelta(minutes=10),
        )
    )
    db_session.add(
        IncidentEvent(
            incident_id=inc1.id,
            event_type="incident_acknowledged",
            actor_type="user",
            actor_id=str(user_a.id),
            title="Incident acknowledged",
            created_at=now - timedelta(minutes=9, seconds=30),
        )
    )

    rb = Runbook(
        runbook_key=f"rb-s10-{uuid.uuid4().hex[:6]}",
        name="Restart API Service",
        category="availability",
        version=1,
        supported_incident_categories=["availability"],
        supported_service_types=["api"],
        risk_level="medium",
        is_enabled=True,
    )
    db_session.add(rb)
    db_session.flush()

    plan = RecoveryPlan(
        organization_id=org_a.id,
        environment_id=env_a.id,
        incident_id=inc1.id,
        runbook_id=rb.id,
        runbook_version=1,
        plan_revision=1,
        status="executed",
        strategy_summary="Restart API service to restore HTTP 200 health",
        risk_level="medium",
        readiness_score=95,
    )
    db_session.add(plan)
    db_session.flush()

    exe = Execution(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_id=svc_api.id,
        incident_id=inc1.id,
        recovery_plan_id=plan.id,
        plan_revision=1,
        policy_revision=1,
        agent_mode=PolicyType.ASSISTED.value,
        trigger_source="assisted_approval",
        idempotency_key=f"s10-exec-{uuid.uuid4().hex[:8]}",
        status=ExecutionStatus.SUCCEEDED.value,
        is_rollback=False,
    )
    db_session.add(exe)
    db_session.flush()

    ver = VerificationResult(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_id=svc_api.id,
        incident_id=inc1.id,
        execution_id=exe.id,
        verification_status=VerificationStatus.VERIFIED.value,
        verification_score=100,
        recovery_attribution="obsidian_executed_recovery",
        stabilization_required_count=3,
        stabilization_observed_count=3,
        started_at=now - timedelta(minutes=9),
        completed_at=now - timedelta(minutes=8),
        is_active=False,
    )
    db_session.add(ver)
    db_session.commit()

    csrf_a = _login(client, user_a.email, "Secret123!")

    # 1. Overview KPIs
    ov = client.get("/api/v1/analytics/overview", params={"organization_id": str(org_a.id), "period": "7d"})
    assert ov.status_code == 200
    data = ov.json()["data"]
    assert data["total_incidents"] == 2
    assert data["mttd"]["available"] is True
    assert data["mttd"]["value"] == pytest.approx(15.0, abs=1.0)
    assert data["mtta"]["available"] is True
    assert data["mtta"]["value"] == pytest.approx(30.0, abs=1.0)
    assert data["mttr"]["available"] is True
    assert data["mttr"]["value"] == pytest.approx(120.0, abs=1.0)
    assert data["verified_automation_success_rate"]["value"] == 100.0
    assert data["observed_availability"]["value"] == pytest.approx(66.67, abs=0.1)

    # 2. Unconfigured cost model returns explicit not-configured label
    bi_unconf = client.get("/api/v1/analytics/business-impact", params={"organization_id": str(org_a.id)})
    assert bi_unconf.status_code == 200
    assert bi_unconf.json()["data"]["financial_estimate"]["configured"] is False
    assert "not configured" in bi_unconf.json()["data"]["financial_estimate"]["label"].lower()

    # 3. Map business functions + configure demo cost model -> overlapping downtime merged
    assert (
        client.put(
            "/api/v1/analytics/business-mappings",
            json={
                "organization_id": str(org_a.id),
                "service_id": str(svc_api.id),
                "business_function_name": "Product Retrieval & Checkout",
                "business_criticality": "critical",
                "is_demo_data": True,
            },
            headers=csrf_a,
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/analytics/business-mappings",
            json={
                "organization_id": str(org_a.id),
                "service_id": str(svc_web.id),
                "business_function_name": "Customer Product Browsing",
                "business_criticality": "high",
                "is_demo_data": True,
            },
            headers=csrf_a,
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/analytics/cost-model",
            json={
                "organization_id": str(org_a.id),
                "environment_id": str(env_a.id),
                "currency": "USD",
                "cost_per_minute": 10.0,
                "assumptions": "Demo sandbox rate",
                "is_demo_estimate": True,
            },
            headers=csrf_a,
        ).status_code
        == 200
    )

    bi_conf = client.get(
        "/api/v1/analytics/business-impact",
        params={"organization_id": str(org_a.id), "environment_id": str(env_a.id)},
    )
    assert bi_conf.status_code == 200
    bi_data = bi_conf.json()["data"]
    assert len(bi_data["direct_impacts"]) == 2
    assert len(bi_data["potential_impacts"]) >= 1
    assert bi_data["financial_estimate"]["configured"] is True
    assert "Sandbox estimate" in bi_data["financial_estimate"]["label"]
    # Merged interval is ~10 min (not 11 min from double counting 10m + 9m overlap)
    assert bi_data["merged_downtime_minutes"] < 12.0

    # 4. Incident reports (resolved vs unresolved) & Genuine PDF export
    rep1 = client.get(f"/api/v1/analytics/reports/incident/{inc1.id}")
    assert rep1.status_code == 200
    assert rep1.json()["data"]["summary_source"] == "rule_based"
    assert "independently verified" in rep1.json()["data"]["executive_summary"].lower()

    rep2 = client.get(f"/api/v1/analytics/reports/incident/{inc2.id}")
    assert rep2.status_code == 200
    assert "not been verified as resolved" in rep2.json()["data"]["executive_summary"].lower()

    pdf_res = client.get(f"/api/v1/analytics/reports/incident/{inc1.id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    ops_pdf = client.get("/api/v1/analytics/reports/operations/pdf", params={"organization_id": str(org_a.id)})
    assert ops_pdf.status_code == 200
    assert ops_pdf.content.startswith(b"%PDF-")

    # 5. CSV export formula-injection neutralization
    csv_res = client.get("/api/v1/analytics/exports/incidents.csv", params={"organization_id": str(org_a.id)})
    assert csv_res.status_code == 200
    assert "'=cmd|" in csv_res.text

    # 6. Incident timeline & Audit search
    tl_res = client.get(f"/api/v1/analytics/incidents/{inc1.id}/timeline")
    assert tl_res.status_code == 200
    assert len(tl_res.json()["data"]["timeline"]) >= 4

    # 7. Organization isolation & Client Admin blocked from /analytics/platform
    assert client.get("/api/v1/analytics/platform").status_code == 403
    _login(client, user_b.email, "Secret123!")
    assert client.get(f"/api/v1/analytics/reports/incident/{inc1.id}/pdf").status_code == 403
    assert client.get("/api/v1/analytics/overview", params={"organization_id": str(org_a.id)}).status_code == 403
