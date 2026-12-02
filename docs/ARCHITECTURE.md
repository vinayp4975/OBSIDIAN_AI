# OBSIDIAN AI — System Architecture

## 1. Architectural Style

OBSIDIAN AI is structured as a **modular monolith** using an npm workspace (`frontend/` and `backend/`) backed by a single standalone **PostgreSQL** database via **Prisma ORM**.

This avoids premature microservice overhead while maintaining strict module boundaries so future engines (monitoring, AI investigation, policy gate, runbook execution, verification, audit) can evolve independently.

## 2. Frontend Architecture (`frontend/`)

- **Framework:** React 19 + TypeScript + Vite
- **Styling:** Tailwind CSS v4 + centralized CSS design tokens (`src/styles/tokens.css`)
- **Routing:** React Router v7 with seven top-level operational routes:
  - `/` (`Overview`)
  - `/incidents` (`Incidents`)
  - `/investigation` (`AI Investigation`)
  - `/runbooks` (`Runbooks & Recovery`)
  - `/failure-simulator` (`Failure Simulator`)
  - `/agent-control` (`Agent Control Center`)
  - `/audit` (`Audit & Analytics`)
- **API Integration:** Centralized `apiGet` client (`src/services/apiClient.ts`) with `AbortController` timeouts, structured error envelopes (`ApiClientError`), and live status polling (`useSystemStatus`).

## 3. Backend Architecture (`backend/`)

- **Runtime:** Node.js + Express + TypeScript (strict mode)
- **Separation of Concerns:** `src/app.ts` exports `createApp()` for testability and reuse; `src/server.ts` handles HTTP server binding and graceful `SIGINT`/`SIGTERM` shutdown.
- **Security & Validation:** `helmet` security headers, configurable CORS (`FRONTEND_ORIGIN`), 1 MB JSON body limit, `x-powered-by` disabled, Zod environment & request validation, and sanitized error responses.
- **Future Module Boundaries:**
  - `src/integrations/ai/` — Provider-independent `AiProviderAdapter` interface.
  - `src/integrations/target-system/` — `TargetSystemAdapter` interface for the future independent Demo IT Environment.

## 4. PostgreSQL Database Architecture

- **Engine:** Standalone PostgreSQL (`obsidian_ai` database).
- **ORM:** Prisma Client (`src/database/prisma.ts`) with singleton lifecycle and graceful disconnect.
- **Resilience:** If `DATABASE_URL` is unconfigured or PostgreSQL is unreachable, the backend process still boots and accurately reports `unconfigured` or `unhealthy` on `/api/ready` and `/api/v1/system/status`.

## 5. Planned AI & Operational Safety Principles

1. **AI Advisory Only:** Future AI integrations (Gemini / OpenAI) will produce structured investigation outputs (classification, probable root cause, confidence, recommended strategies).
2. **Deterministic Safety Gate:** All authorization, blast-radius thresholds, and execution approvals are enforced deterministically in backend policy code—never delegated to LLM output.
3. **Target Environment Isolation:** The future Demo IT Environment will run as a separate service with its own database. Failures in the target environment must never degrade OBSIDIAN AI's availability.
