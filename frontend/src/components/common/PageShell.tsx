import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { StatusBadge } from '../ui/StatusBadge';

interface PageShellProps {
  title: string;
  description: string;
  stageTag?: string;
  children?: ReactNode;
}

export function PageShell({ title, description, stageTag, children }: PageShellProps) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <div className="flex flex-col gap-2 border-b border-[#272B35] pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#F4F4F5] sm:text-2xl">{title}</h1>
          <p className="mt-1 text-sm text-[#A1A1AA]">{description}</p>
        </div>
        {stageTag ? <StatusBadge label={stageTag} tone="accent" /> : null}
      </div>
      {children}
    </div>
  );
}

interface EmptyModuleStateProps {
  icon: LucideIcon;
  title: string;
  summary: string;
  plannedStage: string;
}

export function EmptyModuleState({ icon: Icon, title, summary, plannedStage }: EmptyModuleStateProps) {
  return (
    <section className="rounded-lg border border-dashed border-[#272B35] bg-[#16191F]/70 p-8 text-center">
      <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg border border-[#272B35] bg-[#111318] text-[#22D3EE]">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <h2 className="mt-4 text-base font-semibold text-[#F4F4F5]">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-sm text-[#A1A1AA]">{summary}</p>
      <div className="mt-4 inline-flex items-center rounded-md border border-[#272B35] bg-[#111318] px-3 py-1 text-xs font-medium text-[#A1A1AA]">
        {plannedStage}
      </div>
    </section>
  );
}
