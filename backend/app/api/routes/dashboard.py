import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.auth import Organization
from app.models.enums import IncidentSeverity, IncidentStatus, VerificationStatus
from app.models.execution import Execution, VerificationResult
from app.models.incident import Incident
from app.models.service import Service
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    IncidentTrendPoint,
    RecoveryStats,
    ServiceHealthDistribution,
    SeverityBreakdown,
)
from app.schemas.incident import IncidentResponse
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    organization_id: Optional[uuid.UUID] = None,
    include_seed: bool = Query(default=False),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    org_service_filter = [Service.organization_id.in_(allowed_org_ids)] if allowed_org_ids is not None else []
    org_incident_filter = [Incident.organization_id.in_(allowed_org_ids)] if allowed_org_ids is not None else []

    if allowed_org_ids is None:
        active_clients = int(
            db.scalar(select(func.count(Organization.id)).where(Organization.is_active.is_(True))) or 0
        )
    else:
        active_clients = int(
            db.scalar(
                select(func.count(Organization.id)).where(
                    Organization.id.in_(allowed_org_ids),
                    Organization.is_active.is_(True),
                )
            )
            or 0
        )

    seed_services_count = int(
        db.scalar(select(func.count(Service.id)).where(*org_service_filter, Service.is_seed.is_(True))) or 0
    )
    seed_incidents_count = int(
        db.scalar(select(func.count(Incident.id)).where(*org_incident_filter, Incident.is_seed.is_(True))) or 0
    )

    service_filter = org_service_filter + ([] if include_seed else [Service.is_seed.is_(False)])
    incident_filter = org_incident_filter + ([] if include_seed else [Incident.is_seed.is_(False)])

    total_services = int(db.scalar(select(func.count(Service.id)).where(*service_filter)) or 0)
    total_incidents = int(db.scalar(select(func.count(Incident.id)).where(*incident_filter)) or 0)

    active_incidents = int(
        db.scalar(
            select(func.count(Incident.id)).where(
                *incident_filter,
                Incident.status != IncidentStatus.RESOLVED.value,
            )
        )
        or 0
    )
    critical_active_incidents = int(
        db.scalar(
            select(func.count(Incident.id)).where(
                *incident_filter,
                Incident.status != IncidentStatus.RESOLVED.value,
                Incident.severity == IncidentSeverity.CRITICAL.value,
            )
        )
        or 0
    )
    verified_resolved_incidents = int(
        db.scalar(
            select(func.count(Incident.id)).where(
                *incident_filter,
                Incident.status == IncidentStatus.RESOLVED.value,
            )
        )
        or 0
    )

    sev_rows = db.execute(
        select(Incident.severity, func.count(Incident.id))
        .where(*incident_filter, Incident.status != IncidentStatus.RESOLVED.value)
        .group_by(Incident.severity)
    ).all()
    sev_counts = {sev: int(cnt) for sev, cnt in sev_rows}

    health_rows = db.execute(
        select(Service.health_status, func.count(Service.id)).where(*service_filter).group_by(Service.health_status)
    ).all()
    health_counts = {status: int(count) for status, count in health_rows}

    # 7-day incident trend from actual detected_at timestamps
    now_utc = datetime.now(timezone.utc)
    start_day = (now_utc - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    trend_rows = db.scalars(
        select(Incident).where(*incident_filter, Incident.detected_at >= start_day)
    ).all()

    buckets: dict[str, dict[str, int]] = {}
    day_order: list[tuple[str, str]] = []
    for offset in range(7):
        day_dt = start_day + timedelta(days=offset)
        iso_day = day_dt.date().isoformat()
        day_order.append((iso_day, day_dt.strftime("%a")))
        buckets[iso_day] = {"critical": 0, "high": 0, "medium": 0, "low": 0, "total": 0}

    for inc in trend_rows:
        iso_day = inc.detected_at.astimezone(timezone.utc).date().isoformat()
        if iso_day in buckets:
            sev_key = inc.severity if inc.severity in buckets[iso_day] else "medium"
            buckets[iso_day][sev_key] += 1
            buckets[iso_day]["total"] += 1

    trend_points = [
        IncidentTrendPoint(date=iso_day, label=label, **buckets[iso_day])
        for iso_day, label in day_order
    ]

    # Real recovery execution & verified automation metrics (no fabricated data)
    exec_stmt = (
        select(func.count(Execution.id))
        .join(Incident, Incident.id == Execution.incident_id)
        .where(*incident_filter, Execution.is_rollback.is_(False))
    )
    executed_count = int(db.scalar(exec_stmt) or 0)

    determinate_statuses = [
        VerificationStatus.VERIFIED.value,
        VerificationStatus.PARTIALLY_RECOVERED.value,
        VerificationStatus.FAILED.value,
        VerificationStatus.UNSTABLE.value,
    ]
    det_stmt = (
        select(func.count(VerificationResult.id))
        .join(Incident, Incident.id == VerificationResult.incident_id)
        .join(Execution, Execution.id == VerificationResult.execution_id)
        .where(
            *incident_filter,
            Execution.is_rollback.is_(False),
            VerificationResult.verification_status.in_(determinate_statuses),
        )
    )
    determinate_count = int(db.scalar(det_stmt) or 0)

    verified_stmt = (
        select(func.count(VerificationResult.id))
        .join(Incident, Incident.id == VerificationResult.incident_id)
        .join(Execution, Execution.id == VerificationResult.execution_id)
        .where(
            *incident_filter,
            Execution.is_rollback.is_(False),
            VerificationResult.verification_status == VerificationStatus.VERIFIED.value,
            VerificationResult.recovery_attribution == "obsidian_executed_recovery",
        )
    )
    successful_count = int(db.scalar(verified_stmt) or 0)

    escalated_stmt = select(func.count(Incident.id)).where(
        *incident_filter, Incident.status == IncidentStatus.ESCALATED.value
    )
    escalated_count = int(db.scalar(escalated_stmt) or 0)

    automation_rate: Optional[float] = None
    if determinate_count > 0:
        automation_rate = round((successful_count / determinate_count) * 100.0, 1)

    # Real MTTR from verified resolved incidents
    resolved_rows = db.execute(
        select(Incident.detected_at, Incident.resolved_at).where(
            *incident_filter,
            Incident.status == IncidentStatus.RESOLVED.value,
            Incident.resolved_at.is_not(None),
        )
    ).all()
    mttr_seconds: Optional[float] = None
    if resolved_rows:
        durations = [(res - det).total_seconds() for det, res in resolved_rows if res >= det]
        if durations:
            mttr_seconds = round(sum(durations) / len(durations), 1)

    recent_incidents_rows = db.scalars(
        select(Incident).where(*incident_filter).order_by(desc(Incident.detected_at)).limit(5)
    ).all()

    summary = DashboardSummaryResponse(
        active_clients=active_clients,
        total_services=total_services,
        total_incidents=total_incidents,
        active_incidents=active_incidents,
        critical_active_incidents=critical_active_incidents,
        verified_resolved_incidents=verified_resolved_incidents,
        seed_services_count=seed_services_count,
        seed_incidents_count=seed_incidents_count,
        service_health_distribution=ServiceHealthDistribution(
            unknown=health_counts.get("unknown", 0),
            healthy=health_counts.get("healthy", 0),
            degraded=health_counts.get("degraded", 0),
            unhealthy=health_counts.get("unhealthy", 0),
            unreachable=health_counts.get("unreachable", 0),
        ),
        severity_breakdown=SeverityBreakdown(
            critical=sev_counts.get("critical", 0),
            high=sev_counts.get("high", 0),
            medium=sev_counts.get("medium", 0),
            low=sev_counts.get("low", 0),
        ),
        incident_trend_7d=trend_points,
        recovery_stats=RecoveryStats(
            executed=executed_count,
            successful=successful_count,
            escalated=escalated_count,
        ),
        recent_incidents=[IncidentResponse.model_validate(row) for row in recent_incidents_rows],
        mttr_seconds=mttr_seconds,
        automation_success_rate=automation_rate,
        ai_accuracy=None,
        metrics_status="real_time_db" if (executed_count > 0 or mttr_seconds is not None) else "unavailable_in_stage_2b",
    )

    return success_response(summary.model_dump(mode="json"))
