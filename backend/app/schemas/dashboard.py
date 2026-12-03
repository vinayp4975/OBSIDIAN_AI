from typing import Optional
from pydantic import BaseModel
from app.schemas.incident import IncidentResponse


class ServiceHealthDistribution(BaseModel):
    unknown: int = 0
    healthy: int = 0
    degraded: int = 0
    unhealthy: int = 0
    unreachable: int = 0


class SeverityBreakdown(BaseModel):
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


class IncidentTrendPoint(BaseModel):
    date: str
    label: str
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    total: int = 0


class RecoveryStats(BaseModel):
    executed: int = 0
    successful: int = 0
    escalated: int = 0


class DashboardSummaryResponse(BaseModel):
    active_clients: int = 0
    total_services: int
    total_incidents: int
    active_incidents: int
    critical_active_incidents: int
    verified_resolved_incidents: int
    seed_services_count: int
    seed_incidents_count: int
    service_health_distribution: ServiceHealthDistribution
    severity_breakdown: SeverityBreakdown = SeverityBreakdown()
    incident_trend_7d: list[IncidentTrendPoint] = []
    recovery_stats: RecoveryStats = RecoveryStats()
    recent_incidents: list[IncidentResponse]
    mttr_seconds: Optional[float] = None
    automation_success_rate: Optional[float] = None
    ai_accuracy: Optional[float] = None
    metrics_status: str = "unavailable_in_stage_1b"
