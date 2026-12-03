import { BookOpenCheck, CheckSquare, ShieldCheck } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';
import { InvestigationWorkspaceShared } from '../../components/investigation/InvestigationWorkspaceShared';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';

export function ClientInvestigationPage() {
  const { activeOrgId } = useAuth();
  return <InvestigationWorkspaceShared isAdmin={false} organizationId={activeOrgId} />;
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
