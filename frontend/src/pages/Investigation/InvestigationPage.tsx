import { BrainCircuit } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function InvestigationPage() {
  return (
    <PageShell
      title="AI Investigation"
      description="Structured root cause analysis, incident memory retrieval, and blast radius assessment."
      stageTag="Stage 4 Planned"
    >
      <EmptyModuleState
        icon={BrainCircuit}
        title="AI Investigation Engine Not Yet Active"
        summary="Provider-independent AI investigation, structured evidence synthesis, and service dependency blast radius analysis will be integrated in Stage 4."
        plannedStage="Scheduled for Stage 4: AI Investigation & Incident Memory"
      />
    </PageShell>
  );
}
