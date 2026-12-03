import { BookOpenCheck, BrainCircuit, Flame, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { listIncidentEvidence, listIncidents } from '../../services/operationsService';
import type { EvidenceItem } from '../../types/operations';
import type { IncidentSummaryItem } from '../../types/system';

export function InvestigationWorkspacePage() {
  const [incidents, setIncidents] = useState<IncidentSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);

  useEffect(() => {
    void listIncidents({ limit: 20 })
      .then((res) => {
        setIncidents(res.items);
        if (res.items[0]) setSelectedId(res.items[0].id);
      })
      .catch(() => {});
  }, []);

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
      description="Evidence explorer, probable root cause analysis, and blast radius intelligence."
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs lg:col-span-5">
          <h2 className="text-sm font-semibold text-[#111827]">Technical Evidence Explorer</h2>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            aria-label="Select incident for evidence"
            className="mt-3 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs"
          >
            {incidents.length === 0 ? <option value="">No incidents available</option> : null}
            {incidents.map((inc) => (
              <option key={inc.id} value={inc.id}>
                {inc.incident_number} — {inc.title}
              </option>
            ))}
          </select>
          <div className="mt-4 space-y-2 text-xs">
            {evidence.length === 0 ? (
              <p className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                No evidence attached to this incident yet.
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
            title="AI Investigation Engine Not Yet Connected"
            summary="Structured LLM probable root cause analysis, confidence indicators, missing evidence detection, and blast radius intelligence will activate in Stage 4."
            statusLabel="LLM integration pending"
          />
        </section>
      </div>
    </PageShell>
  );
}

export function RunbooksWorkspacePage() {
  return (
    <PageShell
      eyebrow="RECOVERY ORCHESTRATION"
      title="Runbooks & Recovery"
      description="Predefined versioned runbooks, strategy comparison, and What-If recovery simulation."
    >
      <EmptyModuleState
        icon={BookOpenCheck}
        title="Runbook Catalog & What-If Simulator Pending"
        summary="Versioned recovery playbooks, non-mutating dry-run previews, risk assessment, and verified execution pipelines will be enabled in Stages 5 and 7."
        statusLabel="Awaiting runbook engine"
      />
    </PageShell>
  );
}

export function FailureSimulatorWorkspacePage() {
  return (
    <PageShell
      eyebrow="CHAOS VALIDATION"
      title="Failure Simulator"
      description="Controlled fault injection against the isolated demonstration environment."
    >
      <EmptyModuleState
        icon={Flame}
        title="Demo Environment Not Connected"
        summary="The independent Demo IT Environment is not yet connected. Fault injection scenarios are strictly isolated from platform databases."
        statusLabel="Demo environment not connected"
      />
    </PageShell>
  );
}

export function AgentControlWorkspacePage() {
  return (
    <PageShell
      eyebrow="SAFETY & GOVERNANCE"
      title="Agent Control"
      description="Operating modes, deterministic safety policies, approval monitoring, and circuit breakers."
    >
      <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
        {(['Observe', 'Assisted', 'Autonomous'] as const).map((mode) => (
          <div key={mode} className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-[#111827]">{mode} Mode</span>
              <StatusBadge
                label={mode === 'Observe' ? 'Active' : 'Locked'}
                tone={mode === 'Observe' ? 'healthy' : 'neutral'}
              />
            </div>
            <p className="mt-2 text-xs text-[#64748B]">
              {mode === 'Observe'
                ? 'Monitoring and evidence collection only. No automated recovery actions.'
                : mode === 'Assisted'
                  ? 'Requires explicit Client Admin approval before executing recovery plans.'
                  : 'Permits only predefined low-risk actions within deterministic safety policies.'}
            </p>
          </div>
        ))}
      </div>
      <EmptyModuleState
        icon={ShieldCheck}
        title="Policy Enforcement & Human Takeover Controls"
        summary="Deterministic safety policy evaluation, approval queues, pause/resume, and recovery circuit breakers will be activated in Stage 6."
        statusLabel="Read-only Observe mode active"
      />
    </PageShell>
  );
}
