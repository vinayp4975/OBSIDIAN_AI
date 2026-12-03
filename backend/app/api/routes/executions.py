import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_csrf,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.execution.engine import execute_rollback, reserve_execution, run_execution
from app.models.enums import ExecutionStatus
from app.models.execution import Execution
from app.models.integrations import InfrastructureConnection
from app.models.recovery import RecoveryPlan
from app.safety.policy_engine import resolve_effective_policy
from app.schemas.execution import ExecutePlanRequest, ExecutionResponse
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["executions"])


@router.get("/executions")
def list_executions(
    organization_id: Optional[uuid.UUID] = None,
    incident_id: Optional[uuid.UUID] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(Execution)
    count_stmt = select(func.count(Execution.id))
    if allowed_org_ids is not None:
        stmt = stmt.where(Execution.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(Execution.organization_id.in_(allowed_org_ids))
    if incident_id is not None:
        stmt = stmt.where(Execution.incident_id == incident_id)
        count_stmt = count_stmt.where(Execution.incident_id == incident_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(db.scalars(stmt.order_by(desc(Execution.created_at)).offset(offset).limit(limit)).all())
    return success_response(
        {
            "items": [ExecutionResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/executions/budgets/status")
def get_execution_budget_and_circuit_status(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    target_org_id = organization_id or (allowed_org_ids[0] if allowed_org_ids else None)
    if target_org_id is not None:
        assert_organization_access(current_user, target_org_id)

    eff = resolve_effective_policy(db, organization_id=target_org_id, environment_id=environment_id)
    cfg = eff["configuration"]

    active_stmt = select(func.count(Execution.id)).where(
        Execution.status.in_([ExecutionStatus.QUEUED.value, ExecutionStatus.RUNNING.value])
    )
    if allowed_org_ids is not None:
        active_stmt = active_stmt.where(Execution.organization_id.in_(allowed_org_ids))
    active_count = int(db.scalar(active_stmt) or 0)

    conn_stmt = select(InfrastructureConnection).where(InfrastructureConnection.connection_mode == "advanced_connect")
    if allowed_org_ids is not None:
        conn_stmt = conn_stmt.where(InfrastructureConnection.organization_id.in_(allowed_org_ids))
    conns = list(db.scalars(conn_stmt).all())

    return success_response(
        {
            "active_executions": active_count,
            "max_concurrent_recoveries_per_env": int(cfg.get("max_concurrent_recoveries_per_env", 1)),
            "max_authorizations_per_incident": int(cfg.get("max_authorizations_per_incident", 3)),
            "is_paused": eff["is_paused"],
            "human_takeover_active": eff["human_takeover_active"],
            "circuit_breakers": [
                {
                    "connection_id": str(c.id),
                    "name": c.name,
                    "circuit_state": c.circuit_state,
                    "consecutive_failures": c.consecutive_failures,
                    "circuit_last_error": c.circuit_last_error,
                }
                for c in conns
            ],
        }
    )


@router.get("/executions/{execution_id}")
def get_execution_detail(
    execution_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exe = db.get(Execution, execution_id)
    if exe is None:
        raise AppError("Execution not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, exe.organization_id)
    return success_response(ExecutionResponse.model_validate(exe).model_dump(mode="json"))


@router.post("/recovery-plans/{plan_id}/execute", status_code=201)
async def execute_recovery_plan(
    plan_id: uuid.UUID,
    payload: ExecutePlanRequest,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    """Reserve and dispatch a controlled recovery execution for an authorized sandbox plan."""
    if current_user.is_project_admin():
        raise AppError(
            "Project Admin cannot execute customer organization recovery plans.",
            status_code=403,
            code="CLIENT_EXECUTION_ONLY",
        )

    plan = db.get(RecoveryPlan, plan_id)
    if plan is None:
        raise AppError("Recovery plan not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, plan.organization_id)

    exe, created = reserve_execution(
        db,
        recovery_plan=plan,
        trigger_source="manual",
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        idempotency_key=payload.idempotency_key,
    )
    db.commit()

    if created:
        exe = await run_execution(db, exe)
        db.commit()
    db.refresh(exe)
    return success_response(
        {
            "execution": ExecutionResponse.model_validate(exe).model_dump(mode="json"),
            "created_new": created,
        },
        status_code=201 if created else 200,
    )


@router.post("/executions/{execution_id}/rollback", status_code=201)
async def rollback_execution(
    execution_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    """Execute a controlled, separately authorized rollback for a reversible sandbox execution."""
    if current_user.is_project_admin():
        raise AppError(
            "Project Admin cannot execute customer organization rollbacks.",
            status_code=403,
            code="CLIENT_EXECUTION_ONLY",
        )

    orig = db.get(Execution, execution_id)
    if orig is None:
        raise AppError("Execution not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, orig.organization_id)

    rb_exe = await execute_rollback(
        db,
        original_execution=orig,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
    )
    db.commit()
    db.refresh(rb_exe)
    return success_response(
        {"rollback_execution": ExecutionResponse.model_validate(rb_exe).model_dump(mode="json")},
        status_code=201,
    )
