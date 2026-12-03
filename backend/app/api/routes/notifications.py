import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.integrations import Notification, NotificationPreference
from app.schemas.integrations import (
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
)
from app.services.org_scope import resolve_read_org_ids, resolve_write_org_and_env
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    organization_id: Optional[uuid.UUID] = None,
    unread_only: bool = False,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    filters = []
    if allowed_org_ids is not None:
        filters.append(Notification.organization_id.in_(allowed_org_ids))

    unread_count = int(
        db.scalar(select(func.count(Notification.id)).where(*filters, Notification.is_read.is_(False))) or 0
    )

    list_filters = list(filters)
    if unread_only:
        list_filters.append(Notification.is_read.is_(False))

    rows = db.scalars(
        select(Notification)
        .where(*list_filters)
        .order_by(desc(Notification.created_at))
        .offset(offset)
        .limit(limit)
    ).all()
    total = int(db.scalar(select(func.count(Notification.id)).where(*list_filters)) or 0)
    return success_response(
        {
            "items": [NotificationResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "unread_count": unread_count,
        }
    )


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise AppError("Notification not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, notif.organization_id)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
    return success_response(NotificationResponse.model_validate(notif).model_dump(mode="json"))


@router.post("/read-all")
def mark_all_notifications_read(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(Notification).where(Notification.is_read.is_(False))
    if allowed_org_ids is not None:
        stmt = stmt.where(Notification.organization_id.in_(allowed_org_ids))
    rows = db.scalars(stmt).all()
    now = datetime.now(timezone.utc)
    for r in rows:
        r.is_read = True
        r.read_at = now
    db.commit()
    return success_response({"marked_read": len(rows)})


@router.get("/preferences")
def get_notification_preferences(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, organization_id, None, db)
    pref = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == current_user.id,
            NotificationPreference.organization_id == org_id,
        )
    )
    settings = get_settings()
    email_status = settings.get_email_configuration_status()
    if pref is None:
        return success_response(
            {
                "preferences": {
                    "in_app_enabled": True,
                    "email_enabled": False,
                    "email_address": None,
                    "min_severity": "low",
                    "investigation_notifications": True,
                    "integration_notifications": True,
                    "recovery_notifications": True,
                },
                "email_provider": email_status,
            }
        )
    return success_response(
        {
            "preferences": NotificationPreferenceResponse.model_validate(pref).model_dump(mode="json"),
            "email_provider": email_status,
        }
    )


@router.put("/preferences")
def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, payload.organization_id, None, db)
    pref = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == current_user.id,
            NotificationPreference.organization_id == org_id,
        )
    )
    if pref is None:
        pref = NotificationPreference(user_id=current_user.id, organization_id=org_id)
        db.add(pref)

    pref.in_app_enabled = payload.in_app_enabled
    pref.email_enabled = payload.email_enabled
    pref.email_address = payload.email_address
    pref.min_severity = payload.min_severity
    pref.investigation_notifications = payload.investigation_notifications
    pref.integration_notifications = payload.integration_notifications
    pref.recovery_notifications = payload.recovery_notifications
    db.commit()
    db.refresh(pref)
    return success_response(NotificationPreferenceResponse.model_validate(pref).model_dump(mode="json"))
