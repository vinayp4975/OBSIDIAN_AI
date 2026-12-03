import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.security import hash_password, login_rate_limiter
from app.database.session import get_db, get_engine
from app.detection.correlation import correlate_related_incidents
from app.detection.detection_engine import evaluate_detection_rules
from app.detection.priority_engine import compute_priority_score
from app.main import create_app
from app.models.audit import AuditEvent
from app.models.auth import Organization, OrganizationMembership, User
from app.models.enums import Criticality, HealthStatus, IncidentStatus, UserRole
from app.models.execution import HealthCheck
from app.models.incident import Evidence, Incident
from app.models.monitoring import IncidentCorrelation, MetricSample, MonitoringConfiguration, ServiceLog
from app.models.service import Service, ServiceDependency
from app.monitoring.collectors.base import CollectorObservation, validate_http_target_url
from app.monitoring.collectors.database_collector import DatabaseServiceCollector
from app.monitoring.collectors.worker_collector import WorkerHeartbeatCollector
from app.monitoring.health_evaluator import evaluate_and_record_health
from app.monitoring.metrics_processor import enforce_monitoring_retention, record_observation_metrics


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


def _make_client(db_session: Session) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["data"]["csrf_token"]


def _obs(
    service: Service,
    health: HealthStatus,
    *,
    collector_type: str = "http",
    latency_ms: int | None = 25,
    error_category: str | None = None,
    collector_error: bool = False,
    observed_at: datetime | None = None,
) -> CollectorObservation:
    avail = 1.0 if health in {HealthStatus.HEALTHY, HealthStatus.DEGRADED} else 0.0
    metrics = [("service_availability", avail, "ratio")]
    if latency_ms is not None:
        metrics.append(("response_latency", float(latency_ms), "ms"))
    return CollectorObservation(
        service_id=service.id,
        organization_id=service.organization_id,
        environment_id=service.environment_id,
        collector_type=collector_type,
        health_result=health,
        source=f"{collector_type}_collector",
        response_latency_ms=latency_ms,
        error_category=error_category,
        collector_error=collector_error,
        is_fresh=not collector_error,
        observed_at=observed_at or datetime.now(timezone.utc),
        metrics=metrics,
    )


def test_ssrf_allowlist_and_false_positive_prevention_and_deduplication(db_session: Session):
    # SSRF allowlist validation
    ok_local, _ = validate_http_target_url("http://localhost:5000/api/health", {"localhost", "127.0.0.1"})
    assert ok_local is True
    ok_meta, _ = validate_http_target_url("http://169.254.169.254/latest/meta-data", {"localhost"})
    assert ok_meta is False
    ok_creds, _ = validate_http_target_url("http://user:pass@localhost:5000/health", {"localhost"})
    assert ok_creds is False

    org = Organization(org_key=f"org-mon-{uuid.uuid4().hex[:6]}", name="Mon Org", is_active=True)
    db_session.add(org)
    db_session.flush()

    svc = Service(
        organization_id=org.id,
        service_key=f"api-{uuid.uuid4().hex[:6]}",
        name="Checkout API",
        service_type="api",
        criticality=Criticality.CRITICAL.value,
        created_at=datetime.now(timezone.utc) - timedelta(minutes=10),
    )
    db_session.add(svc)
    db_session.flush()

    cfg = MonitoringConfiguration(
        service_id=svc.id,
        organization_id=org.id,
        collector_type="http",
        target_url="http://localhost:5000/api/v1/dev/test-target",
        health_endpoint="/health",
        failure_threshold=3,
        recovery_threshold=2,
        grace_period_seconds=30,
        is_enabled=True,
        is_approved=True,
    )
    db_session.add(cfg)
    db_session.commit()

    # Collector error must NOT mark target unhealthy
    err_obs = _obs(svc, HealthStatus.UNKNOWN, error_category="target_not_allowed", collector_error=True)
    evaluate_and_record_health(db_session, svc, cfg, err_obs)
    assert svc.health_status == HealthStatus.UNKNOWN.value

    # Single transient failure must NOT create incident
    fail_1 = _obs(svc, HealthStatus.UNHEALTHY, error_category="http_503")
    evaluate_and_record_health(db_session, svc, cfg, fail_1)
    record_observation_metrics(db_session, svc, fail_1)
    assert evaluate_detection_rules(db_session, svc, cfg, fail_1) is None

    # 2nd failure -> still below threshold=3
    fail_2 = _obs(svc, HealthStatus.UNHEALTHY, error_category="http_503")
    evaluate_and_record_health(db_session, svc, cfg, fail_2)
    record_observation_metrics(db_session, svc, fail_2)
    assert evaluate_detection_rules(db_session, svc, cfg, fail_2) is None

    # 3rd failure -> creates incident with priority_score 0-100 and Evidence
    fail_3 = _obs(svc, HealthStatus.UNHEALTHY, error_category="http_503")
    evaluate_and_record_health(db_session, svc, cfg, fail_3)
    record_observation_metrics(db_session, svc, fail_3)
    inc = evaluate_detection_rules(db_session, svc, cfg, fail_3)
    assert inc is not None
    assert inc.occurrence_count == 1
    assert inc.priority_score is not None and 0 <= inc.priority_score <= 100
    assert svc.health_status == HealthStatus.UNHEALTHY.value

    # 4th failure -> deduplicated into SAME incident (occurrence_count=2)
    fail_4 = _obs(svc, HealthStatus.UNHEALTHY, error_category="http_503")
    evaluate_and_record_health(db_session, svc, cfg, fail_4)
    record_observation_metrics(db_session, svc, fail_4)
    inc_again = evaluate_detection_rules(db_session, svc, cfg, fail_4)
    assert inc_again is not None and inc_again.id == inc.id
    assert inc_again.occurrence_count == 2

    # Recovery hysteresis: 1st healthy does NOT restore; 2nd healthy restores service health,
    # while incident remains DETECTED (not auto-resolved before Stage 8!)
    ok_1 = _obs(svc, HealthStatus.HEALTHY, latency_ms=20)
    evaluate_and_record_health(db_session, svc, cfg, ok_1)
    assert svc.health_status == HealthStatus.UNHEALTHY.value

    ok_2 = _obs(svc, HealthStatus.HEALTHY, latency_ms=18)
    evaluate_and_record_health(db_session, svc, cfg, ok_2)
    assert svc.health_status == HealthStatus.HEALTHY.value
    assert inc_again.status == IncidentStatus.DETECTED.value


@pytest.mark.anyio
async def test_worker_collector_and_database_collector_and_retention(db_session: Session):
    org = Organization(org_key=f"org-col-{uuid.uuid4().hex[:6]}", name="Collector Org", is_active=True)
    db_session.add(org)
    db_session.flush()

    worker = Service(
        organization_id=org.id,
        service_key=f"wrk-{uuid.uuid4().hex[:6]}",
        name="Async Worker",
        service_type="worker",
        created_at=datetime.now(timezone.utc) - timedelta(minutes=10),
    )
    db_svc = Service(
        organization_id=org.id,
        service_key=f"pg-{uuid.uuid4().hex[:6]}",
        name="Client DB",
        service_type="database",
    )
    db_session.add_all([worker, db_svc])
    db_session.flush()

    wrk_cfg = MonitoringConfiguration(
        service_id=worker.id,
        organization_id=org.id,
        collector_type="worker",
        heartbeat_ttl_seconds=60,
        is_enabled=True,
        is_approved=True,
    )
    db_cfg = MonitoringConfiguration(
        service_id=db_svc.id,
        organization_id=org.id,
        collector_type="database",
        target_url="postgresql://user:pass@unapproved.example.com:5432/app",
        is_enabled=True,
        is_approved=True,
    )
    db_session.add_all([wrk_cfg, db_cfg])
    db_session.commit()

    # Missing heartbeat -> UNKNOWN (never fabricated)
    obs_missing = await WorkerHeartbeatCollector(db_session).collect(worker, wrk_cfg, {"localhost"})
    assert obs_missing.health_result == HealthStatus.UNKNOWN

    # Stale heartbeat -> UNHEALTHY
    db_session.add(
        MetricSample(
            service_id=worker.id,
            organization_id=org.id,
            metric_name="worker_heartbeat",
            value=1.0,
            unit="beat",
            source="worker",
            recorded_at=datetime.now(timezone.utc) - timedelta(seconds=120),
        )
    )
    db_session.commit()
    obs_stale = await WorkerHeartbeatCollector(db_session).collect(worker, wrk_cfg, {"localhost"})
    assert obs_stale.health_result == HealthStatus.UNHEALTHY

    # Unapproved DB host -> collector_error=True
    obs_db_blocked = await DatabaseServiceCollector().collect(db_svc, db_cfg, {"localhost"})
    assert obs_db_blocked.collector_error is True

    # Retention deletes expired raw monitoring data but preserves Evidence and AuditEvent
    old_ts = datetime.now(timezone.utc) - timedelta(days=10)
    inc = Incident(
        organization_id=org.id,
        incident_number=f"INC-RET-{uuid.uuid4().hex[:6]}",
        title="Retention Test",
        status=IncidentStatus.DETECTED.value,
    )
    db_session.add(inc)
    db_session.flush()
    ev = Evidence(
        incident_id=inc.id,
        service_id=worker.id,
        evidence_type="health_check",
        source="worker_collector",
        content="Preserved incident evidence",
        observed_at=old_ts,
    )
    old_hc = HealthCheck(service_id=worker.id, check_type="process", status="unhealthy", checked_at=old_ts)
    old_log = ServiceLog(
        service_id=worker.id,
        organization_id=org.id,
        level="ERROR",
        component="worker",
        message="old log",
        source="worker",
        logged_at=old_ts,
    )
    old_audit = AuditEvent(
        actor_type="system",
        action="test.keep",
        entity_type="service",
        created_at=old_ts,
    )
    db_session.add_all([ev, old_hc, old_log, old_audit])
    db_session.commit()

    ret = enforce_monitoring_retention(db_session, retention_days=7)
    db_session.commit()
    assert ret["deleted_health_checks"] >= 1
    assert ret["deleted_service_logs"] >= 1
    assert db_session.get(Evidence, ev.id) is not None
    assert db_session.get(AuditEvent, old_audit.id) is not None


def test_dependency_correlation_cycle_safety_and_priority_and_security_apis(db_session: Session):
    login_rate_limiter.clear_all()
    org_a = Organization(org_key=f"ca-{uuid.uuid4().hex[:6]}", name="Org A", is_active=True)
    org_b = Organization(org_key=f"cb-{uuid.uuid4().hex[:6]}", name="Org B", is_active=True)
    db_session.add_all([org_a, org_b])
    db_session.flush()

    svc_db = Service(organization_id=org_a.id, service_key=f"db-{uuid.uuid4().hex[:6]}", name="DB A")
    svc_api = Service(organization_id=org_a.id, service_key=f"api-{uuid.uuid4().hex[:6]}", name="API A")
    svc_b = Service(organization_id=org_b.id, service_key=f"b-{uuid.uuid4().hex[:6]}", name="API B")
    db_session.add_all([svc_db, svc_api, svc_b])
    db_session.flush()

    # Cycle between svc_api <-> svc_db must not hang correlation
    db_session.add_all(
        [
            ServiceDependency(service_id=svc_api.id, depends_on_service_id=svc_db.id),
            ServiceDependency(service_id=svc_db.id, depends_on_service_id=svc_api.id),
        ]
    )

    now = datetime.now(timezone.utc)
    inc_db = Incident(
        organization_id=org_a.id,
        incident_number=f"INC-CA-{uuid.uuid4().hex[:6]}",
        title="DB Down",
        primary_service_id=svc_db.id,
        detected_at=now,
    )
    inc_api = Incident(
        organization_id=org_a.id,
        incident_number=f"INC-CB-{uuid.uuid4().hex[:6]}",
        title="API Failing",
        primary_service_id=svc_api.id,
        detected_at=now,
    )
    inc_other = Incident(
        organization_id=org_b.id,
        incident_number=f"INC-CC-{uuid.uuid4().hex[:6]}",
        title="Org B Unrelated",
        primary_service_id=svc_b.id,
        detected_at=now,
    )
    db_session.add_all([inc_db, inc_api, inc_other])
    db_session.flush()

    corrs = correlate_related_incidents(db_session, inc_api)
    assert len(corrs) == 1
    assert corrs[0].related_incident_id == inc_db.id
    assert inc_api.correlation_group_id == inc_db.correlation_group_id
    assert inc_other.correlation_group_id is None

    # Priority bounds & missing evidence honesty
    score, band, bd = compute_priority_score(severity="critical", service_criticality="critical", dependent_count=2)
    assert 0 <= score <= 100
    assert band in {"P0", "P1", "P2", "P3"}
    assert "Unavailable" in bd["factors"]["error_or_degradation_intensity"]["note"]

    # Security API checks: Client A cannot read Org B logs/metrics/correlations or approve targets
    user_a = User(
        email=f"u-{uuid.uuid4().hex[:6]}@a.local",
        display_name="Client A",
        password_hash=hash_password("ClientPass123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add(user_a)
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=user_a.id, organization_id=org_a.id, is_active=True))
    db_session.commit()

    with _make_client(db_session) as client:
        assert client.get("/api/v1/monitoring/status").status_code == 401
        csrf = _login(client, user_a.email, "ClientPass123!")

        assert client.get(f"/api/v1/services/{svc_b.id}/metrics").status_code == 403
        assert client.get(f"/api/v1/services/{svc_b.id}/logs").status_code == 403
        assert client.get(f"/api/v1/incidents/{inc_other.id}/correlations").status_code == 403
        assert client.post("/api/v1/monitoring/cycle", headers={"X-CSRF-Token": csrf}).status_code == 403

        # Secret redaction in log ingestion
        log_res = client.post(
            "/api/v1/telemetry/logs",
            headers={"X-CSRF-Token": csrf},
            json={
                "service_id": str(svc_api.id),
                "level": "ERROR",
                "component": "auth",
                "message": "Failed login with password=SuperSecret123! Bearer tok_abc123",
            },
        )
        assert log_res.status_code == 201
        assert "SuperSecret123!" not in log_res.json()["data"]["message"]
        assert "[REDACTED]" in log_res.json()["data"]["message"]
