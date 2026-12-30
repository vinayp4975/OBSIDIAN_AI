"""Stage 12: Final Authentication, Session Security, RBAC, CSRF, and Organization Isolation Matrix."""

import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.cli.bootstrap_admin import bootstrap_project_admin
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import AuthSession, Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import EnvironmentType, IncidentSeverity, IncidentSource, IncidentStatus, UserRole
from app.models.incident import Incident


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
def client(db_session: Session, monkeypatch):
    from app.config.settings import get_settings

    monkeypatch.setenv("DEV_ACCESS_ENABLED", "false")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def test_stage12_final_authentication_regression_matrix(client, db_session):
    org_a = Organization(name="S12 Org A", org_key=f"s12-a-{uuid.uuid4().hex[:6]}")
    org_b = Organization(name="S12 Org B", org_key=f"s12-b-{uuid.uuid4().hex[:6]}")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    admin_user = User(
        email=f"s12-admin-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Stage12 Project Admin",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.PROJECT_ADMIN.value,
        is_active=True,
    )
    client_a = User(
        email=f"s12-ca-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Stage12 Client A",
        password_hash=hash_password("ClientPass123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    inactive_user = User(
        email=f"s12-inact-{uuid.uuid4().hex[:6]}@obsidian.local",
        display_name="Inactive User",
        password_hash=hash_password("Inactive123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=False,
    )
    db_session.add_all([admin_user, client_a, inactive_user])
    db_session.flush()
    db_session.add(OrganizationMembership(user_id=client_a.id, organization_id=org_a.id))

    env_b = TargetEnvironment(
        organization_id=org_b.id,
        environment_key="s12-env-b",
        name="Org B Env",
        environment_type=EnvironmentType.DEMONSTRATION.value,
        is_active=True,
    )
    db_session.add(env_b)
    db_session.flush()

    inc_b = Incident(
        incident_number=f"INC-S12-{uuid.uuid4().hex[:5]}",
        organization_id=org_b.id,
        environment_id=env_b.id,
        title="Org B Incident",
        description="Isolated incident",
        category="availability",
        severity=IncidentSeverity.HIGH.value,
        status=IncidentStatus.DETECTED.value,
        source=IncidentSource.MONITORING.value,
    )
    db_session.add(inc_b)
    db_session.commit()

    # 1. Unauthenticated protected endpoints rejected (401)
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/incidents").status_code == 401
    assert client.get("/api/v1/analytics/overview").status_code == 401
    assert client.get("/api/v1/organizations").status_code == 401

    # 2. Development-session endpoint unavailable (404/405)
    assert client.post("/api/v1/auth/dev-session", json={"workspace": "admin"}).status_code in (404, 405)

    # 3. Invalid password rejected (401)
    bad = client.post("/api/v1/auth/login", json={"email": admin_user.email, "password": "WrongPassword!"})
    assert bad.status_code == 401

    # 4. Deactivated user rejected (401/403)
    inact = client.post("/api/v1/auth/login", json={"email": inactive_user.email, "password": "Inactive123!"})
    assert inact.status_code in (401, 403)

    # 5. Valid Project Admin login -> admin routes accessible
    adm_login = client.post("/api/v1/auth/login", json={"email": admin_user.email, "password": "AdminPass123!"})
    assert adm_login.status_code == 200
    adm_csrf = adm_login.json()["data"]["csrf_token"]
    assert client.get("/api/v1/organizations").status_code == 200
    assert client.get("/api/v1/analytics/platform").status_code == 200

    # 6. Invalid CSRF token rejected on mutation (403)
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "invalid-csrf"}).status_code == 403

    # 7. Logout invalidates session
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": adm_csrf}).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # 8. Valid Client Admin login -> client workspace ok, admin routes 403, Org B 403/404
    cli_login = client.post("/api/v1/auth/login", json={"email": client_a.email, "password": "ClientPass123!"})
    assert cli_login.status_code == 200
    cli_csrf = cli_login.json()["data"]["csrf_token"]
    assert client.get("/api/v1/analytics/overview").status_code == 200
    assert client.get("/api/v1/organizations").status_code == 403
    assert client.get("/api/v1/analytics/platform").status_code == 403
    assert client.get(f"/api/v1/analytics/reports/incident/{inc_b.id}").status_code in (403, 404)
    assert client.post(
        "/api/v1/simulator/activate",
        json={"connection_id": str(uuid.uuid4()), "scenario_id": "api_unavailable"},
        headers={"X-CSRF-Token": cli_csrf},
    ).status_code in (403, 404)

    # 9. Expired session rejected (401)
    sess = db_session.query(AuthSession).filter(AuthSession.user_id == client_a.id).order_by(AuthSession.created_at.desc()).first()
    assert sess is not None
    sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    assert client.get("/api/v1/auth/me").status_code == 401

    # 10. Admin provisioning CLI validates password length
    with pytest.raises(ValueError):
        bootstrap_project_admin("short@obsidian.local", "Short", "1234")
