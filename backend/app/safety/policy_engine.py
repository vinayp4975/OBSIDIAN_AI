import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.models.auth import TargetEnvironment
from app.models.enums import AuditOutcome, PolicyType, RiskLevel
from app.models.recovery import AgentPolicy, SafetyDecision
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification

RISK_ORDER: dict[str, int] = {
    RiskLevel.LOW.value: 1,
    RiskLevel.MEDIUM.value: 2,
    RiskLevel.HIGH.value: 3,
    RiskLevel.CRITICAL.value: 4,
    RiskLevel.UNKNOWN.value: 5,
}

DEFAULT_GLOBAL_POLICY_CONFIG: dict[str, Any] = {
    "allowed_action_categories": [
        "availability",
        "service_unavailability",
        "http_5xx",
        "reachability",
        "error_spike",
        "database_connectivity",
        "worker_heartbeat",
        "performance",
    ],
    "allowed_modes": [PolicyType.OBSERVE.value, PolicyType.ASSISTED.value, PolicyType.AUTONOMOUS.value],
    "max_automation_risk": RiskLevel.MEDIUM.value,
    "require_approval_for_medium_and_above": True,
    "min_evidence_count": 1,
    "max_evidence_age_minutes": 60,
    "allow_production_autonomous": False,
    "require_rollback_for_autonomous": False,
    "approval_expiry_minutes": 15,
    "max_authorizations_per_incident": 3,
    "max_concurrent_recoveries_per_env": 1,
    "cooldown_seconds": 120,
}

GLOBAL_POLICY_KEY = "global-default-safety-policy"


def ensure_global_policy(db: Session) -> AgentPolicy:
    """Idempotently ensure the conservative global platform safety policy exists."""
    policy = db.scalar(select(AgentPolicy).where(AgentPolicy.policy_key == GLOBAL_POLICY_KEY))
    if policy is None:
        policy = AgentPolicy(
            policy_key=GLOBAL_POLICY_KEY,
            name="Global Platform Safety Policy",
            description="Default conservative platform-wide operational safety policy.",
            policy_type=PolicyType.OBSERVE.value,
            scope="global",
            policy_revision=1,
            is_enabled=True,
            is_paused=False,
            policy_configuration=dict(DEFAULT_GLOBAL_POLICY_CONFIG),
        )
        db.add(policy)
        db.flush()
    return policy


def _merge_stricter_config(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Merge client/environment restrictions onto global policy; client settings may only tighten."""
    merged = dict(base)
    if "allowed_action_categories" in override:
        base_cats = set(base.get("allowed_action_categories") or [])
        over_cats = set(override.get("allowed_action_categories") or [])
        merged["allowed_action_categories"] = sorted(base_cats & over_cats)

    if "max_automation_risk" in override:
        over_risk = str(override["max_automation_risk"])
        base_risk = str(base.get("max_automation_risk", RiskLevel.MEDIUM.value))
        if RISK_ORDER.get(over_risk, 99) < RISK_ORDER.get(base_risk, 2):
            merged["max_automation_risk"] = over_risk

    if override.get("require_approval_for_medium_and_above") is True:
        merged["require_approval_for_medium_and_above"] = True

    if "min_evidence_count" in override:
        merged["min_evidence_count"] = max(
            int(base.get("min_evidence_count", 1)),
            int(override["min_evidence_count"]),
        )

    if "max_evidence_age_minutes" in override:
        merged["max_evidence_age_minutes"] = min(
            int(base.get("max_evidence_age_minutes", 60)),
            int(override["max_evidence_age_minutes"]),
        )

    if override.get("allow_production_autonomous") is False:
        merged["allow_production_autonomous"] = False

    if override.get("require_rollback_for_autonomous") is True:
        merged["require_rollback_for_autonomous"] = True

    if "approval_expiry_minutes" in override:
        merged["approval_expiry_minutes"] = min(
            int(base.get("approval_expiry_minutes", 15)),
            int(override["approval_expiry_minutes"]),
        )

    if "max_authorizations_per_incident" in override:
        merged["max_authorizations_per_incident"] = min(
            int(base.get("max_authorizations_per_incident", 3)),
            int(override["max_authorizations_per_incident"]),
        )

    if "max_concurrent_recoveries_per_env" in override:
        merged["max_concurrent_recoveries_per_env"] = min(
            int(base.get("max_concurrent_recoveries_per_env", 1)),
            int(override["max_concurrent_recoveries_per_env"]),
        )

    return merged


def resolve_effective_policy(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
) -> dict[str, Any]:
    """Resolve effective policy following strict precedence:
    1. Mandatory system restrictions
    2. Global platform policy
    3. Organization policy
    4. Environment policy
    5. Active human controls (pause, human takeover, persisted agent_mode)
    """
    global_policy = ensure_global_policy(db)
    effective_cfg = dict(DEFAULT_GLOBAL_POLICY_CONFIG)
    effective_cfg.update(global_policy.policy_configuration or {})
    effective_revision = global_policy.policy_revision
    is_paused = bool(global_policy.is_paused)
    pause_reason = global_policy.pause_reason
    pause_scope = "global" if global_policy.is_paused else None

    org_policy: Optional[AgentPolicy] = None
    if organization_id is not None:
        org_policy = db.scalar(
            select(AgentPolicy).where(
                AgentPolicy.scope == "organization",
                AgentPolicy.organization_id == organization_id,
                AgentPolicy.is_enabled.is_(True),
            )
        )
        if org_policy is not None:
            effective_cfg = _merge_stricter_config(effective_cfg, org_policy.policy_configuration or {})
            effective_revision = max(effective_revision, org_policy.policy_revision)
            if org_policy.is_paused and not is_paused:
                is_paused = True
                pause_reason = org_policy.pause_reason
                pause_scope = "organization"

    env_policy: Optional[AgentPolicy] = None
    env_row: Optional[TargetEnvironment] = None
    if environment_id is not None:
        env_row = db.get(TargetEnvironment, environment_id)
        env_policy = db.scalar(
            select(AgentPolicy).where(
                AgentPolicy.scope == "environment",
                AgentPolicy.environment_id == environment_id,
                AgentPolicy.is_enabled.is_(True),
            )
        )
        if env_policy is not None:
            effective_cfg = _merge_stricter_config(effective_cfg, env_policy.policy_configuration or {})
            effective_revision = max(effective_revision, env_policy.policy_revision)
            if env_policy.is_paused and not is_paused:
                is_paused = True
                pause_reason = env_policy.pause_reason
                pause_scope = "environment"

    agent_mode = env_row.agent_mode if env_row is not None else PolicyType.OBSERVE.value
    allowed_modes = list(effective_cfg.get("allowed_modes") or [PolicyType.OBSERVE.value])
    if agent_mode not in allowed_modes:
        agent_mode = PolicyType.OBSERVE.value

    human_takeover_active = bool(env_row.human_takeover_active) if env_row is not None else False
    human_takeover_reason = env_row.human_takeover_reason if env_row is not None else None

    return {
        "policy_revision": effective_revision,
        "global_policy_id": str(global_policy.id),
        "global_policy_revision": global_policy.policy_revision,
        "organization_policy_revision": org_policy.policy_revision if org_policy else None,
        "environment_policy_revision": env_policy.policy_revision if env_policy else None,
        "agent_mode": agent_mode,
        "allowed_modes": allowed_modes,
        "is_paused": is_paused,
        "pause_scope": pause_scope,
        "pause_reason": pause_reason,
        "human_takeover_active": human_takeover_active,
        "human_takeover_reason": human_takeover_reason,
        "configuration": effective_cfg,
    }


def validate_client_policy_not_weaker(global_cfg: dict[str, Any], client_updates: dict[str, Any]) -> None:
    """Reject any client/organization policy preference that weakens global platform limits."""
    if "max_automation_risk" in client_updates:
        req_risk = str(client_updates["max_automation_risk"])
        glob_risk = str(global_cfg.get("max_automation_risk", RiskLevel.MEDIUM.value))
        if RISK_ORDER.get(req_risk, 99) > RISK_ORDER.get(glob_risk, 2):
            raise AppError(
                f"Organization policy cannot set max_automation_risk='{req_risk}' higher than global limit '{glob_risk}'.",
                status_code=422,
                code="POLICY_WEAKENING_FORBIDDEN",
            )
    if "min_evidence_count" in client_updates:
        if int(client_updates["min_evidence_count"]) < int(global_cfg.get("min_evidence_count", 1)):
            raise AppError(
                "Organization policy cannot reduce min_evidence_count below global minimum.",
                status_code=422,
                code="POLICY_WEAKENING_FORBIDDEN",
            )
    if "max_evidence_age_minutes" in client_updates:
        if int(client_updates["max_evidence_age_minutes"]) > int(global_cfg.get("max_evidence_age_minutes", 60)):
            raise AppError(
                "Organization policy cannot increase max_evidence_age_minutes beyond global maximum.",
                status_code=422,
                code="POLICY_WEAKENING_FORBIDDEN",
            )
    if "approval_expiry_minutes" in client_updates:
        if int(client_updates["approval_expiry_minutes"]) > int(global_cfg.get("approval_expiry_minutes", 15)):
            raise AppError(
                "Organization policy cannot extend approval_expiry_minutes beyond global maximum.",
                status_code=422,
                code="POLICY_WEAKENING_FORBIDDEN",
            )
    if client_updates.get("allow_production_autonomous") is True and not global_cfg.get("allow_production_autonomous", False):
        raise AppError(
            "Organization policy cannot enable production autonomous execution when prohibited globally.",
            status_code=422,
            code="POLICY_WEAKENING_FORBIDDEN",
        )
    if client_updates.get("require_approval_for_medium_and_above") is False and global_cfg.get("require_approval_for_medium_and_above", True):
        raise AppError(
            "Organization policy cannot waive mandatory approval for medium/high risk actions.",
            status_code=422,
            code="POLICY_WEAKENING_FORBIDDEN",
        )


def invalidate_safety_decisions_for_scope(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
) -> None:
    """Mark active safety decisions inactive so affected plans must be re-evaluated."""
    stmt = update(SafetyDecision).where(SafetyDecision.is_active.is_(True))
    if organization_id is not None:
        stmt = stmt.where(SafetyDecision.organization_id == organization_id)
    if environment_id is not None:
        stmt = stmt.where(SafetyDecision.environment_id == environment_id)
    db.execute(stmt.values(is_active=False))


def update_global_policy(
    db: Session,
    *,
    updates: dict[str, Any],
    actor_type: str,
    actor_id: Optional[str],
    request_id: Optional[str] = None,
) -> AgentPolicy:
    policy = ensure_global_policy(db)
    cfg = dict(DEFAULT_GLOBAL_POLICY_CONFIG)
    cfg.update(policy.policy_configuration or {})

    allowed_keys = set(DEFAULT_GLOBAL_POLICY_CONFIG.keys())
    for k, v in updates.items():
        if k in allowed_keys and v is not None:
            cfg[k] = v

    policy.policy_configuration = cfg
    policy.policy_revision += 1
    invalidate_safety_decisions_for_scope(db)

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="policy.global_updated",
        entity_type="agent_policy",
        entity_id=str(policy.id),
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"policy_revision": policy.policy_revision, "configuration": cfg},
        request_id=request_id,
    )
    db.flush()
    return policy


def upsert_organization_policy(
    db: Session,
    *,
    organization_id: uuid.UUID,
    updates: dict[str, Any],
    actor_type: str,
    actor_id: Optional[str],
    request_id: Optional[str] = None,
) -> AgentPolicy:
    global_policy = ensure_global_policy(db)
    global_cfg = dict(DEFAULT_GLOBAL_POLICY_CONFIG)
    global_cfg.update(global_policy.policy_configuration or {})
    validate_client_policy_not_weaker(global_cfg, updates)

    org_policy = db.scalar(
        select(AgentPolicy).where(
            AgentPolicy.scope == "organization",
            AgentPolicy.organization_id == organization_id,
        )
    )
    if org_policy is None:
        org_policy = AgentPolicy(
            policy_key=f"org-policy-{organization_id}",
            name="Organization Safety Policy",
            description="Organization-specific stricter operational restrictions.",
            policy_type=PolicyType.OBSERVE.value,
            scope="organization",
            organization_id=organization_id,
            policy_revision=1,
            is_enabled=True,
            is_paused=False,
            policy_configuration=dict(updates),
        )
        db.add(org_policy)
    else:
        cfg = dict(org_policy.policy_configuration or {})
        cfg.update({k: v for k, v in updates.items() if v is not None})
        org_policy.policy_configuration = cfg
        org_policy.policy_revision += 1

    invalidate_safety_decisions_for_scope(db, organization_id=organization_id)
    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="policy.organization_updated",
        entity_type="agent_policy",
        entity_id=str(org_policy.id),
        organization_id=organization_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"policy_revision": org_policy.policy_revision, "updates": updates},
        request_id=request_id,
    )
    db.flush()
    return org_policy


def change_environment_agent_mode(
    db: Session,
    *,
    environment: TargetEnvironment,
    target_mode: str,
    actor_type: str,
    actor_id: Optional[str],
    request_id: Optional[str] = None,
) -> TargetEnvironment:
    if target_mode not in {PolicyType.OBSERVE.value, PolicyType.ASSISTED.value, PolicyType.AUTONOMOUS.value}:
        raise AppError("Invalid agent operating mode", status_code=422, code="INVALID_MODE")

    effective = resolve_effective_policy(
        db,
        organization_id=environment.organization_id,
        environment_id=environment.id,
    )
    if target_mode not in effective["allowed_modes"]:
        raise AppError(
            f"Operating mode '{target_mode}' is prohibited by global platform policy.",
            status_code=422,
            code="MODE_PROHIBITED",
        )

    previous_mode = environment.agent_mode
    environment.agent_mode = target_mode
    invalidate_safety_decisions_for_scope(db, environment_id=environment.id)

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="agent.mode_changed",
        entity_type="target_environment",
        entity_id=str(environment.id),
        organization_id=environment.organization_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"previous_mode": previous_mode, "new_mode": target_mode},
        request_id=request_id,
    )
    db.flush()
    return environment


def set_automation_pause(
    db: Session,
    *,
    scope: str,
    paused: bool,
    reason: Optional[str],
    actor_type: str,
    actor_id: Optional[str],
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    request_id: Optional[str] = None,
) -> AgentPolicy:
    if paused and not (reason and reason.strip()):
        raise AppError("A reason is required when pausing automation.", status_code=422, code="PAUSE_REASON_REQUIRED")

    now = datetime.now(timezone.utc)
    if scope == "global":
        policy = ensure_global_policy(db)
    elif scope == "organization" and organization_id is not None:
        policy = db.scalar(
            select(AgentPolicy).where(
                AgentPolicy.scope == "organization",
                AgentPolicy.organization_id == organization_id,
            )
        )
        if policy is None:
            policy = AgentPolicy(
                policy_key=f"org-policy-{organization_id}",
                name="Organization Safety Policy",
                policy_type=PolicyType.OBSERVE.value,
                scope="organization",
                organization_id=organization_id,
                policy_revision=1,
                policy_configuration={},
            )
            db.add(policy)
    elif scope == "environment" and environment_id is not None and organization_id is not None:
        policy = db.scalar(
            select(AgentPolicy).where(
                AgentPolicy.scope == "environment",
                AgentPolicy.environment_id == environment_id,
            )
        )
        if policy is None:
            policy = AgentPolicy(
                policy_key=f"env-policy-{environment_id}",
                name="Environment Safety Policy",
                policy_type=PolicyType.OBSERVE.value,
                scope="environment",
                organization_id=organization_id,
                environment_id=environment_id,
                policy_revision=1,
                policy_configuration={},
            )
            db.add(policy)
    else:
        raise AppError("Invalid automation pause scope", status_code=422, code="INVALID_SCOPE")

    policy.is_paused = paused
    policy.pause_reason = reason.strip() if paused and reason else None
    policy.paused_by = actor_id if paused else None
    policy.paused_at = now if paused else None
    policy.policy_revision += 1

    invalidate_safety_decisions_for_scope(
        db,
        organization_id=organization_id if scope != "global" else None,
        environment_id=environment_id if scope == "environment" else None,
    )

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="automation.paused" if paused else "automation.resumed",
        entity_type="agent_policy",
        entity_id=str(policy.id),
        organization_id=organization_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"scope": scope, "paused": paused, "reason": reason},
        request_id=request_id,
    )

    if organization_id is not None:
        emit_notification(
            db,
            organization_id=organization_id,
            environment_id=environment_id,
            category="safety_control",
            severity="high" if paused else "low",
            title="Automation paused" if paused else "Automation resumed",
            message=reason.strip() if paused and reason else "Automation resumed; fresh safety evaluation required.",
            fingerprint=f"automation_{'paused' if paused else 'resumed'}:{scope}:{organization_id}:{policy.policy_revision}",
        )

    db.flush()
    return policy


def set_human_takeover(
    db: Session,
    *,
    environment: TargetEnvironment,
    active: bool,
    reason: Optional[str],
    actor_type: str,
    actor_id: Optional[str],
    request_id: Optional[str] = None,
) -> TargetEnvironment:
    if active and not (reason and reason.strip()):
        raise AppError("A reason is required to activate human takeover.", status_code=422, code="TAKEOVER_REASON_REQUIRED")

    now = datetime.now(timezone.utc)
    environment.human_takeover_active = active
    environment.human_takeover_reason = reason.strip() if active and reason else None
    environment.human_takeover_by = actor_id if active else None
    environment.human_takeover_at = now if active else None

    invalidate_safety_decisions_for_scope(db, environment_id=environment.id)

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="human_takeover.activated" if active else "human_takeover.released",
        entity_type="target_environment",
        entity_id=str(environment.id),
        organization_id=environment.organization_id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"active": active, "reason": reason},
        request_id=request_id,
    )

    emit_notification(
        db,
        organization_id=environment.organization_id,
        environment_id=environment.id,
        category="safety_control",
        severity="high" if active else "low",
        title=f"Human takeover {'activated' if active else 'released'} for {environment.name}",
        message=reason.strip() if active and reason else "Control returned to OBSIDIAN AI; fresh safety checks required.",
        fingerprint=f"takeover_{'on' if active else 'off'}:{environment.id}:{int(now.timestamp())}",
    )

    db.flush()
    return environment
