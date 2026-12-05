"""Production Incident Simulation Control Center router & bounded runtime fault state."""

from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from app.config import get_nova_settings
from app.database import get_db
from app.models import Order, SandboxState, TelemetryCounters, WorkerHeartbeat

router = APIRouter(prefix="/api/control-center", tags=["control-center"])

_ALLOWED_ENVS = {"development", "demonstration", "test"}

_state_lock = threading.Lock()
_operator_sessions: dict[str, datetime] = {}

# In-memory bounded fault overlay for application-level scenarios that do not alter DB schema
_runtime_faults: dict[str, Any] = {
    "active_id": None,
    "activated_at": None,
    "expires_at": None,
    "integration_degraded": False,
    "catalogue_failure": False,
    "payment_failure": False,
    "high_error_rate": False,
    "combined_failure": False,
    "request_counter": 0,
}

_scenario_history: deque[dict[str, Any]] = deque(maxlen=100)


class ScenarioDefinition(BaseModel):
    id: str
    name: str
    description: str
    severity: Literal["SEV-1", "SEV-2", "SEV-3", "SEV-4"]
    severity_label: Literal["Critical", "High", "Medium", "Low"]
    affected_service: str
    expected_impact: str
    expected_obsidian_detection: str
    reused_sandbox_scenario: Optional[str] = None
    requires_confirmation: bool = False


SCENARIO_DEFINITIONS: list[ScenarioDefinition] = [
    ScenarioDefinition(
        id="api_latency_degradation",
        name="API Latency Degradation",
        description="Simulates increased NOVA Application API response time (2200 ms bounded delay).",
        severity="SEV-3",
        severity_label="Medium",
        affected_service="nova-api",
        expected_impact="API response times increase; Storefront shows slow-response warning; DB records remain untouched.",
        expected_obsidian_detection="OBSIDIAN detects elevated response_latency (>2000 ms) on nova-api and opens a latency degradation incident.",
        reused_sandbox_scenario="performance_degradation",
    ),
    ScenarioDefinition(
        id="api_service_unavailability",
        name="API Service Unavailability",
        description="Simulates temporary HTTP 503 unavailability of the NOVA Application API.",
        severity="SEV-1",
        severity_label="Critical",
        affected_service="nova-api",
        expected_impact="Product loading and order placement return HTTP 503; Storefront displays service error banner.",
        expected_obsidian_detection="OBSIDIAN detects HTTP 503 on /health/nova-api and service_availability=0.0 in /observations.",
        reused_sandbox_scenario="api_unavailable",
        requires_confirmation=True,
    ),
    ScenarioDefinition(
        id="database_connectivity_failure",
        name="Database Connectivity Failure",
        description="Simulates a reversible application-level database pool failure without touching Supabase.",
        severity="SEV-1",
        severity_label="Critical",
        affected_service="nova-postgres",
        expected_impact="DB-dependent API and Worker operations fail safely with HTTP 503; existing records remain intact.",
        expected_obsidian_detection="OBSIDIAN detects nova-postgres unhealthy and correlates downstream impact on nova-api and nova-worker.",
        reused_sandbox_scenario="db_unavailable",
        requires_confirmation=True,
    ),
    ScenarioDefinition(
        id="background_worker_failure",
        name="Background Worker Failure",
        description="Pauses background order-processing worker heartbeats and order claiming safely.",
        severity="SEV-2",
        severity_label="High",
        affected_service="nova-worker",
        expected_impact="Worker heartbeat ages out; new orders stay in pending_processing without data loss.",
        expected_obsidian_detection="OBSIDIAN detects worker_unavailable / stale heartbeat_age_seconds on nova-worker.",
        reused_sandbox_scenario="worker_unavailable",
    ),
    ScenarioDefinition(
        id="integration_failure",
        name="Integration Failure",
        description="Simulates a communication degradation between NOVA STORE and OBSIDIAN integration telemetry.",
        severity="SEV-2",
        severity_label="High",
        affected_service="obsidian-integration",
        expected_impact="Outbound integration telemetry fails safely without altering credentials or storefront checkout.",
        expected_obsidian_detection="OBSIDIAN identifies integration delivery gaps or heartbeat/observation timeouts.",
    ),
    ScenarioDefinition(
        id="product_catalogue_failure",
        name="Product Catalogue Failure",
        description="Simulates an application-level product retrieval failure on GET /api/products.",
        severity="SEV-3",
        severity_label="Medium",
        affected_service="nova-api",
        expected_impact="GET /api/products returns HTTP 503; Storefront shows catalogue unavailable; inventory untouched.",
        expected_obsidian_detection="OBSIDIAN observes application_error_count increase and product endpoint errors.",
    ),
    ScenarioDefinition(
        id="payment_processing_failure",
        name="Payment Processing Failure",
        description="Simulates a controlled payment-provider outage observation without touching checkout or real payments.",
        severity="SEV-2",
        severity_label="High",
        affected_service="nova-payment",
        expected_impact="Records payment-provider degradation telemetry; no orders or real payments are affected.",
        expected_obsidian_detection="OBSIDIAN receives payment-provider degradation observations and elevated error counters.",
    ),
    ScenarioDefinition(
        id="high_error_rate",
        name="High Error Rate",
        description="Injects controlled HTTP 500 responses on alternating API requests and increments error counters.",
        severity="SEV-2",
        severity_label="High",
        affected_service="nova-api",
        expected_impact="API error rate increases measurably without creating uncontrolled traffic.",
        expected_obsidian_detection="OBSIDIAN detects elevated application_error_count in /observations.",
    ),
    ScenarioDefinition(
        id="resource_saturation_simulation",
        name="Resource Saturation Simulation",
        description="Simulates CPU (92.4%) and memory (94.1%) pressure using synthetic telemetry and bounded delay.",
        severity="SEV-2",
        severity_label="High",
        affected_service="nova-api",
        expected_impact="API reports synthetic resource saturation without exhausting host CPU or memory.",
        expected_obsidian_detection="OBSIDIAN detects synthetic cpu_utilization and memory_utilization threshold breaches.",
        reused_sandbox_scenario="synthetic_resource_pressure",
    ),
    ScenarioDefinition(
        id="combined_multi_service_failure",
        name="Combined Multi-Service Failure",
        description="Activates compound failure across nova-postgres, nova-api, and nova-worker simultaneously.",
        severity="SEV-1",
        severity_label="Critical",
        affected_service="nova-postgres,nova-api,nova-worker",
        expected_impact="Multiple services report unhealthy/degraded; independent monitoring correlates cascading impact.",
        expected_obsidian_detection="OBSIDIAN correlates multi-service failures across the dependency graph to root cause.",
        reused_sandbox_scenario="partial_recovery",
        requires_confirmation=True,
    ),
]

_SCENARIO_BY_ID = {s.id: s for s in SCENARIO_DEFINITIONS}


def _ensure_control_panel_enabled() -> None:
    settings = get_nova_settings()
    enabled_override = os.environ.get("NOVA_CONTROL_PANEL_ENABLED", "").lower() == "true"
    if settings.nova_app_env.lower() not in _ALLOWED_ENVS and not enabled_override:
        raise HTTPException(
            status_code=403,
            detail="Control Center is restricted to local development/demonstration environments.",
        )


def _prune_expired_faults(db: Optional[Session] = None) -> None:
    now = datetime.now(timezone.utc)
    with _state_lock:
        expires_at = _runtime_faults.get("expires_at")
        if expires_at and now >= expires_at:
            _clear_runtime_faults_locked()
            if _scenario_history and _scenario_history[0]["lifecycle_status"] == "ACTIVE":
                _scenario_history[0]["lifecycle_status"] = "RESOLVED"
                _scenario_history[0]["recovered_at"] = now.isoformat()
                _scenario_history[0]["outcome"] = "Auto-expired after TTL safeguard"

        # Prune expired operator sessions
        expired_tokens = [tok for tok, exp in _operator_sessions.items() if now >= exp]
        for tok in expired_tokens:
            _operator_sessions.pop(tok, None)

    if db is not None:
        state = db.get(SandboxState, 1)
        if state and state.active_scenario and state.scenario_expires_at and now >= state.scenario_expires_at:
            _reset_sandbox_db_state(db, state)


def _clear_runtime_faults_locked() -> None:
    _runtime_faults["active_id"] = None
    _runtime_faults["activated_at"] = None
    _runtime_faults["expires_at"] = None
    _runtime_faults["integration_degraded"] = False
    _runtime_faults["catalogue_failure"] = False
    _runtime_faults["payment_failure"] = False
    _runtime_faults["high_error_rate"] = False
    _runtime_faults["combined_failure"] = False
    _runtime_faults["request_counter"] = 0


def _reset_sandbox_db_state(db: Session, state: SandboxState) -> None:
    state.active_scenario = None
    state.scenario_started_at = None
    state.scenario_expires_at = None
    state.storefront_unavailable = False
    state.api_unavailable = False
    state.db_unavailable = False
    state.worker_unavailable = False
    state.latency_ms = 0
    state.synthetic_cpu_percent = None
    state.synthetic_memory_percent = None
    state.false_recovery_mode = False
    state.partial_recovery_mode = False
    hb = db.get(WorkerHeartbeat, 1)
    if hb:
        hb.status = "healthy"
        hb.last_heartbeat_at = datetime.now(timezone.utc)
    db.commit()


def shutdown_cleanup() -> None:
    """Safeguard: clear in-memory faults on server shutdown."""
    with _state_lock:
        _clear_runtime_faults_locked()
        _operator_sessions.clear()


def check_control_center_faults(db: Session, *, endpoint: str) -> None:
    """Enforce active Control Center application-level faults on API endpoints."""
    _prune_expired_faults(db)
    with _state_lock:
        catalogue_failure = bool(_runtime_faults["catalogue_failure"])
        high_error_rate = bool(_runtime_faults["high_error_rate"])
        _runtime_faults["request_counter"] += 1
        req_num = int(_runtime_faults["request_counter"])

    if endpoint == "products" and catalogue_failure:
        counters = db.get(TelemetryCounters, 1)
        if counters:
            counters.total_requests += 1
            counters.failed_requests += 1
            counters.last_error_message = "Product catalogue failure (Control Center simulation)"
            counters.updated_at = datetime.now(timezone.utc)
            db.commit()
        raise HTTPException(
            status_code=503,
            detail={
                "code": "PRODUCT_CATALOGUE_UNAVAILABLE",
                "message": "Product catalogue retrieval temporarily unavailable (simulated incident).",
                "is_demo_data": True,
            },
        )

    if high_error_rate and req_num % 2 == 0:
        counters = db.get(TelemetryCounters, 1)
        if counters:
            counters.total_requests += 1
            counters.failed_requests += 1
            counters.last_error_message = "High error rate spike (Control Center simulation)"
            counters.updated_at = datetime.now(timezone.utc)
            db.commit()
        raise HTTPException(
            status_code=500,
            detail={
                "code": "SIMULATED_HIGH_ERROR_RATE",
                "message": "Controlled application-level error (simulated High Error Rate).",
                "is_demo_data": True,
            },
        )


def require_operator(x_operator_token: Optional[str] = Header(default=None, alias="X-Operator-Token")) -> str:
    _ensure_control_panel_enabled()
    _prune_expired_faults()
    if not x_operator_token:
        raise HTTPException(status_code=401, detail="Operator authentication required.")
    now = datetime.now(timezone.utc)
    with _state_lock:
        exp = _operator_sessions.get(x_operator_token)
        if exp is None or now >= exp:
            _operator_sessions.pop(x_operator_token, None)
            raise HTTPException(status_code=401, detail="Operator session expired or invalid.")
    return x_operator_token


class OperatorAuthRequest(BaseModel):
    passcode: str = Field(..., min_length=1, max_length=128)


@router.post("/auth")
def authenticate_operator(payload: OperatorAuthRequest):
    _ensure_control_panel_enabled()
    expected = os.environ.get("NOVA_CONTROL_PANEL_PASSCODE", "nova-operator")
    if not hmac.compare_digest(payload.passcode, expected):
        raise HTTPException(status_code=401, detail="Invalid operator passcode.")
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=4)
    with _state_lock:
        _operator_sessions[token] = expires_at
    return {
        "authenticated": True,
        "operator_token": token,
        "expires_at": expires_at.isoformat(),
    }


@router.post("/logout")
def logout_operator(token: str = Depends(require_operator)):
    with _state_lock:
        _operator_sessions.pop(token, None)
    return {"logged_out": True}


def _probe_http(url: str, headers: Optional[dict[str, str]] = None) -> tuple[str, Optional[int], Optional[str]]:
    start = time.perf_counter()
    try:
        with httpx.Client(timeout=2.0, trust_env=False) as client:
            resp = client.get(url, headers=headers or {})
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code < 400:
            return "HEALTHY", elapsed_ms, None
        if resp.status_code == 503:
            return "UNHEALTHY", elapsed_ms, f"HTTP {resp.status_code}"
        return "DEGRADED", elapsed_ms, f"HTTP {resp.status_code}"
    except Exception as exc:
        return "UNKNOWN", None, type(exc).__name__


@router.get("/overview")
def get_control_center_overview(
    _token: str = Depends(require_operator),
    db: Session = Depends(get_db),
):
    _prune_expired_faults(db)
    settings = get_nova_settings()
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    state = db.get(SandboxState, 1)
    counters = db.get(TelemetryCounters, 1)
    hb = db.get(WorkerHeartbeat, 1)
    pending_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "pending_processing")) or 0)
    processed_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "processed")) or 0)

    # 1. Database check
    db_start = time.perf_counter()
    db_connected = False
    db_latency_ms: Optional[int] = None
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
        db_latency_ms = int((time.perf_counter() - db_start) * 1000)
    except Exception:
        db_connected = False

    db_status = "UNHEALTHY" if (state and state.db_unavailable) or not db_connected else "HEALTHY"

    # 2. NOVA Store API (port 8000)
    api_status = "HEALTHY"
    if state and (state.api_unavailable or state.db_unavailable):
        api_status = "UNHEALTHY"
    elif (state and (state.latency_ms > 0 or (state.synthetic_cpu_percent or 0) >= 85)) or _runtime_faults["catalogue_failure"] or _runtime_faults["high_error_rate"]:
        api_status = "DEGRADED"

    # 3. Integration API (port 8001)
    int_url = f"http://127.0.0.1:{settings.nova_integration_port}/manifest"
    int_status, int_latency, _ = _probe_http(
        int_url, headers={"Authorization": f"Bearer {settings.monitoring_token}"}
    )
    if _runtime_faults["integration_degraded"] and int_status == "HEALTHY":
        int_status = "DEGRADED"

    # 4. Background Worker
    hb_age = int((now - hb.last_heartbeat_at).total_seconds()) if hb else None
    worker_status = "UNKNOWN"
    if state and (state.worker_unavailable or state.db_unavailable):
        worker_status = "UNHEALTHY"
    elif hb_age is not None:
        worker_status = "HEALTHY" if hb_age <= 30 else "DEGRADED"

    # 5. Storefront (port 5174)
    sf_url = f"http://127.0.0.1:{settings.nova_frontend_port}/"
    sf_status, sf_latency, _ = _probe_http(sf_url)
    if state and state.storefront_unavailable:
        sf_status = "UNHEALTHY"
    elif sf_status == "HEALTHY" and (api_status != "HEALTHY" or (state and state.latency_ms > 0)):
        sf_status = "DEGRADED"

    # 6. OBSIDIAN AI Integration
    if _runtime_faults["integration_degraded"]:
        obs_status, obs_latency = "UNHEALTHY", None
    elif not settings.obsidian_ingest_key:
        obs_status, obs_latency = "UNKNOWN", None
    else:
        obs_base = settings.obsidian_api_base_url.rstrip("/")
        obs_root = obs_base[:-7] if obs_base.endswith("/api/v1") else obs_base
        obs_status, obs_latency, _ = _probe_http(f"{obs_root}/health")

    with _state_lock:
        active_overlay_id = _runtime_faults["active_id"]

    active_sandbox = state.active_scenario if state else None
    active_count = len({x for x in [active_sandbox, active_overlay_id] if x})

    services = [
        {
            "key": "nova-api",
            "name": f"NOVA Store API – port {settings.nova_backend_port}",
            "status": api_status,
            "response_time_ms": state.latency_ms if (state and state.latency_ms > 0) else db_latency_ms,
            "last_checked_at": now_iso,
            "active_incidents": 1 if api_status != "HEALTHY" else 0,
            "simulation_state": active_sandbox or active_overlay_id or "IDLE",
        },
        {
            "key": "nova-integration",
            "name": f"NOVA Integration API – port {settings.nova_integration_port}",
            "status": int_status,
            "response_time_ms": int_latency,
            "last_checked_at": now_iso,
            "active_incidents": 1 if int_status != "HEALTHY" else 0,
            "simulation_state": "integration_failure" if _runtime_faults["integration_degraded"] else "IDLE",
        },
        {
            "key": "nova-worker",
            "name": "NOVA Background Worker",
            "status": worker_status,
            "response_time_ms": None,
            "last_checked_at": hb.last_heartbeat_at.isoformat() if hb else now_iso,
            "active_incidents": 1 if worker_status != "HEALTHY" else 0,
            "simulation_state": "worker_unavailable" if (state and state.worker_unavailable) else "IDLE",
        },
        {
            "key": "nova-postgres",
            "name": "Supabase PostgreSQL",
            "status": db_status,
            "response_time_ms": db_latency_ms,
            "last_checked_at": now_iso,
            "active_incidents": 1 if db_status != "HEALTHY" else 0,
            "simulation_state": "db_unavailable" if (state and state.db_unavailable) else "IDLE",
        },
        {
            "key": "nova-storefront",
            "name": f"Storefront – port {settings.nova_frontend_port}",
            "status": sf_status,
            "response_time_ms": sf_latency,
            "last_checked_at": now_iso,
            "active_incidents": 1 if sf_status != "HEALTHY" else 0,
            "simulation_state": "storefront_unavailable" if (state and state.storefront_unavailable) else "IDLE",
        },
        {
            "key": "obsidian-ai",
            "name": "OBSIDIAN AI Integration",
            "status": obs_status,
            "response_time_ms": obs_latency,
            "last_checked_at": now_iso,
            "active_incidents": 1 if obs_status == "UNHEALTHY" else 0,
            "simulation_state": "integration_failure" if _runtime_faults["integration_degraded"] else (
                "UNCONFIGURED" if not settings.obsidian_ingest_key else "IDLE"
            ),
        },
    ]

    total_req = counters.total_requests if counters else 0
    failed_req = counters.failed_requests if counters else 0
    error_rate_pct = round((failed_req / total_req) * 100, 2) if total_req > 0 else 0.0

    return {
        "observed_at": now_iso,
        "services": services,
        "monitoring": {
            "api_response_time_ms": state.latency_ms if (state and state.latency_ms > 0) else db_latency_ms,
            "api_error_count": failed_req,
            "api_total_requests": total_req,
            "api_error_rate_percent": error_rate_pct,
            "worker_heartbeat_age_seconds": hb_age,
            "db_connected": db_connected and not (state and state.db_unavailable),
            "integration_connected": int_status == "HEALTHY",
            "active_scenario_count": active_count,
            "pending_orders": pending_orders,
            "processed_orders": processed_orders,
        },
    }


def _current_active_scenario_ids(db: Session) -> set[str]:
    active: set[str] = set()
    state = db.get(SandboxState, 1)
    if state and state.active_scenario:
        for s in SCENARIO_DEFINITIONS:
            if s.reused_sandbox_scenario == state.active_scenario:
                active.add(s.id)
    with _state_lock:
        if _runtime_faults["active_id"]:
            active.add(str(_runtime_faults["active_id"]))
    return active


@router.get("/scenarios")
def list_control_center_scenarios(
    _token: str = Depends(require_operator),
    db: Session = Depends(get_db),
):
    _prune_expired_faults(db)
    active_ids = _current_active_scenario_ids(db)
    state = db.get(SandboxState, 1)

    items = []
    for s in SCENARIO_DEFINITIONS:
        is_active = s.id in active_ids
        activated_at = None
        expires_at = None
        if is_active:
            if s.reused_sandbox_scenario and state and state.active_scenario == s.reused_sandbox_scenario:
                activated_at = state.scenario_started_at.isoformat() if state.scenario_started_at else None
                expires_at = state.scenario_expires_at.isoformat() if state.scenario_expires_at else None
            else:
                with _state_lock:
                    act = _runtime_faults.get("activated_at")
                    exp = _runtime_faults.get("expires_at")
                    activated_at = act.isoformat() if isinstance(act, datetime) else None
                    expires_at = exp.isoformat() if isinstance(exp, datetime) else None

        items.append(
            {
                **s.model_dump(),
                "lifecycle_status": "ACTIVE" if is_active else "IDLE",
                "activated_at": activated_at,
                "expires_at": expires_at,
            }
        )

    return {"scenarios": items}


class ActivateControlScenarioRequest(BaseModel):
    duration_seconds: int = Field(default=300, ge=30, le=900)


def _call_integration_simulator(path: str, payload: Optional[dict[str, Any]] = None) -> None:
    settings = get_nova_settings()
    url = f"http://127.0.0.1:{settings.nova_integration_port}{path}"
    try:
        with httpx.Client(timeout=15.0, trust_env=False) as client:
            resp = client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {settings.simulator_token}"},
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Integration API unreachable: {type(exc).__name__}") from exc


@router.post("/scenarios/{scenario_id}/activate")
def activate_control_center_scenario(
    scenario_id: str,
    payload: ActivateControlScenarioRequest = ActivateControlScenarioRequest(),
    _token: str = Depends(require_operator),
    db: Session = Depends(get_db),
):
    _prune_expired_faults(db)
    defn = _SCENARIO_BY_ID.get(scenario_id)
    if defn is None:
        raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_id}'.")

    active_ids = _current_active_scenario_ids(db)
    if scenario_id in active_ids:
        raise HTTPException(status_code=409, detail=f"Scenario '{defn.name}' is already ACTIVE.")
    if active_ids:
        raise HTTPException(
            status_code=409,
            detail="Another scenario is currently ACTIVE. Recover or reset it before injecting a new failure.",
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=payload.duration_seconds)

    if defn.reused_sandbox_scenario:
        _call_integration_simulator(
            "/simulator/activate",
            {"scenario_id": defn.reused_sandbox_scenario, "duration_seconds": payload.duration_seconds},
        )
        if scenario_id == "combined_multi_service_failure":
            state = db.get(SandboxState, 1)
            if state:
                state.worker_unavailable = True
                db.commit()
    else:
        with _state_lock:
            _clear_runtime_faults_locked()
            _runtime_faults["active_id"] = scenario_id
            _runtime_faults["activated_at"] = now
            _runtime_faults["expires_at"] = expires_at
            if scenario_id == "integration_failure":
                _runtime_faults["integration_degraded"] = True
            elif scenario_id == "product_catalogue_failure":
                _runtime_faults["catalogue_failure"] = True
            elif scenario_id == "payment_processing_failure":
                _runtime_faults["payment_failure"] = True
            elif scenario_id == "high_error_rate":
                _runtime_faults["high_error_rate"] = True

        # Record observable telemetry for OBSIDIAN without fabricating incidents
        counters = db.get(TelemetryCounters, 1)
        if counters and scenario_id in {"payment_processing_failure", "high_error_rate", "product_catalogue_failure"}:
            counters.total_requests += 1
            counters.failed_requests += 1
            counters.last_error_message = f"{defn.name} injected via Control Center"
            counters.updated_at = now
            db.commit()

    entry = {
        "id": f"hist-{uuid.uuid4().hex[:10]}",
        "scenario_id": defn.id,
        "scenario_name": defn.name,
        "severity": defn.severity,
        "affected_service": defn.affected_service,
        "activated_at": now.isoformat(),
        "recovered_at": None,
        "duration_seconds": payload.duration_seconds,
        "lifecycle_status": "ACTIVE",
        "operator_action": "Inject Failure",
        "outcome": "Active in sandbox",
        "is_simulated": True,
    }
    with _state_lock:
        _scenario_history.appendleft(entry)

    return {
        "lifecycle_status": "ACTIVE",
        "scenario": defn.model_dump(),
        "activated_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }


@router.post("/scenarios/{scenario_id}/recover")
def recover_control_center_scenario(
    scenario_id: str,
    _token: str = Depends(require_operator),
    db: Session = Depends(get_db),
):
    defn = _SCENARIO_BY_ID.get(scenario_id)
    if defn is None:
        raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_id}'.")

    now = datetime.now(timezone.utc)
    if defn.reused_sandbox_scenario:
        _call_integration_simulator("/simulator/reset")
    with _state_lock:
        if _runtime_faults.get("active_id") == scenario_id:
            _clear_runtime_faults_locked()
        for item in _scenario_history:
            if item["scenario_id"] == scenario_id and item["lifecycle_status"] == "ACTIVE":
                item["lifecycle_status"] = "RESOLVED"
                item["recovered_at"] = now.isoformat()
                item["operator_action"] = "Operator Reset / Recovery"
                item["outcome"] = "Recovered cleanly"
                break

    return {
        "lifecycle_status": "RESOLVED",
        "scenario_id": scenario_id,
        "recovered_at": now.isoformat(),
    }


@router.post("/scenarios/reset-all")
def reset_all_control_center_scenarios(
    _token: str = Depends(require_operator),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    try:
        _call_integration_simulator("/simulator/reset")
    except HTTPException:
        state = db.get(SandboxState, 1)
        if state:
            _reset_sandbox_db_state(db, state)

    with _state_lock:
        _clear_runtime_faults_locked()
        for item in _scenario_history:
            if item["lifecycle_status"] == "ACTIVE":
                item["lifecycle_status"] = "RESOLVED"
                item["recovered_at"] = now.isoformat()
                item["operator_action"] = "Reset All"
                item["outcome"] = "Recovered cleanly"

    return {"reset": True, "recovered_at": now.isoformat()}


@router.get("/history")
def get_control_center_history(_token: str = Depends(require_operator)):
    with _state_lock:
        return {"items": list(_scenario_history)}
