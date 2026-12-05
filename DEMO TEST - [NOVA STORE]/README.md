# NOVA STORE — Independent Customer Application

**NOVA STORE** is an independent minimalist e-commerce application (`E:\DEMO TEST - [NOVA STORE]\`) representing a customer organization monitored and recovered by **OBSIDIAN AI** via its hybrid integration architecture.

## 1. Project Structure

```text
E:\DEMO TEST - [NOVA STORE]\
  backend/        # FastAPI + SQLAlchemy Application API (:8000)
  frontend/       # React 19 + Vite + Tailwind CSS v4 Storefront (:5174)
  integration/    # Independent Client Integration API & Sandbox Simulator (:8001)
  worker/         # PostgreSQL-backed order-processing worker & heartbeat sender
  scripts/        # Database setup & optional OBSIDIAN Advanced Connect bootstrap
  tests/          # Independent NOVA STORE pytest suite
  package.json    # Standalone setup, dev, check, build, and test scripts
  requirements.txt
  .env.example
  .gitignore
```

## 2. Local Service Ports & Shared Database

| Component | Port | Notes |
|---|---:|---|
| **NOVA Storefront** | `5174` | React/Vite app + `/storefront-health` proxy |
| **NOVA Application API** | `8000` | Catalogue, cart, orders, store status, business metrics |
| **NOVA Integration Service** | `8001` | Discovery, observations, scoped recovery, sandbox simulator |
| **PostgreSQL (`nova_store`)** | `5433` | Isolated customer database on shared local PostgreSQL 18 server |

## 3. Standalone Startup & Verification Commands

Run from `E:\DEMO TEST - [NOVA STORE]\`:

1. **First-time setup (creates `.venv`, installs deps, initializes `nova_store` DB & seeds 16 products):**
   ```bash
   npm run setup
   ```
2. **Start all 4 NOVA STORE processes concurrently:**
   ```bash
   npm run dev
   ```
3. **Optional OBSIDIAN Advanced Connect bootstrap:**
   ```bash
   npm run bootstrap:obsidian
   ```
4. **Typecheck, compile-check, build, and run tests:**
   ```bash
   npm run check
   npm run build
   npm run test
   ```
5. **Shutdown:** Press `Ctrl+C` in the `npm run dev` terminal to stop the 4 NOVA STORE processes cleanly.

## 4. Scoped Credentials & Isolation

`E:\DEMO TEST - [NOVA STORE]\.env` configures three strictly separated bearer tokens (`NOVA_INTEGRATION_MONITORING_TOKEN`, `NOVA_INTEGRATION_RECOVERY_TOKEN`, `NOVA_SIMULATOR_TOKEN`). NOVA STORE runs independently of OBSIDIAN AI and remains usable for browsing and demo orders even when OBSIDIAN AI is stopped.


## Stage 12 — Authenticated Bootstrap & Login
- `DEV_ACCESS_ENABLED` is permanently disabled. Sign in at `http://localhost:5173/login` with provisioned `PROJECT_ADMIN` / `CLIENT_ADMIN` credentials.
- `E:\DEMO TEST - [NOVA STORE]\scripts\bootstrap_obsidian_connection.py` now authenticates via `POST /api/v1/auth/login` (`OBSIDIAN_CLIENT_EMAIL` / `OBSIDIAN_CLIENT_PASSWORD`).
