import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.audit import AuditEvent
from app.schemas.audit import AuditEventResponse
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("/events")
def list_audit_events(
    entity_type: Optional[str] = None,
    action: Optional[str] = None,
    incident_id: Optional[uuid.UUID] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(AuditEvent)
    count_stmt = select(func.count(AuditEvent.id))

    if entity_type is not None:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
        count_stmt = count_stmt.where(AuditEvent.entity_type == entity_type)
    if action is not None:
        stmt = stmt.where(AuditEvent.action == action)
        count_stmt = count_stmt.where(AuditEvent.action == action)
    if incident_id is not None:
        stmt = stmt.where(AuditEvent.incident_id == incident_id)
        count_stmt = count_stmt.where(AuditEvent.incident_id == incident_id)

    stmt = stmt.order_by(desc(AuditEvent.created_at)).offset(offset).limit(limit)

    items = [AuditEventResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(count_stmt) or 0)

    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})
