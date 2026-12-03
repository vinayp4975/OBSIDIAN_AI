import { FileSearch } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { IncidentTrendChart } from '../../components/charts/IncidentTrendChart';
import { PageShell } from '../../components/common/PageShell';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { listAuditEvents } from '../../services/operationsService';
import { fetchDashboardSummary } from '../../services/systemService';
import type { AuditEventItem } from '../../types/operations';
import type { DashboardSummaryData } from '../../types/system';

export function AnalyticsPage() {
  const [summary, setSummary] = useState<DashboardSummaryData | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [sum, aud] = await Promise.all([
        fetchDashboardSummary(),
        listAuditEvents({ limit: 25 }),
      ]);
      setSummary(sum);
      setAuditEvents(aud.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <PageShell
      eyebrow="OBSERVABILITY & AUDIT"
      title="Analytics & Audit Trail"
      description="Incident trends, verified reliability metrics, and read-only operational audit events."
    >
      {error ? <ErrorState message={error} onRetry={() => void loadData()} /> : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        {[
          { label: 'Total Incidents', value: summary?.total_incidents ?? 0 },
          { label: 'Verified Resolved', value: summary?.verified_resolved_incidents ?? 0 },
          {
            label: 'MTTR',
            value: summary?.mttr_seconds !== null && summary?.mttr_seconds !== undefined
              ? `${Math.round(summary.mttr_seconds)}s`
              : '—',
          },
          {
            label: 'Automation Success',
            value:
              summary?.automation_success_rate !== null && summary?.automation_success_rate !== undefined
                ? `${summary.automation_success_rate}%`
                : '—',
          },
        ].map((item) => (
          <div key={item.label} className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
            <div className="text-xs text-[#64748B]">{item.label}</div>
            <div className="mt-1 text-2xl font-bold text-[#111827]">{item.value}</div>
          </div>
        ))}
      </div>

      <IncidentTrendChart data={summary?.incident_trend_7d ?? []} />

      <section className="overflow-hidden rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] shadow-xs">
        <div className="border-b border-[#E5E7EB] px-5 py-4">
          <h2 className="text-sm font-semibold text-[#111827]">Audit Events (Read-Only)</h2>
        </div>
        {loading ? (
          <div className="h-40 animate-pulse bg-[#FFFFFF]" />
        ) : auditEvents.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={FileSearch}
              title="No audit events recorded"
              description="Operational mutations and authentication events will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F7FB] text-[#64748B]">
                <tr>
                  <th className="px-5 py-3 font-medium">Action</th>
                  <th className="px-5 py-3 font-medium">Entity</th>
                  <th className="px-5 py-3 font-medium">Actor</th>
                  <th className="px-5 py-3 font-medium">Outcome</th>
                  <th className="px-5 py-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {auditEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-5 py-3 font-mono font-medium text-[#111827]">{ev.action}</td>
                    <td className="px-5 py-3 text-[#64748B]">{ev.entity_type}</td>
                    <td className="px-5 py-3 text-[#64748B]">{ev.actor_type}</td>
                    <td className="px-5 py-3">
                      <StatusBadge
                        label={ev.outcome}
                        tone={ev.outcome === 'success' ? 'healthy' : ev.outcome === 'denied' ? 'warning' : 'critical'}
                      />
                    </td>
                    <td className="px-5 py-3 text-[#64748B]">{new Date(ev.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </PageShell>
  );
}
