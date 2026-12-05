"""Automated tests for NOVA STORE Production Incident Simulation Control Center."""

import sys
from pathlib import Path
from fastapi.testclient import TestClient

_DEMO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DEMO_ROOT / "backend"))

from app.control_center import SCENARIO_DEFINITIONS, shutdown_cleanup  # noqa: E402
from app.main import app as nova_api_app  # noqa: E402


def test_control_center_auth_and_unauthorized_rejection():
    shutdown_cleanup()
    client = TestClient(nova_api_app)

    # Unauthorized without operator token
    assert client.get("/api/control-center/overview").status_code == 401
    assert client.get("/api/control-center/scenarios").status_code == 401
    assert client.post("/api/control-center/scenarios/product_catalogue_failure/activate").status_code == 401

    # Invalid passcode rejected
    bad_auth = client.post("/api/control-center/auth", json={"passcode": "wrong-passcode"})
    assert bad_auth.status_code == 401

    # Valid local operator passcode succeeds
    good_auth = client.post("/api/control-center/auth", json={"passcode": "nova-operator"})
    assert good_auth.status_code == 200
    token = good_auth.json()["operator_token"]
    hdr = {"X-Operator-Token": token}

    # Overview & 10 scenarios
    ov = client.get("/api/control-center/overview", headers=hdr)
    assert ov.status_code == 200
    assert len(ov.json()["services"]) == 6

    sc = client.get("/api/control-center/scenarios", headers=hdr)
    assert sc.status_code == 200
    assert len(sc.json()["scenarios"]) == len(SCENARIO_DEFINITIONS) == 10


def test_control_center_catalogue_failure_high_error_rate_and_history():
    shutdown_cleanup()
    client = TestClient(nova_api_app)
    token = client.post("/api/control-center/auth", json={"passcode": "nova-operator"}).json()["operator_token"]
    hdr = {"X-Operator-Token": token}

    # 1. Activate Product Catalogue Failure
    act = client.post("/api/control-center/scenarios/product_catalogue_failure/activate", json={"duration_seconds": 60}, headers=hdr)
    assert act.status_code == 200
    assert act.json()["lifecycle_status"] == "ACTIVE"

    # Duplicate / conflicting injection blocked with 409
    dup = client.post("/api/control-center/scenarios/product_catalogue_failure/activate", json={"duration_seconds": 60}, headers=hdr)
    assert dup.status_code == 409
    conflict = client.post("/api/control-center/scenarios/high_error_rate/activate", json={"duration_seconds": 60}, headers=hdr)
    assert conflict.status_code == 409

    # /api/products returns 503 while active
    prod_err = client.get("/api/products")
    assert prod_err.status_code == 503

    # Recover Product Catalogue Failure
    rec = client.post("/api/control-center/scenarios/product_catalogue_failure/recover", headers=hdr)
    assert rec.status_code == 200
    assert rec.json()["lifecycle_status"] == "RESOLVED"

    # /api/products works again
    assert client.get("/api/products").status_code == 200

    # 2. High Error Rate alternating 500s
    assert client.post("/api/control-center/scenarios/high_error_rate/activate", json={"duration_seconds": 60}, headers=hdr).status_code == 200
    statuses = [client.get("/api/products").status_code for _ in range(4)]
    assert 500 in statuses
    assert client.post("/api/control-center/scenarios/reset-all", headers=hdr).status_code == 200
    assert client.get("/api/products").status_code == 200

    # 3. History recorded
    hist = client.get("/api/control-center/history", headers=hdr)
    assert hist.status_code == 200
    assert len(hist.json()["items"]) >= 2
    assert all(item["is_simulated"] is True for item in hist.json()["items"])
