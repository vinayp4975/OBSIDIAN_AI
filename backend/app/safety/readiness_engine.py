from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from app.models.incident import Evidence
from app.models.recovery import RecoveryPlan, Runbook


def readiness_label_for_score(score: int) -> str:
    if score >= 90:
        return "High readiness"
    if score >= 70:
        return "Conditional readiness"
    if score >= 40:
        return "Limited readiness"
    return "Insufficient readiness"


def calculate_readiness_score(
    *,
    evidence_rows: list[Evidence],
    max_evidence_age_minutes: int,
    min_evidence_count: int,
    runbook: Optional[Runbook],
    selected_candidate: Optional[dict[str, Any]],
    preconditions: list[dict[str, Any]],
    capability_validation: dict[str, Any],
    what_if: dict[str, Any],
    rollback_status: str,
) -> dict[str, Any]:
    """Deterministic 0..100 engineering readiness score.

    Factors:
      - Evidence sufficiency and freshness: 0..25
      - Runbook compatibility:              0..15
      - Mandatory preconditions:            0..20
      - Validated infrastructure capability:0..15
      - Dependency and impact assessment:   0..15
      - Rollback and verification readiness:0..10
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=max_evidence_age_minutes)
    fresh_evidence = [e for e in evidence_rows if (e.observed_at or e.collected_at) >= cutoff]

    deductions: list[str] = []

    # 1. Evidence sufficiency & freshness (0..25)
    if len(evidence_rows) < min_evidence_count:
        evidence_score = 0
        deductions.append(f"Fewer than {min_evidence_count} technical observation(s) recorded.")
    elif not fresh_evidence:
        evidence_score = 10
        deductions.append(f"All observations are older than {max_evidence_age_minutes} minutes.")
    else:
        evidence_score = 25

    # 2. Runbook compatibility (0..15)
    if runbook is None:
        runbook_score = 0
        deductions.append("No compatible runbook selected.")
    elif selected_candidate and selected_candidate.get("match_score", 0) >= 60:
        runbook_score = 15
    else:
        runbook_score = 8
        deductions.append("Partial runbook compatibility match.")

    # 3. Mandatory preconditions (0..20)
    mandatory = [p for p in preconditions if p.get("mandatory")]
    if not mandatory:
        precondition_score = 10
    else:
        satisfied = sum(1 for p in mandatory if p.get("status") == "satisfied")
        if satisfied == len(mandatory):
            precondition_score = 20
        elif satisfied > 0:
            precondition_score = int(round(20 * (satisfied / len(mandatory))))
            deductions.append("One or more mandatory preconditions are unsatisfied or unknown.")
        else:
            precondition_score = 0
            deductions.append("All mandatory preconditions are unsatisfied or unknown.")

    # 4. Validated infrastructure capability (0..15)
    if runbook is not None and runbook.is_diagnostic_only:
        capability_score = 15
    elif capability_validation.get("all_required_satisfied"):
        capability_score = 15
    else:
        capability_score = 0
        deductions.append("Required infrastructure capability is missing or unverified.")

    # 5. Dependency and impact assessment (0..15)
    if what_if.get("origin_service") is None:
        impact_score = 5
        deductions.append("Target service topology is not registered.")
    elif what_if.get("unhealthy_upstream_dependencies"):
        impact_score = 8
        deductions.append("Upstream dependencies are currently unhealthy.")
    else:
        impact_score = 15

    # 6. Rollback and verification readiness (0..10)
    has_verification = bool(runbook and runbook.verification_requirements)
    if rollback_status in {"available", "not_applicable"} and has_verification:
        rollback_score = 10
    elif has_verification:
        rollback_score = 5
        deductions.append("Automated rollback is unavailable for this action.")
    else:
        rollback_score = 0
        deductions.append("Rollback and verification metadata incomplete.")

    total = max(0, min(100, evidence_score + runbook_score + precondition_score + capability_score + impact_score + rollback_score))
    return {
        "score": total,
        "label": readiness_label_for_score(total),
        "breakdown": {
            "evidence_sufficiency_and_freshness": evidence_score,
            "runbook_compatibility": runbook_score,
            "mandatory_preconditions": precondition_score,
            "validated_capability": capability_score,
            "dependency_and_impact_assessment": impact_score,
            "rollback_and_verification_readiness": rollback_score,
        },
        "deductions": deductions,
        "disclaimer": "Engineering readiness indicator only; not a statistical probability of recovery success.",
    }
