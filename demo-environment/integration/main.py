"""Independent NOVA STORE Integration Service (port 8001).

Implements the OBSIDIAN Client Integration API contract with strictly scoped tokens:
- monitoring_token: manifest, services, dependencies, health, observations, metrics, logs
- recovery_token: recover, recover/status/{key}, rollback
- simulator_token: simulator/scenarios, simulator/status, simulator/activate, simulator/reset
"""

import hmac
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Optional
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

_DEMO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DEMO_ROOT / "backend"))
sys.path.insert(0, str(_DEMO_ROOT / "integration"))

from app.config import get_nova_settings  # noqa: E402
from app.database import Base, get_db, get_engine, get_session_factory  # noqa: E402
from app.models import (  # noqa: E402
    Order,
    RecoveryOperationRecord,
    SandboxState,
    TelemetryCounters,
    WorkerHeartbeat,
)
from app.seed import seed_nova_store  # noqa: E402
from webhook_sender import deliver_obsidian_log, deliver_obsidian_webhook  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    factory = get_session_factory()
    with factory() as db:
        seed_nova_store(db)
    yield


app = FastAPI(title="NOVA STORE Integration Service", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _extract_bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Missing bearer token"})
    return authorization.split(" ", 1)[1].strip()


def require_monitoring_scope(authorization: Optional[str] = Header(default=None)) -> str:
    token = _extract_bearer(authorization)
    settings = get_nova_settings()
    if hmac.compare_digest(token, settings.monitoring_token):
        return "monitoring"
    if hmac.compare_digest(token, settings.recovery_token) or hmac.compare_digest(token, settings.simulator_token):
        raise HTTPException(
            status_code=403,
            detail={"code": "INSUFFICIENT_CREDENTIAL_SCOPE", "message": "Token is not scoped for monitoring"},
        )
    raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Invalid monitoring credential"})


def require_recovery_scope(authorization: Optional[str] = Header(default=None)) -> str:
    token = _extract_bearer(authorization)
    settings = get_nova_settings()
    if hmac.compare_digest(token, settings.recovery_token):
        return "recovery"
    if hmac.compare_digest(token, settings.monitoring_token) or hmac.compare_digest(token, settings.simulator_token):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "INSUFFICIENT_CREDENTIAL_SCOPE",
                "message": "Monitoring or simulator credentials cannot invoke recovery actions",
            },
        )
    raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Invalid recovery credential"})


def require_simulator_scope(authorization: Optional[str] = Header(default=None)) -> str:
    token = _extract_bearer(authorization)
    settings = get_nova_settings()
    if hmac.compare_digest(token, settings.simulator_token):
        return "simulator"
    raise HTTPException(
        status_code=403,
        detail={"code": "INSUFFICIENT_CREDENTIAL_SCOPE", "message": "Invalid simulator credential scope"},
    )


SCENARIO_CATALOG: dict[str, dict[str, str]] = {
    "storefront_unavailable": {
        "code": "A",
        "name": "Storefront Unavailable",
        "description": "Places NOVA Storefront into an unavailable sandbox state.",
        "expected_symptoms": "Storefront displays unavailable state; independent URL monitoring detects HTTP 503.",
        "affected_service": "nova-storefront",
    },
    "api_unavailable": {
        "code": "B",
        "name": "Application API Unavailable",
        "description": "Makes NOVA Application API fail product and order requests while integration stays online.",
        "expected_symptoms": "Product loading and checkout fail with HTTP 503; Client API and logs report outage.",
        "affected_service": "nova-api",
    },
    "db_unavailable": {
        "code": "C",
        "name": "Database Connectivity Unavailable",
        "description": "Simulates NOVA STORE data-access pool failure without touching shared PostgreSQL.",
        "expected_symptoms": "API and Worker report database connectivity errors; orders cannot be read or processed.",
        "affected_service": "nova-postgres",
    },
    "worker_unavailable": {
        "code": "D",
        "name": "Background Worker Unavailable",
        "description": "Pauses NOVA Order Processing Worker heartbeats and order claiming.",
        "expected_symptoms": "Heartbeats become stale; newly placed demo orders remain in pending_processing.",
        "affected_service": "nova-worker",
    },
    "synthetic_resource_pressure": {
        "code": "E",
        "name": "Synthetic Resource Pressure",
        "description": "Emits clearly labelled synthetic CPU (92%) and memory (94%) sandbox telemetry.",
        "expected_symptoms": "Client API reports elevated synthetic resource utilization without host CPU stress.",
        "affected_service": "nova-api",
    },
    "performance_degradation": {
        "code": "F",
        "name": "Performance Degradation",
        "description": "Injects bounded 2200ms latency on NOVA Application API endpoints.",
        "expected_symptoms": "Storefront product browsing slows visibly; latency metrics exceed threshold.",
        "affected_service": "nova-api",
    },
    "cascading_dependency_degradation": {
        "code": "G",
        "name": "Cascading Dependency Degradation",
        "description": "Triggers database connectivity failure propagating to API, Worker, and Storefront.",
        "expected_symptoms": "Root failure in nova-postgres causes downstream symptoms across dependent services.",
        "affected_service": "nova-postgres",
    },
    "false_recovery": {
        "code": "H",
        "name": "False Recovery",
        "description": "API outage where recovery action reports succeeded but underlying condition persists.",
        "expected_symptoms": "Stage 8 independent verification detects ongoing 503s and prevents false resolution.",
        "affected_service": "nova-api",
    },
    "partial_recovery": {
        "code": "I",
        "name": "Partial Recovery",
        "description": "API and DB fail together; restarting API succeeds while DB remains unavailable.",
        "expected_symptoms": "Verification identifies remaining database dependency failure.",
        "affected_service": "nova-api",
    },
    "recurring_incident": {
        "code": "J",
        "name": "Recurring Incident",
        "description": "Repeatable API outage used after verified resolution to test 30-minute recurrence linking.",
        "expected_symptoms": "OBSIDIAN detects recurrence and links new incident to prior verified incident.",
        "affected_service": "nova-api",
    },
}


def _get_state(db: Session) -> SandboxState:
    state = db.get(SandboxState, 1)
    if state is None:
        state = SandboxState(id=1)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def _compute_service_statuses(db: Session, state: SandboxState) -> dict[str, dict[str, Any]]:
    now = datetime.now(timezone.utc)
    hb = db.get(WorkerHeartbeat, 1)
    hb_age = int((now - hb.last_heartbeat_at).total_seconds()) if hb else 999
    worker_stale = state.worker_unavailable or hb_age > 30

    db_status = "unhealthy" if state.db_unavailable else "healthy"
    api_status = (
        "unhealthy"
        if (state.api_unavailable or state.db_unavailable)
        else ("degraded" if (state.latency_ms > 0 or (state.synthetic_cpu_percent or 0) >= 85) else "healthy")
    )
    sf_status = (
        "unhealthy"
        if state.storefront_unavailable
        else ("degraded" if (state.api_unavailable or state.db_unavailable or state.latency_ms > 0) else "healthy")
    )
    worker_status = "unhealthy" if (worker_stale or state.db_unavailable) else "healthy"

    return {
        "nova-storefront": {
            "health_status": sf_status,
            "latency_ms": state.latency_ms if sf_status != "unhealthy" else 0,
            "http_status": 503 if sf_status == "unhealthy" else 200,
        },
        "nova-api": {
            "health_status": api_status,
            "latency_ms": state.latency_ms,
            "http_status": 503 if api_status == "unhealthy" else 200,
            "synthetic_cpu_percent": state.synthetic_cpu_percent,
            "synthetic_memory_percent": state.synthetic_memory_percent,
        },
        "nova-postgres": {
            "health_status": db_status,
            "connectivity": not state.db_unavailable,
        },
        "nova-worker": {
            "health_status": worker_status,
            "heartbeat_age_seconds": hb_age,
            "worker_unavailable": state.worker_unavailable,
        },
    }


@app.get("/manifest")
def get_manifest(_scope: str = Depends(require_monitoring_scope), db: Session = Depends(get_db)):
    state = _get_state(db)
    statuses = _compute_service_statuses(db, state)
    return {
        "contract_version": "v1",
        "application_name": "NOVA STORE",
        "environment_type": "demonstration",
        "sandbox_verified": True,
        "simulator_enabled": True,
        "capabilities": {
            "service_discovery": True,
            "dependency_discovery": True,
            "health": True,
            "metrics": True,
            "logs": True,
            "webhooks": True,
            "heartbeats": True,
            "simulator": True,
            "app_restart": True,
            "api_restart": True,
            "db_pool_reset": True,
            "worker_restart": True,
            "recovery_actions": [
                "app_restart",
                "api_restart",
                "db_pool_reset",
                "worker_restart",
            ],
        },
        "services": [
            {
                "service_key": "nova-storefront",
                "name": "NOVA Storefront",
                "service_type": "application",
                "criticality": "high",
                "health_status": statuses["nova-storefront"]["health_status"],
                "health_endpoint": "/health/nova-storefront",
                "supported_recovery": ["restart_application_service", "rollback_application_service"],
            },
            {
                "service_key": "nova-api",
                "name": "NOVA Application API",
                "service_type": "api",
                "criticality": "critical",
                "health_status": statuses["nova-api"]["health_status"],
                "health_endpoint": "/health/nova-api",
                "supported_recovery": ["restart_api_service", "rollback_api_service"],
            },
            {
                "service_key": "nova-postgres",
                "name": "NOVA PostgreSQL Database",
                "service_type": "database",
                "criticality": "critical",
                "health_status": statuses["nova-postgres"]["health_status"],
                "health_endpoint": "/health/nova-postgres",
                "supported_recovery": ["reset_db_connection_pool"],
            },
            {
                "service_key": "nova-worker",
                "name": "NOVA Order Processing Worker",
                "service_type": "worker",
                "criticality": "medium",
                "health_status": statuses["nova-worker"]["health_status"],
                "health_endpoint": "/health/nova-worker",
                "supported_recovery": ["restart_worker_process"],
            },
        ],
        "dependencies": [
            {"service_key": "nova-storefront", "depends_on_service_key": "nova-api", "dependency_type": "hard"},
            {"service_key": "nova-api", "depends_on_service_key": "nova-postgres", "dependency_type": "hard"},
            {"service_key": "nova-worker", "depends_on_service_key": "nova-postgres", "dependency_type": "hard"},
            {"service_key": "nova-storefront", "depends_on_service_key": "nova-worker", "dependency_type": "soft"},
        ],
    }


@app.get("/health/{service_key}")
def get_service_health(
    service_key: str,
    _scope: str = Depends(require_monitoring_scope),
    db: Session = Depends(get_db),
):
    state = _get_state(db)
    statuses = _compute_service_statuses(db, state)
    if service_key not in statuses:
        raise HTTPException(status_code=404, detail=f"Unknown service '{service_key}'")
    info = statuses[service_key]
    code = 503 if info["health_status"] == "unhealthy" else 200
    return JSONResponse(status_code=code, content={"service_key": service_key, "status": info["health_status"], **info})


@app.get("/observations")
def get_observations(_scope: str = Depends(require_monitoring_scope), db: Session = Depends(get_db)):
    state = _get_state(db)
    statuses = _compute_service_statuses(db, state)
    counters = db.get(TelemetryCounters, 1)
    pending_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "pending_processing")) or 0)
    processed_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "processed")) or 0)

    observations = []
    for svc_key, info in statuses.items():
        metrics = [
            {
                "metric_name": "service_availability",
                "value": 0.0 if info["health_status"] == "unhealthy" else 1.0,
                "unit": "ratio",
                "synthetic_sandbox_telemetry": False,
            }
        ]
        if svc_key == "nova-api":
            if state.latency_ms > 0:
                metrics.append(
                    {
                        "metric_name": "response_latency",
                        "value": float(state.latency_ms),
                        "unit": "ms",
                        "synthetic_sandbox_telemetry": True,
                    }
                )
            if state.synthetic_cpu_percent is not None:
                metrics.append(
                    {
                        "metric_name": "cpu_utilization",
                        "value": float(state.synthetic_cpu_percent),
                        "unit": "percent",
                        "synthetic_sandbox_telemetry": True,
                    }
                )
            if state.synthetic_memory_percent is not None:
                metrics.append(
                    {
                        "metric_name": "memory_utilization",
                        "value": float(state.synthetic_memory_percent),
                        "unit": "percent",
                        "synthetic_sandbox_telemetry": True,
                    }
                )
            if counters:
                metrics.append(
                    {
                        "metric_name": "application_error_count",
                        "value": float(counters.failed_requests),
                        "unit": "count",
                        "synthetic_sandbox_telemetry": False,
                    }
                )
        if svc_key == "nova-worker":
            metrics.append(
                {
                    "metric_name": "pending_orders",
                    "value": float(pending_orders),
                    "unit": "count",
                    "synthetic_sandbox_telemetry": False,
                }
            )
            metrics.append(
                {
                    "metric_name": "processed_orders",
                    "value": float(processed_orders),
                    "unit": "count",
                    "synthetic_sandbox_telemetry": False,
                }
            )

        observations.append(
            {
                "service_key": svc_key,
                "health_status": info["health_status"],
                "latency_ms": info.get("latency_ms", 0),
                "details": info,
                "metrics": metrics,
            }
        )

    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "observations": observations,
    }


class RecoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_key: str
    service_key: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    execution_id: str
    idempotency_key: str


_ALLOWED_ACTIONS = {
    "restart_application_service": "nova-storefront",
    "rollback_application_service": "nova-storefront",
    "restart_api_service": "nova-api",
    "rollback_api_service": "nova-api",
    "reset_db_connection_pool": "nova-postgres",
    "restart_worker_process": "nova-worker",
}


@app.post("/recover")
def execute_sandbox_recovery(
    payload: RecoverRequest,
    _scope: str = Depends(require_recovery_scope),
    db: Session = Depends(get_db),
):
    expected_svc = _ALLOWED_ACTIONS.get(payload.action_key)
    if expected_svc is None:
        raise HTTPException(
            status_code=422,
            detail={"code": "UNREGISTERED_ACTION", "message": f"Action '{payload.action_key}' is not permitted"},
        )
    if payload.service_key != expected_svc:
        raise HTTPException(
            status_code=422,
            detail={"code": "SERVICE_MISMATCH", "message": f"Action '{payload.action_key}' only targets '{expected_svc}'"},
        )

    existing = db.scalar(
        select(RecoveryOperationRecord).where(RecoveryOperationRecord.idempotency_key == payload.idempotency_key)
    )
    if existing is not None:
        return {
            "data": {
                "operation_id": str(existing.id),
                "status": existing.status,
                "replayed": True,
                "pre_action_state": existing.pre_action_state,
                "post_action_state": existing.post_action_state,
                "message": existing.message,
            }
        }

    state = _get_state(db)
    pre_state = {
        "storefront_unavailable": state.storefront_unavailable,
        "api_unavailable": state.api_unavailable,
        "db_unavailable": state.db_unavailable,
        "worker_unavailable": state.worker_unavailable,
        "latency_ms": state.latency_ms,
        "synthetic_cpu_percent": state.synthetic_cpu_percent,
    }

    if payload.action_key in {"rollback_application_service", "rollback_api_service"}:
        if payload.service_key == "nova-storefront":
            state.storefront_unavailable = bool(payload.parameters.get("restore_unavailable", False))
        else:
            state.api_unavailable = bool(payload.parameters.get("restore_unavailable", False))
        msg = f"Sandbox rollback '{payload.action_key}' executed for {payload.service_key}."
    elif state.false_recovery_mode:
        msg = f"Action '{payload.action_key}' reported completion (false_recovery_mode active)."
    else:
        if payload.action_key == "restart_application_service":
            state.storefront_unavailable = False
        elif payload.action_key == "restart_api_service":
            state.api_unavailable = False
            state.latency_ms = 0
            state.synthetic_cpu_percent = None
            state.synthetic_memory_percent = None
        elif payload.action_key == "reset_db_connection_pool":
            state.db_unavailable = False
        elif payload.action_key == "restart_worker_process":
            state.worker_unavailable = False
            hb = db.get(WorkerHeartbeat, 1)
            if hb:
                hb.status = "healthy"
                hb.last_heartbeat_at = datetime.now(timezone.utc)
        if not state.partial_recovery_mode and not any(
            [state.storefront_unavailable, state.api_unavailable, state.db_unavailable, state.worker_unavailable]
        ):
            state.active_scenario = None
        msg = f"Sandbox recovery '{payload.action_key}' completed for {payload.service_key}."

    post_state = {
        "storefront_unavailable": state.storefront_unavailable,
        "api_unavailable": state.api_unavailable,
        "db_unavailable": state.db_unavailable,
        "worker_unavailable": state.worker_unavailable,
        "latency_ms": state.latency_ms,
        "synthetic_cpu_percent": state.synthetic_cpu_percent,
    }
    rec = RecoveryOperationRecord(
        idempotency_key=payload.idempotency_key,
        execution_id=payload.execution_id,
        action_key=payload.action_key,
        service_key=payload.service_key,
        status="succeeded",
        pre_action_state=pre_state,
        post_action_state=post_state,
        message=msg,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    return {
        "data": {
            "operation_id": str(rec.id),
            "status": rec.status,
            "replayed": False,
            "pre_action_state": pre_state,
            "post_action_state": post_state,
            "message": msg,
        }
    }


@app.get("/recover/status/{idempotency_key}")
def get_recovery_status(
    idempotency_key: str,
    _scope: str = Depends(require_recovery_scope),
    db: Session = Depends(get_db),
):
    rec = db.scalar(select(RecoveryOperationRecord).where(RecoveryOperationRecord.idempotency_key == idempotency_key))
    if rec is None:
        raise HTTPException(status_code=404, detail="Recovery operation not found")
    return {
        "data": {
            "operation_id": str(rec.id),
            "status": rec.status,
            "pre_action_state": rec.pre_action_state,
            "post_action_state": rec.post_action_state,
            "message": rec.message,
        }
    }


@app.post("/rollback")
def execute_sandbox_rollback(
    payload: RecoverRequest,
    _scope: str = Depends(require_recovery_scope),
    db: Session = Depends(get_db),
):
    return execute_sandbox_recovery(payload, _scope=_scope, db=db)


class ActivateScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: Literal[
        "storefront_unavailable",
        "api_unavailable",
        "db_unavailable",
        "worker_unavailable",
        "synthetic_resource_pressure",
        "performance_degradation",
        "cascading_dependency_degradation",
        "false_recovery",
        "partial_recovery",
        "recurring_incident",
    ]
    duration_seconds: int = Field(default=300, ge=30, le=900)


@app.get("/simulator/scenarios")
def list_scenarios(_scope: str = Depends(require_simulator_scope)):
    return {"scenarios": [{"id": k, **v} for k, v in SCENARIO_CATALOG.items()]}


@app.get("/simulator/status")
def simulator_status(_scope: str = Depends(require_simulator_scope), db: Session = Depends(get_db)):
    state = _get_state(db)
    statuses = _compute_service_statuses(db, state)
    return {
        "active_scenario": state.active_scenario,
        "scenario_started_at": state.scenario_started_at.isoformat() if state.scenario_started_at else None,
        "scenario_expires_at": state.scenario_expires_at.isoformat() if state.scenario_expires_at else None,
        "services": statuses,
    }


@app.post("/simulator/activate")
def activate_scenario(
    payload: ActivateScenarioRequest,
    _scope: str = Depends(require_simulator_scope),
    db: Session = Depends(get_db),
):
    state = _get_state(db)
    now = datetime.now(timezone.utc)
    state.storefront_unavailable = False
    state.api_unavailable = False
    state.db_unavailable = False
    state.worker_unavailable = False
    state.latency_ms = 0
    state.synthetic_cpu_percent = None
    state.synthetic_memory_percent = None
    state.false_recovery_mode = False
    state.partial_recovery_mode = False

    sid = payload.scenario_id
    state.active_scenario = sid
    state.scenario_started_at = now
    state.scenario_expires_at = now + timedelta(seconds=payload.duration_seconds)

    webhook_svc = SCENARIO_CATALOG[sid]["affected_service"]
    webhook_type = "service_unavailable"
    severity = "high"
    msg = f"Observed condition in {webhook_svc}: {SCENARIO_CATALOG[sid]['expected_symptoms']}"
    metrics_payload: list[dict[str, Any]] = []

    if sid == "storefront_unavailable":
        state.storefront_unavailable = True
        severity = "critical"
    elif sid in {"api_unavailable", "recurring_incident"}:
        state.api_unavailable = True
        severity = "critical"
    elif sid in {"db_unavailable", "cascading_dependency_degradation"}:
        state.db_unavailable = True
        webhook_type = "database_connectivity_error"
        severity = "critical"
    elif sid == "worker_unavailable":
        state.worker_unavailable = True
        webhook_type = "service_unavailable"
        severity = "high"
    elif sid == "synthetic_resource_pressure":
        state.synthetic_cpu_percent = 92.4
        state.synthetic_memory_percent = 94.1
        webhook_type = "resource_threshold_exceeded"
        severity = "high"
        metrics_payload = [
            {"metric_name": "cpu_utilization", "value": 92.4, "unit": "percent"},
            {"metric_name": "memory_utilization", "value": 94.1, "unit": "percent"},
        ]
    elif sid == "performance_degradation":
        state.latency_ms = 2200
        webhook_type = "service_degraded"
        severity = "medium"
        metrics_payload = [{"metric_name": "response_latency", "value": 2200.0, "unit": "ms"}]
    elif sid == "false_recovery":
        state.api_unavailable = True
        state.false_recovery_mode = True
        severity = "critical"
    elif sid == "partial_recovery":
        state.api_unavailable = True
        state.db_unavailable = True
        state.partial_recovery_mode = True
        severity = "critical"

    db.commit()

    event_id = f"nova-{sid}-{uuid.uuid4().hex[:10]}"
    delivery = deliver_obsidian_webhook(
        db,
        service_key=webhook_svc,
        event_type=webhook_type,
        severity=severity,
        message=msg,
        details={"observed_http_status": 503 if severity == "critical" else 200, "sandbox": True},
        metrics=metrics_payload,
        event_id=event_id,
    )
    deliver_obsidian_log(
        service_key=webhook_svc,
        level="ERROR" if severity in {"high", "critical"} else "WARNING",
        component="nova_runtime",
        message=msg,
        error_code=webhook_type.upper(),
    )

    return {
        "activated": True,
        "scenario_id": sid,
        "scenario_started_at": state.scenario_started_at.isoformat(),
        "scenario_expires_at": state.scenario_expires_at.isoformat(),
        "webhook_delivery": delivery,
    }


@app.post("/simulator/reset")
def reset_simulator(_scope: str = Depends(require_simulator_scope), db: Session = Depends(get_db)):
    state = _get_state(db)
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
    return {"reset": True, "reset_at": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    import uvicorn

    s = get_nova_settings()
    uvicorn.run(app, host="127.0.0.1", port=s.nova_integration_port, reload=False)
