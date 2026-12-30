from typing import Any, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.enums import IncidentStatus, InvestigationStatus, VerificationStatus
from app.models.execution import Execution, VerificationResult
from app.models.incident import Evidence, Incident
from app.models.investigation import Investigation
from app.models.recovery import Runbook
from app.models.service import Service
from app.recovery.capability_validator import validate_environment_capabilities


def _retrieve_verified_recovery_history(
    db: Session,
    *,
    incident: Incident,
    service: Optional[Service],
) -> dict[str, Any]:
    """Retrieve ONLY independently verified historical recoveries for this org/category/service type.

    Never fabricates success percentages or treats unverified investigations as verified outcomes.
    """
    if incident.organization_id is None:
        return {"verified_count": 0, "failed_count": 0, "observed_durations_seconds": [], "items": [], "message": "No verified recovery history available."}

    stmt = (
        select(VerificationResult, Execution, Incident)
        .join(Execution, VerificationResult.execution_id == Execution.id)
        .join(Incident, VerificationResult.incident_id == Incident.id)
        .where(
            Incident.organization_id == incident.organization_id,
            Incident.id != incident.id,
            Incident.category == incident.category,
        )
        .order_by(desc(VerificationResult.started_at))
        .limit(10)
    )
    rows = db.execute(stmt).all()
    if not rows:
        return {
            "verified_count": 0,
            "failed_count": 0,
            "observed_durations_seconds": [],
            "items": [],
            "message": "No verified recovery history available.",
        }

    verified_count = 0
    failed_count = 0
    durations: list[int] = []
    items: list[dict[str, Any]] = []
    for vr, exe, hist_inc in rows:
        if vr.verification_status == VerificationStatus.VERIFIED.value:
            verified_count += 1
        elif vr.verification_status in {VerificationStatus.FAILED.value, VerificationStatus.ESCALATED.value}:
            failed_count += 1
        if exe.started_at and exe.completed_at:
            secs = max(1, int((exe.completed_at - exe.started_at).total_seconds()))
            durations.append(secs)
        items.append(
            {
                "incident_number": hist_inc.incident_number,
                "category": hist_inc.category,
                "runbook_id": str(exe.runbook_id) if exe.runbook_id else None,
                "verification_status": vr.verification_status,
                "summary": vr.summary,
            }
        )

    return {
        "verified_count": verified_count,
        "failed_count": failed_count,
        "observed_durations_seconds": durations,
        "items": items,
        "message": f"{verified_count} verified recovery outcome(s) found." if verified_count else "No verified recovery history available.",
    }


def match_runbooks_for_incident(
    db: Session,
    *,
    incident: Incident,
    service: Optional[Service],
    evidence_rows: list[Evidence],
    latest_investigation: Optional[Investigation],
    runbooks: list[Runbook],
) -> dict[str, Any]:
    """Deterministic 100-point heuristic incident-to-runbook matching engine.

    Scoring heuristic (documented engineering heuristic, not statistical probability):
      - Incident category compatibility: 0..25
      - Service type compatibility:      0..20
      - Evidence relevance:              0..25
      - Supported infrastructure cap:    0..20
      - Relevant historical outcomes:    0..10
    Missing mandatory capabilities make a candidate ineligible regardless of score.
    """
    evidence_types = {e.evidence_type for e in evidence_rows}
    evidence_ids = [f"E{idx + 1:03d}" for idx in range(min(len(evidence_rows), 10))]
    history = _retrieve_verified_recovery_history(db, incident=incident, service=service)

    llm_recommended_key: Optional[str] = None
    llm_assisted = False
    if (
        latest_investigation is not None
        and latest_investigation.investigation_status == InvestigationStatus.COMPLETED.value
        and latest_investigation.ai_provider not in {None, "rule_based_fallback"}
    ):
        llm_assisted = True
        recs = latest_investigation.recovery_recommendations or []
        if recs and isinstance(recs[0], dict):
            llm_recommended_key = recs[0].get("runbook_key")

    candidates: list[dict[str, Any]] = []
    for rb in runbooks:
        if not rb.is_enabled:
            continue

        # 1. Incident category compatibility (0..25)
        cats = set(rb.supported_incident_categories or [])
        cat_match = incident.category in cats
        category_score = 25 if cat_match else (10 if rb.is_diagnostic_only else 0)

        # 2. Service type compatibility (0..20)
        svc_types = set(rb.supported_service_types or [])
        svc_type = service.service_type if service is not None else None
        svc_match = svc_type in svc_types if svc_type else False
        service_score = 20 if svc_match else (10 if rb.is_diagnostic_only else 0)

        # 3. Evidence relevance (0..25)
        req_ev = set(rb.required_evidence_types or [])
        missing_evidence = [et for et in req_ev if et not in evidence_types]
        if not evidence_rows:
            evidence_score = 0
        elif not missing_evidence:
            evidence_score = 25
        elif len(missing_evidence) < len(req_ev):
            evidence_score = 15
        else:
            evidence_score = 8

        # Reduce evidence relevance if investigation explicitly flagged insufficient evidence
        if (
            latest_investigation is not None
            and latest_investigation.investigation_status == InvestigationStatus.INSUFFICIENT_EVIDENCE.value
        ):
            evidence_score = min(evidence_score, 10)

        # 4. Capability validation (0..20)
        cap_validation = validate_environment_capabilities(
            db,
            organization_id=incident.organization_id,
            environment_id=incident.environment_id,
            required_capabilities=list(rb.required_capabilities or []),
        )
        capability_score = 20 if cap_validation["all_required_satisfied"] else 0

        # 5. Historical verified outcomes (0..10)
        matching_verified = sum(
            1 for item in history["items"]
            if item.get("runbook_id") == str(rb.id) and item.get("verification_status") == VerificationStatus.VERIFIED.value
        )
        history_score = min(10, matching_verified * 5)

        total_score = category_score + service_score + evidence_score + capability_score + history_score

        # Eligibility rules:
        # - Missing mandatory capabilities => ineligible
        # - Non-diagnostic runbooks require category & service compatibility and non-zero evidence
        eligible = True
        ineligible_reasons: list[str] = []
        if not cap_validation["all_required_satisfied"]:
            eligible = False
            ineligible_reasons.append(
                f"Missing required capability: {', '.join(cap_validation['missing_capabilities'])}"
            )
        if not rb.is_diagnostic_only and not cat_match:
            eligible = False
            ineligible_reasons.append(f"Incident category '{incident.category}' is not supported by this runbook.")
        if not rb.is_diagnostic_only and svc_type and not svc_match:
            eligible = False
            ineligible_reasons.append(f"Service type '{svc_type}' is not supported by this runbook.")
        if not rb.is_diagnostic_only and not evidence_rows:
            eligible = False
            ineligible_reasons.append("No technical evidence recorded yet.")

        # Exclude totally irrelevant non-diagnostic runbooks unless they have some category or service match
        if not rb.is_diagnostic_only and category_score == 0 and service_score == 0:
            continue

        explanation_parts = [
            f"Category fit: {category_score}/25",
            f"Service type fit: {service_score}/20",
            f"Evidence relevance: {evidence_score}/25",
            f"Capability validation: {capability_score}/20",
            f"Verified history: {history_score}/10",
        ]
        if llm_recommended_key == rb.runbook_key:
            explanation_parts.append("Aligned with Stage 4 AI investigation recommendation.")

        candidates.append(
            {
                "runbook_id": str(rb.id),
                "runbook_key": rb.runbook_key,
                "runbook_name": rb.name,
                "runbook_version": rb.version,
                "is_diagnostic_only": rb.is_diagnostic_only,
                "risk_level": rb.risk_level,
                "approval_required": rb.approval_required,
                "rollback_available": rb.rollback_available,
                "match_score": total_score,
                "score_breakdown": {
                    "incident_category_compatibility": category_score,
                    "service_type_compatibility": service_score,
                    "evidence_relevance": evidence_score,
                    "supported_capability": capability_score,
                    "verified_history": history_score,
                },
                "match_explanation": "; ".join(explanation_parts),
                "supporting_evidence": evidence_ids,
                "required_capabilities": list(rb.required_capabilities or []),
                "missing_capabilities": cap_validation["missing_capabilities"],
                "missing_evidence": missing_evidence,
                "capability_validation": cap_validation,
                "eligible": eligible,
                "ineligible_reasons": ineligible_reasons,
                "llm_recommended": llm_recommended_key == rb.runbook_key,
            }
        )

    candidates.sort(key=lambda c: (c["eligible"], c["match_score"], not c["is_diagnostic_only"]), reverse=True)

    return {
        "planning_source": "llm_assisted" if llm_assisted else "rule_based",
        "candidates": candidates[:5],
        "historical_recovery": history,
    }
