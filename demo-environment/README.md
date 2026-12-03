# NOVA STORE — Independent Customer Application (Stage 9)

**NOVA STORE** is an independent minimalist e-commerce application (`demo-environment/`) representing a customer organization monitored and recovered by **OBSIDIAN AI** via its hybrid integration architecture.

## 1. Architecture & Local Service Ports

| Component | Port | Directory | Purpose |
|---|---|---|---|
| **NOVA Storefront** | `5174` | `demo-environment/frontend/` | React 19 + Vite + Tailwind v4 minimalist storefront & `/storefront-health` proxy |
| **NOVA Application API** | `8000` | `demo-environment/backend/` | FastAPI + SQLAlchemy 2.0 e-commerce API (catalogue, orders, store status, business metrics) |
| **NOVA Integration Service** | `8001` | `demo-environment/integration/` | Independent FastAPI integration contract (`/manifest`, `/observations`, `/health/{svc}`, `/recover`, `/rollback`, `/simulator/*`) |
| **NOVA Order Worker** | — | `demo-environment/worker/` | Background order processor (`pending_processing` -> `processing` -> `processed`) + OBSIDIAN heartbeat sender |
| **Isolated Database** | `5433` | PostgreSQL DB `nova_store` | Isolated customer schema (`nova_products`, `nova_orders`, `nova_order_items`, `nova_worker_heartbeats`, `nova_sandbox_state`, `nova_recovery_operations`, `nova_telemetry_counters`, `nova_webhook_deliveries`) |

Both applications run independently: NOVA STORE remains usable for browsing and demo orders if OBSIDIAN AI is stopped, and OBSIDIAN AI remains operational if NOVA STORE is unavailable.

## 2. Startup Commands

1. **Initialize isolated `nova_store` DB, seed 16 products, and install frontend deps:**
   ```bash
   npm run demo:setup
   ```
2. **Start all 4 NOVA STORE processes concurrently:**
   ```bash
   npm run demo:dev
   ```
3. **Optional repeatable Advanced Connect bootstrap (via OBSIDIAN APIs):**
   ```bash
   backend\.venv\Scripts\python.exe demo-environment/scripts/bootstrap_obsidian_connection.py
   ```
4. **Verify NOVA STORE build & tests:**
   ```bash
   npm run demo:check
   npm run demo:test
   ```

## 3. Service Inventory & Dependency Graph

- **Services:** `nova-storefront` (`application`), `nova-api` (`api`), `nova-postgres` (`database`), `nova-worker` (`worker`)
- **Dependencies:**
  - `nova-storefront` → `nova-api` (`hard`)
  - `nova-api` → `nova-postgres` (`hard`)
  - `nova-worker` → `nova-postgres` (`hard`)
  - `nova-storefront` → `nova-worker` (`soft`)

## 4. Scoped Credentials & Security Boundaries

NOVA STORE enforces three strictly separated bearer tokens in `demo-environment/.env`:
- `NOVA_INTEGRATION_MONITORING_TOKEN`: `/manifest`, `/health/{service_key}`, `/observations` (rejected on `/recover`, `/rollback`, `/simulator/*`)
- `NOVA_INTEGRATION_RECOVERY_TOKEN`: `/recover`, `/recover/status/{idempotency_key}`, `/rollback` (rejected on `/manifest`, `/simulator/*`)
- `NOVA_SIMULATOR_TOKEN`: `/simulator/scenarios`, `/simulator/status`, `/simulator/activate`, `/simulator/reset`

## 5. Controlled Sandbox Scenarios (A–J) & Reset

Scenarios A–J (`storefront_unavailable`, `api_unavailable`, `db_unavailable`, `worker_unavailable`, `synthetic_resource_pressure`, `performance_degradation`, `cascading_dependency_degradation`, `false_recovery`, `partial_recovery`, `recurring_incident`) modify only NOVA STORE's isolated `nova_sandbox_state`. They never create OBSIDIAN incidents directly; OBSIDIAN detects them via `ClientApiCollector`, independent URL checks, webhooks, heartbeats, and structured logs.

`POST /simulator/reset` restores healthy NOVA STORE runtime state without deleting OBSIDIAN incident or audit history.

## 6. Known Limitations

- All products, customers, and orders are explicitly marked as synthetic demonstration data (`is_demo_data=True`).
- `synthetic_resource_pressure` (Scenario E) emits telemetry explicitly tagged `synthetic_sandbox_telemetry: true` without stressing host CPU/memory.
- Live interactive headless browser verification is pending browser subagent quota availability.
