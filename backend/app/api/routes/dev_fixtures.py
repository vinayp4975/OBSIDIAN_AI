from typing import Literal
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from app.config.settings import get_settings
from app.core.auth import AuthenticatedUser, require_project_admin_csrf
from app.core.exceptions import AppError
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/dev/test-target", tags=["dev-test-target"])

_TEST_TARGET_STATE: dict[str, str] = {"mode": "healthy"}


class TestTargetModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["healthy", "unavailable", "degraded_latency"]


def _ensure_dev_target_allowed() -> None:
    settings = get_settings()
    if settings.app_env == "production" or (settings.app_env == "development" and not settings.dev_access_enabled):
        raise AppError("Development test target is disabled", status_code=404, code="NOT_FOUND")


@router.get("/health")
def get_dev_test_target_health():
    """Controlled Stage 3 local test fixture endpoint (replaced by Stage 9 Demo IT Environment)."""
    _ensure_dev_target_allowed()
    mode = _TEST_TARGET_STATE["mode"]
    if mode == "unavailable":
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "fixture": True, "mode": mode},
        )
    if mode == "degraded_latency":
        return JSONResponse(
            status_code=200,
            content={"status": "degraded", "fixture": True, "mode": mode},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "healthy", "fixture": True, "mode": mode},
    )


@router.post("/mode")
def set_dev_test_target_mode(
    payload: TestTargetModeRequest,
    _admin: AuthenticatedUser = Depends(require_project_admin_csrf),
):
    _ensure_dev_target_allowed()
    _TEST_TARGET_STATE["mode"] = payload.mode
    return success_response({"mode": payload.mode, "fixture": True})


@router.get("/mock-client/manifest")
def get_dev_mock_client_manifest():
    """Compatible Client Integration API v1 manifest fixture for Advanced Connect verification."""
    _ensure_dev_target_allowed()
    return {
        "contract_version": "v1",
        "application_name": "Demo Commerce Platform",
        "capabilities": {
            "service_discovery": True,
            "dependency_discovery": True,
            "health": True,
            "metrics": False,
            "logs": True,
            "webhooks": True,
            "heartbeats": True,
        },
        "services": [
            {
                "service_key": "mock-web",
                "name": "Demo Web Storefront",
                "service_type": "application",
                "criticality": "high",
                "health_status": "healthy",
                "health_endpoint": "/api/v1/dev/test-target/health",
            },
            {
                "service_key": "mock-api",
                "name": "Demo Orders API",
                "service_type": "api",
                "criticality": "critical",
                "health_status": "healthy",
                "health_endpoint": "/api/v1/dev/test-target/health",
            },
            {
                "service_key": "mock-worker",
                "name": "Demo Fulfilment Worker",
                "service_type": "worker",
                "criticality": "medium",
                "health_status": "unknown",
            },
        ],
        "dependencies": [
            {
                "service_key": "mock-web",
                "depends_on_service_key": "mock-api",
                "dependency_type": "hard",
            },
            {
                "service_key": "mock-worker",
                "depends_on_service_key": "mock-api",
                "dependency_type": "async",
            },
        ],
    }


_SANDBOX_RECOVER_OPS: dict[str, dict] = {}


class SandboxRecoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_key: str
    service_key: str
    parameters: dict = {}
    execution_id: str
    idempotency_key: str


@router.post("/mock-client/recover")
def post_dev_mock_client_recover(payload: SandboxRecoverRequest):
    """Controlled Stage 7 sandbox recovery adapter fixture with idempotency and reversible state."""
    _ensure_dev_target_allowed()
    if payload.idempotency_key in _SANDBOX_RECOVER_OPS:
        cached = dict(_SANDBOX_RECOVER_OPS[payload.idempotency_key])
        cached["replayed"] = True
        return success_response(cached)

    prev_mode = _TEST_TARGET_STATE["mode"]
    if payload.action_key in {"restart_application_service", "restart_api_service", "reset_db_connection_pool", "restart_worker_process"}:
        _TEST_TARGET_STATE["mode"] = "healthy"
    elif payload.action_key in {"rollback_application_service", "rollback_api_service"}:
        restore = payload.parameters.get("restore_state") or {}
        _TEST_TARGET_STATE["mode"] = restore.get("mode", "unavailable")
    else:
        raise AppError(f"Unsupported sandbox action '{payload.action_key}'", status_code=422, code="UNSUPPORTED_ACTION")

    op = {
        "operation_id": f"op-{payload.idempotency_key[:16]}",
        "status": "succeeded",
        "action_key": payload.action_key,
        "service_key": payload.service_key,
        "pre_action_state": {"mode": prev_mode},
        "post_action_state": {"mode": _TEST_TARGET_STATE["mode"]},
        "message": f"Sandbox state transitioned '{prev_mode}' -> '{_TEST_TARGET_STATE['mode']}'",
        "replayed": False,
    }
    _SANDBOX_RECOVER_OPS[payload.idempotency_key] = op
    return success_response(op)


@router.get("/mock-client/recover/status/{idempotency_key}")
def get_dev_mock_client_recover_status(idempotency_key: str):
    _ensure_dev_target_allowed()
    op = _SANDBOX_RECOVER_OPS.get(idempotency_key)
    if op is None:
        raise AppError("Operation not found", status_code=404, code="NOT_FOUND")
    return success_response(op)
