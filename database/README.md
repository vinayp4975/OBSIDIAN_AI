# OBSIDIAN AI — Database Management

This directory centralizes database migrations, seed placeholders, Alembic configuration, and PostgreSQL lifecycle scripts for OBSIDIAN AI.

## Structure

- `data/` — Physical PostgreSQL 18 cluster storage (gitignored, port `5433`).
- `backups/` — Logical `pg_dump -F c` backups (gitignored).
- `logs/` — PostgreSQL startup & runtime logs (gitignored).
- `migrations/` — Alembic migration environment and versioned schema revisions (`0001_initial_foundation`, `0002_core_operational_schema`).
- `seeds/` — Optional idempotent development seed scripts (`dev_seed.py`).
- `scripts/` — Configurable PowerShell scripts (`start-postgres.ps1`, `stop-postgres.ps1`, `status-postgres.ps1`, `backup-postgres.ps1`) using project-relative paths.
- `alembic.ini` — Alembic configuration pointing to `migrations/` and `backend/app` models.

## Commands (from repository root)

- `npm run db:start` — Start the dedicated PostgreSQL 18 instance.
- `npm run db:stop` — Safely stop the dedicated PostgreSQL 18 instance (`-m fast`).
- `npm run db:status` — Check PostgreSQL status.
- `npm run db:backup` — Create a compressed logical backup via `pg_dump -F c`.
- `npm run db:migrate` — Run `alembic -c database/alembic.ini upgrade head`.
- `npm run db:revision` — Generate a new Alembic revision.
