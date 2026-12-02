# OBSIDIAN AI

**Explainable, Safety-Aware Autonomous IT Incident Triage and Runbook Execution Agent**

## Overview

OBSIDIAN AI is a modular monolith platform designed to detect infrastructure incidents, correlate evidence, perform explainable AI-assisted root cause analysis, evaluate deterministic safety policies, and execute verified recovery runbooks against an isolated target IT environment.

## Current Status

**Stage 1A — Basic Project Structure & Foundation**

Implemented in this stage:
- Root npm workspace (`frontend` + `backend`)
- React + Vite + TypeScript + Tailwind CSS dark-mode operations shell with 7 navigation routes
- Node.js + Express + TypeScript modular backend with Zod validation and centralized error handling
- Standalone PostgreSQL + Prisma ORM foundation configuration
- Live frontend-to-backend connectivity and readiness reporting (`/api/health`, `/api/ready`, `/api/v1/system/status`)
- Automated foundation tests for backend and frontend

Deliberately deferred to subsequent stages:
- Separate Demo IT Environment (`demo-infrastructure`), AI investigation engine, incident monitoring, policy/approval engine, runbook execution, analytics, and automated incident reporting.

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS v4, React Router, Lucide React
- **Backend:** Node.js, Express, TypeScript, Zod, Helmet, CORS, dotenv
- **Database:** Standalone PostgreSQL, Prisma ORM, Prisma Migrate
- **Testing & Quality:** Vitest, Supertest, Testing Library, ESLint, TypeScript strict mode

## Repository Structure

```text
OBSIDIAN AI/
├── frontend/          # React + Vite + TypeScript operations UI
├── backend/           # Express + TypeScript + Prisma API server
├── docs/              # Architecture, roadmap, schema, API contracts, and ADRs
├── package.json       # Root npm workspace scripts
├── .gitignore
└── .editorconfig
```

## Prerequisites

- **Node.js** >= 20.0.0 (`v24.15.0` verified)
- **npm** >= 10.0.0 (`11.12.1` verified)
- **PostgreSQL** (standalone local or remote instance; database `obsidian_ai`)

## Setup & Installation

1. **Install dependencies:**
   ```bash
   npm install
   ```

2. **Configure environment files** (do not commit `.env` files):
   - Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL` to your PostgreSQL instance:
     ```env
     DATABASE_URL=postgresql://USERNAME:PASSWORD@localhost:5432/obsidian_ai
     ```
   - Copy `frontend/.env.example` to `frontend/.env` (defaults to `http://localhost:5000/api`).

3. **Generate Prisma client & run migrations** (requires running PostgreSQL):
   ```bash
   npm run db:generate
   npm run db:migrate
   ```

## Development Commands

| Command | Description |
|---|---|
| `npm run dev` | Run both frontend (`:5173`) and backend (`:5000`) concurrently |
| `npm run dev:frontend` | Start Vite dev server at `http://localhost:5173` |
| `npm run dev:backend` | Start Express dev server at `http://localhost:5000` |
| `npm run build` | Type-check and build backend and frontend for production |
| `npm run typecheck` | Run TypeScript strict type-checking across workspaces |
| `npm run lint` | Run ESLint across backend and frontend |
| `npm run test` | Execute Vitest unit & integration tests |
| `npm run db:generate` | Generate Prisma Client from `backend/prisma/schema.prisma` |
| `npm run db:migrate` | Run Prisma Migrate against configured PostgreSQL |
