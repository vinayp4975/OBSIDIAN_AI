from typing import Optional
from pydantic import BaseModel
from app.schemas.incident import IncidentResponse


class ServiceHealthDistribution(BaseModel):
    unknown: int = 0
    healthy: int = 0
    degraded: int = 0
    unhealthy: int = 0
    unreachable: int = 0


class DashboardSummaryResponse(BaseModel):
    total_services: int
    total_incidents: int
    active_incidents: int
    critical_active_incidents: int
    verified_resolved_incidents: int
    seed_services_count: int
    seed_incidents_count: int
    service_health_distribution: ServiceHealthDistribution
    recent_incidents: list[IncidentResponse]
    mttr_seconds: Optional[float] = None
    automation_success_rate: Optional[float] = None
    ai_accuracy: Optional[float] = None
    metrics_status: str = "unavailable_in_stage_1b"
