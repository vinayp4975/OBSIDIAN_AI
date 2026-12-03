# OBSIDIAN AI — Final Readiness Checklist

- [x] PostgreSQL 18 running persistently on port `5433` (`npm run db:status`)
- [x] Alembic migration head at `0012_business_impact_analytics_reporting`
- [x] `DEV_ACCESS_ENABLED=false` and `POST /api/v1/auth/dev-session` permanently removed (`404`/`405`)
- [x] `npm run readiness:check` passes without creating privileged sessions
- [x] `PROJECT_ADMIN` provisioning CLI (`app.cli.bootstrap_admin`) verified
- [x] `CLIENT_ADMIN` onboarding & organization isolation verified
- [x] `npm run backend:check`, `typecheck`, `lint` (`0` errors), `build` passing for OBSIDIAN & NOVA STORE
- [x] **34/34** Backend Pytest + **14/14** Frontend Vitest + **2/2** NOVA STORE Pytest (**50/50**) passing
- [x] Playwright (`msedge`) live browser auth & RBAC verification passing (`0` HTTP `5xx` errors)
- [ ] External LLM live inference (`LLM_ENABLED=False` — awaiting separate LLM research integration)
- [ ] External SMTP email delivery (`SMTP_HOST` unset — in-app notifications active)
