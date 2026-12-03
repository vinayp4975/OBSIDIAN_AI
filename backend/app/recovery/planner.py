import hashlib
import json
import uuid
from typing import Any, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.auth import TargetEnvironment
from app.models.enums import AuditOutcome, InvestigationStatus, RecoveryPlanStatus
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.investigation import Investigation
from app.models.recovery import RecoveryPlan, Runbook
from app.models.service import Service
from app.recovery.capability_validator import validate_environment_capabilities
from app.recovery.library import ensure_default_runbooks
from app.recovery.matching_engine import match_runbooks_for_incident
from app.recovery.risk_preconditions import (
    assess_duration_and_rollback,
    assess_preliminary_risk,
    evaluate_preconditions,
)
from app.recovery.what_if_simulator import simulate_what_if
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification


def _sha256_json(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_strategy_comparison(
    candidates: list[dict[str, Any]],
    runbooks_by_id: dict[str, Runbook],
) -> list[dict[str, Any]]:
    strategies: list[dict[str, Any]] = []
    for cand in candidates:
        rb = runbooks_by_id.get(cand["runbook_id"])
        if rb is None:
            continue
        dr = rb.estimated_duration_range or {}
        strategies.append(
            {
                "strategy_id": cand["runbook_key"],
                "runbook_id": cand["runbook_id"],
                "name": rb.name,
                "strategy_type": "diagnostic_only" if rb.is_diagnostic_only else "predefined_runbook",
                "match_score": cand["match_score"],
                "eligible": cand["eligible"],
                "risk_level": rb.risk_level,
                "required_capabilities": cand["required_capabilities"],
                "missing_capabilities": cand["missing_capabilities"],
                "missing_evidence": cand["missing_evidence"],
                "expected_impact": rb.expected_outcome or "Diagnostic evaluation only",
                "estimated_duration_label": dr.get("label", "Unknown duration"),
                "rollback_available": rb.rollback_available,
                "approval_recommendation": "Recommended" if rb.approval_required else "Not required (read-only)",
                "ineligible_reasons": cand["ineligible_reasons"],
            }
        )

    # Always offer honest Human Escalation option
    strategies.append(
        {
            "strategy_id": "human-escalation",
            "runbook_id": None,
            "name": "Human Operator Escalation",
            "strategy_type": "human_escalation",
            "match_score": None,
            "eligible": True,
            "risk_level": "low",
            "required_capabilities": [],
            "missing_capabilities": [],
            "missing_evidence": [],
            "expected_impact": "Routes incident context and evidence to on-call engineer without automated mutations.",
            "estimated_duration_label": "Operator-dependent (unknown)",
            "rollback_available": False,
            "approval_recommendation": "Manual engineering review",
            "ineligible_reasons": [],
        }
    )
    return strategies


def build_dry_run_preview(
    *,
    incident: Incident,
    environment: Optional[TargetEnvironment],
    service: Optional[Service],
    runbook: Optional[Runbook],
    capability_validation: dict[str, Any],
    preconditions: list[dict[str, Any]],
    what_if: dict[str, Any],
    risk_assessment: dict[str, Any],
    rollback_status: str,
    rollback_info: dict[str, Any],
) -> dict[str, Any]:
    steps = []
    if runbook is not None:
        for s in sorted(runbook.steps, key=lambda x: x.step_order):
            steps.append(
                {
                    "step_order": s.step_order,
                    "title": s.title,
                    "action_key": s.action_key,
                    "description": s.description,
                    "timeout_seconds": s.timeout_seconds,
                    "max_retries": s.max_retries,
                    "approval_required": s.approval_required,
                }
            )

    unresolved_risks = list(risk_assessment.get("factors", []))
    for pre in preconditions:
        if pre["mandatory"] and pre["status"] != "satisfied":
            unresolved_risks.append(f"Blocked precondition: {pre['label']} ({pre['status']}).")

    return {
        "non_mutating": True,
        "preview_disclaimer": "Dry-run preview evaluates available data only. No infrastructure changes were executed, and recovery success is not guaranteed.",
        "proposed_objective": runbook.expected_outcome if runbook else "No runbook selected; human escalation recommended.",
        "incident": {
            "id": str(incident.id),
            "incident_number": incident.incident_number,
            "title": incident.title,
            "category": incident.category,
            "severity": incident.severity,
        },
        "target_environment": {
            "id": str(environment.id) if environment else None,
            "name": environment.name if environment else "Unknown",
            "environment_type": environment.environment_type if environment else "unknown",
            "connection_mode": capability_validation.get("connection_mode", "unknown"),
        },
        "target_service": {
            "id": str(service.id) if service else None,
            "name": service.name if service else "Unassigned",
            "service_type": service.service_type if service else "unknown",
        },
        "selected_runbook": {
            "id": str(runbook.id) if runbook else None,
            "runbook_key": runbook.runbook_key if runbook else None,
            "name": runbook.name if runbook else "No eligible runbook",
            "version": runbook.version if runbook else None,
        },
        "proposed_action_sequence": steps,
        "required_capabilities": capability_validation.get("capability_details", []),
        "preconditions": preconditions,
        "potential_side_effects": what_if.get("temporary_disruption_risk"),
        "expected_verification_checks": list(runbook.verification_requirements or []) if runbook else [],
        "rollback": {"status": rollback_status, **rollback_info},
        "unresolved_risks": unresolved_risks,
    }


def evaluate_and_persist_recovery_plan(
    db: Session,
    *,
    incident: Incident,
    selected_runbook_id: Optional[uuid.UUID] = None,
    actor_type: str = "system",
    actor_id: Optional[str] = None,
    force: bool = False,
    emit_notifications: bool = True,
) -> tuple[RecoveryPlan, bool]:
    """Run Stage 5 matching, What-If simulation, dry-run preview, and persist a versioned RecoveryPlan.

    Returns (recovery_plan, created_new_revision).
    """
    runbooks = ensure_default_runbooks(db)
    runbooks_by_id = {str(r.id): r for r in runbooks}

    service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    environment = db.get(TargetEnvironment, incident.environment_id) if incident.environment_id else None
    evidence_rows = list(
        db.scalars(
            select(Evidence).where(Evidence.incident_id == incident.id).order_by(Evidence.collected_at.asc())
        ).all()
    )
    latest_inv = db.scalar(
        select(Investigation)
        .where(Investigation.incident_id == incident.id)
        .order_by(desc(Investigation.revision))
        .limit(1)
    )

    match_result = match_runbooks_for_incident(
        db,
        incident=incident,
        service=service,
        evidence_rows=evidence_rows,
        latest_investigation=latest_inv,
        runbooks=runbooks,
    )
    candidates = match_result["candidates"]
    historical_recovery = match_result["historical_recovery"]
    strategy_comparison = _build_strategy_comparison(candidates, runbooks_by_id)

    # Select requested runbook (if valid & enabled) or top candidate
    selected_candidate: Optional[dict[str, Any]] = None
    if selected_runbook_id is not None:
        selected_candidate = next((c for c in candidates if c["runbook_id"] == str(selected_runbook_id)), None)
        if selected_candidate is None and str(selected_runbook_id) in runbooks_by_id:
            # Explicit selection of an enabled runbook even if it scored low
            rb_explicit = runbooks_by_id[str(selected_runbook_id)]
            cap_val = validate_environment_capabilities(
                db,
                organization_id=incident.organization_id,
                environment_id=incident.environment_id,
                required_capabilities=list(rb_explicit.required_capabilities or []),
            )
            selected_candidate = {
                "runbook_id": str(rb_explicit.id),
                "runbook_key": rb_explicit.runbook_key,
                "runbook_name": rb_explicit.name,
                "runbook_version": rb_explicit.version,
                "is_diagnostic_only": rb_explicit.is_diagnostic_only,
                "match_score": 0,
                "match_explanation": "Manually selected runbook for What-If evaluation.",
                "supporting_evidence": [f"E{i + 1:03d}" for i in range(min(len(evidence_rows), 5))],
                "required_capabilities": list(rb_explicit.required_capabilities or []),
                "missing_capabilities": cap_val["missing_capabilities"],
                "missing_evidence": [],
                "capability_validation": cap_val,
                "eligible": cap_val["all_required_satisfied"] and rb_explicit.is_enabled,
                "ineligible_reasons": (
                    [f"Missing capability: {', '.join(cap_val['missing_capabilities'])}"]
                    if not cap_val["all_required_satisfied"]
                    else []
                ),
            }
    if selected_candidate is None and candidates:
        selected_candidate = candidates[0]

    selected_rb = runbooks_by_id.get(selected_candidate["runbook_id"]) if selected_candidate else None
    cap_validation = (
        selected_candidate["capability_validation"]
        if selected_candidate
        else validate_environment_capabilities(
            db,
            organization_id=incident.organization_id,
            environment_id=incident.environment_id,
            required_capabilities=[],
        )
    )

    # Context hash for duplicate prevention
    context_hash = _sha256_json(
        {
            "incident_id": str(incident.id),
            "category": incident.category,
            "severity": incident.severity,
            "service_id": str(service.id) if service else None,
            "service_health": service.health_status if service else None,
            "evidence_ids": [str(e.id) for e in evidence_rows],
            "investigation_rev": latest_inv.revision if latest_inv else None,
            "investigation_status": latest_inv.investigation_status if latest_inv else None,
            "validated_caps": cap_validation.get("validated_capabilities", []),
            "selected_runbook_id": str(selected_rb.id) if selected_rb else None,
            "selected_runbook_version": selected_rb.version if selected_rb else None,
        }
    )

    active_plan = db.scalar(
        select(RecoveryPlan)
        .where(RecoveryPlan.incident_id == incident.id, RecoveryPlan.is_active.is_(True))
        .limit(1)
    )
    if not force and active_plan is not None and active_plan.context_hash == context_hash:
        return active_plan, False

    # Evaluate What-If, preconditions, risk, rollback, duration, dry-run preview
    preconditions_prelim: list[dict[str, Any]] = []
    what_if_prelim = simulate_what_if(
        db,
        incident=incident,
        service=service,
        runbook=selected_rb,
        capability_validation=cap_validation,
        preconditions=preconditions_prelim,
    )
    preconditions = evaluate_preconditions(
        incident=incident,
        environment=environment,
        service=service,
        evidence_rows=evidence_rows,
        runbook=selected_rb,
        capability_validation=cap_validation,
        topology_edge_count=len(what_if_prelim["current_infrastructure"].get("edges", [])) + len(what_if_prelim.get("upstream_dependencies", [])),
    )
    what_if = simulate_what_if(
        db,
        incident=incident,
        service=service,
        runbook=selected_rb,
        capability_validation=cap_validation,
        preconditions=preconditions,
    )
    risk_assessment = assess_preliminary_risk(
        environment=environment,
        service=service,
        runbook=selected_rb,
        preconditions=preconditions,
        direct_dependent_count=len(what_if.get("direct_dependents", [])),
        capability_validation=cap_validation,
    )
    est_seconds, duration_source, duration_range, rollback_status, rollback_info = assess_duration_and_rollback(
        runbook=selected_rb,
        historical_recovery=historical_recovery,
    )
    dry_run = build_dry_run_preview(
        incident=incident,
        environment=environment,
        service=service,
        runbook=selected_rb,
        capability_validation=cap_validation,
        preconditions=preconditions,
        what_if=what_if,
        risk_assessment=risk_assessment,
        rollback_status=rollback_status,
        rollback_info=rollback_info,
    )

    has_unsatisfied_mandatory = any(
        p["mandatory"] and p["status"] != "satisfied" for p in preconditions
    )
    missing_evidence_only = (
        len(evidence_rows) == 0
        or (
            latest_inv is not None
            and latest_inv.investigation_status == InvestigationStatus.INSUFFICIENT_EVIDENCE.value
        )
    )
    missing_capability = not cap_validation.get("all_required_satisfied", True)

    if selected_rb is None or has_unsatisfied_mandatory or (selected_candidate and not selected_candidate.get("eligible", True)):
        plan_status = RecoveryPlanStatus.BLOCKED.value
    elif selected_rb.is_diagnostic_only:
        plan_status = RecoveryPlanStatus.EVALUATED.value
    else:
        plan_status = RecoveryPlanStatus.READY_FOR_SAFETY_EVALUATION.value

    readiness_score = selected_candidate["match_score"] if selected_candidate else 0
    strategy_summary = (
        f"{selected_rb.name} (v{selected_rb.version}) — {selected_candidate['match_explanation']}"
        if selected_rb and selected_candidate
        else "No automated recovery runbook matched; human operator escalation recommended."
    )

    plan_data = {
        "planning_source": match_result["planning_source"],
        "selected_candidate": selected_candidate,
        "candidates": candidates,
        "strategy_comparison": strategy_comparison,
        "capability_validation": cap_validation,
        "preconditions": preconditions,
        "risk_assessment": risk_assessment,
        "what_if_simulation": what_if,
        "dry_run_preview": dry_run,
        "duration_estimate": duration_range,
        "rollback_assessment": {"status": rollback_status, **rollback_info},
        "historical_recovery": historical_recovery,
        "evidence_references": selected_candidate["supporting_evidence"] if selected_candidate else [],
        "verification_requirements": list(selected_rb.verification_requirements or []) if selected_rb else [],
    }
    content_hash = _sha256_json(plan_data)

    # Supersede previous active plan if present
    max_rev = db.scalar(
        select(RecoveryPlan.plan_revision)
        .where(RecoveryPlan.incident_id == incident.id)
        .order_by(desc(RecoveryPlan.plan_revision))
        .limit(1)
    )
    next_revision = (max_rev or 0) + 1
    if active_plan is not None:
        active_plan.is_active = False
        active_plan.status = RecoveryPlanStatus.SUPERSEDED.value
        db.flush()

    new_plan = RecoveryPlan(
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
        service_id=incident.primary_service_id,
        incident_id=incident.id,
        investigation_id=latest_inv.id if latest_inv else None,
        investigation_revision=latest_inv.revision if latest_inv else None,
        runbook_id=selected_rb.id if selected_rb else None,
        runbook_version=selected_rb.version if selected_rb else None,
        plan_revision=next_revision,
        status=plan_status,
        strategy_summary=strategy_summary,
        estimated_duration_seconds=est_seconds,
        risk_level=risk_assessment["risk_level"],
        readiness_score=readiness_score,
        estimated_impact=what_if["temporary_disruption_risk"],
        rollback_available=bool(selected_rb.rollback_available) if selected_rb else False,
        rollback_status=rollback_status,
        duration_source=duration_source,
        content_hash=content_hash,
        context_hash=context_hash,
        is_active=True,
        plan_data=plan_data,
    )
    db.add(new_plan)
    db.flush()

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="recovery_plan_evaluated",
            actor_type=actor_type,
            actor_id=actor_id,
            title=f"Recovery plan rev {next_revision} ({plan_status})",
            description=f"Recovery plan rev {next_revision} ({plan_status}) prepared for {incident.incident_number}",
            event_data={
                "recovery_plan_id": str(new_plan.id),
                "plan_revision": next_revision,
                "status": plan_status,
                "runbook_key": selected_rb.runbook_key if selected_rb else None,
                "content_hash": content_hash,
            },
        )
    )
    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="recovery_plan.evaluated",
        entity_type="recovery_plan",
        entity_id=str(new_plan.id),
        organization_id=incident.organization_id,
        incident_id=incident.id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={
            "plan_revision": next_revision,
            "status": plan_status,
            "runbook_key": selected_rb.runbook_key if selected_rb else None,
            "content_hash": content_hash,
        },
    )

    if emit_notifications and incident.organization_id is not None:
        if next_revision > 1:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="recovery_planning",
                severity=incident.severity,
                title=f"{incident.incident_number}: Recovery plan revised (rev {next_revision})",
                message=strategy_summary,
                fingerprint=f"plan_revised:{incident.id}:{next_revision}",
            )
        elif missing_capability:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="recovery_planning",
                severity=incident.severity,
                title=f"{incident.incident_number}: Recovery plan blocked by missing capability",
                message=f"Required capability missing: {', '.join(cap_validation.get('missing_capabilities', [])) or 'Read-only environment'}",
                fingerprint=f"plan_blocked:{incident.id}:{context_hash[:12]}",
            )
        elif missing_evidence_only:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="recovery_planning",
                severity="medium",
                title=f"{incident.incident_number}: Recovery plan requires additional evidence",
                message="Attach or collect technical observations before recovery planning can proceed.",
                fingerprint=f"plan_needs_evidence:{incident.id}:{context_hash[:12]}",
            )
        else:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="recovery_planning",
                severity=incident.severity,
                title=f"{incident.incident_number}: Recovery plan rev {next_revision} prepared",
                message=strategy_summary,
                fingerprint=f"plan_prepared:{incident.id}:{next_revision}",
            )

    try:
        from app.safety.approval_engine import invalidate_approvals_for_incident
        from app.safety.safety_gate import evaluate_safety_gate

        if next_revision > 1:
            invalidate_approvals_for_incident(db, incident_id=incident.id, new_plan_revision=next_revision)
        evaluate_safety_gate(
            db,
            recovery_plan=new_plan,
            actor_type=actor_type,
            actor_id=actor_id,
        )
    except Exception:
        pass

    return new_plan, True
