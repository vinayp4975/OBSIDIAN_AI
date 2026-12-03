from datetime import datetime, timezone
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.execution.action_registry import validate_action_for_execution
from app.execution.engine import (
    execute_rollback,
    reconcile_interrupted_executions,
    reserve_execution,
    run_execution,
    run_execution_worker_cycle,
)
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import (
    Criticality,
    EnvironmentType,
    EvidenceType,
    ExecutionStatus,
    ExecutionStepStatus,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    PolicyType,
    RiskLevel,
    ServiceType,
    UserRole,
)
from app.models.execution import Execution, ExecutionStep
from app.models.incident import Evidence, Incident
from app.models.integrations import InfrastructureConnection
from app.models.service import Service
from app.recovery.library import ensure_default_runbooks
from app.recovery.planner import evaluate_and_persist_recovery_plan
from app.safety.approval_engine import decide_approval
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


def _seed_stage7(db: Session):
    admin = User(
        email="s7-admin@obsidian.local",
        display_name="S7 Admin",
        role=UserRole.PROJECT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    client_a = User(
        email="s7-client@obsidian.local",
        display_name="S7 Client",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    other_client = User(
        email="s7-other@obsidian.local",
        display_name="S7 Other",
        role=UserRole.CLIENT_ADMIN.value,
        password_hash=hash_password("Secret123!"),
        is_active=True,
    )
    db.add_all([admin, client_a, other_client])
    db.flush()

    org = Organization(name="Org S7", org_key="org-s7")
    org_other = Organization(name="Org S7 Other", org_key="org-s7-other")
    db.add_all([org, org_other])
    db.flush()

    db.add(OrganizationMembership(user_id=client_a.id, organization_id=org.id))
    db.add(OrganizationMembership(user_id=other_client.id, organization_id=org_other.id))

    env_sandbox = TargetEnvironment(
        organization_id=org.id,
        environment_key="env-s7-sandbox",
        name="Sandbox S7",
        environment_type=EnvironmentType.DEVELOPMENT.value,
        is_active=True,
        agent_mode=PolicyType.ASSISTED.value,
    )
    env_prod = TargetEnvironment(
        organization_id=org.id,
        environment_key="env-s7-prod",
        name="Prod S7",
        environment_type=EnvironmentType.PRODUCTION.value,
        is_active=True,
        agent_mode=PolicyType.ASSISTED.value,
    )
    db.add_all([env_sandbox, env_prod])
    db.flush()

    svc = Service(
        organization_id=org.id,
        environment_id=env_sandbox.id,
        service_key="s7-web",
        name="Sandbox Web",
        service_type=ServiceType.APPLICATION.value,
        environment=env_sandbox.environment_key,
        criticality=Criticality.LOW.value,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    svc_prod = Service(
        organization_id=org.id,
        environment_id=env_prod.id,
        service_key="s7-prod-web",
        name="Prod Web",
        service_type=ServiceType.APPLICATION.value,
        environment=env_prod.environment_key,
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.UNREACHABLE.value,
        last_checked_at=datetime.now(timezone.utc),
    )
    db.add_all([svc, svc_prod])
    db.flush()

    conn = InfrastructureConnection(
        organization_id=org.id,
        environment_id=env_sandbox.id,
        name="Sandbox Adapter",
        connection_mode="advanced_connect",
        integration_api_url="http://127.0.0.1:5000/api/v1/dev/test-target/mock-client/manifest",
        status="connected",
        capabilities={"app_restart": True},
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(conn)

    inc = Incident(
        organization_id=org.id,
        environment_id=env_sandbox.id,
        incident_number="INC-7001",
        title="Sandbox Web Down",
        description="503",
        category="availability",
        severity=IncidentSeverity.MEDIUM.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=svc.id,
        priority_score=70,
    )
    inc_prod = Incident(
        organization_id=org.id,
        environment_id=env_prod.id,
        incident_number="INC-7002",
        title="Prod Web Down",
        description="503",
        category="availability",
        severity=IncidentSeverity.CRITICAL.value,
        source=IncidentSource.MONITORING.value,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=svc_prod.id,
        priority_score=95,
    )
    db.add_all([inc, inc_prod])
    db.flush()

    db.add(
        Evidence(
            incident_id=inc.id,
            service_id=svc.id,
            evidence_type=EvidenceType.HEALTH_CHECK.value,
            source="collector",
            content="503",
            observed_at=datetime.now(timezone.utc),
        )
    )
    db.add(
        Evidence(
            incident_id=inc_prod.id,
            service_id=svc_prod.id,
            evidence_type=EvidenceType.HEALTH_CHECK.value,
            source="collector",
            content="503",
            observed_at=datetime.now(timezone.utc),
        )
    )
    db.flush()
    return admin, client_a, other_client, org, env_sandbox, env_prod, svc, conn, inc, inc_prod


@pytest.mark.anyio
async def test_stage7_registry_execution_retries_uncertain_rollback_circuit_and_restart(
    client: TestClient, db_session: Session
):
    ensure_default_runbooks(db_session)
    from app.safety.policy_engine import update_global_policy

    update_global_policy(
        db_session,
        updates={"max_authorizations_per_incident": 10},
        actor_type="operator",
        actor_id="test",
    )
    _, client_a, _, org, env_sandbox, _, svc, conn, inc, inc_prod = _seed_stage7(db_session)
    db_session.commit()

    # 1. Registry rejects unregistered action
    with pytest.raises(AppError) as exc_unreg:
        validate_action_for_execution("rm_rf_slash", service_type="application", validated_capabilities=["app_restart"])
    assert exc_unreg.value.code == "UNREGISTERED_ACTION_KEY"

    # 2. Production execution forbidden even if plan exists
    plan_prod, _ = evaluate_and_persist_recovery_plan(db_session, incident=inc_prod)
    with pytest.raises(AppError) as exc_prod:
        reserve_execution(db_session, recovery_plan=plan_prod)
    assert exc_prod.value.code == "PRODUCTION_EXECUTION_FORBIDDEN"

    # 3. Assisted plan: evaluate -> approve -> reserve -> execute with bounded transient 503 retry -> awaiting_verification
    plan, _ = evaluate_and_persist_recovery_plan(db_session, incident=inc)
    dec, _ = evaluate_safety_gate(db_session, recovery_plan=plan, force=True)
    assert dec.decision == "approval_required"

    from app.core.auth import AuthenticatedUser
    from app.models.recovery import Approval

    app_row = db_session.scalar(select(Approval).where(Approval.recovery_plan_id == plan.id))
    assert app_row is not None

    auth_user = AuthenticatedUser(
        id=client_a.id,
        email=client_a.email,
        display_name=client_a.display_name,
        role=UserRole.CLIENT_ADMIN,
        session_id=client_a.id,
        csrf_token_hash="h",
        organization_ids=(org.id,),
    )
    decide_approval(db_session, approval_id=app_row.id, decision="approve", reason="OK", current_user=auth_user)
    db_session.commit()

    # RBAC: Project Admin & Other Client rejected on /execute
    app = client.app
    c_admin = TestClient(app)
    c_other = TestClient(app)
    csrf_admin = _login(c_admin, "s7-admin@obsidian.local", "Secret123!")
    csrf_other = _login(c_other, "s7-other@obsidian.local", "Secret123!")
    assert c_admin.post(f"/api/v1/recovery-plans/{plan.id}/execute", json={}, headers={"X-CSRF-Token": csrf_admin}).status_code == 403
    assert c_other.post(f"/api/v1/recovery-plans/{plan.id}/execute", json={}, headers={"X-CSRF-Token": csrf_other}).status_code == 403

    # Reserve execution & check idempotency
    exe, created = reserve_execution(db_session, recovery_plan=plan, trigger_source="manual", actor_id=str(client_a.id))
    assert created is True
    exe_dup, created_dup = reserve_execution(db_session, recovery_plan=plan, trigger_source="manual", actor_id=str(client_a.id))
    assert created_dup is False
    assert exe_dup.id == exe.id

    # Controlled transient 503 on first call, 200 on retry
    call_count = {"n": 0}

    def transient_handler(request: httpx.Request) -> httpx.Response:
        call_count["n"] += 1
        if call_count["n"] == 1:
            return httpx.Response(503, json={"error": "temporary overload"})
        return httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "operation_id": "op-123",
                    "status": "succeeded",
                    "pre_action_state": {"mode": "unavailable"},
                    "post_action_state": {"mode": "healthy"},
                    "message": "Restarted",
                },
            },
        )

    await run_execution(db_session, exe, transport=httpx.MockTransport(transient_handler))
    assert exe.status == ExecutionStatus.AWAITING_VERIFICATION.value
    # Incident MUST NOT be resolved solely by action completion!
    db_session.refresh(inc)
    assert inc.status == IncidentStatus.VERIFYING.value
    assert inc.status != IncidentStatus.RESOLVED.value
    assert exe.verification_handoff["awaiting_stage8_verification"] is True

    # 4. Controlled Rollback restores state
    def rollback_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "data": {"operation_id": "rb-1", "status": "succeeded", "message": "Rolled back"}},
        )

    rb_exe = await execute_rollback(
        db_session,
        original_execution=exe,
        actor_type="client_admin",
        actor_id=str(client_a.id),
        transport=httpx.MockTransport(rollback_handler),
    )
    assert rb_exe.status == ExecutionStatus.ROLLED_BACK.value

    # 5. Timeout -> OUTCOME_UNCERTAIN + blocks rollback
    exe2, _ = reserve_execution(
        db_session,
        recovery_plan=plan,
        trigger_source="manual",
        idempotency_key="exec-timeout-test",
    )

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise httpx.ReadTimeout("timed out")
        return httpx.Response(404)

    await run_execution(db_session, exe2, transport=httpx.MockTransport(timeout_handler))
    assert exe2.status == ExecutionStatus.OUTCOME_UNCERTAIN.value
    with pytest.raises(AppError) as exc_rb:
        await execute_rollback(db_session, original_execution=exe2)
    assert exc_rb.value.code == "UNCERTAIN_OUTCOME_NO_ROLLBACK"

    # 6. Restart reconciliation marks dispatched running step uncertain without repeating dispatch
    exe3 = Execution(
        organization_id=org.id,
        environment_id=env_sandbox.id,
        service_id=svc.id,
        incident_id=inc.id,
        recovery_plan_id=plan.id,
        status=ExecutionStatus.RUNNING.value,
        idempotency_key="exec-restart-test",
        is_active=False,
    )
    db_session.add(exe3)
    db_session.flush()
    db_session.add(
        ExecutionStep(
            execution_id=exe3.id,
            step_order=1,
            action_key="restart_application_service",
            status=ExecutionStepStatus.RUNNING.value,
            dispatched=True,
        )
    )
    db_session.flush()
    assert reconcile_interrupted_executions(db_session) >= 1
    db_session.refresh(exe3)
    assert exe3.status == ExecutionStatus.OUTCOME_UNCERTAIN.value

    # 7. Circuit breaker opens after 3 consecutive permanent failures
    def perm_fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "bad request"})

    for idx in range(3):
        ex_f, _ = reserve_execution(
            db_session,
            recovery_plan=plan,
            idempotency_key=f"exec-cb-{idx}",
        )
        await run_execution(db_session, ex_f, transport=httpx.MockTransport(perm_fail_handler))
        assert ex_f.status == ExecutionStatus.FAILED.value

    db_session.refresh(conn)
    assert conn.circuit_state == "open"
    with pytest.raises(AppError) as exc_cb:
        reserve_execution(db_session, recovery_plan=plan, idempotency_key="exec-cb-blocked")
    assert exc_cb.value.code == "CIRCUIT_BREAKER_OPEN"

    # 8. Human takeover blocks execution reservation
    conn.circuit_state = "closed"
    conn.consecutive_failures = 0
    env_sandbox.human_takeover_active = True
    env_sandbox.human_takeover_reason = "Operator lock"
    db_session.flush()
    with pytest.raises(AppError) as exc_to:
        reserve_execution(db_session, recovery_plan=plan, idempotency_key="exec-to-blocked")
    assert exc_to.value.code == "EXECUTION_NOT_AUTHORIZED"
