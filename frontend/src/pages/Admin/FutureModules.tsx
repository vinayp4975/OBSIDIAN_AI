import { BookOpenCheck, Flame, ShieldCheck } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';
import { InvestigationWorkspaceShared } from '../../components/investigation/InvestigationWorkspaceShared';
import { StatusBadge } from '../../components/ui/StatusBadge';

export function InvestigationWorkspacePage() {
  return <InvestigationWorkspaceShared isAdmin={true} />;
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
