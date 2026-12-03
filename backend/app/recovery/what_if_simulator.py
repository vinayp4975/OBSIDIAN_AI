from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.enums import HealthStatus
from app.models.incident import Incident
from app.models.recovery import Runbook
from app.models.service import Service, ServiceDependency
from app.services.blast_radius import calculate_blast_radius


def _node_visual_state(health_status: str) -> str:
    if health_status == HealthStatus.HEALTHY.value:
        return "green_observed_healthy"
    if health_status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value}:
        return "red_observed_unavailable"
    if health_status == HealthStatus.DEGRADED.value:
        return "amber_observed_degraded"
    return "grey_unknown"


def simulate_what_if(
    db: Session,
    *,
    incident: Incident,
    service: Optional[Service],
    runbook: Optional[Runbook],
    capability_validation: dict[str, Any],
    preconditions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Non-mutating dependency-aware What-If Recovery Simulator.

    Strictly distinguishes current observed state from predicted scenario effects.
    Never marks predicted services as verified healthy.
    """
    if service is None:
        return {
            "non_mutating": True,
            "simulation_type": "rule_based_dependency_analysis",
            "origin_service": None,
            "current_infrastructure": {"nodes": [], "edges": [], "label": "Current observations"},
            "predicted_scenario": {"nodes": [], "edges": [], "label": "Predicted scenario — verification required"},
            "upstream_dependencies": [],
            "direct_dependents": [],
            "indirect_dependents": [],
            "potentially_affected_services": [],
            "temporary_disruption_risk": "Unknown — primary service is not linked to this incident.",
            "expected_recovery_objectives": [runbook.expected_outcome] if runbook and runbook.expected_outcome else [],
            "missing_capabilities": capability_validation.get("missing_capabilities", []),
            "missing_information": ["Incident is not linked to a registered service topology node."],
            "verification_requirements": list(runbook.verification_requirements or []) if runbook else [],
            "rollback_available": bool(runbook.rollback_available) if runbook else False,
        }

    blast = calculate_blast_radius(
        db,
        service.id,
        organization_id=incident.organization_id,
        environment_id=incident.environment_id,
    )

    # Upstream dependencies (services that origin depends on)
    upstream_deps = db.scalars(
        select(ServiceDependency).where(ServiceDependency.service_id == service.id)
    ).all()
    upstream_services: list[dict[str, Any]] = []
    unhealthy_upstream: list[str] = []
    for dep in upstream_deps:
        up_svc = db.get(Service, dep.depends_on_service_id)
        if up_svc is None or up_svc.organization_id != incident.organization_id:
            continue
        upstream_services.append(
            {
                "id": str(up_svc.id),
                "name": up_svc.name,
                "service_type": up_svc.service_type,
                "health_status": up_svc.health_status,
                "dependency_type": dep.dependency_type,
                "must_be_healthy_first": dep.dependency_type == "hard",
            }
        )
        if up_svc.health_status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value, HealthStatus.DEGRADED.value}:
            unhealthy_upstream.append(up_svc.name)

    is_mutating_plan = bool(runbook is not None and not runbook.is_diagnostic_only)
    can_attempt_recovery = bool(is_mutating_plan and capability_validation.get("all_required_satisfied"))

    current_nodes = []
    predicted_nodes = []
    direct_dependents = []
    indirect_dependents = []
    potentially_affected = []

    for node in blast.get("nodes", []):
        visual = _node_visual_state(node["health_status"])
        current_nodes.append({**node, "visual_state": visual, "label_tag": "Current observation"})

        is_origin = node["impact_role"] == "origin"
        if node["hop"] == 1:
            direct_dependents.append(node["name"])
        elif node["hop"] >= 2:
            indirect_dependents.append(node["name"])

        if is_mutating_plan and (is_origin or node["hop"] == 1):
            potentially_affected.append(node["name"])
            predicted_effect = (
                "Potential temporary interruption during action; verification required"
                if can_attempt_recovery
                else "Action blocked by missing capability or diagnostic-only mode"
            )
            predicted_nodes.append(
                {
                    **node,
                    "visual_state": visual,
                    "purple_outline": True,
                    "predicted_effect": predicted_effect,
                    "verification_required": True,
                }
            )
        else:
            predicted_nodes.append(
                {
                    **node,
                    "visual_state": visual,
                    "purple_outline": False,
                    "predicted_effect": "No direct mutation expected",
                    "verification_required": False,
                }
            )

    missing_info: list[str] = []
    if not blast.get("edges") and not upstream_services:
        missing_info.append("No registered service dependencies; topology impact beyond origin service is unknown.")
    for pre in preconditions:
        if pre.get("status") == "unknown":
            missing_info.append(f"Precondition '{pre.get('label')}' is unknown.")

    if not is_mutating_plan:
        disruption = "None — diagnostic-only or escalation strategy performs zero infrastructure mutations."
    elif not can_attempt_recovery:
        disruption = "Blocked — required recovery capability is missing or environment is read-only."
    elif service.service_type == "database":
        disruption = "Temporary connection reset on dependent services; committed data preserved."
    elif direct_dependents:
        disruption = f"Brief HTTP/RPC interruption possible on direct dependents ({', '.join(direct_dependents[:3])}) during restart."
    else:
        disruption = f"Brief service unavailability on {service.name} while restarting."

    return {
        "non_mutating": True,
        "simulation_type": "rule_based_dependency_analysis",
        "origin_service": {
            "id": str(service.id),
            "name": service.name,
            "service_type": service.service_type,
            "health_status": service.health_status,
            "criticality": service.criticality,
        },
        "current_infrastructure": {
            "label": "Current observations",
            "nodes": current_nodes,
            "edges": blast.get("edges", []),
        },
        "predicted_scenario": {
            "label": "Predicted scenario (verification required)",
            "nodes": predicted_nodes,
            "edges": blast.get("edges", []),
        },
        "upstream_dependencies": upstream_services,
        "unhealthy_upstream_dependencies": unhealthy_upstream,
        "direct_dependents": direct_dependents,
        "indirect_dependents": indirect_dependents,
        "potentially_affected_services": potentially_affected,
        "temporary_disruption_risk": disruption,
        "expected_recovery_objectives": [runbook.expected_outcome] if runbook and runbook.expected_outcome else [],
        "missing_capabilities": capability_validation.get("missing_capabilities", []),
        "missing_information": missing_info,
        "verification_requirements": list(runbook.verification_requirements or []) if runbook else [],
        "rollback_available": bool(runbook.rollback_available) if runbook else False,
    }
