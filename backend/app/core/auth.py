import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse
from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.exceptions import AppError
from app.core.security import constant_time_equals, hash_password, hash_token
from app.database.session import get_db
from app.models.auth import AuthSession, Organization, OrganizationMembership, User
from app.models.enums import UserRole

DEV_BYPASS_SESSION_ID = uuid.UUID(int=0)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
    session_id: uuid.UUID
    csrf_token_hash: str
    organization_ids: tuple[uuid.UUID, ...]
    is_dev_bypass: bool = False

    @property
    def actor_type(self) -> str:
        return "operator" if self.role == UserRole.PROJECT_ADMIN else "client_admin"

    @property
    def actor_id(self) -> str:
        return str(self.id)

    def is_project_admin(self) -> bool:
        return self.role == UserRole.PROJECT_ADMIN

    def is_client_admin(self) -> bool:
        return self.role == UserRole.CLIENT_ADMIN


def is_loopback_request(request: Request) -> bool:
    client_host = (request.client.host if request.client else "").lower()
    allowed_clients = {"127.0.0.1", "::1", "localhost"}
    if client_host == "testclient" and (request.url.hostname or "").lower() == "testserver":
        client_ok = True
    else:
        client_ok = client_host in allowed_clients

    if not client_ok:
        return False

    host_header = (request.headers.get("host") or "").split(":")[0].strip("[]").lower()
    if host_header and host_header not in {"localhost", "127.0.0.1", "::1", "testserver"}:
        return False

    origin_header = request.headers.get("origin")
    if origin_header:
        origin_host = (urlparse(origin_header).hostname or "").lower()
        if origin_host not in {"localhost", "127.0.0.1", "::1"}:
            return False

    return True


def _load_client_org_ids(db: Session, user_id: uuid.UUID) -> tuple[uuid.UUID, ...]:
    rows = db.scalars(
        select(OrganizationMembership.organization_id)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
    ).all()
    return tuple(rows)


def ensure_dev_user(db: Session, workspace: str = "admin") -> User:
    settings = get_settings()
    target_role = UserRole.CLIENT_ADMIN if workspace == "client" else UserRole.PROJECT_ADMIN
    email = (settings.dev_client_email if target_role == UserRole.CLIENT_ADMIN else settings.dev_admin_email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            display_name="Dev Client Admin" if target_role == UserRole.CLIENT_ADMIN else "Dev Project Admin",
            password_hash=hash_password(str(uuid.uuid4())),
            role=target_role.value,
            is_active=True,
        )
        db.add(user)
        db.flush()
    if target_role == UserRole.CLIENT_ADMIN:
        org = db.scalar(select(Organization).where(Organization.org_key == settings.dev_org_key))
        if org is None:
            org = Organization(
                org_key=settings.dev_org_key,
                name="[DEV] Sandbox Corp",
                description="Dedicated local development test organization.",
                contact_email=email,
                is_active=True,
            )
            db.add(org)
            db.flush()
        membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.organization_id == org.id,
            )
        )
        if membership is None:
            db.add(OrganizationMembership(user_id=user.id, organization_id=org.id, is_active=True))
    db.commit()
    db.refresh(user)
    return user


def _build_dev_bypass_user(request: Request, db: Session) -> AuthenticatedUser:
    workspace = (request.headers.get("X-Dev-Workspace") or "admin").strip().lower()
    if workspace not in {"admin", "client"}:
        workspace = "admin"
    user = ensure_dev_user(db, workspace)
    role = UserRole(user.role)
    org_ids = _load_client_org_ids(db, user.id) if role == UserRole.CLIENT_ADMIN else ()
    return AuthenticatedUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=role,
        session_id=DEV_BYPASS_SESSION_ID,
        csrf_token_hash="",
        organization_ids=org_ids,
        is_dev_bypass=True,
    )


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedUser:
    settings = get_settings()
    dev_bypass_allowed = settings.is_dev_access_active() and is_loopback_request(request)
    raw_session_token = request.cookies.get(settings.session_cookie_name)
    if not raw_session_token:
        if dev_bypass_allowed:
            return _build_dev_bypass_user(request, db)
        raise AppError("Authentication required", status_code=401, code="UNAUTHORIZED")

    token_hash = hash_token(raw_session_token)
    session_row = db.scalar(select(AuthSession).where(AuthSession.session_token_hash == token_hash))
    now = datetime.now(timezone.utc)

    if session_row is None or session_row.revoked_at is not None or session_row.expires_at <= now:
        if dev_bypass_allowed:
            return _build_dev_bypass_user(request, db)
        raise AppError("Session is invalid or has expired", status_code=401, code="SESSION_EXPIRED")

    user = db.get(User, session_row.user_id)
    if user is None or not user.is_active:
        raise AppError("Account is disabled or unavailable", status_code=401, code="ACCOUNT_DISABLED")

    role = UserRole(user.role)
    org_ids = _load_client_org_ids(db, user.id) if role == UserRole.CLIENT_ADMIN else ()

    session_row.last_seen_at = now
    db.commit()

    return AuthenticatedUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=role,
        session_id=session_row.id,
        csrf_token_hash=session_row.csrf_token_hash,
        organization_ids=org_ids,
    )


def require_csrf(
    request: Request,
    x_csrf_token: Optional[str] = Header(default=None, alias="X-CSRF-Token"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    settings = get_settings()
    origin = request.headers.get("Origin")
    if origin:
        expected_host = urlparse(settings.frontend_origin).netloc
        actual_host = urlparse(origin).netloc
        if expected_host and actual_host and actual_host != expected_host:
            raise AppError("Cross-origin request rejected", status_code=403, code="INVALID_ORIGIN")

    if settings.is_dev_access_active() and is_loopback_request(request):
        return current_user

    if not x_csrf_token or not constant_time_equals(hash_token(x_csrf_token), current_user.csrf_token_hash):
        raise AppError("Invalid or missing CSRF token", status_code=403, code="CSRF_INVALID")

    return current_user


def require_project_admin(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    if not current_user.is_project_admin():
        raise AppError("Project Admin privileges required", status_code=403, code="FORBIDDEN")
    return current_user


def require_project_admin_csrf(
    current_user: AuthenticatedUser = Depends(require_csrf),
) -> AuthenticatedUser:
    if not current_user.is_project_admin():
        raise AppError("Project Admin privileges required", status_code=403, code="FORBIDDEN")
    return current_user


def ensure_client_has_active_org(current_user: AuthenticatedUser) -> tuple[uuid.UUID, ...]:
    if current_user.is_client_admin() and not current_user.organization_ids:
        raise AppError(
            "No active organization membership assigned to this account",
            status_code=403,
            code="NO_ACTIVE_ORGANIZATION",
        )
    return current_user.organization_ids


def assert_organization_access(
    current_user: AuthenticatedUser,
    organization_id: Optional[uuid.UUID],
) -> None:
    if current_user.is_project_admin():
        return
    ensure_client_has_active_org(current_user)
    if organization_id is None or organization_id not in current_user.organization_ids:
        raise AppError("Access to this organization resource is forbidden", status_code=403, code="FORBIDDEN")
