import type { ReactNode } from 'react';

export type BadgeTone = 'healthy' | 'warning' | 'critical' | 'info' | 'accent' | 'neutral';

interface StatusBadgeProps {
  label: string;
  tone: BadgeTone;
  showDot?: boolean;
  icon?: ReactNode;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  healthy: 'bg-[#16A34A]/10 text-[#15803D] border-[#16A34A]/20',
  warning: 'bg-[#F59E0B]/12 text-[#B45309] border-[#F59E0B]/25',
  critical: 'bg-[#EF4444]/10 text-[#DC2626] border-[#EF4444]/20',
  info: 'bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/20',
  accent: 'bg-[#F0E9FF] text-[#7C3AED] border-[#7C3AED]/20',
  neutral: 'bg-[#F1F5F9] text-[#64748B] border-[#E5E7EB]',
};

const DOT_CLASSES: Record<BadgeTone, string> = {
  healthy: 'bg-[#16A34A]',
  warning: 'bg-[#F59E0B]',
  critical: 'bg-[#EF4444]',
  info: 'bg-[#2563EB]',
  accent: 'bg-[#7C3AED]',
  neutral: 'bg-[#94A3B8]',
};

export function StatusBadge({ label, tone, showDot = true, icon }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {icon ?? (showDot ? <span className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[tone]}`} aria-hidden="true" /> : null)}
      <span>{label}</span>
    </span>
  );
}
