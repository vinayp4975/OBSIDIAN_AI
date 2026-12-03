import time
from typing import Any, Optional
import httpx
from app.config.settings import get_settings
from app.models.integrations import InfrastructureConnection
from app.monitoring.collectors.base import validate_http_target_url


def _build_recovery_headers(conn: InfrastructureConnection, idempotency_key: str, execution_id: str) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "X-Obsidian-Idempotency-Key": idempotency_key,
        "X-Obsidian-Execution-Id": execution_id,
    }
    recovery_cred = getattr(conn, "recovery_credential_encrypted", None) or conn.outbound_credential_encrypted
    if recovery_cred:
        headers["Authorization"] = f"Bearer {recovery_cred}"
    return headers


def _derive_recovery_base_url(conn: InfrastructureConnection) -> str:
    base = (conn.integration_api_url or "").rstrip("/")
    if base.endswith("/manifest"):
        base = base[: -len("/manifest")]
    return base


async def dispatch_recovery_action(
    conn: InfrastructureConnection,
    *,
    action_key: str,
    service_key: str,
    parameters: dict[str, Any],
    execution_id: str,
    idempotency_key: str,
    timeout_seconds: int = 15,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    """Dispatch a predefined structured recovery action to the authorized Client Integration API."""
    settings = get_settings()
    allowed_hosts = settings.get_allowed_monitoring_hosts()
    base_url = _derive_recovery_base_url(conn)
    if not base_url:
        return {
            "status": "failed",
            "retryable": False,
            "uncertain": False,
            "error": "No authorized integration_api_url configured.",
            "duration_ms": 0,
        }

    target_url = f"{base_url}/recover"
    ok, reason = validate_http_target_url(target_url, allowed_hosts)
    if not ok:
        return {
            "status": "failed",
            "retryable": False,
            "uncertain": False,
            "error": reason or "Recovery endpoint blocked by SSRF allowlist.",
            "duration_ms": 0,
        }

    headers = _build_recovery_headers(conn, idempotency_key, execution_id)
    payload = {
        "action_key": action_key,
        "service_key": service_key,
        "parameters": parameters,
        "execution_id": execution_id,
        "idempotency_key": idempotency_key,
    }

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds), transport=transport, trust_env=False) as client:
            resp = await client.post(target_url, json=payload, headers=headers)
            duration_ms = int((time.perf_counter() - started) * 1000)

            if resp.status_code in {200, 201}:
                data = resp.json() if resp.content else {}
                body = data.get("data", data) if isinstance(data, dict) else {}
                return {
                    "status": "succeeded",
                    "retryable": False,
                    "uncertain": False,
                    "external_operation_id": body.get("operation_id"),
                    "pre_action_state": body.get("pre_action_state", {}),
                    "post_action_state": body.get("post_action_state", {}),
                    "sanitized_result": {
                        "http_status": resp.status_code,
                        "message": body.get("message", "Action completed"),
                        "replayed": bool(body.get("replayed", False)),
                    },
                    "duration_ms": duration_ms,
                }
            if resp.status_code in {502, 503, 504}:
                return {
                    "status": "transient_failure",
                    "retryable": True,
                    "uncertain": False,
                    "error": f"Integration returned transient HTTP {resp.status_code}",
                    "duration_ms": duration_ms,
                }
            return {
                "status": "failed",
                "retryable": False,
                "uncertain": False,
                "error": f"Integration rejected action with HTTP {resp.status_code}",
                "duration_ms": duration_ms,
            }
    except httpx.TimeoutException as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        # Check status endpoint if supported before declaring uncertain
        status_url = f"{base_url}/recover/status/{idempotency_key}"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0), transport=transport, trust_env=False) as client:
                st_resp = await client.get(status_url, headers=headers)
                if st_resp.status_code == 200:
                    st_data = st_resp.json().get("data", {})
                    if st_data.get("status") == "succeeded":
                        return {
                            "status": "succeeded",
                            "retryable": False,
                            "uncertain": False,
                            "external_operation_id": st_data.get("operation_id"),
                            "pre_action_state": st_data.get("pre_action_state", {}),
                            "post_action_state": st_data.get("post_action_state", {}),
                            "sanitized_result": {"reconciled_after_timeout": True},
                            "duration_ms": duration_ms,
                        }
        except Exception:
            pass
        return {
            "status": "uncertain",
            "retryable": False,
            "uncertain": True,
            "error": f"Timeout awaiting integration response ({type(exc).__name__}); outcome is uncertain.",
            "duration_ms": duration_ms,
        }
    except httpx.RequestError as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        return {
            "status": "transient_failure",
            "retryable": True,
            "uncertain": False,
            "error": f"Transport error ({type(exc).__name__}): {exc}",
            "duration_ms": duration_ms,
        }


async def dispatch_rollback_action(
    conn: InfrastructureConnection,
    *,
    rollback_action_key: str,
    service_key: str,
    pre_action_state: dict[str, Any],
    execution_id: str,
    idempotency_key: str,
    timeout_seconds: int = 15,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> dict[str, Any]:
    return await dispatch_recovery_action(
        conn,
        action_key=rollback_action_key,
        service_key=service_key,
        parameters={"rollback": True, "restore_state": pre_action_state},
        execution_id=execution_id,
        idempotency_key=idempotency_key,
        timeout_seconds=timeout_seconds,
        transport=transport,
    )
