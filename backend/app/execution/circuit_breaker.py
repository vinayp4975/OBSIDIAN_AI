from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.models.enums import AuditOutcome
from app.models.integrations import InfrastructureConnection
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification

CIRCUIT_FAILURE_THRESHOLD = 3
CIRCUIT_RESET_SECONDS = 60


def is_circuit_allowing_dispatch(db: Session, conn: InfrastructureConnection) -> tuple[bool, str]:
    """Check persistent circuit breaker state. Transitions open -> half_open after cooldown."""
    now = datetime.now(timezone.utc)
    if conn.circuit_state == "closed":
        return True, "closed"
    if conn.circuit_state == "half_open":
        return True, "half_open"
    if conn.circuit_state == "open":
        if conn.circuit_opened_at is not None and (now - conn.circuit_opened_at) >= timedelta(seconds=CIRCUIT_RESET_SECONDS):
            conn.circuit_state = "half_open"
            db.flush()
            return True, "half_open"
        return False, f"Circuit breaker is open for '{conn.name}' after {conn.consecutive_failures} consecutive failure(s)."
    return False, f"Unknown circuit state '{conn.circuit_state}'."


def record_circuit_success(db: Session, conn: InfrastructureConnection) -> None:
    if conn.circuit_state != "closed" or conn.consecutive_failures != 0:
        prev = conn.circuit_state
        conn.circuit_state = "closed"
        conn.consecutive_failures = 0
        conn.circuit_opened_at = None
        conn.circuit_last_error = None
        if prev != "closed":
            record_audit_event(
                db,
                actor_type="system",
                actor_id="circuit_breaker",
                action="circuit_breaker.closed",
                entity_type="infrastructure_connection",
                entity_id=str(conn.id),
                organization_id=conn.organization_id,
                outcome=AuditOutcome.SUCCESS.value,
                event_data={"previous_state": prev},
            )
        db.flush()


def record_circuit_failure(
    db: Session,
    conn: InfrastructureConnection,
    *,
    error_message: str,
    incident_id=None,
) -> None:
    conn.consecutive_failures += 1
    conn.circuit_last_error = error_message[:500]
    if conn.consecutive_failures >= CIRCUIT_FAILURE_THRESHOLD or conn.circuit_state == "half_open":
        prev = conn.circuit_state
        conn.circuit_state = "open"
        conn.circuit_opened_at = datetime.now(timezone.utc)
        if prev != "open":
            record_audit_event(
                db,
                actor_type="system",
                actor_id="circuit_breaker",
                action="circuit_breaker.opened",
                entity_type="infrastructure_connection",
                entity_id=str(conn.id),
                organization_id=conn.organization_id,
                incident_id=incident_id,
                outcome=AuditOutcome.FAILURE.value,
                event_data={
                    "consecutive_failures": conn.consecutive_failures,
                    "error": conn.circuit_last_error,
                },
            )
            emit_notification(
                db,
                organization_id=conn.organization_id,
                incident_id=incident_id,
                environment_id=conn.environment_id,
                category="execution_circuit_breaker",
                severity="high",
                title=f"Circuit breaker opened for {conn.name}",
                message=f"Paused recovery dispatches after {conn.consecutive_failures} consecutive failure(s): {conn.circuit_last_error}",
                fingerprint=f"circuit_open:{conn.id}:{int(conn.circuit_opened_at.timestamp())}",
            )
    db.flush()
