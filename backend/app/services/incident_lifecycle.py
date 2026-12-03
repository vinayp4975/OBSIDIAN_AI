from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.models.enums import IncidentStatus
from app.models.incident import Incident

# Full domain lifecycle transitions across all stages
ALLOWED_INCIDENT_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {IncidentStatus.INVESTIGATING, IncidentStatus.ESCALATED},
    IncidentStatus.INVESTIGATING: {IncidentStatus.DIAGNOSED, IncidentStatus.ESCALATED},
    IncidentStatus.DIAGNOSED: {IncidentStatus.PLANNING_RECOVERY, IncidentStatus.ESCALATED},
    IncidentStatus.PLANNING_RECOVERY: {IncidentStatus.AWAITING_APPROVAL, IncidentStatus.ESCALATED},
    IncidentStatus.AWAITING_APPROVAL: {IncidentStatus.EXECUTING, IncidentStatus.ESCALATED},
    IncidentStatus.EXECUTING: {IncidentStatus.VERIFYING, IncidentStatus.ESCALATED},
    IncidentStatus.VERIFYING: {IncidentStatus.RESOLVED, IncidentStatus.ESCALATED},
    IncidentStatus.RESOLVED: {IncidentStatus.REOPENED},
    IncidentStatus.ESCALATED: {IncidentStatus.INVESTIGATING, IncidentStatus.REOPENED},
    IncidentStatus.REOPENED: {IncidentStatus.INVESTIGATING, IncidentStatus.ESCALATED},
}

# Transitions permitted in Stages 1B-4 (recovery planning/execution/verification are deferred)
STAGE_1B_SUPPORTED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {IncidentStatus.INVESTIGATING, IncidentStatus.ESCALATED},
    IncidentStatus.INVESTIGATING: {IncidentStatus.DIAGNOSED, IncidentStatus.ESCALATED},
    IncidentStatus.DIAGNOSED: {IncidentStatus.INVESTIGATING, IncidentStatus.ESCALATED},
    IncidentStatus.ESCALATED: {IncidentStatus.INVESTIGATING, IncidentStatus.REOPENED},
    IncidentStatus.REOPENED: {IncidentStatus.INVESTIGATING, IncidentStatus.ESCALATED},
}


def generate_incident_number(db: Session) -> str:
    seq_value = db.execute(text("SELECT nextval('incident_number_seq')")).scalar_one()
    return f"INC-{int(seq_value):04d}"


def validate_and_apply_status_transition(
    incident: Incident,
    target_status: IncidentStatus,
) -> tuple[str, str]:
    current_status = IncidentStatus(incident.status)
    if current_status == target_status:
        return current_status.value, target_status.value

    allowed_overall = ALLOWED_INCIDENT_TRANSITIONS.get(current_status, set())
    if target_status not in allowed_overall:
        raise AppError(
            f"Invalid incident status transition from '{current_status.value}' to '{target_status.value}'",
            status_code=422,
            code="INVALID_STATUS_TRANSITION",
        )

    allowed_stage_1b = STAGE_1B_SUPPORTED_TRANSITIONS.get(current_status, set())
    if target_status not in allowed_stage_1b:
        raise AppError(
            f"Transition from '{current_status.value}' to '{target_status.value}' is reserved for later recovery/verification stages",
            status_code=422,
            code="UNSUPPORTED_STAGE_TRANSITION",
        )

    now = datetime.now(timezone.utc)
    if target_status == IncidentStatus.ESCALATED and incident.escalated_at is None:
        incident.escalated_at = now
    if target_status == IncidentStatus.RESOLVED and incident.resolved_at is None:
        incident.resolved_at = now

    previous = current_status.value
    incident.status = target_status.value
    return previous, target_status.value
