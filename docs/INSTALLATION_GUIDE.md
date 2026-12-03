# OBSIDIAN AI — Installation Guide

## Prerequisites
- Python 3.12+
- Node.js 20+ and npm 10+
- PostgreSQL 18 (configured on port `5433`)

## Setup Steps
1. **Start PostgreSQL 18:**
   ```powershell
   npm run db:start
   ```
2. **Configure Environment:**
   - Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL` and `INTEGRATION_ENCRYPTION_KEY`.
3. **Install Dependencies & Migrate:**
   ```powershell
   cd backend; .\.venv\Scripts\pip install -r requirements.txt; cd ..
   npm ci
   npm run db:migrate
   ```
4. **Provision Initial Project Admin:**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.cli.bootstrap_admin --email <admin-email> --name "OBSIDIAN Project Admin"
   ```
5. **Verify Readiness:**
   ```powershell
   npm run readiness:check
   ```
6. **Start Applications:**
   - OBSIDIAN AI: `npm run dev` (`:5173`, `:5000`)
   - NOVA STORE (independent directory `E:\DEMO TEST - [NOVA STORE]\`): `npm run demo:dev` (`:5174`, `:8000`, `:8001`, worker)
   - Connect NOVA STORE (authenticated): `cd "E:\DEMO TEST - [NOVA STORE]" && npm run bootstrap:obsidian`
