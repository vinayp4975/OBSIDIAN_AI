# OBSIDIAN AI — Jury Demonstration Workflow (Two Independent Applications)

This repeatable workflow demonstrates **OBSIDIAN AI** (`http://localhost:5173`) autonomously monitoring, investigating, recovering, and independently verifying **NOVA STORE** (`http://localhost:5174`).

## 1. Pre-Demo Startup

1. Ensure PostgreSQL 18 is running: `npm run db:status` (or `npm run db:start`).
2. Start **OBSIDIAN AI** (`:5173` frontend, `:5000` backend) from `E:\OBSIDIAN AI\`:
   ```bash
   npm run dev
   ```
3. Start **NOVA STORE** (`:5174` storefront, `:8000` API, `:8001` integration, worker) from `E:\DEMO TEST - [NOVA STORE]\`:
   ```bash
   npm run dev
   ```

## 2. Two-Window Live Setup

- **Window 1 (Customer Application):** Open `http://localhost:5174` (**NOVA STORE**). Browse the 16 seeded products, add an item to the bag, and place a demo order. Show the order transitioning `pending_processing -> processed` in **Demo Orders**.
- **Window 2 (OBSIDIAN Client Admin):** Open `http://localhost:5173/client`.
  - In **My Infrastructure → Connect Infrastructure → Advanced Connect**, connect `http://127.0.0.1:8001` with `Environment Type = Demonstration Sandbox` and the scoped monitoring, recovery, and simulator tokens from `E:\DEMO TEST - [NOVA STORE]\.env` (or run `npm run bootstrap:obsidian` in NOVA STORE).
  - Show the 4 discovered services (`nova-storefront`, `nova-api`, `nova-postgres`, `nova-worker`) and dependency graph in **Overview** and **My Infrastructure**.

## 3. Closed-Loop Incident Lifecycle

1. **Inject Controlled Failure:** In OBSIDIAN **Failure Simulator** (`/client/failure-simulator`), activate **Scenario B: Application API Unavailable**.
2. **Customer Impact (Window 1):** Refresh NOVA STORE (`http://localhost:5174`) — product loading genuinely fails with HTTP 503.
3. **Automatic Detection & Notification (Window 2):** OBSIDIAN detects the outage via webhook + continuous `ClientApiCollector` polling without manual incident creation, deduplicates signals into a single incident, and emits a notification.
4. **Investigation & Planning:** Open **AI Investigation** and **Runbooks & Recovery** to inspect evidence, blast radius, What-If simulation, and Safety Gate readiness.
5. **Assisted Approval & Controlled Execution:** Switch **Agent Control** to `Assisted`, approve the `api-service-recovery` plan in **Approvals**, and observe execution in **Runbooks & Recovery → Execution Timeline**.
6. **Independent Verification (Stage 8):** Watch the **Verification** tab collect 3 distinct healthy observations before marking the incident `resolved`.
7. **Restored Storefront (Window 1):** Refresh NOVA STORE (`http://localhost:5174`) and confirm the catalogue loads normally again.
8. **False Recovery / Reset:** Optionally demonstrate **Scenario H (False Recovery)** to show OBSIDIAN blocking premature resolution, then click **Reset Demonstration** to restore baseline while preserving OBSIDIAN audit history.


## Stage 10 — Business Impact & Executive Reporting Demo Step
1. Open Client Admin **Reports & Analytics** (`/client/reports`).
2. Review **Overview** KPIs (MTTD, MTTA, Verified MTTR, Verified Automation Success Rate, Sampled Observed Availability).
3. In **Business Impact**, map NOVA STORE services to business functions and optionally configure a Sandbox Demo Cost Model (`is_demo_estimate: true`).
4. In **Reports**, preview the 27-section Incident Resolution Report, inspect the chronological Incident Audit Timeline, and download a genuine **PDF** or **CSV** export.


## Stage 11 — Verified Startup & Jury Demo Prerequisites
1. Ensure PostgreSQL 18 is running persistently: `npm run db:start` (verified detached via `Win32_Process.Create`).
2. Start OBSIDIAN AI (`npm run dev` -> `:5173`, `:5000`) and NOVA STORE (`npm run demo:dev` -> `:5174`, `:8000`, `:8001`, worker).
3. Bootstrap connection if not already connected: `cd "E:\DEMO TEST - [NOVA STORE]" && npm run bootstrap:obsidian`.
4. Note: Keep `trust_env=False` on local integration clients (already configured in Stage 11) so Windows proxy variables do not interfere with `127.0.0.1` loopback calls.
