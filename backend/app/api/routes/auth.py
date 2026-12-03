from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, get_current_user, require_csrf
from app.core.exceptions import AppError
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    login_rate_limiter,
    normalize_email,
    verify_password,
)
from app.database.session import get_db
from app.models.auth import AuthSession, Organization, OrganizationMembership, User
from app.models.enums import AuditOutcome, UserRole
from app.schemas.auth import (
    AuthMeResponse,
    ChangePasswordRequest,
    DevSessionRequest,
    LoginRequest,
    OrganizationBrief,
    UserResponse,
)
from app.services.audit_service import record_audit_event
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _load_user_organizations(db: Session, user: User) -> list[OrganizationBrief]:
    if user.role == UserRole.PROJECT_ADMIN.value:
        orgs = db.scalars(select(Organization).where(Organization.is_active.is_(True)).order_by(Organization.name.asc())).all()
        return [OrganizationBrief.model_validate(org) for org in orgs]

    orgs = db.scalars(
        select(Organization)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
        .order_by(Organization.name.asc())
    ).all()
    return [OrganizationBrief.model_validate(org) for org in orgs]


def _is_loopback_request(request: Request) -> bool:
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


def _issue_session_response(
    *,
    db: Session,
    user: User,
    orgs: list[OrganizationBrief],
    request: Request,
    action: str,
    event_data: dict[str, object],
):
    settings = get_settings()
    request_id = getattr(request.state, "request_id", None)
    prior_cookie = request.cookies.get(settings.session_cookie_name)
    now = datetime.now(timezone.utc)
    if prior_cookie:
        prior_session = db.scalar(
            select(AuthSession).where(AuthSession.session_token_hash == hash_token(prior_cookie))
        )
        if prior_session and prior_session.revoked_at is None:
            prior_session.revoked_at = now

    raw_session_token = generate_token()
    raw_csrf_token = generate_token()
    expires_at = now + timedelta(hours=settings.session_ttl_hours)

    session_row = AuthSession(
        user_id=user.id,
        session_token_hash=hash_token(raw_session_token),
        csrf_token_hash=hash_token(raw_csrf_token),
        expires_at=expires_at,
        last_seen_at=now,
    )
    user.last_login_at = now
    db.add(session_row)
    db.flush()

    record_audit_event(
        db,
        actor_type="operator" if user.role == UserRole.PROJECT_ADMIN.value else "client_admin",
        actor_id=str(user.id),
        action=action,
        entity_type="auth_session",
        entity_id=str(session_row.id),
        organization_id=orgs[0].id if user.role == UserRole.CLIENT_ADMIN.value and orgs else None,
        event_data=event_data,
        request_id=request_id,
    )
    db.commit()
    db.refresh(user)

    payload_data = {
        "user": UserResponse.model_validate(user).model_dump(mode="json"),
        "organizations": [o.model_dump(mode="json") for o in orgs],
        "csrf_token": raw_csrf_token,
    }
    json_resp = success_response(payload_data)
    json_resp.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return json_resp


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    email = normalize_email(payload.email)
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{email}"

    if not login_rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    ):
        raise AppError(
            "Too many login attempts. Please try again later.",
            status_code=429,
            code="RATE_LIMITED",
        )

    user = db.scalar(select(User).where(User.email == email))
    request_id = getattr(request.state, "request_id", None)

    if user is None or not verify_password(user.password_hash, payload.password):
        record_audit_event(
            db,
            actor_type="system",
            actor_id=None,
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id) if user else None,
            outcome=AuditOutcome.DENIED.value,
            event_data={"reason": "invalid_credentials"},
            request_id=request_id,
        )
        db.commit()
        raise AppError("Invalid email or password", status_code=401, code="INVALID_CREDENTIALS")

    if not user.is_active:
        record_audit_event(
            db,
            actor_type="system",
            actor_id=str(user.id),
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id),
            outcome=AuditOutcome.DENIED.value,
            event_data={"reason": "account_disabled"},
            request_id=request_id,
        )
        db.commit()
        raise AppError("Invalid email or password", status_code=401, code="INVALID_CREDENTIALS")

    orgs = _load_user_organizations(db, user)
    if user.role == UserRole.CLIENT_ADMIN.value and not orgs:
        record_audit_event(
            db,
            actor_type="system",
            actor_id=str(user.id),
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user.id),
            outcome=AuditOutcome.DENIED.value,
            event_data={"reason": "no_active_organization"},
            request_id=request_id,
        )
        db.commit()
        raise AppError(
            "No active organization membership is assigned to this account",
            status_code=403,
            code="NO_ACTIVE_ORGANIZATION",
        )

    login_rate_limiter.reset(rate_key)
    return _issue_session_response(
        db=db,
        user=user,
        orgs=orgs,
        request=request,
        action="auth.login_success",
        event_data={"role": user.role},
    )


@router.post("/dev-session")
def create_dev_session(
    payload: DevSessionRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.is_dev_access_active():
        raise AppError("Development access is disabled", status_code=404, code="NOT_FOUND")

    if not _is_loopback_request(request):
        raise AppError(
            "Development access is restricted to local loopback interfaces",
            status_code=403,
            code="FORBIDDEN",
        )

    expected_role = UserRole.PROJECT_ADMIN.value if payload.workspace == "admin" else UserRole.CLIENT_ADMIN.value
    target_email = normalize_email(
        settings.dev_admin_email if payload.workspace == "admin" else settings.dev_client_email
    )

    try:
        user = db.scalar(select(User).where(User.email == target_email))
        if user is None or not user.is_active or user.role != expected_role:
            raise AppError(
                "Development workspace account is not configured. Run npm run db:seed.",
                status_code=409,
                code="DEV_ACCOUNTS_NOT_CONFIGURED",
            )

        orgs = _load_user_organizations(db, user)
        if payload.workspace == "client":
            if not any(org.org_key == settings.dev_org_key for org in orgs) and not orgs:
                raise AppError(
                    "Development test organization membership is not configured. Run npm run db:seed.",
                    status_code=409,
                    code="DEV_ACCOUNTS_NOT_CONFIGURED",
                )
            # Ensure isolated dev-sandbox-org is deterministically ordered first
            orgs = sorted(orgs, key=lambda o: (0 if o.org_key == settings.dev_org_key else 1, o.name))

        return _issue_session_response(
            db=db,
            user=user,
            orgs=orgs,
            request=request,
            action="auth.dev_login_success",
            event_data={"role": user.role, "workspace": payload.workspace, "dev_access": True},
        )
    except OperationalError as exc:
        raise AppError(
            "PostgreSQL database is unavailable. Run npm run db:start.",
            status_code=503,
            code="DATABASE_UNAVAILABLE",
        ) from exc


@router.post("/logout")
def logout(
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    session_row = db.get(AuthSession, current_user.session_id)
    if session_row and session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="auth.logout",
        entity_type="auth_session",
        entity_id=str(current_user.session_id),
        organization_id=current_user.organization_ids[0] if current_user.organization_ids else None,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()

    json_resp = success_response({"logged_out": True})
    json_resp.delete_cookie(key=settings.session_cookie_name, path="/")
    return json_resp


@router.get("/me")
def get_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.get(User, current_user.id)
    if user is None:
        raise AppError("Account unavailable", status_code=401, code="UNAUTHORIZED")
    orgs = _load_user_organizations(db, user)
    data = AuthMeResponse(
        user=UserResponse.model_validate(user),
        organizations=orgs,
    )
    return success_response(data.model_dump(mode="json"))


@router.get("/csrf")
def get_csrf_token(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session_row = db.get(AuthSession, current_user.session_id)
    if session_row is None:
        raise AppError("Session unavailable", status_code=401, code="UNAUTHORIZED")
    raw_csrf_token = generate_token()
    session_row.csrf_token_hash = hash_token(raw_csrf_token)
    db.commit()
    return success_response({"csrf_token": raw_csrf_token})


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    user = db.get(User, current_user.id)
    if user is None or not verify_password(user.password_hash, payload.current_password):
        raise AppError("Current password is incorrect", status_code=400, code="INVALID_PASSWORD")

    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    other_sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.id != current_user.session_id,
            AuthSession.revoked_at.is_(None),
        )
    ).all()
    for sess in other_sessions:
        sess.revoked_at = now

    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="auth.password_changed",
        entity_type="user",
        entity_id=str(user.id),
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"password_updated": True})
