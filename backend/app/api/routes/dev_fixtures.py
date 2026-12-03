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
