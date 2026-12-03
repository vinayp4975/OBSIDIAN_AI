import { BookOpenCheck, BrainCircuit, CheckSquare, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { listIncidentEvidence, listIncidents } from '../../services/operationsService';
import type { EvidenceItem } from '../../types/operations';
import type { IncidentSummaryItem } from '../../types/system';

export function ClientInvestigationPage() {
  const { activeOrgId } = useAuth();
  const [incidents, setIncidents] = useState<IncidentSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);

  useEffect(() => {
    void listIncidents({ organization_id: activeOrgId ?? undefined, limit: 20 })
      .then((res) => {
        setIncidents(res.items);
        setSelectedId(res.items[0]?.id ?? '');
      })
      .catch(() => {});
  }, [activeOrgId]);

  useEffect(() => {
    if (!selectedId) {
      setEvidence([]);
      return;
    }
    void listIncidentEvidence(selectedId)
      .then((res) => setEvidence(res.items))
      .catch(() => {});
  }, [selectedId]);

  return (
    <PageShell
      eyebrow="AI INVESTIGATION"
      title="AI Investigation"
      description="Review authorized supporting evidence, probable root causes, and affected services."
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs lg:col-span-5">
          <h2 className="text-sm font-semibold text-[#111827]">Authorized Evidence Explorer</h2>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            aria-label="Select incident"
            className="mt-3 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs"
          >
            {incidents.length === 0 ? <option value="">No organization incidents</option> : null}
            {incidents.map((inc) => (
              <option key={inc.id} value={inc.id}>
                {inc.incident_number} — {inc.title}
              </option>
            ))}
          </select>
          <div className="mt-4 space-y-2 text-xs">
            {evidence.length === 0 ? (
              <p className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                No evidence recorded for this incident.
              </p>
            ) : (
              evidence.map((ev) => (
                <div key={ev.id} className="rounded-xl border border-[#E5E7EB] p-3">
                  <div className="flex justify-between text-[11px] text-[#64748B]">
                    <span>{ev.source}</span>
                    <span>{ev.evidence_type}</span>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-[#111827]">{ev.content}</p>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="lg:col-span-7">
          <EmptyModuleState
            icon={BrainCircuit}
            title="AI Investigation Findings Unavailable"
            summary="Automated probable root cause analysis, confidence indicators, and blast radius assessment will activate when the LLM investigation engine is connected in Stage 4."
            statusLabel="Awaiting Stage 4 AI Engine"
          />
        </section>
      </div>
    </PageShell>
  );
}

export function ClientRecoveryPage() {
  return (
    <PageShell
      eyebrow="RECOVERY & RUNBOOKS"
      title="Recovery & Runbooks"
      description="Compare recommended recovery strategies, operational risks, and dry-run previews."
    >
      <EmptyModuleState
        icon={BookOpenCheck}
        title="No Recovery Plans Proposed Yet"
        summary="Recommended recovery strategies, risk assessments, dry-run simulations, and verified execution history will appear here once Stages 5–7 are active."
        statusLabel="Recovery engine pending"
      />
    </PageShell>
  );
}

export function ClientApprovalsPage() {
  return (
    <PageShell
      eyebrow="CLIENT GOVERNANCE"
      title="Approvals"
      description="Review and decide recovery requests bound to exact organization recovery plan revisions."
    >
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {['Pending', 'Approved', 'Rejected', 'Expired'].map((tab) => (
          <div key={tab} className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
            <div className="text-xs text-[#64748B]">{tab}</div>
            <div className="mt-1 text-xl font-bold text-[#111827]">0</div>
          </div>
        ))}
      </div>
      <EmptyModuleState
        icon={CheckSquare}
        title="No Pending Recovery Approvals"
        summary="Recovery approval workflows are enforced by the Stage 6 safety gate. Approval actions remain disabled until safety policy validation is active."
        statusLabel="Safety gate pending"
      />
    </PageShell>
  );
}

export function ClientAgentControlPage() {
  return (
    <PageShell
      eyebrow="AGENT SUPERVISION"
      title="Agent Control"
      description="View agent operating mode, safety restrictions, and permitted supervision controls."
    >
      <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
        {(['Observe', 'Assisted', 'Autonomous'] as const).map((mode) => (
          <div key={mode} className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-[#111827]">{mode} Mode</span>
              <StatusBadge
                label={mode === 'Observe' ? 'Active' : 'Read-Only'}
                tone={mode === 'Observe' ? 'healthy' : 'neutral'}
              />
            </div>
            <p className="mt-2 text-xs text-[#64748B]">
              {mode === 'Observe'
                ? 'Monitoring and evidence collection only.'
                : mode === 'Assisted'
                  ? 'Requires explicit Client Admin approval before recovery.'
                  : 'Restricted to policy-approved low-risk actions.'}
            </p>
          </div>
        ))}
      </div>
      <EmptyModuleState
        icon={ShieldCheck}
        title="Mode Switching & Human Takeover Locked"
        summary="Client supervision controls remain read-only in Observe Mode until deterministic policy enforcement is enabled in Stage 6."
        statusLabel="Observe Mode Active"
      />
    </PageShell>
  );
}
