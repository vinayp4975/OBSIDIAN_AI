"""Incident Audit Timeline, Incident & Operations Reports, Genuine PDF (fpdf2) & Safe CSV Exports."""

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from fpdf import FPDF
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.analytics.engine import (
    compute_business_impact,
    compute_incident_intelligence,
    compute_infrastructure_reliability,
    compute_operational_kpis,
    compute_recovery_effectiveness,
)
from app.models.audit import AuditEvent
from app.models.auth import Organization, TargetEnvironment
from app.models.enums import IncidentStatus, VerificationStatus
from app.models.execution import Execution, VerificationResult
from app.models.incident import Evidence, Incident, IncidentEvent
from app.models.integrations import Notification
from app.models.investigation import Investigation
from app.models.recovery import Approval, RecoveryPlan, Runbook, SafetyDecision
from app.models.service import Service


def _safe_csv_cell(val: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR) on untrusted text fields."""
    if val is None:
        return ""
    text = str(val).replace("\x00", " ").strip()
    if text and text[0] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + text
    return text


def build_incident_timeline(db: Session, incident: Incident) -> list[dict[str, Any]]:
    """Chronological lifecycle timeline combining persisted records across all stages."""
    items: list[dict[str, Any]] = [
        {
            "timestamp": incident.detected_at.isoformat(),
            "category": "detection",
            "actor_type": "system",
            "actor_id": incident.source,
            "outcome": "detected",
            "title": f"Incident {incident.incident_number} detected",
            "explanation": incident.title,
            "reference": incident.incident_number,
        }
    ]

    for ev in db.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": ev.created_at.isoformat(),
                "category": ev.event_type,
                "actor_type": ev.actor_type,
                "actor_id": ev.actor_id,
                "outcome": "recorded",
                "title": ev.title,
                "explanation": ev.description or ev.title,
                "reference": str(ev.id),
            }
        )

    for inv in db.scalars(select(Investigation).where(Investigation.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": inv.created_at.isoformat(),
                "category": "investigation",
                "actor_type": "ai_assisted" if inv.ai_model else "system",
                "actor_id": inv.ai_model or "deterministic_engine",
                "outcome": inv.investigation_status,
                "title": f"Investigation revision {inv.revision} ({inv.investigation_status})",
                "explanation": inv.probable_root_cause or inv.summary or "Investigation queued",
                "reference": str(inv.id),
            }
        )

    for plan in db.scalars(select(RecoveryPlan).where(RecoveryPlan.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": plan.created_at.isoformat(),
                "category": "recovery_planning",
                "actor_type": "system",
                "actor_id": "recovery_planner",
                "outcome": plan.status,
                "title": f"Recovery plan revision {plan.plan_revision}",
                "explanation": f"Readiness {plan.readiness_score}/100, risk {plan.risk_level}",
                "reference": str(plan.id),
            }
        )

    for sd in db.scalars(select(SafetyDecision).where(SafetyDecision.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": sd.created_at.isoformat(),
                "category": "safety_gate",
                "actor_type": "system",
                "actor_id": "safety_gate",
                "outcome": sd.decision,
                "title": f"Safety Gate evaluation: {sd.decision}",
                "explanation": (sd.decision_data or {}).get("explanation", sd.decision),
                "reference": str(sd.id),
            }
        )

    for app_row in db.scalars(select(Approval).where(Approval.incident_id == incident.id)).all():
        ts = app_row.decided_at or app_row.requested_at
        items.append(
            {
                "timestamp": ts.isoformat(),
                "category": "approval",
                "actor_type": "human",
                "actor_id": str(app_row.decided_by or "pending"),
                "outcome": app_row.status,
                "title": f"Approval {app_row.status}",
                "explanation": app_row.decision_reason or "Awaiting human decision",
                "reference": str(app_row.id),
            }
        )

    for exe in db.scalars(select(Execution).where(Execution.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": (exe.started_at or exe.created_at).isoformat(),
                "category": "rollback" if exe.is_rollback else "execution",
                "actor_type": exe.trigger_source,
                "actor_id": str(exe.approval_id) if exe.approval_id else exe.trigger_source,
                "outcome": exe.status,
                "title": f"{'Rollback' if exe.is_rollback else 'Recovery'} execution ({exe.status})",
                "explanation": exe.error_summary or f"Mode: {exe.agent_mode}",
                "reference": str(exe.id),
            }
        )

    for ver in db.scalars(select(VerificationResult).where(VerificationResult.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": (ver.completed_at or ver.started_at).isoformat(),
                "category": "verification",
                "actor_type": "system",
                "actor_id": "verification_engine",
                "outcome": ver.verification_status,
                "title": f"Independent verification: {ver.verification_status}",
                "explanation": ver.summary or f"Score {ver.verification_score}/100",
                "reference": str(ver.id),
            }
        )

    for notif in db.scalars(select(Notification).where(Notification.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": notif.created_at.isoformat(),
                "category": "notification",
                "actor_type": "system",
                "actor_id": "notification_engine",
                "outcome": notif.delivery_status,
                "title": notif.title,
                "explanation": notif.message,
                "reference": str(notif.id),
            }
        )

    for aud in db.scalars(select(AuditEvent).where(AuditEvent.incident_id == incident.id)).all():
        items.append(
            {
                "timestamp": aud.created_at.isoformat(),
                "category": "audit",
                "actor_type": aud.actor_type,
                "actor_id": aud.actor_id,
                "outcome": aud.outcome,
                "title": aud.action,
                "explanation": f"{aud.entity_type} ({aud.outcome})",
                "reference": str(aud.id),
            }
        )

    items.sort(key=lambda x: x["timestamp"])
    return items


def build_incident_report(db: Session, incident: Incident) -> dict[str, Any]:
    """Build the 27-section Incident Resolution Report from genuine persisted records."""
    org = db.get(Organization, incident.organization_id) if incident.organization_id else None
    env = db.get(TargetEnvironment, incident.environment_id) if incident.environment_id else None
    svc = db.get(Service, incident.primary_service_id) if incident.primary_service_id else None

    evidence = list(
        db.scalars(
            select(Evidence).where(Evidence.incident_id == incident.id).order_by(Evidence.collected_at.asc()).limit(15)
        ).all()
    )
    inv = db.scalar(
        select(Investigation)
        .where(Investigation.incident_id == incident.id)
        .order_by(desc(Investigation.revision))
        .limit(1)
    )
    plan = db.scalar(
        select(RecoveryPlan)
        .where(RecoveryPlan.incident_id == incident.id)
        .order_by(desc(RecoveryPlan.plan_revision))
        .limit(1)
    )
    runbook = db.get(Runbook, plan.runbook_id) if plan and plan.runbook_id else None
    sd = (
        db.scalar(
            select(SafetyDecision)
            .where(SafetyDecision.recovery_plan_id == plan.id)
            .order_by(desc(SafetyDecision.created_at))
            .limit(1)
        )
        if plan
        else None
    )
    approvals = list(
        db.scalars(select(Approval).where(Approval.incident_id == incident.id).order_by(Approval.requested_at.asc())).all()
    )
    executions = list(
        db.scalars(select(Execution).where(Execution.incident_id == incident.id).order_by(Execution.created_at.asc())).all()
    )
    ver = db.scalar(
        select(VerificationResult)
        .where(VerificationResult.incident_id == incident.id)
        .order_by(desc(VerificationResult.started_at))
        .limit(1)
    )

    is_resolved = incident.status == IncidentStatus.RESOLVED.value
    duration_seconds = (
        int((ver.completed_at - incident.detected_at).total_seconds())
        if ver and ver.verification_status == VerificationStatus.VERIFIED.value and ver.completed_at
        else (
            int((incident.resolved_at - incident.detected_at).total_seconds())
            if incident.resolved_at
            else None
        )
    )

    summary_source = "ai_assisted" if (inv and inv.ai_model) else "rule_based"
    if is_resolved and ver and ver.verification_status == VerificationStatus.VERIFIED.value:
        exec_summary = (
            f"Incident {incident.incident_number} ({incident.category}) on {svc.name if svc else 'service'} "
            f"was independently verified as recovered ({ver.verification_score}/100) in {duration_seconds}s."
        )
    else:
        exec_summary = (
            f"Incident {incident.incident_number} ({incident.category}) on {svc.name if svc else 'service'} "
            f"is currently '{incident.status}' and has NOT been verified as resolved."
        )

    impact = compute_business_impact(
        db,
        org_ids=[incident.organization_id] if incident.organization_id else None,
        env_id=incident.environment_id,
        start_dt=incident.detected_at,
        end_dt=incident.resolved_at or datetime.now(timezone.utc),
    )

    return {
        "report_title": f"OBSIDIAN AI Incident Resolution Report — {incident.incident_number}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary_source": summary_source,
        "incident_reference": incident.incident_number,
        "organization": org.name if org else "Not available",
        "environment": f"{env.name} ({env.environment_type})" if env else "Not available",
        "service": svc.name if svc else "Not available",
        "classification": incident.category,
        "severity": incident.severity,
        "priority": f"Score {incident.priority_score}" if incident.priority_score is not None else "Not scored",
        "detection_timestamp": incident.detected_at.isoformat(),
        "detection_source": incident.source,
        "executive_summary": exec_summary,
        "original_failure_condition": incident.description or incident.title,
        "supporting_evidence": [
            {"type": e.evidence_type, "summary": e.content, "collected_at": e.collected_at.isoformat()} for e in evidence
        ],
        "investigation_findings": inv.summary if inv else "Not available",
        "root_cause_hypothesis": (
            f"{inv.probable_root_cause} (evidence support {inv.evidence_support_score}/100)"
            if inv and inv.probable_root_cause
            else "Not available"
        ),
        "blast_radius": (inv.blast_radius_snapshot if inv and inv.blast_radius_snapshot else None) or "See dependency topology",
        "business_impact": impact,
        "recovery_strategy": f"{runbook.name} v{runbook.version}" if runbook else "Not available",
        "what_if_assessment": (plan.plan_data or {}).get("what_if_simulation") if plan else "Not available",
        "safety_gate_result": sd.decision if sd else "Not available",
        "approval_history": [
            {
                "status": a.status,
                "reason": a.decision_reason,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ]
        or "Not applicable",
        "execution_summary": [
            {
                "id": str(e.id),
                "is_rollback": e.is_rollback,
                "status": e.status,
                "error": e.error_summary,
            }
            for e in executions if not e.is_rollback
        ]
        or "Not available",
        "rollback_details": [
            {"id": str(e.id), "status": e.status, "error": e.error_summary} for e in executions if e.is_rollback
        ]
        or "Not applicable",
        "verification_results": {
            "status": ver.verification_status,
            "score": ver.verification_score,
            "summary": ver.summary,
            "stabilization": f"{ver.stabilization_observed_count}/{ver.stabilization_required_count}",
        }
        if ver
        else "Not available",
        "recovery_attribution": incident.recovery_attribution or (ver.recovery_attribution if ver else "Not available"),
        "resolution_or_escalation_status": incident.escalation_reason or incident.status,
        "observed_recovery_duration_seconds": duration_seconds,
        "limitations": "Evaluated strictly from persisted monitoring, execution, and verification records.",
        "preventive_considerations": (
            f"Monitor recurrence count (currently {incident.recurrence_count}) and verify dependency health."
        ),
        "timeline": build_incident_timeline(db, incident),
    }


def build_operations_report(
    db: Session,
    *,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID],
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    return {
        "report_title": "OBSIDIAN AI Infrastructure Operations Report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary_source": "rule_based",
        "reporting_period": {"start": start_dt.isoformat(), "end": end_dt.isoformat()},
        "kpis": compute_operational_kpis(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt),
        "reliability": compute_infrastructure_reliability(
            db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt
        ),
        "incidents": compute_incident_intelligence(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt),
        "recovery": compute_recovery_effectiveness(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt),
        "business_impact": compute_business_impact(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt),
        "limitations": "Sampled availability reflects recorded HealthCheck probes rather than continuous sub-second telemetry.",
    }


class _ObsidianPDF(FPDF):
    def __init__(self, title_text: str, scope_text: str):
        super().__init__()
        self.title_text = title_text
        self.scope_text = scope_text
        self.alias_nb_pages()

    def header(self) -> None:
        self.set_fill_color(124, 58, 237)
        self.rect(10, 8, 190, 1.2, style="F")
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(17, 24, 39)
        self.cell(0, 7, "OBSIDIAN AI", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 5, self.scope_text[:110], new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}  |  Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", align="C")


def _pdf_ascii(val: Any) -> str:
    return str(val).encode("latin-1", "replace").decode("latin-1")


def render_report_pdf(report_data: dict[str, Any], report_kind: str) -> bytes:
    """Render a genuine paginated PDF document using fpdf2."""
    scope = (
        f"Organization: {report_data.get('organization', 'Scoped')} | Generated: {report_data.get('generated_at', '')[:19]}"
        if report_kind == "incident"
        else f"Period: {report_data.get('reporting_period', {}).get('start', '')[:10]} to {report_data.get('reporting_period', {}).get('end', '')[:10]}"
    )
    pdf = _ObsidianPDF(str(report_data.get("report_title", "OBSIDIAN AI Report")), scope)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(17, 24, 39)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, _pdf_ascii(report_data.get("report_title", "OBSIDIAN AI Report")), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    def add_section(heading: str, body: Any) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(124, 58, 237)
        pdf.cell(pdf.epw, 6, _pdf_ascii(heading), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(31, 41, 55)
        if isinstance(body, list):
            if not body:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5, "Not available", new_x="LMARGIN", new_y="NEXT")
            for item in body[:20]:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5, _pdf_ascii(f"- {item}"), new_x="LMARGIN", new_y="NEXT")
        elif isinstance(body, dict):
            for k, v in body.items():
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5, _pdf_ascii(f"{k}: {v}"), new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5, _pdf_ascii(body if body is not None else "Not available"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    if report_kind == "incident":
        add_section("Executive Summary", f"[{report_data.get('summary_source')}] {report_data.get('executive_summary')}")
        add_section(
            "Incident Metadata",
            {
                "Reference": report_data.get("incident_reference"),
                "Organization": report_data.get("organization"),
                "Environment": report_data.get("environment"),
                "Service": report_data.get("service"),
                "Classification": report_data.get("classification"),
                "Severity / Priority": f"{report_data.get('severity')} / {report_data.get('priority')}",
                "Detected At": report_data.get("detection_timestamp"),
                "Source": report_data.get("detection_source"),
                "Status": report_data.get("resolution_or_escalation_status"),
                "Recovery Attribution": report_data.get("recovery_attribution"),
                "Observed Recovery Duration (s)": report_data.get("observed_recovery_duration_seconds") or "Not available",
            },
        )
        add_section("Original Failure Condition", report_data.get("original_failure_condition"))
        add_section("Investigation & Root Cause", f"{report_data.get('investigation_findings')} | Hypothesis: {report_data.get('root_cause_hypothesis')}")
        add_section("Safety Gate & Recovery Strategy", f"Strategy: {report_data.get('recovery_strategy')} | Safety Gate: {report_data.get('safety_gate_result')}")
        add_section("Independent Verification", report_data.get("verification_results"))
        add_section("Business Impact", report_data.get("business_impact", {}).get("financial_estimate"))
        add_section(
            "Chronological Timeline",
            [f"{t['timestamp'][:19]} [{t['category']}] {t['title']} ({t['outcome']})" for t in report_data.get("timeline", [])],
        )
        add_section("Limitations", report_data.get("limitations"))
    else:
        kpis = report_data.get("kpis", {})
        add_section(
            "Operational KPIs",
            {
                "Total Incidents": kpis.get("total_incidents"),
                "Active Incidents": kpis.get("active_incidents"),
                "Verified Resolved": kpis.get("verified_resolved_incidents"),
                "MTTD (s)": kpis.get("mttd", {}).get("value") if kpis.get("mttd", {}).get("available") else kpis.get("mttd", {}).get("unavailable_reason"),
                "MTTR (s)": kpis.get("mttr", {}).get("value") if kpis.get("mttr", {}).get("available") else kpis.get("mttr", {}).get("unavailable_reason"),
                "Verified Automation Success (%)": kpis.get("verified_automation_success_rate", {}).get("value") or "No qualifying history",
                "Observed Availability (%)": kpis.get("observed_availability", {}).get("value") or "No observations",
            },
        )
        add_section("Recovery Funnel", report_data.get("recovery", {}).get("funnel"))
        add_section("Business Impact Summary", report_data.get("business_impact", {}).get("financial_estimate"))
        add_section("Limitations", report_data.get("limitations"))

    raw = pdf.output()
    return bytes(raw)


def render_csv_export(
    db: Session,
    *,
    dataset: str,
    org_ids: Optional[list[uuid.UUID]],
    env_id: Optional[uuid.UUID],
    start_dt: datetime,
    end_dt: datetime,
) -> tuple[str, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)

    if dataset == "incidents":
        writer.writerow(["incident_number", "title", "category", "severity", "status", "source", "detected_at", "resolved_at", "recurrence_count"])
        stmt = select(Incident).where(Incident.detected_at >= start_dt, Incident.detected_at <= end_dt).order_by(desc(Incident.detected_at)).limit(1000)
        if org_ids is not None:
            stmt = stmt.where(Incident.organization_id.in_(org_ids))
        if env_id is not None:
            stmt = stmt.where(Incident.environment_id == env_id)
        for r in db.scalars(stmt).all():
            writer.writerow([
                _safe_csv_cell(r.incident_number),
                _safe_csv_cell(r.title),
                _safe_csv_cell(r.category),
                _safe_csv_cell(r.severity),
                _safe_csv_cell(r.status),
                _safe_csv_cell(r.source),
                _safe_csv_cell(r.detected_at.isoformat()),
                _safe_csv_cell(r.resolved_at.isoformat() if r.resolved_at else ""),
                r.recurrence_count,
            ])
        return buf.getvalue(), "obsidian_incidents.csv"

    if dataset == "executions":
        writer.writerow(["execution_id", "incident_id", "agent_mode", "is_rollback", "status", "started_at", "completed_at", "error_summary"])
        stmt = select(Execution).where(Execution.created_at >= start_dt, Execution.created_at <= end_dt).order_by(desc(Execution.created_at)).limit(1000)
        if org_ids is not None:
            stmt = stmt.where(Execution.organization_id.in_(org_ids))
        if env_id is not None:
            stmt = stmt.where(Execution.environment_id == env_id)
        for r in db.scalars(stmt).all():
            writer.writerow([
                _safe_csv_cell(r.id),
                _safe_csv_cell(r.incident_id),
                _safe_csv_cell(r.agent_mode),
                r.is_rollback,
                _safe_csv_cell(r.status),
                _safe_csv_cell(r.started_at.isoformat() if r.started_at else ""),
                _safe_csv_cell(r.completed_at.isoformat() if r.completed_at else ""),
                _safe_csv_cell(r.error_summary),
            ])
        return buf.getvalue(), "obsidian_executions.csv"

    if dataset == "verifications":
        writer.writerow(["verification_id", "incident_id", "status", "score", "attribution", "stabilization", "started_at", "completed_at"])
        stmt = select(VerificationResult).where(VerificationResult.started_at >= start_dt, VerificationResult.started_at <= end_dt).order_by(desc(VerificationResult.started_at)).limit(1000)
        if org_ids is not None:
            stmt = stmt.where(VerificationResult.organization_id.in_(org_ids))
        if env_id is not None:
            stmt = stmt.where(VerificationResult.environment_id == env_id)
        for r in db.scalars(stmt).all():
            writer.writerow([
                _safe_csv_cell(r.id),
                _safe_csv_cell(r.incident_id),
                _safe_csv_cell(r.verification_status),
                r.verification_score,
                _safe_csv_cell(r.recovery_attribution),
                f"{r.stabilization_observed_count}/{r.stabilization_required_count}",
                _safe_csv_cell(r.started_at.isoformat()),
                _safe_csv_cell(r.completed_at.isoformat() if r.completed_at else ""),
            ])
        return buf.getvalue(), "obsidian_verifications.csv"

    if dataset == "reliability":
        rel = compute_infrastructure_reliability(db, org_ids=org_ids, env_id=env_id, start_dt=start_dt, end_dt=end_dt)
        writer.writerow(["service_name", "service_type", "health_status", "observed_availability_pct", "total_observations", "avg_latency_ms", "incident_count", "verified_recovery_count"])
        for s in rel["services"]:
            writer.writerow([
                _safe_csv_cell(s["service_name"]),
                _safe_csv_cell(s["service_type"]),
                _safe_csv_cell(s["health_status"]),
                s["observed_availability_pct"] if s["observed_availability_pct"] is not None else "Not available",
                s["total_observations"],
                s["avg_latency_ms"] if s["avg_latency_ms"] is not None else "",
                s["incident_count"],
                s["verified_recovery_count"],
            ])
        return buf.getvalue(), "obsidian_reliability.csv"

    if dataset == "audit":
        writer.writerow(["created_at", "actor_type", "actor_id", "action", "entity_type", "outcome"])
        stmt = select(AuditEvent).where(AuditEvent.created_at >= start_dt, AuditEvent.created_at <= end_dt).order_by(desc(AuditEvent.created_at)).limit(1000)
        if org_ids is not None:
            stmt = stmt.where(AuditEvent.organization_id.in_(org_ids))
        for r in db.scalars(stmt).all():
            writer.writerow([
                _safe_csv_cell(r.created_at.isoformat()),
                _safe_csv_cell(r.actor_type),
                _safe_csv_cell(r.actor_id),
                _safe_csv_cell(r.action),
                _safe_csv_cell(r.entity_type),
                _safe_csv_cell(r.outcome),
            ])
        return buf.getvalue(), "obsidian_audit_events.csv"

    raise ValueError(f"Unsupported CSV export dataset: {dataset}")
