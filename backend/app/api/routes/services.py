import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_csrf,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.enums import HealthStatus, ServiceType
from app.models.service import Service, ServiceDependency
from app.schemas.service import (
    ServiceCreate,
    ServiceDependencyCreate,
    ServiceDependencyResponse,
    ServiceResponse,
    ServiceUpdate,
    TopologyResponse,
)
from app.services.audit_service import record_audit_event
from app.services.org_scope import resolve_read_org_ids, resolve_write_org_and_env
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["services"])

_SERVICE_SORT_COLUMNS = {
    "created_at": Service.created_at,
    "updated_at": Service.updated_at,
    "name": Service.name,
    "criticality": Service.criticality,
    "health_status": Service.health_status,
}


@router.get("/services")
def list_services(
    organization_id: Optional[uuid.UUID] = None,
    service_type: Optional[ServiceType] = None,
    health_status: Optional[HealthStatus] = None,
    is_active: Optional[bool] = None,
    include_seed: bool = True,
    sort_by: Literal["created_at", "updated_at", "name", "criticality", "health_status"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    stmt = select(Service)
    count_stmt = select(func.count(Service.id))

    if allowed_org_ids is not None:
        stmt = stmt.where(Service.organization_id.in_(allowed_org_ids))
        count_stmt = count_stmt.where(Service.organization_id.in_(allowed_org_ids))
    if service_type is not None:
        stmt = stmt.where(Service.service_type == service_type.value)
        count_stmt = count_stmt.where(Service.service_type == service_type.value)
    if health_status is not None:
        stmt = stmt.where(Service.health_status == health_status.value)
        count_stmt = count_stmt.where(Service.health_status == health_status.value)
    if is_active is not None:
        stmt = stmt.where(Service.is_active == is_active)
        count_stmt = count_stmt.where(Service.is_active == is_active)
    if not include_seed:
        stmt = stmt.where(Service.is_seed.is_(False))
        count_stmt = count_stmt.where(Service.is_seed.is_(False))

    order_fn = asc if sort_order == "asc" else desc
    stmt = stmt.order_by(order_fn(_SERVICE_SORT_COLUMNS[sort_by])).offset(offset).limit(limit)

    items = [ServiceResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(count_stmt) or 0)

    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.post("/services")
def create_service(
    payload: ServiceCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, env_id = resolve_write_org_and_env(
        current_user,
        payload.organization_id,
        payload.environment_id,
        db,
    )

    existing = db.scalar(select(Service).where(Service.service_key == payload.service_key))
    if existing is not None:
        raise AppError(
            f"Service with service_key '{payload.service_key}' already exists",
            status_code=409,
            code="DUPLICATE_SERVICE_KEY",
        )

    service = Service(
        organization_id=org_id,
        environment_id=env_id,
        service_key=payload.service_key,
        name=payload.name,
        description=payload.description,
        service_type=payload.service_type.value,
        environment=payload.environment,
        criticality=payload.criticality.value,
        health_status=HealthStatus.UNKNOWN.value,
        metadata_json=payload.metadata,
        is_active=payload.is_active,
        is_seed=False,
    )
    db.add(service)
    db.flush()

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="service.created",
        entity_type="service",
        entity_id=str(service.id),
        organization_id=service.organization_id,
        event_data={"service_key": service.service_key, "service_type": service.service_type},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(service)

    return success_response(ServiceResponse.model_validate(service).model_dump(mode="json"), status_code=201)


@router.get("/services/{service_id}")
def get_service(
    service_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = db.get(Service, service_id)
    if service is None:
        raise AppError(f"Service '{service_id}' not found", status_code=404, code="SERVICE_NOT_FOUND")
    assert_organization_access(current_user, service.organization_id)
    return success_response(ServiceResponse.model_validate(service).model_dump(mode="json"))


@router.patch("/services/{service_id}")
def update_service(
    service_id: uuid.UUID,
    payload: ServiceUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    service = db.get(Service, service_id)
    if service is None:
        raise AppError(f"Service '{service_id}' not found", status_code=404, code="SERVICE_NOT_FOUND")
    assert_organization_access(current_user, service.organization_id)

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise AppError("No updatable fields were provided", status_code=400, code="EMPTY_UPDATE")

    for field, value in updates.items():
        if field == "metadata":
            service.metadata_json = value
        elif hasattr(value, "value"):
            setattr(service, field, value.value)
        else:
            setattr(service, field, value)

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="service.updated",
        entity_type="service",
        entity_id=str(service.id),
        organization_id=service.organization_id,
        event_data={"updated_fields": sorted(updates.keys())},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(service)

    return success_response(ServiceResponse.model_validate(service).model_dump(mode="json"))


@router.get("/services/{service_id}/dependencies")
def list_service_dependencies(
    service_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = db.get(Service, service_id)
    if service is None:
        raise AppError(f"Service '{service_id}' not found", status_code=404, code="SERVICE_NOT_FOUND")
    assert_organization_access(current_user, service.organization_id)

    upstream = [
        ServiceDependencyResponse.model_validate(dep).model_dump(mode="json")
        for dep in db.scalars(select(ServiceDependency).where(ServiceDependency.service_id == service_id)).all()
    ]
    downstream = [
        ServiceDependencyResponse.model_validate(dep).model_dump(mode="json")
        for dep in db.scalars(
            select(ServiceDependency).where(ServiceDependency.depends_on_service_id == service_id)
        ).all()
    ]
    return success_response({"service_id": str(service_id), "depends_on": upstream, "dependents": downstream})


@router.post("/services/{service_id}/dependencies")
def create_service_dependency(
    service_id: uuid.UUID,
    payload: ServiceDependencyCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if service_id == payload.depends_on_service_id:
        raise AppError("A service cannot depend on itself", status_code=400, code="SELF_DEPENDENCY_NOT_ALLOWED")

    service = db.get(Service, service_id)
    if service is None:
        raise AppError(f"Service '{service_id}' not found", status_code=404, code="SERVICE_NOT_FOUND")
    assert_organization_access(current_user, service.organization_id)

    target = db.get(Service, payload.depends_on_service_id)
    if target is None:
        raise AppError(
            f"Target dependency service '{payload.depends_on_service_id}' not found",
            status_code=404,
            code="TARGET_SERVICE_NOT_FOUND",
        )
    assert_organization_access(current_user, target.organization_id)

    if service.organization_id != target.organization_id:
        raise AppError(
            "Cross-organization service dependencies are not allowed",
            status_code=400,
            code="CROSS_ORGANIZATION_REFERENCE",
        )

    existing = db.scalar(
        select(ServiceDependency).where(
            ServiceDependency.service_id == service_id,
            ServiceDependency.depends_on_service_id == payload.depends_on_service_id,
        )
    )
    if existing is not None:
        raise AppError("Dependency relationship already exists", status_code=409, code="DUPLICATE_DEPENDENCY")

    dependency = ServiceDependency(
        service_id=service_id,
        depends_on_service_id=payload.depends_on_service_id,
        dependency_type=payload.dependency_type.value,
        criticality=payload.criticality.value,
    )
    db.add(dependency)
    db.flush()

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="service_dependency.created",
        entity_type="service_dependency",
        entity_id=str(dependency.id),
        organization_id=service.organization_id,
        event_data={
            "service_id": str(service_id),
            "depends_on_service_id": str(payload.depends_on_service_id),
            "dependency_type": dependency.dependency_type,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(dependency)

    return success_response(
        ServiceDependencyResponse.model_validate(dependency).model_dump(mode="json"),
        status_code=201,
    )


@router.get("/topology")
def get_topology(
    organization_id: Optional[uuid.UUID] = None,
    include_seed: bool = True,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_org_ids = resolve_read_org_ids(current_user, organization_id)

    services_stmt = select(Service).order_by(Service.created_at.asc())
    if allowed_org_ids is not None:
        services_stmt = services_stmt.where(Service.organization_id.in_(allowed_org_ids))
    if not include_seed:
        services_stmt = services_stmt.where(Service.is_seed.is_(False))
    services = db.scalars(services_stmt).all()
    service_ids = {svc.id for svc in services}

    deps_stmt = select(ServiceDependency).order_by(ServiceDependency.created_at.asc())
    dependencies = [
        dep
        for dep in db.scalars(deps_stmt).all()
        if dep.service_id in service_ids and dep.depends_on_service_id in service_ids
    ]

    payload = TopologyResponse(
        services=[ServiceResponse.model_validate(svc) for svc in services],
        dependencies=[ServiceDependencyResponse.model_validate(dep) for dep in dependencies],
    )
    return success_response(payload.model_dump(mode="json"))
