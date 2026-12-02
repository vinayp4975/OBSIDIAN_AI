import { ShieldCheck } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function AgentControlPage() {
  return (
    <PageShell
      title="Agent Control Center"
      description="Deterministic backend safety policies, autonomy thresholds, and human-in-the-loop approvals."
      stageTag="Stage 6 Planned"
    >
      <EmptyModuleState
        icon={ShieldCheck}
        title="Policy Engine & Approval Queue Not Yet Active"
        summary="All safety-critical recovery decisions will be governed by deterministic backend policies and explicit approval workflows."
        plannedStage="Scheduled for Stage 6: AI Decision Engine & Safety Gate"
      />
    </PageShell>
  );
}
