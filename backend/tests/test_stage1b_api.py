import uuid
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.core.security import hash_password, login_rate_limiter
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import User
from app.models.enums import UserRole
from app.services.audit_service import sanitize_event_data


@pytest.fixture()
def db_session():
    engine = get_engine()
    assert engine is not None, "PostgreSQL engine must be configured for Stage 1B integration tests"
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
def api_client(db_session: Session):
    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture()
def operator_headers(api_client: TestClient, db_session: Session) -> dict[str, str]:
    login_rate_limiter.clear_all()
    admin = User(
        email=f"stage1b-admin-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Stage 1B Test Admin",
        password_hash=hash_password("TestAdminPass123!"),
        role=UserRole.PROJECT_ADMIN.value,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()

    login_res = api_client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "TestAdminPass123!"},
    )
    assert login_res.status_code == 200
    csrf_token = login_res.json()["data"]["csrf_token"]
    return {"X-CSRF-Token": csrf_token}


def test_mutation_requires_session_and_rejects_legacy_operator_token(api_client: TestClient):
    res = api_client.post(
        "/api/v1/services",
        json={"service_key": "unauth-svc", "name": "Unauthorized Service"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"

    legacy_res = api_client.post(
        "/api/v1/services",
        headers={"X-Operator-Token": "any-legacy-token"},
        json={"service_key": "unauth-svc", "name": "Unauthorized Service"},
    )
    assert legacy_res.status_code == 401


def test_mass_assignment_and_invalid_foreign_keys_rejected(
    api_client: TestClient,
    operator_headers: dict[str, str],
):
    extra_svc = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={"service_key": "mass-assign", "name": "Test", "health_status": "healthy", "is_seed": True},
    )
    assert extra_svc.status_code == 400
    assert extra_svc.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_fk = api_client.post(
        "/api/v1/incidents",
        headers=operator_headers,
        json={
            "title": "Missing service FK",
            "primary_service_id": str(uuid.uuid4()),
        },
    )
    assert missing_fk.status_code == 404
    assert missing_fk.json()["error"]["code"] == "SERVICE_NOT_FOUND"

    bad_limit = api_client.get("/api/v1/incidents?limit=101")
    assert bad_limit.status_code == 400


def test_service_lifecycle_dependencies_and_topology(
    api_client: TestClient,
    operator_headers: dict[str, str],
):
    res_a = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={
            "service_key": f"svc-a-{uuid.uuid4().hex[:6]}",
            "name": "Auth Gateway",
            "service_type": "gateway",
            "criticality": "high",
        },
    )
    assert res_a.status_code == 201
    svc_a = res_a.json()["data"]
    assert svc_a["health_status"] == "unknown"

    res_b = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={
            "service_key": f"svc-b-{uuid.uuid4().hex[:6]}",
            "name": "User DB",
            "service_type": "database",
            "criticality": "critical",
        },
    )
    assert res_b.status_code == 201
    svc_b = res_b.json()["data"]

    # Duplicate service_key rejected
    dup_res = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={"service_key": svc_a["service_key"], "name": "Duplicate"},
    )
    assert dup_res.status_code == 409

    # Self-dependency rejected
    self_dep = api_client.post(
        f"/api/v1/services/{svc_a['id']}/dependencies",
        headers=operator_headers,
        json={"depends_on_service_id": svc_a["id"]},
    )
    assert self_dep.status_code == 400
    assert self_dep.json()["error"]["code"] == "SELF_DEPENDENCY_NOT_ALLOWED"

    # Valid dependency
    dep_res = api_client.post(
        f"/api/v1/services/{svc_a['id']}/dependencies",
        headers=operator_headers,
        json={"depends_on_service_id": svc_b["id"], "dependency_type": "hard"},
    )
    assert dep_res.status_code == 201

    # Duplicate dependency rejected
    dup_dep = api_client.post(
        f"/api/v1/services/{svc_a['id']}/dependencies",
        headers=operator_headers,
        json={"depends_on_service_id": svc_b["id"]},
    )
    assert dup_dep.status_code == 409

    # Topology & filtering
    topo = api_client.get("/api/v1/topology")
    assert topo.status_code == 200
    topo_ids = {item["id"] for item in topo.json()["data"]["services"]}
    assert svc_a["id"] in topo_ids and svc_b["id"] in topo_ids

    filtered = api_client.get("/api/v1/services?service_type=database")
    assert filtered.status_code == 200
    assert all(item["service_type"] == "database" for item in filtered.json()["data"]["items"])


def test_incident_creation_lifecycle_evidence_and_audit(
    api_client: TestClient,
    operator_headers: dict[str, str],
):
    svc_res = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={"service_key": f"svc-inc-{uuid.uuid4().hex[:6]}", "name": "Billing API"},
    )
    svc_id = svc_res.json()["data"]["id"]

    inc_res = api_client.post(
        "/api/v1/incidents",
        headers=operator_headers,
        json={
            "title": "Elevated 502 errors on Billing API",
            "severity": "critical",
            "source": "manual",
            "primary_service_id": svc_id,
        },
    )
    assert inc_res.status_code == 201
    inc = inc_res.json()["data"]
    assert inc["incident_number"].startswith("INC-")
    assert inc["status"] == "detected"

    # Invalid UUID rejected
    bad_uuid = api_client.get("/api/v1/incidents/not-a-uuid")
    assert bad_uuid.status_code == 400

    # Invalid severity rejected
    bad_sev = api_client.post(
        "/api/v1/incidents",
        headers=operator_headers,
        json={"title": "Invalid severity", "severity": "catastrophic"},
    )
    assert bad_sev.status_code == 400

    # Unauthorized direct transition to resolved rejected
    bad_trans = api_client.patch(
        f"/api/v1/incidents/{inc['id']}",
        headers=operator_headers,
        json={"status": "resolved"},
    )
    assert bad_trans.status_code == 422
    assert bad_trans.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Valid Stage 1B transition: detected -> investigating
    good_trans = api_client.patch(
        f"/api/v1/incidents/{inc['id']}",
        headers=operator_headers,
        json={"status": "investigating", "category": "availability"},
    )
    assert good_trans.status_code == 200
    assert good_trans.json()["data"]["status"] == "investigating"

    # Evidence creation & retrieval
    ev_res = api_client.post(
        f"/api/v1/incidents/{inc['id']}/evidence",
        headers=operator_headers,
        json={
            "service_id": svc_id,
            "evidence_type": "log",
            "source": "nginx-ingress",
            "content": "upstream prematurely closed connection",
            "observed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert ev_res.status_code == 201

    events_res = api_client.get(f"/api/v1/incidents/{inc['id']}/events")
    assert events_res.status_code == 200
    event_types = [e["event_type"] for e in events_res.json()["data"]["items"]]
    assert event_types == ["incident_created", "status_changed", "evidence_collected"]

    # Read-only audit listing & mutation rejection
    audit_res = api_client.get(f"/api/v1/audit/events?incident_id={inc['id']}")
    assert audit_res.status_code == 200
    assert audit_res.json()["data"]["total"] >= 3

    audit_post = api_client.post("/api/v1/audit/events", json={})
    assert audit_post.status_code == 405


def test_dashboard_summary_and_secret_redaction(
    api_client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
):
    from app.models.incident import Incident
    from app.models.service import Service

    # Insert a seed service and seed incident directly to verify fixture isolation
    seed_svc = Service(
        service_key=f"seed-test-{uuid.uuid4().hex[:6]}",
        name="[DEV SEED] Isolated Fixture",
        is_seed=True,
    )
    db_session.add(seed_svc)
    db_session.flush()
    seed_inc = Incident(
        incident_number=f"INC-SEED-{uuid.uuid4().hex[:6]}",
        title="[DEV SEED] Isolated Incident",
        severity="critical",
        status="detected",
        primary_service_id=seed_svc.id,
        is_seed=True,
    )
    db_session.add(seed_inc)

    # Create one real service and one real critical incident via API
    real_svc_res = api_client.post(
        "/api/v1/services",
        headers=operator_headers,
        json={"service_key": f"real-svc-{uuid.uuid4().hex[:6]}", "name": "Real API"},
    )
    assert real_svc_res.status_code == 201
    real_svc_id = real_svc_res.json()["data"]["id"]

    real_inc_res = api_client.post(
        "/api/v1/incidents",
        headers=operator_headers,
        json={
            "title": "Real critical outage",
            "severity": "critical",
            "primary_service_id": real_svc_id,
        },
    )
    assert real_inc_res.status_code == 201

    summary_res = api_client.get("/api/v1/dashboard/summary")
    assert summary_res.status_code == 200
    data = summary_res.json()["data"]
    assert data["total_services"] >= 1
    assert data["critical_active_incidents"] >= 1
    assert data["seed_services_count"] >= 1
    assert data["seed_incidents_count"] >= 1
    assert all(not item["is_seed"] for item in data["recent_incidents"])
    assert data["service_health_distribution"]["unknown"] >= 1
    assert data["mttr_seconds"] is None
    assert data["automation_success_rate"] is None
    assert data["ai_accuracy"] is None
    assert data["metrics_status"] in ("unavailable_in_stage_1b", "unavailable_in_stage_2b")

    sanitized = sanitize_event_data(
        {"service": "db", "password": "secret", "nested": {"api_key": "12345"}}
    )
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["nested"]["api_key"] == "[REDACTED]"
