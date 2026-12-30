import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.database.session import get_db
from app.detection.priority_engine import priority_band_for_score
from app.models.auth import TargetEnvironment
from app.models.enums import IncidentStatus
from app.models.incident import Evidence, Incident
from app.models.investigation import Investigation
from app.models.recovery import RecoveryPlan, Runbook, SafetyDecision
from app.models.service import Service
from app.schemas.safety import SafetyDecisionResponse
from app.recovery.capability_validator import validate_environment_capabilities
from app.recovery.library import ensure_default_runbooks
from app.recovery.matching_engine import match_runbooks_for_incident
from app.recovery.planner import build_dry_run_preview, evaluate_and_persist_recovery_plan
from app.recovery.risk_preconditions import (
    assess_duration_and_rollback,
    assess_preliminary_risk,
    evaluate_preconditions,
)
from app.recovery.what_if_simulator import simulate_what_if
from app.schemas.recovery import (
    EvaluateRecoveryPlanRequest,
    RecoveryPlanResponse,
    WhatIfSimulationRequest,
)
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["recovery-plans"])


def _get_authorized_incident(db: Session, incident_id: uuid.UUID, current_user: AuthenticatedUser) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, incident.organization_id)
    return incident


@router.get("/recovery-plans")
def list_recovery_queue(
    organization_id: Optional[uuid.UUID] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(Incident).where(Incident.status != IncidentStatus.RESOLVED.value)
    count_stmt = select(func.count(Incident.id)).where(Incident.status != IncidentStatus.RESOLVED.value)
    if allowed_org_ids is not None:
        stmt = stmt.where(Incident.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(Incident.organization_id.in_(allowed_org_ids))

    total = int(db.scalar(count_stmt) or 0)
    incidents = list(
        db.scalars(
            stmt.order_by(desc(Incident.priority_score), desc(Incident.detected_at)).offset(offset).limit(limit)
        ).all()
    )

    items = []
    for inc in incidents:
        svc = db.get(Service, inc.primary_service_id) if inc.primary_service_id else None
        inv = db.scalar(
            select(Investigation)
            .where(Investigation.incident_id == inc.id)
            .order_by(desc(Investigation.revision))
            .limit(1)
        )
        plan = db.scalar(
            select(RecoveryPlan)
            .where(RecoveryPlan.incident_id == inc.id, RecoveryPlan.is_active.is_(True))
            .limit(1)
        )
        decision = (
            db.scalar(
                select(SafetyDecision)
                .where(SafetyDecision.recovery_plan_id == plan.id, SafetyDecision.is_active.is_(True))
                .limit(1)
            )
            if plan
            else None
        )
        items.append(
            {
                "incident_id": str(inc.id),
                "incident_number": inc.incident_number,
                "title": inc.title,
                "category": inc.category,
                "severity": inc.severity,
                "priority_score": inc.priority_score,
                "priority_band": priority_band_for_score(inc.priority_score),
                "service_id": str(svc.id) if svc else None,
                "service_name": svc.name if svc else None,
                "service_type": svc.service_type if svc else None,
                "investigation_status": inv.investigation_status if inv else "not_started",
                "recovery_plan": RecoveryPlanResponse.model_validate(plan).model_dump(mode="json") if plan else None,
                "safety_decision": SafetyDecisionResponse.model_validate(decision).model_dump(mode="json") if decision else None,
            }
        )

    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.get("/incidents/{incident_id}/recovery-candidates")
def get_incident_recovery_candidates(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    runbooks = ensure_default_runbooks(db)
    db.commit()

    service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    evidence_rows = list(
        db.scalars(select(Evidence).where(Evidence.incident_id == incident.id).order_by(Evidence.collected_at.asc())).all()
    )
    latest_inv = db.scalar(
        select(Investigation).where(Investigation.incident_id == incident.id).order_by(desc(Investigation.revision)).limit(1)
    )
    result = match_runbooks_for_incident(
        db,
        incident=incident,
        service=service,
        evidence_rows=evidence_rows,
        latest_investigation=latest_inv,
        runbooks=runbooks,
    )
    return success_response(result)


@router.post("/incidents/{incident_id}/recovery-plans/evaluate", status_code=201)
def evaluate_incident_recovery_plan(
    incident_id: uuid.UUID,
    payload: EvaluateRecoveryPlanRequest,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    if payload.runbook_id is not None:
        rb = db.get(Runbook, payload.runbook_id)
        if rb is None or not rb.is_enabled:
            raise AppError("Requested runbook is unavailable or disabled", status_code=422, code="INVALID_RUNBOOK")

    plan, created = evaluate_and_persist_recovery_plan(
        db,
        incident=incident,
        selected_runbook_id=payload.runbook_id,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        force=payload.force,
        emit_notifications=True,
    )
    db.commit()
    db.refresh(plan)
    return success_response(
        {
            "recovery_plan": RecoveryPlanResponse.model_validate(plan).model_dump(mode="json"),
            "created_new_revision": created,
        },
        status_code=201 if created else 200,
    )


@router.get("/incidents/{incident_id}/recovery-plan")
def get_active_recovery_plan(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    plan = db.scalar(
        select(RecoveryPlan)
        .where(RecoveryPlan.incident_id == incident.id, RecoveryPlan.is_active.is_(True))
        .limit(1)
    )
    decision = (
        db.scalar(
            select(SafetyDecision)
            .where(SafetyDecision.recovery_plan_id == plan.id, SafetyDecision.is_active.is_(True))
            .limit(1)
        )
        if plan
        else None
    )
    return success_response(
        {
            "recovery_plan": RecoveryPlanResponse.model_validate(plan).model_dump(mode="json") if plan else None,
            "safety_decision": SafetyDecisionResponse.model_validate(decision).model_dump(mode="json") if decision else None,
        }
    )


@router.get("/incidents/{incident_id}/recovery-plans/history")
def get_recovery_plan_history(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = _get_authorized_incident(db, incident_id, current_user)
    rows = list(
        db.scalars(
            select(RecoveryPlan)
            .where(RecoveryPlan.incident_id == incident.id)
            .order_by(desc(RecoveryPlan.plan_revision))
        ).all()
    )
    return success_response(
        {
            "items": [RecoveryPlanResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": len(rows),
        }
    )


@router.post("/incidents/{incident_id}/what-if")
def run_what_if_simulation(
    incident_id: uuid.UUID,
    payload: WhatIfSimulationRequest,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    """Non-mutating What-If simulation & dry-run preview for a selected runbook."""
    incident = _get_authorized_incident(db, incident_id, current_user)
    runbooks = ensure_default_runbooks(db)
    db.commit()

    rb: Optional[Runbook] = None
    if payload.runbook_id is not None:
        rb = db.get(Runbook, payload.runbook_id)
        if rb is None or not rb.is_enabled:
            raise AppError("Requested runbook is unavailable or disabled", status_code=422, code="INVALID_RUNBOOK")

    service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    environment = db.get(TargetEnvironment, incident.environment_id) if incident.environment_id else None
    evidence_rows = list(
        db.scalars(select(Evidence).where(Evidence.incident_id == incident.id).order_by(Evidence.collected_at.asc())).all()
    )
    latest_inv = db.scalar(
        select(Investigation).where(Investigation.incident_id == incident.id).order_by(desc(Investigation.revision)).limit(1)
    )
    match_result = match_runbooks_for_incident(
        db,
        incident=incident,
        service=service,
        evidence_rows=evidence_rows,
        latest_investigation=latest_inv,
        runbooks=runbooks,
    )

    if rb is None and match_result["candidates"]:
        top_id = uuid.UUID(match_result["candidates"][0]["runbook_id"])
        rb = db.get(Runbook, top_id)

    cap_validation = validate_environment_capabilities(
        db,
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
        required_capabilities=list(rb.required_capabilities or []) if rb else [],
    )
    prelim_what_if = simulate_what_if(
        db,
        incident=incident,
        service=service,
        runbook=rb,
        capability_validation=cap_validation,
        preconditions=[],
    )
    preconditions = evaluate_preconditions(
        incident=incident,
        environment=environment,
        service=service,
        evidence_rows=evidence_rows,
        runbook=rb,
        capability_validation=cap_validation,
        topology_edge_count=len(prelim_what_if["current_infrastructure"].get("edges", []))
        + len(prelim_what_if.get("upstream_dependencies", [])),
    )
    what_if = simulate_what_if(
        db,
        incident=incident,
        service=service,
        runbook=rb,
        capability_validation=cap_validation,
        preconditions=preconditions,
    )
    risk = assess_preliminary_risk(
        environment=environment,
        service=service,
        runbook=rb,
        preconditions=preconditions,
        direct_dependent_count=len(what_if.get("direct_dependents", [])),
        capability_validation=cap_validation,
    )
    est_seconds, duration_source, duration_range, rollback_status, rollback_info = assess_duration_and_rollback(
        runbook=rb,
        historical_recovery=match_result["historical_recovery"],
    )
    dry_run = build_dry_run_preview(
        incident=incident,
        environment=environment,
        service=service,
        runbook=rb,
        capability_validation=cap_validation,
        preconditions=preconditions,
        what_if=what_if,
        risk_assessment=risk,
        rollback_status=rollback_status,
        rollback_info=rollback_info,
    )

    return success_response(
        {
            "non_mutating": True,
            "what_if_simulation": what_if,
            "dry_run_preview": dry_run,
            "risk_assessment": risk,
            "duration_estimate": duration_range,
            "estimated_duration_seconds": est_seconds,
            "duration_source": duration_source,
            "rollback_assessment": {"status": rollback_status, **rollback_info},
        }
    )
