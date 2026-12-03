# OBSIDIAN AI — Analytics Metric Definitions

All operational KPIs, reliability metrics, business impact calculations, and reporting exports are computed centrally in `backend/app/analytics/engine.py` and `backend/app/analytics/reporting.py`.

## 1. Core Operational KPIs

| Metric | Definition | Unavailable / Empty Handling |
| :--- | :--- | :--- |
| **MTTD** | Mean elapsed seconds from recorded `Evidence.structured_data["failure_onset_at"]` to `Incident.detected_at`. | `available: false` with explicit reason if no incidents have recorded failure onset timestamps. |
| **MTTA** | Mean elapsed seconds from `Incident.detected_at` to earliest `IncidentEvent(event_type="incident_acknowledged").created_at`. | `available: false` if no acknowledgement events exist in period. |
| **MTTR (Verified)** | Mean elapsed seconds from `Incident.detected_at` to `VerificationResult.completed_at` for `VerificationResult.verification_status == "verified"`. | `available: false` if no independently verified resolutions exist in period. |
| **Verified Automation Success Rate** | Percentage of determinate non-rollback executions (`Execution.is_rollback == false`) whose `VerificationResult` is `"verified"`. | `available: false` if no determinate non-rollback executions exist in period. |
| **Action Completion Rate** | Percentage of non-rollback executions with `status in ("succeeded", "action_completed")`. Explicitly distinct from verified recovery. | `available: false` if no executions exist in period. |
| **Recurrence Rate** | Percentage of incidents in period linked via `Incident.recurrence_of_incident_id`. | `available: false` if no incidents exist in period. |
| **Observed Availability** | Percentage of `HealthCheck` records in period with `status in ("healthy", "degraded")` out of total `HealthCheck` records. Labeled as *sampled availability* (not continuous uptime). | `available: false` if no monitoring observations exist in period. |

## 2. Business Impact & Financial Estimates

- **Overlapping Downtime Merging:** Affected service downtime intervals `[detected_at, resolved_at or now]` are merged per service via interval union so concurrent incidents on the same service never double-count downtime minutes or estimated cost.
- **Direct vs. Potential Downstream Impact:** Primary service incidents are classified as **Direct Impact**; dependent services via `ServiceDependency` are classified as **Potential Downstream Impact** without inflating direct outage minutes.
- **Cost Model Separation:** Financial estimates are only computed when an active `BusinessCostModel` is configured for the organization/environment. Unconfigured models return `configured: false` with `"Financial impact not configured."`. Demo models carry `is_demo_estimate: true` and explicit sandbox disclaimers.

## 3. CSV & PDF Export Integrity

- **CSV Exports:** All untrusted text cells pass through `_safe_csv_cell()` to prefix leading `=`, `+`, `-`, `@`, `\t`, or `\r` with `'` to neutralize spreadsheet formula injection.
- **PDF Exports:** Generated server-side with `fpdf2` (`render_report_pdf`) with pagination, scope headers, and persisted `ReportAuditRecord` tracking.
