import asyncio
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.database.session import get_engine, get_session_factory
from app.detection.detection_engine import evaluate_detection_rules
from app.models.integrations import InfrastructureConnection
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation
from app.monitoring.collectors.client_api_collector import ClientApiCollector
from app.monitoring.collectors.database_collector import DatabaseServiceCollector
from app.monitoring.collectors.http_collector import HttpServiceCollector
from app.monitoring.collectors.worker_collector import WorkerHeartbeatCollector
from app.monitoring.health_evaluator import evaluate_and_record_health
from app.monitoring.metrics_processor import enforce_monitoring_retention, record_observation_metrics
from app.services.audit_service import record_audit_event

logger = logging.getLogger("obsidian.monitoring")

_ADVISORY_LOCK_ID = 84729103


class MonitoringScheduler:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._cycle_lock: Optional[asyncio.Lock] = None
        self._owner_loop: Optional[asyncio.AbstractEventLoop] = None
        self._owner_loop: Optional[asyncio.AbstractEventLoop] = None
        self._leader_conn: Any = None
        self._has_leader_lock: bool = False
        self._running: bool = False
        self._cycles_completed: int = 0
        self._last_cycle_started_at: Optional[datetime] = None
        self._last_cycle_completed_at: Optional[datetime] = None
        self._last_cycle_duration_ms: Optional[int] = None
        self._active_monitored_services: int = 0
        self._failed_collectors_last_cycle: int = 0
        self._last_error: Optional[str] = None

    def get_diagnostics(self) -> dict[str, Any]:
        settings = get_settings()
        return {
            "enabled": settings.monitoring_enabled,
            "running": self._running,
            "leader_lock_acquired": self._has_leader_lock,
            "interval_seconds": settings.monitoring_interval_seconds,
            "max_concurrent_checks": settings.monitoring_max_concurrent_checks,
            "retention_days": settings.monitoring_retention_days,
            "cycles_completed": self._cycles_completed,
            "last_cycle_started_at": self._last_cycle_started_at.isoformat() if self._last_cycle_started_at else None,
            "last_cycle_completed_at": (
                self._last_cycle_completed_at.isoformat() if self._last_cycle_completed_at else None
            ),
            "last_cycle_duration_ms": self._last_cycle_duration_ms,
            "active_monitored_services": self._active_monitored_services,
            "failed_collectors_last_cycle": self._failed_collectors_last_cycle,
            "last_error": self._last_error,
        }

    def _try_acquire_leader_lock(self) -> bool:
        if self._has_leader_lock and self._leader_conn is not None:
            return True
        engine = get_engine()
        if engine is None:
            return False
        try:
            conn = engine.connect()
            acquired = bool(conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": _ADVISORY_LOCK_ID}).scalar())
            if acquired:
                self._leader_conn = conn
                self._has_leader_lock = True
                return True
            conn.close()
            return False
        except Exception as exc:
            logger.warning("Monitoring advisory lock check failed: %s", exc)
            return False

    def _release_leader_lock(self) -> None:
        if self._leader_conn is not None:
            try:
                self._leader_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _ADVISORY_LOCK_ID})
            except Exception:
                pass
            try:
                self._leader_conn.close()
            except Exception:
                pass
        self._leader_conn = None
        self._has_leader_lock = False

    async def start(self) -> None:
        settings = get_settings()
        if not settings.monitoring_enabled or settings.app_env == "test" or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        if self._task is not None and not self._task.done():
            return
        if not self._try_acquire_leader_lock():
            logger.info("Monitoring scheduler leader lock held by another process; skipping duplicate startup.")
            return

        self._owner_loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        self._cycle_lock = asyncio.Lock()
        self._running = True
        self._record_engine_audit("monitoring.started")
        self._task = asyncio.create_task(self._loop(), name="obsidian-monitoring-scheduler")

    async def stop(self) -> None:
        current_loop = asyncio.get_running_loop()
        if self._stop_event is not None and self._owner_loop is current_loop:
            self._stop_event.set()
        if self._task is not None and self._owner_loop is current_loop:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
        self._task = None
        self._stop_event = None
        self._cycle_lock = None
        self._owner_loop = None
        if self._running:
            self._running = False
            self._record_engine_audit("monitoring.stopped")
        self._release_leader_lock()

    def _record_engine_audit(self, action: str) -> None:
        factory = get_session_factory()
        if factory is None:
            return
        try:
            with factory() as db:
                record_audit_event(
                    db,
                    actor_type="system",
                    actor_id="monitoring_scheduler",
                    action=action,
                    entity_type="monitoring_engine",
                    entity_id="scheduler",
                    event_data={"interval_seconds": get_settings().monitoring_interval_seconds},
                )
                db.commit()
        except Exception:
            pass

    async def _loop(self) -> None:
        while self._stop_event is not None and not self._stop_event.is_set():
            settings = get_settings()
            try:
                await self.run_cycle_once()
            except Exception as exc:
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("Unhandled error in monitoring cycle")
            try:
                if self._stop_event is None:
                    break
                await asyncio.wait_for(self._stop_event.wait(), timeout=float(settings.monitoring_interval_seconds))
            except asyncio.TimeoutError:
                continue

    async def run_cycle_once(self, db: Optional[Session] = None) -> dict[str, Any]:
        if self._cycle_lock is None:
            self._cycle_lock = asyncio.Lock()
        if self._cycle_lock.locked():
            return {"skipped": True, "reason": "cycle_already_running"}

        async with self._cycle_lock:
            started_perf = time.perf_counter()
            self._last_cycle_started_at = datetime.now(timezone.utc)
            settings = get_settings()
            allowed_hosts = settings.get_allowed_monitoring_hosts()

            owns_session = db is None
            if db is None:
                factory = get_session_factory()
                if factory is None:
                    self._last_error = "DATABASE_URL is not configured"
                    return {"skipped": True, "reason": "db_unconfigured"}
                db = factory()

            try:
                rows = db.execute(
                    select(Service, MonitoringConfiguration)
                    .join(MonitoringConfiguration, MonitoringConfiguration.service_id == Service.id)
                    .where(
                        Service.is_active.is_(True),
                        MonitoringConfiguration.is_enabled.is_(True),
                        MonitoringConfiguration.is_approved.is_(True),
                    )
                ).all()

                self._active_monitored_services = len(rows)
                semaphore = asyncio.Semaphore(settings.monitoring_max_concurrent_checks)

                # Preload outbound bearer tokens synchronously before async fan-out
                bearer_tokens: dict[uuid.UUID, str] = {}
                for svc, cfg in rows:
                    if cfg.collector_type == "http":
                        conn_id = (svc.metadata_json or {}).get("connection_id")
                        conn = db.get(InfrastructureConnection, conn_id) if conn_id else None
                        if conn is None and svc.environment_id is not None:
                            conn = db.scalar(
                                select(InfrastructureConnection)
                                .where(
                                    InfrastructureConnection.environment_id == svc.environment_id,
                                    InfrastructureConnection.is_active.is_(True),
                                    InfrastructureConnection.connection_mode == "advanced_connect",
                                )
                                .limit(1)
                            )
                        if conn and conn.outbound_credential_encrypted:
                            bearer_tokens[svc.id] = conn.outbound_credential_encrypted

                async def _collect_one(
                    svc: Service,
                    cfg: MonitoringConfiguration,
                ) -> tuple[uuid.UUID, Optional[CollectorObservation], Optional[str]]:
                    async with semaphore:
                        try:
                            if cfg.collector_type == "database":
                                obs = await DatabaseServiceCollector().collect(svc, cfg, allowed_hosts)
                            elif cfg.collector_type == "worker":
                                obs = await WorkerHeartbeatCollector(db).collect(svc, cfg, allowed_hosts)
                            elif cfg.collector_type == "client_api":
                                obs = await ClientApiCollector(db).collect(svc, cfg, allowed_hosts)
                            else:
                                obs = await HttpServiceCollector().collect(
                                    svc, cfg, allowed_hosts, bearer_token=bearer_tokens.get(svc.id)
                                )
                            return svc.id, obs, None
                        except Exception as exc:
                            return svc.id, None, f"{type(exc).__name__}: {exc}"

                # Note: WorkerHeartbeatCollector and ClientApiCollector read db synchronously inside async; run sequentially
                # and concurrently for network collectors to keep SQLAlchemy Session thread/task-safe.
                network_tasks = [
                    _collect_one(svc, cfg) for svc, cfg in rows if cfg.collector_type not in {"worker", "client_api"}
                ]
                worker_pairs = [(svc, cfg) for svc, cfg in rows if cfg.collector_type in {"worker", "client_api"}]

                results: list[tuple[uuid.UUID, Optional[CollectorObservation], Optional[str]]] = []
                if network_tasks:
                    results.extend(await asyncio.gather(*network_tasks))
                for svc, cfg in worker_pairs:
                    results.append(await _collect_one(svc, cfg))

                svc_map = {svc.id: (svc, cfg) for svc, cfg in rows}
                failed_collectors = 0
                incidents_triggered = 0

                for svc_id, obs, exc_err in results:
                    svc, cfg = svc_map[svc_id]
                    if exc_err or obs is None:
                        failed_collectors += 1
                        cfg.last_error = exc_err or "unknown_collector_error"
                        cfg.last_run_at = datetime.now(timezone.utc)
                        continue
                    if obs.collector_error:
                        failed_collectors += 1

                    evaluate_and_record_health(db, svc, cfg, obs)
                    record_observation_metrics(db, svc, obs)
                    inc = evaluate_detection_rules(db, svc, cfg, obs)
                    if inc is not None:
                        incidents_triggered += 1

                # Periodic retention enforcement every 30 cycles (~5 minutes at 10s interval)
                if self._cycles_completed % 30 == 0:
                    enforce_monitoring_retention(db, settings.monitoring_retention_days)

                db.commit()
                self._failed_collectors_last_cycle = failed_collectors
                self._cycles_completed += 1
                self._last_cycle_completed_at = datetime.now(timezone.utc)
                self._last_cycle_duration_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
                self._last_error = None
                return {
                    "skipped": False,
                    "services_checked": len(rows),
                    "failed_collectors": failed_collectors,
                    "incidents_triggered": incidents_triggered,
                    "duration_ms": self._last_cycle_duration_ms,
                }
            except Exception as exc:
                if owns_session:
                    db.rollback()
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("Monitoring cycle failed")
                return {"skipped": False, "error": self._last_error}
            finally:
                if owns_session:
                    db.close()


monitoring_scheduler = MonitoringScheduler()
