import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle: string;
  icon: LucideIcon;
  iconBgClass?: string;
  iconColorClass?: string;
  to: string;
  progressPercent?: number | null;
  progressColorClass?: string;
  footerExtra?: ReactNode;
}

export function KpiCard({
  title,
  value,
  subtitle,
  icon: Icon,
  iconBgClass = 'bg-[#F0E9FF]',
  iconColorClass = 'text-[#7C3AED]',
  to,
  progressPercent,
  progressColorClass = 'bg-[#7C3AED]',
  footerExtra,
}: KpiCardProps) {
  return (
    <Link
      to={to}
      className="group flex flex-col justify-between rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-[0_2px_10px_rgba(17,24,39,0.03)] transition hover:border-[#7C3AED]/30 hover:shadow-[0_4px_16px_rgba(124,58,237,0.08)]"
    >
      <div className="flex items-start gap-3">
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBgClass} ${iconColorClass}`}>
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-xs font-medium text-[#64748B]">{title}</div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-[#111827]">{value}</div>
        </div>
      </div>

      <div className="mt-3">
        {progressPercent !== undefined && progressPercent !== null ? (
          <div className="mb-2 h-1.5 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
            <div
              className={`h-full rounded-full transition-all ${progressColorClass}`}
              style={{ width: `${Math.min(100, Math.max(0, progressPercent))}%` }}
            />
          </div>
        ) : null}
        <div className="flex items-center justify-between gap-2 text-[11px] text-[#64748B]">
          <span className="truncate">{subtitle}</span>
          {footerExtra}
        </div>
      </div>
    </Link>
  );
}
