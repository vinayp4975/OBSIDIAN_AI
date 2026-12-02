import { Flame } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function FailureSimulatorPage() {
  return (
    <PageShell
      title="Failure Simulator"
      description="Controlled fault injection against the separate Demo IT Environment for hackathon validation."
      stageTag="Stage 9 Planned"
    >
      <EmptyModuleState
        icon={Flame}
        title="Target Environment Not Connected"
        summary="Chaos engineering and failure injection require the independent Demo IT Environment, which is deliberately deferred until later stages."
        plannedStage="Scheduled for Stage 9: Chaos Engineering & Failure Simulator"
      />
    </PageShell>
  );
}
