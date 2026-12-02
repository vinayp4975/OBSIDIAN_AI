import { BookOpenCheck } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function RunbooksPage() {
  return (
    <PageShell
      title="Runbooks & Recovery"
      description="Deterministic remediation runbooks, what-if recovery simulation, and verified execution."
      stageTag="Stages 5 & 7 Planned"
    >
      <EmptyModuleState
        icon={BookOpenCheck}
        title="No Runbooks Registered"
        summary="Runbook catalog management, pre-execution validation, and safe recovery execution pipelines will be added in Stages 5 and 7."
        plannedStage="Scheduled for Stage 5 (Runbook Intelligence) & Stage 7 (Safe Execution)"
      />
    </PageShell>
  );
}
