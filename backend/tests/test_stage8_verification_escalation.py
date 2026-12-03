from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.detection.deduplication import upsert_detected_incident
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import (
    CheckType,
    Criticality,
    DependencyType,
    EnvironmentType,
    EvidenceType,
    ExecutionStatus,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    ServiceType,
    UserRole,
    VerificationStatus,
)
from app.models.execution import Execution, HealthCheck, VerificationResult
from app.models.incident import Incident
from app.models.service import Service, ServiceDependency
from app.verification.verification_engine import evaluate_verification, start_or_get_verification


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
def client(db_session: Session) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["data"]["csrf_token"]


def _seed_stage8(db: Session):
    client_a = User(
        email="s8-client@obsidian.local",
        display_name="S8 Client",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    client_b = User(
        email="s8-other@obsidian.local",
        display_name="S8 Other",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    db.add_all([client_a, client_b])
    db.flush()

    org_a = Organization(name="Org S8 A", org_key="org-s8-a")
    org_b = Organization(name="Org S8 B", org_key="org-s8-b")
    db.add_all([org_a, org_b])
    db.flush()
    db.add(OrganizationMembership(user_id=client_a.id, organization_id=org_a.id))
    db.add(OrganizationMembership(user_id=client_b.id, organization_id=org_b.id))

    env_a = TargetEnvironment(
        organization_id=org_a.id,
        environment_key="env-s8-a",
        name="Sandbox S8 A",
        environment_type=EnvironmentType.DEVELOPMENT.value,
        is_active=True,
    )
    db.add(env_a)
    db.flush()

    svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s8-web",
        name="S8 Web",
        service_type=ServiceType.APPLICATION.value,
        environment=env_a.environment_key,
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.UNREACHABLE.value,
    )
    dep_svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s8-api",
        name="S8 API",
        service_type=ServiceType.API.value,
        environment=env_a.environment_key,
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.HEALTHY.value,
    )
    db.add_all([svc, dep_svc])
    db.flush()

    db.add(
        ServiceDependency(
            service_id=dep_svc.id,
            depends_on_service_id=svc.id,
            dependency_type=DependencyType.HARD.value,
        )
    )
    db.flush()
    return org_a, org_b, env_a, svc, dep_svc


def test_stage8_verification_stabilization_false_recovery_partial_recurrence_metrics_and_rbac(
    client: TestClient, db_session: Session
):
    org_a, _, env_a, svc, dep_svc = _seed_stage8(db_session)
    now = datetime.now(timezone.utc)

    # Create incident + awaiting_verification execution
    inc = Incident(
        organization_id=org_a.id,
        environment_id=env_a.id,
        incident_number="INC-8001",
        title="S8 Web Down",
        description="503",
        category="availability",
        severity=IncidentSeverity.HIGH.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.VERIFYING.value,
        primary_service_id=svc.id,
        deduplication_key=f"{org_a.id}:{env_a.id}:{svc.id}:availability:http_unreachable",
        detected_at=now - timedelta(minutes=2),
    )
    db_session.add(inc)
    db_session.flush()

    exe = Execution(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_id=svc.id,
        incident_id=inc.id,
        status=ExecutionStatus.AWAITING_VERIFICATION.value,
        idempotency_key="exec-s8-1",
        completed_at=now - timedelta(seconds=30),
        is_active=False,
    )
    db_session.add(exe)
    db_session.flush()

    # Stale healthy observation (before execution completed_at) must be ignored
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.HEALTHY.value,
            response_time_ms=50,
            checked_at=now - timedelta(minutes=5),
        )
    )
    db_session.flush()

    vr, created = start_or_get_verification(db_session, incident=inc, execution=exe, required_stabilization_count=3)
    assert created is True
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.verification_status == VerificationStatus.PENDING.value
    assert vr.stabilization_observed_count == 0

    # 1st fresh healthy check -> 1/3; re-evaluating same check does NOT inflate count!
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.HEALTHY.value,
            response_time_ms=45,
            checked_at=now - timedelta(seconds=20),
        )
    )
    db_session.flush()
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.stabilization_observed_count == 1
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.stabilization_observed_count == 1

    # Fresh unhealthy check -> resets stabilization to 0 & marks UNSTABLE
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.UNHEALTHY.value,
            response_time_ms=500,
            checked_at=now - timedelta(seconds=15),
        )
    )
    db_session.flush()
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.stabilization_observed_count == 0
    assert vr.verification_status == VerificationStatus.UNSTABLE.value

    # Partial recovery: primary healthy, hard dependent unhealthy
    dep_svc.health_status = HealthStatus.UNHEALTHY.value
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.HEALTHY.value,
            response_time_ms=40,
            checked_at=now - timedelta(seconds=10),
        )
    )
    db_session.flush()
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.verification_status == VerificationStatus.PARTIALLY_RECOVERED.value
    assert inc.status != IncidentStatus.RESOLVED.value

    # Restore dependent + add 2 more distinct fresh healthy checks -> 3/3 -> VERIFIED & RESOLVED!
    dep_svc.health_status = HealthStatus.HEALTHY.value
    for sec in (5, 2):
        db_session.add(
            HealthCheck(
                service_id=svc.id,
                check_type=CheckType.HTTP.value,
                status=HealthStatus.HEALTHY.value,
                response_time_ms=35,
                checked_at=now - timedelta(seconds=sec),
            )
        )
    db_session.flush()
    evaluate_verification(db_session, verification=vr, now=now)
    assert vr.verification_status == VerificationStatus.VERIFIED.value
    assert vr.stabilization_observed_count == 3
    db_session.refresh(inc)
    assert inc.status == IncidentStatus.RESOLVED.value
    assert inc.resolved_at is not None

    # Recurrence detection: same dedup_key within 30m links to INC-8001
    inc_rec, rec_created = upsert_detected_incident(
        db_session,
        service=svc,
        category="availability",
        detection_source="http_collector",
        detection_rule="http_unreachable",
        title="S8 Web Down Again",
        description="503 returned",
        evidence_type=EvidenceType.HEALTH_CHECK,
        evidence_content="503",
        evidence_payload={},
        observed_at=now + timedelta(minutes=5),
    )
    assert rec_created is True
    assert inc_rec.recurrence_of_incident_id == inc.id
    assert inc_rec.recurrence_count == 1

    # False recovery + deadline exceeded -> FAILED & ESCALATED
    exe_fail = Execution(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_id=svc.id,
        incident_id=inc_rec.id,
        status=ExecutionStatus.AWAITING_VERIFICATION.value,
        idempotency_key="exec-s8-2",
        completed_at=now + timedelta(minutes=6),
        is_active=False,
    )
    db_session.add(exe_fail)
    db_session.flush()
    vr_fail, _ = start_or_get_verification(db_session, incident=inc_rec, execution=exe_fail)
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.UNHEALTHY.value,
            response_time_ms=900,
            checked_at=now + timedelta(minutes=7),
        )
    )
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.UNHEALTHY.value,
            response_time_ms=900,
            checked_at=now + timedelta(minutes=8),
        )
    )
    db_session.flush()
    evaluate_verification(db_session, verification=vr_fail, now=now + timedelta(minutes=8))
    assert vr_fail.verification_status == VerificationStatus.FAILED.value
    db_session.refresh(inc_rec)
    assert inc_rec.status == IncidentStatus.ESCALATED.value

    # Rollback verification does NOT resolve original incident
    exe_rb = Execution(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_id=svc.id,
        incident_id=inc_rec.id,
        is_rollback=True,
        status=ExecutionStatus.ROLLED_BACK.value,
        idempotency_key="exec-s8-rb",
        completed_at=now + timedelta(minutes=9),
        is_active=False,
    )
    db_session.add(exe_rb)
    db_session.flush()
    vr_rb, _ = start_or_get_verification(db_session, incident=inc_rec, execution=exe_rb, required_stabilization_count=1)
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type=CheckType.HTTP.value,
            status=HealthStatus.HEALTHY.value,
            response_time_ms=30,
            checked_at=now + timedelta(minutes=10),
        )
    )
    db_session.flush()
    evaluate_verification(db_session, verification=vr_rb, now=now + timedelta(minutes=10))
    assert vr_rb.verification_status == VerificationStatus.VERIFIED.value
    db_session.refresh(inc_rec)
    assert inc_rec.status != IncidentStatus.RESOLVED.value

    db_session.commit()

    # API metrics & cross-org isolation
    app = client.app
    c_a = TestClient(app)
    c_b = TestClient(app)
    _login(c_a, "s8-client@obsidian.local", "Secret123!")
    _login(c_b, "s8-other@obsidian.local", "Secret123!")

    metrics_res = c_a.get("/api/v1/verifications/metrics/summary")
    assert metrics_res.status_code == 200
    mdata = metrics_res.json()["data"]
    assert mdata["verified_automated_count"] == 1
    assert mdata["determinate_automated_count"] == 2
    assert mdata["automation_success_rate"] == 50.0
    assert mdata["mttr_seconds"] is not None
    assert mdata["recurrence_count"] >= 1

    # Cross-org access denied
    assert c_b.get(f"/api/v1/verifications/{vr.id}").status_code == 403
