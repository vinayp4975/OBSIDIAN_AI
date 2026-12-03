import uuid
from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, get_current_user, require_csrf, require_project_admin
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.enums import AuditOutcome
from app.models.recovery import Runbook
from app.recovery.library import ensure_default_runbooks
from app.schemas.recovery import RunbookResponse, RunbookStatusUpdate
from app.services.audit_service import record_audit_event
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/runbooks", tags=["runbooks"])


@router.get("")
def list_runbooks(
    include_disabled: bool = True,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = ensure_default_runbooks(db)
    db.commit()
    if not include_disabled or not current_user.is_project_admin():
        rows = [r for r in rows if r.is_enabled]
    return success_response(
        {
            "items": [RunbookResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": len(rows),
        }
    )


@router.get("/{runbook_id}")
def get_runbook(
    runbook_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_default_runbooks(db)
    db.commit()
    rb = db.get(Runbook, runbook_id)
    if rb is None or (not rb.is_enabled and not current_user.is_project_admin()):
        raise AppError("Runbook not found", status_code=404, code="NOT_FOUND")
    return success_response(RunbookResponse.model_validate(rb).model_dump(mode="json"))


@router.get("/{runbook_key}/versions")
def get_runbook_versions(
    runbook_key: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_default_runbooks(db)
    db.commit()
    stmt = select(Runbook).where(Runbook.runbook_key == runbook_key).order_by(desc(Runbook.version))
    if not current_user.is_project_admin():
        stmt = stmt.where(Runbook.is_enabled.is_(True))
    rows = list(db.scalars(stmt).all())
    if not rows:
        raise AppError("Runbook not found", status_code=404, code="NOT_FOUND")
    return success_response(
        {
            "runbook_key": runbook_key,
            "items": [RunbookResponse.model_validate(r).model_dump(mode="json") for r in rows],
        }
    )


@router.patch("/{runbook_id}/status")
def update_runbook_status(
    runbook_id: uuid.UUID,
    payload: RunbookStatusUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_project_admin),
    _: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    rb = db.get(Runbook, runbook_id)
    if rb is None:
        raise AppError("Runbook not found", status_code=404, code="NOT_FOUND")
    rb.is_enabled = payload.is_enabled
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="runbook.status_updated",
        entity_type="runbook",
        entity_id=str(rb.id),
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"runbook_key": rb.runbook_key, "version": rb.version, "is_enabled": rb.is_enabled},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(rb)
    return success_response(RunbookResponse.model_validate(rb).model_dump(mode="json"))
