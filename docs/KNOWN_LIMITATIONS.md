# OBSIDIAN AI — Known Limitations (Stage 11)

1. **External LLM Provider (`Blocked by Configuration`):** `LLM_ENABLED=False` and `LLM_API_KEY` is unset in `backend/.env`. Live external Gemini/OpenAI inference was not executed; the deterministic rule-based investigation fallback is active and verified.
2. **External SMTP Email Delivery (`Blocked by Configuration`):** `SMTP_HOST` is not configured in `backend/.env`. Live external email delivery was not executed; in-app notifications and controlled delivery failure handling are verified.
3. **Development Access Mode Active (`Stage 12` Pending):** `DEV_ACCESS_ENABLED=True` remains enabled for local Stage 3–11 development and jury demonstration convenience. Removal of direct dev access and final production hardening belong to Stage 12.
4. **Sandbox Precision/Recall Scope:** Incident detection and AI investigation evaluations were conducted on the local NOVA STORE sandbox and controlled test fixtures, not production multi-tenant traffic.
5. **Frontend Bundle Size:** Production `vite build` produces a single `1,310.41 kB` (`371.87 kB` gzip) JS chunk; route-based code splitting is deferred until Stage 12 optimization if needed.
