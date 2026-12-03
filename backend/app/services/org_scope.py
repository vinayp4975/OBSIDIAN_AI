import uuid
from typing import Optional
from sqlalchemy.orm import Session
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    ensure_client_has_active_org,
)
from app.core.exceptions import AppError
from app.models.auth import Organization, TargetEnvironment


def resolve_read_org_ids(
    current_user: AuthenticatedUser,
    requested_org_id: Optional[uuid.UUID],
) -> Optional[tuple[uuid.UUID, ...]]:
    """Returns None for unrestricted Project Admin reads, or a tuple of authorized organization UUIDs."""
    if current_user.is_project_admin():
        if requested_org_id is not None:
            return (requested_org_id,)
        return None

    org_ids = ensure_client_has_active_org(current_user)
    if requested_org_id is not None:
        assert_organization_access(current_user, requested_org_id)
        return (requested_org_id,)
    return org_ids


def resolve_write_org_and_env(
    current_user: AuthenticatedUser,
    requested_org_id: Optional[uuid.UUID],
    requested_env_id: Optional[uuid.UUID],
    db: Session,
) -> tuple[Optional[uuid.UUID], Optional[uuid.UUID]]:
    env_row: Optional[TargetEnvironment] = None
    if requested_env_id is not None:
        env_row = db.get(TargetEnvironment, requested_env_id)
        if env_row is None:
            raise AppError(
                f"Target environment '{requested_env_id}' not found",
                status_code=404,
                code="ENVIRONMENT_NOT_FOUND",
            )

    if current_user.is_project_admin():
        org_id = requested_org_id
        if env_row is not None:
            if org_id is not None and env_row.organization_id != org_id:
                raise AppError(
                    "Target environment does not belong to the specified organization",
                    status_code=400,
                    code="CROSS_ORGANIZATION_REFERENCE",
                )
            org_id = env_row.organization_id
        if org_id is not None and db.get(Organization, org_id) is None:
            raise AppError(f"Organization '{org_id}' not found", status_code=404, code="ORGANIZATION_NOT_FOUND")
        return org_id, requested_env_id

    org_ids = ensure_client_has_active_org(current_user)
    if requested_org_id is not None:
        assert_organization_access(current_user, requested_org_id)
        org_id = requested_org_id
    elif env_row is not None:
        assert_organization_access(current_user, env_row.organization_id)
        org_id = env_row.organization_id
    elif len(org_ids) == 1:
        org_id = org_ids[0]
    else:
        raise AppError(
            "organization_id is required when user belongs to multiple organizations",
            status_code=400,
            code="ORGANIZATION_REQUIRED",
        )

    if env_row is not None and env_row.organization_id != org_id:
        raise AppError(
            "Target environment does not belong to the specified organization",
            status_code=400,
            code="CROSS_ORGANIZATION_REFERENCE",
        )

    return org_id, requested_env_id
