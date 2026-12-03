import uuid
from typing import Any, Optional
from sqlalchemy.orm import Session
from app.models.audit import AuditEvent
from app.models.enums import AuditOutcome

_SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "database_url",
    "credential",
)


def sanitize_event_data(data: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not data:
        return {}

    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        lowered = key.lower()
        if any(fragment in lowered for fragment in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_event_data(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_event_data(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            sanitized[key] = value
    return sanitized


def record_audit_event(
    db: Session,
    *,
    actor_type: str,
    actor_id: Optional[str],
    action: str,
    entity_type: str,
    entity_id: Optional[str],
    organization_id: Optional[uuid.UUID] = None,
    incident_id: Optional[uuid.UUID] = None,
    outcome: str = AuditOutcome.SUCCESS.value,
    event_data: Optional[dict[str, Any]] = None,
    request_id: Optional[str] = None,
) -> AuditEvent:
    """Stages an AuditEvent in the active SQLAlchemy transaction without committing."""
    event = AuditEvent(
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        organization_id=organization_id,
        incident_id=incident_id,
        outcome=outcome,
        event_data=sanitize_event_data(event_data),
        request_id=request_id,
    )
    db.add(event)
    return event
