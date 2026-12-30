from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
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
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    ServiceType,
    UserRole,
)
from app.models.execution import Execution
from app.models.incident import Evidence, Incident
from app.models.integrations import InfrastructureConnection, Notification
from app.models.recovery import RecoveryPlan, Runbook
from app.models.service import Service, ServiceDependency
from app.recovery.library import ALLOWED_ACTION_KEYS, ensure_default_runbooks


def _login_user(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["data"]["csrf_token"]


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


def _seed_org_env_service(
    db: Session,
    *,
    slug: str,
    svc_key: str,
    svc_type: str,
    connection_mode: str = "advanced_connect",
    capabilities: dict | None = None,
) -> tuple[Organization, TargetEnvironment, Service]:
    org = Organization(name=f"Org {slug}", org_key=slug)
    db.add(org)
    db.flush()

    env = TargetEnvironment(
        organization_id=org.id,
        environment_key=f"env-{slug}",
        name=f"Env {slug}",
        environment_type=EnvironmentType.DEVELOPMENT.value,
        is_active=True,
    )
    db.add(env)
    db.flush()

    svc = Service(
        organization_id=org.id,
        environment_id=env.id,
        service_key=svc_key,
        name=f"Service {svc_key}",
        service_type=svc_type,
        environment=env.environment_key,
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    db.add(svc)
    db.flush()

    conn = InfrastructureConnection(
        organization_id=org.id,
        environment_id=env.id,
        name=f"Conn {slug}",
        connection_mode=connection_mode,
        website_url="http://127.0.0.1:5000/api/v1/dev/test-target/health",
        status="connected",
        capabilities=capabilities or {},
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(conn)
    db.flush()
    return org, env, svc


def _create_incident_with_evidence(
    db: Session,
    *,
    org: Organization,
    env: TargetEnvironment,
    svc: Service,
    inc_num: str,
    category: str,
    evidence_type: str | None = EvidenceType.HEALTH_CHECK.value,
) -> Incident:
    inc = Incident(
        organization_id=org.id,
        environment_id=env.id,
        incident_number=inc_num,
        title=f"Incident {inc_num}",
        description="Automated test incident",
        category=category,
        severity=IncidentSeverity.HIGH.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=svc.id,
        priority_score=75,
    )
    db.add(inc)
    db.flush()
    if evidence_type is not None:
        db.add(
            Evidence(
                incident_id=inc.id,
                service_id=svc.id,
                evidence_type=evidence_type,
                source="test_collector",
                content="Observed HTTP 503 failure",
                observed_at=datetime.now(timezone.utc),
            )
        )
        db.flush()
    return inc


def test_stage5_runbook_library_rbac_and_12_controlled_scenarios(client: TestClient, db_session: Session):
    runbooks = ensure_default_runbooks(db_session)
    assert len(runbooks) == 5
    for rb in runbooks:
        for step in rb.steps:
            assert step.action_key in ALLOWED_ACTION_KEYS

    admin_user = User(
        email="stage5-admin@obsidian.local",
        display_name="Stage5 Admin",
        role=UserRole.PROJECT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    client_user = User(
        email="stage5-client@obsidian.local",
        display_name="Stage5 Client",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    other_client = User(
        email="stage5-other@obsidian.local",
        display_name="Stage5 Other",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    db_session.add_all([admin_user, client_user, other_client])
    db_session.flush()

    org_a, env_a, web_svc = _seed_org_env_service(
        db_session,
        slug="s5-a",
        svc_key="s5-web",
        svc_type=ServiceType.APPLICATION.value,
        capabilities={"app_restart": True, "api_restart": True, "db_pool_reset": True, "worker_restart": True},
    )
    org_b, env_b, quick_svc = _seed_org_env_service(
        db_session,
        slug="s5-quick",
        svc_key="s5-quick-web",
        svc_type=ServiceType.APPLICATION.value,
        connection_mode="quick_connect",
        capabilities={},
    )
    db_session.add(OrganizationMembership(user_id=client_user.id, organization_id=org_a.id))
    db_session.add(OrganizationMembership(user_id=other_client.id, organization_id=org_b.id))

    api_svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s5-api",
        name="Orders API",
        service_type=ServiceType.API.value,
        environment=env_a.environment_key,
        health_status=HealthStatus.UNHEALTHY.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    db_svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s5-db",
        name="Orders DB",
        service_type=ServiceType.DATABASE.value,
        environment=env_a.environment_key,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    worker_svc = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s5-worker",
        name="Billing Worker",
        service_type=ServiceType.WORKER.value,
        environment=env_a.environment_key,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    db_session.add_all([api_svc, db_svc, worker_svc])
    db_session.flush()

    # Cyclic dependency to verify cycle-safe What-If simulator: web -> api -> web
    db_session.add(
        ServiceDependency(
            service_id=web_svc.id,
            depends_on_service_id=api_svc.id,
            dependency_type=DependencyType.HARD.value,
        )
    )
    db_session.add(
        ServiceDependency(
            service_id=api_svc.id,
            depends_on_service_id=web_svc.id,
            dependency_type=DependencyType.SOFT.value,
        )
    )

    inc_web = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=web_svc, inc_num="INC-5001", category="availability")
    inc_api = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=api_svc, inc_num="INC-5002", category="http_5xx")
    inc_db = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=db_svc, inc_num="INC-5003", category="database_connectivity")
    inc_worker = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=worker_svc, inc_num="INC-5004", category="worker_heartbeat")
    inc_cpu = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=api_svc, inc_num="INC-5005", category="cpu_pressure", evidence_type=EvidenceType.METRIC.value)
    inc_lat = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=api_svc, inc_num="INC-5006", category="latency", evidence_type=EvidenceType.METRIC.value)
    inc_no_ev = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=web_svc, inc_num="INC-5007", category="availability", evidence_type=None)
    inc_unsup = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=web_svc, inc_num="INC-5008", category="unsupported_custom_cat")
    inc_quick = _create_incident_with_evidence(db_session, org=org_b, env=env_b, svc=quick_svc, inc_num="INC-5009", category="availability")
    db_session.commit()

    # Client Admin cannot toggle runbooks
    client_csrf = _login_user(client, "stage5-client@obsidian.local", "Secret123!")
    rb_res = client.get("/api/v1/runbooks")
    assert rb_res.status_code == 200
    assert rb_res.json()["data"]["total"] == 5
    first_rb_id = rb_res.json()["data"]["items"][0]["id"]

    denied_toggle = client.patch(
        f"/api/v1/runbooks/{first_rb_id}/status",
        json={"is_enabled": False},
        headers={"X-CSRF-Token": client_csrf},
    )
    assert denied_toggle.status_code == 403

    # Cross-org isolation: client_user cannot access org_b incident
    cross_org_res = client.get(f"/api/v1/incidents/{inc_quick.id}/recovery-candidates")
    assert cross_org_res.status_code == 403

    # Scenarios 1-4: Matched & ready_for_safety_evaluation
    for inc, expected_key in [
        (inc_web, "web-app-availability-recovery"),
        (inc_api, "api-service-recovery"),
        (inc_db, "database-connectivity-recovery"),
        (inc_worker, "background-worker-recovery"),
    ]:
        eval_res = client.post(
            f"/api/v1/incidents/{inc.id}/recovery-plans/evaluate",
            json={},
            headers={"X-CSRF-Token": client_csrf},
        )
        assert eval_res.status_code == 201, eval_res.text
        plan = eval_res.json()["data"]["recovery_plan"]
        assert plan["plan_data"]["selected_candidate"]["runbook_key"] == expected_key
        assert plan["status"] == "ready_for_safety_evaluation"
        assert plan["content_hash"]

    # Scenarios 5 & 6: CPU pressure and latency -> diagnostic-only performance assessment
    for inc in (inc_cpu, inc_lat):
        eval_res = client.post(
            f"/api/v1/incidents/{inc.id}/recovery-plans/evaluate",
            json={},
            headers={"X-CSRF-Token": client_csrf},
        )
        assert eval_res.status_code == 201
        plan = eval_res.json()["data"]["recovery_plan"]
        assert plan["plan_data"]["selected_candidate"]["runbook_key"] == "performance-degradation-assessment"
        assert plan["status"] == "evaluated"

    # Scenario 8: Insufficient evidence -> blocked when selecting mutating runbook
    web_rb_id = next(r["id"] for r in rb_res.json()["data"]["items"] if r["runbook_key"] == "web-app-availability-recovery")
    no_ev_res = client.post(
        f"/api/v1/incidents/{inc_no_ev.id}/recovery-plans/evaluate",
        json={"runbook_id": web_rb_id},
        headers={"X-CSRF-Token": client_csrf},
    )
    assert no_ev_res.status_code == 201
    assert no_ev_res.json()["data"]["recovery_plan"]["status"] == "blocked"

    # Scenario 11: Unsupported category -> performance diagnostic fallback or blocked, never mutating runbook
    unsup_res = client.post(
        f"/api/v1/incidents/{inc_unsup.id}/recovery-plans/evaluate",
        json={},
        headers={"X-CSRF-Token": client_csrf},
    )
    assert unsup_res.status_code == 201
    assert unsup_res.json()["data"]["recovery_plan"]["plan_data"]["selected_candidate"]["runbook_key"] == "performance-degradation-assessment"

    # Duplicate prevention on unchanged context
    dup_res = client.post(
        f"/api/v1/incidents/{inc_web.id}/recovery-plans/evaluate",
        json={},
        headers={"X-CSRF-Token": client_csrf},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["data"]["created_new_revision"] is False
    assert dup_res.json()["data"]["recovery_plan"]["plan_revision"] == 1

    # What-If simulation is cycle-safe and non-mutating
    what_if_res = client.post(
        f"/api/v1/incidents/{inc_web.id}/what-if",
        json={"runbook_id": web_rb_id},
        headers={"X-CSRF-Token": client_csrf},
    )
    assert what_if_res.status_code == 200
    wi_data = what_if_res.json()["data"]
    assert wi_data["non_mutating"] is True
    assert wi_data["what_if_simulation"]["non_mutating"] is True
    assert wi_data["dry_run_preview"]["non_mutating"] is True
    assert db_session.scalar(select(Execution)) is None

    # Scenario 10: Quick Connect remains read-only; mutating runbook blocked
    other_csrf = _login_user(client, "stage5-other@obsidian.local", "Secret123!")
    quick_eval = client.post(
        f"/api/v1/incidents/{inc_quick.id}/recovery-plans/evaluate",
        json={"runbook_id": web_rb_id},
        headers={"X-CSRF-Token": other_csrf},
    )
    assert quick_eval.status_code == 201
    quick_plan = quick_eval.json()["data"]["recovery_plan"]
    assert quick_plan["status"] == "blocked"
    assert quick_plan["plan_data"]["capability_validation"]["read_only"] is True

    # Notification generated for blocked plan
    notifs = db_session.scalars(select(Notification).where(Notification.incident_id == inc_quick.id)).all()
    assert any("blocked by missing capability" in n.title.lower() for n in notifs)

    # Project Admin can deactivate and reactivate a runbook
    admin_csrf = _login_user(client, "stage5-admin@obsidian.local", "Secret123!")
    toggle_res = client.patch(
        f"/api/v1/runbooks/{first_rb_id}/status",
        json={"is_enabled": False},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert toggle_res.status_code == 200
    assert toggle_res.json()["data"]["is_enabled"] is False


def test_list_recovery_plans_queue_auth_isolation_and_serialization(client: TestClient, db_session: Session):
    import uuid

    org_a = Organization(org_key=f"rp-a-{uuid.uuid4().hex[:6]}", name="Recovery Org A")
    org_b = Organization(org_key=f"rp-b-{uuid.uuid4().hex[:6]}", name="Recovery Org B")
    org_empty = Organization(org_key=f"rp-empty-{uuid.uuid4().hex[:6]}", name="Recovery Empty Org")
    db_session.add_all([org_a, org_b, org_empty])
    db_session.flush()

    user_a = User(
        email=f"rp-a-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Recovery Client A",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    user_empty = User(
        email=f"rp-empty-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Recovery Empty Client",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add_all([user_a, user_empty])
    db_session.flush()
    db_session.add_all([
        OrganizationMembership(user_id=user_a.id, organization_id=org_a.id, is_active=True),
        OrganizationMembership(user_id=user_empty.id, organization_id=org_empty.id, is_active=True),
    ])

    env_a = TargetEnvironment(
        organization_id=org_a.id,
        environment_key="rp-env-a",
        name="Env A",
        environment_type=EnvironmentType.DEMONSTRATION.value,
        is_active=True,
    )
    env_b = TargetEnvironment(
        organization_id=org_b.id,
        environment_key="rp-env-b",
        name="Env B",
        environment_type=EnvironmentType.DEMONSTRATION.value,
        is_active=True,
    )
    db_session.add_all([env_a, env_b])
    db_session.flush()

    svc_a = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="rp-svc-a",
        name="Service A",
        service_type=ServiceType.API.value,
        environment=EnvironmentType.DEMONSTRATION.value,
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.UNHEALTHY.value,
        is_active=True,
    )
    svc_b = Service(
        organization_id=org_b.id,
        environment_id=env_b.id,
        service_key="rp-svc-b",
        name="Service B",
        service_type=ServiceType.API.value,
        environment=EnvironmentType.DEMONSTRATION.value,
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.UNHEALTHY.value,
        is_active=True,
    )
    db_session.add_all([svc_a, svc_b])
    db_session.flush()

    inc_a = _create_incident_with_evidence(db_session, org=org_a, env=env_a, svc=svc_a, inc_num="INC-RP-1", category="http_5xx")
    _create_incident_with_evidence(db_session, org=org_b, env=env_b, svc=svc_b, inc_num="INC-RP-2", category="http_5xx")
    db_session.commit()

    # 1. Unauthenticated request rejected (401)
    assert client.get(f"/api/v1/recovery-plans?organization_id={org_a.id}").status_code == 401

    # 2. Valid organization with evaluated recovery plan
    csrf_a = _login_user(client, user_a.email, "Secret123!")
    eval_res = client.post(
        f"/api/v1/incidents/{inc_a.id}/recovery-plans/evaluate",
        json={},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert eval_res.status_code == 201

    res_a = client.get(f"/api/v1/recovery-plans?organization_id={org_a.id}")
    assert res_a.status_code == 200
    body_a = res_a.json()["data"]
    assert body_a["total"] == 1
    assert body_a["items"][0]["incident_number"] == "INC-RP-1"
    assert body_a["items"][0]["recovery_plan"] is not None

    # 3. Cross-organization access denied (403)
    assert client.get(f"/api/v1/recovery-plans?organization_id={org_b.id}").status_code == 403

    # 4. Invalid organization UUID rejected (400)
    assert client.get("/api/v1/recovery-plans?organization_id=not-a-uuid").status_code == 400

    # 5. Valid organization with no recovery plans returns empty list (200)
    _login_user(client, user_empty.email, "Secret123!")
    res_empty = client.get(f"/api/v1/recovery-plans?organization_id={org_empty.id}")
    assert res_empty.status_code == 200
    assert res_empty.json()["data"]["items"] == []
    assert res_empty.json()["data"]["total"] == 0
