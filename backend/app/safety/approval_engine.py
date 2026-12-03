import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.auth import AuthenticatedUser, assert_organization_access
from app.core.exceptions import AppError
from app.models.enums import ApprovalStatus, AuditOutcome, PolicyType, SafetyDecisionType
from app.models.incident import Incident
from app.models.recovery import Approval, RecoveryPlan, SafetyDecision
from app.safety.policy_engine import resolve_effective_policy
from app.safety.safety_gate import evaluate_safety_gate
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification


def expire_outdated_approvals(db: Session) -> int:
    """Server-side approval expiration check. Never relies on frontend clocks."""
    now = datetime.now(timezone.utc)
    expired_rows = list(
        db.scalars(
            select(Approval).where(
                Approval.status == ApprovalStatus.PENDING.value,
                Approval.expires_at.is_not(None),
                Approval.expires_at <= now,
            )
        ).all()
    )
    for row in expired_rows:
        row.status = ApprovalStatus.EXPIRED.value
        record_audit_event(
            db,
            actor_type="system",
            actor_id="approval_expiry",
            action="approval.expired",
            entity_type="approval",
            entity_id=str(row.id),
            organization_id=row.organization_id,
            incident_id=row.incident_id,
            outcome=AuditOutcome.SUCCESS.value,
            event_data={"plan_revision": row.plan_revision},
        )
        if row.organization_id is not None:
            emit_notification(
                db,
                organization_id=row.organization_id,
                incident_id=row.incident_id,
                environment_id=row.environment_id,
                category="approval_expired",
                severity="medium",
                title="Recovery approval request expired",
                message=f"Pending approval for {row.requested_action or 'recovery plan'} (rev {row.plan_revision}) expired.",
                fingerprint=f"approval_expired:{row.id}",
            )
    if expired_rows:
        db.flush()
    return len(expired_rows)


def invalidate_approvals_for_incident(
    db: Session,
    *,
    incident_id: uuid.UUID,
    new_plan_revision: int,
) -> int:
    """Supersede any pending/approved approvals from older plan revisions."""
    rows = list(
        db.scalars(
            select(Approval).where(
                Approval.incident_id == incident_id,
                Approval.plan_revision < new_plan_revision,
                Approval.status.in_([ApprovalStatus.PENDING.value, ApprovalStatus.APPROVED.value]),
            )
        ).all()
    )
    for row in rows:
        row.status = ApprovalStatus.SUPERSEDED.value
        if row.organization_id is not None:
            emit_notification(
                db,
                organization_id=row.organization_id,
                incident_id=row.incident_id,
                environment_id=row.environment_id,
                category="approval_invalidated",
                severity="medium",
                title="Recovery approval invalidated by revised plan",
                message=f"Approval for plan rev {row.plan_revision} was superseded by rev {new_plan_revision}.",
                fingerprint=f"approval_superseded:{row.id}:{new_plan_revision}",
            )
    if rows:
        db.flush()
    return len(rows)


def decide_approval(
    db: Session,
    *,
    approval_id: uuid.UUID,
    decision: str,
    reason: Optional[str],
    current_user: AuthenticatedUser,
    request_id: Optional[str] = None,
) -> dict[str, Any]:
    """Transaction-safe approval or rejection bound to exact plan revision and content hash.

    Never executes infrastructure recovery actions.
    """
    if decision not in {"approve", "reject"}:
        raise AppError("Decision must be 'approve' or 'reject'.", status_code=422, code="INVALID_DECISION")

    # Project Admin cannot bypass customer approval workflow
    if current_user.is_project_admin():
        raise AppError(
            "Only authorized Client Admin users may approve or reject organization recovery plans.",
            status_code=403,
            code="CLIENT_APPROVAL_ONLY",
        )

    approval = db.scalar(select(Approval).where(Approval.id == approval_id).with_for_update())
    if approval is None:
        raise AppError("Approval request not found.", status_code=404, code="NOT_FOUND")

    assert_organization_access(current_user, approval.organization_id)

    now = datetime.now(timezone.utc)
    if approval.status != ApprovalStatus.PENDING.value:
        raise AppError(
            f"Approval request is already '{approval.status}' and cannot be decided again.",
            status_code=409,
            code="APPROVAL_NOT_PENDING",
        )

    if approval.expires_at is not None and approval.expires_at <= now:
        approval.status = ApprovalStatus.EXPIRED.value
        db.commit()
        raise AppError("Approval request has expired; fresh evaluation is required.", status_code=409, code="APPROVAL_EXPIRED")

    plan = db.get(RecoveryPlan, approval.recovery_plan_id)
    if plan is None or not plan.is_active or plan.plan_revision != approval.plan_revision or plan.content_hash != approval.plan_content_hash:
        approval.status = ApprovalStatus.SUPERSEDED.value
        db.commit()
        raise AppError(
            "Recovery plan has changed or been superseded; this approval is no longer valid.",
            status_code=409,
            code="PLAN_REVISION_MISMATCH",
        )

    effective = resolve_effective_policy(
        db,
        organization_id=approval.organization_id,
        environment_id=approval.environment_id,
    )
    if approval.policy_revision != effective["policy_revision"]:
        approval.status = ApprovalStatus.SUPERSEDED.value
        db.commit()
        raise AppError(
            "Applicable safety policy has changed since this request was created; re-evaluation required.",
            status_code=409,
            code="POLICY_REVISION_MISMATCH",
        )

    if decision == "reject":
        approval.status = ApprovalStatus.REJECTED.value
        approval.decided_by = current_user.actor_id
        approval.decision_reason = reason
        approval.decided_at = now
        safety_decision, _ = evaluate_safety_gate(
            db,
            recovery_plan=plan,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            force=True,
        )
        record_audit_event(
            db,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            action="approval.rejected",
            entity_type="approval",
            entity_id=str(approval.id),
            organization_id=approval.organization_id,
            incident_id=approval.incident_id,
            outcome=AuditOutcome.SUCCESS.value,
            event_data={"plan_revision": approval.plan_revision, "reason": reason},
            request_id=request_id,
        )
        if approval.organization_id is not None:
            emit_notification(
                db,
                organization_id=approval.organization_id,
                incident_id=approval.incident_id,
                environment_id=approval.environment_id,
                category="approval_rejected",
                severity="medium",
                title=f"Recovery approval rejected (rev {approval.plan_revision})",
                message=reason or "Client Admin rejected the proposed recovery plan.",
                fingerprint=f"approval_rejected:{approval.id}",
            )
        db.flush()
        return {"approval": approval, "safety_decision": safety_decision}

    # Approve: mark approved, then re-run Safety Gate to confirm zero hard-block conditions
    approval.status = ApprovalStatus.APPROVED.value
    approval.decided_by = current_user.actor_id
    approval.decision_reason = reason
    approval.decided_at = now
    db.flush()

    safety_decision, _ = evaluate_safety_gate(
        db,
        recovery_plan=plan,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        force=True,
    )
    if safety_decision.decision != SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value:
        # Mandatory safety check failed — never allow approval to bypass hard-block
        approval.status = ApprovalStatus.CANCELLED.value
        approval.decision_reason = f"Authorization blocked by Safety Gate: {safety_decision.decision_data.get('explanation')}"
        db.commit()
        raise AppError(
            safety_decision.decision_data.get("explanation") or "Mandatory safety checks failed during approval.",
            status_code=422,
            code="SAFETY_HARD_BLOCK",
        )

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="approval.granted",
        entity_type="approval",
        entity_id=str(approval.id),
        organization_id=approval.organization_id,
        incident_id=approval.incident_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={
            "plan_revision": approval.plan_revision,
            "plan_content_hash": approval.plan_content_hash,
            "policy_revision": approval.policy_revision,
        },
        request_id=request_id,
    )
    if approval.organization_id is not None:
        emit_notification(
            db,
            organization_id=approval.organization_id,
            incident_id=approval.incident_id,
            environment_id=approval.environment_id,
            category="approval_granted",
            severity="low",
            title=f"Recovery plan approved (rev {approval.plan_revision}) — execution not started",
            message="Client Admin approved this exact plan revision. Future execution awaits Stage 7.",
            fingerprint=f"approval_granted:{approval.id}",
        )
    db.flush()
    return {"approval": approval, "safety_decision": safety_decision}


def check_stage7_execution_authorization(
    db: Session,
    *,
    recovery_plan_id: uuid.UUID,
) -> dict[str, Any]:
    """Server-side Stage 7 execution authorization contract (read-only verification).

    Re-evaluates plan integrity, policy revision, operating mode, pause/takeover state,
    capabilities, budgets, and valid non-expired approval.
    """
    plan = db.get(RecoveryPlan, recovery_plan_id)
    if plan is None:
        return {"authorized": False, "reason_codes": ["PLAN_NOT_FOUND"], "explanation": "Recovery plan not found."}

    decision, _ = evaluate_safety_gate(
        db,
        recovery_plan=plan,
        actor_type="system",
        actor_id="stage7_auth_check",
        force=True,
    )
    authorized = decision.decision == SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value
    return {
        "authorized": authorized,
        "decision": decision.decision,
        "recovery_plan_id": str(plan.id),
        "plan_revision": plan.plan_revision,
        "plan_content_hash": plan.content_hash,
        "policy_revision": decision.policy_revision,
        "agent_mode": decision.agent_mode,
        "approval_required": decision.approval_required,
        "valid_until": decision.valid_until.isoformat() if decision.valid_until else None,
        "reason_codes": [c["code"] for c in (decision.decision_data or {}).get("failed_checks", [])],
        "explanation": (decision.decision_data or {}).get("explanation"),
    }
