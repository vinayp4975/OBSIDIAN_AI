from typing import Any, Optional
from app.models.enums import Criticality, IncidentSeverity

_SEVERITY_POINTS = {
    IncidentSeverity.CRITICAL.value: 35,
    IncidentSeverity.HIGH.value: 26,
    IncidentSeverity.MEDIUM.value: 16,
    IncidentSeverity.LOW.value: 8,
}

_CRITICALITY_POINTS = {
    Criticality.CRITICAL.value: 25,
    Criticality.HIGH.value: 18,
    Criticality.MEDIUM.value: 11,
    Criticality.LOW.value: 5,
}


def priority_band_for_score(score: int) -> str:
    if score >= 85:
        return "P0"
    if score >= 65:
        return "P1"
    if score >= 40:
        return "P2"
    return "P3"


def compute_priority_score(
    *,
    severity: str,
    service_criticality: str,
    dependent_count: int = 0,
    occurrence_count: int = 1,
    duration_minutes: float = 0.0,
    error_rate_pct: Optional[float] = None,
    degradation_ratio: Optional[float] = None,
) -> tuple[int, str, dict[str, Any]]:
    """Compute transparent 0-100 incident priority score and factor breakdown."""
    sev_pts = _SEVERITY_POINTS.get(severity.lower(), 12)
    crit_pts = _CRITICALITY_POINTS.get(service_criticality.lower(), 11)
    dep_pts = min(20, max(0, dependent_count) * 7)

    # Persistence & duration (max 10)
    persistence_from_occ = min(5, max(0, occurrence_count - 1))
    persistence_from_time = min(5, int(max(0.0, duration_minutes) // 2))
    persistence_pts = min(10, persistence_from_occ + persistence_from_time)

    # Error frequency / degradation intensity (max 10) — honest about missing telemetry
    if error_rate_pct is not None:
        intensity_pts = min(10, max(0, round((error_rate_pct / 100.0) * 10)))
        intensity_note = f"Based on observed error rate ({error_rate_pct:.1f}%)"
    elif degradation_ratio is not None:
        intensity_pts = min(10, max(0, round(min(2.0, degradation_ratio) * 5)))
        intensity_note = f"Based on observed degradation ratio ({degradation_ratio:.2f}x threshold)"
    else:
        intensity_pts = 0
        intensity_note = "Unavailable (insufficient observation volume)"

    total = max(0, min(100, sev_pts + crit_pts + dep_pts + persistence_pts + intensity_pts))
    band = priority_band_for_score(total)

    breakdown = {
        "total_score": total,
        "priority_band": band,
        "model": "deterministic_heuristic_v1",
        "factors": {
            "severity": {"score": sev_pts, "max": 35, "value": severity},
            "service_criticality": {"score": crit_pts, "max": 25, "value": service_criticality},
            "dependency_impact": {"score": dep_pts, "max": 20, "dependent_services": dependent_count},
            "persistence_and_duration": {
                "score": persistence_pts,
                "max": 10,
                "occurrence_count": occurrence_count,
                "duration_minutes": round(max(0.0, duration_minutes), 2),
            },
            "error_or_degradation_intensity": {
                "score": intensity_pts,
                "max": 10,
                "note": intensity_note,
            },
        },
    }
    return total, band, breakdown
