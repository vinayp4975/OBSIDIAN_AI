"""Regression test ensuring AI investigation does not hold PostgreSQL locks or freeze the scheduler/event loop."""

import asyncio
import time
import uuid
from datetime import datetime, timezone
from app.database.session import get_session_factory
from app.integrations.llm.base import LlmProviderResult
from app.integrations.llm.schemas import LlmInvestigationOutput, PrimaryHypothesis
from app.investigation.engine import queue_investigation, run_investigation
from app.investigation.scheduler import InvestigationScheduler
from app.models.auth import Organization
from app.models.enums import (
    Criticality,
    IncidentSeverity,
    IncidentSource,
    IncidentStatus,
    InvestigationStatus,
    ServiceType,
)
from app.models.execution import HealthCheck
from app.models.incident import Incident
from app.models.service import Service


class _SlowMockLlmClient:
    def __init__(self, delay_seconds: float) -> None:
        self.delay_seconds = delay_seconds
        self.saw_analyzing_in_other_session = False

    async def analyze_context(self, _context_payload: dict) -> LlmProviderResult:
        await asyncio.sleep(self.delay_seconds)
        return LlmProviderResult(
            output=LlmInvestigationOutput(
                summary="Storefront health check timed out.",
                observed_symptoms=["Timeout on /storefront-health"],
                primary_hypothesis=PrimaryHypothesis(
                    title="Target endpoint unreachable",
                    cause_type="probable_root_cause",
                    explanation="Connection timed out reaching target host.",
                    supporting_evidence=[],
                    contradictory_evidence=[],
                ),
                alternative_hypotheses=[],
                missing_evidence=[],
                recommended_diagnostic_checks=[],
                recovery_recommendations=[],
                uncertainties=[],
            ),
            provider="ollama",
            model="qwen3:8b-q4_K_M",
            prompt_version="v1",
            latency_ms=int(self.delay_seconds * 1000),
        )


def test_investigation_commits_before_llm_and_does_not_block_scheduler():
    factory = get_session_factory()
    assert factory is not None

    org_id: uuid.UUID | None = None
    with factory() as db:
        org = Organization(name="Nonblock Org", org_key=f"nb-{uuid.uuid4().hex[:6]}")
        db.add(org)
        db.flush()
        org_id = org.id

        svc = Service(
            organization_id=org.id,
            service_key=f"nb-svc-{uuid.uuid4().hex[:6]}",
            name="Nonblock Service",
            service_type=ServiceType.APPLICATION.value,
            environment="demo",
            criticality=Criticality.HIGH.value,
        )
        db.add(svc)
        db.flush()

        db.add(
            HealthCheck(
                service_id=svc.id,
                check_type="http",
                status="unreachable",
                checked_at=datetime.now(timezone.utc),
            )
        )
        inc = Incident(
            organization_id=org.id,
            primary_service_id=svc.id,
            incident_number=f"INC-NB-{uuid.uuid4().hex[:4]}",
            title="Test nonblocking incident",
            severity=IncidentSeverity.HIGH.value,
            status=IncidentStatus.DETECTED.value,
            source=IncidentSource.MANUAL.value,
            detected_at=datetime.now(timezone.utc),
        )
        db.add(inc)
        db.flush()

        inv, created = queue_investigation(db, inc, actor_type="user", actor_id="test")
        assert created is True
        inv_id = inv.id
        db.commit()

    async def _run_concurrent() -> tuple[float, dict[str, int], str]:
        scheduler = InvestigationScheduler()
        slow_llm = _SlowMockLlmClient(delay_seconds=0.35)

        async def _bg() -> None:
            with factory() as bg_db:
                bg_inv = bg_db.get(type(inv), inv_id)
                assert bg_inv is not None
                await run_investigation(bg_db, bg_inv, llm_client=slow_llm)  # type: ignore[arg-type]
                bg_db.commit()

        task = asyncio.create_task(_bg())
        # Wait briefly until _bg enters the async LLM call
        await asyncio.sleep(0.1)

        with factory() as obs_db:
            obs_inv = obs_db.get(type(inv), inv_id)
            status_during_llm = obs_inv.investigation_status if obs_inv else "missing"

        t0 = time.perf_counter()
        sched_res = await scheduler.process_pending_once()
        sched_elapsed = time.perf_counter() - t0

        await task
        return sched_elapsed, sched_res, status_during_llm

    try:
        sched_elapsed, sched_res, status_during_llm = asyncio.run(_run_concurrent())
        assert status_during_llm == InvestigationStatus.ANALYZING.value
        assert sched_elapsed < 0.2, f"Scheduler blocked for {sched_elapsed:.3f}s during LLM call!"
        assert sched_res["processed"] == 0

        with factory() as db:
            final_inv = db.get(type(inv), inv_id)
            assert final_inv is not None
            assert final_inv.investigation_status == InvestigationStatus.COMPLETED.value
    finally:
        if org_id is not None:
            with factory() as db:
                from sqlalchemy import delete
                from app.models.audit import AuditEvent
                from app.models.incident import IncidentEvent
                from app.models.integrations import Notification
                from app.models.investigation import Investigation

                db.execute(delete(Notification).where(Notification.organization_id == org_id))
                db.execute(delete(AuditEvent).where(AuditEvent.organization_id == org_id))
                db.execute(delete(Investigation).where(Investigation.organization_id == org_id))
                inc_ids = [r[0] for r in db.query(Incident.id).filter(Incident.organization_id == org_id).all()]
                if inc_ids:
                    db.execute(delete(IncidentEvent).where(IncidentEvent.incident_id.in_(inc_ids)))
                db.execute(delete(Incident).where(Incident.organization_id == org_id))
                svc_ids = [r[0] for r in db.query(Service.id).filter(Service.organization_id == org_id).all()]
                if svc_ids:
                    db.execute(delete(HealthCheck).where(HealthCheck.service_id.in_(svc_ids)))
                db.execute(delete(Service).where(Service.organization_id == org_id))
                db.execute(delete(Organization).where(Organization.id == org_id))
                db.commit()
