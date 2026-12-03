from typing import Any
from app.integrations.llm.schemas import LlmInvestigationOutput


def label_for_support_score(score: int) -> str:
    if score >= 75:
        return "strong_evidence"
    if score >= 50:
        return "moderate_evidence"
    if score >= 25:
        return "limited_evidence"
    return "insufficient_evidence"


def assess_evidence_support(
    *,
    evidence_catalog: list[dict[str, Any]],
    output: LlmInvestigationOutput,
    blast_radius: dict[str, Any],
) -> tuple[int, str, dict[str, Any]]:
    """Deterministic 0-100 engineering evidence-support score (not an AI probability)."""
    cited_ids = set(output.primary_hypothesis.supporting_evidence)
    contradictory_ids = set(output.primary_hypothesis.contradictory_evidence)
    catalog_by_id = {item["evidence_id"]: item for item in evidence_catalog}

    # 1. Evidence relevance & quality (max 30)
    relevance_pts = min(30, len(cited_ids) * 10)

    # 2. Independent corroboration across distinct source_type + source (max 25)
    distinct_sources = {
        (catalog_by_id[eid]["source_type"], catalog_by_id[eid]["source"])
        for eid in cited_ids
        if eid in catalog_by_id
    }
    corroboration_pts = min(25, len(distinct_sources) * 9)

    # 3. Temporal consistency (max 15)
    temporal_pts = 15 if len(cited_ids) >= 2 else (8 if len(cited_ids) == 1 else 0)

    # 4. Dependency consistency (max 15)
    br_sum = blast_radius.get("summary") or {}
    if br_sum.get("observed_affected", 0) > 0:
        dep_pts = 15
    elif br_sum.get("direct_dependents", 0) > 0:
        dep_pts = 10
    else:
        dep_pts = 8 if cited_ids else 0

    # 5. Evidence completeness (max 15)
    missing_count = len(output.missing_evidence)
    completeness_pts = max(0, 15 - (missing_count * 4)) if evidence_catalog else 0

    raw_score = relevance_pts + corroboration_pts + temporal_pts + dep_pts + completeness_pts
    caps_applied: list[str] = []

    if len(distinct_sources) < 2 and raw_score > 45:
        raw_score = 45
        caps_applied.append("Capped at 45: fewer than 2 independent evidence sources")
    if contradictory_ids and raw_score > 55:
        raw_score = 55
        caps_applied.append("Capped at 55: unresolved contradictory evidence present")
    if output.primary_hypothesis.cause_type == "unknown" and raw_score > 40:
        raw_score = 40
        caps_applied.append("Capped at 40: probable cause remains unknown")

    score = max(0, min(100, raw_score))
    label = label_for_support_score(score)

    explanation = {
        "score": score,
        "label": label,
        "model": "deterministic_evidence_support_v1",
        "note": "Engineering evidence-support score based on corroboration and completeness, not a probability of correctness.",
        "factors": {
            "evidence_relevance": {"score": relevance_pts, "max": 30, "cited_count": len(cited_ids)},
            "independent_corroboration": {
                "score": corroboration_pts,
                "max": 25,
                "distinct_sources": len(distinct_sources),
            },
            "temporal_consistency": {"score": temporal_pts, "max": 15},
            "dependency_consistency": {"score": dep_pts, "max": 15},
            "evidence_completeness": {"score": completeness_pts, "max": 15, "missing_items": missing_count},
        },
        "caps_applied": caps_applied,
    }
    return score, label, explanation
