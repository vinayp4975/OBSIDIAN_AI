# Architectural Decisions Record (ADR)

## ADR-001: Standalone PostgreSQL over Supabase
- **Decision:** Use standalone PostgreSQL as the sole persistent data store.
- **Rationale:** Eliminates external BaaS coupling, keeps database credentials strictly on the backend, and ensures predictable local/hackathon deployment.

## ADR-002: Prisma ORM & Prisma Migrate
- **Decision:** Use Prisma ORM (`@prisma/client` + `prisma`) with version-controlled migrations.
- **Rationale:** Provides compile-time type safety, clean schema documentation, and reproducible migrations across developer environments.

## ADR-003: Full-Stack TypeScript (React + Express)
- **Decision:** Standardize on TypeScript strict mode across both `frontend` and `backend`.
- **Rationale:** Shared mental model, early compile-time error detection, and clean API contract alignment.

## ADR-004: Modular Monolith Architecture
- **Decision:** Organize `backend/` and `frontend/` in a lightweight npm workspace rather than microservices.
- **Rationale:** Maximizes hackathon velocity and reliability while preserving clean module boundaries (`integrations/ai`, `integrations/target-system`).

## ADR-005: Independent Future Demo IT Environment
- **Decision:** Keep the future Demo IT Environment completely separate (own lifecycle and database) and defer its creation.
- **Rationale:** Ensures target-system failures or chaos scenarios cannot crash or corrupt OBSIDIAN AI itself.

## ADR-006: Deterministic Backend Safety Control
- **Decision:** Keep all safety-critical authorization and runbook execution gates in deterministic backend policies rather than AI prompts.
- **Rationale:** Guarantees explainable, auditable, and bounded autonomous behavior.
