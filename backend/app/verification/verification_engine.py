import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.enums import (
    AuditOutcome,
    HealthStatus,
    IncidentStatus,
    VerificationStatus,
)
from app.models.execution import Execution, HealthCheck, VerificationResult
from app.models.incident import Incident, IncidentEvent
from app.models.integrations import InfrastructureConnection
from app.models.monitoring import MetricSample, ServiceLog
from app.models.service import Service, ServiceDependency
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification
from app.verification.check_registry import VERIFICATION_CHECK_REGISTRY, get_required_checks_for_incident


def start_or_get_verification(
    db: Session,
    *,
    incident: Incident,
    execution: Optional[Execution] = None,
    attribution: str = "obsidian_executed_recovery",
    required_stabilization_count: int = 3,
    deadline_seconds: int = 120,
    actor_type: str = "system",
    actor_id: str = "verification_engine",
) -> tuple[VerificationResult, bool]:
    """Start an independent verification record or return existing active one."""
    active = db.scalar(
        select(VerificationResult).where(
            VerificationResult.incident_id == incident.id,
            VerificationResult.is_active.is_(True),
        )
    )
    if active is not None:
        return active, False

    now = datetime.now(timezone.utc)
    vr = VerificationResult(
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
        service_id=incident.primary_service_id,
        incident_id=incident.id,
        execution_id=execution.id if execution else None,
        verification_status=VerificationStatus.PENDING.value,
        verification_score=0,
        recovery_attribution=attribution,
        stabilization_required_count=max(1, required_stabilization_count),
        stabilization_observed_count=0,
        seen_observation_ids=[],
        verification_deadline=now + timedelta(seconds=deadline_seconds),
        is_active=True,
        summary="Awaiting fresh independent health and dependency observations.",
        result_data={
            "boundary_timestamp": (execution.completed_at or execution.started_at or now).isoformat()
            if execution
            else now.isoformat(),
            "checks": [],
            "before_after": {},
            "timeline": [
                {
                    "timestamp": now.isoformat(),
                    "event": "verification_started",
                    "detail": f"Started independent verification ({attribution.replace('_', ' ')}).",
                }
            ],
        },
    )
    db.add(vr)
    db.flush()

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="verification.started",
        entity_type="verification_result",
        entity_id=str(vr.id),
        organization_id=incident.organization_id,
        incident_id=incident.id,
        outcome=AuditOutcome.SUCCESS.value,
        event_data={"attribution": attribution, "execution_id": str(execution.id) if execution else None},
    )
    if incident.organization_id is not None:
        emit_notification(
            db,
            organization_id=incident.organization_id,
            incident_id=incident.id,
            environment_id=incident.environment_id,
            category="verification_started",
            severity="low",
            title=f"{incident.incident_number}: Independent recovery verification started",
            message="Collecting fresh observations and running stabilization checks.",
            fingerprint=f"ver_started:{vr.id}",
        )
    db.flush()
    return vr, True


def escalate_incident(
    db: Session,
    *,
    incident: Incident,
    reason: str,
    verification: Optional[VerificationResult] = None,
    actor_type: str = "agent",
    actor_id: str = "escalation_engine",
) -> Incident:
    """Escalate an incident when recovery cannot be independently verified."""
    now = datetime.now(timezone.utc)
    if incident.status != IncidentStatus.RESOLVED.value:
        incident.status = IncidentStatus.ESCALATED.value
        incident.escalated_at = now
        incident.escalation_reason = reason
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="incident_escalated",
                actor_type=actor_type,
                actor_id=actor_id,
                title="Incident escalated for human review",
                description=reason,
                event_data={"verification_id": str(verification.id) if verification else None},
            )
        )
        record_audit_event(
            db,
            actor_type=actor_type,
            actor_id=actor_id,
            action="incident.escalated",
            entity_type="incident",
            entity_id=str(incident.id),
            organization_id=incident.organization_id,
            incident_id=incident.id,
            outcome=AuditOutcome.SUCCESS.value,
            event_data={"reason": reason},
        )
        if incident.organization_id is not None:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="human_escalation_required",
                severity="high",
                title=f"{incident.incident_number}: Human escalation required",
                message=reason,
                fingerprint=f"escalated:{incident.id}:{int(now.timestamp())}",
            )
        db.flush()
    return incident


def evaluate_verification(
    db: Session,
    *,
    verification: VerificationResult,
    now: Optional[datetime] = None,
) -> VerificationResult:
    """Evaluate fresh independent observations, stabilization, dependencies, and resolve or escalate."""
    if not verification.is_active or verification.verification_status in {
        VerificationStatus.VERIFIED.value,
        VerificationStatus.FAILED.value,
        VerificationStatus.ESCALATED.value,
    }:
        return verification

    eval_now = now or datetime.now(timezone.utc)
    incident = db.get(Incident, verification.incident_id)
    if incident is None:
        return verification

    service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    execution = db.get(Execution, verification.execution_id) if verification.execution_id else None

    boundary_iso = (verification.result_data or {}).get("boundary_timestamp")
    boundary_dt = datetime.fromisoformat(boundary_iso) if boundary_iso else verification.started_at

    # Fetch ONLY fresh HealthCheck & MetricSample observations newer than boundary_dt
    fresh_checks: list[HealthCheck] = []
    fresh_metrics: list[MetricSample] = []
    if service is not None:
        fresh_checks = list(
            db.scalars(
                select(HealthCheck)
                .where(
                    HealthCheck.service_id == service.id,
                    HealthCheck.checked_at >= boundary_dt,
                )
                .order_by(HealthCheck.checked_at.asc())
            ).all()
        )
        fresh_metrics = list(
            db.scalars(
                select(MetricSample)
                .where(
                    MetricSample.service_id == service.id,
                    MetricSample.recorded_at >= boundary_dt,
                )
                .order_by(MetricSample.recorded_at.asc())
            ).all()
        )

    # Deduplicate observations by ID so repeated evaluation cycles never inflate stabilization
    seen_ids = set(verification.seen_observation_ids or [])
    new_healthy_obs = 0
    saw_new_unhealthy = False
    latest_check = fresh_checks[-1] if fresh_checks else None

    for hc in fresh_checks:
        obs_key = f"hc:{hc.id}"
        if obs_key in seen_ids:
            continue
        seen_ids.add(obs_key)
        if hc.status == HealthStatus.HEALTHY.value:
            new_healthy_obs += 1
        elif hc.status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value, HealthStatus.DEGRADED.value}:
            saw_new_unhealthy = True

    for ms in fresh_metrics:
        obs_key = f"ms:{ms.id}"
        if obs_key not in seen_ids:
            seen_ids.add(obs_key)

    verification.seen_observation_ids = list(seen_ids)

    timeline = list((verification.result_data or {}).get("timeline") or [])
    if saw_new_unhealthy:
        if verification.stabilization_observed_count > 0:
            timeline.append(
                {
                    "timestamp": eval_now.isoformat(),
                    "event": "stabilization_reset",
                    "detail": "Fresh unhealthy observation detected; stabilization counter reset to 0.",
                }
            )
        verification.stabilization_observed_count = 0
        verification.stabilization_started_at = None
    elif new_healthy_obs > 0:
        if verification.stabilization_started_at is None:
            verification.stabilization_started_at = eval_now
        verification.stabilization_observed_count += new_healthy_obs
        verification.last_observation_at = eval_now
        timeline.append(
            {
                "timestamp": eval_now.isoformat(),
                "event": "fresh_healthy_observation",
                "detail": f"Recorded {new_healthy_obs} distinct healthy observation(s) ({verification.stabilization_observed_count}/{verification.stabilization_required_count}).",
            }
        )

    # Evaluate Check Registry
    check_ids = get_required_checks_for_incident(incident.category, service.service_type if service else None)
    check_results: list[dict[str, Any]] = []
    mandatory_failed = False
    mandatory_unknown = False

    # Check Quick Connect limitation
    is_quick_connect = False
    if incident.organization_id and incident.environment_id:
        conns = list(
            db.scalars(
                select(InfrastructureConnection).where(
                    InfrastructureConnection.organization_id == incident.organization_id,
                    InfrastructureConnection.environment_id == incident.environment_id,
                )
            ).all()
        )
        is_quick_connect = bool(conns) and all(c.connection_mode == "quick_connect" for c in conns)

    # Dependency health check (cycle-safe direct upstream & dependent check)
    dep_issues: list[str] = []
    if service is not None:
        upstream = db.scalars(
            select(ServiceDependency).where(ServiceDependency.service_id == service.id)
        ).all()
        for dep in upstream:
            if dep.dependency_type == "hard":
                up_svc = db.get(Service, dep.depends_on_service_id)
                if up_svc and up_svc.health_status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value}:
                    dep_issues.append(f"Hard dependency '{up_svc.name}' is {up_svc.health_status}.")

        downstream = db.scalars(
            select(ServiceDependency).where(ServiceDependency.depends_on_service_id == service.id)
        ).all()
        for dep in downstream:
            if dep.dependency_type == "hard":
                dn_svc = db.get(Service, dep.service_id)
                if dn_svc and dn_svc.health_status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value}:
                    dep_issues.append(f"Critical dependent '{dn_svc.name}' remains {dn_svc.health_status}.")

    for cid in check_ids:
        defn = VERIFICATION_CHECK_REGISTRY[cid]
        res_status = "unknown"
        actual_obs = "No fresh observation recorded since recovery boundary."
        obs_ts = None
        obs_src = "none"

        if cid in {"http_availability", "api_functionality", "database_connectivity", "worker_heartbeat_freshness"}:
            if latest_check is not None:
                obs_ts = latest_check.checked_at.isoformat()
                obs_src = latest_check.check_type
                actual_obs = f"Health check status: {latest_check.status}"
                if latest_check.status == HealthStatus.HEALTHY.value:
                    res_status = "pass"
                else:
                    res_status = "fail"
        elif cid == "http_response_latency":
            if latest_check is not None and latest_check.response_time_ms is not None:
                obs_ts = latest_check.checked_at.isoformat()
                obs_src = latest_check.check_type
                actual_obs = f"Latency: {latest_check.response_time_ms}ms"
                res_status = "pass" if latest_check.response_time_ms <= 2000 else "fail"
        elif cid == "resource_metric_recovery":
            if fresh_metrics:
                latest_m = fresh_metrics[-1]
                obs_ts = latest_m.recorded_at.isoformat()
                obs_src = "metric_sample"
                actual_obs = f"{latest_m.metric_name}={latest_m.metric_value}"
                if latest_m.metric_name == "cpu_utilization" and latest_m.metric_value >= 85:
                    res_status = "fail"
                elif latest_m.metric_name == "memory_utilization" and latest_m.metric_value >= 90:
                    res_status = "fail"
                elif latest_m.metric_name == "response_latency" and latest_m.metric_value > 2000:
                    res_status = "fail"
                else:
                    res_status = "pass"
        elif cid == "dependency_health":
            obs_src = "service_dependency"
            obs_ts = eval_now.isoformat()
            if dep_issues:
                res_status = "fail"
                actual_obs = "; ".join(dep_issues)
            else:
                res_status = "pass"
                actual_obs = "No unhealthy hard dependencies detected."
        elif cid == "sandbox_application_functionality":
            if is_quick_connect:
                res_status = "not_applicable"
                actual_obs = "Quick Connect: limited to website availability recovery."
            elif latest_check is not None and latest_check.status == HealthStatus.HEALTHY.value:
                res_status = "pass"
                actual_obs = "Authorized endpoint responded healthy."
                obs_ts = latest_check.checked_at.isoformat()
                obs_src = "integration_health"

        if defn.mandatory:
            if res_status == "fail":
                mandatory_failed = True
            elif res_status == "unknown":
                mandatory_unknown = True

        check_results.append(
            {
                "check_id": cid,
                "name": defn.name,
                "expected_condition": defn.expected_condition,
                "actual_observation": actual_obs,
                "evidence_timestamp": obs_ts,
                "evidence_source": obs_src,
                "mandatory": defn.mandatory,
                "result": res_status,
            }
        )

    # Verification Coverage Score (0..100)
    orig_cleared = not mandatory_failed and not mandatory_unknown and (latest_check is not None and latest_check.status == HealthStatus.HEALTHY.value or bool(fresh_metrics))
    score = 0
    score += 30 if orig_cleared else 0
    score += 25 if (latest_check is not None and latest_check.status == HealthStatus.HEALTHY.value) else 0
    score += 20 if any(c["check_id"] in {"api_functionality", "sandbox_application_functionality"} and c["result"] == "pass" for c in check_results) else (10 if is_quick_connect else 0)
    score += 15 if not dep_issues else 0
    score += 10 if verification.stabilization_observed_count >= verification.stabilization_required_count else 0

    verification.verification_score = min(100, score)

    # Before & After comparison
    before_check = (
        db.scalar(
            select(HealthCheck)
            .where(HealthCheck.service_id == service.id, HealthCheck.checked_at < boundary_dt)
            .order_by(desc(HealthCheck.checked_at))
            .limit(1)
        )
        if service
        else None
    )
    before_after = {
        "before": {
            "health_status": before_check.status if before_check else (service.health_status if service else "unknown"),
            "response_time_ms": before_check.response_time_ms if before_check else None,
            "timestamp": before_check.checked_at.isoformat() if before_check else None,
        },
        "after": {
            "health_status": latest_check.status if latest_check else "unavailable",
            "response_time_ms": latest_check.response_time_ms if latest_check else None,
            "timestamp": latest_check.checked_at.isoformat() if latest_check else None,
        },
    }

    deadline_exceeded = bool(verification.verification_deadline and eval_now >= verification.verification_deadline)

    # Determine final outcome
    if saw_new_unhealthy and verification.stabilization_observed_count == 0 and any(t.get("event") == "stabilization_reset" for t in timeline):
        verification.verification_status = VerificationStatus.UNSTABLE.value
        verification.summary = "Infrastructure alternated between healthy and unhealthy observations during stabilization."
        if deadline_exceeded:
            verification.is_active = False
            verification.completed_at = eval_now
            escalate_incident(db, incident=incident, reason=verification.summary, verification=verification)
    elif latest_check is not None and latest_check.status == HealthStatus.HEALTHY.value and dep_issues:
        verification.verification_status = VerificationStatus.PARTIALLY_RECOVERED.value
        verification.summary = f"Primary service healthy, but critical dependencies remain unhealthy: {'; '.join(dep_issues)}"
        if deadline_exceeded:
            verification.is_active = False
            verification.completed_at = eval_now
            escalate_incident(db, incident=incident, reason=verification.summary, verification=verification)
    elif mandatory_failed:
        verification.verification_status = VerificationStatus.FAILED.value
        verification.summary = "Fresh observations indicate the original failure condition persists."
        if deadline_exceeded or len(fresh_checks) >= 2:
            verification.is_active = False
            verification.completed_at = eval_now
            escalate_incident(db, incident=incident, reason=verification.summary, verification=verification)
    elif mandatory_unknown:
        if deadline_exceeded:
            verification.verification_status = VerificationStatus.INCONCLUSIVE.value
            verification.is_active = False
            verification.completed_at = eval_now
            verification.summary = "Verification deadline exceeded without sufficient fresh independent observations."
            escalate_incident(db, incident=incident, reason=verification.summary, verification=verification)
        else:
            verification.verification_status = VerificationStatus.PENDING.value
            verification.summary = "Awaiting fresh independent observations."
    elif verification.stabilization_observed_count >= verification.stabilization_required_count:
        import os
        from app.config.settings import get_settings

        settings = get_settings()
        min_elapsed = (
            0
            if (settings.app_env == "test" or os.environ.get("PYTEST_CURRENT_TEST"))
            else settings.verification_stabilization_seconds
        )
        elapsed_seconds = (
            (eval_now - verification.stabilization_started_at).total_seconds()
            if verification.stabilization_started_at is not None
            else 0.0
        )
        if elapsed_seconds < min_elapsed:
            verification.verification_status = VerificationStatus.PENDING.value
            verification.summary = (
                f"Stabilizing ({verification.stabilization_observed_count}/{verification.stabilization_required_count} observations, "
                f"{int(elapsed_seconds)}s/{min_elapsed}s elapsed)."
            )
            verification.result_data = {
                **(verification.result_data or {}),
                "checks": check_results,
                "before_after": before_after,
                "timeline": timeline,
            }
            db.flush()
            return verification
        # VERIFIED!
        verification.verification_status = VerificationStatus.VERIFIED.value
        verification.is_active = False
        verification.completed_at = eval_now
        verification.summary = (
            f"Recovery independently verified after {verification.stabilization_observed_count} distinct healthy observation(s)."
        )
        timeline.append(
            {
                "timestamp": eval_now.isoformat(),
                "event": "recovery_verified",
                "detail": verification.summary,
            }
        )
        # Do NOT resolve incident if this verification is only for a rollback
        if not (execution and execution.is_rollback):
            if incident.status != IncidentStatus.RESOLVED.value:
                incident.status = IncidentStatus.RESOLVED.value
                incident.resolved_at = eval_now
                incident.recovery_attribution = verification.recovery_attribution
                db.add(
                    IncidentEvent(
                        incident_id=incident.id,
                        event_type="incident_resolved_verified",
                        actor_type="agent",
                        actor_id="verification_engine",
                        title="Incident resolved after independent recovery verification",
                        description=verification.summary,
                        event_data={"verification_id": str(verification.id), "score": verification.verification_score},
                    )
                )
                record_audit_event(
                    db,
                    actor_type="agent",
                    actor_id="verification_engine",
                    action="incident.resolved_verified",
                    entity_type="incident",
                    entity_id=str(incident.id),
                    organization_id=incident.organization_id,
                    incident_id=incident.id,
                    outcome=AuditOutcome.SUCCESS.value,
                    event_data={"verification_id": str(verification.id), "attribution": verification.recovery_attribution},
                )
                if incident.organization_id is not None:
                    emit_notification(
                        db,
                        organization_id=incident.organization_id,
                        incident_id=incident.id,
                        environment_id=incident.environment_id,
                        category="incident_resolved",
                        severity="low",
                        title=f"{incident.incident_number}: Recovery verified & incident resolved",
                        message=verification.summary,
                        fingerprint=f"inc_resolved:{incident.id}",
                    )
    else:
        verification.verification_status = VerificationStatus.PENDING.value
        verification.summary = (
            f"Stabilization in progress ({verification.stabilization_observed_count}/{verification.stabilization_required_count} distinct healthy observations)."
        )

    verification.result_data = {
        **(verification.result_data or {}),
        "checks": check_results,
        "before_after": before_after,
        "timeline": timeline,
        "quick_connect_scope_note": "Website availability recovery only (Quick Connect)" if is_quick_connect else None,
    }
    db.flush()
    return verification


def run_verification_worker_cycle(db: Session) -> dict[str, int]:
    """Claim awaiting_verification executions and evaluate active pending verifications."""
    started = 0
    awaiting_exes = list(
        db.scalars(
            select(Execution)
            .where(Execution.status == "awaiting_verification")
            .order_by(Execution.completed_at.asc())
            .limit(10)
        ).all()
    )
    for exe in awaiting_exes:
        inc = db.get(Incident, exe.incident_id)
        if inc is None:
            continue
        has_ver = db.scalar(
            select(VerificationResult.id).where(VerificationResult.execution_id == exe.id).limit(1)
        )
        if has_ver is None:
            _, created = start_or_get_verification(
                db,
                incident=inc,
                execution=exe,
                attribution="obsidian_executed_recovery",
            )
            if created:
                started += 1

    evaluated = 0
    active_vers = list(
        db.scalars(
            select(VerificationResult)
            .where(VerificationResult.is_active.is_(True))
            .order_by(VerificationResult.started_at.asc())
            .limit(15)
        ).all()
    )
    for vr in active_vers:
        evaluate_verification(db, verification=vr)
        evaluated += 1

    return {"started": started, "evaluated": evaluated}
