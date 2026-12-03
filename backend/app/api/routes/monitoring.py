import re
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_csrf,
    require_project_admin_csrf,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.detection.priority_engine import priority_band_for_score
from app.models.execution import HealthCheck
from app.models.incident import Incident
from app.models.monitoring import (
    IncidentCorrelation,
    MetricSample,
    MonitoringConfiguration,
    ServiceLog,
)
from app.models.service import Service
from app.monitoring.collectors.base import validate_http_target_url, validate_target_host
from app.monitoring.metrics_processor import compute_service_availability_stats
from app.monitoring.scheduler import monitoring_scheduler
from app.schemas.monitoring import (
    HealthCheckResponse,
    IncidentCorrelationResponse,
    MetricSampleCreate,
    MetricSampleResponse,
    MonitoringConfigResponse,
    MonitoringConfigUpsert,
    ServiceLogCreate,
    ServiceLogResponse,
)
from app.services.audit_service import record_audit_event
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["monitoring"])

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_SECRET_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[a-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password|passwd|secret|token|api_key)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"postgres(?:ql)?://[^\s]+"), "postgresql://[REDACTED]"),
]


def _sanitize_log_message(message: str) -> str:
    cleaned = _CONTROL_CHARS_RE.sub(" ", message).strip()
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:4000]


def _get_authorized_service(
    db: Session,
    service_id: uuid.UUID,
    current_user: AuthenticatedUser,
) -> Service:
    service = db.get(Service, service_id)
    if service is None:
        raise AppError("Service not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, service.organization_id)
    return service


@router.get("/monitoring/status")
def get_monitoring_status(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    diag = monitoring_scheduler.get_diagnostics()
    last_completed = diag.get("last_cycle_completed_at")
    freshness = "stale"
    if last_completed:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(last_completed)).total_seconds()
        freshness = "fresh" if age <= max(30, diag["interval_seconds"] * 3) else "stale"
    elif not diag["enabled"]:
        freshness = "disabled"

    if current_user.is_project_admin():
        return success_response({**diag, "freshness_status": freshness})

    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    org_monitored = int(
        db.scalar(
            select(func.count(MonitoringConfiguration.id))
            .join(Service, Service.id == MonitoringConfiguration.service_id)
            .where(
                Service.organization_id.in_(allowed_org_ids or []),
                Service.is_active.is_(True),
                MonitoringConfiguration.is_enabled.is_(True),
                MonitoringConfiguration.is_approved.is_(True),
            )
        )
        or 0
    )
    return success_response(
        {
            "enabled": diag["enabled"],
            "running": diag["running"],
            "interval_seconds": diag["interval_seconds"],
            "last_cycle_completed_at": last_completed,
            "active_monitored_services": org_monitored,
            "freshness_status": freshness,
        }
    )


@router.post("/monitoring/cycle")
async def trigger_monitoring_cycle(
    current_user: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    result = await monitoring_scheduler.run_cycle_once(db=db)
    return success_response(result)


@router.get("/services/{service_id}/monitoring")
def get_service_monitoring_config(
    service_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_authorized_service(db, service_id, current_user)
    cfg = db.scalar(select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == service_id))
    if cfg is None:
        return success_response({"configured": False, "config": None})
    return success_response(
        {
            "configured": True,
            "config": MonitoringConfigResponse.model_validate(cfg).model_dump(mode="json"),
        }
    )


@router.put("/services/{service_id}/monitoring")
def upsert_service_monitoring_config(
    service_id: uuid.UUID,
    payload: MonitoringConfigUpsert,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    service = _get_authorized_service(db, service_id, current_user)
    settings = get_settings()
    allowed_hosts = settings.get_allowed_monitoring_hosts()

    if payload.collector_type == "http" and payload.target_url:
        ok, reason = validate_http_target_url(payload.target_url, allowed_hosts)
        if not ok:
            raise AppError(reason or "Target URL is not allowed", status_code=422, code="UNAPPROVED_TARGET")
    elif payload.collector_type == "database" and payload.target_url:
        parsed = urlparse(payload.target_url)
        ok, reason = validate_target_host(parsed.hostname, allowed_hosts)
        if not ok:
            raise AppError(reason or "Database host is not allowed", status_code=422, code="UNAPPROVED_TARGET")

    cfg = db.scalar(select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == service_id))
    if cfg is None:
        cfg = MonitoringConfiguration(
            service_id=service.id,
            organization_id=service.organization_id,
            environment_id=service.environment_id,
        )
        db.add(cfg)

    cfg.collector_type = payload.collector_type
    cfg.target_url = payload.target_url
    cfg.health_endpoint = payload.health_endpoint
    cfg.check_interval_seconds = payload.check_interval_seconds
    cfg.timeout_seconds = payload.timeout_seconds
    cfg.failure_threshold = payload.failure_threshold
    cfg.recovery_threshold = payload.recovery_threshold
    cfg.latency_threshold_ms = payload.latency_threshold_ms
    cfg.cpu_threshold_pct = payload.cpu_threshold_pct
    cfg.memory_threshold_pct = payload.memory_threshold_pct
    cfg.heartbeat_ttl_seconds = payload.heartbeat_ttl_seconds
    cfg.grace_period_seconds = payload.grace_period_seconds
    cfg.cooldown_seconds = payload.cooldown_seconds
    cfg.maintenance_mode = payload.maintenance_mode
    cfg.is_enabled = payload.is_enabled

    if payload.is_approved is not None:
        if not current_user.is_project_admin():
            raise AppError(
                "Only Project Admin can approve monitoring targets",
                status_code=403,
                code="FORBIDDEN",
            )
        cfg.is_approved = payload.is_approved

    if cfg.maintenance_mode:
        service.monitoring_status = "maintenance"
    elif not cfg.is_enabled:
        service.monitoring_status = "paused"
    elif cfg.is_approved:
        service.monitoring_status = "active"
    else:
        service.monitoring_status = "pending_approval"

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="monitoring.config_updated",
        entity_type="monitoring_configuration",
        entity_id=str(service.id),
        organization_id=service.organization_id,
        event_data={
            "collector_type": cfg.collector_type,
            "is_enabled": cfg.is_enabled,
            "is_approved": cfg.is_approved,
            "maintenance_mode": cfg.maintenance_mode,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(cfg)
    return success_response(MonitoringConfigResponse.model_validate(cfg).model_dump(mode="json"))


@router.get("/services/{service_id}/health-checks")
def list_service_health_checks(
    service_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_authorized_service(db, service_id, current_user)
    rows = db.scalars(
        select(HealthCheck)
        .where(HealthCheck.service_id == service_id)
        .order_by(desc(HealthCheck.checked_at))
        .offset(offset)
        .limit(limit)
    ).all()
    total = int(db.scalar(select(func.count(HealthCheck.id)).where(HealthCheck.service_id == service_id)) or 0)
    return success_response(
        {
            "items": [HealthCheckResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/services/{service_id}/metrics")
def list_service_metrics(
    service_id: uuid.UUID,
    metric_name: Optional[str] = None,
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_authorized_service(db, service_id, current_user)
    filters = [MetricSample.service_id == service_id]
    if metric_name:
        filters.append(MetricSample.metric_name == metric_name)

    rows = db.scalars(
        select(MetricSample).where(*filters).order_by(desc(MetricSample.recorded_at)).offset(offset).limit(limit)
    ).all()
    total = int(db.scalar(select(func.count(MetricSample.id)).where(*filters)) or 0)

    latest_by_name: dict[str, Optional[float]] = {
        "cpu_utilization": None,
        "memory_utilization": None,
        "response_latency": None,
        "db_connection_latency": None,
        "worker_heartbeat_age": None,
    }
    for key in latest_by_name:
        val = db.scalar(
            select(MetricSample.value)
            .where(MetricSample.service_id == service_id, MetricSample.metric_name == key)
            .order_by(desc(MetricSample.recorded_at))
            .limit(1)
        )
        latest_by_name[key] = float(val) if val is not None else None

    avail_stats = compute_service_availability_stats(db, service_id)
    return success_response(
        {
            "items": [MetricSampleResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "summary": {
                **latest_by_name,
                **avail_stats,
            },
        }
    )


@router.get("/services/{service_id}/logs")
def list_service_logs(
    service_id: uuid.UUID,
    level: Optional[str] = None,
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_authorized_service(db, service_id, current_user)
    filters = [ServiceLog.service_id == service_id]
    if level:
        filters.append(ServiceLog.level == level.upper())

    rows = db.scalars(
        select(ServiceLog).where(*filters).order_by(desc(ServiceLog.logged_at)).offset(offset).limit(limit)
    ).all()
    total = int(db.scalar(select(func.count(ServiceLog.id)).where(*filters)) or 0)
    return success_response(
        {
            "items": [ServiceLogResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.post("/telemetry/metrics", status_code=201)
def ingest_metric_sample(
    payload: MetricSampleCreate,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    service = _get_authorized_service(db, payload.service_id, current_user)
    sample = MetricSample(
        service_id=service.id,
        organization_id=service.organization_id,
        environment_id=service.environment_id,
        metric_name=payload.metric_name,
        value=payload.value,
        unit=payload.unit,
        source=payload.source,
        is_seed=payload.is_seed or service.is_seed,
        recorded_at=payload.recorded_at or datetime.now(timezone.utc),
    )
    db.add(sample)
    db.commit()
    db.refresh(sample)
    return success_response(MetricSampleResponse.model_validate(sample).model_dump(mode="json"), status_code=201)


@router.post("/telemetry/logs", status_code=201)
def ingest_service_log(
    payload: ServiceLogCreate,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    service = _get_authorized_service(db, payload.service_id, current_user)
    log_row = ServiceLog(
        service_id=service.id,
        organization_id=service.organization_id,
        environment_id=service.environment_id,
        level=payload.level,
        component=payload.component,
        message=_sanitize_log_message(payload.message),
        error_code=payload.error_code,
        correlation_id=payload.correlation_id,
        request_id=payload.request_id,
        source=payload.source,
        is_seed=payload.is_seed or service.is_seed,
        logged_at=payload.logged_at or datetime.now(timezone.utc),
    )
    db.add(log_row)
    db.commit()
    db.refresh(log_row)
    return success_response(ServiceLogResponse.model_validate(log_row).model_dump(mode="json"), status_code=201)


@router.get("/incidents/{incident_id}/correlations")
def list_incident_correlations(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, incident.organization_id)

    rows = db.scalars(
        select(IncidentCorrelation).where(
            or_(
                IncidentCorrelation.incident_id == incident_id,
                IncidentCorrelation.related_incident_id == incident_id,
            )
        )
    ).all()

    items: list[dict[str, object]] = []
    for row in rows:
        other_id = row.related_incident_id if row.incident_id == incident_id else row.incident_id
        other = db.get(Incident, other_id)
        if other and (current_user.is_project_admin() or other.organization_id in current_user.organization_ids):
            items.append(
                IncidentCorrelationResponse(
                    id=row.id,
                    correlation_group_id=row.correlation_group_id,
                    incident_id=incident_id,
                    related_incident_id=other.id,
                    related_incident_number=other.incident_number,
                    related_incident_title=other.title,
                    related_incident_severity=other.severity,
                    related_incident_status=other.status,
                    relationship_type=row.relationship_type,
                    reason=row.reason,
                    created_at=row.created_at,
                ).model_dump(mode="json")
            )
    return success_response({"items": items, "total": len(items)})


@router.get("/incidents/{incident_id}/priority-breakdown")
def get_incident_priority_breakdown(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, incident.organization_id)

    score = incident.priority_score
    band = priority_band_for_score(score) if score is not None else None
    return success_response(
        {
            "incident_id": str(incident.id),
            "incident_number": incident.incident_number,
            "priority_score": score,
            "priority_band": band,
            "severity": incident.severity,
            "severity_explanation": incident.severity_explanation,
            "breakdown": incident.priority_breakdown or {},
        }
    )
