from typing import Any
from app.integrations.llm.schemas import LlmInvestigationOutput


def validate_evidence_citations(
    output: LlmInvestigationOutput,
    evidence_catalog: list[dict[str, Any]],
) -> tuple[LlmInvestigationOutput, list[str]]:
    """Validate all cited E### IDs against evidence_catalog and strip nonexistent citations."""
    valid_ids = {item["evidence_id"] for item in evidence_catalog}
    invalid_found: list[str] = []

    def _filter_refs(refs: list[str]) -> list[str]:
        kept: list[str] = []
        for ref in refs:
            if ref in valid_ids:
                if ref not in kept:
                    kept.append(ref)
            else:
                invalid_found.append(ref)
        return kept

    output.primary_hypothesis.supporting_evidence = _filter_refs(output.primary_hypothesis.supporting_evidence)
    output.primary_hypothesis.contradictory_evidence = _filter_refs(output.primary_hypothesis.contradictory_evidence)

    for alt in output.alternative_hypotheses:
        alt.supporting_evidence = _filter_refs(alt.supporting_evidence)
        alt.contradictory_evidence = _filter_refs(alt.contradictory_evidence)

    for rec in output.recovery_recommendations:
        rec.supporting_evidence = _filter_refs(rec.supporting_evidence)
        rec.human_review_required = True  # Enforce advisory safety gate

    if invalid_found:
        unique_invalid = sorted(set(invalid_found))
        note = f"Filtered unverified evidence reference(s): {', '.join(unique_invalid)}"
        if note not in output.uncertainties and len(output.uncertainties) < 10:
            output.uncertainties.append(note)

    if not output.primary_hypothesis.supporting_evidence and output.primary_hypothesis.cause_type != "unknown":
        output.primary_hypothesis.cause_type = "unknown"
        limitation = "Downgraded to unknown: no verified supporting evidence citations remain after validation."
        if limitation not in output.primary_hypothesis.limitations and len(output.primary_hypothesis.limitations) < 10:
            output.primary_hypothesis.limitations.append(limitation)

    return output, sorted(set(invalid_found))
