import type { LucideIcon } from 'lucide-react';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';

interface WorkspacePlaceholderPageProps {
  title: string;
  description: string;
  icon: LucideIcon;
  plannedStage: string;
}

export function WorkspacePlaceholderPage({
  title,
  description,
  icon,
  plannedStage,
}: WorkspacePlaceholderPageProps) {
  return (
    <PageShell title={title} description={description} stageTag={plannedStage}>
      <EmptyModuleState
        icon={icon}
        title={`${title} Workspace Ready`}
        summary="Role-based access and organization isolation are active. Full interactive controls for this section will be implemented in the upcoming UI stage."
        plannedStage={plannedStage}
      />
    </PageShell>
  );
}
