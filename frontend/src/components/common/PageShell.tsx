import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { StatusBadge } from '../ui/StatusBadge';

interface PageShellProps {
  eyebrow?: string;
  title: string;
  description: string;
  badgeLabel?: string;
  actions?: ReactNode;
  children?: ReactNode;
}

export function PageShell({
  eyebrow,
  title,
  description,
  badgeLabel,
  actions,
  children,
}: PageShellProps) {
  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          {eyebrow ? (
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#64748B]">
              {eyebrow}
            </div>
          ) : null}
          <div className="mt-1 flex items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-[#111827] sm:text-3xl">{title}</h1>
            {badgeLabel ? <StatusBadge label={badgeLabel} tone="accent" showDot={false} /> : null}
          </div>
          <p className="mt-1 text-sm text-[#64748B]">{description}</p>
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </div>
      {children}
    </div>
  );
}

interface EmptyModuleStateProps {
  icon: LucideIcon;
  title: string;
  summary: string;
  statusLabel: string;
}

export function EmptyModuleState({ icon: Icon, title, summary, statusLabel }: EmptyModuleStateProps) {
  return (
    <section className="rounded-2xl border border-dashed border-[#E5E7EB] bg-[#FFFFFF] p-10 text-center shadow-xs">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F0E9FF] text-[#7C3AED]">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <h2 className="mt-4 text-base font-semibold text-[#111827]">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-sm text-[#64748B]">{summary}</p>
      <div className="mt-4 inline-flex items-center rounded-full border border-[#E5E7EB] bg-[#F7F7FB] px-3.5 py-1 text-xs font-medium text-[#64748B]">
        {statusLabel}
      </div>
    </section>
  );
}
