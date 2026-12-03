import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_project_admin,
    require_project_admin_csrf,
)
from app.core.exceptions import AppError
from app.core.security import hash_password, normalize_email
from app.database.session import get_db
from app.models.auth import Organization, OrganizationMembership, TargetEnvironment, User
from app.models.enums import EnvironmentConnectionStatus, UserRole
from app.schemas.auth import (
    ClientAdminCreate,
    MembershipResponse,
    MembershipUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    TargetEnvironmentCreate,
    TargetEnvironmentResponse,
    TargetEnvironmentUpdate,
)
from app.services.audit_service import record_audit_event
from app.utils.responses import success_response

router = APIRouter(prefix="/v1", tags=["organizations"])


@router.get("/organizations")
def list_organizations(
    q: Optional[str] = Query(default=None, max_length=120),
    is_active: Optional[bool] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: AuthenticatedUser = Depends(require_project_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Organization)
    count_stmt = select(func.count(Organization.id))

    if q:
        pattern = f"%{q.strip()}%"
        cond = or_(Organization.name.ilike(pattern), Organization.org_key.ilike(pattern))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if is_active is not None:
        stmt = stmt.where(Organization.is_active == is_active)
        count_stmt = count_stmt.where(Organization.is_active == is_active)

    stmt = stmt.order_by(Organization.created_at.desc()).offset(offset).limit(limit)
    items = [OrganizationResponse.model_validate(row).model_dump(mode="json") for row in db.scalars(stmt).all()]
    total = int(db.scalar(count_stmt) or 0)
    return success_response({"items": items, "total": total, "limit": limit, "offset": offset})


@router.post("/organizations")
def create_organization(
    payload: OrganizationCreate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(Organization).where(Organization.org_key == payload.org_key))
    if existing is not None:
        raise AppError(
            f"Organization with org_key '{payload.org_key}' already exists",
            status_code=409,
            code="DUPLICATE_ORG_KEY",
        )

    org = Organization(
        org_key=payload.org_key,
        name=payload.name,
        description=payload.description,
        contact_email=normalize_email(payload.contact_email) if payload.contact_email else None,
        is_active=payload.is_active,
    )
    db.add(org)
    db.flush()

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="organization.created",
        entity_type="organization",
        entity_id=str(org.id),
        organization_id=org.id,
        event_data={"org_key": org.org_key, "name": org.name},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(org)
    return success_response(OrganizationResponse.model_validate(org).model_dump(mode="json"), status_code=201)


@router.get("/organizations/me")
def list_my_organizations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.is_project_admin():
        rows = db.scalars(select(Organization).order_by(Organization.created_at.desc())).all()
    else:
        if not current_user.organization_ids:
            return success_response({"items": []})
        rows = db.scalars(
            select(Organization).where(
                Organization.id.in_(current_user.organization_ids),
                Organization.is_active.is_(True),
            )
        ).all()
    return success_response({"items": [OrganizationResponse.model_validate(r).model_dump(mode="json") for r in rows]})


@router.get("/organizations/{organization_id}")
def get_organization(
    organization_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_organization_access(current_user, organization_id)
    org = db.get(Organization, organization_id)
    if org is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")
    return success_response(OrganizationResponse.model_validate(org).model_dump(mode="json"))


@router.patch("/organizations/{organization_id}")
def update_organization(
    organization_id: uuid.UUID,
    payload: OrganizationUpdate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, organization_id)
    if org is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise AppError("No updatable fields were provided", status_code=400, code="EMPTY_UPDATE")

    for field, value in updates.items():
        if field == "contact_email" and value is not None:
            setattr(org, field, normalize_email(value))
        else:
            setattr(org, field, value)

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="organization.updated",
        entity_type="organization",
        entity_id=str(org.id),
        organization_id=org.id,
        event_data={"updated_fields": sorted(updates.keys())},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(org)
    return success_response(OrganizationResponse.model_validate(org).model_dump(mode="json"))


@router.get("/organizations/{organization_id}/members")
def list_organization_members(
    organization_id: uuid.UUID,
    _admin: AuthenticatedUser = Depends(require_project_admin),
    db: Session = Depends(get_db),
):
    if db.get(Organization, organization_id) is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")

    rows = db.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.created_at.desc())
    ).all()

    items = [
        MembershipResponse(
            id=mem.id,
            user_id=user.id,
            organization_id=mem.organization_id,
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            user_is_active=user.is_active,
            membership_is_active=mem.is_active,
            created_at=mem.created_at,
        ).model_dump(mode="json")
        for mem, user in rows
    ]
    return success_response({"items": items})


@router.post("/organizations/{organization_id}/members")
def create_client_admin_member(
    organization_id: uuid.UUID,
    payload: ClientAdminCreate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, organization_id)
    if org is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")

    email = normalize_email(payload.email)
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise AppError(f"User with email '{email}' already exists", status_code=409, code="DUPLICATE_EMAIL")

    user = User(
        email=email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role=UserRole.CLIENT_ADMIN.value,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()

    membership = OrganizationMembership(
        user_id=user.id,
        organization_id=organization_id,
        is_active=payload.is_active,
    )
    db.add(membership)
    db.flush()

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="client_admin.created",
        entity_type="organization_membership",
        entity_id=str(membership.id),
        organization_id=organization_id,
        event_data={"user_id": str(user.id), "role": user.role},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(membership)
    db.refresh(user)

    resp = MembershipResponse(
        id=membership.id,
        user_id=user.id,
        organization_id=membership.organization_id,
        email=user.email,
        display_name=user.display_name,
        role=UserRole(user.role),
        user_is_active=user.is_active,
        membership_is_active=membership.is_active,
        created_at=membership.created_at,
    )
    return success_response(resp.model_dump(mode="json"), status_code=201)


@router.patch("/organizations/{organization_id}/members/{membership_id}")
def update_organization_membership(
    organization_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: MembershipUpdate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    membership = db.get(OrganizationMembership, membership_id)
    if membership is None or membership.organization_id != organization_id:
        raise AppError("Organization membership not found", status_code=404, code="MEMBERSHIP_NOT_FOUND")

    membership.is_active = payload.is_active
    user = db.get(User, membership.user_id)
    if user is not None:
        user.is_active = payload.is_active

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="organization_membership.updated",
        entity_type="organization_membership",
        entity_id=str(membership.id),
        organization_id=organization_id,
        event_data={"is_active": payload.is_active},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"id": str(membership.id), "is_active": membership.is_active})


@router.get("/organizations/{organization_id}/environments")
def list_organization_environments(
    organization_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_organization_access(current_user, organization_id)
    if db.get(Organization, organization_id) is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")

    rows = db.scalars(
        select(TargetEnvironment)
        .where(TargetEnvironment.organization_id == organization_id)
        .order_by(TargetEnvironment.created_at.asc())
    ).all()
    items = [TargetEnvironmentResponse.model_validate(row).model_dump(mode="json") for row in rows]
    return success_response({"items": items})


@router.post("/organizations/{organization_id}/environments")
def create_target_environment(
    organization_id: uuid.UUID,
    payload: TargetEnvironmentCreate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    if db.get(Organization, organization_id) is None:
        raise AppError(f"Organization '{organization_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")

    existing = db.scalar(
        select(TargetEnvironment).where(
            TargetEnvironment.organization_id == organization_id,
            TargetEnvironment.environment_key == payload.environment_key,
        )
    )
    if existing is not None:
        raise AppError(
            f"Environment with key '{payload.environment_key}' already exists for this organization",
            status_code=409,
            code="DUPLICATE_ENVIRONMENT_KEY",
        )

    env_row = TargetEnvironment(
        organization_id=organization_id,
        environment_key=payload.environment_key,
        name=payload.name,
        description=payload.description,
        environment_type=payload.environment_type.value,
        base_url=payload.base_url,
        connection_status=EnvironmentConnectionStatus.NOT_CONNECTED.value,
        is_active=payload.is_active,
    )
    db.add(env_row)
    db.flush()

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="target_environment.created",
        entity_type="target_environment",
        entity_id=str(env_row.id),
        organization_id=organization_id,
        event_data={"environment_key": env_row.environment_key, "environment_type": env_row.environment_type},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(env_row)
    return success_response(TargetEnvironmentResponse.model_validate(env_row).model_dump(mode="json"), status_code=201)


@router.patch("/environments/{environment_id}")
def update_target_environment(
    environment_id: uuid.UUID,
    payload: TargetEnvironmentUpdate,
    request: Request,
    admin: AuthenticatedUser = Depends(require_project_admin_csrf),
    db: Session = Depends(get_db),
):
    env_row = db.get(TargetEnvironment, environment_id)
    if env_row is None:
        raise AppError(f"Target environment '{environment_id}' not found", status_code=404, code="ENVIRONMENT_NOT_FOUND")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise AppError("No updatable fields were provided", status_code=400, code="EMPTY_UPDATE")

    for field, value in updates.items():
        if hasattr(value, "value"):
            setattr(env_row, field, value.value)
        else:
            setattr(env_row, field, value)

    record_audit_event(
        db,
        actor_type=admin.actor_type,
        actor_id=admin.actor_id,
        action="target_environment.updated",
        entity_type="target_environment",
        entity_id=str(env_row.id),
        organization_id=env_row.organization_id,
        event_data={"updated_fields": sorted(updates.keys())},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(env_row)
    return success_response(TargetEnvironmentResponse.model_validate(env_row).model_dump(mode="json"))
