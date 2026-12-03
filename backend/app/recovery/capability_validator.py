import uuid
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.integrations import InfrastructureConnection


def validate_environment_capabilities(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID],
    environment_id: Optional[uuid.UUID],
    required_capabilities: list[str],
) -> dict[str, Any]:
    """Validate required runbook capabilities against Stage 4A InfrastructureConnection records.

    Distinguishes:
    - advertised: declared by customer integration manifest/capabilities
    - validated: connection is active ('connected') and verified
    - permitted_by_policy: Stage 5 is planning-only (execution gated until Stage 6/7)
    - unavailable: missing or Quick Connect read-only
    """
    if organization_id is None:
        return {
            "connection_mode": "unknown",
            "read_only": True,
            "advertised_capabilities": [],
            "validated_capabilities": [],
            "missing_capabilities": list(required_capabilities),
            "all_required_satisfied": len(required_capabilities) == 0,
            "capability_details": [
                {
                    "capability": cap,
                    "advertised": False,
                    "validated": False,
                    "permitted_by_policy": False,
                    "status": "unavailable",
                    "reason": "Organization scope is missing.",
                }
                for cap in required_capabilities
            ],
        }

    stmt = select(InfrastructureConnection).where(InfrastructureConnection.organization_id == organization_id)
    if environment_id is not None:
        stmt = stmt.where(InfrastructureConnection.environment_id == environment_id)
    connections = list(db.scalars(stmt).all())

    active_conns = [c for c in connections if c.status == "connected"]
    if not active_conns:
        active_conns = connections

    has_advanced = any(c.connection_mode == "advanced_connect" for c in active_conns)
    has_quick_only = len(active_conns) > 0 and not has_advanced
    connection_mode = "advanced_connect" if has_advanced else ("quick_connect" if has_quick_only else "unconnected")

    advertised: set[str] = set()
    validated: set[str] = set()

    for conn in active_conns:
        if conn.connection_mode != "advanced_connect":
            # Quick Connect is strictly read-only URL monitoring.
            continue
        caps = conn.capabilities or {}
        inv_caps = (conn.discovered_inventory or {}).get("capabilities") or {}
        merged = {**inv_caps, **caps}
        for cap_key, enabled in merged.items():
            if enabled is True:
                advertised.add(cap_key)
                if conn.status == "connected" and conn.last_verified_at is not None:
                    validated.add(cap_key)
            elif cap_key == "recovery_actions" and isinstance(enabled, list):
                for action_cap in enabled:
                    if isinstance(action_cap, str):
                        advertised.add(action_cap)
                        if conn.status == "connected" and conn.last_verified_at is not None:
                            validated.add(action_cap)

    details: list[dict[str, Any]] = []
    missing: list[str] = []
    for cap in required_capabilities:
        is_adv = cap in advertised
        is_val = cap in validated
        if not is_val:
            missing.append(cap)
        if has_quick_only:
            reason = "Quick Connect environments are read-only; infrastructure-modifying capabilities are unavailable."
            status = "unavailable"
        elif not active_conns:
            reason = "No active infrastructure connection found for this environment."
            status = "unavailable"
        elif is_val:
            reason = "Capability advertised and connection verified; execution remains gated by Stage 6 safety policy."
            status = "validated"
        elif is_adv:
            reason = "Capability advertised but connection is paused, errored, or unverified."
            status = "advertised_unverified"
        else:
            reason = f"Required capability '{cap}' is not advertised by the connected integration."
            status = "unavailable"

        details.append(
            {
                "capability": cap,
                "advertised": is_adv,
                "validated": is_val,
                "permitted_by_policy": False,  # Stage 5 planning only; Stage 6 enforces execution permission
                "status": status,
                "reason": reason,
            }
        )

    return {
        "connection_mode": connection_mode,
        "read_only": not has_advanced,
        "advertised_capabilities": sorted(advertised),
        "validated_capabilities": sorted(validated),
        "missing_capabilities": missing,
        "all_required_satisfied": len(missing) == 0,
        "capability_details": details,
    }
