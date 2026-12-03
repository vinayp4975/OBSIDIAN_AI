# OBSIDIAN AI — Troubleshooting & Contingency Guide

- **PostgreSQL not running:** Run `npm run db:start` and verify with `npm run db:status` (`pg_ctl: server is running`).
- **Backend unreachable on `:5000`:** Run `npm run dev:backend` and verify `GET http://127.0.0.1:5000/api/v1/system/status`.
- **NOVA STORE unreachable (`:8000`/`:8001`):** Run `npm run demo:dev` from `E:\OBSIDIAN AI\` (or `npm run dev` from `E:\DEMO TEST - [NOVA STORE]\`).
- **Corporate/Local Proxy interfering with `127.0.0.1`:** All internal OBSIDIAN/NOVA integration `httpx` clients set `trust_env=False`; for manual CLI scripts set `$env:NO_PROXY="127.0.0.1,localhost"`.
- **LLM Provider Unavailable / Unconfigured:** OBSIDIAN automatically uses its deterministic evidence-grounded investigation engine (`ai_model=None`, clearly labeled `rule_based` in reports).
- **SMTP Unavailable:** In-app notifications remain fully operational; email delivery records controlled failure without blocking incident workflows.
- **Expired Session:** Re-authenticate at `http://localhost:5173/login`; CSRF tokens refresh automatically on login.
