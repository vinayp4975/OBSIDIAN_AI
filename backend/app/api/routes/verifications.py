import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.enums import IncidentStatus, VerificationStatus
from app.models.execution import Execution, VerificationResult
from app.models.incident import Incident
from app.schemas.verification import StartVerificationRequest, VerificationResultResponse
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response
from app.verification.verification_engine import evaluate_verification, start_or_get_verification

router = APIRouter(prefix="/v1", tags=["verifications"])


@router.get("/verifications")
def list_verifications(
    organization_id: Optional[uuid.UUID] = None,
    incident_id: Optional[uuid.UUID] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(VerificationResult)
    count_stmt = select(func.count(VerificationResult.id))
    if allowed_org_ids is not None:
        stmt = stmt.where(VerificationResult.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(VerificationResult.organization_id.in_(allowed_org_ids))
    if incident_id is not None:
        stmt = stmt.where(VerificationResult.incident_id == incident_id)
        count_stmt = count_stmt.where(VerificationResult.incident_id == incident_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(db.scalars(stmt.order_by(desc(VerificationResult.started_at)).offset(offset).limit(limit)).all())
    return success_response(
        {
            "items": [VerificationResultResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/verifications/metrics/summary")
def get_verification_metrics_summary(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    ver_filter = [VerificationResult.organization_id.in_(allowed_org_ids)] if allowed_org_ids is not None else []
    inc_filter = [Incident.organization_id.in_(allowed_org_ids)] if allowed_org_ids is not None else []

    determinate = [
        VerificationStatus.VERIFIED.value,
        VerificationStatus.PARTIALLY_RECOVERED.value,
        VerificationStatus.FAILED.value,
        VerificationStatus.UNSTABLE.value,
    ]
    det_count = int(
        db.scalar(
            select(func.count(VerificationResult.id))
            .join(Execution, Execution.id == VerificationResult.execution_id)
            .where(*ver_filter, Execution.is_rollback.is_(False), VerificationResult.verification_status.in_(determinate))
        )
        or 0
    )
    ver_count = int(
        db.scalar(
            select(func.count(VerificationResult.id))
            .join(Execution, Execution.id == VerificationResult.execution_id)
            .where(
                *ver_filter,
                Execution.is_rollback.is_(False),
                VerificationResult.verification_status == VerificationStatus.VERIFIED.value,
                VerificationResult.recovery_attribution == "obsidian_executed_recovery",
            )
        )
        or 0
    )
    automation_success_rate = round((ver_count / det_count) * 100.0, 1) if det_count > 0 else None

    resolved_rows = db.execute(
        select(Incident.detected_at, Incident.resolved_at).where(
            *inc_filter,
            Incident.status == IncidentStatus.RESOLVED.value,
            Incident.resolved_at.is_not(None),
        )
    ).all()
    durations = [(r - d).total_seconds() for d, r in resolved_rows if r >= d]
    mttr_seconds = round(sum(durations) / len(durations), 1) if durations else None

    recurrence_count = int(
        db.scalar(select(func.count(Incident.id)).where(*inc_filter, Incident.recurrence_of_incident_id.is_not(None))) or 0
    )

    return success_response(
        {
            "automation_success_rate": automation_success_rate,
            "verified_automated_count": ver_count,
            "determinate_automated_count": det_count,
            "mttr_seconds": mttr_seconds,
            "qualified_resolved_count": len(durations),
            "recurrence_count": recurrence_count,
        }
    )


@router.get("/verifications/{verification_id}")
def get_verification_detail(
    verification_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vr = db.get(VerificationResult, verification_id)
    if vr is None:
        raise AppError("Verification record not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, vr.organization_id)
    return success_response(VerificationResultResponse.model_validate(vr).model_dump(mode="json"))


@router.post("/incidents/{incident_id}/verifications/start", status_code=201)
def start_incident_verification(
    incident_id: uuid.UUID,
    payload: StartVerificationRequest,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    """Start independent verification for natural or human-reported recovery."""
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inc.organization_id)

    vr, created = start_or_get_verification(
        db,
        incident=inc,
        attribution=payload.attribution,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
    )
    evaluate_verification(db, verification=vr)
    db.commit()
    db.refresh(vr)
    return success_response(
        {"verification": VerificationResultResponse.model_validate(vr).model_dump(mode="json"), "created_new": created},
        status_code=201 if created else 200,
    )


@router.post("/verifications/{verification_id}/reassess")
def reassess_verification(
    verification_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    vr = db.get(VerificationResult, verification_id)
    if vr is None:
        raise AppError("Verification record not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, vr.organization_id)

    evaluate_verification(db, verification=vr)
    db.commit()
    db.refresh(vr)
    return success_response(VerificationResultResponse.model_validate(vr).model_dump(mode="json"))
