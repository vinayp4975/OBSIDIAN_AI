import { Flame } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

export function ClientFailureSimulatorPage() {
  return (
    <PageShell
      eyebrow="SANDBOX VALIDATION"
      title="Failure Simulator"
      description="Controlled fault injection restricted to explicitly authorized sandbox environments."
    >
      <EmptyModuleState
        icon={Flame}
        title="Sandbox environment not connected"
        summary="Failure simulation is restricted to authorized sandbox environments and is never permitted against production targets. Connect an isolated sandbox demonstration environment in Stage 9 to run controlled failure scenarios."
        statusLabel="Stage 9 Sandbox Pending"
      />
    </PageShell>
  );
}
