from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import (
    ApprovalStatus,
    Criticality,
    EnvironmentType,
    EvidenceType,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    PolicyType,
    RiskLevel,
    SafetyDecisionType,
    ServiceType,
    UserRole,
)
from app.models.execution import Execution
from app.models.incident import Evidence, Incident
from app.models.integrations import InfrastructureConnection, Notification
from app.models.recovery import Approval, RecoveryPlan
from app.models.service import Service
from app.recovery.library import ensure_default_runbooks
from app.recovery.planner import evaluate_and_persist_recovery_plan
from app.safety.approval_engine import check_stage7_execution_authorization, expire_outdated_approvals
from app.safety.safety_gate import evaluate_safety_gate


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


def _seed_stage6_context(db: Session):
    admin = User(
        email="s6-admin@obsidian.local",
        display_name="S6 Admin",
        role=UserRole.PROJECT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    client_a = User(
        email="s6-client-a@obsidian.local",
        display_name="S6 Client A",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    client_b = User(
        email="s6-client-b@obsidian.local",
        display_name="S6 Client B",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    db.add_all([admin, client_a, client_b])
    db.flush()

    org_a = Organization(name="Org S6 A", org_key="org-s6-a")
    org_b = Organization(name="Org S6 B", org_key="org-s6-b")
    db.add_all([org_a, org_b])
    db.flush()

    db.add(OrganizationMembership(user_id=client_a.id, organization_id=org_a.id))
    db.add(OrganizationMembership(user_id=client_b.id, organization_id=org_b.id))

    env_a = TargetEnvironment(
        organization_id=org_a.id,
        environment_key="env-s6-a",
        name="Staging S6 A",
        environment_type=EnvironmentType.DEVELOPMENT.value,
        is_active=True,
        agent_mode=PolicyType.OBSERVE.value,
    )
    env_quick = TargetEnvironment(
        organization_id=org_b.id,
        environment_key="env-s6-quick",
        name="Quick S6 B",
        environment_type=EnvironmentType.DEVELOPMENT.value,
        is_active=True,
        agent_mode=PolicyType.ASSISTED.value,
    )
    db.add_all([env_a, env_quick])
    db.flush()

    svc_a = Service(
        organization_id=org_a.id,
        environment_id=env_a.id,
        service_key="s6-web-a",
        name="Portal Web A",
        service_type=ServiceType.APPLICATION.value,
        environment=env_a.environment_key,
        criticality=Criticality.LOW.value,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    svc_quick = Service(
        organization_id=org_b.id,
        environment_id=env_quick.id,
        service_key="s6-web-quick",
        name="Quick Portal B",
        service_type=ServiceType.APPLICATION.value,
        environment=env_quick.environment_key,
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    db.add_all([svc_a, svc_quick])
    db.flush()

    db.add(
        InfrastructureConnection(
            organization_id=org_a.id,
            environment_id=env_a.id,
            name="Adv Conn A",
            connection_mode="advanced_connect",
            status="connected",
            capabilities={"app_restart": True},
            last_verified_at=datetime.now(timezone.utc),
        )
    )
    db.add(
        InfrastructureConnection(
            organization_id=org_b.id,
            environment_id=env_quick.id,
            name="Quick Conn B",
            connection_mode="quick_connect",
            website_url="http://127.0.0.1:5000/api/v1/dev/test-target/health",
            status="connected",
            capabilities={},
            last_verified_at=datetime.now(timezone.utc),
        )
    )

    inc_a = Incident(
        organization_id=org_a.id,
        environment_id=env_a.id,
        incident_number="INC-6001",
        title="Web Portal Down",
        description="HTTP 503",
        category="availability",
        severity=IncidentSeverity.HIGH.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=svc_a.id,
        priority_score=80,
    )
    inc_quick = Incident(
        organization_id=org_b.id,
        environment_id=env_quick.id,
        incident_number="INC-6002",
        title="Quick Connect Down",
        description="HTTP 503",
        category="availability",
        severity=IncidentSeverity.HIGH.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=svc_quick.id,
        priority_score=75,
    )
    db.add_all([inc_a, inc_quick])
    db.flush()

    ev_a = Evidence(
        incident_id=inc_a.id,
        service_id=svc_a.id,
        evidence_type=EvidenceType.HEALTH_CHECK.value,
        source="collector",
        content="503 Service Unavailable",
        observed_at=datetime.now(timezone.utc),
    )
    ev_quick = Evidence(
        incident_id=inc_quick.id,
        service_id=svc_quick.id,
        evidence_type=EvidenceType.HEALTH_CHECK.value,
        source="collector",
        content="503 Service Unavailable",
        observed_at=datetime.now(timezone.utc),
    )
    db.add_all([ev_a, ev_quick])
    db.flush()
    return admin, client_a, client_b, org_a, org_b, env_a, env_quick, svc_a, inc_a, inc_quick, ev_a


def test_stage6_safety_gate_modes_approvals_policies_and_controls(client: TestClient, db_session: Session):
    runbooks = ensure_default_runbooks(db_session)
    web_rb = next(r for r in runbooks if r.runbook_key == "web-app-availability-recovery")
    _, _, _, org_a, org_b, env_a, _, _, inc_a, inc_quick, ev_a = _seed_stage6_context(db_session)
    db_session.commit()

    # 1. Observe mode -> OBSERVE_ONLY
    plan_a, _ = evaluate_and_persist_recovery_plan(db_session, incident=inc_a)
    dec_obs, _ = evaluate_safety_gate(db_session, recovery_plan=plan_a, force=True)
    assert dec_obs.decision == SafetyDecisionType.OBSERVE_ONLY.value

    # 2. Quick Connect with mutating runbook -> BLOCKED regardless of mode
    plan_q, _ = evaluate_and_persist_recovery_plan(db_session, incident=inc_quick, selected_runbook_id=web_rb.id)
    dec_q, _ = evaluate_safety_gate(db_session, recovery_plan=plan_q, force=True)
    assert dec_q.decision == SafetyDecisionType.BLOCKED.value
    assert any(c["code"] == "QUICK_CONNECT_READ_ONLY" for c in dec_q.decision_data["failed_checks"])

    # 3. Switch env_a to Assisted Mode via API -> APPROVAL_REQUIRED + pending Approval created
    app = client.app
    client_a = TestClient(app)
    client_b = TestClient(app)
    client_admin = TestClient(app)

    csrf_a = _login(client_a, "s6-client-a@obsidian.local", "Secret123!")
    mode_res = client_a.post(
        "/api/v1/agent-control/mode",
        json={"environment_id": str(env_a.id), "agent_mode": "assisted"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert mode_res.status_code == 200
    assert mode_res.json()["data"]["agent_mode"] == "assisted"

    eval_res = client_a.post(
        f"/api/v1/recovery-plans/{plan_a.id}/safety-evaluate",
        headers={"X-CSRF-Token": csrf_a},
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["data"]["safety_decision"]["decision"] == "approval_required"

    # Pending approval exists & Stage 7 contract returns unauthorized before approval
    pre_auth = check_stage7_execution_authorization(db_session, recovery_plan_id=plan_a.id)
    assert pre_auth["authorized"] is False

    app_list = client_a.get("/api/v1/approvals?status=pending")
    assert app_list.status_code == 200
    assert app_list.json()["data"]["total"] == 1
    approval_id = app_list.json()["data"]["items"][0]["id"]

    # Cross-org approval attempt denied
    csrf_b = _login(client_b, "s6-client-b@obsidian.local", "Secret123!")
    cross_decide = client_b.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": csrf_b},
    )
    assert cross_decide.status_code == 403

    # Project Admin cannot bypass customer approval
    csrf_admin = _login(client_admin, "s6-admin@obsidian.local", "Secret123!")
    admin_decide = client_admin.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert admin_decide.status_code == 403

    # Client Admin A approves exact plan revision -> AUTHORIZED_FOR_FUTURE_EXECUTION (no Execution created!)
    ok_decide = client_a.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "approve", "reason": "Verified maintenance window"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert ok_decide.status_code == 200, ok_decide.text
    assert ok_decide.json()["data"]["approval"]["status"] == "approved"
    assert ok_decide.json()["data"]["safety_decision"]["decision"] == "authorized_for_future_execution"
    assert db_session.scalar(select(Execution)) is None

    # Duplicate decision returns 409
    dup_decide = client_a.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert dup_decide.status_code == 409

    # Stage 7 authorization contract returns authorized=True
    post_auth = check_stage7_execution_authorization(db_session, recovery_plan_id=plan_a.id)
    assert post_auth["authorized"] is True

    # 4. Human takeover blocks authorization
    to_res = client_a.post(
        "/api/v1/agent-control/takeover",
        json={"environment_id": str(env_a.id), "reason": "Operator debugging"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert to_res.status_code == 200
    assert check_stage7_execution_authorization(db_session, recovery_plan_id=plan_a.id)["authorized"] is False

    # Release takeover
    rel_res = client_a.post(
        "/api/v1/agent-control/release",
        json={"environment_id": str(env_a.id)},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert rel_res.status_code == 200
    assert check_stage7_execution_authorization(db_session, recovery_plan_id=plan_a.id)["authorized"] is True

    # 5. Global automation pause blocks authorization
    pause_res = client_admin.post(
        "/api/v1/agent-control/pause",
        json={"scope": "global", "reason": "Platform freeze"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert pause_res.status_code == 200
    assert check_stage7_execution_authorization(db_session, recovery_plan_id=plan_a.id)["authorized"] is False
    client_admin.post(
        "/api/v1/agent-control/resume",
        json={"scope": "global"},
        headers={"X-CSRF-Token": csrf_admin},
    )

    # 6. Client cannot weaken global policy
    weaker_res = client_a.put(
        "/api/v1/policies/organization",
        json={"organization_id": str(org_a.id), "max_automation_risk": "critical"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert weaker_res.status_code == 422

    # 7. Tampered content_hash -> BLOCKED
    saved_hash = plan_a.content_hash
    plan_a.content_hash = "0" * 64
    db_session.flush()
    dec_tamper, _ = evaluate_safety_gate(db_session, recovery_plan=plan_a, force=True)
    assert dec_tamper.decision == SafetyDecisionType.BLOCKED.value
    assert any(c["code"] == "PLAN_HASH_INVALID" for c in dec_tamper.decision_data["failed_checks"])
    plan_a.content_hash = saved_hash
    db_session.flush()

    # 8. Stale critical evidence -> BLOCKED
    ev_a.observed_at = datetime.now(timezone.utc) - timedelta(hours=3)
    ev_a.collected_at = datetime.now(timezone.utc) - timedelta(hours=3)
    db_session.flush()
    dec_stale, _ = evaluate_safety_gate(db_session, recovery_plan=plan_a, force=True)
    assert dec_stale.decision == SafetyDecisionType.BLOCKED.value
    assert any(c["code"] == "EVIDENCE_STALE" for c in dec_stale.decision_data["failed_checks"])
    ev_a.observed_at = datetime.now(timezone.utc)
    db_session.flush()

    # 9. Autonomous mode: low-risk eligible vs medium-risk requires approval
    client_a.post(
        "/api/v1/agent-control/mode",
        json={"environment_id": str(env_a.id), "agent_mode": "autonomous"},
        headers={"X-CSRF-Token": csrf_a},
    )
    plan_a.risk_level = RiskLevel.LOW.value
    db_session.flush()
    dec_auto_low, _ = evaluate_safety_gate(db_session, recovery_plan=plan_a, force=True)
    assert dec_auto_low.decision == SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value

    plan_a.risk_level = RiskLevel.HIGH.value
    db_session.flush()
    # Expire old approval and check high-risk under Autonomous still requires approval
    app_row = db_session.get(Approval, approval_id)
    app_row.status = ApprovalStatus.EXPIRED.value
    db_session.flush()
    dec_auto_high, _ = evaluate_safety_gate(db_session, recovery_plan=plan_a, force=True)
    assert dec_auto_high.decision == SafetyDecisionType.APPROVAL_REQUIRED.value

    # 10. Approval expiration check
    pending_app = db_session.scalar(
        select(Approval).where(Approval.recovery_plan_id == plan_a.id, Approval.status == ApprovalStatus.PENDING.value)
    )
    assert pending_app is not None
    pending_app.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.flush()
    assert expire_outdated_approvals(db_session) >= 1
    db_session.refresh(pending_app)
    assert pending_app.status == ApprovalStatus.EXPIRED.value

    # 11. Plan revision invalidates old approvals
    plan_v2, created_v2 = evaluate_and_persist_recovery_plan(db_session, incident=inc_a, force=True)
    assert created_v2 is True
    assert plan_v2.plan_revision == 2
    notifs = db_session.scalars(select(Notification).where(Notification.organization_id == org_a.id)).all()
    assert len(notifs) >= 1
