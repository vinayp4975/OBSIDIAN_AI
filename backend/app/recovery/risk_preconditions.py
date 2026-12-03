from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from app.models.auth import TargetEnvironment
from app.models.enums import Criticality, EnvironmentType, RiskLevel
from app.models.incident import Evidence, Incident
from app.models.recovery import Runbook
from app.models.service import Service


def evaluate_preconditions(
    *,
    incident: Incident,
    environment: Optional[TargetEnvironment],
    service: Optional[Service],
    evidence_rows: list[Evidence],
    runbook: Optional[Runbook],
    capability_validation: dict[str, Any],
    topology_edge_count: int,
) -> list[dict[str, Any]]:
    """Evaluate recovery preconditions using actual DB state.

    Values: 'satisfied' | 'unsatisfied' | 'unknown' | 'not_applicable'.
    Unknown conditions are NEVER marked satisfied.
    """
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(minutes=30)

    env_status = (
        "satisfied"
        if environment is not None and environment.is_active
        else ("unsatisfied" if environment is not None else "unknown")
    )
    svc_status = (
        "satisfied"
        if service is not None and service.is_active
        else ("unsatisfied" if service is not None else "unknown")
    )
    org_status = (
        "satisfied"
        if incident.organization_id is not None and (service is None or service.organization_id == incident.organization_id)
        else "unsatisfied"
    )
    cap_status = (
        "not_applicable"
        if (runbook is not None and runbook.is_diagnostic_only)
        else ("satisfied" if capability_validation.get("all_required_satisfied") else "unsatisfied")
    )
    ev_status = "satisfied" if len(evidence_rows) > 0 else "unsatisfied"
    topo_status = "satisfied" if topology_edge_count > 0 else "unknown"
    fresh_status = (
        "satisfied"
        if service is not None and service.last_checked_at is not None and service.last_checked_at >= recent_cutoff
        else ("unknown" if service is not None and service.last_checked_at is None else "unsatisfied")
    )

    return [
        {"key": "environment_active", "label": "Target environment is active", "status": env_status, "mandatory": True},
        {"key": "service_active", "label": "Target service exists and is active", "status": svc_status, "mandatory": True},
        {"key": "organization_ownership", "label": "Target belongs to authorized organization", "status": org_status, "mandatory": True},
        {"key": "required_capability", "label": "Required integration capability is validated", "status": cap_status, "mandatory": not (runbook and runbook.is_diagnostic_only)},
        {"key": "technical_evidence", "label": "Relevant technical evidence is recorded", "status": ev_status, "mandatory": True},
        {"key": "dependency_topology", "label": "Dependency topology information is available", "status": topo_status, "mandatory": False},
        {"key": "monitoring_freshness", "label": "Monitoring observations are current (<30m)", "status": fresh_status, "mandatory": False},
    ]


def assess_preliminary_risk(
    *,
    environment: Optional[TargetEnvironment],
    service: Optional[Service],
    runbook: Optional[Runbook],
    preconditions: list[dict[str, Any]],
    direct_dependent_count: int,
    capability_validation: dict[str, Any],
) -> dict[str, Any]:
    """Conservative deterministic Stage 5 risk assessment (advisory; Stage 6 enforces safety gate)."""
    if runbook is None or service is None:
        return {
            "risk_level": RiskLevel.UNKNOWN.value,
            "factors": ["Insufficient runbook or service context for risk classification."],
            "advisory_note": "Preliminary Stage 5 assessment; Stage 6 safety policy required before execution.",
        }

    if runbook.is_diagnostic_only:
        return {
            "risk_level": RiskLevel.LOW.value,
            "factors": ["Diagnostic-only strategy performs no infrastructure modifications."],
            "advisory_note": "Preliminary Stage 5 assessment; safe read-only analysis.",
        }

    factors: list[str] = []
    score = 1  # 1=low, 2=medium, 3=high, 4=critical

    if service.service_type == "database":
        score = max(score, 3)
        factors.append("Database-related recovery requires strict data integrity review.")
    if service.criticality in {Criticality.HIGH.value, Criticality.CRITICAL.value}:
        score = max(score, 3)
        factors.append(f"Service criticality is '{service.criticality}'.")
    if environment is not None and environment.environment_type == EnvironmentType.PRODUCTION.value:
        score = max(score, 3)
        factors.append("Target environment is production.")
    if direct_dependent_count >= 2:
        score = max(score, 3)
        factors.append(f"{direct_dependent_count} downstream dependent service(s) may be temporarily affected.")
    if not runbook.rollback_available:
        score = max(score, 3)
        factors.append("Automated rollback is unavailable for this runbook.")
    if not capability_validation.get("all_required_satisfied"):
        score = max(score, 3)
        factors.append("Required integration capability is missing or unverified.")
    if any(p["mandatory"] and p["status"] in {"unsatisfied", "unknown"} for p in preconditions):
        factors.append("One or more mandatory preconditions are unsatisfied or unknown.")

    level_map = {1: RiskLevel.LOW.value, 2: RiskLevel.MEDIUM.value, 3: RiskLevel.HIGH.value, 4: RiskLevel.CRITICAL.value}
    return {
        "risk_level": level_map.get(score, RiskLevel.MEDIUM.value),
        "factors": factors or ["Standard bounded service recovery risk."],
        "advisory_note": "Preliminary Stage 5 assessment; mandatory Stage 6 safety gate applies.",
    }


def assess_duration_and_rollback(
    *,
    runbook: Optional[Runbook],
    historical_recovery: dict[str, Any],
) -> tuple[Optional[int], str, dict[str, Any], str, dict[str, Any]]:
    """Return (estimated_seconds, duration_source, duration_range, rollback_status, rollback_info)."""
    observed_list: list[int] = historical_recovery.get("observed_durations_seconds") or []
    if observed_list:
        min_s = min(observed_list)
        max_s = max(observed_list)
        avg_s = int(sum(observed_list) / len(observed_list))
        duration_source = "historical_observed"
        duration_range = {
            "min_seconds": min_s,
            "max_seconds": max_s,
            "source": duration_source,
            "label": f"{min_s}–{max_s}s (historical observed)",
        }
        est_seconds: Optional[int] = avg_s
    elif runbook is not None and runbook.estimated_duration_range:
        dr = dict(runbook.estimated_duration_range)
        min_s = int(dr.get("min_seconds") or 30)
        max_s = int(dr.get("max_seconds") or 120)
        duration_source = str(dr.get("source") or "configured_estimate")
        duration_range = dr
        est_seconds = int((min_s + max_s) / 2)
    else:
        duration_source = "unknown"
        duration_range = {"min_seconds": None, "max_seconds": None, "source": "unknown", "label": "Unknown duration"}
        est_seconds = None

    if runbook is None:
        rollback_status = "unknown"
        rollback_info = {
            "status": "unknown",
            "conditions": ["No runbook selected."],
            "objective": "Unknown",
            "limitations": [],
            "data_preservation": "Unknown",
        }
    elif runbook.is_diagnostic_only:
        rollback_status = "not_applicable"
        rollback_info = dict(runbook.rollback_metadata or {"status": "not_applicable"})
    elif runbook.rollback_available:
        rollback_status = "available"
        rollback_info = dict(runbook.rollback_metadata or {"status": "available"})
    else:
        rollback_status = "unavailable"
        rollback_info = dict(runbook.rollback_metadata or {"status": "unavailable"})

    return est_seconds, duration_source, duration_range, rollback_status, rollback_info
