import uuid
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.database.session import get_db, get_session_factory
from app.investigation.engine import queue_investigation, run_investigation
from app.investigation.incident_memory import retrieve_similar_incidents
from app.models.enums import InvestigationStatus
from app.models.incident import Incident
from app.models.investigation import Investigation
from app.schemas.investigation import InvestigationResponse, TriggerInvestigationRequest
from app.services.blast_radius import calculate_blast_radius
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["investigations"])


def _get_authorized_incident(db: Session, incident_id: uuid.UUID, current_user: AuthenticatedUser) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, incident.organization_id)
    return incident


async def _run_in_background(investigation_id: uuid.UUID) -> None:
    factory = get_session_factory()
    if factory is None:
        return
    with factory() as db:
        inv = db.get(Investigation, investigation_id)
        if inv is None or inv.investigation_status != InvestigationStatus.PENDING.value:
            return
        try:
            await run_investigation(db, inv)
            db.commit()
        except Exception as exc:
            db.rollback()
            inv = db.get(Investigation, investigation_id)
            if inv is not None and inv.investigation_status != InvestigationStatus.COMPLETED.value:
                inv.investigation_status = InvestigationStatus.FAILED.value
                inv.error_category = "internal_error"
                inv.error_message = f"{type(exc).__name__}: {exc}"
                db.commit()


@router.get("/investigations/status")
def get_investigations_status(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    filters = []
    if allowed_org_ids is not None:
        filters.append(Investigation.organization_id.in_(allowed_org_ids))

    total = int(db.scalar(select(func.count(Investigation.id)).where(*filters)) or 0)
    completed = int(
        db.scalar(
            select(func.count(Investigation.id)).where(
                *filters, Investigation.investigation_status == InvestigationStatus.COMPLETED.value
            )
        )
        or 0
    )
    failed = int(
        db.scalar(
            select(func.count(Investigation.id)).where(
                *filters, Investigation.investigation_status == InvestigationStatus.FAILED.value
            )
        )
        or 0
    )
    pending = int(
        db.scalar(
            select(func.count(Investigation.id)).where(
                *filters, Investigation.investigation_status == InvestigationStatus.PENDING.value
            )
        )
        or 0
    )

    payload: dict[str, object] = {
        "total_investigations": total,
        "completed": completed,
        "failed": failed,
        "pending": pending,
    }
    if current_user.is_project_admin():
        ai_status = settings.get_ai_configuration_status()
        payload["ai_provider"] = ai_status
        payload["investigation_enabled"] = settings.investigation_enabled
    return success_response(payload)


@router.post("/incidents/{incident_id}/investigations", status_code=202)
async def trigger_incident_investigation(
    incident_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: TriggerInvestigationRequest = TriggerInvestigationRequest(),
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    inv, created = queue_investigation(
        db,
        incident,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        force=payload.force,
    )
    db.commit()
    db.refresh(inv)
    if created:
        background_tasks.add_task(_run_in_background, inv.id)
    return success_response(
        {
            "investigation": InvestigationResponse.model_validate(inv).model_dump(mode="json"),
            "created": created,
        },
        status_code=202 if created else 200,
    )


@router.get("/incidents/{incident_id}/investigations")
def list_incident_investigations(
    incident_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_authorized_incident(db, incident_id, current_user)
    rows = db.scalars(
        select(Investigation)
        .where(Investigation.incident_id == incident_id)
        .order_by(desc(Investigation.revision))
        .limit(limit)
    ).all()
    return success_response(
        {
            "items": [InvestigationResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": len(rows),
        }
    )


@router.get("/investigations/{investigation_id}")
def get_investigation_detail(
    investigation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.get(Investigation, investigation_id)
    if inv is None:
        raise AppError("Investigation not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inv.organization_id)
    return success_response(InvestigationResponse.model_validate(inv).model_dump(mode="json"))


@router.get("/investigations/{investigation_id}/evidence")
def get_investigation_evidence(
    investigation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.get(Investigation, investigation_id)
    if inv is None:
        raise AppError("Investigation not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inv.organization_id)
    return success_response({"items": inv.evidence_references, "total": len(inv.evidence_references)})


@router.get("/incidents/{incident_id}/blast-radius")
def get_incident_blast_radius(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    if incident.primary_service_id is None:
        return success_response(
            {
                "origin_service_id": None,
                "nodes": [],
                "edges": [],
                "paths": [],
                "summary": {
                    "direct_dependents": 0,
                    "indirect_dependents": 0,
                    "observed_affected": 0,
                    "potentially_affected": 0,
                    "unknown_impact": 0,
                },
            }
        )
    data = calculate_blast_radius(
        db,
        incident.primary_service_id,
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
    )
    return success_response(data)


@router.get("/incidents/{incident_id}/similar-incidents")
def get_similar_incidents(
    incident_id: uuid.UUID,
    limit: int = Query(default=5, ge=1, le=10),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    items = retrieve_similar_incidents(db, incident, limit=limit)
    return success_response({"items": items, "total": len(items)})
