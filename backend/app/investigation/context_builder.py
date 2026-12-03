import hashlib
import json
import re
from datetime import timedelta
from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.execution import HealthCheck
from app.models.incident import Evidence, Incident
from app.models.monitoring import IncidentCorrelation, MetricSample, ServiceLog
from app.models.service import Service

_SECRET_RE = [
    (re.compile(r"(?i)(bearer\s+)[a-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password|passwd|secret|token|api_key|dsn)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"postgres(?:ql)?://[^\s]+"), "postgresql://[REDACTED]"),
]


def _redact(text: str, max_len: int = 500) -> str:
    cleaned = text.strip()
    for pattern, repl in _SECRET_RE:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:max_len]


def build_investigation_context(
    db: Session,
    incident: Incident,
    *,
    blast_radius: dict[str, Any],
    similar_incidents: list[dict[str, Any]],
    evidence_window_minutes: int = 60,
    max_evidence_items: int = 25,
) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    """Assemble bounded, redacted, deduplicated investigation context with E### IDs and context_hash."""
    service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    since = incident.detected_at - timedelta(minutes=evidence_window_minutes)

    catalog: list[dict[str, Any]] = []
    seen_signatures: set[str] = set()
    counter = 1

    def _add_entry(
        *,
        source_type: str,
        source: str,
        timestamp: str,
        summary_text: str,
        record_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        nonlocal counter
        if len(catalog) >= max_evidence_items:
            return
        redacted = _redact(summary_text)
        sig = f"{source_type}:{source}:{redacted[:160]}"
        if sig in seen_signatures:
            return
        seen_signatures.add(sig)
        catalog.append(
            {
                "evidence_id": f"E{counter:03d}",
                "source_type": source_type,
                "source": source,
                "timestamp": timestamp,
                "summary": redacted,
                "record_id": record_id,
                "metadata": metadata or {},
            }
        )
        counter += 1

    # 1. Stored incident Evidence (highest priority)
    ev_rows = db.scalars(
        select(Evidence)
        .where(Evidence.incident_id == incident.id)
        .order_by(desc(Evidence.observed_at))
        .limit(12)
    ).all()
    for ev in ev_rows:
        _add_entry(
            source_type=ev.evidence_type,
            source=ev.source,
            timestamp=ev.observed_at.isoformat(),
            summary_text=ev.content,
            record_id=str(ev.id),
            metadata={"structured_keys": list(ev.structured_data.keys())[:8]},
        )

    # 2. Service health checks & logs & metrics if primary service is present
    if service is not None:
        hc_rows = db.scalars(
            select(HealthCheck)
            .where(HealthCheck.service_id == service.id, HealthCheck.checked_at >= since)
            .order_by(desc(HealthCheck.checked_at))
            .limit(6)
        ).all()
        for hc in hc_rows:
            _add_entry(
                source_type="health_check",
                source=f"{hc.check_type}_collector",
                timestamp=hc.checked_at.isoformat(),
                summary_text=f"Health check status={hc.status}, latency_ms={hc.response_time_ms}",
                record_id=str(hc.id),
            )

        log_rows = db.scalars(
            select(ServiceLog)
            .where(
                ServiceLog.service_id == service.id,
                ServiceLog.level.in_(["WARNING", "ERROR", "CRITICAL"]),
                ServiceLog.logged_at >= since,
            )
            .order_by(desc(ServiceLog.logged_at))
            .limit(8)
        ).all()
        for lg in log_rows:
            _add_entry(
                source_type="service_log",
                source=f"{lg.component}:{lg.level}",
                timestamp=lg.logged_at.isoformat(),
                summary_text=f"[{lg.level}] {lg.message} (code={lg.error_code or 'none'})",
                record_id=str(lg.id),
            )

        metric_rows = db.scalars(
            select(MetricSample)
            .where(MetricSample.service_id == service.id, MetricSample.recorded_at >= since)
            .order_by(desc(MetricSample.recorded_at))
            .limit(6)
        ).all()
        for ms in metric_rows:
            _add_entry(
                source_type="metric",
                source=ms.source,
                timestamp=ms.recorded_at.isoformat(),
                summary_text=f"Metric {ms.metric_name}={ms.value}{ms.unit}",
                record_id=str(ms.id),
            )

    # 3. Correlated incidents
    corr_rows = db.scalars(
        select(IncidentCorrelation).where(IncidentCorrelation.incident_id == incident.id).limit(4)
    ).all()
    for corr in corr_rows:
        _add_entry(
            source_type="correlation",
            source="correlation_engine",
            timestamp=corr.created_at.isoformat(),
            summary_text=f"{corr.relationship_type}: {corr.reason}",
            record_id=str(corr.id),
        )

    # 4. Dependency / blast radius observation
    br_sum = blast_radius.get("summary") or {}
    if br_sum.get("direct_dependents", 0) > 0 or br_sum.get("indirect_dependents", 0) > 0:
        _add_entry(
            source_type="dependency_topology",
            source="blast_radius_engine",
            timestamp=incident.detected_at.isoformat(),
            summary_text=(
                f"Dependency exposure: {br_sum.get('direct_dependents', 0)} direct, "
                f"{br_sum.get('indirect_dependents', 0)} indirect dependents; "
                f"{br_sum.get('observed_affected', 0)} observed affected."
            ),
        )

    context_payload: dict[str, Any] = {
        "incident": {
            "incident_number": incident.incident_number,
            "title": _redact(incident.title, 255),
            "description": _redact(incident.description or "", 600),
            "category": incident.category,
            "severity": incident.severity,
            "priority_score": incident.priority_score,
            "source": incident.source,
            "detection_rule": incident.detection_rule,
            "occurrence_count": incident.occurrence_count,
            "detected_at": incident.detected_at.isoformat(),
        },
        "affected_service": {
            "id": str(service.id),
            "service_key": service.service_key,
            "name": service.name,
            "service_type": service.service_type,
            "criticality": service.criticality,
            "health_status": service.health_status,
        }
        if service
        else None,
        "blast_radius_summary": br_sum,
        "similar_incidents": [
            {
                "incident_number": s["incident_number"],
                "title": s["title"],
                "outcome": s["outcome"],
                "previous_hypothesis": s["previous_hypothesis"],
            }
            for s in similar_incidents
        ],
        "evidence_catalog": catalog,
    }

    hash_input = json.dumps(
        {
            "severity": incident.severity,
            "status": incident.status,
            "evidence_ids": [c["record_id"] or c["summary"] for c in catalog],
            "br": br_sum,
        },
        sort_keys=True,
    )
    context_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
    return context_payload, catalog, context_hash
