# OBSIDIAN AI — Security Architecture

- **Mandatory Authentication:** Direct development-session endpoints are permanently removed (`POST /api/v1/auth/dev-session` returns `404`/`405`; `is_dev_access_active()` always returns `False`). All UI routes (`/admin/*`, `/client/*`) and operational APIs require a valid HTTP-only session cookie (`obsidian_session`).
- **Session & CSRF Security:** Argon2id password hashing (`argon2-cffi`), HTTP-only `SameSite=Lax` cookies (`Secure=true` in production HTTPS), login rate limiting, and `X-CSRF-Token` validation on all state-changing requests.
- **Role-Based Access Control (RBAC):** Exactly two human roles: `PROJECT_ADMIN` (platform administration, global policies, client onboarding) and `CLIENT_ADMIN` (organization-scoped operations). `PROJECT_ADMIN` cannot bypass customer operational authorization.
- **Organization & Object-Level Isolation:** Every operational query and mutation (`incidents`, `services`, `connections`, `approvals`, `executions`, `verifications`, `analytics`, `reports`, `simulator`) enforces server-side organization ownership.
- **Operational Safety Gate:** Deterministic validation precedes any execution: `AI recommendation -> Deterministic Validation -> Safety Gate -> Human/Policy Authorization -> Controlled Execution -> Independent Verification`.
- **Scoped Credentials & Secret Redaction:** Monitoring, recovery, simulator, and webhook ingestion tokens are strictly separated, never returned in API responses or PDF/CSV exports, and CSV cells neutralize formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`).
