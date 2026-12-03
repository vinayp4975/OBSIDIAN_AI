import re
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.core.security import hash_token
from app.database.session import get_db
from app.detection.detection_engine import evaluate_detection_rules
from app.models.enums import HealthStatus
from app.models.integrations import InfrastructureConnection, IngestionEventReceipt
from app.models.monitoring import MetricSample, MonitoringConfiguration, ServiceLog
from app.models.service import Service
from app.monitoring.collectors.base import CollectorObservation
from app.monitoring.health_evaluator import evaluate_and_record_health
from app.monitoring.metrics_processor import record_observation_metrics
from app.schemas.integrations import (
    HeartbeatIngestRequest,
    IntegrationLogIngestRequest,
    WebhookIngestRequest,
)
from app.services.audit_service import record_audit_event
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/ingest", tags=["ingest"])

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_SECRET_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[a-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password|passwd|secret|token|api_key)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"postgres(?:ql)?://[^\s]+"), "postgresql://[REDACTED]"),
]


def _sanitize(text: str, max_len: int = 4000) -> str:
    cleaned = _CONTROL_CHARS_RE.sub(" ", text).strip()
    for pat, repl in _SECRET_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned[:max_len]


def _require_integration_connection(
    x_obsidian_integration_key: Optional[str] = Header(default=None, alias="X-Obsidian-Integration-Key"),
    db: Session = Depends(get_db),
) -> InfrastructureConnection:
    if not x_obsidian_integration_key:
        raise AppError("Missing X-Obsidian-Integration-Key header", status_code=401, code="UNAUTHORIZED")
    key_hash = hash_token(x_obsidian_integration_key.strip())
    conn = db.scalar(
        select(InfrastructureConnection).where(
            InfrastructureConnection.inbound_key_hash == key_hash,
            InfrastructureConnection.is_active.is_(True),
            InfrastructureConnection.status != "disconnected",
        )
    )
    if conn is None:
        raise AppError("Invalid or revoked integration credential", status_code=401, code="INVALID_INTEGRATION_KEY")
    return conn


def _resolve_connection_service(db: Session, conn: InfrastructureConnection, service_key: str) -> Service:
    full_key = f"{service_key.strip().lower()}-{str(conn.organization_id)[:6]}"
    svc = db.scalar(
        select(Service).where(
            Service.organization_id == conn.organization_id,
            Service.service_key.in_([service_key.strip(), full_key]),
        )
    )
    if svc is None:
        raise AppError(
            f"Service '{service_key}' is not registered under this authorized integration",
            status_code=404,
            code="SERVICE_NOT_FOUND",
        )
    return svc


def _ensure_config(db: Session, svc: Service, collector_type: str = "http") -> MonitoringConfiguration:
    cfg = db.scalar(select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == svc.id))
    if cfg is None:
        cfg = MonitoringConfiguration(
            service_id=svc.id,
            organization_id=svc.organization_id,
            environment_id=svc.environment_id,
            collector_type=collector_type,
            failure_threshold=1,
            recovery_threshold=1,
            grace_period_seconds=0,
            is_enabled=True,
            is_approved=True,
        )
        db.add(cfg)
        db.flush()
    return cfg


@router.post("/webhook", status_code=202)
def ingest_webhook_event(
    payload: WebhookIngestRequest,
    conn: InfrastructureConnection = Depends(_require_integration_connection),
    db: Session = Depends(get_db),
):
    svc = _resolve_connection_service(db, conn, payload.service_key)

    try:
        with db.begin_nested():
            db.add(
                IngestionEventReceipt(
                    connection_id=conn.id,
                    organization_id=conn.organization_id,
                    event_id=payload.event_id,
                    event_type=payload.event_type,
                )
            )
            db.flush()
    except IntegrityError:
        return success_response({"accepted": True, "duplicate": True, "event_id": payload.event_id}, status_code=200)

    now = payload.observed_at or datetime.now(timezone.utc)
    conn.last_observation_at = now

    health_map = {
        "service_unavailable": HealthStatus.UNREACHABLE,
        "database_connectivity_error": HealthStatus.UNHEALTHY,
        "service_degraded": HealthStatus.DEGRADED,
        "resource_threshold_exceeded": HealthStatus.DEGRADED,
        "application_error": HealthStatus.DEGRADED,
        "worker_heartbeat": HealthStatus.HEALTHY,
        "service_recovery": HealthStatus.HEALTHY,
    }
    observed_health = health_map[payload.event_type]

    metrics_list: list[tuple[str, float, str]] = [
        ("service_availability", 1.0 if observed_health in {HealthStatus.HEALTHY, HealthStatus.DEGRADED} else 0.0, "ratio")
    ]
    for m in payload.metrics:
        name = m.get("metric_name")
        val = m.get("value")
        unit = m.get("unit") or "unit"
        if isinstance(name, str) and isinstance(val, (int, float)) and val >= 0:
            metrics_list.append((name[:80], float(val), str(unit)[:24]))

    obs = CollectorObservation(
        service_id=svc.id,
        organization_id=conn.organization_id,
        environment_id=conn.environment_id,
        collector_type="http",
        health_result=observed_health,
        source="webhook_ingest",
        error_category=payload.event_type if observed_health != HealthStatus.HEALTHY else None,
        details={"event_id": payload.event_id, "message": _sanitize(payload.message, 500), **payload.details},
        observed_at=now,
        metrics=metrics_list,
    )

    cfg = _ensure_config(db, svc)
    evaluate_and_record_health(db, svc, cfg, obs)
    record_observation_metrics(db, svc, obs)
    incident = evaluate_detection_rules(db, svc, cfg, obs)

    record_audit_event(
        db,
        actor_type="webhook",
        actor_id=str(conn.id),
        action="ingest.webhook_received",
        entity_type="service",
        entity_id=str(svc.id),
        organization_id=conn.organization_id,
        incident_id=incident.id if incident else None,
        event_data={"event_id": payload.event_id, "event_type": payload.event_type},
    )
    db.commit()
    return success_response(
        {
            "accepted": True,
            "duplicate": False,
            "event_id": payload.event_id,
            "incident_id": str(incident.id) if incident else None,
        },
        status_code=202,
    )


@router.post("/heartbeat", status_code=202)
def ingest_heartbeat(
    payload: HeartbeatIngestRequest,
    conn: InfrastructureConnection = Depends(_require_integration_connection),
    db: Session = Depends(get_db),
):
    svc = _resolve_connection_service(db, conn, payload.service_key)
    now = payload.observed_at or datetime.now(timezone.utc)
    conn.last_observation_at = now

    db.add(
        MetricSample(
            service_id=svc.id,
            organization_id=conn.organization_id,
            environment_id=conn.environment_id,
            metric_name="worker_heartbeat",
            value=1.0,
            unit="beat",
            source="heartbeat_ingest",
            is_seed=svc.is_seed,
            recorded_at=now,
        )
    )
    cfg = _ensure_config(db, svc, collector_type="worker")
    obs = CollectorObservation(
        service_id=svc.id,
        organization_id=conn.organization_id,
        environment_id=conn.environment_id,
        collector_type="worker",
        health_result=HealthStatus.HEALTHY if payload.status == "healthy" else HealthStatus.DEGRADED,
        source="heartbeat_ingest",
        details=payload.details,
        observed_at=now,
    )
    evaluate_and_record_health(db, svc, cfg, obs)
    db.commit()
    return success_response({"accepted": True, "service_id": str(svc.id), "observed_at": now.isoformat()}, status_code=202)


@router.post("/logs", status_code=202)
def ingest_integration_log(
    payload: IntegrationLogIngestRequest,
    conn: InfrastructureConnection = Depends(_require_integration_connection),
    db: Session = Depends(get_db),
):
    svc = _resolve_connection_service(db, conn, payload.service_key)
    now = payload.logged_at or datetime.now(timezone.utc)
    conn.last_observation_at = now

    sanitized_msg = _sanitize(payload.message)
    log_row = ServiceLog(
        service_id=svc.id,
        organization_id=conn.organization_id,
        environment_id=conn.environment_id,
        level=payload.level,
        component=payload.component,
        message=sanitized_msg,
        error_code=payload.error_code,
        request_id=payload.request_id,
        source="integration_log",
        is_seed=svc.is_seed,
        logged_at=now,
    )
    db.add(log_row)
    db.flush()

    cfg = _ensure_config(db, svc)
    obs = CollectorObservation(
        service_id=svc.id,
        organization_id=conn.organization_id,
        environment_id=conn.environment_id,
        collector_type="http",
        health_result=HealthStatus.DEGRADED if payload.level in {"ERROR", "CRITICAL"} else HealthStatus.HEALTHY,
        source="integration_log",
        observed_at=now,
    )
    incident = evaluate_detection_rules(db, svc, cfg, obs)
    db.commit()
    return success_response(
        {
            "accepted": True,
            "log_id": str(log_row.id),
            "incident_id": str(incident.id) if incident else None,
        },
        status_code=202,
    )
