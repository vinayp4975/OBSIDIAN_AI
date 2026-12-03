import re
from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.models.enums import IncidentStatus, InvestigationStatus, VerificationStatus
from app.models.execution import VerificationResult
from app.models.incident import Incident
from app.models.investigation import Investigation
from app.models.service import Service

_WORD_RE = re.compile(r"[a-z0-9_]{3,}")


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    return set(_WORD_RE.findall(text.lower()))


def retrieve_similar_incidents(
    db: Session,
    incident: Incident,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve bounded, org-isolated historical incident matches using deterministic scoring."""
    stmt = (
        select(Incident)
        .where(Incident.id != incident.id)
        .order_by(desc(Incident.detected_at))
        .limit(100)
    )
    if incident.organization_id is None:
        stmt = stmt.where(Incident.organization_id.is_(None))
    else:
        stmt = stmt.where(Incident.organization_id == incident.organization_id)

    candidates = db.scalars(stmt).all()
    if not candidates:
        return []

    origin_service = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None
    origin_tokens = _tokenize(incident.title) | _tokenize(incident.description)

    scored: list[tuple[int, Incident, list[str]]] = []
    for cand in candidates:
        score = 0
        reasons: list[str] = []

        if incident.category and cand.category == incident.category:
            score += 30
            reasons.append(f"Same category ({cand.category})")
        if incident.detection_rule and cand.detection_rule == incident.detection_rule:
            score += 25
            reasons.append(f"Same detection rule ({cand.detection_rule})")
        if incident.primary_service_id and cand.primary_service_id == incident.primary_service_id:
            score += 20
            reasons.append("Same primary service")
        elif origin_service and cand.primary_service_id:
            cand_svc = db.get(Service, cand.primary_service_id)
            if cand_svc and cand_svc.service_type == origin_service.service_type:
                score += 15
                reasons.append(f"Same service type ({cand_svc.service_type})")

        cand_tokens = _tokenize(cand.title) | _tokenize(cand.description)
        overlap = origin_tokens & cand_tokens
        if overlap:
            score += min(15, len(overlap) * 5)
            reasons.append(f"Matching terms: {', '.join(sorted(overlap)[:4])}")

        if score >= 20:
            scored.append((score, cand, reasons))

    scored.sort(key=lambda item: (item[0], item[1].detected_at), reverse=True)

    results: list[dict[str, Any]] = []
    for score, cand, reasons in scored[:limit]:
        latest_inv = db.scalar(
            select(Investigation)
            .where(
                Investigation.incident_id == cand.id,
                Investigation.investigation_status == InvestigationStatus.COMPLETED.value,
            )
            .order_by(desc(Investigation.completed_at))
            .limit(1)
        )
        verified = db.scalar(
            select(VerificationResult)
            .where(
                VerificationResult.incident_id == cand.id,
                VerificationResult.verification_status == VerificationStatus.VERIFIED.value,
            )
            .order_by(desc(VerificationResult.completed_at))
            .limit(1)
        )
        is_resolved = cand.status == IncidentStatus.RESOLVED.value
        outcome = (
            "verified_recovery"
            if is_resolved and verified is not None
            else "resolved"
            if is_resolved
            else f"unresolved ({cand.status})"
        )
        results.append(
            {
                "incident_id": str(cand.id),
                "incident_number": cand.incident_number,
                "title": cand.title,
                "category": cand.category,
                "severity": cand.severity,
                "status": cand.status,
                "similarity_score": min(100, score),
                "similarity_reasons": reasons,
                "previous_hypothesis": latest_inv.probable_root_cause if latest_inv else None,
                "outcome": outcome,
                "verified_recovery": bool(is_resolved and verified is not None),
                "detected_at": cand.detected_at.isoformat(),
                "resolved_at": cand.resolved_at.isoformat() if cand.resolved_at else None,
            }
        )
    return results
