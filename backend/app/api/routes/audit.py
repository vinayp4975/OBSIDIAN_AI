import uuid
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.audit import AuditEvent
from app.schemas.audit import AuditEventResponse
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("/events")
def list_audit_events(
    organization_id: Optional[uuid.UUID] = None,
    entity_type: Optional[str] = None,
    action: Optional[str] = None,
    actor_type: Optional[str] = None,
    outcome: Optional[str] = None,
    incident_id: Optional[uuid.UUID] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    stmt = select(AuditEvent)
    count_stmt = select(func.count(AuditEvent.id))

    if allowed_org_ids is not None:
        stmt = stmt.where(AuditEvent.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(AuditEvent.organization_id.in_(allowed_org_ids))
    if entity_type is not None:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
        count_stmt = count_stmt.where(AuditEvent.entity_type == entity_type)
    if action is not None:
        stmt = stmt.where(AuditEvent.action.ilike(f"%{action}%"))
        count_stmt = count_stmt.where(AuditEvent.action.ilike(f"%{action}%"))
    if actor_type is not None:
        stmt = stmt.where(AuditEvent.actor_type == actor_type)
        count_stmt = count_stmt.where(AuditEvent.actor_type == actor_type)
    if outcome is not None:
        stmt = stmt.where(AuditEvent.outcome == outcome)
        count_stmt = count_stmt.where(AuditEvent.outcome == outcome)
    if incident_id is not None:
        stmt = stmt.where(AuditEvent.incident_id == incident_id)
        count_stmt = count_stmt.where(AuditEvent.incident_id == incident_id)
    if start_date is not None:
        stmt = stmt.where(AuditEvent.created_at >= start_date)
        count_stmt = count_stmt.where(AuditEvent.created_at >= start_date)
    if end_date is not None:
        stmt = stmt.where(AuditEvent.created_at <= end_date)
        count_stmt = count_stmt.where(AuditEvent.created_at <= end_date)

    stmt = stmt.order_by(desc(AuditEvent.created_at)).offset(offset).limit(limit)

    items = [AuditEventResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(count_stmt) or 0)

    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})
