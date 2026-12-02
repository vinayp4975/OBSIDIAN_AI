import type { ReactNode } from 'react';

export type BadgeTone = 'healthy' | 'warning' | 'critical' | 'neutral' | 'accent';

interface StatusBadgeProps {
  label: string;
  tone: BadgeTone;
  icon?: ReactNode;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  healthy: 'border-[#22C55E]/30 bg-[#22C55E]/10 text-[#22C55E]',
  warning: 'border-[#F59E0B]/30 bg-[#F59E0B]/10 text-[#F59E0B]',
  critical: 'border-[#EF4444]/30 bg-[#EF4444]/10 text-[#EF4444]',
  accent: 'border-[#6366F1]/30 bg-[#6366F1]/10 text-[#A5B4FC]',
  neutral: 'border-[#272B35] bg-[#111318] text-[#A1A1AA]',
};

const DOT_CLASSES: Record<BadgeTone, string> = {
  healthy: 'bg-[#22C55E]',
  warning: 'bg-[#F59E0B]',
  critical: 'bg-[#EF4444]',
  accent: 'bg-[#6366F1]',
  neutral: 'bg-[#A1A1AA]',
};

export function StatusBadge({ label, tone, icon }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-wide ${TONE_CLASSES[tone]}`}
    >
      {icon ?? <span className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[tone]}`} aria-hidden="true" />}
      <span>{label}</span>
    </span>
  );
}
