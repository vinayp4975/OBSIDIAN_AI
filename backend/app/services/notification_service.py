import smtplib
import uuid
from email.message import EmailMessage
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.models.integrations import (
    Notification,
    NotificationDeliveryAttempt,
    NotificationPreference,
)

_SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def _severity_meets_min(severity: str, min_severity: str) -> bool:
    return _SEVERITY_ORDER.get(severity.lower(), 1) >= _SEVERITY_ORDER.get(min_severity.lower(), 1)


def _send_smtp_email(to_email: str, subject: str, body: str) -> tuple[bool, Optional[str]]:
    settings = get_settings()
    if not (settings.smtp_enabled and settings.smtp_host and settings.smtp_from_email):
        return False, "SMTP provider is not configured"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def emit_notification(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID],
    category: str,
    severity: str,
    title: str,
    message: str,
    fingerprint: str,
    incident_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
) -> tuple[Optional[Notification], bool]:
    """Persist a deduplicated notification and attempt configured delivery channels."""
    existing = db.scalar(
        select(Notification).where(
            Notification.organization_id == organization_id,
            Notification.fingerprint == fingerprint,
        )
    )
    if existing is not None:
        return existing, False

    prefs = []
    if organization_id is not None:
        prefs = db.scalars(
            select(NotificationPreference).where(NotificationPreference.organization_id == organization_id)
        ).all()

    # Check if any preference explicitly enables email or filters out by severity/category
    in_app_allowed = True
    email_targets: list[str] = []
    if prefs:
        in_app_allowed = any(
            p.in_app_enabled and _severity_meets_min(severity, p.min_severity) for p in prefs
        )
        if category.startswith("investigation_") and not any(p.investigation_notifications for p in prefs):
            in_app_allowed = False
        if category == "integration_disconnected" and not any(p.integration_notifications for p in prefs):
            in_app_allowed = False
        if category == "service_recovered" and not any(p.recovery_notifications for p in prefs):
            in_app_allowed = False
        email_targets = [
            p.email_address
            for p in prefs
            if p.email_enabled and p.email_address and _severity_meets_min(severity, p.min_severity)
        ]

    # Always preserve important operational events in history unless explicitly filtered below min_severity
    if not in_app_allowed and category not in {"incident_detected", "severity_escalated"}:
        return None, False

    notif = Notification(
        organization_id=organization_id,
        incident_id=incident_id,
        environment_id=environment_id,
        category=category,
        severity=severity,
        title=title[:255],
        message=message,
        fingerprint=fingerprint[:255],
        delivery_status="pending_email" if email_targets else "in_app_only",
    )
    db.add(notif)
    db.flush()

    db.add(
        NotificationDeliveryAttempt(
            notification_id=notif.id,
            channel="in_app",
            status="succeeded",
            attempt_number=1,
        )
    )

    if email_targets:
        any_ok = False
        any_failed = False
        for recipient in email_targets[:5]:
            ok, err = _send_smtp_email(recipient, f"[OBSIDIAN AI · {severity.upper()}] {title}", message)
            if ok:
                any_ok = True
                db.add(
                    NotificationDeliveryAttempt(
                        notification_id=notif.id,
                        channel="email",
                        status="succeeded",
                        attempt_number=1,
                    )
                )
            else:
                status_val = "skipped_unconfigured" if err == "SMTP provider is not configured" else "failed"
                if status_val == "failed":
                    any_failed = True
                db.add(
                    NotificationDeliveryAttempt(
                        notification_id=notif.id,
                        channel="email",
                        status=status_val,
                        attempt_number=1,
                        error_message=err,
                    )
                )
        notif.delivery_status = "delivered" if any_ok else ("failed" if any_failed else "in_app_only")

    return notif, True
