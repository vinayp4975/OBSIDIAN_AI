import uuid
from datetime import datetime
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.analytics.engine import (
    compute_business_impact,
    compute_incident_intelligence,
    compute_infrastructure_reliability,
    compute_operational_kpis,
    compute_platform_analytics,
    compute_recovery_effectiveness,
    parse_period_bounds,
)
from app.analytics.reporting import (
    build_incident_report,
    build_incident_timeline,
    build_operations_report,
    render_csv_export,
    render_report_pdf,
)
from app.core.auth import (
    AuthenticatedUser,
    assert_organization_access,
    get_current_user,
    require_csrf,
    require_project_admin,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models.analytics import (
    BusinessCostModel,
    BusinessServiceMapping,
    ReliabilityObjective,
    ReportAuditRecord,
)
from app.models.incident import Incident
from app.models.service import Service
from app.services.audit_service import record_audit_event
from app.services.org_scope import resolve_read_org_ids, resolve_write_org_and_env
from app.utils.responses import success_response

router = APIRouter(prefix="/v1/analytics", tags=["analytics"])


class BusinessMappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: Optional[uuid.UUID] = None
    service_id: uuid.UUID
    business_function_name: str = Field(..., min_length=2, max_length=200)
    business_criticality: Literal["low", "medium", "high", "critical"] = "high"
    impact_description: Optional[str] = Field(default=None, max_length=1000)
    operating_hours: str = Field(default="24x7", max_length=80)
    is_demo_data: bool = False


class CostModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    currency: str = Field(default="USD", min_length=3, max_length=10)
    cost_per_minute: float = Field(..., ge=0.0, le=1_000_000.0)
    cost_per_transaction: Optional[float] = Field(default=None, ge=0.0, le=1_000_000.0)
    assumptions: Optional[str] = Field(default=None, max_length=2000)
    is_demo_estimate: bool = False


class ReliabilityObjectiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: Optional[uuid.UUID] = None
    environment_id: Optional[uuid.UUID] = None
    target_availability_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    target_mttd_seconds: Optional[int] = Field(default=None, ge=1, le=86400)
    target_mttr_seconds: Optional[int] = Field(default=None, ge=1, le=86400)


@router.get("/overview")
def get_analytics_overview(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(
        compute_operational_kpis(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    )


@router.get("/reliability")
def get_analytics_reliability(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(
        compute_infrastructure_reliability(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    )


@router.get("/incidents")
def get_analytics_incidents(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    service_id: Optional[uuid.UUID] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(
        compute_incident_intelligence(
            db,
            org_ids=org_ids,
            env_id=environment_id,
            start_dt=start_dt,
            end_dt=end_dt,
            service_id=service_id,
            severity=severity,
            category=category,
            status=status,
        )
    )


@router.get("/recovery")
def get_analytics_recovery(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(
        compute_recovery_effectiveness(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    )


@router.get("/business-impact")
def get_analytics_business_impact(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(
        compute_business_impact(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    )


@router.get("/business-mappings")
def list_business_mappings(
    organization_id: Optional[uuid.UUID] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    stmt = select(BusinessServiceMapping)
    if org_ids is not None:
        stmt = stmt.where(BusinessServiceMapping.organization_id.in_(org_ids))
    rows = db.scalars(stmt).all()
    return success_response(
        {
            "items": [
                {
                    "id": str(r.id),
                    "service_id": str(r.service_id),
                    "business_function_name": r.business_function_name,
                    "business_criticality": r.business_criticality,
                    "impact_description": r.impact_description,
                    "operating_hours": r.operating_hours,
                    "is_demo_data": r.is_demo_data,
                }
                for r in rows
            ]
        }
    )


@router.put("/business-mappings")
def upsert_business_mapping(
    payload: BusinessMappingRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    svc = db.get(Service, payload.service_id)
    if svc is None:
        raise AppError("Service not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, svc.organization_id)

    row = db.scalar(select(BusinessServiceMapping).where(BusinessServiceMapping.service_id == svc.id))
    if row is None:
        row = BusinessServiceMapping(
            organization_id=svc.organization_id,
            environment_id=svc.environment_id,
            service_id=svc.id,
            business_function_name=payload.business_function_name,
            business_criticality=payload.business_criticality,
            impact_description=payload.impact_description,
            operating_hours=payload.operating_hours,
            is_demo_data=payload.is_demo_data,
        )
        db.add(row)
    else:
        row.business_function_name = payload.business_function_name
        row.business_criticality = payload.business_criticality
        row.impact_description = payload.impact_description
        row.operating_hours = payload.operating_hours
        row.is_demo_data = payload.is_demo_data
    db.flush()
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="analytics.business_mapping_updated",
        entity_type="business_service_mapping",
        entity_id=str(row.id),
        organization_id=svc.organization_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"id": str(row.id), "service_id": str(row.service_id), "business_function_name": row.business_function_name})


@router.put("/cost-model")
def upsert_cost_model(
    payload: CostModelRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, env_id = resolve_write_org_and_env(current_user, payload.organization_id, payload.environment_id, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    row = db.scalar(
        select(BusinessCostModel).where(
            BusinessCostModel.organization_id == org_id,
            BusinessCostModel.environment_id == env_id,
        )
    )
    if row is None:
        row = BusinessCostModel(
            organization_id=org_id,
            environment_id=env_id,
            currency=payload.currency.upper(),
            cost_per_minute=payload.cost_per_minute,
            cost_per_transaction=payload.cost_per_transaction,
            assumptions=payload.assumptions,
            is_demo_estimate=payload.is_demo_estimate,
            is_enabled=True,
        )
        db.add(row)
    else:
        row.currency = payload.currency.upper()
        row.cost_per_minute = payload.cost_per_minute
        row.cost_per_transaction = payload.cost_per_transaction
        row.assumptions = payload.assumptions
        row.is_demo_estimate = payload.is_demo_estimate
        row.is_enabled = True
    db.flush()
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="analytics.cost_model_updated",
        entity_type="business_cost_model",
        entity_id=str(row.id),
        organization_id=org_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"id": str(row.id), "currency": row.currency, "cost_per_minute": row.cost_per_minute})


@router.put("/objectives")
def upsert_reliability_objectives(
    payload: ReliabilityObjectiveRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    org_id, env_id = resolve_write_org_and_env(current_user, payload.organization_id, payload.environment_id, db)
    if org_id is None:
        raise AppError("organization_id is required", status_code=422, code="ORG_REQUIRED")

    row = db.scalar(
        select(ReliabilityObjective).where(
            ReliabilityObjective.organization_id == org_id,
            ReliabilityObjective.environment_id == env_id,
        )
    )
    if row is None:
        row = ReliabilityObjective(
            organization_id=org_id,
            environment_id=env_id,
            target_availability_pct=payload.target_availability_pct,
            target_mttd_seconds=payload.target_mttd_seconds,
            target_mttr_seconds=payload.target_mttr_seconds,
        )
        db.add(row)
    else:
        row.target_availability_pct = payload.target_availability_pct
        row.target_mttd_seconds = payload.target_mttd_seconds
        row.target_mttr_seconds = payload.target_mttr_seconds
    db.flush()
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="analytics.reliability_objectives_updated",
        entity_type="reliability_objective",
        entity_id=str(row.id),
        organization_id=org_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return success_response({"id": str(row.id)})


@router.get("/incidents/{incident_id}/timeline")
def get_incident_audit_timeline(
    incident_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inc.organization_id)
    return success_response({"incident_number": inc.incident_number, "timeline": build_incident_timeline(db, inc)})


@router.get("/reports/incident/{incident_id}")
def get_incident_report(
    incident_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inc.organization_id)
    rep = build_incident_report(db, inc)
    db.add(
        ReportAuditRecord(
            organization_id=inc.organization_id,
            environment_id=inc.environment_id,
            incident_id=inc.id,
            report_type="incident_resolution",
            export_format="json",
            summary_source=rep["summary_source"],
            generated_by=current_user.actor_id,
        )
    )
    db.commit()
    return success_response(rep)


@router.get("/reports/incident/{incident_id}/pdf")
def download_incident_report_pdf(
    incident_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise AppError("Incident not found", status_code=404, code="NOT_FOUND")
    assert_organization_access(current_user, inc.organization_id)
    rep = build_incident_report(db, inc)
    pdf_bytes = render_report_pdf(rep, "incident")
    db.add(
        ReportAuditRecord(
            organization_id=inc.organization_id,
            environment_id=inc.environment_id,
            incident_id=inc.id,
            report_type="incident_resolution",
            export_format="pdf",
            summary_source=rep["summary_source"],
            generated_by=current_user.actor_id,
        )
    )
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="report.incident_pdf_generated",
        entity_type="incident",
        entity_id=str(inc.id),
        organization_id=inc.organization_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="OBSIDIAN_{inc.incident_number}_Report.pdf"'},
    )


@router.get("/reports/operations")
def get_operations_report(
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    rep = build_operations_report(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    return success_response(rep)


@router.get("/reports/operations/pdf")
def download_operations_report_pdf(
    request: Request,
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    rep = build_operations_report(db, org_ids=org_ids, env_id=environment_id, start_dt=start_dt, end_dt=end_dt)
    pdf_bytes = render_report_pdf(rep, "operations")
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="report.operations_pdf_generated",
        entity_type="report",
        entity_id="operations",
        organization_id=org_ids[0] if org_ids else None,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="OBSIDIAN_Operations_Report.pdf"'},
    )


@router.get("/exports/{dataset}.csv")
def export_csv_dataset(
    dataset: Literal["incidents", "executions", "verifications", "reliability", "audit"],
    request: Request,
    organization_id: Optional[uuid.UUID] = None,
    environment_id: Optional[uuid.UUID] = None,
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_ids = resolve_read_org_ids(current_user, organization_id)
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    csv_text, filename = render_csv_export(
        db,
        dataset=dataset,
        org_ids=org_ids,
        env_id=environment_id,
        start_dt=start_dt,
        end_dt=end_dt,
    )
    record_audit_event(
        db,
        actor_type=current_user.actor_type,
        actor_id=current_user.actor_id,
        action="report.csv_exported",
        entity_type="csv_export",
        entity_id=dataset,
        organization_id=org_ids[0] if org_ids else None,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/platform")
def get_platform_analytics(
    period: str = Query(default="7d"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    _admin: AuthenticatedUser = Depends(require_project_admin),
    db: Session = Depends(get_db),
):
    start_dt, end_dt, _ = parse_period_bounds(period, start_date, end_date)
    return success_response(compute_platform_analytics(db, start_dt=start_dt, end_dt=end_dt))
