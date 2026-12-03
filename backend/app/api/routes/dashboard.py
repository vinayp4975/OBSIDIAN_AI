import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.enums import IncidentSeverity, IncidentStatus
from app.models.incident import Incident
from app.models.service import Service
from app.schemas.dashboard import DashboardSummaryResponse, ServiceHealthDistribution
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

    health_rows = db.execute(
        select(Service.health_status, func.count(Service.id)).where(*service_filter).group_by(Service.health_status)
    ).all()
    health_counts = {status: int(count) for status, count in health_rows}

    recent_incidents_rows = db.scalars(
        select(Incident).where(*incident_filter).order_by(desc(Incident.detected_at)).limit(5)
    ).all()

    summary = DashboardSummaryResponse(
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
        recent_incidents=[IncidentResponse.model_validate(row) for row in recent_incidents_rows],
        mttr_seconds=None,
        automation_success_rate=None,
        ai_accuracy=None,
        metrics_status="unavailable_in_stage_1b",
    )

    return success_response(summary.model_dump(mode="json"))
