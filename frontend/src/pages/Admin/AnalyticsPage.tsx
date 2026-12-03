import { useCallback, useEffect, useState } from 'react';
import { FileSearch, RefreshCw } from 'lucide-react';
import { IncidentTrendChart } from '../../components/charts/IncidentTrendChart';
import { PageShell } from '../../components/common/PageShell';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { StatusBadge } from '../../components/ui/StatusBadge';
import {
  fetchPlatformAnalytics,
  type PlatformAnalyticsData,
} from '../../services/analyticsService';
import { listAuditEvents } from '../../services/operationsService';
import { fetchDashboardSummary } from '../../services/systemService';
import type { AuditEventItem } from '../../types/operations';
import type { DashboardSummaryData } from '../../types/system';

export function AnalyticsPage() {
  const [period, setPeriod] = useState<'24h' | '7d' | '30d'>('7d');
  const [summary, setSummary] = useState<DashboardSummaryData | null>(null);
  const [platform, setPlatform] = useState<PlatformAnalyticsData | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [actionFilter, setActionFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [sum, plat, aud] = await Promise.all([
        fetchDashboardSummary(),
        fetchPlatformAnalytics(period),
        listAuditEvents({ action: actionFilter.trim() || undefined, limit: 30 }),
      ]);
      setSummary(sum);
      setPlatform(plat);
      setAuditEvents(aud.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load platform analytics');
    } finally {
      setLoading(false);
    }
  }, [period, actionFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <PageShell
      eyebrow="OBSERVABILITY & AUDIT"
      title="Analytics & Audit Trail"
      description="Platform-wide operational telemetry, client adoption, verified reliability metrics, and administrative audit events."
    >
      {error ? <ErrorState message={error} onRetry={() => void loadData()} /> : null}

      <div className="mb-4 flex items-center justify-between">
        <div className="flex gap-2">
          {(['24h', '7d', '30d'] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriod(p)}
              className={`rounded-xl px-3 py-1.5 text-xs font-medium ${
                period === p ? 'bg-[#7C3AED] text-white' : 'border border-[#E5E7EB] bg-white text-[#64748B]'
              }`}
            >
              Last {p}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {platform ? (
        <div className="mb-5 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: 'Active Organizations', value: `${platform.organizations_active}/${platform.organizations_total}` },
            { label: 'Environments', value: platform.environments_total },
            { label: 'Active Integrations', value: platform.connections_active },
            { label: 'Investigations', value: platform.investigations_in_period },
            { label: 'Executions', value: platform.executions_in_period },
            { label: 'Verifications', value: platform.verifications_in_period },
          ].map((item) => (
            <div key={item.label} className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
              <p className="text-[11px] font-medium text-[#64748B]">{item.label}</p>
              <p className="mt-1.5 text-xl font-semibold text-[#111827]">{item.value}</p>
            </div>
          ))}
        </div>
      ) : null}

      {summary ? (
        <div className="mb-5 rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#111827]">Platform Incident Trend</h2>
          <IncidentTrendChart data={summary.incident_trend_7d ?? []} />
        </div>
      ) : null}

      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#111827]">Platform Audit Events</h2>
          <input
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Search action..."
            className="rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs"
          />
        </div>
        {loading && auditEvents.length === 0 ? (
          <p className="text-xs text-[#64748B]">Loading audit trail...</p>
        ) : auditEvents.length === 0 ? (
          <EmptyState icon={FileSearch} title="No audit events" description="No platform audit events match your search." />
        ) : (
          <div className="space-y-2 text-xs">
            {auditEvents.map((ev) => (
              <div key={ev.id} className="flex items-center justify-between border-b border-[#E5E7EB]/60 py-2">
                <div>
                  <span className="font-mono font-semibold text-[#111827]">{ev.action}</span>
                  <span className="ml-2 text-[#64748B]">
                    {ev.actor_type}:{ev.actor_id} · {ev.entity_type}
                  </span>
                </div>
                <StatusBadge label={ev.outcome} tone={ev.outcome === 'success' ? 'healthy' : 'warning'} />
              </div>
            ))}
          </div>
        )}
      </div>
    </PageShell>
  );
}
