import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.execution.action_registry import ACTION_REGISTRY, validate_action_for_execution
from app.execution.circuit_breaker import (
    is_circuit_allowing_dispatch,
    record_circuit_failure,
    record_circuit_success,
)
from app.execution.client_adapter import dispatch_recovery_action, dispatch_rollback_action
from app.models.auth import TargetEnvironment
from app.models.enums import (
    AuditOutcome,
    EnvironmentType,
    ExecutionStatus,
    ExecutionStepStatus,
    IncidentStatus,
    PolicyType,
    RiskLevel,
    SafetyDecisionType,
)
from app.models.execution import Execution, ExecutionStep
from app.models.incident import Incident, IncidentEvent
from app.models.integrations import InfrastructureConnection
from app.models.recovery import Approval, RecoveryPlan, Runbook, SafetyDecision
from app.models.service import Service
from app.recovery.capability_validator import validate_environment_capabilities
from app.safety.approval_engine import check_stage7_execution_authorization
from app.safety.policy_engine import resolve_effective_policy
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification


def _get_active_advanced_connection(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID],
    environment_id: Optional[uuid.UUID],
) -> Optional[InfrastructureConnection]:
    if organization_id is None or environment_id is None:
        return None
    return db.scalar(
        select(InfrastructureConnection)
        .where(
            InfrastructureConnection.organization_id == organization_id,
            InfrastructureConnection.environment_id == environment_id,
            InfrastructureConnection.connection_mode == "advanced_connect",
            InfrastructureConnection.status == "connected",
        )
        .limit(1)
    )


def reserve_execution(
    db: Session,
    *,
    recovery_plan: RecoveryPlan,
    trigger_source: str = "manual",
    actor_type: str = "operator",
    actor_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[Execution, bool]:
    """Transaction-safe atomic execution reservation.

    Returns (execution, created_new). Raises AppError on any authorization or safety block.
    Never performs external HTTP requests inside the reservation transaction.
    """
    idem_key = idempotency_key or f"exec:{recovery_plan.id}:rev{recovery_plan.plan_revision}"
    existing_by_key = db.scalar(select(Execution).where(Execution.idempotency_key == idem_key))
    if existing_by_key is not None:
        return existing_by_key, False

    existing_active = db.scalar(
        select(Execution).where(
            Execution.incident_id == recovery_plan.incident_id,
            Execution.is_active.is_(True),
            Execution.is_rollback.is_(False),
        )
    )
    if existing_active is not None:
        return existing_active, False

    environment = db.get(TargetEnvironment, recovery_plan.environment_id) if recovery_plan.environment_id else None
    if environment is None or environment.environment_type == EnvironmentType.PRODUCTION.value:
        raise AppError(
            "Stage 7 recovery execution is restricted to explicitly authorized non-production sandbox environments.",
            status_code=422,
            code="PRODUCTION_EXECUTION_FORBIDDEN",
        )

    auth_result = check_stage7_execution_authorization(db, recovery_plan_id=recovery_plan.id)
    if not auth_result["authorized"]:
        raise AppError(
            auth_result.get("explanation") or "Recovery plan is not authorized for execution.",
            status_code=422,
            code="EXECUTION_NOT_AUTHORIZED",
        )

    runbook = db.get(Runbook, recovery_plan.runbook_id) if recovery_plan.runbook_id else None
    if runbook is None or not runbook.is_enabled:
        raise AppError("Bound runbook is missing or disabled.", status_code=422, code="RUNBOOK_UNAVAILABLE")

    service = db.get(Service, recovery_plan.service_id) if recovery_plan.service_id else None
    conn = _get_active_advanced_connection(
        db,
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
    )
    if not runbook.is_diagnostic_only:
        if conn is None:
            raise AppError("Active Advanced Connect integration is required for execution.", status_code=422, code="NO_ACTIVE_CONNECTION")
        allowed_cb, cb_reason = is_circuit_allowing_dispatch(db, conn)
        if not allowed_cb:
            raise AppError(cb_reason, status_code=422, code="CIRCUIT_BREAKER_OPEN")

    cap_val = validate_environment_capabilities(
        db,
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
        required_capabilities=list(runbook.required_capabilities or []),
    )
    validated_caps = cap_val.get("validated_capabilities", [])
    for step in runbook.steps:
        validate_action_for_execution(
            step.action_key,
            service_type=service.service_type if service else None,
            validated_capabilities=validated_caps,
        )

    approval = db.scalar(
        select(Approval)
        .where(
            Approval.recovery_plan_id == recovery_plan.id,
            Approval.plan_revision == recovery_plan.plan_revision,
            Approval.status == "approved",
        )
        .limit(1)
    )

    rollback_eligible = any(
        ACTION_REGISTRY.get(s.action_key) and ACTION_REGISTRY[s.action_key].rollback_action_key is not None
        for s in runbook.steps
    )

    exe = Execution(
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
        service_id=recovery_plan.service_id,
        incident_id=recovery_plan.incident_id,
        recovery_plan_id=recovery_plan.id,
        runbook_id=runbook.id,
        approval_id=approval.id if approval else None,
        plan_revision=recovery_plan.plan_revision,
        plan_content_hash=recovery_plan.content_hash,
        policy_revision=auth_result["policy_revision"],
        agent_mode=auth_result["agent_mode"],
        trigger_source=trigger_source,
        status=ExecutionStatus.QUEUED.value,
        idempotency_key=idem_key,
        rollback_eligible=rollback_eligible,
        is_active=True,
        authorization_snapshot=auth_result,
    )
    db.add(exe)
    db.flush()

    for step in sorted(runbook.steps, key=lambda x: x.step_order):
        db.add(
            ExecutionStep(
                execution_id=exe.id,
                runbook_step_id=step.id,
                step_order=step.step_order,
                title=step.title,
                action_key=step.action_key,
                idempotency_key=f"{idem_key}:step{step.step_order}",
                status=ExecutionStepStatus.PENDING.value,
                attempt_number=1,
            )
        )
    db.flush()

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="execution.reserved",
        entity_type="execution",
        entity_id=str(exe.id),
        organization_id=exe.organization_id,
        incident_id=exe.incident_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={
            "plan_revision": exe.plan_revision,
            "idempotency_key": exe.idempotency_key,
            "trigger_source": trigger_source,
        },
    )
    if exe.organization_id is not None:
        emit_notification(
            db,
            organization_id=exe.organization_id,
            incident_id=exe.incident_id,
            environment_id=exe.environment_id,
            category="execution_queued",
            severity="medium",
            title=f"Authorized recovery queued (Plan rev {exe.plan_revision})",
            message=f"Execution {str(exe.id)[:8]} reserved and queued for controlled dispatch.",
            fingerprint=f"exec_queued:{exe.id}",
        )
    db.flush()
    return exe, True


async def run_execution(
    db: Session,
    execution: Execution,
    *,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> Execution:
    """Execute reserved steps sequentially with pre-step revalidation, bounded retries, and Stage 8 handoff.

    Never resolves an incident automatically upon action completion.
    """
    if execution.status not in {ExecutionStatus.QUEUED.value, ExecutionStatus.PENDING.value}:
        return execution

    now = datetime.now(timezone.utc)
    execution.status = ExecutionStatus.RUNNING.value
    execution.started_at = now
    db.flush()

    plan = db.get(RecoveryPlan, execution.recovery_plan_id) if execution.recovery_plan_id else None
    service = db.get(Service, execution.service_id) if execution.service_id else None
    incident = db.get(Incident, execution.incident_id)
    conn = _get_active_advanced_connection(
        db,
        organization_id=execution.organization_id,
        environment_id=execution.environment_id,
    )

    if execution.organization_id is not None:
        emit_notification(
            db,
            organization_id=execution.organization_id,
            incident_id=execution.incident_id,
            environment_id=execution.environment_id,
            category="execution_started",
            severity="medium",
            title=f"Recovery execution started ({service.name if service else 'Service'})",
            message=f"Executing plan rev {execution.plan_revision}.",
            fingerprint=f"exec_started:{execution.id}",
        )

    steps = list(
        db.scalars(
            select(ExecutionStep)
            .where(ExecutionStep.execution_id == execution.id)
            .order_by(ExecutionStep.step_order.asc())
        ).all()
    )

    for step in steps:
        # 1. Re-check pause, human takeover, and authorization before every step
        eff = resolve_effective_policy(
            db,
            organization_id=execution.organization_id,
            environment_id=execution.environment_id,
        )
        if eff["is_paused"] or eff["human_takeover_active"]:
            reason = (
                f"Human takeover active: {eff.get('human_takeover_reason')}"
                if eff["human_takeover_active"]
                else f"Automation paused: {eff.get('pause_reason')}"
            )
            step.status = ExecutionStepStatus.BLOCKED.value
            step.error_message = reason
            execution.status = ExecutionStatus.PAUSED.value if eff["is_paused"] else ExecutionStatus.BLOCKED.value
            execution.error_summary = reason
            execution.completed_at = datetime.now(timezone.utc)
            execution.is_active = False
            db.flush()
            return execution

        defn = ACTION_REGISTRY.get(step.action_key)
        if defn is None:
            step.status = ExecutionStepStatus.FAILED.value
            step.error_message = f"Unregistered action key '{step.action_key}'."
            execution.status = ExecutionStatus.FAILED.value
            execution.error_summary = step.error_message
            execution.completed_at = datetime.now(timezone.utc)
            execution.is_active = False
            db.flush()
            return execution

        step.status = ExecutionStepStatus.RUNNING.value
        step.started_at = datetime.now(timezone.utc)

        if not defn.is_mutating:
            step.status = ExecutionStepStatus.SUCCEEDED.value
            step.result_data = {"read_only_check": True, "action_key": step.action_key}
            step.completed_at = datetime.now(timezone.utc)
            step.duration_ms = 5
            db.flush()
            continue

        if conn is None or service is None:
            step.status = ExecutionStepStatus.BLOCKED.value
            step.error_message = "Missing active Advanced Connect integration or target service."
            execution.status = ExecutionStatus.BLOCKED.value
            execution.error_summary = step.error_message
            execution.completed_at = datetime.now(timezone.utc)
            execution.is_active = False
            db.flush()
            return execution

        allowed_cb, cb_reason = is_circuit_allowing_dispatch(db, conn)
        if not allowed_cb:
            step.status = ExecutionStepStatus.BLOCKED.value
            step.error_message = cb_reason
            execution.status = ExecutionStatus.BLOCKED.value
            execution.error_summary = cb_reason
            execution.completed_at = datetime.now(timezone.utc)
            execution.is_active = False
            db.flush()
            return execution

        # Mark dispatched BEFORE external network call
        step.dispatched = True
        db.flush()

        max_attempts = 1 + (defn.max_retries if defn.retry_safe else 0)
        last_res: dict[str, Any] = {}
        for attempt in range(1, max_attempts + 1):
            step.attempt_number = attempt
            last_res = await dispatch_recovery_action(
                conn,
                action_key=step.action_key,
                service_key=(service.metadata_json or {}).get("external_service_key") or service.service_key,
                parameters={},
                execution_id=str(execution.id),
                idempotency_key=step.idempotency_key or f"{execution.id}:{step.step_order}",
                timeout_seconds=min(15, defn.max_duration_seconds),
                transport=transport,
            )
            if last_res["status"] == "succeeded":
                break
            if last_res["status"] == "uncertain" or not last_res.get("retryable"):
                break
            if attempt < max_attempts:
                # Re-check pause/takeover before retry
                eff_retry = resolve_effective_policy(
                    db,
                    organization_id=execution.organization_id,
                    environment_id=execution.environment_id,
                )
                if eff_retry["is_paused"] or eff_retry["human_takeover_active"]:
                    last_res = {"status": "failed", "error": "Paused or human takeover activated before retry."}
                    break
                await asyncio.sleep(0.05)

        step.completed_at = datetime.now(timezone.utc)
        step.duration_ms = last_res.get("duration_ms")
        step.external_operation_id = last_res.get("external_operation_id")

        if last_res.get("status") == "succeeded":
            record_circuit_success(db, conn)
            step.status = ExecutionStepStatus.SUCCEEDED.value
            step.result_data = last_res.get("sanitized_result", {})
            if last_res.get("pre_action_state"):
                execution.pre_action_state = last_res["pre_action_state"]
            record_audit_event(
                db,
                actor_type="agent",
                actor_id="execution_engine",
                action="execution.step_succeeded",
                entity_type="execution_step",
                entity_id=str(step.id),
                organization_id=execution.organization_id,
                incident_id=execution.incident_id,
                outcome=AuditOutcome.SUCCESS.value,
                event_data={"action_key": step.action_key, "attempt": step.attempt_number},
            )
            db.flush()
            continue

        if last_res.get("status") == "uncertain":
            step.status = ExecutionStepStatus.OUTCOME_UNCERTAIN.value
            step.uncertain_outcome = True
            step.error_message = last_res.get("error")
            execution.status = ExecutionStatus.OUTCOME_UNCERTAIN.value
            execution.error_summary = last_res.get("error")
            execution.completed_at = datetime.now(timezone.utc)
            execution.is_active = False
            if execution.organization_id is not None:
                emit_notification(
                    db,
                    organization_id=execution.organization_id,
                    incident_id=execution.incident_id,
                    environment_id=execution.environment_id,
                    category="execution_uncertain",
                    severity="high",
                    title="Recovery action outcome uncertain — operator review required",
                    message=last_res.get("error") or "Timed out awaiting external action confirmation.",
                    fingerprint=f"exec_uncertain:{execution.id}",
                )
            db.flush()
            return execution

        # Permanent or retry-exhausted failure
        err_msg = last_res.get("error") or "Action execution failed."
        record_circuit_failure(db, conn, error_message=err_msg, incident_id=execution.incident_id)
        step.status = ExecutionStepStatus.FAILED.value
        step.error_message = err_msg
        execution.status = ExecutionStatus.FAILED.value
        execution.error_summary = err_msg
        execution.completed_at = datetime.now(timezone.utc)
        execution.is_active = False
        if execution.organization_id is not None:
            emit_notification(
                db,
                organization_id=execution.organization_id,
                incident_id=execution.incident_id,
                environment_id=execution.environment_id,
                category="execution_failed",
                severity="high",
                title="Recovery execution failed",
                message=err_msg,
                fingerprint=f"exec_failed:{execution.id}",
            )
        db.flush()
        return execution

    # All steps completed -> Awaiting Stage 8 Independent Verification (NEVER resolve incident here!)
    completed_at = datetime.now(timezone.utc)
    execution.status = ExecutionStatus.AWAITING_VERIFICATION.value
    execution.completed_at = completed_at
    execution.is_active = False
    execution.verification_handoff = {
        "execution_id": str(execution.id),
        "incident_id": str(execution.incident_id),
        "service_id": str(execution.service_id) if execution.service_id else None,
        "pre_action_state": execution.pre_action_state,
        "verification_requirements": (plan.plan_data or {}).get("verification_requirements", []) if plan else [],
        "action_completed_at": completed_at.isoformat(),
        "awaiting_stage8_verification": True,
    }

    if incident is not None and incident.status != IncidentStatus.RESOLVED.value:
        incident.status = IncidentStatus.VERIFYING.value
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="execution_awaiting_verification",
                actor_type="agent",
                actor_id="execution_engine",
                title="Recovery action completed — awaiting independent verification",
                description="Controlled sandbox action completed; Stage 8 verification must confirm health before resolution.",
                event_data={"execution_id": str(execution.id)},
            )
        )

    record_audit_event(
        db,
        actor_type="agent",
        actor_id="execution_engine",
        action="execution.awaiting_verification",
        entity_type="execution",
        entity_id=str(execution.id),
        organization_id=execution.organization_id,
        incident_id=execution.incident_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"plan_revision": execution.plan_revision},
    )
    if execution.organization_id is not None:
        emit_notification(
            db,
            organization_id=execution.organization_id,
            incident_id=execution.incident_id,
            environment_id=execution.environment_id,
            category="execution_awaiting_verification",
            severity="low",
            title="Recovery action completed — awaiting independent verification",
            message=f"Execution {str(execution.id)[:8]} finished. Incident remains open pending Stage 8 verification.",
            fingerprint=f"exec_verify:{execution.id}",
        )
    db.flush()
    return execution


async def execute_rollback(
    db: Session,
    *,
    original_execution: Execution,
    actor_type: str = "operator",
    actor_id: Optional[str] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> Execution:
    """Execute a controlled, separately evaluated rollback for a reversible sandbox action."""
    if not original_execution.rollback_eligible:
        raise AppError("This execution does not have a supported rollback action.", status_code=422, code="ROLLBACK_UNAVAILABLE")
    if original_execution.status == ExecutionStatus.OUTCOME_UNCERTAIN.value:
        raise AppError("Cannot automatically rollback an execution with uncertain outcome.", status_code=422, code="UNCERTAIN_OUTCOME_NO_ROLLBACK")

    idem_key = f"rollback:{original_execution.id}"
    existing = db.scalar(select(Execution).where(Execution.idempotency_key == idem_key))
    if existing is not None:
        return existing

    eff = resolve_effective_policy(
        db,
        organization_id=original_execution.organization_id,
        environment_id=original_execution.environment_id,
    )
    if eff["is_paused"] or eff["human_takeover_active"]:
        raise AppError("Rollback blocked while automation is paused or human takeover is active.", status_code=422, code="CONTROLS_BLOCKED")

    service = db.get(Service, original_execution.service_id) if original_execution.service_id else None
    conn = _get_active_advanced_connection(
        db,
        organization_id=original_execution.organization_id,
        environment_id=original_execution.environment_id,
    )
    if conn is None or service is None:
        raise AppError("Active Advanced Connect integration and service are required for rollback.", status_code=422, code="NO_ACTIVE_CONNECTION")

    # Find reversible step
    orig_steps = list(
        db.scalars(select(ExecutionStep).where(ExecutionStep.execution_id == original_execution.id)).all()
    )
    rb_action_key: Optional[str] = None
    for st in orig_steps:
        defn = ACTION_REGISTRY.get(st.action_key)
        if defn and defn.rollback_action_key:
            rb_action_key = defn.rollback_action_key
            break
    if rb_action_key is None:
        raise AppError("No registered rollback action found for execution steps.", status_code=422, code="ROLLBACK_UNAVAILABLE")

    rb_exe = Execution(
        organization_id=original_execution.organization_id,
        environment_id=original_execution.environment_id,
        service_id=original_execution.service_id,
        incident_id=original_execution.incident_id,
        recovery_plan_id=original_execution.recovery_plan_id,
        runbook_id=original_execution.runbook_id,
        plan_revision=original_execution.plan_revision,
        plan_content_hash=original_execution.plan_content_hash,
        policy_revision=eff["policy_revision"],
        agent_mode=eff["agent_mode"],
        trigger_source="rollback",
        parent_execution_id=original_execution.id,
        is_rollback=True,
        rollback_eligible=False,
        is_active=False,
        status=ExecutionStatus.ROLLBACK_RUNNING.value,
        idempotency_key=idem_key,
        pre_action_state=original_execution.pre_action_state,
        started_at=datetime.now(timezone.utc),
    )
    db.add(rb_exe)
    db.flush()

    res = await dispatch_rollback_action(
        conn,
        rollback_action_key=rb_action_key,
        service_key=(service.metadata_json or {}).get("external_service_key") or service.service_key,
        pre_action_state=original_execution.pre_action_state or {},
        execution_id=str(rb_exe.id),
        idempotency_key=idem_key,
        transport=transport,
    )
    rb_exe.completed_at = datetime.now(timezone.utc)
    if res.get("status") == "succeeded":
        rb_exe.status = ExecutionStatus.ROLLED_BACK.value
    else:
        rb_exe.status = ExecutionStatus.ROLLBACK_FAILED.value
        rb_exe.error_summary = res.get("error")

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="execution.rollback_completed" if rb_exe.status == ExecutionStatus.ROLLED_BACK.value else "execution.rollback_failed",
        entity_type="execution",
        entity_id=str(rb_exe.id),
        organization_id=rb_exe.organization_id,
        incident_id=rb_exe.incident_id,
        outcome=AuditOutcome.SUCCESS.value if rb_exe.status == ExecutionStatus.ROLLED_BACK.value else AuditOutcome.FAILURE.value,
        event_data={"parent_execution_id": str(original_execution.id), "rollback_action": rb_action_key},
    )
    if rb_exe.organization_id is not None:
        emit_notification(
            db,
            organization_id=rb_exe.organization_id,
            incident_id=rb_exe.incident_id,
            environment_id=rb_exe.environment_id,
            category="execution_rollback",
            severity="medium" if rb_exe.status == ExecutionStatus.ROLLED_BACK.value else "high",
            title=f"Rollback {'completed' if rb_exe.status == ExecutionStatus.ROLLED_BACK.value else 'failed'}",
            message=f"Rollback for execution {str(original_execution.id)[:8]} finished with status '{rb_exe.status}'.",
            fingerprint=f"exec_rollback:{rb_exe.id}:{rb_exe.status}",
        )
    db.flush()
    return rb_exe


def reconcile_interrupted_executions(db: Session) -> int:
    """Safely reconcile executions interrupted by backend restart without blindly repeating mutating actions."""
    running = list(
        db.scalars(select(Execution).where(Execution.status == ExecutionStatus.RUNNING.value)).all()
    )
    for exe in running:
        dispatched_step = db.scalar(
            select(ExecutionStep).where(
                ExecutionStep.execution_id == exe.id,
                ExecutionStep.dispatched.is_(True),
                ExecutionStep.status == ExecutionStepStatus.RUNNING.value,
            )
        )
        if dispatched_step is not None:
            dispatched_step.status = ExecutionStepStatus.OUTCOME_UNCERTAIN.value
            dispatched_step.uncertain_outcome = True
            dispatched_step.error_message = "Backend restarted while external action was in flight."
            exe.status = ExecutionStatus.OUTCOME_UNCERTAIN.value
            exe.error_summary = "Interrupted during external dispatch; outcome uncertain."
        else:
            exe.status = ExecutionStatus.QUEUED.value
        exe.is_active = exe.status == ExecutionStatus.QUEUED.value
    if running:
        db.flush()
    return len(running)


async def run_execution_worker_cycle(db: Session) -> dict[str, int]:
    """Process autonomous low-risk eligible plans and queued executions."""
    reconciled = reconcile_interrupted_executions(db)
    auto_queued = 0

    # Queue eligible low-risk non-production plans in Autonomous mode
    auto_decisions = list(
        db.scalars(
            select(SafetyDecision)
            .where(
                SafetyDecision.is_active.is_(True),
                SafetyDecision.agent_mode == PolicyType.AUTONOMOUS.value,
                SafetyDecision.decision == SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value,
                SafetyDecision.risk_level == RiskLevel.LOW.value,
            )
            .order_by(desc(SafetyDecision.created_at))
            .limit(5)
        ).all()
    )
    for dec in auto_decisions:
        plan = db.get(RecoveryPlan, dec.recovery_plan_id)
        if plan is None or not plan.is_active:
            continue
        try:
            _, created = reserve_execution(
                db,
                recovery_plan=plan,
                trigger_source="autonomous",
                actor_type="agent",
                actor_id="execution_worker",
            )
            if created:
                auto_queued += 1
        except AppError:
            continue

    # Run queued executions
    queued = list(
        db.scalars(
            select(Execution)
            .where(Execution.status == ExecutionStatus.QUEUED.value)
            .order_by(Execution.created_at.asc())
            .limit(5)
        ).all()
    )
    executed = 0
    for exe in queued:
        await run_execution(db, exe)
        executed += 1

    return {"reconciled": reconciled, "auto_queued": auto_queued, "executed": executed}
