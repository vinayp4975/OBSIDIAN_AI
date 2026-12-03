import time
from datetime import datetime, timezone
from fastapi import APIRouter
from app.config.settings import get_settings
from app.database.session import check_database_health
from app.schemas.system import SystemStatusPayload
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/system", tags=["system"])
_PROCESS_STARTED_AT = time.monotonic()


@router.get("/status")
def get_system_status():
    settings = get_settings()
    db_health = check_database_health()

    payload = SystemStatusPayload(
        application="OBSIDIAN AI",
        version="0.1.0",
        environment=settings.app_env,
        backend={
            "status": "healthy",
            "service": "obsidian-backend",
            "uptimeSeconds": int(time.monotonic() - _PROCESS_STARTED_AT),
        },
        database={
            "status": db_health["status"],
            "provider": "postgresql",
            "latencyMs": db_health.get("latencyMs"),
            "message": db_health["message"],
        },
        aiProvider=settings.get_ai_configuration_status(),
        targetEnvironment=settings.get_target_system_configuration_status(),
        devAccessEnabled=settings.is_dev_access_active(),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    return success_response(payload.model_dump(exclude_none=True))
