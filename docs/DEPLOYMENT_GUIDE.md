# OBSIDIAN AI — Deployment Guide

## 1. Architecture Overview
- **Frontend:** React + Vite SPA (`frontend/dist/` after `npm run build`), served via Nginx/Caddy or static host behind HTTPS.
- **Backend:** FastAPI + Uvicorn (`backend/app/main.py`) with embedded monitoring & investigation schedulers (single worker process recommended unless externalized).
- **Database:** PostgreSQL 18 on port `5433` (`obsidian_ai` database; isolated `nova_store` database for the independent NOVA STORE sandbox).

## 2. Production-Ready Configuration
1. Copy `backend/.env.example` to `backend/.env`.
2. Set:
   - `APP_ENV=production`
   - `DEV_ACCESS_ENABLED=false` (enforced regardless; rejected if `true` in production)
   - `SESSION_COOKIE_SECURE=true` (requires HTTPS termination at reverse proxy)
   - `FRONTEND_ORIGIN=https://your-domain.example`
   - `MONITORING_ALLOWED_HOSTS=<explicit-approved-hosts>`
   - `INTEGRATION_ENCRYPTION_KEY=<strong-random-key>`
3. Do **not** publicly expose NOVA STORE's simulator (`:8001/simulator/*`) or recovery endpoints.

## 3. Database Migration & Backup
- Apply migrations: `npm run db:migrate` (`alembic -c database/alembic.ini upgrade head` -> `0012_business_impact_analytics_reporting`).
- Logical backup: `npm run db:backup` (writes `.dump` to `database/backups/`).
- Restore into an isolated DB: `pg_restore -h 127.0.0.1 -p 5433 -U obsidian_user -d <target_db> <backup.dump>`.

## 4. Service Startup Order & Health Checks
1. PostgreSQL 18 (`npm run db:start` / `npm run db:status`).
2. OBSIDIAN Backend (`uvicorn app.main:app --host 127.0.0.1 --port 5000`).
3. OBSIDIAN Frontend (`npm run build` -> serve `frontend/dist/`).
4. Health check: `GET /api/v1/system/status` (`200 OK`) and `npm run readiness:check`.

## 5. Rollback Procedure
1. Stop backend & frontend processes.
2. Restore pre-deployment database backup (`pg_restore`) if schema changed.
3. Check out previous verified Git checkpoint (`git checkout <tag-or-sha>`) and restart services.
