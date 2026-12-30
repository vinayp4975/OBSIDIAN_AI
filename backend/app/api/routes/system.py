import time
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter
from app.config.settings import get_settings
from app.database.session import check_database_health
from app.integrations.llm.provider import check_ollama_health
from app.integrations.target_system.nova_connector import check_target_system_health
from app.schemas.system import SystemStatusPayload
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/system", tags=["system"])
_PROCESS_STARTED_AT = time.monotonic()
_PROBE_CACHE_TTL_SECONDS = 15.0
_probe_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _cached_probe(key: str, fn: Any) -> dict[str, Any]:
    now = time.monotonic()
    cached = _probe_cache.get(key)
    if cached is not None and (now - cached[0]) < _PROBE_CACHE_TTL_SECONDS:
        return cached[1]
    result = fn()
    _probe_cache[key] = (now, result)
    return result


@router.get("/status")
def get_system_status():
    settings = get_settings()
    db_health = check_database_health()

    ai_info = dict(settings.get_ai_configuration_status())
    if ai_info.get("provider") == "ollama" and ai_info.get("status") == "configured":
        base_url = settings.resolve_llm_base_url("ollama") or "http://127.0.0.1:11434"
        ai_info["endpoint"] = base_url
        if settings.app_env != "test":
            model_name = ai_info.get("model")
            probe = _cached_probe(
                f"ollama:{base_url}:{model_name}",
                lambda: check_ollama_health(base_url, model_name, api_key=settings.llm_api_key, timeout_seconds=0.5),
            )
            ai_info["reachable"] = probe["reachable"]
            ai_info["modelAvailable"] = probe["model_available"]
            if probe.get("error"):
                ai_info["message"] = probe["error"]

    target_info = dict(settings.get_target_system_configuration_status())
    if target_info.get("configured") and settings.target_system_url:
        target_info["endpoint"] = settings.target_system_url
        if settings.app_env != "test":
            t_url = settings.target_system_url
            t_probe = _cached_probe(
                f"target:{t_url}",
                lambda: check_target_system_health(
                    t_url,
                    api_token=settings.target_system_api_token,
                    timeout_seconds=0.5,
                ),
            )
            target_info["reachable"] = t_probe["reachable"]
            target_info["evidenceCollection"] = t_probe["evidence_collection"]
            target_info["status"] = "connected" if t_probe["reachable"] else "unreachable"
            if t_probe.get("error"):
                target_info["message"] = t_probe["error"]
    else:
        target_info["evidenceCollection"] = "unconfigured"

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
        aiProvider=ai_info,
        targetEnvironment=target_info,
        devAccessEnabled=settings.is_dev_access_active(),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    return success_response(payload.model_dump(exclude_none=True))
