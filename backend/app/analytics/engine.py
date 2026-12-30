"""Centralized PostgreSQL-backed Operational Analytics & Business Impact Engine."""

import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.models.analytics import BusinessCostModel, BusinessServiceMapping, ReliabilityObjective
from app.models.audit import AuditEvent
from app.models.auth import Organization, TargetEnvironment
from app.models.enums import (
    ApprovalStatus,
    ExecutionStatus,
    HealthStatus,
    IncidentStatus,
    SafetyDecisionType,
    VerificationStatus,
)
from app.models.execution import Execution, HealthCheck, VerificationResult
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.integrations import InfrastructureConnection, Notification
from app.models.investigation import Investigation
from app.models.monitoring import MonitoringConfiguration
from app.models.recovery import Approval, RecoveryPlan, Runbook, SafetyDecision
from app.models.service import Service, ServiceDependency


def parse_period_bounds(
    period: str = "7d",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> tuple[datetime, datetime, str]:
    now = datetime.now(timezone.utc)
    if period == "custom":
        if start_date is None or end_date is None:
            raise AppError("start_date and end_date are required for custom period", status_code=422, code="INVALID_PERIOD")
        s = start_date if start_date.tzinfo else start_date.replace(tzinfo=timezone.utc)
        e = end_date if end_date.tzinfo else end_date.replace(tzinfo=timezone.utc)
        if e <= s:
            raise AppError("end_date must be after start_date", status_code=422, code="INVALID_PERIOD")
        if (e - s).days > 90:
            raise AppError("Reporting period cannot exceed 90 days", status_code=422, code="PERIOD_TOO_LARGE")
        return s, e, "custom"
    delta_map = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30)}
    if period not in delta_map:
        raise AppError("period must be one of: 24h, 7d, 30d, custom", status_code=422, code="INVALID_PERIOD")
    return now - delta_map[period], now, period


def _kpi(
    *,
    value: Optional[float],
    unit: str,
    sample_count: int,
    definition: str,
    unavailable_reason: Optional[str] = None,
    coverage_pct: Optional[float] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "value": round(value, 2) if value is not None else None,
        "unit": unit,
        "sample_count": sample_count,
        "definition": definition,
        "available": value is not None,
        "unavailable_reason": None if value is not None else (unavailable_reason or "Insufficient observations"),
    }
    if coverage_pct is not None:
        out["coverage_pct"] = round(coverage_pct, 1)
    if extra:
        out.update(extra)
    return out


def compute_operational_kpis(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID] = None,
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    """Single source of truth for MTTD, MTTA, MTTR, Verified Automation Success, Recurrence, and Availability."""
    inc_stmt = select(Incident).where(Incident.detected_at >= start_dt, Incident.detected_at <= end_dt)
    if org_ids is not None:
        inc_stmt = inc_stmt.where(Incident.organization_id.in_(org_ids))
    if env_id is not None:
        inc_stmt = inc_stmt.where(Incident.environment_id == env_id)
    incidents = list(db.scalars(inc_stmt).all())
    inc_ids = [i.id for i in incidents]

    # MTTD: only when Evidence explicitly carries failure_onset_at
    mttd_samples: list[float] = []
    mtta_samples: list[float] = []
    if inc_ids:
        onset_rows = db.scalars(
            select(Evidence).where(Evidence.incident_id.in_(inc_ids))
        ).all()
        onset_by_inc: dict[uuid.UUID, datetime] = {}
        for ev in onset_rows:
            raw_onset = (ev.structured_data or {}).get("failure_onset_at")
            if isinstance(raw_onset, str):
                try:
                    dt = datetime.fromisoformat(raw_onset)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    if ev.incident_id not in onset_by_inc or dt < onset_by_inc[ev.incident_id]:
                        onset_by_inc[ev.incident_id] = dt
                except ValueError:
                    pass
        for inc in incidents:
            if inc.id in onset_by_inc and inc.detected_at >= onset_by_inc[inc.id]:
                mttd_samples.append((inc.detected_at - onset_by_inc[inc.id]).total_seconds())

        ack_events = db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id.in_(inc_ids), IncidentEvent.event_type == "incident_acknowledged")
            .order_by(IncidentEvent.created_at.asc())
        ).all()
        ack_by_inc: dict[uuid.UUID, datetime] = {}
        for ae in ack_events:
            if ae.incident_id not in ack_by_inc:
                ack_by_inc[ae.incident_id] = ae.created_at
        for inc in incidents:
            if inc.id in ack_by_inc and ack_by_inc[inc.id] >= inc.detected_at:
                mtta_samples.append((ack_by_inc[inc.id] - inc.detected_at).total_seconds())

    # MTTR: verified non-rollback resolutions (Stage 8 semantics)
    ver_stmt = select(VerificationResult).where(
        VerificationResult.started_at >= start_dt,
        VerificationResult.started_at <= end_dt,
    )
    if org_ids is not None:
        ver_stmt = ver_stmt.where(VerificationResult.organization_id.in_(org_ids))
    if env_id is not None:
        ver_stmt = ver_stmt.where(VerificationResult.environment_id == env_id)
    verifications = list(db.scalars(ver_stmt).all())

    inc_map = {i.id: i for i in incidents}
    mttr_samples: list[float] = []
    for v in verifications:
        if v.verification_status == VerificationStatus.VERIFIED.value and v.completed_at is not None:
            inc = inc_map.get(v.incident_id) or db.get(Incident, v.incident_id)
            if inc and v.completed_at >= inc.detected_at:
                mttr_samples.append((v.completed_at - inc.detected_at).total_seconds())

    # Executions & Verified Automation Success Rate
    exe_stmt = select(Execution).where(Execution.created_at >= start_dt, Execution.created_at <= end_dt)
    if org_ids is not None:
        exe_stmt = exe_stmt.where(Execution.organization_id.in_(org_ids))
    if env_id is not None:
        exe_stmt = exe_stmt.where(Execution.environment_id == env_id)
    executions = list(db.scalars(exe_stmt).all())

    non_rb_exes = [e for e in executions if not e.is_rollback]
    completed_exes = [
        e
        for e in non_rb_exes
        if e.status in (ExecutionStatus.SUCCEEDED.value, ExecutionStatus.ACTION_COMPLETED.value)
    ]
    ver_by_exe = {v.execution_id: v for v in verifications if v.execution_id is not None}

    verified_auto_success = 0
    determinate_exes = 0
    pending_ver = 0
    uncertain_exes = 0
    for e in non_rb_exes:
        if e.status == ExecutionStatus.OUTCOME_UNCERTAIN.value:
            uncertain_exes += 1
            continue
        v = ver_by_exe.get(e.id)
        if v is None or v.verification_status == VerificationStatus.PENDING.value:
            pending_ver += 1
            continue
        if v.verification_status in {
            VerificationStatus.VERIFIED.value,
            VerificationStatus.FAILED.value,
            VerificationStatus.ESCALATED.value,
            VerificationStatus.PARTIALLY_RECOVERED.value,
            VerificationStatus.UNSTABLE.value,
        }:
            determinate_exes += 1
            if (
                v.verification_status == VerificationStatus.VERIFIED.value
                and v.recovery_attribution == "obsidian_executed_recovery"
            ):
                verified_auto_success += 1

    # Observed Availability from HealthCheck
    svc_stmt = select(Service).where(Service.is_active.is_(True))
    if org_ids is not None:
        svc_stmt = svc_stmt.where(Service.organization_id.in_(org_ids))
    if env_id is not None:
        svc_stmt = svc_stmt.where(Service.environment_id == env_id)
    services = list(db.scalars(svc_stmt).all())
    svc_ids = [s.id for s in services]

    total_checks = 0
    healthy_checks = 0
    monitored_svc_count = 0
    latest_check_at: Optional[datetime] = None
    if svc_ids:
        monitored_svc_count = int(
            db.scalar(
                select(func.count(MonitoringConfiguration.id)).where(
                    MonitoringConfiguration.service_id.in_(svc_ids),
                    MonitoringConfiguration.is_enabled.is_(True),
                )
            )
            or 0
        )
        hc_rows = db.execute(
            select(HealthCheck.status, func.count(HealthCheck.id), func.max(HealthCheck.checked_at))
            .where(
                HealthCheck.service_id.in_(svc_ids),
                HealthCheck.checked_at >= start_dt,
                HealthCheck.checked_at <= end_dt,
            )
            .group_by(HealthCheck.status)
        ).all()
        for status_val, cnt, max_dt in hc_rows:
            if status_val != HealthStatus.UNKNOWN.value:
                total_checks += int(cnt)
            if status_val in {HealthStatus.HEALTHY.value, HealthStatus.DEGRADED.value}:
                healthy_checks += int(cnt)
            if max_dt and (latest_check_at is None or max_dt > latest_check_at):
                latest_check_at = max_dt

    coverage_pct = (monitored_svc_count / len(services) * 100.0) if services else 0.0
    recurrent_count = sum(1 for i in incidents if i.recurrence_of_incident_id is not None)

    return {
        "reporting_period": {"start": start_dt.isoformat(), "end": end_dt.isoformat()},
        "data_freshness": latest_check_at.isoformat() if latest_check_at else None,
        "total_incidents": len(incidents),
        "active_incidents": sum(1 for i in incidents if i.status != IncidentStatus.RESOLVED.value),
        "verified_resolved_incidents": sum(
            1 for v in verifications if v.verification_status == VerificationStatus.VERIFIED.value
        ),
        "mttd": _kpi(
            value=(sum(mttd_samples) / len(mttd_samples)) if mttd_samples else None,
            unit="seconds",
            sample_count=len(mttd_samples),
            definition="Mean elapsed seconds from recorded failure onset to Incident.detected_at.",
            unavailable_reason="No incidents with recorded failure onset timestamps in period.",
        ),
        "mtta": _kpi(
            value=(sum(mtta_samples) / len(mtta_samples)) if mtta_samples else None,
            unit="seconds",
            sample_count=len(mtta_samples),
            definition="Mean elapsed seconds from Incident.detected_at to recorded acknowledgement event.",
            unavailable_reason="No recorded acknowledgement events in period.",
        ),
        "mttr": _kpi(
            value=(sum(mttr_samples) / len(mttr_samples)) if mttr_samples else None,
            unit="seconds",
            sample_count=len(mttr_samples),
            definition="Mean elapsed seconds from Incident.detected_at to independently verified restoration.",
            unavailable_reason="No independently verified incident resolutions in period.",
        ),
        "verified_automation_success_rate": _kpi(
            value=(verified_auto_success / determinate_exes * 100.0) if determinate_exes > 0 else None,
            unit="percent",
            sample_count=determinate_exes,
            definition="OBSIDIAN-executed verified non-rollback recoveries divided by determinate non-rollback executions.",
            unavailable_reason="No determinate non-rollback recovery executions in period.",
            extra={
                "verified_success_count": verified_auto_success,
                "pending_verification_count": pending_ver,
                "uncertain_count": uncertain_exes,
            },
        ),
        "action_completion_rate": _kpi(
            value=(len(completed_exes) / len(non_rb_exes) * 100.0) if non_rb_exes else None,
            unit="percent",
            sample_count=len(non_rb_exes),
            definition="Completed non-rollback recovery actions divided by total non-rollback executions (distinct from verified recovery).",
            unavailable_reason="No recovery executions in period.",
        ),
        "recurrence_rate": _kpi(
            value=(recurrent_count / len(incidents) * 100.0) if incidents else None,
            unit="percent",
            sample_count=len(incidents),
            definition="Incidents linked via recurrence_of_incident_id divided by total incidents in period.",
            unavailable_reason="No incidents in period.",
            extra={"recurrent_count": recurrent_count},
        ),
        "observed_availability": _kpi(
            value=(healthy_checks / total_checks * 100.0) if total_checks > 0 else None,
            unit="percent",
            sample_count=total_checks,
            coverage_pct=coverage_pct,
            definition="Healthy + degraded sampled HealthChecks divided by total HealthChecks (sampled availability, not continuous uptime).",
            unavailable_reason="No monitoring observations recorded in period.",
        ),
    }


def compute_infrastructure_reliability(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID] = None,
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    svc_stmt = select(Service).where(Service.is_active.is_(True)).order_by(Service.name.asc())
    if org_ids is not None:
        svc_stmt = svc_stmt.where(Service.organization_id.in_(org_ids))
    if env_id is not None:
        svc_stmt = svc_stmt.where(Service.environment_id == env_id)
    services = list(db.scalars(svc_stmt).all())

    items: list[dict[str, Any]] = []
    for svc in services:
        hc_rows = db.execute(
            select(
                HealthCheck.status,
                func.count(HealthCheck.id),
                func.avg(HealthCheck.response_time_ms),
                func.max(HealthCheck.checked_at),
            )
            .where(HealthCheck.service_id == svc.id, HealthCheck.checked_at >= start_dt, HealthCheck.checked_at <= end_dt)
            .group_by(HealthCheck.status)
        ).all()
        counts = {"healthy": 0, "degraded": 0, "unhealthy": 0, "unreachable": 0, "unknown": 0}
        latencies: list[float] = []
        last_healthy_at: Optional[datetime] = None
        for st, cnt, avg_lat, max_dt in hc_rows:
            if st in counts:
                counts[st] += int(cnt)
            if avg_lat is not None and st in {"healthy", "degraded"}:
                latencies.append(float(avg_lat))
            if st == "healthy" and max_dt is not None:
                last_healthy_at = max_dt

        total = sum(counts.values())
        known_total = counts["healthy"] + counts["degraded"] + counts["unhealthy"] + counts["unreachable"]
        avail = ((counts["healthy"] + counts["degraded"]) / known_total * 100.0) if known_total > 0 else None
        inc_count = int(
            db.scalar(
                select(func.count(Incident.id)).where(
                    Incident.primary_service_id == svc.id,
                    Incident.detected_at >= start_dt,
                    Incident.detected_at <= end_dt,
                )
            )
            or 0
        )
        ver_count = int(
            db.scalar(
                select(func.count(VerificationResult.id)).where(
                    VerificationResult.service_id == svc.id,
                    VerificationResult.verification_status == VerificationStatus.VERIFIED.value,
                    VerificationResult.started_at >= start_dt,
                    VerificationResult.started_at <= end_dt,
                )
            )
            or 0
        )
        rec_count = int(
            db.scalar(
                select(func.count(Incident.id)).where(
                    Incident.primary_service_id == svc.id,
                    Incident.recurrence_of_incident_id.is_not(None),
                    Incident.detected_at >= start_dt,
                    Incident.detected_at <= end_dt,
                )
            )
            or 0
        )
        items.append(
            {
                "service_id": str(svc.id),
                "service_name": svc.name,
                "service_key": svc.service_key,
                "service_type": svc.service_type,
                "health_status": svc.health_status,
                "observed_availability_pct": round(avail, 2) if avail is not None else None,
                "total_observations": total,
                "counts": counts,
                "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "incident_count": inc_count,
                "verified_recovery_count": ver_count,
                "recurrence_count": rec_count,
                "last_healthy_at": last_healthy_at.isoformat() if last_healthy_at else None,
            }
        )
    return {"services": items, "total_services": len(items)}


def compute_incident_intelligence(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID] = None,
    start_dt: datetime,
    end_dt: datetime,
    service_id: Optional[uuid.UUID] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    stmt = select(Incident).where(Incident.detected_at >= start_dt, Incident.detected_at <= end_dt)
    if org_ids is not None:
        stmt = stmt.where(Incident.organization_id.in_(org_ids))
    if env_id is not None:
        stmt = stmt.where(Incident.environment_id == env_id)
    if service_id is not None:
        stmt = stmt.where(Incident.primary_service_id == service_id)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if category:
        stmt = stmt.where(Incident.category == category)
    if status:
        stmt = stmt.where(Incident.status == status)

    incidents = list(db.scalars(stmt.order_by(Incident.detected_at.asc())).all())
    by_day: dict[str, int] = defaultdict(int)
    by_severity: dict[str, int] = defaultdict(int)
    by_category: dict[str, int] = defaultdict(int)
    by_source: dict[str, int] = defaultdict(int)
    by_service: dict[str, int] = defaultdict(int)

    svc_names = {
        s.id: s.name
        for s in db.scalars(
            select(Service).where(Service.id.in_([i.primary_service_id for i in incidents if i.primary_service_id]))
        ).all()
    } if incidents else {}

    escalated = 0
    recurrent = 0
    for inc in incidents:
        by_day[inc.detected_at.date().isoformat()] += 1
        by_severity[inc.severity] += 1
        by_category[inc.category] += 1
        by_source[inc.source] += 1
        if inc.primary_service_id:
            by_service[svc_names.get(inc.primary_service_id, str(inc.primary_service_id))] += 1
        if inc.escalation_reason:
            escalated += 1
        if inc.recurrence_of_incident_id is not None:
            recurrent += 1

    return {
        "total": len(incidents),
        "escalated": escalated,
        "recurrent": recurrent,
        "trend": [{"date": k, "count": v} for k, v in sorted(by_day.items())],
        "by_severity": [{"name": k, "value": v} for k, v in by_severity.items()],
        "by_category": [{"name": k, "value": v} for k, v in by_category.items()],
        "by_source": [{"name": k, "value": v} for k, v in by_source.items()],
        "top_services": [
            {"service_name": k, "incident_count": v}
            for k, v in sorted(by_service.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
    }


def compute_recovery_effectiveness(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID] = None,
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    plan_stmt = select(RecoveryPlan).where(RecoveryPlan.created_at >= start_dt, RecoveryPlan.created_at <= end_dt)
    sd_stmt = select(SafetyDecision).where(SafetyDecision.created_at >= start_dt, SafetyDecision.created_at <= end_dt)
    app_stmt = select(Approval).where(Approval.requested_at >= start_dt, Approval.requested_at <= end_dt)
    exe_stmt = select(Execution).where(Execution.created_at >= start_dt, Execution.created_at <= end_dt)
    ver_stmt = select(VerificationResult).where(VerificationResult.started_at >= start_dt, VerificationResult.started_at <= end_dt)

    if org_ids is not None:
        plan_stmt = plan_stmt.where(RecoveryPlan.organization_id.in_(org_ids))
        sd_stmt = sd_stmt.where(SafetyDecision.organization_id.in_(org_ids))
        app_stmt = app_stmt.where(Approval.organization_id.in_(org_ids))
        exe_stmt = exe_stmt.where(Execution.organization_id.in_(org_ids))
        ver_stmt = ver_stmt.where(VerificationResult.organization_id.in_(org_ids))
    if env_id is not None:
        plan_stmt = plan_stmt.where(RecoveryPlan.environment_id == env_id)
        sd_stmt = sd_stmt.where(SafetyDecision.environment_id == env_id)
        app_stmt = app_stmt.where(Approval.environment_id == env_id)
        exe_stmt = exe_stmt.where(Execution.environment_id == env_id)
        ver_stmt = ver_stmt.where(VerificationResult.environment_id == env_id)

    plans = list(db.scalars(plan_stmt).all())
    decisions = list(db.scalars(sd_stmt).all())
    approvals = list(db.scalars(app_stmt).all())
    executions = list(db.scalars(exe_stmt).all())
    verifications = list(db.scalars(ver_stmt).all())

    ver_by_exe = {v.execution_id: v for v in verifications if v.execution_id is not None}
    plan_map = {p.id: p for p in plans}

    rb_stats: dict[str, dict[str, Any]] = {}
    for p in plans:
        rb = db.get(Runbook, p.runbook_id) if p.runbook_id else None
        key = rb.runbook_key if rb else "unassigned"
        if key not in rb_stats:
            rb_stats[key] = {
                "runbook_key": key,
                "name": rb.name if rb else "Unassigned",
                "version": rb.version if rb else None,
                "usage_count": 0,
                "executions": 0,
                "verified_recoveries": 0,
                "determinate_failures": 0,
                "pending_or_unknown": 0,
            }
        rb_stats[key]["usage_count"] += 1

    for e in executions:
        if e.is_rollback:
            continue
        p = plan_map.get(e.recovery_plan_id) or db.get(RecoveryPlan, e.recovery_plan_id)
        rb = db.get(Runbook, p.runbook_id) if p and p.runbook_id else None
        key = rb.runbook_key if rb else "unassigned"
        if key not in rb_stats:
            rb_stats[key] = {
                "runbook_key": key,
                "name": rb.name if rb else "Unassigned",
                "version": rb.version if rb else None,
                "usage_count": 0,
                "executions": 0,
                "verified_recoveries": 0,
                "determinate_failures": 0,
                "pending_or_unknown": 0,
            }
        rb_stats[key]["executions"] += 1
        v = ver_by_exe.get(e.id)
        if v is None or v.verification_status in {VerificationStatus.PENDING.value, VerificationStatus.INCONCLUSIVE.value}:
            rb_stats[key]["pending_or_unknown"] += 1
        elif v.verification_status == VerificationStatus.VERIFIED.value:
            rb_stats[key]["verified_recoveries"] += 1
        else:
            rb_stats[key]["determinate_failures"] += 1

    before_after_samples = [
        {
            "verification_id": str(v.id),
            "incident_id": str(v.incident_id),
            "verification_status": v.verification_status,
            "verification_score": v.verification_score,
            "before_after": (v.result_data or {}).get("before_after"),
        }
        for v in verifications[:10]
        if (v.result_data or {}).get("before_after")
    ]

    return {
        "funnel": {
            "plans_generated": len(plans),
            "blocked_by_safety": sum(1 for d in decisions if d.decision == SafetyDecisionType.BLOCKED.value),
            "awaiting_approval": sum(1 for a in approvals if a.status == ApprovalStatus.PENDING.value),
            "approved_plans": sum(1 for a in approvals if a.status == ApprovalStatus.APPROVED.value),
            "executions_total": len(executions),
            "executions_completed": sum(
                1
                for e in executions
                if e.status in (ExecutionStatus.SUCCEEDED.value, ExecutionStatus.ACTION_COMPLETED.value)
            ),
            "executions_failed": sum(1 for e in executions if e.status == ExecutionStatus.FAILED.value),
            "executions_uncertain": sum(1 for e in executions if e.status == ExecutionStatus.OUTCOME_UNCERTAIN.value),
            "verified_recoveries": sum(
                1 for v in verifications if v.verification_status == VerificationStatus.VERIFIED.value
            ),
            "partial_recoveries": sum(
                1 for v in verifications if v.verification_status == VerificationStatus.PARTIALLY_RECOVERED.value
            ),
            "failed_verifications": sum(
                1 for v in verifications if v.verification_status == VerificationStatus.FAILED.value
            ),
            "rollbacks": sum(1 for e in executions if e.is_rollback),
        },
        "runbooks": list(rb_stats.values()),
        "before_after_comparisons": before_after_samples,
    }


def _merge_overlapping_intervals(intervals: list[tuple[datetime, datetime]]) -> float:
    """Prevent double-counting overlapping downtime intervals across shared business functions."""
    if not intervals:
        return 0.0
    sorted_iv = sorted(intervals, key=lambda x: x[0])
    merged: list[tuple[datetime, datetime]] = [sorted_iv[0]]
    for start, end in sorted_iv[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return sum((e - s).total_seconds() / 60.0 for s, e in merged)


def compute_business_impact(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID] = None,
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    inc_stmt = select(Incident).where(Incident.detected_at >= start_dt, Incident.detected_at <= end_dt)
    map_stmt = select(BusinessServiceMapping)
    if org_ids is not None:
        inc_stmt = inc_stmt.where(Incident.organization_id.in_(org_ids))
        map_stmt = map_stmt.where(BusinessServiceMapping.organization_id.in_(org_ids))
    if env_id is not None:
        inc_stmt = inc_stmt.where(Incident.environment_id == env_id)
        map_stmt = map_stmt.where(BusinessServiceMapping.environment_id == env_id)

    incidents = list(db.scalars(inc_stmt).all())
    mappings = {m.service_id: m for m in db.scalars(map_stmt).all()}

    direct_impacts: list[dict[str, Any]] = []
    potential_impacts: list[dict[str, Any]] = []
    unmapped_services: set[str] = set()
    downtime_intervals: list[tuple[datetime, datetime]] = []

    for inc in incidents:
        end_ts = inc.resolved_at or datetime.now(timezone.utc)
        if end_ts > inc.detected_at:
            downtime_intervals.append((inc.detected_at, end_ts))
        if inc.primary_service_id and inc.primary_service_id in mappings:
            m = mappings[inc.primary_service_id]
            direct_impacts.append(
                {
                    "incident_id": str(inc.id),
                    "incident_number": inc.incident_number,
                    "business_function": m.business_function_name,
                    "criticality": m.business_criticality,
                    "impact_type": "directly_observed",
                    "duration_minutes": round((end_ts - inc.detected_at).total_seconds() / 60.0, 2),
                    "status": inc.status,
                }
            )
            # Check downstream dependents for potential impact
            deps = db.scalars(
                select(ServiceDependency).where(ServiceDependency.depends_on_service_id == inc.primary_service_id)
            ).all()
            for d in deps:
                if d.service_id in mappings:
                    dm = mappings[d.service_id]
                    potential_impacts.append(
                        {
                            "incident_id": str(inc.id),
                            "incident_number": inc.incident_number,
                            "business_function": dm.business_function_name,
                            "impact_type": "potential_dependency_impact",
                            "dependency_type": d.dependency_type,
                        }
                    )
        elif inc.primary_service_id:
            svc = db.get(Service, inc.primary_service_id)
            if svc:
                unmapped_services.add(svc.name)

    merged_downtime_minutes = round(_merge_overlapping_intervals(downtime_intervals), 2)

    # Financial estimation
    cm_stmt = select(BusinessCostModel).where(BusinessCostModel.is_enabled.is_(True))
    if org_ids is not None:
        cm_stmt = cm_stmt.where(BusinessCostModel.organization_id.in_(org_ids))
    if env_id is not None:
        cm_stmt = cm_stmt.where(BusinessCostModel.environment_id == env_id)
    cost_model = db.scalar(cm_stmt.order_by(desc(BusinessCostModel.updated_at)).limit(1))

    if cost_model is None:
        financial_estimate: dict[str, Any] = {
            "configured": False,
            "label": "Financial impact not configured.",
            "estimated_downtime_cost": None,
            "currency": None,
        }
    else:
        est_cost = round(merged_downtime_minutes * cost_model.cost_per_minute, 2)
        financial_estimate = {
            "configured": True,
            "label": (
                "Sandbox estimate — not actual revenue loss."
                if cost_model.is_demo_estimate
                else "Estimated operational downtime impact (not accounting records)."
            ),
            "is_demo_estimate": cost_model.is_demo_estimate,
            "currency": cost_model.currency,
            "cost_per_minute": cost_model.cost_per_minute,
            "merged_downtime_minutes": merged_downtime_minutes,
            "estimated_downtime_cost": est_cost,
            "formula": "merged_non_overlapping_downtime_minutes * cost_per_minute",
            "assumptions": cost_model.assumptions or "Linear cost-per-minute model across merged downtime intervals.",
            "limitations": "Overlapping incidents are merged to avoid double-counting; sampled monitoring may not capture sub-interval blips.",
        }

    # Reliability Objectives comparison
    obj_stmt = select(ReliabilityObjective)
    if org_ids is not None:
        obj_stmt = obj_stmt.where(ReliabilityObjective.organization_id.in_(org_ids))
    if env_id is not None:
        obj_stmt = obj_stmt.where(ReliabilityObjective.environment_id == env_id)
    obj = db.scalar(obj_stmt.order_by(desc(ReliabilityObjective.updated_at)).limit(1))
    kpis = compute_operational_kpis(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt)

    objectives_eval: list[dict[str, Any]] = []
    if obj:
        if obj.target_availability_pct is not None:
            meas = kpis["observed_availability"]["value"]
            objectives_eval.append(
                {
                    "objective": "Target Service Availability",
                    "target": f"{obj.target_availability_pct}%",
                    "measured": f"{meas}%" if meas is not None else "Insufficient data",
                    "status": "insufficient_data" if meas is None else ("met" if meas >= obj.target_availability_pct else "missed"),
                }
            )
        if obj.target_mttr_seconds is not None:
            meas = kpis["mttr"]["value"]
            objectives_eval.append(
                {
                    "objective": "Target Verified Restoration (MTTR)",
                    "target": f"{obj.target_mttr_seconds}s",
                    "measured": f"{meas}s" if meas is not None else "Insufficient data",
                    "status": "insufficient_data" if meas is None else ("met" if meas <= obj.target_mttr_seconds else "missed"),
                }
            )

    return {
        "merged_downtime_minutes": merged_downtime_minutes,
        "direct_impacts": direct_impacts,
        "potential_impacts": potential_impacts,
        "unmapped_affected_services": sorted(unmapped_services),
        "financial_estimate": financial_estimate,
        "reliability_objectives": objectives_eval,
    }


def compute_platform_analytics(db: Session, *, start_dt: datetime, end_dt: datetime) -> dict[str, Any]:
    """Project Admin aggregated platform metrics (no customer evidence/secrets leaked)."""
    return {
        "reporting_period": {"start": start_dt.isoformat(), "end": end_dt.isoformat()},
        "organizations_total": int(db.scalar(select(func.count(Organization.id))) or 0),
        "organizations_active": int(db.scalar(select(func.count(Organization.id)).where(Organization.is_active.is_(True))) or 0),
        "environments_total": int(db.scalar(select(func.count(TargetEnvironment.id))) or 0),
        "services_total": int(db.scalar(select(func.count(Service.id)).where(Service.is_active.is_(True))) or 0),
        "connections_active": int(
            db.scalar(
                select(func.count(InfrastructureConnection.id)).where(InfrastructureConnection.status == "connected")
            )
            or 0
        ),
        "incidents_in_period": int(
            db.scalar(select(func.count(Incident.id)).where(Incident.detected_at >= start_dt, Incident.detected_at <= end_dt)) or 0
        ),
        "investigations_in_period": int(
            db.scalar(
                select(func.count(Investigation.id)).where(Investigation.created_at >= start_dt, Investigation.created_at <= end_dt)
            )
            or 0
        ),
        "executions_in_period": int(
            db.scalar(select(func.count(Execution.id)).where(Execution.created_at >= start_dt, Execution.created_at <= end_dt)) or 0
        ),
        "verifications_in_period": int(
            db.scalar(
                select(func.count(VerificationResult.id)).where(
                    VerificationResult.started_at >= start_dt, VerificationResult.started_at <= end_dt
                )
            )
            or 0
        ),
        "notifications_in_period": int(
            db.scalar(
                select(func.count(Notification.id)).where(Notification.created_at >= start_dt, Notification.created_at <= end_dt)
            )
            or 0
        ),
        "audit_events_in_period": int(
            db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.created_at >= start_dt, AuditEvent.created_at <= end_dt)) or 0
        ),
    }
