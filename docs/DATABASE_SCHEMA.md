# OBSIDIAN AI — Database Schema Design

## Current Migration Status (Stage 1A)

- **ORM:** Prisma ORM (`backend/prisma/schema.prisma`)
- **Provider:** PostgreSQL (`obsidian_ai`)
- **Foundation Entity Implemented:**
  - `SystemMetadata` (`system_metadata` table) — UUID primary key, unique `key`, `value`, `created_at`, `updated_at`. Used to verify Prisma client generation and schema migrations without prematurely locking in operational module schemas.

> Note: Operational entities below are architecturally planned and will be migrated incrementally in their respective development stages.

## Planned Operational Entities (16 Core Entities)

1. **`Service`** — Registered services from the target IT environment (UUID, name, type, criticality, status).
2. **`ServiceDependency`** — Directed dependency graph edges (`upstreamServiceId` -> `downstreamServiceId`, dependency type).
3. **`Incident`** — Detected operational incidents (title, severity, priority score, status, affected service FK, timestamps).
4. **`IncidentEvent`** — Chronological state transitions and timeline events linked to an `Incident`.
5. **`Evidence`** — Logs, metrics, and health snapshots attached to an `Incident` for triage.
6. **`Investigation`** — Structured AI & deterministic root-cause analysis linked to an `Incident`.
7. **`Runbook`** — Approved remediation playbooks with risk level and target service type.
8. **`RunbookStep`** — Ordered deterministic steps belonging to a `Runbook`.
9. **`RecoveryPlan`** — Candidate recovery plan linking an `Incident` and `Investigation` to a `Runbook`.
10. **`AgentPolicy`** — Deterministic safety rules governing autonomy level, blast radius limits, and approval requirements.
11. **`Approval`** — Human-in-the-loop approval or rejection records for gated `RecoveryPlan`s.
12. **`Execution`** — Runtime execution record of an approved `RecoveryPlan`.
13. **`ExecutionStep`** — Step-by-step execution status, output summary, and duration for an `Execution`.
14. **`HealthCheck`** — Post-recovery or periodic service health probe definitions and results.
15. **`VerificationResult`** — Outcome of post-execution recovery verification linked to an `Execution`.
16. **`AuditEvent`** — Immutable audit log capturing actor, action, target entity, policy decision, and timestamp.
