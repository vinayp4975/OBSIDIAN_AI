import uuid
from typing import Any, Literal, Optional
import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.auth import TargetEnvironment
from app.models.enums import IncidentStatus
from app.models.execution import VerificationResult
from app.models.incident import Incident
from app.models.integrations import InfrastructureConnection
from app.monitoring.collectors.base import validate_http_target_url
from app.services.audit_service import record_audit_event
from app.services.org_scope import resolve_read_org_ids
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/simulator", tags=["simulator"])


class SimulatorActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: uuid.UUID
    scenario_id: Literal[
        "storefront_unavailable",
        "api_unavailable",
        "db_unavailable",
        "worker_unavailable",
        "synthetic_resource_pressure",
        "performance_degradation",
        "cascading_dependency_degradation",
        "false_recovery",
        "partial_recovery",
        "recurring_incident",
    ]
    duration_seconds: int = Field(default=300, ge=30, le=900)


class SimulatorResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: uuid.UUID


def _require_verified_sandbox_connection(
    db: Session,
    connection_id: uuid.UUID,
    current_user: AuthenticatedUser,
) -> tuple[InfrastructureConnection, TargetEnvironment]:
    conn = db.get(InfrastructureConnection, connection_id)
    if conn is None or not conn.is_active or conn.status == "disconnected":
        raise AppError("Sandbox connection not found or disconnected", status_code=404, code="CONNECTION_NOT_FOUND")
    assert_organization_access(current_user, conn.organization_id)

    env = db.get(TargetEnvironment, conn.environment_id) if conn.environment_id else None
    if env is None or env.environment_type != "demonstration":
        raise AppError(
            "Failure simulation is strictly prohibited outside verified demonstration sandbox environments.",
            status_code=403,
            code="PRODUCTION_SIMULATION_FORBIDDEN",
        )
    if not (conn.capabilities or {}).get("simulator"):
        raise AppError(
            "Connected environment does not expose verified sandbox simulator capabilities.",
            status_code=403,
            code="SIMULATOR_UNSUPPORTED",
        )
    if not conn.integration_api_url or not conn.simulator_credential_encrypted:
        raise AppError(
            "Sandbox simulator credential or integration API URL is not configured.",
            status_code=422,
            code="SIMULATOR_UNCONFIGURED",
        )

    allowed_hosts = get_settings().get_allowed_monitoring_hosts()
    ok, reason = validate_http_target_url(conn.integration_api_url, allowed_hosts)
    if not ok:
        raise AppError(reason or "Sandbox integration URL blocked by policy", status_code=422, code="UNAPPROVED_TARGET")
    return conn, env


@router.get("/status")
async def get_simulator_status(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = (
        select(InfrastructureConnection, TargetEnvironment)
        .join(TargetEnvironment, InfrastructureConnection.environment_id == TargetEnvironment.id)
        .where(
            InfrastructureConnection.is_active.is_(True),
            InfrastructureConnection.status != "disconnected",
            TargetEnvironment.environment_type == "demonstration",
        )
        .order_by(desc(InfrastructureConnection.created_at))
    )
    if allowed_org_ids is not None:
        stmt = stmt.where(InfrastructureConnection.organization_id.in_(allowed_org_ids))

    rows = db.execute(stmt).all()
    sandbox_row = next(
        ((c, e) for c, e in rows if (c.capabilities or {}).get("simulator") and c.integration_api_url),
        None,
    )
    if sandbox_row is None:
        return success_response({"connected": False, "sandbox": None, "scenarios": [], "observed_incidents": []})

    conn, env = sandbox_row
    base_url = (conn.integration_api_url or "").rstrip("/")
    headers = {"Authorization": f"Bearer {conn.simulator_credential_encrypted or ''}", "Accept": "application/json"}

    scenarios: list[dict[str, Any]] = []
    remote_status: dict[str, Any] = {}
    reachable = True
    try:
        async with httpx.AsyncClient(timeout=4.0, trust_env=False) as client:
            sc_resp = await client.get(f"{base_url}/simulator/scenarios", headers=headers)
            st_resp = await client.get(f"{base_url}/simulator/status", headers=headers)
            if sc_resp.status_code == 200:
                scenarios = sc_resp.json().get("scenarios", [])
            if st_resp.status_code == 200:
                remote_status = st_resp.json()
            if sc_resp.status_code >= 400 and st_resp.status_code >= 400:
                reachable = False
    except Exception:
        reachable = False

    # Query OBSIDIAN's own independently detected incidents & verifications for this sandbox environment
    recent_incidents = list(
        db.scalars(
            select(Incident)
            .where(
                Incident.organization_id == conn.organization_id,
                Incident.environment_id == env.id,
            )
            .order_by(desc(Incident.detected_at))
            .limit(5)
        ).all()
    )
    observed_incidents = []
    for inc in recent_incidents:
        ver = db.scalar(
            select(VerificationResult)
            .where(VerificationResult.incident_id == inc.id)
            .order_by(desc(VerificationResult.started_at))
            .limit(1)
        )
        observed_incidents.append(
            {
                "id": str(inc.id),
                "incident_number": inc.incident_number,
                "title": inc.title,
                "status": inc.status,
                "severity": inc.severity,
                "detected_at": inc.detected_at.isoformat(),
                "verification_status": ver.verification_status if ver else None,
                "verification_score": ver.verification_score if ver else None,
                "is_active": inc.status != IncidentStatus.RESOLVED.value,
            }
        )

    return success_response(
        {
            "connected": True,
            "reachable": reachable,
            "sandbox": {
                "connection_id": str(conn.id),
                "connection_name": conn.name,
                "environment_id": str(env.id),
                "environment_name": env.name,
                "environment_type": env.environment_type,
                "website_url": conn.website_url,
                "integration_api_url": conn.integration_api_url,
            },
            "active_scenario": remote_status.get("active_scenario"),
            "scenario_started_at": remote_status.get("scenario_started_at"),
            "scenario_expires_at": remote_status.get("scenario_expires_at"),
            "services": remote_status.get("services", {}),
            "scenarios": scenarios,
            "observed_incidents": observed_incidents,
        }
    )


@router.post("/activate")
async def activate_sandbox_scenario(
    payload: SimulatorActivateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    conn, env = _require_verified_sandbox_connection(db, payload.connection_id, current_user)
    base_url = (conn.integration_api_url or "").rstrip("/")
    headers = {"Authorization": f"Bearer {conn.simulator_credential_encrypted}", "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.post(
                f"{base_url}/simulator/activate",
                json={"scenario_id": payload.scenario_id, "duration_seconds": payload.duration_seconds},
                headers=headers,
            )
    except httpx.RequestError as exc:
        raise AppError(f"Sandbox simulator unreachable: {type(exc).__name__}", status_code=502, code="SANDBOX_UNREACHABLE") from exc

    if resp.status_code >= 400:
        raise AppError(f"Sandbox rejected scenario activation (HTTP {resp.status_code})", status_code=502, code="SIMULATOR_ERROR")

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="simulator.scenario_activated",
        entity_type="infrastructure_connection",
        entity_id=str(conn.id),
        organization_id=conn.organization_id,
        event_data={"scenario_id": payload.scenario_id, "environment_id": str(env.id)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response(resp.json())


@router.post("/reset")
async def reset_sandbox_simulator(
    payload: SimulatorResetRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    conn, env = _require_verified_sandbox_connection(db, payload.connection_id, current_user)
    base_url = (conn.integration_api_url or "").rstrip("/")
    headers = {"Authorization": f"Bearer {conn.simulator_credential_encrypted}", "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.post(f"{base_url}/simulator/reset", headers=headers)
    except httpx.RequestError as exc:
        raise AppError(f"Sandbox simulator unreachable: {type(exc).__name__}", status_code=502, code="SANDBOX_UNREACHABLE") from exc

    if resp.status_code >= 400:
        raise AppError(f"Sandbox reset failed (HTTP {resp.status_code})", status_code=502, code="SIMULATOR_ERROR")

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="simulator.reset",
        entity_type="infrastructure_connection",
        entity_id=str(conn.id),
        organization_id=conn.organization_id,
        event_data={"environment_id": str(env.id)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response(resp.json())
