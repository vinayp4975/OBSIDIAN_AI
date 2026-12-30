import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.detection.priority_engine import compute_priority_score, priority_band_for_score
from app.detection.severity_engine import assess_severity
from app.models.enums import EvidenceType, HealthStatus, IncidentSource, IncidentStatus
from app.models.execution import HealthCheck
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.service import Service, ServiceDependency
from app.services.audit_service import record_audit_event
from app.services.incident_lifecycle import generate_incident_number
from app.services.notification_service import emit_notification

MAX_AUTO_EVIDENCE_PER_INCIDENT = 50


def build_deduplication_key(
    *,
    organization_id: Optional[uuid.UUID],
    environment_id: Optional[uuid.UUID],
    service_id: uuid.UUID,
    category: str,
    detection_rule: str,
) -> str:
    org_part = str(organization_id) if organization_id else "global"
    env_part = str(environment_id) if environment_id else "default"
    return f"{org_part}:{env_part}:{service_id}:{category}:{detection_rule}"


def _count_dependents(db: Session, service_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.count(ServiceDependency.id)).where(
                ServiceDependency.depends_on_service_id == service_id
            )
        )
        or 0
    )


def upsert_detected_incident(
    db: Session,
    *,
    service: Service,
    category: str,
    detection_source: str,
    detection_rule: str,
    title: str,
    description: str,
    evidence_type: EvidenceType,
    evidence_content: str,
    evidence_payload: dict[str, Any],
    observed_at: Optional[datetime] = None,
    error_rate_pct: Optional[float] = None,
    degradation_ratio: Optional[float] = None,
) -> tuple[Incident, bool]:
    """Create or deduplicate an active monitoring incident.

    Returns (incident, created_new).
    """
    now = observed_at or datetime.now(timezone.utc)
    dedup_key = build_deduplication_key(
        organization_id=service.organization_id,
        environment_id=service.environment_id,
        service_id=service.id,
        category=category,
        detection_rule=detection_rule,
    )
    dependent_count = _count_dependents(db, service.id)

    existing = db.scalar(
        select(Incident)
        .where(
            Incident.deduplication_key == dedup_key,
            Incident.status != IncidentStatus.RESOLVED.value,
        )
        .with_for_update()
    )

    if existing is not None:
        return _update_existing_incident(
            db,
            incident=existing,
            service=service,
            category=category,
            detection_source=detection_source,
            evidence_type=evidence_type,
            evidence_content=evidence_content,
            evidence_payload=evidence_payload,
            observed_at=now,
            dependent_count=dependent_count,
            error_rate_pct=error_rate_pct,
            degradation_ratio=degradation_ratio,
        ), False

    severity, sev_explanation = assess_severity(
        service_criticality=service.criticality,
        category=category,
        health_status=service.health_status,
        dependent_count=dependent_count,
        occurrence_count=1,
        error_rate_pct=error_rate_pct,
    )
    priority_score, priority_band, breakdown = compute_priority_score(
        severity=severity.value,
        service_criticality=service.criticality,
        dependent_count=dependent_count,
        occurrence_count=1,
        duration_minutes=0.0,
        error_rate_pct=error_rate_pct,
        degradation_ratio=degradation_ratio,
    )

    try:
        with db.begin_nested():
            incident = Incident(
                organization_id=service.organization_id,
                environment_id=service.environment_id,
                incident_number=generate_incident_number(db),
                title=title[:255],
                description=description,
                source=IncidentSource.MONITORING.value,
                category=category,
                severity=severity.value,
                priority_score=priority_score,
                status=IncidentStatus.DETECTED.value,
                primary_service_id=service.id,
                detection_source=detection_source,
                detection_rule=detection_rule,
                deduplication_key=dedup_key,
                occurrence_count=1,
                first_observed_at=now,
                last_observed_at=now,
                severity_explanation=sev_explanation,
                priority_breakdown=breakdown,
                is_seed=service.is_seed,
                detected_at=now,
            )
            db.add(incident)
            db.flush()
    except IntegrityError:
        # Concurrent detection won the partial unique index race; update that active incident instead
        concurrent = db.scalar(
            select(Incident).where(
                Incident.deduplication_key == dedup_key,
                Incident.status != IncidentStatus.RESOLVED.value,
            )
        )
        if concurrent is None:
            raise
        return _update_existing_incident(
            db,
            incident=concurrent,
            service=service,
            category=category,
            detection_source=detection_source,
            evidence_type=evidence_type,
            evidence_content=evidence_content,
            evidence_payload=evidence_payload,
            observed_at=now,
            dependent_count=dependent_count,
            error_rate_pct=error_rate_pct,
            degradation_ratio=degradation_ratio,
        ), False

    db.add(
        Evidence(
            incident_id=incident.id,
            service_id=service.id,
            evidence_type=evidence_type.value,
            source=detection_source,
            content=evidence_content,
            structured_data=evidence_payload,
            observed_at=now,
        )
    )
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="incident_auto_detected",
            title=f"Incident {incident.incident_number} detected ({priority_band} · {severity.value})",
            description=sev_explanation,
            actor_type="system",
            actor_id=detection_source,
            event_data={
                "detection_rule": detection_rule,
                "priority_score": priority_score,
                "priority_band": priority_band,
            },
        )
    )
    record_audit_event(
        db,
        actor_type="system",
        actor_id="detection_engine",
        action="incident.auto_detected",
        entity_type="incident",
        entity_id=str(incident.id),
        organization_id=incident.organization_id,
        event_data={
            "incident_number": incident.incident_number,
            "service_key": service.service_key,
            "severity": severity.value,
            "priority_score": priority_score,
            "detection_rule": detection_rule,
        },
    )
    emit_notification(
        db,
        organization_id=incident.organization_id,
        incident_id=incident.id,
        environment_id=incident.environment_id,
        category="incident_detected",
        severity=severity.value,
        title=f"{incident.incident_number}: {incident.title}",
        message=f"Detected by {detection_source} ({priority_band} · {severity.value}). {sev_explanation}",
        fingerprint=f"incident_detected:{incident.id}",
    )

    # Stage 8 Recurrence Detection: check for prior verified-resolved incident with same dedup_key within 30m
    recurrence_cutoff = now - timedelta(minutes=30)
    prev_resolved = db.scalar(
        select(Incident)
        .where(
            Incident.deduplication_key == dedup_key,
            Incident.status == IncidentStatus.RESOLVED.value,
            Incident.resolved_at.is_not(None),
            Incident.resolved_at >= recurrence_cutoff,
            Incident.id != incident.id,
        )
        .order_by(desc(Incident.resolved_at))
        .limit(1)
    )
    if prev_resolved is not None:
        incident.recurrence_of_incident_id = prev_resolved.id
        incident.recurrence_count = (prev_resolved.recurrence_count or 0) + 1
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="incident_recurrence_detected",
                actor_type="system",
                actor_id="recurrence_detector",
                title=f"Recurrence of {prev_resolved.incident_number}",
                description=f"Returned within 30m of verified resolution ({prev_resolved.incident_number}).",
                event_data={"previous_incident_id": str(prev_resolved.id), "recurrence_count": incident.recurrence_count},
            )
        )
        if incident.organization_id is not None:
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="incident_recurrence",
                severity="high",
                title=f"{incident.incident_number}: Recurrence of {prev_resolved.incident_number}",
                message=f"Condition returned after verified resolution of {prev_resolved.incident_number}.",
                fingerprint=f"recurrence:{incident.id}:{prev_resolved.id}",
            )
    return incident, True


def _update_existing_incident(
    db: Session,
    *,
    incident: Incident,
    service: Service,
    category: str,
    detection_source: str,
    evidence_type: EvidenceType,
    evidence_content: str,
    evidence_payload: dict[str, Any],
    observed_at: datetime,
    dependent_count: int,
    error_rate_pct: Optional[float],
    degradation_ratio: Optional[float],
) -> Incident:
    prev_severity = incident.severity
    prev_band = priority_band_for_score(incident.priority_score or 0)
    prev_last_observed_at = incident.last_observed_at or incident.detected_at

    incident.occurrence_count = (incident.occurrence_count or 1) + 1
    if incident.first_observed_at is None:
        incident.first_observed_at = incident.detected_at
    incident.last_observed_at = observed_at

    duration_minutes = max(
        0.0,
        (observed_at - (incident.first_observed_at or incident.detected_at)).total_seconds() / 60.0,
    )
    new_sev, sev_explanation = assess_severity(
        service_criticality=service.criticality,
        category=category,
        health_status=service.health_status,
        dependent_count=dependent_count,
        occurrence_count=incident.occurrence_count,
        error_rate_pct=error_rate_pct,
    )
    new_score, new_band, breakdown = compute_priority_score(
        severity=new_sev.value,
        service_criticality=service.criticality,
        dependent_count=dependent_count,
        occurrence_count=incident.occurrence_count,
        duration_minutes=duration_minutes,
        error_rate_pct=error_rate_pct,
        degradation_ratio=degradation_ratio,
    )

    incident.severity = new_sev.value
    incident.severity_explanation = sev_explanation
    incident.priority_score = new_score
    incident.priority_breakdown = breakdown

    evidence_count = int(
        db.scalar(select(func.count(Evidence.id)).where(Evidence.incident_id == incident.id)) or 0
    )
    if evidence_count < MAX_AUTO_EVIDENCE_PER_INCIDENT:
        db.add(
            Evidence(
                incident_id=incident.id,
                service_id=service.id,
                evidence_type=evidence_type.value,
                source=detection_source,
                content=evidence_content,
                structured_data=evidence_payload,
                observed_at=observed_at,
            )
        )

    if new_sev.value != prev_severity or new_band != prev_band:
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="incident_reassessed",
                title=f"Reassessed: {prev_severity} ({prev_band}) -> {new_sev.value} ({new_band})",
                description=sev_explanation,
                actor_type="system",
                actor_id=detection_source,
                event_data={
                    "previous_severity": prev_severity,
                    "new_severity": new_sev.value,
                    "previous_band": prev_band,
                    "new_band": new_band,
                    "priority_score": new_score,
                    "occurrence_count": incident.occurrence_count,
                },
            )
        )
        record_audit_event(
            db,
            actor_type="system",
            actor_id="detection_engine",
            action="incident.priority_reassessed",
            entity_type="incident",
            entity_id=str(incident.id),
            organization_id=incident.organization_id,
            event_data={
                "incident_number": incident.incident_number,
                "severity": new_sev.value,
                "priority_score": new_score,
            },
        )
        emit_notification(
            db,
            organization_id=incident.organization_id,
            incident_id=incident.id,
            environment_id=incident.environment_id,
            category="severity_escalated",
            severity=new_sev.value,
            title=f"{incident.incident_number} escalated to {new_sev.value.upper()} ({new_band})",
            message=sev_explanation,
            fingerprint=f"severity_escalated:{incident.id}:{new_sev.value}:{new_band}",
        )

    # Emit one recurrence event + notification only when a healthy check occurred since the previous observation
    if prev_last_observed_at is not None and observed_at > prev_last_observed_at:
        last_healthy_at = db.scalar(
            select(HealthCheck.checked_at)
            .where(
                HealthCheck.service_id == service.id,
                HealthCheck.status == HealthStatus.HEALTHY.value,
                HealthCheck.checked_at > prev_last_observed_at,
                HealthCheck.checked_at < observed_at,
            )
            .order_by(desc(HealthCheck.checked_at))
            .limit(1)
        )
        if last_healthy_at is not None:
            db.add(
                IncidentEvent(
                    incident_id=incident.id,
                    event_type="incident_recurred",
                    title=f"Incident recurred after recovery (occurrence #{incident.occurrence_count})",
                    description=evidence_content,
                    actor_type="system",
                    actor_id=detection_source,
                    event_data={
                        "occurrence_count": incident.occurrence_count,
                        "recovered_at": last_healthy_at.isoformat(),
                        "recurred_at": observed_at.isoformat(),
                    },
                )
            )
            record_audit_event(
                db,
                actor_type="system",
                actor_id="detection_engine",
                action="incident.recurred",
                entity_type="incident",
                entity_id=str(incident.id),
                organization_id=incident.organization_id,
                incident_id=incident.id,
                event_data={
                    "incident_number": incident.incident_number,
                    "occurrence_count": incident.occurrence_count,
                    "recovered_at": last_healthy_at.isoformat(),
                },
            )
            emit_notification(
                db,
                organization_id=incident.organization_id,
                incident_id=incident.id,
                environment_id=incident.environment_id,
                category="incident_recurred",
                severity=new_sev.value,
                title=f"{incident.incident_number} recurred: {service.name}",
                message=f"Service recovered at {last_healthy_at.isoformat()} and failed again: {evidence_content}",
                fingerprint=f"incident_recurred:{incident.id}:{last_healthy_at.isoformat()}",
            )

    return incident
