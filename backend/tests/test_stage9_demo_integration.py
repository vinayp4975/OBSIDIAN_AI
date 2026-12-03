"""Stage 9 End-to-End Integration Tests: OBSIDIAN AI <-> NOVA STORE (two independent processes)."""

import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
import psycopg
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.detection.detection_engine import evaluate_detection_rules
from app.execution.engine import reserve_execution, run_execution_worker_cycle
from app.investigation.engine import queue_investigation, run_investigation
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, User
from app.models.enums import HealthStatus, IncidentStatus, PolicyType, UserRole, VerificationStatus
from app.models.execution import HealthCheck
from app.models.incident import Incident
from app.models.monitoring import MonitoringConfiguration
from app.models.recovery import AgentPolicy, Approval
from app.models.service import Service
from app.monitoring.collectors.client_api_collector import ClientApiCollector
from app.monitoring.health_evaluator import evaluate_and_record_health
from app.monitoring.metrics_processor import record_observation_metrics
from app.recovery.planner import evaluate_and_persist_recovery_plan
from app.verification.verification_engine import evaluate_verification, start_or_get_verification

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEMO_ROOT = Path(os.environ.get("NOVA_STORE_DIR") or (_REPO_ROOT.parent / "DEMO TEST - [NOVA STORE]"))


def _nova_env() -> dict[str, str]:
    env_vals = dotenv_values(_DEMO_ROOT / ".env")
    return {
        "NOVA_DATABASE_URL": env_vals.get(
            "NOVA_DATABASE_URL",
            "postgresql+psycopg://obsidian_user:obsidian_dev_pass@127.0.0.1:5433/nova_store",
        ),
        "NOVA_INTEGRATION_MONITORING_TOKEN": env_vals.get(
            "NOVA_INTEGRATION_MONITORING_TOKEN", "nova_mon_local_dev_token"
        ),
        "NOVA_INTEGRATION_RECOVERY_TOKEN": env_vals.get(
            "NOVA_INTEGRATION_RECOVERY_TOKEN", "nova_rec_local_dev_token"
        ),
        "NOVA_SIMULATOR_TOKEN": env_vals.get("NOVA_SIMULATOR_TOKEN", "nova_sim_local_dev_token"),
    }


def _reset_nova_sandbox_db(nova_db_url: str) -> None:
    pg_url = nova_db_url.replace("+psycopg", "")
    with psycopg.connect(pg_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE nova_sandbox_state
                SET active_scenario = NULL,
                    scenario_started_at = NULL,
                    scenario_expires_at = NULL,
                    storefront_unavailable = FALSE,
                    api_unavailable = FALSE,
                    db_unavailable = FALSE,
                    worker_unavailable = FALSE,
                    latency_ms = 0,
                    synthetic_cpu_percent = NULL,
                    synthetic_memory_percent = NULL,
                    false_recovery_mode = FALSE,
                    partial_recovery_mode = FALSE
                WHERE id = 1
                """
            )


@pytest.fixture(scope="module")
def nova_integration_server():
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    nenv = _nova_env()
    _reset_nova_sandbox_db(nenv["NOVA_DATABASE_URL"])
    port = 8011
    proc_env = os.environ.copy()
    proc_env.update(nenv)
    proc_env["NOVA_INTEGRATION_PORT"] = str(port)
    proc_env["OBSIDIAN_INGEST_KEY"] = ""
    proc = subprocess.Popen(
        [sys.executable, str(_DEMO_ROOT / "integration" / "main.py")],
        cwd=str(_DEMO_ROOT),
        env=proc_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        ready = False
        last_info = ""
        for _ in range(30):
            try:
                r = httpx.get(
                    f"{base_url}/manifest",
                    headers={"Authorization": f"Bearer {nenv['NOVA_INTEGRATION_MONITORING_TOKEN']}"},
                    timeout=1.0,
                )
                last_info = f"status={r.status_code} body={r.text[:200]}"
                if r.status_code == 200:
                    ready = True
                    break
            except Exception as exc:
                last_info = str(exc)
            time.sleep(0.25)
        if not ready:
            proc.terminate()
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"NOVA STORE integration failed: {last_info} | stderr={err.decode(errors='ignore')[:400]}")
        yield base_url, nenv
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        _reset_nova_sandbox_db(nenv["NOVA_DATABASE_URL"])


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


@pytest.mark.anyio
async def test_stage9_full_obsidian_nova_store_lifecycle(client, db_session, nova_integration_server):
    nova_url, nenv = nova_integration_server
    settings = get_settings()

    # 1. Create NOVA STORE organization & Client Admin
    org = Organization(name="NOVA STORE Corp", org_key=f"nova-store-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()

    client_user = User(
        email=f"ops-{uuid.uuid4().hex[:6]}@novastore.example",
        display_name="Nova Ops",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add(client_user)
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=client_user.id, organization_id=org.id))
    db_session.commit()

    login_res = client.post("/api/v1/auth/login", json={"email": client_user.email, "password": "Secret123!"})
    assert login_res.status_code == 200, login_res.text
    csrf_headers = {"X-CSRF-Token": login_res.json()["data"]["csrf_token"]}

    try:
        # 2. Advanced Connect discovery & confirmation with separated credentials
        adv_payload = {
            "organization_id": str(org.id),
            "application_name": "NOVA STORE",
            "website_url": "http://127.0.0.1:5174",
            "integration_api_url": nova_url,
            "connection_credential": nenv["NOVA_INTEGRATION_MONITORING_TOKEN"],
            "recovery_credential": nenv["NOVA_INTEGRATION_RECOVERY_TOKEN"],
            "simulator_credential": nenv["NOVA_SIMULATOR_TOKEN"],
            "environment_name": "nova-sandbox",
            "environment_type": "demonstration",
        }
        test_res = client.post("/api/v1/connections/advanced/test", json=adv_payload, headers=csrf_headers)
        assert test_res.status_code == 200
        assert len(test_res.json()["data"]["discovered_services"]) == 4
        assert len(test_res.json()["data"]["discovered_dependencies"]) == 4

        conf_res = client.post("/api/v1/connections/advanced/confirm", json=adv_payload, headers=csrf_headers)
        assert conf_res.status_code == 201
        conn_id = conf_res.json()["data"]["connection"]["id"]
        ingest_key = conf_res.json()["data"]["inbound_ingestion_key"]

        # 3. Verify simulator status
        sim_status = client.get("/api/v1/simulator/status", params={"organization_id": str(org.id)})
        assert sim_status.status_code == 200
        assert sim_status.json()["data"]["connected"] is True

        # 4. Activate Scenario B (api_unavailable) via Simulator API
        act_res = client.post(
            "/api/v1/simulator/activate",
            json={"connection_id": conn_id, "scenario_id": "api_unavailable", "duration_seconds": 300},
            headers=csrf_headers,
        )
        assert act_res.status_code == 200

        # 5. Multi-source ingestion (Webhook + ClientApiCollector) -> single deduplicated incident
        wh_res = client.post(
            "/api/v1/ingest/webhook",
            headers={"X-Obsidian-Integration-Key": ingest_key},
            json={
                "event_id": f"wh-{uuid.uuid4().hex[:8]}",
                "service_key": "nova-api",
                "event_type": "service_unavailable",
                "severity": "critical",
                "message": "NOVA Application API returned HTTP 503",
            },
        )
        assert wh_res.status_code == 202

        nova_api_svc = db_session.query(Service).filter(
            Service.organization_id == org.id, Service.name == "NOVA Application API"
        ).first()
        assert nova_api_svc is not None
        nova_api_cfg = db_session.query(MonitoringConfiguration).filter(
            MonitoringConfiguration.service_id == nova_api_svc.id
        ).first()
        assert nova_api_cfg is not None
        assert nova_api_cfg.collector_type == "client_api"

        for _ in range(max(1, nova_api_cfg.failure_threshold)):
            obs = await ClientApiCollector(db_session).collect(
                nova_api_svc, nova_api_cfg, settings.get_allowed_monitoring_hosts()
            )
            assert obs.health_result == HealthStatus.UNHEALTHY
            evaluate_and_record_health(db_session, nova_api_svc, nova_api_cfg, obs)
            record_observation_metrics(db_session, nova_api_svc, obs)
            evaluate_detection_rules(db_session, nova_api_svc, nova_api_cfg, obs)
        db_session.commit()

        active_incidents = db_session.query(Incident).filter(
            Incident.organization_id == org.id,
            Incident.primary_service_id == nova_api_svc.id,
            Incident.status != IncidentStatus.RESOLVED.value,
        ).all()
        assert len(active_incidents) == 1
        inc = active_incidents[0]

        # 6. Run Investigation + deterministic recovery planning
        inv, _ = queue_investigation(db_session, inc, actor_type="system", actor_id="test")
        await run_investigation(db_session, inv)
        db_session.commit()
        plan, _ = evaluate_and_persist_recovery_plan(db_session, incident=inc)
        db_session.commit()
        assert plan is not None

        # 7. Assisted mode Safety Gate -> Approval -> Controlled Execution on NOVA STORE
        mode_res = client.post(
            "/api/v1/agent-control/mode",
            json={
                "organization_id": str(org.id),
                "environment_id": str(inc.environment_id),
                "agent_mode": "assisted",
            },
            headers=csrf_headers,
        )
        assert mode_res.status_code == 200, mode_res.text

        from app.models.recovery import Runbook, SafetyDecision

        api_rb = db_session.query(Runbook).filter(Runbook.runbook_key == "api-service-recovery").first()
        assert api_rb is not None
        plan, _ = evaluate_and_persist_recovery_plan(
            db_session, incident=inc, selected_runbook_id=api_rb.id, force=True
        )
        db_session.commit()

        eval_res = client.post(
            f"/api/v1/recovery-plans/{plan.id}/safety-evaluate",
            headers=csrf_headers,
        )
        assert eval_res.status_code == 200, eval_res.text
        db_session.expire_all()

        sdec = db_session.query(SafetyDecision).filter(
            SafetyDecision.recovery_plan_id == plan.id, SafetyDecision.is_active.is_(True)
        ).first()
        approval = db_session.query(Approval).filter(
            Approval.recovery_plan_id == plan.id, Approval.status == "pending"
        ).first()
        assert approval is not None, f"No pending approval; eval_res={eval_res.json()}, safety_decision={sdec.decision if sdec else None}"
        dec_res = client.post(
            f"/api/v1/approvals/{approval.id}/decide",
            json={"decision": "approve", "reason": "Approved NOVA STORE sandbox recovery"},
            headers=csrf_headers,
        )
        assert dec_res.status_code == 200, dec_res.text
        reserve_execution(
            db_session,
            recovery_plan=plan,
            trigger_source="assisted_approval",
            actor_type="user",
            actor_id=str(client_user.id),
        )
        db_session.commit()
        exec_res = await run_execution_worker_cycle(db_session)
        db_session.commit()
        assert exec_res["executed"] >= 1

        # 8. Independent verification: poll ClientApiCollector 3 times -> verified resolution
        ver, _ = start_or_get_verification(db_session, incident=inc)
        for _ in range(3):
            fresh_obs = await ClientApiCollector(db_session).collect(
                nova_api_svc, nova_api_cfg, settings.get_allowed_monitoring_hosts()
            )
            assert fresh_obs.health_result == HealthStatus.HEALTHY
            evaluate_and_record_health(db_session, nova_api_svc, nova_api_cfg, fresh_obs)
            db_session.flush()
            evaluate_verification(db_session, verification=ver)

        assert ver.verification_status == VerificationStatus.VERIFIED.value
        db_session.refresh(inc)
        assert inc.status == IncidentStatus.RESOLVED.value

        # 9. Simulator reset preserves historical OBSIDIAN incident
        reset_res = client.post("/api/v1/simulator/reset", json={"connection_id": conn_id}, headers=csrf_headers)
        assert reset_res.status_code == 200
        assert db_session.get(Incident, inc.id) is not None
    finally:
        client.app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_stage9_acceptance_scenarios_false_partial_recurrence_rollback_and_rbac(
    client, db_session, nova_integration_server
):
    nova_url, nenv = nova_integration_server
    settings = get_settings()

    org = Organization(name="NOVA Acceptance Org", org_key=f"nova-acc-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()
    user = User(
        email=f"acc-{uuid.uuid4().hex[:6]}@novastore.example",
        display_name="Acceptance Admin",
        password_hash=hash_password("Secret123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=user.id, organization_id=org.id))
    db_session.commit()

    login_res = client.post("/api/v1/auth/login", json={"email": user.email, "password": "Secret123!"})
    assert login_res.status_code == 200
    csrf_headers = {"X-CSRF-Token": login_res.json()["data"]["csrf_token"]}

    # 1. Production environment must reject simulator activation
    prod_org = Organization(name="NOVA Prod Org", org_key=f"nova-prod-{uuid.uuid4().hex[:6]}")
    db_session.add(prod_org)
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=user.id, organization_id=prod_org.id))
    db_session.commit()

    prod_conf = client.post(
        "/api/v1/connections/advanced/confirm",
        json={
            "organization_id": str(prod_org.id),
            "application_name": "NOVA PROD",
            "website_url": "http://127.0.0.1:5174",
            "integration_api_url": nova_url,
            "connection_credential": nenv["NOVA_INTEGRATION_MONITORING_TOKEN"],
            "simulator_credential": nenv["NOVA_SIMULATOR_TOKEN"],
            "environment_name": "prod-env",
            "environment_type": "production",
        },
        headers=csrf_headers,
    )
    assert prod_conf.status_code == 201
    prod_conn_id = prod_conf.json()["data"]["connection"]["id"]
    prod_sim = client.post(
        "/api/v1/simulator/activate",
        json={"connection_id": prod_conn_id, "scenario_id": "api_unavailable"},
        headers=csrf_headers,
    )
    assert prod_sim.status_code == 403

    # 2. Connect demonstration sandbox
    demo_conf = client.post(
        "/api/v1/connections/advanced/confirm",
        json={
            "organization_id": str(org.id),
            "application_name": "NOVA STORE",
            "website_url": "http://127.0.0.1:5174",
            "integration_api_url": nova_url,
            "connection_credential": nenv["NOVA_INTEGRATION_MONITORING_TOKEN"],
            "recovery_credential": nenv["NOVA_INTEGRATION_RECOVERY_TOKEN"],
            "simulator_credential": nenv["NOVA_SIMULATOR_TOKEN"],
            "environment_name": "demo-acc",
            "environment_type": "demonstration",
        },
        headers=csrf_headers,
    )
    assert demo_conf.status_code == 201
    demo_conn_id = demo_conf.json()["data"]["connection"]["id"]

    nova_api_svc = (
        db_session.query(Service)
        .filter(Service.organization_id == org.id, Service.name == "NOVA Application API")
        .order_by(Service.created_at.desc())
        .first()
    )
    nova_api_cfg = db_session.query(MonitoringConfiguration).filter(
        MonitoringConfiguration.service_id == nova_api_svc.id
    ).first()

    # 3. Scenario H: False Recovery -> ClientApiCollector continues seeing UNHEALTHY -> Verification FAILED
    assert (
        client.post(
            "/api/v1/simulator/activate",
            json={"connection_id": demo_conn_id, "scenario_id": "false_recovery"},
            headers=csrf_headers,
        ).status_code
        == 200
    )
    for _ in range(max(1, nova_api_cfg.failure_threshold)):
        obs = await ClientApiCollector(db_session).collect(
            nova_api_svc, nova_api_cfg, settings.get_allowed_monitoring_hosts()
        )
        evaluate_and_record_health(db_session, nova_api_svc, nova_api_cfg, obs)
        evaluate_detection_rules(db_session, nova_api_svc, nova_api_cfg, obs)
    db_session.commit()

    inc = db_session.query(Incident).filter(
        Incident.organization_id == org.id,
        Incident.primary_service_id == nova_api_svc.id,
        Incident.status != IncidentStatus.RESOLVED.value,
    ).first()
    assert inc is not None

    ver, _ = start_or_get_verification(db_session, incident=inc)
    # Even after false recovery action on NOVA STORE, underlying API remains unhealthy
    httpx.post(
        f"{nova_url}/recover",
        headers={"Authorization": f"Bearer {nenv['NOVA_INTEGRATION_RECOVERY_TOKEN']}"},
        json={
            "action_key": "restart_api_service",
            "service_key": "nova-api",
            "execution_id": "exec-false",
            "idempotency_key": f"idem-false-{uuid.uuid4().hex[:6]}",
        },
        timeout=5.0,
    )
    for _ in range(2):
        obs_after = await ClientApiCollector(db_session).collect(
            nova_api_svc, nova_api_cfg, settings.get_allowed_monitoring_hosts()
        )
        assert obs_after.health_result == HealthStatus.UNHEALTHY
        evaluate_and_record_health(db_session, nova_api_svc, nova_api_cfg, obs_after)
        evaluate_verification(db_session, verification=ver)
    assert ver.verification_status == VerificationStatus.FAILED.value
    db_session.refresh(inc)
    assert inc.status != IncidentStatus.RESOLVED.value

    # 4. Scenario E: Synthetic resource pressure -> tagged synthetic_sandbox_telemetry=True
    assert (
        client.post(
            "/api/v1/simulator/activate",
            json={"connection_id": demo_conn_id, "scenario_id": "synthetic_resource_pressure"},
            headers=csrf_headers,
        ).status_code
        == 200
    )
    syn_obs = await ClientApiCollector(db_session).collect(
        nova_api_svc, nova_api_cfg, settings.get_allowed_monitoring_hosts()
    )
    assert syn_obs.details.get("synthetic_sandbox_telemetry", {}).get("cpu_utilization") is True

    # Reset cleanly
    assert client.post("/api/v1/simulator/reset", json={"connection_id": demo_conn_id}, headers=csrf_headers).status_code == 200
