# OBSIDIAN AI — Performance Baseline (Stage 11)

Measured against local PostgreSQL 18 (`127.0.0.1:5433`), OBSIDIAN Backend (`uvicorn` `:5000`), and NOVA STORE (`:8000` / `:8001`).

| Operation / Endpoint | Measured Latency | Payload / Notes |
| :--- | :--- | :--- |
| `GET /api/v1/system/status` | **18.0 ms** | Health & dependency status |
| `POST /api/v1/auth/dev-session` | **53.7 – 56.2 ms** | Dev session initialization |
| `GET /api/v1/monitoring/status` | **42.9 ms** | Monitoring & scheduler state |
| `GET /api/v1/incidents` | **54.9 ms** | Paginated incident list |
| `GET /api/v1/incidents/{id}/blast-radius` | **19.0 – 51.2 ms** | Dependency topology traversal |
| `GET /api/v1/analytics/overview?period=7d` | **22.8 – 51.7 ms** | Centralized KPIs |
| `GET /api/v1/analytics/reliability?period=7d` | **51.7 ms** | Service reliability & sampled availability |
| `GET /api/v1/analytics/incidents?period=7d` | **34.6 ms** | Trends & distributions |
| `GET /api/v1/analytics/recovery?period=7d` | **56.0 ms** | Recovery funnel & runbook stats |
| `GET /api/v1/analytics/business-impact?period=7d` | **65.7 ms** | Overlapping-interval downtime & cost model |
| `GET /api/v1/analytics/incidents/{id}/timeline` | **30.4 – 75.7 ms** | Chronological audit timeline |
| `GET /api/v1/analytics/reports/operations/pdf` | **162.5 ms** | `fpdf2` PDF (1,982 bytes) |
| `GET /api/v1/analytics/reports/incident/{id}/pdf` | **93.0 – 178.5 ms** | `fpdf2` PDF (3,507 bytes) |
| `GET /api/v1/analytics/exports/incidents.csv` | **45.6 ms** | Formula-safe CSV export |
| `GET /api/v1/audit/events?limit=50` | **37.0 ms** | Audit log query |
| NOVA STORE `GET /api/products` | **16.8 – 35.8 ms** | 16 products |
| NOVA STORE `POST /api/orders` | **15.2 – 58.5 ms** | Order creation + DB persistence |
| Frontend production bundle (`vite build`) | **15.27 s** build | `index.js`: `1,310.41 kB` (`371.87 kB` gzip); `index.css`: `66.43 kB` (`12.49 kB` gzip) |
