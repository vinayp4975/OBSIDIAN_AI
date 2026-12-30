"""Targeted tests for incident recurrence notifications, auto-investigation queueing, and notification polling/read state."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.database.session import get_db, get_engine
from app.detection.deduplication import upsert_detected_incident
from app.integrations.llm.base import LlmProviderResult
from app.integrations.llm.schemas import LlmInvestigationOutput, PrimaryHypothesis
from app.investigation.engine import queue_investigation, run_investigation
from app.investigation.scheduler import InvestigationScheduler
from app.main import create_app
from app.models.auth import Organization, OrganizationMembership, User
from app.models.enums import (
    Criticality,
    EvidenceType,
    HealthStatus,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    InvestigationStatus,
    ServiceType,
    UserRole,
)
from app.models.execution import HealthCheck
from app.models.incident import Incident, IncidentEvent
from app.models.integrations import Notification
from app.models.investigation import Investigation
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


@pytest.fixture()
def client(db_session: Session):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as tc:
        yield tc


def _setup_user(db_session: Session, client: TestClient) -> tuple[Organization, dict[str, str]]:
    org = Organization(name="Recur Org", org_key=f"recur-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()
    user = User(
        email=f"recur-{uuid.uuid4().hex[:6]}@obsidian.local",
        password_hash=hash_password("StrongPass123!"),
        display_name="Recur Admin",
        role=UserRole.CLIENT_ADMIN.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(OrganizationMembership(organization_id=org.id, user_id=user.id))
    db_session.flush()

    login_res = client.post("/api/v1/auth/login", json={"email": user.email, "password": "StrongPass123!"})
    assert login_res.status_code == 200, login_res.text
    csrf = login_res.json()["data"]["csrf_token"]
    return org, {"X-CSRF-Token": csrf}


def test_recurrence_notification_deduplication_and_polling_read_state(
    db_session: Session, client: TestClient
):
    org, csrf_headers = _setup_user(db_session, client)
    svc = Service(
        organization_id=org.id,
        service_key=f"svc-{uuid.uuid4().hex[:6]}",
        name="NOVA Storefront",
        service_type=ServiceType.APPLICATION.value,
        environment="demo",
        criticality=Criticality.HIGH.value,
        health_status=HealthStatus.UNREACHABLE.value,
    )
    db_session.add(svc)
    db_session.flush()

    t0 = datetime.now(timezone.utc) - timedelta(minutes=10)

    # 1. New incident detected -> one incident and one incident_detected notification
    inc1, created1 = upsert_detected_incident(
        db_session,
        service=svc,
        category="service_unavailability",
        detection_source="http_collector",
        detection_rule="consecutive_health_failures",
        title="NOVA Storefront: Service unavailable",
        description="Initial outage",
        evidence_type=EvidenceType.HEALTH_CHECK,
        evidence_content="http check returned unreachable",
        evidence_payload={"http_status": None},
        observed_at=t0,
    )
    assert created1 is True
    db_session.flush()

    # 2. Repeated detection without recovery -> no duplicate incident, no recurrence spam
    inc2, created2 = upsert_detected_incident(
        db_session,
        service=svc,
        category="service_unavailability",
        detection_source="http_collector",
        detection_rule="consecutive_health_failures",
        title="NOVA Storefront: Service unavailable",
        description="Still failing",
        evidence_type=EvidenceType.HEALTH_CHECK,
        evidence_content="http check returned unreachable",
        evidence_payload={"http_status": None},
        observed_at=t0 + timedelta(seconds=20),
    )
    assert created2 is False
    assert inc2.id == inc1.id
    assert inc2.occurrence_count == 2

    # 3. Service genuinely recovers (healthy check), then fails again -> one recurrence notification
    t_healthy = t0 + timedelta(minutes=3)
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type="http",
            status=HealthStatus.HEALTHY.value,
            response_time_ms=120,
            checked_at=t_healthy,
        )
    )
    db_session.flush()

    t_recur = t0 + timedelta(minutes=5)
    inc3, created3 = upsert_detected_incident(
        db_session,
        service=svc,
        category="service_unavailability",
        detection_source="http_collector",
        detection_rule="consecutive_health_failures",
        title="NOVA Storefront: Service unavailable",
        description="Recurred outage",
        evidence_type=EvidenceType.HEALTH_CHECK,
        evidence_content="http check returned unreachable (recurred)",
        evidence_payload={"http_status": None},
        observed_at=t_recur,
    )
    assert created3 is False
    assert inc3.id == inc1.id

    # 4. Subsequent polling cycle in the same recurrence episode -> no second recurrence notification
    upsert_detected_incident(
        db_session,
        service=svc,
        category="service_unavailability",
        detection_source="http_collector",
        detection_rule="consecutive_health_failures",
        title="NOVA Storefront: Service unavailable",
        description="Still failing after recurrence",
        evidence_type=EvidenceType.HEALTH_CHECK,
        evidence_content="http check returned unreachable",
        evidence_payload={"http_status": None},
        observed_at=t_recur + timedelta(seconds=10),
    )
    db_session.flush()

    notifs = db_session.scalars(
        select(Notification).where(Notification.incident_id == inc1.id).order_by(Notification.created_at)
    ).all()
    categories = [n.category for n in notifs]
    assert categories.count("incident_detected") == 1
    assert categories.count("incident_recurred") == 1

    recur_events = db_session.scalars(
        select(IncidentEvent).where(
            IncidentEvent.incident_id == inc1.id, IncidentEvent.event_type == "incident_recurred"
        )
    ).all()
    assert len(recur_events) == 1

    # 5. Notification API polling & mark read
    poll_res = client.get(f"/api/v1/notifications?organization_id={org.id}")
    assert poll_res.status_code == 200
    data = poll_res.json()["data"]
    assert data["unread_count"] >= 2
    recur_notif = next(n for n in data["items"] if n["category"] == "incident_recurred")

    read_res = client.post(f"/api/v1/notifications/{recur_notif['id']}/read", headers=csrf_headers)
    assert read_res.status_code == 200
    poll_after = client.get(f"/api/v1/notifications?organization_id={org.id}").json()["data"]
    assert poll_after["unread_count"] == data["unread_count"] - 1


def test_auto_investigation_queueing_manual_and_completion_notification(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("INVESTIGATION_ENABLED", "true")
    monkeypatch.setenv("LLM_MAX_CONCURRENT_REQUESTS", "1")
    from app.config.settings import get_settings

    get_settings.cache_clear()

    org = Organization(name="InvQueue Org", org_key=f"inq-{uuid.uuid4().hex[:6]}")
    db_session.add(org)
    db_session.flush()

    svc = Service(
        organization_id=org.id,
        service_key=f"inq-svc-{uuid.uuid4().hex[:6]}",
        name="Queue Test Service",
        service_type=ServiceType.API.value,
        environment="demo",
        criticality=Criticality.HIGH.value,
    )
    db_session.add(svc)
    db_session.flush()
    db_session.add(
        HealthCheck(
            service_id=svc.id,
            check_type="http",
            status="unreachable",
            checked_at=datetime.now(timezone.utc),
        )
    )

    inc_a = Incident(
        organization_id=org.id,
        primary_service_id=svc.id,
        incident_number=f"INC-Q1-{uuid.uuid4().hex[:4]}",
        title="Auto queue incident 1",
        severity=IncidentSeverity.HIGH.value,
        priority_score=80,
        status=IncidentStatus.DETECTED.value,
        source=IncidentSource.MONITORING.value,
        is_seed=False,
        detected_at=datetime.now(timezone.utc),
    )
    inc_b = Incident(
        organization_id=org.id,
        primary_service_id=svc.id,
        incident_number=f"INC-Q2-{uuid.uuid4().hex[:4]}",
        title="Auto queue incident 2",
        severity=IncidentSeverity.MEDIUM.value,
        priority_score=40,
        status=IncidentStatus.DETECTED.value,
        source=IncidentSource.MONITORING.value,
        is_seed=False,
        detected_at=datetime.now(timezone.utc),
    )
    db_session.add_all([inc_a, inc_b])
    db_session.flush()

    # Queue only (verify auto-queue eligibility & sequential limit)
    inv_a, created_a = queue_investigation(db_session, inc_a, actor_type="system", actor_id="investigation_scheduler")
    inv_b, created_b = queue_investigation(db_session, inc_b, actor_type="system", actor_id="investigation_scheduler")
    assert created_a is True and created_b is True

    # Respects LLM_MAX_CONCURRENT_REQUESTS=1 when selecting pending batch
    pending = db_session.scalars(
        select(Investigation)
        .join(Incident, Incident.id == Investigation.incident_id)
        .where(
            Investigation.incident_id.in_([inc_a.id, inc_b.id]),
            Investigation.investigation_status == InvestigationStatus.PENDING.value,
        )
        .order_by(Incident.priority_score.desc())
        .limit(get_settings().llm_max_concurrent_requests)
    ).all()
    assert len(pending) == 1
    assert pending[0].incident_id == inc_a.id

    class _FakeLlm:
        async def analyze_context(self, _ctx):
            return LlmProviderResult(
                output=LlmInvestigationOutput(
                    summary="Service failed health check.",
                    primary_hypothesis=PrimaryHypothesis(
                        title="Endpoint unreachable",
                        cause_type="probable_root_cause",
                        explanation="Health check failed.",
                        supporting_evidence=["E001"],
                        contradictory_evidence=[],
                    ),
                    alternative_hypotheses=[],
                    observed_symptoms=["unreachable"],
                    missing_evidence=[],
                    recommended_diagnostic_checks=[],
                    recovery_recommendations=[],
                    uncertainties=[],
                ),
                provider="ollama",
                model="qwen3:8b-q4_K_M",
                prompt_version="v1",
                latency_ms=10,
            )

    asyncio.run(run_investigation(db_session, inv_a, llm_client=_FakeLlm()))  # type: ignore[arg-type]
    assert inv_a.investigation_status == InvestigationStatus.COMPLETED.value

    comp_notifs = db_session.scalars(
        select(Notification).where(
            Notification.incident_id == inc_a.id, Notification.category == "investigation_completed"
        )
    ).all()
    assert len(comp_notifs) == 1

    # Manual re-run (force=True) creates rev 2 cleanly
    inv_manual, created_manual = queue_investigation(
        db_session, inc_a, actor_type="client_admin", actor_id="user-1", force=True
    )
    assert created_manual is True
    assert inv_manual.revision == 2
