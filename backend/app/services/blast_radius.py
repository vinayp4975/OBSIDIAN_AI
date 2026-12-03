import uuid
from collections import deque
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.enums import HealthStatus
from app.models.service import Service, ServiceDependency


def calculate_blast_radius(
    db: Session,
    origin_service_id: uuid.UUID,
    *,
    organization_id: Optional[uuid.UUID],
    environment_id: Optional[uuid.UUID],
    max_depth: int = 4,
    max_nodes: int = 40,
) -> dict[str, Any]:
    """Deterministically calculate downstream blast radius from ServiceDependency.

    Edge semantics: ServiceDependency(service_id=A, depends_on_service_id=B) means A depends on B.
    When B (origin) fails, A is a downstream dependent.
    """
    origin = db.get(Service, origin_service_id)
    if origin is None or origin.organization_id != organization_id:
        return {
            "origin_service_id": str(origin_service_id),
            "nodes": [],
            "edges": [],
            "paths": [],
            "summary": {
                "direct_dependents": 0,
                "indirect_dependents": 0,
                "observed_affected": 0,
                "potentially_affected": 0,
                "unknown_impact": 0,
            },
        }

    nodes: dict[uuid.UUID, dict[str, Any]] = {
        origin.id: {
            "id": str(origin.id),
            "service_key": origin.service_key,
            "name": origin.name,
            "service_type": origin.service_type,
            "criticality": origin.criticality,
            "health_status": origin.health_status,
            "impact_role": "origin",
            "hop": 0,
        }
    }
    edges: list[dict[str, str]] = []
    paths: list[list[str]] = []

    queue: deque[tuple[uuid.UUID, int, list[str]]] = deque([(origin.id, 0, [origin.name])])

    while queue and len(nodes) < max_nodes:
        current_id, depth, current_path = queue.popleft()
        if depth >= max_depth:
            continue

        dep_rows = db.scalars(
            select(ServiceDependency).where(ServiceDependency.depends_on_service_id == current_id)
        ).all()

        for dep in dep_rows:
            target_svc = db.get(Service, dep.service_id)
            if target_svc is None or not target_svc.is_active:
                continue
            if target_svc.organization_id != organization_id:
                continue
            if environment_id is not None and target_svc.environment_id != environment_id:
                continue

            edges.append(
                {
                    "id": str(dep.id),
                    "source": str(current_id),
                    "target": str(target_svc.id),
                    "dependency_type": dep.dependency_type,
                    "criticality": dep.criticality,
                }
            )

            if target_svc.id not in nodes:
                hop = depth + 1
                is_observed_affected = target_svc.health_status in {
                    HealthStatus.DEGRADED.value,
                    HealthStatus.UNHEALTHY.value,
                    HealthStatus.UNREACHABLE.value,
                }
                role = "direct_dependent" if hop == 1 else "indirect_dependent"
                nodes[target_svc.id] = {
                    "id": str(target_svc.id),
                    "service_key": target_svc.service_key,
                    "name": target_svc.name,
                    "service_type": target_svc.service_type,
                    "criticality": target_svc.criticality,
                    "health_status": target_svc.health_status,
                    "impact_role": role,
                    "observed_affected": is_observed_affected,
                    "hop": hop,
                }
                new_path = current_path + [target_svc.name]
                paths.append(new_path)
                queue.append((target_svc.id, hop, new_path))

    node_list = list(nodes.values())
    dependents = [n for n in node_list if n["impact_role"] != "origin"]
    direct_count = sum(1 for n in dependents if n["hop"] == 1)
    indirect_count = sum(1 for n in dependents if n["hop"] >= 2)
    observed_affected = sum(1 for n in dependents if n.get("observed_affected"))
    unknown_impact = sum(1 for n in dependents if n["health_status"] == HealthStatus.UNKNOWN.value)
    potentially_affected = sum(
        1 for n in dependents if not n.get("observed_affected") and n["health_status"] != HealthStatus.UNKNOWN.value
    )

    return {
        "origin_service_id": str(origin.id),
        "origin_service_name": origin.name,
        "nodes": node_list,
        "edges": edges,
        "paths": [" -> ".join(p) for p in paths],
        "summary": {
            "direct_dependents": direct_count,
            "indirect_dependents": indirect_count,
            "observed_affected": observed_affected,
            "potentially_affected": potentially_affected,
            "unknown_impact": unknown_impact,
        },
    }
