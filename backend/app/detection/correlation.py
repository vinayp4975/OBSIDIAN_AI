import uuid
from collections import deque
from datetime import timedelta
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.models.enums import IncidentStatus
from app.models.incident import Incident, IncidentEvent
from app.models.monitoring import IncidentCorrelation
from app.models.service import Service, ServiceDependency
from app.services.audit_service import record_audit_event


def _find_related_services(
    db: Session,
    root_service_id: uuid.UUID,
    *,
    organization_id: uuid.UUID | None,
    environment_id: uuid.UUID | None,
    max_depth: int = 4,
) -> dict[uuid.UUID, tuple[str, int]]:
    """Cycle-safe BFS across ServiceDependency within the same org & environment."""
    visited: dict[uuid.UUID, tuple[str, int]] = {}
    queue: deque[tuple[uuid.UUID, int]] = deque([(root_service_id, 0)])
    seen_nodes: set[uuid.UUID] = {root_service_id}

    while queue:
        current_id, depth = queue.popleft()
        if depth >= max_depth:
            continue

        # Upstream dependencies (current depends on X)
        upstream_ids = db.scalars(
            select(ServiceDependency.depends_on_service_id).where(ServiceDependency.service_id == current_id)
        ).all()
        for uid in upstream_ids:
            if uid not in seen_nodes:
                seen_nodes.add(uid)
                svc = db.get(Service, uid)
                if svc and svc.organization_id == organization_id and svc.environment_id == environment_id:
                    visited[uid] = ("upstream_dependency", depth + 1)
                    queue.append((uid, depth + 1))

        # Downstream dependents (Y depends on current)
        downstream_ids = db.scalars(
            select(ServiceDependency.service_id).where(ServiceDependency.depends_on_service_id == current_id)
        ).all()
        for did in downstream_ids:
            if did not in seen_nodes:
                seen_nodes.add(did)
                svc = db.get(Service, did)
                if svc and svc.organization_id == organization_id and svc.environment_id == environment_id:
                    visited[did] = ("downstream_dependent", depth + 1)
                    queue.append((did, depth + 1))

    return visited


def correlate_related_incidents(
    db: Session,
    incident: Incident,
    *,
    window_minutes: int = 15,
) -> list[IncidentCorrelation]:
    """Identify potentially related active incidents via topology & temporal window."""
    if incident.primary_service_id is None:
        return []

    related_services = _find_related_services(
        db,
        incident.primary_service_id,
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
    )
    if not related_services:
        return []

    window_start = incident.detected_at - timedelta(minutes=window_minutes)
    window_end = incident.detected_at + timedelta(minutes=window_minutes)

    stmt = select(Incident).where(
        Incident.id != incident.id,
        Incident.primary_service_id.in_(list(related_services.keys())),
        Incident.status != IncidentStatus.RESOLVED.value,
        Incident.detected_at >= window_start,
        Incident.detected_at <= window_end,
    )
    if incident.organization_id is None:
        stmt = stmt.where(Incident.organization_id.is_(None))
    else:
        stmt = stmt.where(Incident.organization_id == incident.organization_id)
    if incident.environment_id is None:
        stmt = stmt.where(Incident.environment_id.is_(None))
    else:
        stmt = stmt.where(Incident.environment_id == incident.environment_id)

    candidates = db.scalars(stmt).all()
    if not candidates:
        return []

    group_id = incident.correlation_group_id
    if group_id is None:
        for cand in candidates:
            if cand.correlation_group_id is not None:
                group_id = cand.correlation_group_id
                break
    if group_id is None:
        group_id = uuid.uuid4()

    incident.correlation_group_id = group_id
    created: list[IncidentCorrelation] = []

    for cand in candidates:
        cand.correlation_group_id = group_id
        rel_type, hops = related_services[cand.primary_service_id]
        reason = (
            f"Potentially related via {rel_type.replace('_', ' ')} "
            f"({hops} hop{'s' if hops > 1 else ''}) within {window_minutes}m window."
        )

        existing_pair = db.scalar(
            select(IncidentCorrelation).where(
                or_(
                    (IncidentCorrelation.incident_id == incident.id)
                    & (IncidentCorrelation.related_incident_id == cand.id),
                    (IncidentCorrelation.incident_id == cand.id)
                    & (IncidentCorrelation.related_incident_id == incident.id),
                )
            )
        )
        if existing_pair is not None:
            continue

        corr = IncidentCorrelation(
            correlation_group_id=group_id,
            incident_id=incident.id,
            related_incident_id=cand.id,
            organization_id=incident.organization_id,
            environment_id=incident.environment_id,
            relationship_type=rel_type,
            reason=reason,
        )
        db.add(corr)
        created.append(corr)

        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="incident_correlated",
                title=f"Correlated with {cand.incident_number}",
                description=reason,
                actor_type="system",
                actor_id="correlation_engine",
                event_data={
                    "related_incident_id": str(cand.id),
                    "related_incident_number": cand.incident_number,
                    "correlation_group_id": str(group_id),
                },
            )
        )

    if created:
        record_audit_event(
            db,
            actor_type="system",
            actor_id="correlation_engine",
            action="incident.correlated",
            entity_type="incident",
            entity_id=str(incident.id),
            organization_id=incident.organization_id,
            event_data={
                "incident_number": incident.incident_number,
                "correlation_group_id": str(group_id),
                "correlated_count": len(created),
            },
        )
    return created
