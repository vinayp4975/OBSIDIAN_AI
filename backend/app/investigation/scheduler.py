import asyncio
import logging
import os
from typing import Any, Optional
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.database.session import get_engine, get_session_factory
from app.investigation.engine import ACTIVE_INVESTIGATION_STATUSES, queue_investigation, run_investigation
from app.models.enums import IncidentSource, IncidentStatus, InvestigationStatus
from app.models.incident import Incident
from app.models.investigation import Investigation

logger = logging.getLogger("obsidian.investigation")
_INVESTIGATION_LOCK_ID = 84729104


class InvestigationScheduler:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._cycle_lock: Optional[asyncio.Lock] = None
        self._owner_loop: Optional[asyncio.AbstractEventLoop] = None
        self._leader_conn: Any = None
        self._has_leader_lock: bool = False
        self._running: bool = False

    def _try_acquire_leader_lock(self) -> bool:
        if self._has_leader_lock and self._leader_conn is not None:
            return True
        engine = get_engine()
        if engine is None:
            return False
        try:
            conn = engine.connect()
            acquired = bool(conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": _INVESTIGATION_LOCK_ID}).scalar())
            if acquired:
                self._leader_conn = conn
                self._has_leader_lock = True
                return True
            conn.close()
            return False
        except Exception:
            return False

    def _release_leader_lock(self) -> None:
        if self._leader_conn is not None:
            try:
                self._leader_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _INVESTIGATION_LOCK_ID})
            except Exception:
                pass
            try:
                self._leader_conn.close()
            except Exception:
                pass
        self._leader_conn = None
        self._has_leader_lock = False

    def recover_interrupted_jobs(self, db: Session) -> int:
        in_flight = db.scalars(
            select(Investigation).where(
                Investigation.investigation_status.in_(
                    [
                        InvestigationStatus.COLLECTING_EVIDENCE.value,
                        InvestigationStatus.ANALYZING.value,
                        InvestigationStatus.VALIDATING.value,
                        InvestigationStatus.IN_PROGRESS.value,
                    ]
                )
            )
        ).all()
        for job in in_flight:
            job.investigation_status = InvestigationStatus.PENDING.value
        if in_flight:
            db.commit()
        return len(in_flight)

    async def start(self) -> None:
        settings = get_settings()
        if not settings.investigation_enabled or settings.app_env == "test" or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        if self._task is not None and not self._task.done():
            return
        if not self._try_acquire_leader_lock():
            return

        factory = get_session_factory()
        if factory is not None:
            try:
                with factory() as db:
                    self.recover_interrupted_jobs(db)
            except Exception:
                pass

        self._stop_event = asyncio.Event()
        self._cycle_lock = asyncio.Lock()
        self._owner_loop = asyncio.get_running_loop()
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="obsidian-investigation-scheduler")

    async def stop(self) -> None:
        current_loop = asyncio.get_running_loop()
        if self._owner_loop is not None and self._owner_loop is not current_loop:
            return
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None
        self._stop_event = None
        self._cycle_lock = None
        self._owner_loop = None
        self._running = False
        self._release_leader_lock()

    async def _loop(self) -> None:
        while self._stop_event is not None and not self._stop_event.is_set():
            try:
                await self.process_pending_once()
            except Exception:
                logger.exception("Unhandled error in investigation scheduler")
            try:
                if self._stop_event is None:
                    break
                await asyncio.wait_for(self._stop_event.wait(), timeout=8.0)
            except asyncio.TimeoutError:
                continue

    async def process_pending_once(self, db: Optional[Session] = None) -> dict[str, int]:
        if self._cycle_lock is None:
            self._cycle_lock = asyncio.Lock()
        if self._cycle_lock.locked():
            return {"queued": 0, "processed": 0}

        async with self._cycle_lock:
            settings = get_settings()
            owns_session = db is None
            if db is None:
                factory = get_session_factory()
                if factory is None:
                    return {"queued": 0, "processed": 0}
                db = factory()

            try:
                from app.safety.approval_engine import expire_outdated_approvals

                if expire_outdated_approvals(db) > 0:
                    db.commit()

                # 1. Auto-queue active monitoring incidents without any investigation yet
                queued_count = 0
                if settings.investigation_enabled:
                    candidates = db.scalars(
                        select(Incident)
                        .where(
                            Incident.status == IncidentStatus.DETECTED.value,
                            Incident.source == IncidentSource.MONITORING.value,
                            Incident.is_seed.is_(False),
                        )
                        .order_by(desc(Incident.priority_score), Incident.detected_at.asc())
                        .limit(5)
                    ).all()
                    for inc in candidates:
                        has_any = db.scalar(
                            select(Investigation.id).where(Investigation.incident_id == inc.id).limit(1)
                        )
                        if has_any is None:
                            _, created = queue_investigation(
                                db, inc, actor_type="system", actor_id="investigation_scheduler"
                            )
                            if created:
                                queued_count += 1
                    if queued_count:
                        db.commit()

                # 2. Process pending jobs ordered by incident priority_score DESC
                pending = db.scalars(
                    select(Investigation)
                    .join(Incident, Incident.id == Investigation.incident_id)
                    .where(Investigation.investigation_status == InvestigationStatus.PENDING.value)
                    .order_by(desc(Incident.priority_score), Investigation.created_at.asc())
                    .with_for_update(skip_locked=True, of=Investigation)
                    .limit(settings.llm_max_concurrent_requests)
                ).all()

                processed = 0
                for inv in pending:
                    await run_investigation(db, inv)
                    db.commit()
                    processed += 1

                try:
                    from app.execution.engine import run_execution_worker_cycle

                    await run_execution_worker_cycle(db)
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Error processing controlled execution worker cycle")

                try:
                    from app.verification.verification_engine import run_verification_worker_cycle

                    run_verification_worker_cycle(db)
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Error processing independent verification worker cycle")

                return {"queued": queued_count, "processed": processed}
            except Exception:
                if owns_session:
                    db.rollback()
                logger.exception("Error processing investigation queue")
                return {"queued": 0, "processed": 0}
            finally:
                if owns_session:
                    db.close()


investigation_scheduler = InvestigationScheduler()
