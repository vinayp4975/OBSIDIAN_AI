import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urljoin
import httpx
from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, assert_organization_access, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.core.security import generate_token, hash_token
from app.database.session import get_db
from app.models.auth import TargetEnvironment
from app.models.enums import (
    Criticality,
    DependencyType,
    EnvironmentConnectionStatus,
    HealthStatus,
    ServiceType,
)
from app.models.integrations import InfrastructureConnection
from app.models.monitoring import MonitoringConfiguration
from app.models.service import Service, ServiceDependency
from app.monitoring.collectors.base import validate_http_target_url
from app.monitoring.collectors.http_collector import HttpServiceCollector
from app.monitoring.health_evaluator import evaluate_and_record_health
from app.monitoring.metrics_processor import record_observation_metrics
from app.schemas.integrations import (
    AdvancedConnectTestRequest,
    ConnectionActionRequest,
    ConnectionResponse,
    QuickConnectRequest,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import emit_notification
from app.services.org_scope import resolve_read_org_ids, resolve_write_org_and_env
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/connections", tags=["connections"])

_SLUG_RE = re.compile(r"[^a-z0-9-]+")


def _slugify(value: str) -> str:
    s = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return s[:80] or "app"


def _get_or_create_environment(
    db: Session,
    *,
    organization_id: uuid.UUID,
    env_name: str,
    env_type: str,
    base_url: Optional[str],
) -> TargetEnvironment:
    env_key = _slugify(env_name)
    env = db.scalar(
        select(TargetEnvironment).where(
            TargetEnvironment.organization_id == organization_id,
            TargetEnvironment.environment_key == env_key,
        )
    )
    if env is None:
        env = TargetEnvironment(
            organization_id=organization_id,
            environment_key=env_key,
            name=env_name,
            environment_type=env_type,
            base_url=base_url,
            connection_status=EnvironmentConnectionStatus.CONNECTED.value,
            is_active=True,
        )
        db.add(env)
        db.flush()
    else:
        env.connection_status = EnvironmentConnectionStatus.CONNECTED.value
        if base_url:
            env.base_url = base_url
    return env


async def _fetch_client_manifest(
    api_url: str,
    credential: str,
    allowed_hosts: set[str],
) -> dict[str, Any]:
    ok, reason = validate_http_target_url(api_url, allowed_hosts)
    if not ok:
        raise AppError(reason or "Integration API URL is not allowed", status_code=422, code="UNAPPROVED_TARGET")

    manifest_url = urljoin(api_url.rstrip("/") + "/", "manifest")
    ok_m, reason_m = validate_http_target_url(manifest_url, allowed_hosts)
    if not ok_m:
        raise AppError(reason_m or "Manifest URL is not allowed", status_code=422, code="UNAPPROVED_TARGET")

    try:
        async with httpx.AsyncClient(follow_redirects=False, timeout=5.0, trust_env=False) as client:
            resp = await client.get(
                manifest_url,
                headers={"Authorization": f"Bearer {credential}", "Accept": "application/json"},
            )
    except httpx.TimeoutException as exc:
        raise AppError("Integration API connection timed out", status_code=504, code="CONNECTION_TIMEOUT") from exc
    except httpx.RequestError as exc:
        raise AppError(
            f"Unable to reach integration API: {type(exc).__name__}",
            status_code=502,
            code="CONNECTION_FAILED",
        ) from exc

    if resp.status_code in {401, 403}:
        raise AppError("Integration credential rejected by target API", status_code=401, code="INTEGRATION_AUTH_FAILED")
    if resp.status_code >= 400:
        raise AppError(
            f"Integration API returned status {resp.status_code}",
            status_code=502,
            code="CONNECTION_FAILED",
        )

    data = resp.json()
    if not isinstance(data, dict) or "services" not in data:
        raise AppError("Invalid client integration manifest format", status_code=422, code="INVALID_MANIFEST")
    return data


@router.get("")
def list_connections(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(InfrastructureConnection).order_by(desc(InfrastructureConnection.created_at))
    if allowed_org_ids is not None:
        stmt = stmt.where(InfrastructureConnection.organization_id.in_(allowed_org_ids))
    rows = db.scalars(stmt).all()
    return success_response(
        {
            "items": [ConnectionResponse.model_validate(r).model_dump(mode="json") for r in rows],
            "total": len(rows),
        }
    )


@router.post("/quick", status_code=201)
async def quick_connect(
    payload: QuickConnectRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, payload.organization_id, None, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    settings = get_settings()
    allowed_hosts = settings.get_allowed_monitoring_hosts()
    ok, reason = validate_http_target_url(payload.website_url, allowed_hosts)
    if not ok:
        raise AppError(reason or "Website URL is not allowed", status_code=422, code="UNAPPROVED_TARGET")

    env = _get_or_create_environment(
        db,
        organization_id=org_id,
        env_name=payload.environment_name,
        env_type=payload.environment_type,
        base_url=payload.website_url,
    )

    service_key = f"{_slugify(payload.application_name)}-{str(org_id)[:6]}"
    svc = db.scalar(select(Service).where(Service.service_key == service_key))
    if svc is None:
        svc = Service(
            organization_id=org_id,
            environment_id=env.id,
            service_key=service_key,
            name=payload.application_name,
            service_type=ServiceType.APPLICATION.value,
            environment=env.environment_key,
            criticality=Criticality.MEDIUM.value,
            monitoring_status="active",
        )
        db.add(svc)
        db.flush()

    cfg = db.scalar(select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == svc.id))
    if cfg is None:
        cfg = MonitoringConfiguration(
            service_id=svc.id,
            organization_id=org_id,
            environment_id=env.id,
            collector_type="http",
            target_url=payload.website_url,
            health_endpoint="",
            is_enabled=True,
            is_approved=True,
        )
        db.add(cfg)
        db.flush()
    else:
        cfg.target_url = payload.website_url
        cfg.is_enabled = True
        cfg.is_approved = True

    obs = await HttpServiceCollector().collect(svc, cfg, allowed_hosts)
    evaluate_and_record_health(db, svc, cfg, obs)
    record_observation_metrics(db, svc, obs)

    now = datetime.now(timezone.utc)
    conn = InfrastructureConnection(
        organization_id=org_id,
        environment_id=env.id,
        name=payload.application_name,
        connection_mode="quick_connect",
        website_url=payload.website_url,
        status="connected" if not obs.collector_error else "error",
        capabilities={"url_monitoring": True, "logs": False, "metrics": False, "service_discovery": False},
        last_verified_at=now,
        last_observation_at=now if not obs.collector_error else None,
        last_error=obs.error_category if obs.collector_error else None,
    )
    db.add(conn)
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="connection.quick_created",
        entity_type="infrastructure_connection",
        entity_id=str(svc.id),
        organization_id=org_id,
        event_data={"website_url": payload.website_url, "observed_health": obs.health_result.value},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(conn)
    return success_response(
        {
            "connection": ConnectionResponse.model_validate(conn).model_dump(mode="json"),
            "initial_observation": {"health": obs.health_result.value, "latency_ms": obs.response_latency_ms},
        },
        status_code=201,
    )


@router.post("/advanced/test")
async def test_advanced_connection(
    payload: AdvancedConnectTestRequest,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, payload.organization_id, None, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    settings = get_settings()
    allowed_hosts = settings.get_allowed_monitoring_hosts()
    manifest = await _fetch_client_manifest(payload.integration_api_url, payload.connection_credential, allowed_hosts)

    return success_response(
        {
            "verified": True,
            "contract_version": manifest.get("contract_version", "v1"),
            "capabilities": manifest.get("capabilities", {}),
            "discovered_services": manifest.get("services", []),
            "discovered_dependencies": manifest.get("dependencies", []),
        }
    )


@router.post("/advanced/confirm", status_code=201)
async def confirm_advanced_connection(
    payload: AdvancedConnectTestRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, _ = resolve_write_org_and_env(current_user, payload.organization_id, None, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    settings = get_settings()
    allowed_hosts = settings.get_allowed_monitoring_hosts()
    manifest = await _fetch_client_manifest(payload.integration_api_url, payload.connection_credential, allowed_hosts)

    env = _get_or_create_environment(
        db,
        organization_id=org_id,
        env_name=payload.environment_name,
        env_type=payload.environment_type,
        base_url=payload.website_url or payload.integration_api_url,
    )

    raw_inbound_key = f"obs_int_{generate_token()[:32]}"
    now = datetime.now(timezone.utc)
    conn = InfrastructureConnection(
        organization_id=org_id,
        environment_id=env.id,
        name=payload.application_name,
        connection_mode="advanced_connect",
        website_url=payload.website_url,
        integration_api_url=payload.integration_api_url,
        outbound_credential_encrypted=payload.connection_credential,
        recovery_credential_encrypted=payload.recovery_credential,
        simulator_credential_encrypted=payload.simulator_credential,
        inbound_key_hash=hash_token(raw_inbound_key),
        inbound_key_prefix=raw_inbound_key[:14],
        status="connected",
        capabilities=manifest.get("capabilities") or {},
        discovered_inventory={
            "services": manifest.get("services", []),
            "dependencies": manifest.get("dependencies", []),
        },
        last_verified_at=now,
    )
    db.add(conn)
    db.flush()

    # Idempotently sync discovered services and dependencies
    svc_by_ext_key: dict[str, Service] = {}
    synced_count = 0
    for item in manifest.get("services", []):
        ext_key = _slugify(str(item.get("service_key") or item.get("name") or "svc"))
        full_key = f"{ext_key}-{str(org_id)[:6]}"
        svc = db.scalar(select(Service).where(Service.service_key == full_key))
        if svc is None:
            svc = Service(
                organization_id=org_id,
                environment_id=env.id,
                service_key=full_key,
                name=str(item.get("name") or ext_key)[:200],
                service_type=str(item.get("service_type") or ServiceType.API.value),
                environment=env.environment_key,
                criticality=str(item.get("criticality") or Criticality.MEDIUM.value),
                health_status=str(item.get("health_status") or HealthStatus.UNKNOWN.value),
                monitoring_status="active",
                metadata_json={"external_service_key": ext_key, "connection_id": str(conn.id)},
            )
            db.add(svc)
            db.flush()
            synced_count += 1
        else:
            svc.environment_id = env.id
            svc.environment = env.environment_key
            svc.monitoring_status = "active"
            svc.metadata_json = {
                **(svc.metadata_json or {}),
                "external_service_key": ext_key,
                "connection_id": str(conn.id),
            }
        svc_by_ext_key[ext_key] = svc

        health_ep = item.get("health_endpoint")
        if health_ep and (payload.website_url or payload.integration_api_url):
            is_nova = manifest.get("application_name") == "NOVA STORE"
            if is_nova and svc.service_type == "application" and payload.website_url:
                c_type = "http"
                t_url = payload.website_url
                h_ep = "/storefront-health"
            elif is_nova:
                c_type = "client_api"
                t_url = payload.integration_api_url
                h_ep = "/observations"
            elif svc.service_type == "worker":
                c_type = "worker"
                t_url = payload.integration_api_url
                h_ep = str(health_ep)
            else:
                c_type = "http"
                t_url = payload.website_url or payload.integration_api_url
                h_ep = str(health_ep)

            cfg_enabled = bool(item.get("monitoring_enabled", True))
            grace = 0 if payload.environment_type == "demonstration" else 30
            cfg = db.scalar(select(MonitoringConfiguration).where(MonitoringConfiguration.service_id == svc.id))
            if cfg is None:
                db.add(
                    MonitoringConfiguration(
                        service_id=svc.id,
                        organization_id=org_id,
                        environment_id=env.id,
                        collector_type=c_type,
                        target_url=t_url,
                        health_endpoint=h_ep,
                        grace_period_seconds=grace,
                        is_enabled=cfg_enabled,
                        is_approved=True,
                    )
                )
            else:
                cfg.environment_id = env.id
                cfg.collector_type = c_type
                cfg.target_url = t_url
                cfg.health_endpoint = h_ep
                cfg.grace_period_seconds = grace
                cfg.is_enabled = cfg_enabled
                cfg.is_approved = True
                cfg.last_error = None

    for dep in manifest.get("dependencies", []):
        src = svc_by_ext_key.get(_slugify(str(dep.get("service_key", ""))))
        dst = svc_by_ext_key.get(_slugify(str(dep.get("depends_on_service_key", ""))))
        if src and dst and src.id != dst.id:
            existing_dep = db.scalar(
                select(ServiceDependency).where(
                    ServiceDependency.service_id == src.id,
                    ServiceDependency.depends_on_service_id == dst.id,
                )
            )
            if existing_dep is None:
                db.add(
                    ServiceDependency(
                        service_id=src.id,
                        depends_on_service_id=dst.id,
                        dependency_type=str(dep.get("dependency_type") or DependencyType.HARD.value),
                    )
                )

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="connection.advanced_confirmed",
        entity_type="infrastructure_connection",
        entity_id=str(conn.id),
        organization_id=org_id,
        event_data={"services_synced": synced_count},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(conn)
    return success_response(
        {
            "connection": ConnectionResponse.model_validate(conn).model_dump(mode="json"),
            "inbound_ingestion_key": raw_inbound_key,
            "services_synced": synced_count,
        },
        status_code=201,
    )


@router.patch("/{connection_id}")
def update_connection_state(
    connection_id: uuid.UUID,
    payload: ConnectionActionRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    conn = db.get(InfrastructureConnection, connection_id)
    if conn is None:
        raise AppError("Connection not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, conn.organization_id)

    if payload.action == "pause":
        conn.status = "paused"
    elif payload.action == "resume":
        conn.status = "connected"
    elif payload.action == "disconnect":
        conn.status = "disconnected"
        conn.is_active = False
        conn.inbound_key_hash = None
        emit_notification(
            db,
            organization_id=conn.organization_id,
            environment_id=conn.environment_id,
            category="integration_disconnected",
            severity="medium",
            title=f"Integration disconnected: {conn.name}",
            message="Infrastructure connection was disconnected. Historical incidents and evidence are preserved.",
            fingerprint=f"integration_disconnected:{conn.id}",
        )

    # Pause or resume monitoring configurations in that environment
    if conn.environment_id:
        cfgs = db.scalars(
            select(MonitoringConfiguration).where(MonitoringConfiguration.environment_id == conn.environment_id)
        ).all()
        for cfg in cfgs:
            cfg.is_enabled = payload.action == "resume"

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action=f"connection.{payload.action}",
        entity_type="infrastructure_connection",
        entity_id=str(conn.id),
        organization_id=conn.organization_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(conn)
    return success_response(ConnectionResponse.model_validate(conn).model_dump(mode="json"))
