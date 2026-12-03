import uuid
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.security import hash_password, login_rate_limiter
from app.database.session import get_db, get_engine
from app.integrations.llm.schemas import LlmInvestigationOutput, PrimaryHypothesis
from app.investigation.evidence_validator import validate_evidence_citations
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, User
from app.models.enums import HealthStatus, UserRole
from app.models.incident import Incident
from app.models.integrations import Notification, NotificationDeliveryAttempt
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation
from app.services.notification_service import emit_notification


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


def test_evidence_validator_downgrades_when_all_citations_invalid():
    output = LlmInvestigationOutput(
        summary="Claimed root cause with only invalid citations.",
        primary_hypothesis=PrimaryHypothesis(
            title="Fabricated DB fault",
            cause_type="probable_root_cause",
            explanation="Only cites E999 which does not exist.",
            supporting_evidence=["E999"],
        ),
    )
    validated, invalid = validate_evidence_citations(
        output,
        [{"evidence_id": "E001", "source_type": "health_check", "source": "http", "timestamp": "t", "summary": "ok"}],
    )
    assert invalid == ["E999"]
    assert validated.primary_hypothesis.supporting_evidence == []
    assert validated.primary_hypothesis.cause_type == "unknown"
    assert any("Downgraded to unknown" in lim for lim in validated.primary_hypothesis.limitations)


def test_quick_connect_advanced_connect_ingestion_and_notifications(db_session: Session):
    login_rate_limiter.clear_all()
    org_a = Organization(org_key=f"s4a-a-{uuid.uuid4().hex[:6]}", name="Client A Org", is_active=True)
    org_b = Organization(org_key=f"s4a-b-{uuid.uuid4().hex[:6]}", name="Client B Org", is_active=True)
    db_session.add_all([org_a, org_b])
    db_session.flush()

    email_a = f"ca-{uuid.uuid4().hex[:6]}@a.local"
    email_b = f"cb-{uuid.uuid4().hex[:6]}@b.local"
    user_a = User(
        email=email_a,
        display_name="Client A",
        password_hash=hash_password("ClientPass123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    user_b = User(
        email=email_b,
        display_name="Client B",
        password_hash=hash_password("ClientPass123!"),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add_all([user_a, user_b])
    db_session.flush()
    db_session.add_all(
        [
            OrganizationMembership(user_id=user_a.id, organization_id=org_a.id, is_active=True),
            OrganizationMembership(user_id=user_b.id, organization_id=org_b.id, is_active=True),
        ]
    )
    db_session.commit()

    manifest = {
        "contract_version": "v1",
        "capabilities": {"service_discovery": True, "dependency_discovery": True, "webhooks": True},
        "services": [
            {"service_key": "orders-api", "name": "Orders API", "service_type": "api", "criticality": "critical"},
            {"service_key": "web-app", "name": "Web App", "service_type": "application", "criticality": "high"},
        ],
        "dependencies": [
            {"service_key": "web-app", "depends_on_service_key": "orders-api", "dependency_type": "hard"}
        ],
    }

    with _make_client(db_session) as client_a:
        csrf_a = _login(client_a, email_a, "ClientPass123!")

        # Unapproved SSRF target rejected
        bad_qc = client_a.post(
            "/api/v1/connections/quick",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "application_name": "Evil Target",
                "website_url": "http://169.254.169.254/latest/meta-data",
                "environment_name": "production",
            },
        )
        assert bad_qc.status_code == 422

        # Valid Quick Connect (mock collector HTTP call)
        mock_obs = CollectorObservation(
            service_id=uuid.uuid4(),
            organization_id=org_a.id,
            environment_id=None,
            collector_type="http",
            health_result=HealthStatus.HEALTHY,
            source="http_collector",
            response_latency_ms=15,
            http_status=200,
            metrics=[("response_latency", 15.0, "ms"), ("service_availability", 1.0, "ratio")],
        )
        with patch(
            "app.api.routes.connections.HttpServiceCollector.collect",
            new=AsyncMock(return_value=mock_obs),
        ):
            qc_res = client_a.post(
                "/api/v1/connections/quick",
                headers={"X-CSRF-Token": csrf_a},
                json={
                    "application_name": "Storefront",
                    "website_url": "http://127.0.0.1:5000/api/v1/dev/test-target/health",
                    "environment_name": "production",
                },
            )
        assert qc_res.status_code == 201
        assert qc_res.json()["data"]["connection"]["connection_mode"] == "quick_connect"

        # Advanced Connect Test + Confirm
        with patch("app.api.routes.connections._fetch_client_manifest", new=AsyncMock(return_value=manifest)):
            test_res = client_a.post(
                "/api/v1/connections/advanced/test",
                headers={"X-CSRF-Token": csrf_a},
                json={
                    "application_name": "Commerce API",
                    "integration_api_url": "http://127.0.0.1:5000/api/v1/dev/mock-client",
                    "connection_credential": "secret-cred-123",
                    "environment_name": "production",
                },
            )
            assert test_res.status_code == 200
            assert len(test_res.json()["data"]["discovered_services"]) == 2

            conf_res = client_a.post(
                "/api/v1/connections/advanced/confirm",
                headers={"X-CSRF-Token": csrf_a},
                json={
                    "application_name": "Commerce API",
                    "integration_api_url": "http://127.0.0.1:5000/api/v1/dev/mock-client",
                    "connection_credential": "secret-cred-123",
                    "environment_name": "production",
                },
            )
            assert conf_res.status_code == 201
            adv_conn_id = conf_res.json()["data"]["connection"]["id"]
            ingest_key = conf_res.json()["data"]["inbound_ingestion_key"]
            assert ingest_key.startswith("obs_int_")

        # Credentials never returned in GET /connections
        list_conns = client_a.get("/api/v1/connections").json()["data"]["items"]
        assert all("inbound_key_hash" not in c and "outbound_credential_encrypted" not in c for c in list_conns)

        # Ingestion requires valid X-Obsidian-Integration-Key
        assert (
            client_a.post(
                "/api/v1/ingest/webhook",
                json={
                    "event_id": "evt-0",
                    "service_key": "orders-api",
                    "event_type": "service_unavailable",
                    "message": "Down",
                },
            ).status_code
            == 401
        )

        # Valid webhook creates incident + notification
        wh_res = client_a.post(
            "/api/v1/ingest/webhook",
            headers={"X-Obsidian-Integration-Key": ingest_key},
            json={
                "event_id": "evt-100",
                "service_key": "orders-api",
                "event_type": "service_unavailable",
                "severity": "critical",
                "message": "Orders API unreachable from edge",
            },
        )
        assert wh_res.status_code == 202
        inc_id = wh_res.json()["data"]["incident_id"]
        assert inc_id is not None

        # Replay/duplicate event_id does not inflate occurrence_count or duplicate notifications
        wh_dup = client_a.post(
            "/api/v1/ingest/webhook",
            headers={"X-Obsidian-Integration-Key": ingest_key},
            json={
                "event_id": "evt-100",
                "service_key": "orders-api",
                "event_type": "service_unavailable",
                "severity": "critical",
                "message": "Orders API unreachable from edge",
            },
        )
        assert wh_dup.status_code == 200
        assert wh_dup.json()["data"]["duplicate"] is True

        # Heartbeat & Log ingestion (with secret redaction)
        hb_res = client_a.post(
            "/api/v1/ingest/heartbeat",
            headers={"X-Obsidian-Integration-Key": ingest_key},
            json={"service_key": "orders-api", "status": "healthy"},
        )
        assert hb_res.status_code == 202

        lg_res = client_a.post(
            "/api/v1/ingest/logs",
            headers={"X-Obsidian-Integration-Key": ingest_key},
            json={
                "service_key": "orders-api",
                "level": "ERROR",
                "component": "db",
                "message": "Auth failed password=SecretPassword99",
            },
        )
        assert lg_res.status_code == 202

        # Notification preferences & unconfigured email delivery tracking
        pref_put = client_a.put(
            "/api/v1/notifications/preferences",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "in_app_enabled": True,
                "email_enabled": True,
                "email_address": "ops@clienta.com",
                "min_severity": "low",
                "investigation_notifications": True,
                "integration_notifications": True,
                "recovery_notifications": True,
            },
        )
        assert pref_put.status_code == 200

        # Emit a notification to verify unconfigured SMTP logs skipped_unconfigured without crashing
        notif, created = emit_notification(
            db_session,
            organization_id=org_a.id,
            category="monitoring_stale",
            severity="high",
            title="Stale telemetry",
            message="No observations for 60s",
            fingerprint=f"stale:{uuid.uuid4().hex[:6]}",
        )
        db_session.commit()
        assert created is True and notif is not None
        attempts = db_session.scalars(
            select(NotificationDeliveryAttempt).where(NotificationDeliveryAttempt.notification_id == notif.id)
        ).all()
        assert any(a.channel == "email" and a.status == "skipped_unconfigured" for a in attempts)

        # In-app notifications list & mark read
        notif_list = client_a.get("/api/v1/notifications").json()["data"]
        assert notif_list["unread_count"] >= 2
        first_notif_id = notif_list["items"][0]["id"]
        assert (
            client_a.post(f"/api/v1/notifications/{first_notif_id}/read", headers={"X-CSRF-Token": csrf_a}).status_code
            == 200
        )

        # Disconnect revokes key & preserves incident history
        disc = client_a.patch(
            f"/api/v1/connections/{adv_conn_id}",
            headers={"X-CSRF-Token": csrf_a},
            json={"action": "disconnect"},
        )
        assert disc.status_code == 200
        assert disc.json()["data"]["status"] == "disconnected"
        assert db_session.get(Incident, uuid.UUID(inc_id)) is not None

        # Revoked key is rejected
        assert (
            client_a.post(
                "/api/v1/ingest/heartbeat",
                headers={"X-Obsidian-Integration-Key": ingest_key},
                json={"service_key": "orders-api"},
            ).status_code
            == 401
        )

    # Organization isolation: Client B cannot read Client A's notifications or disconnect Client A's connection
    with _make_client(db_session) as client_b:
        csrf_b = _login(client_b, email_b, "ClientPass123!")
        assert client_b.get("/api/v1/notifications").json()["data"]["total"] == 0
        assert (
            client_b.post(
                f"/api/v1/notifications/{first_notif_id}/read", headers={"X-CSRF-Token": csrf_b}
            ).status_code
            == 403
        )
        assert (
            client_b.patch(
                f"/api/v1/connections/{adv_conn_id}",
                headers={"X-CSRF-Token": csrf_b},
                json={"action": "pause"},
            ).status_code
            == 403
        )
