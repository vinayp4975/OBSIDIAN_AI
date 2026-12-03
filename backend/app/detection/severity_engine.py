from typing import Optional
from app.models.enums import Criticality, HealthStatus, IncidentSeverity


def assess_severity(
    *,
    service_criticality: str,
    category: str,
    health_status: str,
    dependent_count: int = 0,
    occurrence_count: int = 1,
    error_rate_pct: Optional[float] = None,
) -> tuple[IncidentSeverity, str]:
    """Deterministically classify incident severity with a human-readable explanation."""
    crit = service_criticality.lower()
    is_unavailable = health_status in {HealthStatus.UNHEALTHY.value, HealthStatus.UNREACHABLE.value}

    if crit == Criticality.CRITICAL.value and is_unavailable and (dependent_count > 0 or occurrence_count >= 3):
        return (
            IncidentSeverity.CRITICAL,
            f"Critical service unavailable with {dependent_count} dependent service(s) and {occurrence_count} failed observation(s).",
        )

    if is_unavailable and crit in {Criticality.CRITICAL.value, Criticality.HIGH.value}:
        return (
            IncidentSeverity.HIGH,
            f"High-criticality ({crit}) service is {health_status} ({category}) across {occurrence_count} observation(s).",
        )

    if category == "security_anomaly" and occurrence_count >= 5:
        return (
            IncidentSeverity.HIGH,
            f"Repeated security anomaly pattern detected ({occurrence_count} events) requiring investigation.",
        )

    if is_unavailable or (error_rate_pct is not None and error_rate_pct >= 50.0):
        return (
            IncidentSeverity.MEDIUM,
            f"Localized service failure ({category}) on {crit}-criticality service.",
        )

    if health_status == HealthStatus.DEGRADED.value or category in {"resource_pressure", "latency", "error_burst"}:
        if crit == Criticality.CRITICAL.value and dependent_count > 0:
            return (
                IncidentSeverity.HIGH,
                f"Degradation ({category}) on critical service impacting {dependent_count} dependent service(s).",
            )
        return (
            IncidentSeverity.MEDIUM,
            f"Sustained degradation ({category}) observed on {crit}-criticality service.",
        )

    return (
        IncidentSeverity.LOW,
        f"Warning-level condition ({category}) observed on {crit}-criticality service.",
    )
