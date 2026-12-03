import { Activity, Bell, BrainCircuit, Database, Server, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import type { AppOutletContext } from '../../layouts/AppLayout';
import { apiGet } from '../../services/apiClient';

interface InvestigationStatusSummary {
  total_investigations: number;
  completed: number;
  failed: number;
  pending: number;
  investigation_enabled?: boolean;
  ai_provider?: { status: string; provider: string | null; model: string | null };
}

export function PlatformMonitoringPage() {
  const { status, monitoring, error } = useOutletContext<AppOutletContext>();
  const [invStatus, setInvStatus] = useState<InvestigationStatusSummary | null>(null);

  useEffect(() => {
    void apiGet<InvestigationStatusSummary>('/v1/investigations/status')
      .then(setInvStatus)
      .catch(() => setInvStatus(null));
  }, []);

  const cards = [
    {
      title: 'OBSIDIAN Backend API',
      icon: Server,
      status: error ? 'unavailable' : status?.backend.status ?? 'checking',
      tone: (error ? 'critical' : 'healthy') as 'critical' | 'healthy',
      detail: status ? `Uptime: ${status.backend.uptimeSeconds}s` : 'Checking backend liveness',
    },
    {
      title: 'PostgreSQL 18 Platform DB',
      icon: Database,
      status: status?.database.status ?? 'unknown',
      tone: (status?.database.status === 'healthy' ? 'healthy' : 'warning') as 'healthy' | 'warning',
      detail: status?.database.latencyMs !== undefined ? `Latency: ${status.database.latencyMs}ms` : 'Database status',
    },
    {
      title: 'Monitoring Scheduler',
      icon: Activity,
      status: monitoring?.running ? 'running' : monitoring?.enabled ? 'stopped' : 'disabled',
      tone: (monitoring?.running ? 'healthy' : 'warning') as 'healthy' | 'warning',
      detail: monitoring
        ? `Interval: ${monitoring.interval_seconds}s · Freshness: ${monitoring.freshness_status} · Cycles: ${monitoring.cycles_completed ?? 0}`
        : 'Checking scheduler diagnostics',
    },
    {
      title: 'Investigation Scheduler',
      icon: BrainCircuit,
      status: invStatus?.investigation_enabled ? 'active' : 'checking',
      tone: (invStatus?.investigation_enabled ? 'healthy' : 'neutral') as 'healthy' | 'neutral',
      detail: invStatus
        ? `Total: ${invStatus.total_investigations} · Completed: ${invStatus.completed} · Pending: ${invStatus.pending}`
        : 'Loading investigation queue stats',
    },
    {
      title: 'AI Provider Connectivity',
      icon: ShieldCheck,
      status: invStatus?.ai_provider?.status ?? status?.aiProvider.status ?? 'unconfigured',
      tone: ((invStatus?.ai_provider?.status ?? status?.aiProvider.status) === 'configured'
        ? 'healthy'
        : 'neutral') as 'healthy' | 'neutral',
      detail:
        invStatus?.ai_provider?.provider
          ? `${invStatus.ai_provider.provider} (${invStatus.ai_provider.model ?? 'default'})`
          : 'No external LLM credentials configured',
    },
    {
      title: 'Notification Delivery Health',
      icon: Bell,
      status: 'in-app active',
      tone: 'healthy' as const,
      detail: 'In-app PostgreSQL notifications active · External SMTP unconfigured',
    },
  ];

  return (
    <PageShell
      eyebrow="PLATFORM OPERATIONS"
      title="Platform Monitoring"
      description="OBSIDIAN AI internal platform health, background schedulers, AI provider availability, and processing freshness. Separate from customer infrastructure health."
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.title}
              className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#F0E9FF] text-[#7C3AED]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h2 className="text-sm font-semibold text-[#111827]">{card.title}</h2>
                </div>
                <StatusBadge label={card.status} tone={card.tone} />
              </div>
              <p className="mt-3 text-xs text-[#64748B]">{card.detail}</p>
            </div>
          );
        })}
      </div>
    </PageShell>
  );
}
