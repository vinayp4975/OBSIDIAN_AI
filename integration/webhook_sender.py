"""Authenticated outbound webhook & structured log delivery from NOVA STORE to OBSIDIAN AI."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional
import httpx
from sqlalchemy.orm import Session
from app.config import get_nova_settings
from app.models import WebhookDeliveryRecord


def deliver_obsidian_webhook(
    db: Session,
    *,
    service_key: str,
    event_type: str,
    severity: str,
    message: str,
    details: Optional[dict[str, Any]] = None,
    metrics: Optional[list[dict[str, Any]]] = None,
    event_id: Optional[str] = None,
) -> dict[str, Any]:
    """Send an authenticated technical observation webhook to OBSIDIAN with bounded retries.

    Never sends fabricated root causes or expected AI answers, and never raises if OBSIDIAN is offline.
    """
    settings = get_nova_settings()
    eid = event_id or f"nova-{service_key}-{event_type}-{uuid.uuid4().hex[:12]}"

    existing = db.query(WebhookDeliveryRecord).filter(WebhookDeliveryRecord.event_id == eid).first()
    if existing is not None:
        return {"event_id": eid, "status": existing.status, "duplicate": True}

    record = WebhookDeliveryRecord(
        event_id=eid,
        event_type=event_type,
        service_key=service_key,
        status="skipped_unconfigured" if not settings.obsidian_ingest_key else "pending",
        attempts=0,
    )
    db.add(record)
    db.flush()

    if not settings.obsidian_ingest_key:
        db.commit()
        return {"event_id": eid, "status": "skipped_unconfigured"}

    url = f"{settings.obsidian_api_base_url.rstrip('/')}/ingest/webhook"
    payload = {
        "event_id": eid,
        "service_key": service_key,
        "event_type": event_type,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "severity": severity,
        "message": message,
        "details": details or {},
        "metrics": metrics or [],
    }
    headers = {"X-Obsidian-Integration-Key": settings.obsidian_ingest_key}

    last_err: Optional[str] = None
    for attempt in range(1, 3):  # Bounded 2 attempts
        record.attempts = attempt
        try:
            with httpx.Client(timeout=3.0, trust_env=False) as client:
                resp = client.post(url, json=payload, headers=headers)
                if resp.status_code in {200, 202}:
                    record.status = "delivered"
                    record.last_error = None
                    db.commit()
                    return {"event_id": eid, "status": "delivered", "attempts": attempt}
                last_err = f"HTTP {resp.status_code}"
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"

    record.status = "failed"
    record.last_error = last_err
    db.commit()
    return {"event_id": eid, "status": "failed", "attempts": record.attempts, "error": last_err}


def deliver_obsidian_log(
    *,
    service_key: str,
    level: str,
    component: str,
    message: str,
    error_code: Optional[str] = None,
) -> bool:
    settings = get_nova_settings()
    if not settings.obsidian_ingest_key:
        return False
    url = f"{settings.obsidian_api_base_url.rstrip('/')}/ingest/logs"
    payload = {
        "service_key": service_key,
        "level": level,
        "component": component,
        "message": message,
        "error_code": error_code,
        "logged_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with httpx.Client(timeout=3.0, trust_env=False) as client:
            resp = client.post(
                url,
                json=payload,
                headers={"X-Obsidian-Integration-Key": settings.obsidian_ingest_key},
            )
            return resp.status_code in {200, 202}
    except Exception:
        return False
