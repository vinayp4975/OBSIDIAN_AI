import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from app.models.auth import TargetEnvironment
from app.models.enums import (
    ApprovalStatus,
    AuditOutcome,
    EnvironmentType,
    ExecutionStatus,
    PolicyType,
    RecoveryPlanStatus,
    RiskLevel,
    SafetyDecisionType,
)
from app.models.execution import Execution
from app.models.incident import Evidence, Incident
from app.models.integrations import InfrastructureConnection
from app.models.recovery import Approval, RecoveryPlan, Runbook, SafetyDecision
from app.models.service import Service
from app.recovery.capability_validator import validate_environment_capabilities
from app.recovery.library import ALLOWED_ACTION_KEYS
from app.safety.policy_engine import RISK_ORDER, resolve_effective_policy
from app.safety.readiness_engine import calculate_readiness_score
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification


def _compute_plan_content_hash(plan_data: dict[str, Any]) -> str:
    raw = json.dumps(plan_data, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def evaluate_safety_gate(
    db: Session,
    *,
    recovery_plan: RecoveryPlan,
    actor_type: str = "system",
    actor_id: Optional[str] = None,
    force: bool = False,
) -> tuple[SafetyDecision, bool]:
    """Centralized deterministic Stage 6 Safety Gate.

    Evaluates all mandatory hard-block conditions, policy precedence, operating mode,
    human controls, and immutable plan integrity. Fail-closed on missing/invalid state.
    Does NOT execute infrastructure recovery actions.
    """
    now = datetime.now(timezone.utc)
    incident = db.get(Incident, recovery_plan.incident_id)
    environment = db.get(TargetEnvironment, recovery_plan.environment_id) if recovery_plan.environment_id else None
    service = db.get(Service, recovery_plan.service_id) if recovery_plan.service_id else None
    runbook = db.get(Runbook, recovery_plan.runbook_id) if recovery_plan.runbook_id else None

    effective_policy = resolve_effective_policy(
        db,
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
    )
    cfg = effective_policy["configuration"]
    agent_mode = effective_policy["agent_mode"]
    policy_rev = effective_policy["policy_revision"]

    evidence_rows = list(
        db.scalars(
            select(Evidence)
            .where(Evidence.incident_id == recovery_plan.incident_id)
            .order_by(Evidence.collected_at.asc())
        ).all()
    )

    plan_data = recovery_plan.plan_data or {}
    preconditions = list(plan_data.get("preconditions") or [])
    what_if = dict(plan_data.get("what_if_simulation") or {})
    selected_candidate = plan_data.get("selected_candidate")
    rollback_status = recovery_plan.rollback_status or "unknown"

    # Fresh capability validation against live InfrastructureConnection records
    cap_validation = validate_environment_capabilities(
        db,
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
        required_capabilities=list(runbook.required_capabilities or []) if runbook else [],
    )

    readiness = calculate_readiness_score(
        evidence_rows=evidence_rows,
        max_evidence_age_minutes=int(cfg.get("max_evidence_age_minutes", 60)),
        min_evidence_count=int(cfg.get("min_evidence_count", 1)),
        runbook=runbook,
        selected_candidate=selected_candidate,
        preconditions=preconditions,
        capability_validation=cap_validation,
        what_if=what_if,
        rollback_status=rollback_status,
    )
    recovery_plan.readiness_score = readiness["score"]

    # Check if an active identical SafetyDecision already exists
    existing_decision = db.scalar(
        select(SafetyDecision).where(
            SafetyDecision.recovery_plan_id == recovery_plan.id,
            SafetyDecision.is_active.is_(True),
        )
    )
    if (
        not force
        and existing_decision is not None
        and existing_decision.policy_revision == policy_rev
        and existing_decision.agent_mode == agent_mode
        and existing_decision.plan_content_hash == recovery_plan.content_hash
        and (existing_decision.valid_until is None or existing_decision.valid_until > now)
    ):
        return existing_decision, False

    passed_checks: list[dict[str, str]] = []
    failed_checks: list[dict[str, str]] = []
    unknown_checks: list[dict[str, str]] = []
    blocking_reasons: list[str] = []
    escalation_reasons: list[str] = []

    def _pass(code: str, msg: str) -> None:
        passed_checks.append({"code": code, "message": msg})

    def _fail(code: str, msg: str, *, escalate: bool = False) -> None:
        failed_checks.append({"code": code, "message": msg})
        blocking_reasons.append(msg)
        if escalate:
            escalation_reasons.append(msg)

    def _unknown(code: str, msg: str) -> None:
        unknown_checks.append({"code": code, "message": msg})
        blocking_reasons.append(msg)

    # 1. Organization & Environment ownership
    if incident is None or recovery_plan.organization_id is None or incident.organization_id != recovery_plan.organization_id:
        _fail("ORG_OWNERSHIP_INVALID", "Recovery plan organization ownership could not be verified.")
    else:
        _pass("ORG_OWNERSHIP_VALID", "Organization ownership verified.")

    if environment is None or not environment.is_active or environment.organization_id != recovery_plan.organization_id:
        _fail("ENV_INVALID_OR_INACTIVE", "Target environment is missing or inactive.")
    else:
        _pass("ENV_ACTIVE", "Target environment is active and owned by organization.")

    # 2. Target service identity
    if service is None or not service.is_active or service.organization_id != recovery_plan.organization_id:
        _fail("SERVICE_INVALID", "Target service is missing, inactive, or outside organization scope.", escalate=True)
    else:
        _pass("SERVICE_VALID", f"Target service '{service.name}' verified.")

    # 3. Plan revision & immutable content hash integrity
    expected_hash = _compute_plan_content_hash(plan_data)
    if not recovery_plan.is_active or recovery_plan.status == RecoveryPlanStatus.SUPERSEDED.value:
        _fail("PLAN_SUPERSEDED", "Recovery plan revision is superseded or inactive.")
    elif not recovery_plan.content_hash or recovery_plan.content_hash != expected_hash:
        _fail("PLAN_HASH_INVALID", "Recovery plan content hash failed integrity verification.")
    else:
        _pass("PLAN_INTEGRITY_VALID", f"Plan revision {recovery_plan.plan_revision} integrity verified.")

    # 4. Runbook & ALLOWED_ACTION_KEYS validation
    is_diagnostic = bool(runbook is not None and runbook.is_diagnostic_only)
    if runbook is None or not runbook.is_enabled:
        _fail("RUNBOOK_UNSUPPORTED", "No enabled predefined runbook is bound to this recovery plan.", escalate=True)
    else:
        invalid_actions = [s.action_key for s in runbook.steps if s.action_key not in ALLOWED_ACTION_KEYS]
        if invalid_actions:
            _fail("UNAPPROVED_ACTION_KEY", f"Runbook contains unapproved action keys: {', '.join(invalid_actions)}.")
        else:
            _pass("RUNBOOK_AND_ACTIONS_VALID", f"Runbook '{runbook.runbook_key}' v{runbook.version} uses approved actions.")

    # 5. Policy allowed action category
    allowed_cats = set(cfg.get("allowed_action_categories") or [])
    if incident is not None and incident.category not in allowed_cats and not is_diagnostic:
        _fail("CATEGORY_PROHIBITED_BY_POLICY", f"Incident category '{incident.category}' is prohibited by active safety policy.", escalate=True)
    else:
        _pass("CATEGORY_PERMITTED", "Action category permitted by policy.")

    # 6. Connection authorization & Quick Connect boundary
    conns = list(
        db.scalars(
            select(InfrastructureConnection).where(
                InfrastructureConnection.organization_id == recovery_plan.organization_id,
                InfrastructureConnection.environment_id == recovery_plan.environment_id,
            )
        ).all()
    )
    active_conns = [c for c in conns if c.status == "connected"]
    if not is_diagnostic:
        if not active_conns:
            _fail("CONNECTION_INACTIVE", "No active infrastructure connection is present for this environment.")
        elif cap_validation.get("read_only"):
            _fail("QUICK_CONNECT_READ_ONLY", "Quick Connect environments are read-only; infrastructure-modifying recovery is blocked.", escalate=True)
        elif not cap_validation.get("all_required_satisfied"):
            _fail(
                "CAPABILITY_MISSING",
                f"Missing validated recovery capability: {', '.join(cap_validation.get('missing_capabilities', []))}.",
                escalate=True,
            )
        else:
            _pass("CAPABILITIES_VALIDATED", "Required integration capabilities are advertised and verified.")
    else:
        _pass("DIAGNOSTIC_ONLY_CAPABILITY", "Diagnostic-only plan requires no mutating capability.")

    # 7. Evidence sufficiency & freshness
    min_ev = int(cfg.get("min_evidence_count", 1))
    max_age = int(cfg.get("max_evidence_age_minutes", 60))
    cutoff = now - timedelta(minutes=max_age)
    fresh_ev = [e for e in evidence_rows if (e.observed_at or e.collected_at) >= cutoff]
    if len(evidence_rows) < min_ev:
        _fail("EVIDENCE_INSUFFICIENT", f"At least {min_ev} technical observation(s) required.", escalate=True)
    elif not fresh_ev:
        _fail("EVIDENCE_STALE", f"Critical evidence is older than {max_age} minutes; fresh observation required.", escalate=True)
    else:
        _pass("EVIDENCE_FRESH", f"{len(fresh_ev)} fresh observation(s) verified within {max_age}m window.")

    # 8. Mandatory preconditions (unknown mandatory precondition MUST fail closed)
    for pre in preconditions:
        if not pre.get("mandatory"):
            continue
        st = pre.get("status")
        if st == "unsatisfied":
            _fail("PRECONDITION_UNSATISFIED", f"Mandatory precondition unsatisfied: {pre.get('label')}.")
        elif st == "unknown":
            _unknown("PRECONDITION_UNKNOWN", f"Mandatory precondition unknown (fail-closed): {pre.get('label')}.")

    # 9. Human takeover & Automation pause
    if effective_policy["human_takeover_active"]:
        _fail(
            "HUMAN_TAKEOVER_ACTIVE",
            f"Human takeover is active: {effective_policy.get('human_takeover_reason') or 'Operator control locked'}.",
        )
    else:
        _pass("NO_HUMAN_TAKEOVER", "Human takeover is not active.")

    if effective_policy["is_paused"]:
        _fail(
            "AUTOMATION_PAUSED",
            f"Automation is paused ({effective_policy.get('pause_scope')}): {effective_policy.get('pause_reason') or 'Emergency stop active'}.",
        )
    else:
        _pass("AUTOMATION_ACTIVE", "Automation is not paused.")

    # 10. Execution budget check (non-mutating count check)
    max_per_inc = int(cfg.get("max_authorizations_per_incident", 3))
    max_conc = int(cfg.get("max_concurrent_recoveries_per_env", 1))
    inc_exec_count = int(
        db.scalar(select(func.count(Execution.id)).where(Execution.incident_id == recovery_plan.incident_id)) or 0
    )
    active_env_execs = int(
        db.scalar(
            select(func.count(Execution.id)).where(
                Execution.status.in_([ExecutionStatus.PENDING.value, ExecutionStatus.RUNNING.value])
            )
        )
        or 0
    )
    if inc_exec_count >= max_per_inc:
        _fail("BUDGET_INCIDENT_EXCEEDED", f"Incident execution budget reached ({inc_exec_count}/{max_per_inc}).", escalate=True)
    elif active_env_execs >= max_conc:
        _fail("BUDGET_CONCURRENCY_EXCEEDED", f"Concurrent recovery limit reached ({active_env_execs}/{max_conc}).")
    else:
        _pass("BUDGET_OK", "Execution budget limits satisfied.")

    # Determine Decision Category
    risk_level = recovery_plan.risk_level or RiskLevel.UNKNOWN.value
    max_auto_risk = str(cfg.get("max_automation_risk", RiskLevel.MEDIUM.value))
    require_approval_med = bool(cfg.get("require_approval_for_medium_and_above", True))
    is_prod = environment is not None and environment.environment_type == EnvironmentType.PRODUCTION.value
    allow_prod_auto = bool(cfg.get("allow_production_autonomous", False))
    expiry_minutes = int(cfg.get("approval_expiry_minutes", 15))

    # Check if an exact valid approval already exists for this plan revision & policy revision
    valid_approval = db.scalar(
        select(Approval).where(
            Approval.recovery_plan_id == recovery_plan.id,
            Approval.plan_revision == recovery_plan.plan_revision,
            Approval.plan_content_hash == recovery_plan.content_hash,
            Approval.policy_revision == policy_rev,
            Approval.status == ApprovalStatus.APPROVED.value,
        )
    )
    if valid_approval is not None and valid_approval.expires_at is not None and valid_approval.expires_at <= now:
        valid_approval = None

    rejected_approval = db.scalar(
        select(Approval).where(
            Approval.recovery_plan_id == recovery_plan.id,
            Approval.plan_revision == recovery_plan.plan_revision,
            Approval.status == ApprovalStatus.REJECTED.value,
        )
    )

    approval_required = False
    if failed_checks or unknown_checks:
        decision = (
            SafetyDecisionType.ESCALATION_REQUIRED.value
            if escalation_reasons and not any(f["code"] in {"AUTOMATION_PAUSED", "HUMAN_TAKEOVER_ACTIVE"} for f in failed_checks)
            else SafetyDecisionType.BLOCKED.value
        )
        if decision == SafetyDecisionType.ESCALATION_REQUIRED.value and any(
            f["code"] in {"QUICK_CONNECT_READ_ONLY", "CAPABILITY_MISSING", "EVIDENCE_STALE", "EVIDENCE_INSUFFICIENT"}
            for f in failed_checks
        ):
            # Explicitly mark blocked for unsafe/capability/stale-evidence cases while recording escalation reasons
            decision = SafetyDecisionType.BLOCKED.value
        explanation = f"Blocked by Safety Gate: {'; '.join(blocking_reasons[:3])}"
    elif agent_mode == PolicyType.OBSERVE.value or is_diagnostic:
        decision = SafetyDecisionType.OBSERVE_ONLY.value
        explanation = (
            "Observe mode active: monitoring, investigation, and planning only; no recovery execution permitted."
            if agent_mode == PolicyType.OBSERVE.value
            else "Diagnostic-only plan evaluated; no infrastructure modification required."
        )
    elif rejected_approval is not None:
        decision = SafetyDecisionType.ESCALATION_REQUIRED.value
        escalation_reasons.append("Previous approval request for this plan revision was rejected by Client Admin.")
        explanation = "Client Admin rejected this recovery plan revision; human escalation or plan reassessment required."
    elif agent_mode == PolicyType.ASSISTED.value:
        approval_required = True
        if valid_approval is not None:
            decision = SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value
            explanation = "All mandatory safety checks passed and valid Client Admin approval is bound to this exact plan revision (awaiting Stage 7 execution)."
        else:
            decision = SafetyDecisionType.APPROVAL_REQUIRED.value
            explanation = "Assisted mode requires explicit Client Admin approval bound to this exact plan revision."
    else:
        # AUTONOMOUS MODE
        risk_too_high_for_auto = RISK_ORDER.get(risk_level, 5) > RISK_ORDER.get(max_auto_risk, 2)
        needs_approval_by_risk = (
            risk_level != RiskLevel.LOW.value and require_approval_med
        ) or risk_too_high_for_auto or (is_prod and not allow_prod_auto)

        if not needs_approval_by_risk:
            decision = SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value
            explanation = "Autonomous mode authorized low-risk plan after passing all mandatory safety checks (awaiting Stage 7 execution)."
        else:
            approval_required = True
            if valid_approval is not None:
                decision = SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value
                explanation = "Higher-risk plan authorized via valid Client Admin approval under Autonomous mode."
            else:
                decision = SafetyDecisionType.APPROVAL_REQUIRED.value
                explanation = f"Autonomous mode requires human approval for '{risk_level}' risk or production target."

    # Supersede existing active decision for this plan
    if existing_decision is not None:
        existing_decision.is_active = False
        db.flush()

    valid_until = now + timedelta(minutes=expiry_minutes) if decision in {
        SafetyDecisionType.APPROVAL_REQUIRED.value,
        SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value,
    } else None

    new_decision = SafetyDecision(
        organization_id=recovery_plan.organization_id,
        environment_id=recovery_plan.environment_id,
        incident_id=recovery_plan.incident_id,
        recovery_plan_id=recovery_plan.id,
        plan_revision=recovery_plan.plan_revision,
        plan_content_hash=recovery_plan.content_hash,
        policy_revision=policy_rev,
        agent_mode=agent_mode,
        decision=decision,
        readiness_score=readiness["score"],
        readiness_label=readiness["label"],
        risk_level=risk_level,
        approval_required=approval_required,
        is_active=True,
        valid_until=valid_until,
        decision_data={
            "readiness": readiness,
            "mandatory_checks": passed_checks + failed_checks + unknown_checks,
            "passed_checks": passed_checks,
            "failed_checks": failed_checks,
            "unknown_checks": unknown_checks,
            "blocking_reasons": blocking_reasons,
            "escalation_reasons": escalation_reasons,
            "explanation": explanation,
            "effective_policy": effective_policy,
        },
    )
    db.add(new_decision)
    db.flush()

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="safety_gate.evaluated",
        entity_type="safety_decision",
        entity_id=str(new_decision.id),
        organization_id=recovery_plan.organization_id,
        incident_id=recovery_plan.incident_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={
            "decision": decision,
            "plan_revision": recovery_plan.plan_revision,
            "policy_revision": policy_rev,
            "agent_mode": agent_mode,
            "readiness_score": readiness["score"],
        },
    )

    # Create pending Approval request when APPROVAL_REQUIRED and none exists for this revision
    if decision == SafetyDecisionType.APPROVAL_REQUIRED.value and recovery_plan.organization_id is not None:
        existing_pending = db.scalar(
            select(Approval).where(
                Approval.recovery_plan_id == recovery_plan.id,
                Approval.plan_revision == recovery_plan.plan_revision,
                Approval.status == ApprovalStatus.PENDING.value,
            )
        )
        if existing_pending is None:
            expires_at = now + timedelta(minutes=expiry_minutes)
            app_row = Approval(
                organization_id=recovery_plan.organization_id,
                environment_id=recovery_plan.environment_id,
                service_id=recovery_plan.service_id,
                incident_id=recovery_plan.incident_id,
                recovery_plan_id=recovery_plan.id,
                plan_revision=recovery_plan.plan_revision,
                plan_content_hash=recovery_plan.content_hash,
                policy_revision=policy_rev,
                requested_action=runbook.name if runbook else "Recovery Action",
                risk_level=risk_level,
                readiness_score=readiness["score"],
                status=ApprovalStatus.PENDING.value,
                requested_by=actor_id or "safety_gate",
                expires_at=expires_at,
                approval_snapshot={
                    "incident_number": incident.incident_number if incident else None,
                    "incident_title": incident.title if incident else None,
                    "service_name": service.name if service else None,
                    "runbook_key": runbook.runbook_key if runbook else None,
                    "runbook_version": runbook.version if runbook else None,
                    "expected_outcome": runbook.expected_outcome if runbook else None,
                    "estimated_duration_label": (plan_data.get("duration_estimate") or {}).get("label"),
                    "rollback_status": rollback_status,
                    "what_if_disruption": what_if.get("temporary_disruption_risk"),
                    "verification_requirements": plan_data.get("verification_requirements", []),
                    "mandatory_checks": passed_checks,
                },
            )
            db.add(app_row)
            db.flush()
            emit_notification(
                db,
                organization_id=recovery_plan.organization_id,
                incident_id=recovery_plan.incident_id,
                environment_id=recovery_plan.environment_id,
                category="approval_required",
                severity=incident.severity if incident else "high",
                title=f"{incident.incident_number if incident else 'Incident'}: Recovery plan awaiting approval",
                message=f"{runbook.name if runbook else 'Recovery plan'} (rev {recovery_plan.plan_revision}) requires Client Admin approval.",
                fingerprint=f"approval_required:{recovery_plan.id}:{recovery_plan.plan_revision}",
            )
    elif recovery_plan.organization_id is not None:
        if decision == SafetyDecisionType.BLOCKED.value:
            emit_notification(
                db,
                organization_id=recovery_plan.organization_id,
                incident_id=recovery_plan.incident_id,
                environment_id=recovery_plan.environment_id,
                category="safety_control",
                severity="high",
                title=f"{incident.incident_number if incident else 'Incident'}: Recovery authorization blocked",
                message=explanation,
                fingerprint=f"safety_blocked:{new_decision.id}",
            )
        elif decision == SafetyDecisionType.AUTHORIZED_FOR_FUTURE_EXECUTION.value:
            emit_notification(
                db,
                organization_id=recovery_plan.organization_id,
                incident_id=recovery_plan.incident_id,
                environment_id=recovery_plan.environment_id,
                category="safety_control",
                severity=incident.severity if incident else "medium",
                title=f"{incident.incident_number if incident else 'Incident'}: Recovery authorized for future execution",
                message=explanation,
                fingerprint=f"safety_authorized:{new_decision.id}",
            )

    return new_decision, True
