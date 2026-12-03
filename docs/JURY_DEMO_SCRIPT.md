# OBSIDIAN AI — Jury Demonstration Script

## 3-Minute Format (Core Differentiator)
1. **Login (`0:00–0:20`):** Open `http://localhost:5173/login`, sign in as Client Admin.
2. **NOVA STORE & Failure (`0:20–0:50`):** Show NOVA STORE (`:5174`), activate `api_unavailable` in OBSIDIAN Failure Simulator (`/client/simulator`), show `503` on NOVA STORE.
3. **Detection -> Investigation -> Safety Gate (`0:50–1:45`):** Show auto-detected incident, evidence-grounded root cause (deterministic fallback if LLM unconfigured), blast radius, What-If simulation, and Safety Gate.
4. **Controlled Recovery & Independent Verification (`1:45–2:30`):** Approve & execute recovery, show NOVA STORE restored (`200`), and 3/3 stabilization verification.
5. **Analytics & PDF Report (`2:30–3:00`):** Show `/client/reports`, Business Impact, and download the Incident Resolution PDF.

## 5-Minute Format (+ Project Admin & Governance)
- Add `1:00` at the start for Project Admin (`/admin/overview`, `/admin/clients`, `/admin/runbooks`) showing global policies and multi-tenant isolation, plus `1:00` at the end for the Incident Audit Timeline and CSV export.

## 10-Minute Format (Full Technical Deep Dive)
- Include all 5-minute steps plus: NOVA STORE standalone checkout + background worker, 5 hybrid ingestion methods, Observe vs. Assisted vs. Autonomous modes, False Recovery prevention, and `npm run readiness:check`.

## Expected Jury Questions
- *How do you prevent the LLM from running dangerous commands?* The LLM never touches infrastructure; it outputs structured recommendations validated against approved versioned runbooks, Safety Gate policy checks, and human/policy authorization.
- *How do you know recovery actually worked?* Action completion only moves the incident to `verifying`; resolution requires 3 fresh, distinct healthy observations post-execution.
