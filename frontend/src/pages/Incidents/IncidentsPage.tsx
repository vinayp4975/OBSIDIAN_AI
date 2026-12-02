import { AlertTriangle } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function IncidentsPage() {
  return (
    <PageShell
      title="Incidents"
      description="Live incident queue, severity classification, and evidence-backed operational timelines."
      stageTag="Stage 3 Planned"
    >
      <EmptyModuleState
        icon={AlertTriangle}
        title="No Incident Stream Connected"
        summary="Incident detection, deduplication, and priority scoring will connect once the monitoring module and target environment adapter are implemented."
        plannedStage="Scheduled for Stage 3: Monitoring & Incident Detection"
      />
    </PageShell>
  );
}
