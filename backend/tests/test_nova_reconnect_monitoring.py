"""Regression tests for NOVA reconnect config refresh, worker collector selection, and UNKNOWN availability."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.analytics.engine import compute_infrastructure_reliability, compute_operational_kpis
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import Criticality, EnvironmentType, HealthStatus, ServiceType, UserRole
from app.models.execution import HealthCheck
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.client_api_collector import ClientApiCollector
from app.monitoring.collectors.http_collector import HttpServiceCollector
from app.monitoring.health_evaluator import evaluate_and_record_health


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


def _setup_client_admin(db_session: Session, client: TestClient) -> tuple[uuid.UUID, dict[str, str]]:
    org = Organization(name="NOVA Test Org", org_key=f"nova-test-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()
    user = User(
        email=f"admin-{uuid.uuid4().hex[:6]}@obsidian.local",
        password_hash=hash_password("StrongPass123!"),
        display_name="Test Admin",
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(OrganizationMembership(organization_id=org.id, user_id=user.id))
    db_session.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200, login_res.text
    csrf_token = login_res.json()["data"]["csrf_token"]
    return org.id, {"X-CSRF-Token": csrf_token}


def _nova_manifest() -> dict:
    return {
        "contract_version": "v1",
        "application_name": "NOVA STORE",
        "environment_type": "demonstration",
        "capabilities": {"service_discovery": True, "health": True, "observations": True},
        "services": [
            {
                "service_key": "nova-storefront",
                "name": "NOVA Storefront",
                "service_type": "application",
                "criticality": "high",
                "health_status": "healthy",
                "health_endpoint": "/health/nova-storefront",
            },
            {
                "service_key": "nova-api",
                "name": "NOVA Application API",
                "service_type": "api",
                "criticality": "high",
                "health_status": "healthy",
                "health_endpoint": "/health/nova-api",
            },
            {
                "service_key": "nova-worker",
                "name": "NOVA Order Processing Worker",
                "service_type": "worker",
                "criticality": "medium",
                "health_status": "healthy",
                "health_endpoint": "/health/nova-worker",
            },
        ],
        "dependencies": [
            {"service_key": "nova-storefront", "depends_on_service_key": "nova-api", "dependency_type": "hard"},
            {"service_key": "nova-storefront", "depends_on_service_key": "nova-worker", "dependency_type": "soft"},
        ],
    }


def test_nova_first_connect_and_reconnect_updates_configs_and_preserves_ids(
    db_session: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "localhost,127.0.0.1,::1,10.0.0.10,10.0.0.20")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    org_id, csrf_headers = _setup_client_admin(db_session, client)

    with patch("app.api.routes.connections._fetch_client_manifest", new=AsyncMock(return_value=_nova_manifest())):
        # 1. First-time NOVA connection
        res1 = client.post(
            "/api/v1/connections/advanced/confirm",
            json={
                "organization_id": str(org_id),
                "application_name": "NOVA STORE",
                "environment_name": "nova-demo",
                "environment_type": "demonstration",
                "website_url": "http://10.0.0.10:5174",
                "integration_api_url": "http://10.0.0.10:8001",
                "connection_credential": "tok-1",
            },
            headers=csrf_headers,
        )
        assert res1.status_code == 201
        conn1_id = res1.json()["data"]["connection"]["id"]

        svcs = db_session.scalars(select(Service).where(Service.organization_id == org_id)).all()
        assert len(svcs) == 3
        svc_ids_before = {s.service_key: s.id for s in svcs}
        worker_svc = next(s for s in svcs if s.service_type == "worker")
        storefront_svc = next(s for s in svcs if s.service_type == "application")

        worker_cfg = db_session.scalar(
            select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == worker_svc.id)
        )
        storefront_cfg = db_session.scalar(
            select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == storefront_svc.id)
        )
        assert worker_cfg is not None and worker_cfg.collector_type == "client_api"
        assert worker_cfg.health_endpoint == "/observations"
        assert storefront_cfg is not None and storefront_cfg.target_url == "http://10.0.0.10:5174"
        assert storefront_cfg.health_endpoint == "/storefront-health"

        # Simulate disconnect disabling configs and add historical health check
        client.patch(f"/api/v1/connections/{conn1_id}", json={"action": "disconnect"}, headers=csrf_headers)
        db_session.refresh(storefront_cfg)
        assert storefront_cfg.is_enabled is False
        db_session.add(
            HealthCheck(
                service_id=storefront_svc.id,
                check_type="http",
                status=HealthStatus.UNREACHABLE.value,
                checked_at=datetime.now(timezone.utc) - timedelta(minutes=10),
            )
        )
        db_session.flush()

        # 2. Reconnect with changed IP
        res2 = client.post(
            "/api/v1/connections/advanced/confirm",
            json={
                "organization_id": str(org_id),
                "application_name": "NOVA STORE",
                "environment_name": "nova-demo",
                "environment_type": "demonstration",
                "website_url": "http://10.0.0.20:5174",
                "integration_api_url": "http://10.0.0.20:8001",
                "connection_credential": "tok-2",
            },
            headers=csrf_headers,
        )
        assert res2.status_code == 201
        conn2_id = res2.json()["data"]["connection"]["id"]

        # 3. Reconnect with same IP (idempotent)
        res3 = client.post(
            "/api/v1/connections/advanced/confirm",
            json={
                "organization_id": str(org_id),
                "application_name": "NOVA STORE",
                "environment_name": "nova-demo",
                "environment_type": "demonstration",
                "website_url": "http://10.0.0.20:5174",
                "integration_api_url": "http://10.0.0.20:8001",
                "connection_credential": "tok-3",
            },
            headers=csrf_headers,
        )
        assert res3.status_code == 201
        conn3_id = res3.json()["data"]["connection"]["id"]
        assert conn3_id != conn2_id

        svcs_after = db_session.scalars(select(Service).where(Service.organization_id == org_id)).all()
        cfgs_after = db_session.scalars(
            select(MonitoringConfiguration).where(MonitoringConfiguration.organization_id == org_id)
        ).all()
        assert len(svcs_after) == 3
        assert len(cfgs_after) == 3
        assert {s.service_key: s.id for s in svcs_after} == svc_ids_before

        db_session.refresh(storefront_svc)
        db_session.refresh(storefront_cfg)
        db_session.refresh(worker_cfg)
        assert (storefront_svc.metadata_json or {}).get("connection_id") == conn3_id
        assert storefront_cfg.target_url == "http://10.0.0.20:5174"
        assert storefront_cfg.health_endpoint == "/storefront-health"
        assert storefront_cfg.is_enabled is True
        assert worker_cfg.target_url == "http://10.0.0.20:8001"
        assert worker_cfg.collector_type == "client_api"
        assert worker_cfg.is_enabled is True

        # Historical health checks preserved
        hcs = db_session.scalars(select(HealthCheck).where(HealthCheck.service_id == storefront_svc.id)).all()
        assert len(hcs) == 1
        assert hcs[0].status == HealthStatus.UNREACHABLE.value


def test_non_nova_worker_retains_worker_collector(
    db_session: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "localhost,127.0.0.1,::1,10.0.0.30")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    org_id, csrf_headers = _setup_client_admin(db_session, client)

    other_manifest = {
        "contract_version": "v1",
        "application_name": "OTHER APP",
        "environment_type": "production",
        "services": [
            {
                "service_key": "bg-worker",
                "name": "Background Worker",
                "service_type": "worker",
                "criticality": "medium",
                "health_status": "unknown",
                "health_endpoint": "/worker/heartbeat",
            }
        ],
        "dependencies": [],
    }
    with patch("app.api.routes.connections._fetch_client_manifest", new=AsyncMock(return_value=other_manifest)):
        res = client.post(
            "/api/v1/connections/advanced/confirm",
            json={
                "organization_id": str(org_id),
                "application_name": "OTHER APP",
                "environment_name": "prod",
                "environment_type": "production",
                "integration_api_url": "http://10.0.0.30:9000",
                "connection_credential": "tok-other",
            },
            headers=csrf_headers,
        )
        assert res.status_code == 201
        cfg = db_session.scalar(
            select(MonitoringConfiguration).where(MonitoringConfiguration.organization_id == org_id)
        )
        assert cfg is not None
        assert cfg.collector_type == "worker"


def test_nova_worker_and_storefront_observations_and_unknown_handling(db_session: Session):
    org = Organization(name="Obs Org", org_key=f"obs-org-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()
    env = TargetEnvironment(
        organization_id=org.id,
        environment_key="nova-demo",
        name="nova-demo",
        environment_type=EnvironmentType.DEMONSTRATION.value,
    )
    db_session.add(env)
    db_session.flush()

    worker_svc = Service(
        organization_id=org.id,
        environment_id=env.id,
        service_key=f"nova-worker-{str(org.id)[:6]}",
        name="NOVA Order Processing Worker",
        service_type=ServiceType.WORKER.value,
        environment="nova-demo",
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.UNKNOWN.value,
        metadata_json={"external_service_key": "nova-worker"},
    )
    store_svc = Service(
        organization_id=org.id,
        environment_id=env.id,
        service_key=f"nova-storefront-{str(org.id)[:6]}",
        name="NOVA Storefront",
        service_type=ServiceType.APPLICATION.value,
        environment="nova-demo",
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.UNREACHABLE.value,
        metadata_json={"external_service_key": "nova-storefront"},
    )
    db_session.add_all([worker_svc, store_svc])
    db_session.flush()

    worker_cfg = MonitoringConfiguration(
        service_id=worker_svc.id,
        organization_id=org.id,
        environment_id=env.id,
        collector_type="client_api",
        target_url="http://10.0.0.20:8001",
        health_endpoint="/observations",
        is_enabled=True,
        is_approved=True,
        recovery_threshold=1,
    )
    store_cfg = MonitoringConfiguration(
        service_id=store_svc.id,
        organization_id=org.id,
        environment_id=env.id,
        collector_type="http",
        target_url="http://10.0.0.20:5174",
        health_endpoint="/storefront-health",
        is_enabled=True,
        is_approved=True,
        recovery_threshold=1,
    )
    db_session.add_all([worker_cfg, store_cfg])
    db_session.flush()

    allowed = {"10.0.0.20"}

    # Healthy worker observation -> real healthy HealthCheck
    def _worker_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"observations": [{"service_key": "nova-worker", "health_status": "healthy", "latency_ms": 42}]},
        )

    async def _run() -> None:
        obs_worker = await ClientApiCollector(db_session).collect(
            worker_svc, worker_cfg, allowed, transport=httpx.MockTransport(_worker_handler)
        )
        assert obs_worker.health_result == HealthStatus.HEALTHY
        evaluate_and_record_health(db_session, worker_svc, worker_cfg, obs_worker)
        assert worker_svc.health_status == HealthStatus.HEALTHY

        # Missing worker observation -> UNKNOWN (not artificially healthy)
        def _missing_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"observations": []})

        obs_missing = await ClientApiCollector(db_session).collect(
            worker_svc, worker_cfg, allowed, transport=httpx.MockTransport(_missing_handler)
        )
        assert obs_missing.health_result == HealthStatus.UNKNOWN

        # Storefront HTTP collector passes bearer token when provided
        seen_auth: list[str] = []

        def _store_handler(request: httpx.Request) -> httpx.Response:
            seen_auth.append(request.headers.get("authorization", ""))
            if request.headers.get("authorization") != "Bearer secret-tok":
                return httpx.Response(401, json={"detail": "Unauthorized"})
            return httpx.Response(200, json={"status": "healthy"})

        real_client = httpx.AsyncClient(transport=httpx.MockTransport(_store_handler))
        with patch("app.monitoring.collectors.http_collector.httpx.AsyncClient", return_value=real_client):
            obs_store = await HttpServiceCollector().collect(
                store_svc, store_cfg, allowed, bearer_token="secret-tok"
            )
        assert seen_auth == ["Bearer secret-tok"]
        assert obs_store.health_result == HealthStatus.HEALTHY
        evaluate_and_record_health(db_session, store_svc, store_cfg, obs_store)
        assert store_svc.health_status == HealthStatus.HEALTHY

    asyncio.run(_run())


def test_availability_excludes_unknown_and_reports_none_when_only_unknown(db_session: Session):
    org = Organization(name="Avail Org", org_key=f"avail-org-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()
    svc_unknown_only = Service(
        organization_id=org.id,
        service_key=f"unk-{uuid.uuid4().hex[:6]}",
        name="Unknown Only Service",
        service_type=ServiceType.WORKER.value,
        environment="demo",
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.HEALTHY.value,
    )
    svc_mixed = Service(
        organization_id=org.id,
        service_key=f"mix-{uuid.uuid4().hex[:6]}",
        name="Mixed Service",
        service_type=ServiceType.WORKER.value,
        environment="demo",
        criticality=Criticality.MEDIUM.value,
        health_status=HealthStatus.HEALTHY.value,
    )
    db_session.add_all([svc_unknown_only, svc_mixed])
    db_session.flush()

    now = datetime.now(timezone.utc)
    for _ in range(3):
        db_session.add(
            HealthCheck(
                service_id=svc_unknown_only.id,
                check_type="process",
                status=HealthStatus.UNKNOWN.value,
                checked_at=now - timedelta(minutes=5),
            )
        )
        db_session.add(
            HealthCheck(
                service_id=svc_mixed.id,
                check_type="client_api",
                status=HealthStatus.UNKNOWN.value,
                checked_at=now - timedelta(minutes=5),
            )
        )
    for _ in range(2):
        db_session.add(
            HealthCheck(
                service_id=svc_mixed.id,
                check_type="client_api",
                status=HealthStatus.HEALTHY.value,
                response_time_ms=100,
                checked_at=now - timedelta(minutes=1),
            )
        )
    db_session.flush()

    rel = compute_infrastructure_reliability(
        db_session,
        org_ids=[org.id],
        env_id=None,
        start_dt=now - timedelta(hours=24),
        end_dt=now + timedelta(minutes=1),
    )
    by_key = {item["service_key"]: item for item in rel["services"]}
    assert by_key[svc_unknown_only.service_key]["observed_availability_pct"] is None
    assert by_key[svc_unknown_only.service_key]["total_observations"] == 3
    assert by_key[svc_mixed.service_key]["observed_availability_pct"] == 100.0
    assert by_key[svc_mixed.service_key]["total_observations"] == 5

    kpis = compute_operational_kpis(
        db_session,
        org_ids=[org.id],
        env_id=None,
        start_dt=now - timedelta(hours=24),
        end_dt=now + timedelta(minutes=1),
    )
    assert kpis["observed_availability"]["value"] == 100.0
