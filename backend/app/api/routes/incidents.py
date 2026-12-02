import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import OperatorIdentity, require_operator
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.enums import IncidentSeverity, IncidentSource, IncidentStatus
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.service import Service
from app.schemas.incident import (
    EvidenceCreate,
    EvidenceResponse,
    IncidentCreate,
    IncidentEventResponse,
    IncidentResponse,
    IncidentUpdate,
)
from app.services.audit_service import record_audit_event
from app.services.incident_lifecycle import (
    generate_incident_number,
    validate_and_apply_status_transition,
)
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/incidents", tags=["incidents"])

_INCIDENT_SORT_COLUMNS = {
    "detected_at": Incident.detected_at,
    "created_at": Incident.created_at,
    "updated_at": Incident.updated_at,
    "severity": Incident.severity,
    "status": Incident.status,
    "priority_score": Incident.priority_score,
}


@router.get("")
def list_incidents(
    severity: Optional[IncidentSeverity] = None,
    status: Optional[IncidentStatus] = None,
    category: Optional[str] = None,
    service_id: Optional[uuid.UUID] = None,
    source: Optional[IncidentSource] = None,
    include_seed: bool = True,
    sort_by: Literal["detected_at", "created_at", "updated_at", "severity", "status", "priority_score"] = "detected_at",
    sort_order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(Incident)
    count_stmt = select(func.count(Incident.id))

    filters = []
    if severity is not None:
        filters.append(Incident.severity == severity.value)
    if status is not None:
        filters.append(Incident.status == status.value)
    if category is not None:
        filters.append(Incident.category == category)
    if service_id is not None:
        filters.append(Incident.primary_service_id == service_id)
    if source is not None:
        filters.append(Incident.source == source.value)
    if not include_seed:
        filters.append(Incident.is_seed.is_(False))

    for condition in filters:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    order_fn = asc if sort_order == "asc" else desc
    stmt = stmt.order_by(order_fn(_INCIDENT_SORT_COLUMNS[sort_by])).offset(offset).limit(limit)

    items = [IncidentResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(count_stmt) or 0)

    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.post("")
def create_incident(
    payload: IncidentCreate,
    request: Request,
    operator: OperatorIdentity = Depends(require_operator),
    db: Session = Depends(get_db),
):
    if payload.primary_service_id is not None and db.get(Service, payload.primary_service_id) is None:
        raise AppError(
            f"Primary service '{payload.primary_service_id}' not found",
            status_code=404,
            code="SERVICE_NOT_FOUND",
        )

    incident_number = generate_incident_number(db)
    incident = Incident(
        incident_number=incident_number,
        title=payload.title,
        description=payload.description,
        source=payload.source.value,
        category=payload.category,
        severity=payload.severity.value,
        priority_score=payload.priority_score,
        status=IncidentStatus.DETECTED.value,
        primary_service_id=payload.primary_service_id,
        correlation_group_id=payload.correlation_group_id,
        is_seed=False,
    )
    db.add(incident)
    db.flush()

    event = IncidentEvent(
        incident_id=incident.id,
        event_type="incident_created",
        title=f"Incident {incident.incident_number} created",
        description=f"Reported via {incident.source} with severity {incident.severity}.",
        actor_type=operator.actor_type,
        actor_id=operator.actor_id,
        event_data={"severity": incident.severity, "source": incident.source},
    )
    db.add(event)

    record_audit_event(
        db,
        actor_type=operator.actor_type,
        actor_id=operator.actor_id,
        action="incident.created",
        entity_type="incident",
        entity_id=str(incident.id),
        incident_id=incident.id,
        event_data={"incident_number": incident.incident_number, "severity": incident.severity},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(incident)

    return success_response(IncidentResponse.model_validate(incident).model_dump(mode="json"), status_code=201)


@router.get("/{incident_id}")
def get_incident(incident_id: uuid.UUID, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError(f"Incident '{incident_id}' not found", status_code=404, code="INCIDENT_NOT_FOUND")
    return success_response(IncidentResponse.model_validate(incident).model_dump(mode="json"))


@router.patch("/{incident_id}")
def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    request: Request,
    operator: OperatorIdentity = Depends(require_operator),
    db: Session = Depends(get_db),
):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError(f"Incident '{incident_id}' not found", status_code=404, code="INCIDENT_NOT_FOUND")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise AppError("No updatable fields were provided", status_code=400, code="EMPTY_UPDATE")

    if "primary_service_id" in updates and updates["primary_service_id"] is not None:
        if db.get(Service, updates["primary_service_id"]) is None:
            raise AppError(
                f"Primary service '{updates['primary_service_id']}' not found",
                status_code=404,
                code="SERVICE_NOT_FOUND",
            )

    status_change: Optional[tuple[str, str]] = None
    if "status" in updates and updates["status"] is not None:
        prev, nxt = validate_and_apply_status_transition(incident, updates["status"])
        if prev != nxt:
            status_change = (prev, nxt)
        del updates["status"]

    for field, value in updates.items():
        if hasattr(value, "value"):
            setattr(incident, field, value.value)
        else:
            setattr(incident, field, value)

    if status_change is not None:
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="status_changed",
                title=f"Status changed from {status_change[0]} to {status_change[1]}",
                actor_type=operator.actor_type,
                actor_id=operator.actor_id,
                event_data={"from_status": status_change[0], "to_status": status_change[1]},
            )
        )

    record_audit_event(
        db,
        actor_type=operator.actor_type,
        actor_id=operator.actor_id,
        action="incident.updated",
        entity_type="incident",
        entity_id=str(incident.id),
        incident_id=incident.id,
        event_data={
            "updated_fields": sorted(list(updates.keys()) + (["status"] if status_change else [])),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(incident)

    return success_response(IncidentResponse.model_validate(incident).model_dump(mode="json"))


@router.get("/{incident_id}/events")
def list_incident_events(
    incident_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    if db.get(Incident, incident_id) is None:
        raise AppError(f"Incident '{incident_id}' not found", status_code=404, code="INCIDENT_NOT_FOUND")

    stmt = (
        select(IncidentEvent)
        .where(IncidentEvent.incident_id == incident_id)
        .order_by(IncidentEvent.created_at.asc())
        .offset(offset)
        .limit(limit)
    )
    items = [IncidentEventResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(select(func.count(IncidentEvent.id)).where(IncidentEvent.incident_id == incident_id)) or 0)
    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.get("/{incident_id}/evidence")
def list_incident_evidence(
    incident_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    if db.get(Incident, incident_id) is None:
        raise AppError(f"Incident '{incident_id}' not found", status_code=404, code="INCIDENT_NOT_FOUND")

    stmt = (
        select(Evidence)
        .where(Evidence.incident_id == incident_id)
        .order_by(Evidence.observed_at.asc())
        .offset(offset)
        .limit(limit)
    )
    items = [EvidenceResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(select(func.count(Evidence.id)).where(Evidence.incident_id == incident_id)) or 0)
    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.post("/{incident_id}/evidence")
def create_incident_evidence(
    incident_id: uuid.UUID,
    payload: EvidenceCreate,
    request: Request,
    operator: OperatorIdentity = Depends(require_operator),
    db: Session = Depends(get_db),
):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError(f"Incident '{incident_id}' not found", status_code=404, code="INCIDENT_NOT_FOUND")

    if payload.service_id is not None and db.get(Service, payload.service_id) is None:
        raise AppError(f"Service '{payload.service_id}' not found", status_code=404, code="SERVICE_NOT_FOUND")

    evidence = Evidence(
        incident_id=incident_id,
        service_id=payload.service_id,
        evidence_type=payload.evidence_type.value,
        source=payload.source,
        content=payload.content,
        structured_data=payload.structured_data,
        observed_at=payload.observed_at,
    )
    db.add(evidence)
    db.flush()

    db.add(
        IncidentEvent(
            incident_id=incident_id,
            event_type="evidence_collected",
            title=f"Evidence collected ({evidence.evidence_type})",
            description=f"Source: {evidence.source}",
            actor_type=operator.actor_type,
            actor_id=operator.actor_id,
            event_data={"evidence_id": str(evidence.id), "evidence_type": evidence.evidence_type},
        )
    )

    record_audit_event(
        db,
        actor_type=operator.actor_type,
        actor_id=operator.actor_id,
        action="evidence.created",
        entity_type="evidence",
        entity_id=str(evidence.id),
        incident_id=incident_id,
        event_data={"evidence_type": evidence.evidence_type, "source": evidence.source},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(evidence)

    return success_response(EvidenceResponse.model_validate(evidence).model_dump(mode="json"), status_code=201)
