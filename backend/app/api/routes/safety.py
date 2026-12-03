import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_csrf,
    require_project_admin,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.auth import TargetEnvironment
from app.models.enums import ApprovalStatus, AuditOutcome, SafetyDecisionType
from app.models.recovery import AgentPolicy, Approval, RecoveryPlan, SafetyDecision
from app.safety.approval_engine import (
    check_stage7_execution_authorization,
    decide_approval,
    expire_outdated_approvals,
)
from app.safety.policy_engine import (
    change_environment_agent_mode,
    ensure_global_policy,
    resolve_effective_policy,
    set_automation_pause,
    set_human_takeover,
    update_global_policy,
    upsert_organization_policy,
)
from app.safety.safety_gate import evaluate_safety_gate
from app.schemas.safety import (
    AgentModeChangeRequest,
    ApprovalDecisionRequest,
    ApprovalResponse,
    AutomationPauseRequest,
    GlobalPolicyUpdateRequest,
    HumanTakeoverRequest,
    OrganizationPolicyUpdateRequest,
    SafetyDecisionResponse,
)
from app.services.org_scope import resolve_read_org_ids, resolve_write_org_and_env
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["safety-approvals"])


@router.get("/policies/global")
def get_global_policy(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    policy = ensure_global_policy(db)
    db.commit()
    return success_response(
        {
            "id": str(policy.id),
            "policy_key": policy.policy_key,
            "name": policy.name,
            "policy_revision": policy.policy_revision,
            "is_paused": policy.is_paused,
            "pause_reason": policy.pause_reason,
            "paused_by": policy.paused_by,
            "paused_at": policy.paused_at.isoformat() if policy.paused_at else None,
            "configuration": policy.policy_configuration,
        }
    )


@router.put("/policies/global")
def put_global_policy(
    payload: GlobalPolicyUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_project_admin),
    _: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    policy = update_global_policy(
        db,
        updates=payload.model_dump(exclude_none=True),
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(policy)
    return success_response(
        {
            "id": str(policy.id),
            "policy_revision": policy.policy_revision,
            "is_paused": policy.is_paused,
            "configuration": policy.policy_configuration,
        }
    )


@router.get("/policies/effective")
def get_effective_policy(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    target_org_id = organization_id or (allowed_org_ids[0] if allowed_org_ids else None)
    if target_org_id is not None:
        assert_organization_access(current_user, target_org_id)
    if environment_id is not None:
        env = db.get(TargetEnvironment, environment_id)
        if env is None:
            raise AppError("Environment not found", status_code=404, code="NOT_FOUND")
        assert_organization_access(current_user, env.organization_id)
        target_org_id = env.organization_id

    eff = resolve_effective_policy(db, organization_id=target_org_id, environment_id=environment_id)
    db.commit()
    return success_response(eff)


@router.put("/policies/organization")
def put_organization_policy(
    payload: OrganizationPolicyUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, payload.organization_id, None, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    updates = payload.model_dump(exclude_none=True, exclude={"organization_id"})
    policy = upsert_organization_policy(
        db,
        organization_id=org_id,
        updates=updates,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response(
        {
            "id": str(policy.id),
            "organization_id": str(org_id),
            "policy_revision": policy.policy_revision,
            "configuration": policy.policy_configuration,
        }
    )


@router.get("/agent-control/status")
def get_agent_control_status(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    env_stmt = select(TargetEnvironment).where(TargetEnvironment.is_active.is_(True))
    if allowed_org_ids is not None:
        env_stmt = env_stmt.where(TargetEnvironment.organization_id.in_(allowed_org_ids))
    environments = list(db.scalars(env_stmt.order_by(TargetEnvironment.created_at.asc())).all())

    selected_env = None
    if environment_id is not None:
        selected_env = next((e for e in environments if e.id == environment_id), None)
        if selected_env is None:
            raise AppError("Environment not found", status_code=404, code="NOT_FOUND")
    elif environments:
        selected_env = environments[0]

    target_org_id = selected_env.organization_id if selected_env else (allowed_org_ids[0] if allowed_org_ids else None)
    eff = resolve_effective_policy(
        db,
        organization_id=target_org_id,
        environment_id=selected_env.id if selected_env else None,
    )

    dec_stmt = select(SafetyDecision).where(SafetyDecision.is_active.is_(True))
    if allowed_org_ids is not None:
        dec_stmt = dec_stmt.where(SafetyDecision.organization_id.in_(allowed_org_ids))
    recent_decisions = list(db.scalars(dec_stmt.order_by(desc(SafetyDecision.created_at)).limit(10)).all())
    db.commit()

    return success_response(
        {
            "environments": [
                {
                    "id": str(e.id),
                    "organization_id": str(e.organization_id),
                    "name": e.name,
                    "environment_type": e.environment_type,
                    "agent_mode": e.agent_mode,
                    "human_takeover_active": e.human_takeover_active,
                    "human_takeover_reason": e.human_takeover_reason,
                    "human_takeover_by": e.human_takeover_by,
                    "human_takeover_at": e.human_takeover_at.isoformat() if e.human_takeover_at else None,
                }
                for e in environments
            ],
            "selected_environment_id": str(selected_env.id) if selected_env else None,
            "effective_policy": eff,
            "recent_decisions": [SafetyDecisionResponse.model_validate(d).model_dump(mode="json") for d in recent_decisions],
        }
    )


@router.post("/agent-control/mode")
def post_agent_mode(
    payload: AgentModeChangeRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    env = db.get(TargetEnvironment, payload.environment_id)
    if env is None:
        raise AppError("Environment not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, env.organization_id)

    updated = change_environment_agent_mode(
        db,
        environment=env,
        target_mode=payload.agent_mode,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        request_id=getattr(request.state, "request_id", None),
    )
    eff = resolve_effective_policy(db, organization_id=env.organization_id, environment_id=env.id)
    db.commit()
    return success_response(
        {
            "environment_id": str(updated.id),
            "agent_mode": updated.agent_mode,
            "effective_policy": eff,
        }
    )


@router.post("/agent-control/pause")
def post_pause_automation(
    payload: AutomationPauseRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if payload.scope == "global":
        if not current_user.is_project_admin():
            raise AppError("Only Project Admin can pause global platform automation.", status_code=403, code="FORBIDDEN")
        policy = set_automation_pause(
            db,
            scope="global",
            paused=True,
            reason=payload.reason,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            request_id=getattr(request.state, "request_id", None),
        )
    else:
        org_id, env_id = resolve_write_org_and_env(current_user, payload.organization_id, payload.environment_id, db)
        policy = set_automation_pause(
            db,
            scope=payload.scope,
            paused=True,
            reason=payload.reason,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            organization_id=org_id,
            environment_id=env_id,
            request_id=getattr(request.state, "request_id", None),
        )
    db.commit()
    return success_response({"is_paused": policy.is_paused, "scope": policy.scope, "pause_reason": policy.pause_reason})


@router.post("/agent-control/resume")
def post_resume_automation(
    payload: AutomationPauseRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if payload.scope == "global":
        if not current_user.is_project_admin():
            raise AppError("Only Project Admin can resume global platform automation.", status_code=403, code="FORBIDDEN")
        policy = set_automation_pause(
            db,
            scope="global",
            paused=False,
            reason=None,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            request_id=getattr(request.state, "request_id", None),
        )
    else:
        org_id, env_id = resolve_write_org_and_env(current_user, payload.organization_id, payload.environment_id, db)
        policy = set_automation_pause(
            db,
            scope=payload.scope,
            paused=False,
            reason=None,
            actor_type=current_user.actor_type,
            actor_id=current_user.actor_id,
            organization_id=org_id,
            environment_id=env_id,
            request_id=getattr(request.state, "request_id", None),
        )
    db.commit()
    return success_response({"is_paused": policy.is_paused, "scope": policy.scope})


@router.post("/agent-control/takeover")
def post_human_takeover(
    payload: HumanTakeoverRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    env = db.get(TargetEnvironment, payload.environment_id)
    if env is None:
        raise AppError("Environment not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, env.organization_id)
    updated = set_human_takeover(
        db,
        environment=env,
        active=True,
        reason=payload.reason,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response(
        {
            "environment_id": str(updated.id),
            "human_takeover_active": updated.human_takeover_active,
            "human_takeover_reason": updated.human_takeover_reason,
        }
    )


@router.post("/agent-control/release")
def post_release_takeover(
    payload: HumanTakeoverRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    env = db.get(TargetEnvironment, payload.environment_id)
    if env is None:
        raise AppError("Environment not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, env.organization_id)
    updated = set_human_takeover(
        db,
        environment=env,
        active=False,
        reason=None,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"environment_id": str(updated.id), "human_takeover_active": updated.human_takeover_active})


@router.post("/recovery-plans/{plan_id}/safety-evaluate")
def post_safety_evaluate(
    plan_id: uuid.UUID,
    force: bool = True,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    plan = db.get(RecoveryPlan, plan_id)
    if plan is None:
        raise AppError("Recovery plan not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, plan.organization_id)
    decision, created = evaluate_safety_gate(
        db,
        recovery_plan=plan,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        force=force,
    )
    db.commit()
    db.refresh(decision)
    return success_response(
        {
            "safety_decision": SafetyDecisionResponse.model_validate(decision).model_dump(mode="json"),
            "created_new": created,
        }
    )


@router.get("/recovery-plans/{plan_id}/safety-decision")
def get_plan_safety_decision(
    plan_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.get(RecoveryPlan, plan_id)
    if plan is None:
        raise AppError("Recovery plan not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, plan.organization_id)
    decision = db.scalar(
        select(SafetyDecision)
        .where(SafetyDecision.recovery_plan_id == plan.id, SafetyDecision.is_active.is_(True))
        .limit(1)
    )
    return success_response(
        {"safety_decision": SafetyDecisionResponse.model_validate(decision).model_dump(mode="json") if decision else None}
    )


@router.get("/recovery-plans/{plan_id}/execution-authorization")
def get_stage7_authorization_contract(
    plan_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.get(RecoveryPlan, plan_id)
    if plan is None:
        raise AppError("Recovery plan not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, plan.organization_id)
    result = check_stage7_execution_authorization(db, recovery_plan_id=plan.id)
    db.commit()
    return success_response(result)


@router.get("/approvals")
def list_approvals(
    organization_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expire_outdated_approvals(db)
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    stmt = select(Approval)
    count_stmt = select(func.count(Approval.id))
    if allowed_org_ids is not None:
        stmt = stmt.where(Approval.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(Approval.organization_id.in_(allowed_org_ids))
    if status and status != "all":
        stmt = stmt.where(Approval.status == status)
        count_stmt = count_stmt.where(Approval.status == status)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(db.scalars(stmt.order_by(desc(Approval.requested_at)).offset(offset).limit(limit)).all())

    # Counts by status for summary tabs
    counts: dict[str, int] = {}
    for st in [
        ApprovalStatus.PENDING.value,
        ApprovalStatus.APPROVED.value,
        ApprovalStatus.REJECTED.value,
        ApprovalStatus.EXPIRED.value,
        ApprovalStatus.SUPERSEDED.value,
    ]:
        c_stmt = select(func.count(Approval.id)).where(Approval.status == st)
        if allowed_org_ids is not None:
            c_stmt = c_stmt.where(Approval.organization_id.in_(allowed_org_ids))
        counts[st] = int(db.scalar(c_stmt) or 0)

    db.commit()
    return success_response(
        {
            "items": [ApprovalResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "counts": counts,
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/approvals/{approval_id}")
def get_approval_detail(
    approval_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expire_outdated_approvals(db)
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise AppError("Approval request not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, approval.organization_id)
    plan = db.get(RecoveryPlan, approval.recovery_plan_id)
    decision = db.scalar(
        select(SafetyDecision).where(
            SafetyDecision.recovery_plan_id == approval.recovery_plan_id,
            SafetyDecision.is_active.is_(True),
        )
    )
    db.commit()
    return success_response(
        {
            "approval": ApprovalResponse.model_validate(approval).model_dump(mode="json"),
            "plan_data": plan.plan_data if plan else {},
            "safety_decision": SafetyDecisionResponse.model_validate(decision).model_dump(mode="json") if decision else None,
        }
    )


@router.post("/approvals/{approval_id}/decide")
def post_decide_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    result = decide_approval(
        db,
        approval_id=approval_id,
        decision=payload.decision,
        reason=payload.reason,
        current_user=current_user,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(result["approval"])
    db.refresh(result["safety_decision"])
    return success_response(
        {
            "approval": ApprovalResponse.model_validate(result["approval"]).model_dump(mode="json"),
            "safety_decision": SafetyDecisionResponse.model_validate(result["safety_decision"]).model_dump(mode="json"),
        }
    )


@router.get("/safety/activity")
def get_safety_activity(
    current_user: AuthenticatedUser = Depends(require_project_admin),
    db: Session = Depends(get_db),
):
    total = int(db.scalar(select(func.count(SafetyDecision.id))) or 0)
    blocked = int(
        db.scalar(
            select(func.count(SafetyDecision.id)).where(
                SafetyDecision.decision == SafetyDecisionType.BLOCKED.value
            )
        )
        or 0
    )
    approval_required = int(
        db.scalar(
            select(func.count(SafetyDecision.id)).where(
                SafetyDecision.decision == SafetyDecisionType.APPROVAL_REQUIRED.value
            )
        )
        or 0
    )
    authorized = int(
        db.scalar(
            select(func.count(SafetyDecision.id)).where(
                SafetyDecision.decision == SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value
            )
        )
        or 0
    )
    global_policy = ensure_global_policy(db)
    db.commit()
    return success_response(
        {
            "total_evaluations": total,
            "blocked_count": blocked,
            "approval_required_count": approval_required,
            "authorized_count": authorized,
            "global_policy_revision": global_policy.policy_revision,
            "global_is_paused": global_policy.is_paused,
        }
    )
