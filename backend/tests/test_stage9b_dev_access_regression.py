"""Stage 9B Development Access Regression Tests."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.config.settings import Settings, get_settings
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, User
from app.models.enums import UserRole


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


def test_stage9b_dev_access_switching_isolation_and_production_guard(client, db_session, monkeypatch):
    settings = get_settings()

    # Ensure dev identities & dev-sandbox-org exist in this transaction
    dev_org = db_session.query(Organization).filter(Organization.org_key == settings.dev_org_key).first()
    if dev_org is None:
        dev_org = Organization(name="[DEV] Sandbox Corp", org_key=settings.dev_org_key)
        db_session.add(dev_org)
        db_session.flush()

    real_org = Organization(name="Real Customer Org", org_key=f"real-cust-{uuid.uuid4().hex[:6]}")
    db_session.add(real_org)
    db_session.flush()

    dev_admin = db_session.query(User).filter(User.email == settings.dev_admin_email).first()
    if dev_admin is None:
        dev_admin = User(
            email=settings.dev_admin_email,
            display_name="Dev Project Admin",
            password_hash=hash_password("DevPass123!"),
            role=UserRole.PROJECT_ADMIN.value,
            is_active=True,
        )
        db_session.add(dev_admin)
        db_session.flush()

    dev_client = db_session.query(User).filter(User.email == settings.dev_client_email).first()
    if dev_client is None:
        dev_client = User(
            email=settings.dev_client_email,
            display_name="Dev Client Admin",
            password_hash=hash_password("DevPass123!"),
            role=UserRole.CLIENT_ADMIN.value,
            is_active=True,
        )
        db_session.add(dev_client)
        db_session.flush()
    if (
        db_session.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == dev_client.id, OrganizationMembership.organization_id == dev_org.id)
        .first()
        is None
    ):
        db_session.add(OrganizationMembership(user_id=dev_client.id, organization_id=dev_org.id))
    db_session.commit()

    # 1. System status reports devAccessEnabled=True
    sys_res = client.get("/api/v1/system/status")
    assert sys_res.status_code == 200
    assert sys_res.json()["data"]["devAccessEnabled"] is True

    # 2. Direct Project Admin dev-session
    adm_res = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
    assert adm_res.status_code == 200
    assert adm_res.json()["data"]["user"]["role"] == "PROJECT_ADMIN"
    assert client.get("/api/v1/auth/me").json()["data"]["user"]["role"] == "PROJECT_ADMIN"

    # 3. Switch Admin -> Client establishes CLIENT_ADMIN + dev-sandbox-org
    cli_res = client.post("/api/v1/auth/dev-session", json={"workspace": "client"})
    assert cli_res.status_code == 200
    assert cli_res.json()["data"]["user"]["role"] == "CLIENT_ADMIN"
    assert cli_res.json()["data"]["organizations"][0]["org_key"] == settings.dev_org_key
    assert client.get("/api/v1/auth/me").json()["data"]["user"]["role"] == "CLIENT_ADMIN"

    # 4. Client dev identity cannot access real customer organization
    forbidden_org = client.get(f"/api/v1/organizations/{real_org.id}/environments")
    assert forbidden_org.status_code == 403

    # 5. Switch Client -> Admin restores PROJECT_ADMIN
    adm_res2 = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
    assert adm_res2.status_code == 200
    assert adm_res2.json()["data"]["user"]["role"] == "PROJECT_ADMIN"

    # 6. Disabled dev access rejects /dev-session with 404
    monkeypatch.setattr(settings, "dev_access_enabled", False)
    assert client.post("/api/v1/auth/dev-session", json={"workspace": "admin"}).status_code == 404

    # 7. Production config rejects DEV_ACCESS_ENABLED=True
    with pytest.raises(ValueError, match="DEV_ACCESS_ENABLED cannot be enabled when APP_ENV=production"):
        Settings(APP_ENV="production", DEV_ACCESS_ENABLED=True)
