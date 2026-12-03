import { CheckCircle2, Zap } from 'lucide-react';
import type { RecoveryStats } from '../../types/system';

interface RecoveryMeterProps {
  stats: RecoveryStats;
  successRate: number | null;
  title?: string;
}

export function RecoveryMeter({
  stats,
  successRate,
  title = 'Recovery & Automation',
}: RecoveryMeterProps) {
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const pct = successRate !== null ? Math.min(100, Math.max(0, successRate)) : 0;
  const strokeDashoffset = circumference - (pct / 100) * circumference;

  return (
    <section className="flex flex-col justify-between rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-[0_2px_10px_rgba(17,24,39,0.03)]">
      <div className="flex items-center gap-2">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F0E9FF] text-[#7C3AED]">
          <Zap className="h-4 w-4" aria-hidden="true" />
        </div>
        <h2 className="text-sm font-semibold text-[#111827]">{title}</h2>
      </div>

      <div className="my-4 flex flex-col items-center justify-center gap-6 sm:flex-row">
        <div className="relative flex h-32 w-32 shrink-0 items-center justify-center">
          <svg className="h-full w-full -rotate-90" viewBox="0 0 120 120" aria-hidden="true">
            <circle
              cx="60"
              cy="60"
              r={radius}
              fill="none"
              stroke="#F1F5F9"
              strokeWidth="12"
            />
            {successRate !== null ? (
              <circle
                cx="60"
                cy="60"
                r={radius}
                fill="none"
                stroke="#7C3AED"
                strokeWidth="12"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={strokeDashoffset}
              />
            ) : null}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-xl font-bold text-[#111827]">
              {successRate !== null ? `${successRate}%` : '—'}
            </span>
            <span className="text-[11px] text-[#64748B]">
              {successRate !== null ? 'Success' : 'No history'}
            </span>
          </div>
        </div>

        <div className="w-full space-y-2.5 text-xs">
          <div className="flex items-center gap-2.5 text-[#111827]">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#16A34A]" aria-hidden="true" />
            <span>
              <strong className="font-semibold">{stats.executed}</strong> recoveries executed
            </span>
          </div>
          <div className="flex items-center gap-2.5 text-[#111827]">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#16A34A]" aria-hidden="true" />
            <span>
              <strong className="font-semibold">{stats.successful}</strong> verified successful
            </span>
          </div>
          <div className="flex items-center gap-2.5 text-[#111827]">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#64748B]" aria-hidden="true" />
            <span>
              <strong className="font-semibold">{stats.escalated}</strong> escalated
            </span>
          </div>
        </div>
      </div>

      {stats.executed === 0 ? (
        <p className="text-center text-[11px] text-[#64748B]">
          No automated recovery executions recorded yet.
        </p>
      ) : null}
    </section>
  );
}
