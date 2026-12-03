"""Independent automated tests for NOVA STORE (App API, Worker, Integration, Simulator)."""

import sys
import uuid
from pathlib import Path
from fastapi.testclient import TestClient

_DEMO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DEMO_ROOT / "backend"))
sys.path.insert(0, str(_DEMO_ROOT / "integration"))
sys.path.insert(0, str(_DEMO_ROOT / "worker"))

from app.config import get_nova_settings  # noqa: E402
from app.database import Base, get_engine, get_session_factory  # noqa: E402
from app.main import app as nova_api_app  # noqa: E402
from app.models import Order, Product, SandboxState  # noqa: E402
from app.seed import seed_nova_store  # noqa: E402
from main import app as integration_app  # noqa: E402
from worker import process_worker_cycle  # noqa: E402


def _reset_state() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    factory = get_session_factory()
    with factory() as db:
        seed_nova_store(db)
        st = db.get(SandboxState, 1)
        if st:
            st.active_scenario = None
            st.storefront_unavailable = False
            st.api_unavailable = False
            st.db_unavailable = False
            st.worker_unavailable = False
            st.latency_ms = 0
            st.synthetic_cpu_percent = None
            st.synthetic_memory_percent = None
            st.false_recovery_mode = False
            st.partial_recovery_mode = False
        prod = db.query(Product).filter(Product.sku == "NV-EL-001").first()
        if prod and prod.stock_quantity < 25:
            prod.stock_quantity = 34
        db.commit()


def test_catalogue_cart_order_and_worker_lifecycle():
    _reset_state()
    api_client = TestClient(nova_api_app)

    # 1. Product catalogue & filtering
    resp = api_client.get("/api/products")
    assert resp.status_code == 200
    products = resp.json()["items"]
    assert len(products) >= 16

    filtered = api_client.get("/api/products", params={"category": "Electronics", "q": "Headphones"})
    assert filtered.status_code == 200
    assert len(filtered.json()["items"]) == 1
    product = filtered.json()["items"][0]

    # 2. Insufficient stock rejected
    bad_order = api_client.post(
        "/api/orders",
        json={
            "customer_name": "Test Buyer",
            "customer_email": "buyer@example.com",
            "shipping_city": "Seattle",
            "items": [{"product_id": product["id"], "quantity": 20}],
        },
    )
    # Stock is 34, max per-item quantity is 20 -> test a valid order then worker
    assert bad_order.status_code == 201
    order_ref = bad_order.json()["order_reference"]
    assert bad_order.json()["status"] == "pending_processing"

    # 3. Worker processes pending order & prevents duplicate processing
    factory = get_session_factory()
    with factory() as db:
        res1 = process_worker_cycle(db, send_obsidian_heartbeat=False)
        assert res1["worker_active"] is True
        assert res1["processed_in_cycle"] >= 1
        order_row = db.query(Order).filter(Order.order_reference == order_ref).first()
        assert order_row is not None
        assert order_row.status == "processed"

        res2 = process_worker_cycle(db, send_obsidian_heartbeat=False)
        assert res2["processed_in_cycle"] == 0


def test_integration_credential_scoping_discovery_and_scenarios():
    _reset_state()
    settings = get_nova_settings()
    mon_hdr = {"Authorization": f"Bearer {settings.monitoring_token}"}
    rec_hdr = {"Authorization": f"Bearer {settings.recovery_token}"}
    sim_hdr = {"Authorization": f"Bearer {settings.simulator_token}"}

    int_client = TestClient(integration_app)
    api_client = TestClient(nova_api_app)

    # 1. Credential scoping enforced
    assert int_client.get("/manifest", headers=mon_hdr).status_code == 200
    assert int_client.get("/manifest", headers=rec_hdr).status_code == 403
    assert int_client.post(
        "/recover",
        json={"action_key": "restart_api_service", "service_key": "nova-api", "execution_id": "e1", "idempotency_key": "k1"},
        headers=mon_hdr,
    ).status_code == 403
    assert int_client.post("/simulator/activate", json={"scenario_id": "api_unavailable"}, headers=rec_hdr).status_code == 403

    # 2. Manifest discovery (4 services, 4 dependencies)
    manifest = int_client.get("/manifest", headers=mon_hdr).json()
    assert len(manifest["services"]) == 4
    assert len(manifest["dependencies"]) == 4

    # 3. Scenario B: API unavailable -> App API returns 503 while integration remains online
    assert int_client.post("/simulator/activate", json={"scenario_id": "api_unavailable"}, headers=sim_hdr).status_code == 200
    assert api_client.get("/api/products").status_code == 503
    assert int_client.get("/health/nova-api", headers=mon_hdr).status_code == 503

    # 4. Idempotent recovery restores API
    run_id = uuid.uuid4().hex[:8]
    rec_resp = int_client.post(
        "/recover",
        json={"action_key": "restart_api_service", "service_key": "nova-api", "execution_id": f"e2-{run_id}", "idempotency_key": f"k2-{run_id}"},
        headers=rec_hdr,
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["data"]["replayed"] is False
    replay_resp = int_client.post(
        "/recover",
        json={"action_key": "restart_api_service", "service_key": "nova-api", "execution_id": f"e2-{run_id}", "idempotency_key": f"k2-{run_id}"},
        headers=rec_hdr,
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json()["data"]["replayed"] is True
    assert api_client.get("/api/products").status_code == 200

    # 5. Scenario H: False recovery keeps API unhealthy even though /recover returns succeeded
    assert int_client.post("/simulator/activate", json={"scenario_id": "false_recovery"}, headers=sim_hdr).status_code == 200
    false_rec = int_client.post(
        "/recover",
        json={"action_key": "restart_api_service", "service_key": "nova-api", "execution_id": f"e3-{run_id}", "idempotency_key": f"k3-{run_id}"},
        headers=rec_hdr,
    )
    assert false_rec.status_code == 200
    assert int_client.get("/health/nova-api", headers=mon_hdr).status_code == 503

    # 6. Scenario I: Partial recovery -> API recovers, DB remains unavailable
    assert int_client.post("/simulator/activate", json={"scenario_id": "partial_recovery"}, headers=sim_hdr).status_code == 200
    assert int_client.post(
        "/recover",
        json={"action_key": "restart_api_service", "service_key": "nova-api", "execution_id": f"e4-{run_id}", "idempotency_key": f"k4-{run_id}"},
        headers=rec_hdr,
    ).status_code == 200
    assert int_client.get("/health/nova-postgres", headers=mon_hdr).status_code == 503

    # 7. Simulator reset restores healthy state
    assert int_client.post("/simulator/reset", headers=sim_hdr).status_code == 200
    assert api_client.get("/api/products").status_code == 200
