# OBSIDIAN AI — Project Status

**Current Stage:** Stage 2C + Development Access Mode & Direct Workspace Routing (Complete)
**Last Updated:** 2026-12-03

## Completed Tasks (Development Access Mode)

- Added `DEV_ACCESS_ENABLED` (default `false`), `DEV_ADMIN_EMAIL`, `DEV_CLIENT_EMAIL`, and `DEV_ORG_KEY` in `backend/app/config/settings.py` with startup rejection if `APP_ENV=production` and `DEV_ACCESS_ENABLED=true`.
- Added local loopback-only `POST /api/v1/auth/dev-session` (returns `404` when disabled, `403` for non-loopback requests) issuing normal HTTP-only `obsidian_session` cookies, CSRF tokens, and `auth.dev_login_success` audit events.
- Updated `database/seeds/dev_seed.py` to seed `dev-admin@obsidian.local`, `dev-client@obsidian.local`, `[DEV] Sandbox Corp` (`dev-sandbox-org`), and linked sample services/incidents.
- Added `DevWorkspaceSelectPage` (`/`), automatic dev session establishment in `ProtectedRoute` for `/admin` and `/client`, and a development-only workspace switcher in `TopBar` (hidden when disabled).

## Completed Tasks (Stage 2C)

- Extended `AuthContext`, `TopBar`, `Sidebar`, `RecoveryMeter`, and `systemService` to support organization-scoped `CLIENT_ADMIN` sessions, multi-organization switching (for authorized memberships only), and `Infrastructure connected` status indicator.
- Built `ClientOverviewPage` (`/client/overview`) matching `docs/CLIENT_ADMIN_UI.png` (`CLIENT OPERATIONS` / `Your infrastructure. In focus.`, 5 KPI cards, `@xyflow/react` Infrastructure Overview, Pending Approval panel, Recent Incidents, 7-day Incident Trend, and Recovery Performance meter).
- Built all 9 Client Admin sections: `My Infrastructure`, `Incidents` (with manual reporting + observation attachment), `AI Investigation` (evidence explorer), `Recovery & Runbooks`, `Approvals` (with reusable `ApprovalCard` / `ApprovalReviewDialog`), `Agent Control` (`Observe Mode` read-only), `Reports & Analytics` (org-scoped trends & audit trail), and `Client Settings` (org profile, authorized environments, password change, sign out).
- Removed obsolete `WorkspacePlaceholderPage`.
- Verified live in headless Chromium across `/client/overview`, `/client/infrastructure`, `/client/incidents`, `/client/approvals`, `/client/settings`, unauthorized `/admin/overview` redirect, and mobile (`390x844`) layout with 0 console errors.

## Verified Functionality

- `npm run backend:check`, `npm run typecheck`, `npm run lint`, `npm run build`: All passing.
- `npm run test`: **16/16** Pytest backend tests + **4/4** Vitest frontend tests passing.

## Deliberately Deferred Features

- Stage 3 Monitoring, Incident Detection & Intelligent Prioritization
- Separate Demo IT Environment, LLM investigation, runbook execution, safety policy enforcement, and full analytics (Stages 3–10)
