from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.config.settings import get_settings
from app.integrations.llm.base import LlmProviderError
from app.integrations.llm.provider import LlmClient
from app.investigation.confidence_engine import assess_evidence_support
from app.investigation.context_builder import build_investigation_context
from app.investigation.evidence_validator import validate_evidence_citations
from app.investigation.incident_memory import retrieve_similar_incidents
from app.models.enums import AuditOutcome, IncidentStatus, InvestigationStatus
from app.models.incident import Incident, IncidentEvent
from app.models.investigation import Investigation
from app.services.audit_service import record_audit_event
from app.services.blast_radius import calculate_blast_radius
from app.services.notification_service import emit_notification

ACTIVE_INVESTIGATION_STATUSES = {
    InvestigationStatus.PENDING.value,
    InvestigationStatus.COLLECTING_EVIDENCE.value,
    InvestigationStatus.ANALYZING.value,
    InvestigationStatus.VALIDATING.value,
    InvestigationStatus.IN_PROGRESS.value,
}


def _append_timeline(inv: Investigation, event_type: str, title: str, details: Optional[str] = None) -> None:
    events = list(inv.timeline_events or [])
    events.append(
        {
            "event_type": event_type,
            "title": title,
            "details": details,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    inv.timeline_events = events


def queue_investigation(
    db: Session,
    incident: Incident,
    *,
    actor_type: str,
    actor_id: Optional[str],
    force: bool = False,
) -> tuple[Investigation, bool]:
    """Queue a new investigation revision or return an existing active/cached one.

    Returns (investigation, created_new).
    """
    active = db.scalar(
        select(Investigation).where(
            Investigation.incident_id == incident.id,
            Investigation.investigation_status.in_(list(ACTIVE_INVESTIGATION_STATUSES)),
        )
    )
    if active is not None:
        return active, False

    latest = db.scalar(
        select(Investigation)
        .where(Investigation.incident_id == incident.id)
        .order_by(desc(Investigation.revision))
        .limit(1)
    )

    settings = get_settings()
    now = datetime.now(timezone.utc)

    # Compute current context_hash to avoid duplicate LLM calls for unchanged evidence
    br = (
        calculate_blast_radius(
            db,
            incident.primary_service_id,
            organization_id=incident.organization_id,
            environment_id=incident.environment_id,
        )
        if incident.primary_service_id
        else {"summary": {}}
    )
    similar = retrieve_similar_incidents(db, incident)
    _, _, current_hash = build_investigation_context(db, incident, blast_radius=br, similar_incidents=similar)

    if (
        not force
        and latest is not None
        and latest.investigation_status == InvestigationStatus.COMPLETED.value
        and latest.context_hash == current_hash
    ):
        return latest, False

    if (
        not force
        and latest is not None
        and latest.completed_at is not None
        and (now - latest.completed_at).total_seconds() < settings.investigation_cooldown_seconds
        and latest.investigation_status == InvestigationStatus.COMPLETED.value
    ):
        return latest, False

    next_rev = (latest.revision + 1) if latest is not None else 1
    if latest is not None:
        latest.is_latest = False

    inv = Investigation(
        incident_id=incident.id,
        organization_id=incident.organization_id,
        revision=next_rev,
        is_latest=True,
        investigation_status=InvestigationStatus.PENDING.value,
        context_hash=current_hash,
    )
    _append_timeline(inv, "investigation_queued", f"Investigation revision {next_rev} queued")

    try:
        with db.begin_nested():
            db.add(inv)
            db.flush()
    except IntegrityError:
        existing_active = db.scalar(
            select(Investigation).where(
                Investigation.incident_id == incident.id,
                Investigation.investigation_status.in_(list(ACTIVE_INVESTIGATION_STATUSES)),
            )
        )
        if existing_active is not None:
            return existing_active, False
        raise

    record_audit_event(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action="investigation.requested",
        entity_type="investigation",
        entity_id=str(inv.id),
        organization_id=incident.organization_id,
        incident_id=incident.id,
        event_data={"revision": next_rev, "force": force},
    )
    return inv, True


async def run_investigation(
    db: Session,
    investigation: Investigation,
    *,
    llm_client: Optional[LlmClient] = None,
) -> Investigation:
    """Execute a queued investigation through evidence collection, LLM analysis, and validation."""
    incident = db.get(Incident, investigation.incident_id)
    if incident is None:
        investigation.investigation_status = InvestigationStatus.FAILED.value
        investigation.error_category = "incident_not_found"
        investigation.error_message = "Originating incident no longer exists"
        investigation.completed_at = datetime.now(timezone.utc)
        return investigation

    now = datetime.now(timezone.utc)
    investigation.started_at = investigation.started_at or now
    investigation.investigation_status = InvestigationStatus.COLLECTING_EVIDENCE.value
    _append_timeline(investigation, "collecting_evidence", "Collecting bounded evidence, history, and blast radius")
    db.commit()

    blast_radius = (
        calculate_blast_radius(
            db,
            incident.primary_service_id,
            organization_id=incident.organization_id,
            environment_id=incident.environment_id,
        )
        if incident.primary_service_id
        else {
            "origin_service_id": None,
            "nodes": [],
            "edges": [],
            "paths": [],
            "summary": {
                "direct_dependents": 0,
                "indirect_dependents": 0,
                "observed_affected": 0,
                "potentially_affected": 0,
                "unknown_impact": 0,
            },
        }
    )
    similar_incidents = retrieve_similar_incidents(db, incident)
    context_payload, evidence_catalog, context_hash = build_investigation_context(
        db,
        incident,
        blast_radius=blast_radius,
        similar_incidents=similar_incidents,
    )

    investigation.context_hash = context_hash
    investigation.blast_radius_snapshot = blast_radius
    investigation.similar_incidents = similar_incidents
    investigation.evidence_references = evidence_catalog

    _append_timeline(
        investigation,
        "evidence_collected",
        f"Collected {len(evidence_catalog)} evidence items and {len(similar_incidents)} historical matches",
    )

    if len(evidence_catalog) == 0:
        investigation.investigation_status = InvestigationStatus.INSUFFICIENT_EVIDENCE.value
        investigation.summary = "Insufficient technical evidence available to perform AI root cause analysis."
        investigation.probable_root_cause = "Unknown (insufficient diagnostic evidence)"
        investigation.evidence_support_score = 0
        investigation.evidence_support_label = "insufficient_evidence"
        investigation.confidence_indicator = 0.0
        investigation.missing_evidence = [
            "No health checks, service logs, metrics, or operator observations attached to this incident."
        ]
        investigation.completed_at = datetime.now(timezone.utc)
        _append_timeline(investigation, "insufficient_evidence", "Halted: insufficient evidence for LLM analysis")
        record_audit_event(
            db,
            actor_type="system",
            actor_id="investigation_engine",
            action="investigation.insufficient_evidence",
            entity_type="investigation",
            entity_id=str(investigation.id),
            organization_id=incident.organization_id,
            incident_id=incident.id,
        )
        return investigation

    # Transition to ANALYZING and commit before awaiting the external LLM so no DB row lock is held
    investigation.investigation_status = InvestigationStatus.ANALYZING.value
    _append_timeline(investigation, "llm_request_started", "Submitting structured context to LLM provider")
    db.commit()

    client = llm_client or LlmClient()
    try:
        llm_res = await client.analyze_context(context_payload)
    except LlmProviderError as exc:
        investigation.investigation_status = InvestigationStatus.FAILED.value
        investigation.error_category = exc.category
        investigation.error_message = str(exc)
        investigation.completed_at = datetime.now(timezone.utc)
        _append_timeline(investigation, "provider_failed", f"LLM analysis failed ({exc.category})", str(exc))
        record_audit_event(
            db,
            actor_type="system",
            actor_id="investigation_engine",
            action="investigation.failed",
            entity_type="investigation",
            entity_id=str(investigation.id),
            organization_id=incident.organization_id,
            incident_id=incident.id,
            outcome=AuditOutcome.FAILURE.value,
            event_data={"error_category": exc.category},
        )
        emit_notification(
            db,
            organization_id=incident.organization_id,
            incident_id=incident.id,
            environment_id=incident.environment_id,
            category="investigation_failed",
            severity=incident.severity,
            title=f"AI Investigation unavailable for {incident.incident_number}",
            message=f"Investigation rev {investigation.revision} could not complete ({exc.category}).",
            fingerprint=f"investigation_failed:{investigation.id}",
        )
        return investigation

    # Transition to VALIDATING
    investigation.investigation_status = InvestigationStatus.VALIDATING.value
    _append_timeline(
        investigation,
        "validating_findings",
        f"Validating structured output from {llm_res.provider}/{llm_res.model}",
    )

    validated_output, invalid_refs = validate_evidence_citations(llm_res.output, evidence_catalog)
    support_score, support_label, confidence_expl = assess_evidence_support(
        evidence_catalog=evidence_catalog,
        output=validated_output,
        blast_radius=blast_radius,
    )

    investigation.ai_provider = llm_res.provider
    investigation.ai_model = llm_res.model
    investigation.prompt_version = llm_res.prompt_version
    investigation.summary = validated_output.summary
    investigation.probable_root_cause = validated_output.primary_hypothesis.title
    investigation.primary_hypothesis = validated_output.primary_hypothesis.model_dump(mode="json")
    investigation.alternative_hypotheses = [a.model_dump(mode="json") for a in validated_output.alternative_hypotheses]
    investigation.observed_symptoms = validated_output.observed_symptoms
    investigation.supporting_evidence = validated_output.primary_hypothesis.supporting_evidence
    investigation.contradictory_evidence = validated_output.primary_hypothesis.contradictory_evidence
    investigation.missing_evidence = validated_output.missing_evidence
    investigation.recommended_diagnostic_checks = [
        c.model_dump(mode="json") for c in validated_output.recommended_diagnostic_checks
    ]
    investigation.recovery_recommendations = [
        r.model_dump(mode="json") for r in validated_output.recovery_recommendations
    ]
    investigation.uncertainties = validated_output.uncertainties
    investigation.evidence_support_score = support_score
    investigation.evidence_support_label = support_label
    investigation.confidence_indicator = round(support_score / 100.0, 2)
    investigation.confidence_explanation = confidence_expl
    investigation.usage_metadata = {
        "latency_ms": llm_res.latency_ms,
        "input_tokens": llm_res.input_tokens,
        "output_tokens": llm_res.output_tokens,
        "invalid_references_filtered": invalid_refs,
    }
    investigation.escalation_required = validated_output.primary_hypothesis.cause_type == "unknown" or support_score < 35
    investigation.investigation_status = InvestigationStatus.COMPLETED.value
    investigation.completed_at = datetime.now(timezone.utc)
    _append_timeline(
        investigation,
        "investigation_completed",
        f"Completed ({support_label.replace('_', ' ')} · {support_score}/100)",
    )

    if incident.status in {IncidentStatus.DETECTED.value, IncidentStatus.INVESTIGATING.value}:
        incident.status = IncidentStatus.DIAGNOSED.value
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="incident_diagnosed",
                title=f"AI Investigation completed ({support_label.replace('_', ' ')})",
                description=validated_output.primary_hypothesis.title,
                actor_type="agent",
                actor_id=f"{llm_res.provider}:{llm_res.model}",
                event_data={
                    "investigation_id": str(investigation.id),
                    "revision": investigation.revision,
                    "evidence_support_score": support_score,
                },
            )
        )

    record_audit_event(
        db,
        actor_type="agent",
        actor_id=f"{llm_res.provider}:{llm_res.model}",
        action="investigation.completed",
        entity_type="investigation",
        entity_id=str(investigation.id),
        organization_id=incident.organization_id,
        incident_id=incident.id,
        event_data={
            "revision": investigation.revision,
            "evidence_support_score": support_score,
            "evidence_support_label": support_label,
            "invalid_refs_filtered": len(invalid_refs),
        },
    )
    emit_notification(
        db,
        organization_id=incident.organization_id,
        incident_id=incident.id,
        environment_id=incident.environment_id,
        category="investigation_completed",
        severity=incident.severity,
        title=f"AI Investigation completed for {incident.incident_number}",
        message=f"Probable cause: {validated_output.primary_hypothesis.title} ({support_label.replace('_', ' ')}).",
        fingerprint=f"investigation_completed:{investigation.id}",
    )
    try:
        from app.recovery.planner import evaluate_and_persist_recovery_plan

        evaluate_and_persist_recovery_plan(
            db,
            incident=incident,
            actor_type="agent",
            actor_id="recovery_planner",
            emit_notifications=True,
        )
    except Exception:
        # Automatic recovery planning must never break investigation persistence.
        pass
    return investigation
