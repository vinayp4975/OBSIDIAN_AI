import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.core.security import hash_password, login_rate_limiter
from app.database.session import get_db, get_engine
from app.main import create_app
from app.models.auth import AuthSession, Organization, OrganizationMembership, User
from app.models.enums import UserRole
from app.models.incident import Incident
from app.models.service import Service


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


def test_auth_login_logout_csrf_expiry_and_rate_limit(db_session: Session):
    login_rate_limiter.clear_all()
    admin_email = f"admin-{uuid.uuid4().hex[:6]}@obsidian.local"
    admin = User(
        email=admin_email,
        display_name="Auth Admin",
        password_hash=hash_password("StrongPass123!"),
        role=UserRole.PROJECT_ADMIN.value,
        is_active=True,
    )
    disabled_email = f"disabled-{uuid.uuid4().hex[:6]}@obsidian.local"
    disabled_user = User(
        email=disabled_email,
        display_name="Disabled User",
        password_hash=hash_password("StrongPass123!"),
        role=UserRole.PROJECT_ADMIN.value,
        is_active=False,
    )
    db_session.add_all([admin, disabled_user])
    db_session.commit()

    with _make_client(db_session) as client:
        # Unknown account & invalid password return generic 401
        r_unknown = client.post("/api/v1/auth/login", json={"email": "nobody@x.com", "password": "bad"})
        assert r_unknown.status_code == 401
        assert r_unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"

        r_bad_pw = client.post("/api/v1/auth/login", json={"email": admin_email, "password": "wrong"})
        assert r_bad_pw.status_code == 401
        assert r_bad_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

        r_disabled = client.post("/api/v1/auth/login", json={"email": disabled_email, "password": "StrongPass123!"})
        assert r_disabled.status_code == 401

        # Valid login sets HTTP-only cookie and returns CSRF token
        csrf = _login(client, f"  {admin_email.upper()}  ", "StrongPass123!")
        me_res = client.get("/api/v1/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["data"]["user"]["role"] == "PROJECT_ADMIN"

        # Missing CSRF rejected on state-changing endpoint
        no_csrf = client.post("/api/v1/auth/logout")
        assert no_csrf.status_code == 403
        assert no_csrf.json()["error"]["code"] == "CSRF_INVALID"

        # Logout revokes session
        logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
        assert logout_res.status_code == 200
        after_logout = client.get("/api/v1/auth/me")
        assert after_logout.status_code == 401

        # Expired session rejected
        _login(client, admin_email, "StrongPass123!")
        sess = db_session.query(AuthSession).filter(AuthSession.user_id == admin.id, AuthSession.revoked_at.is_(None)).first()
        assert sess is not None
        sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db_session.commit()
        expired_res = client.get("/api/v1/auth/me")
        assert expired_res.status_code == 401
        assert expired_res.json()["error"]["code"] == "SESSION_EXPIRED"

        # Rate limiting on repeated failures
        login_rate_limiter.clear_all()
        rate_email = f"ratelimit-{uuid.uuid4().hex[:6]}@obsidian.local"
        for _ in range(10):
            res = client.post("/api/v1/auth/login", json={"email": rate_email, "password": "bad"})
            assert res.status_code == 401
        limited = client.post("/api/v1/auth/login", json={"email": rate_email, "password": "bad"})
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "RATE_LIMITED"


def test_rbac_and_strict_organization_isolation(db_session: Session):
    login_rate_limiter.clear_all()
    admin_email = f"padmin-{uuid.uuid4().hex[:6]}@obsidian.local"
    admin = User(
        email=admin_email,
        display_name="Platform Admin",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.PROJECT_ADMIN.value,
        is_active=True,
    )
    # Legacy unassigned service & incident (must remain hidden from all clients)
    legacy_svc = Service(service_key=f"legacy-svc-{uuid.uuid4().hex[:6]}", name="Legacy Service")
    legacy_inc = Incident(incident_number=f"INC-LEG-{uuid.uuid4().hex[:6]}", title="Legacy Incident")
    db_session.add_all([admin, legacy_svc, legacy_inc])
    db_session.commit()

    with _make_client(db_session) as admin_client:
        admin_csrf = _login(admin_client, admin_email, "AdminPass123!")

        # Create Organization A & Organization B
        org_a = admin_client.post(
            "/api/v1/organizations",
            headers={"X-CSRF-Token": admin_csrf},
            json={"org_key": f"org-a-{uuid.uuid4().hex[:6]}", "name": "Org A"},
        ).json()["data"]
        org_b = admin_client.post(
            "/api/v1/organizations",
            headers={"X-CSRF-Token": admin_csrf},
            json={"org_key": f"org-b-{uuid.uuid4().hex[:6]}", "name": "Org B"},
        ).json()["data"]

        # Create Client Admin A and Client Admin B
        email_a = f"client-a-{uuid.uuid4().hex[:6]}@org-a.local"
        email_b = f"client-b-{uuid.uuid4().hex[:6]}@org-b.local"
        admin_client.post(
            f"/api/v1/organizations/{org_a['id']}/members",
            headers={"X-CSRF-Token": admin_csrf},
            json={"email": email_a, "display_name": "Client A", "password": "ClientPass123!"},
        )
        admin_client.post(
            f"/api/v1/organizations/{org_b['id']}/members",
            headers={"X-CSRF-Token": admin_csrf},
            json={"email": email_b, "display_name": "Client B", "password": "ClientPass123!"},
        )

        # Register environment for Org A
        env_a = admin_client.post(
            f"/api/v1/organizations/{org_a['id']}/environments",
            headers={"X-CSRF-Token": admin_csrf},
            json={"environment_key": "prod-a", "name": "Org A Prod", "environment_type": "production"},
        )
        assert env_a.status_code == 201

    with _make_client(db_session) as client_a, _make_client(db_session) as client_b:
        csrf_a = _login(client_a, email_a, "ClientPass123!")
        csrf_b = _login(client_b, email_b, "ClientPass123!")

        # Client Admin denied platform organization administration
        assert client_a.get("/api/v1/organizations").status_code == 403
        assert (
            client_a.post(
                "/api/v1/organizations",
                headers={"X-CSRF-Token": csrf_a},
                json={"org_key": "hacked", "name": "Hacked"},
            ).status_code
            == 403
        )

        # Client B creates a service and an incident
        svc_b = client_b.post(
            "/api/v1/services",
            headers={"X-CSRF-Token": csrf_b},
            json={"service_key": f"svc-b-{uuid.uuid4().hex[:6]}", "name": "Beta API"},
        ).json()["data"]
        inc_b = client_b.post(
            "/api/v1/incidents",
            headers={"X-CSRF-Token": csrf_b},
            json={"title": "Beta API Timeout", "severity": "critical", "primary_service_id": svc_b["id"]},
        ).json()["data"]

        # Client A creates its own service
        svc_a = client_a.post(
            "/api/v1/services",
            headers={"X-CSRF-Token": csrf_a},
            json={"service_key": f"svc-a-{uuid.uuid4().hex[:6]}", "name": "Alpha API"},
        ).json()["data"]

        # Isolation checks: Client A cannot see Client B or Legacy records
        a_services = client_a.get("/api/v1/services").json()["data"]["items"]
        a_service_ids = {s["id"] for s in a_services}
        assert svc_a["id"] in a_service_ids
        assert svc_b["id"] not in a_service_ids
        assert str(legacy_svc.id) not in a_service_ids

        assert client_a.get(f"/api/v1/incidents/{inc_b['id']}").status_code == 403
        assert client_a.get(f"/api/v1/incidents/{legacy_inc.id}").status_code == 403
        assert (
            client_a.patch(
                f"/api/v1/services/{svc_b['id']}",
                headers={"X-CSRF-Token": csrf_a},
                json={"name": "Hijacked"},
            ).status_code
            == 403
        )
        assert (
            client_a.post(
                f"/api/v1/incidents/{inc_b['id']}/evidence",
                headers={"X-CSRF-Token": csrf_a},
                json={
                    "evidence_type": "log",
                    "source": "probe",
                    "content": "cross-org",
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                },
            ).status_code
            == 403
        )
        assert (
            client_a.post(
                f"/api/v1/services/{svc_a['id']}/dependencies",
                headers={"X-CSRF-Token": csrf_a},
                json={"depends_on_service_id": svc_b["id"]},
            ).status_code
            == 403
        )

        topo_a = client_a.get("/api/v1/topology").json()["data"]["services"]
        assert all(s["organization_id"] == org_a["id"] for s in topo_a)

        audit_a = client_a.get("/api/v1/audit/events").json()["data"]["items"]
        assert all(ev["organization_id"] == org_a["id"] for ev in audit_a)

        dash_a = client_a.get("/api/v1/dashboard/summary").json()["data"]
        assert dash_a["total_services"] == 1
        assert dash_a["critical_active_incidents"] == 0
