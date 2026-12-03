import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Layers,
  Network,
  Users,
  Zap,
} from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { IncidentTrendChart } from '../../components/charts/IncidentTrendChart';
import { RecoveryMeter } from '../../components/charts/RecoveryMeter';
import { KpiCard } from '../../components/dashboard/KpiCard';
import { TopologyGraph } from '../../components/infrastructure/TopologyGraph';
import { Drawer } from '../../components/ui/Drawer';
import { ErrorState, SkeletonCard } from '../../components/ui/EmptyErrorStates';
import { StatusBadge, type BadgeTone } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { usePolling } from '../../hooks/usePolling';
import type { AppOutletContext } from '../../layouts/AppLayout';
import { fetchTopology } from '../../services/operationsService';
import { fetchDashboardSummary } from '../../services/systemService';
import type { ServiceItem, TopologyData } from '../../types/operations';
import type { DashboardSummaryData, IncidentSummaryItem } from '../../types/system';

function severityTone(severity: string): BadgeTone {
  switch (severity) {
    case 'critical':
      return 'critical';
    case 'high':
      return 'warning';
    case 'medium':
      return 'info';
    default:
      return 'neutral';
  }
}

function statusTone(status: string): BadgeTone {
  switch (status) {
    case 'resolved':
      return 'healthy';
    case 'escalated':
      return 'critical';
    case 'awaiting_approval':
      return 'warning';
    case 'investigating':
    case 'diagnosed':
      return 'info';
    default:
      return 'neutral';
  }
}

function formatMttr(seconds: number | null): string {
  if (seconds === null) return '—';
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
}

export function OverviewPage() {
  const { user } = useAuth();
  const { error: systemError, lastCheckedAt } = useOutletContext<AppOutletContext>();
  const isAdmin = user?.role === 'PROJECT_ADMIN';
  const baseRoute = isAdmin ? '/admin' : '/client';

  const [summary, setSummary] = useState<DashboardSummaryData | null>(null);
  const [topology, setTopology] = useState<TopologyData>({ services: [], dependencies: [] });
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedService, setSelectedService] = useState<ServiceItem | null>(null);
  const [selectedIncident, setSelectedIncident] = useState<IncidentSummaryItem | null>(null);

  const loadData = useCallback(
    async (silent = false) => {
      if (systemError) {
        setLoading(false);
        return;
      }
      if (!silent) {
        setLoading(true);
      }
      try {
        const [sumData, topoData] = await Promise.all([
          fetchDashboardSummary(),
          fetchTopology(),
        ]);
        setSummary(sumData);
        setTopology(topoData);
        setLoadError(null);
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Failed to load dashboard data');
      } finally {
        if (!silent) {
          setLoading(false);
        }
      }
    },
    [systemError],
  );

  useEffect(() => {
    void loadData(false);
  }, [loadData, lastCheckedAt]);

  usePolling(() => loadData(true), 5000, !systemError);

  const serviceNameById = new Map(topology.services.map((s) => [s.id, s.name]));

  const healthyCount = summary?.service_health_distribution.healthy ?? 0;
  const totalServices = summary?.total_services ?? 0;
  const healthPct = totalServices > 0 ? Math.round((healthyCount / totalServices) * 1000) / 10 : null;

  const sev = summary?.severity_breakdown ?? { critical: 0, high: 0, medium: 0, low: 0 };

  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-5">
      {/* Header matching PROJECT_ADMIN_UI.png */}
      <header>
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#64748B]">
          {isAdmin ? 'OPERATIONS COMMAND CENTER' : 'CLIENT OPERATIONS'}
        </div>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#111827] sm:text-3xl">
          {isAdmin ? 'Infrastructure. In ' : 'Your infrastructure. In '}
          <span className="text-[#7C3AED]">focus.</span>
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          {isAdmin
            ? 'Monitor clients, incidents and autonomous recovery in real time.'
            : 'Monitor, investigate and recover with AI.'}
        </p>
      </header>

      {systemError ? <ErrorState message={`Backend unavailable: ${systemError}`} /> : null}
      {!systemError && loadError ? <ErrorState message={loadError} onRetry={() => void loadData()} /> : null}

      {/* Row 1: Five Primary KPI Cards */}
      {loading && !summary ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <SkeletonCard key={idx} className="h-28" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <KpiCard
            title={isAdmin ? 'Active Clients' : 'My Services'}
            value={isAdmin ? summary?.active_clients ?? 0 : summary?.total_services ?? 0}
            subtitle={
              isAdmin
                ? `${summary?.active_clients ?? 0} active organizations`
                : `${totalServices} registered services`
            }
            icon={isAdmin ? Users : Layers}
            iconBgClass="bg-[#F0E9FF]"
            iconColorClass="text-[#7C3AED]"
            to={isAdmin ? '/admin/clients' : '/client/infrastructure'}
          />

          <KpiCard
            title="Active Incidents"
            value={summary?.active_incidents ?? 0}
            subtitle={`${sev.critical} critical · ${sev.high} high · ${sev.medium} medium`}
            icon={AlertTriangle}
            iconBgClass="bg-[#FEF2F2]"
            iconColorClass="text-[#EF4444]"
            to={`${baseRoute}/incidents`}
          />

          <KpiCard
            title="Service Health"
            value={healthPct !== null ? `${healthPct}%` : '—'}
            subtitle={
              totalServices > 0
                ? `${healthyCount} of ${totalServices} healthy`
                : 'No active services registered'
            }
            icon={Layers}
            iconBgClass="bg-[#ECFDF5]"
            iconColorClass="text-[#16A34A]"
            progressPercent={healthPct}
            progressColorClass="bg-[#16A34A]"
            to={`${baseRoute}/infrastructure`}
          />

          <KpiCard
            title="Automation Success"
            value={
              summary?.automation_success_rate !== null && summary?.automation_success_rate !== undefined
                ? `${summary.automation_success_rate}%`
                : '—'
            }
            subtitle={
              summary?.recovery_stats.executed
                ? `${summary.recovery_stats.successful} / ${summary.recovery_stats.executed} verified`
                : 'No recovery history'
            }
            icon={Zap}
            iconBgClass="bg-[#F0E9FF]"
            iconColorClass="text-[#7C3AED]"
            progressPercent={summary?.automation_success_rate ?? null}
            progressColorClass="bg-[#7C3AED]"
            to={isAdmin ? '/admin/runbooks' : '/client/recovery'}
          />

          <KpiCard
            title="MTTR"
            value={formatMttr(summary?.mttr_seconds ?? null)}
            subtitle={
              summary?.mttr_seconds !== null && summary?.mttr_seconds !== undefined
                ? `${summary.verified_resolved_incidents} verified resolved`
                : 'Awaiting verified resolutions'
            }
            icon={Clock}
            iconBgClass="bg-[#EFF6FF]"
            iconColorClass="text-[#2563EB]"
            to={isAdmin ? '/admin/analytics' : '/client/reports'}
          />
        </div>
      )}

      {/* Row 2: Infrastructure Overview + Recent Incidents */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="flex flex-col rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-[0_2px_10px_rgba(17,24,39,0.03)] lg:col-span-7">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F0E9FF] text-[#7C3AED]">
                <Network className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-[#111827]">Infrastructure Overview</h2>
                <p className="text-xs text-[#64748B]">Service dependencies and real-time health</p>
              </div>
            </div>
            <Link
              to={`${baseRoute}/infrastructure`}
              className="inline-flex items-center gap-1 rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] transition hover:border-[#7C3AED]/40 hover:text-[#7C3AED]"
            >
              <span>View Infrastructure</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <TopologyGraph
            topology={topology}
            onSelectService={(svc) => setSelectedService(svc)}
            heightClass="h-60"
          />
        </section>

        <section className="flex flex-col rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-[0_2px_10px_rgba(17,24,39,0.03)] lg:col-span-5">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F0E9FF] text-[#7C3AED]">
                <AlertTriangle className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-sm font-semibold text-[#111827]">Recent Incidents</h2>
            </div>
            <Link
              to={`${baseRoute}/incidents`}
              className="inline-flex items-center gap-1 rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] transition hover:border-[#7C3AED]/40 hover:text-[#7C3AED]"
            >
              <span>View All</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {!summary || summary.recent_incidents.length === 0 ? (
            <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-[#E5E7EB] bg-[#F7F7FB]/60 p-6 text-center text-xs text-[#64748B]">
              No active or recent incidents recorded.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                    <th className="pb-2.5 font-medium">Incident ID</th>
                    <th className="pb-2.5 font-medium">Service</th>
                    <th className="pb-2.5 font-medium">Severity</th>
                    <th className="pb-2.5 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {summary.recent_incidents.map((inc) => (
                    <tr
                      key={inc.id}
                      onClick={() => setSelectedIncident(inc)}
                      className="cursor-pointer transition hover:bg-[#F7F7FB]"
                    >
                      <td className="py-3 font-semibold text-[#7C3AED]">{inc.incident_number}</td>
                      <td className="py-3 text-[#111827]">
                        {inc.primary_service_id
                          ? serviceNameById.get(inc.primary_service_id) ?? 'Service'
                          : 'Unassigned'}
                      </td>
                      <td className="py-3">
                        <StatusBadge
                          label={inc.severity.charAt(0).toUpperCase() + inc.severity.slice(1)}
                          tone={severityTone(inc.severity)}
                          showDot={false}
                        />
                      </td>
                      <td className="py-3">
                        <StatusBadge
                          label={inc.status.replace(/_/g, ' ')}
                          tone={statusTone(inc.status)}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {/* Row 3: Incident Trend + Recovery & Automation */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <IncidentTrendChart data={summary?.incident_trend_7d ?? []} />
        </div>
        <div className="lg:col-span-5">
          <RecoveryMeter
            stats={summary?.recovery_stats ?? { executed: 0, successful: 0, escalated: 0 }}
            successRate={summary?.automation_success_rate ?? null}
          />
        </div>
      </div>

      {/* Service Details Drawer */}
      <Drawer
        open={Boolean(selectedService)}
        onClose={() => setSelectedService(null)}
        title={selectedService?.name ?? 'Service Details'}
        subtitle={selectedService?.service_key}
      >
        {selectedService ? (
          <div className="space-y-4 text-xs">
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
              <span className="text-[#64748B]">Health Status</span>
              <StatusBadge
                label={selectedService.health_status}
                tone={
                  selectedService.health_status === 'healthy'
                    ? 'healthy'
                    : selectedService.health_status === 'degraded'
                      ? 'warning'
                      : selectedService.health_status === 'unknown'
                        ? 'neutral'
                        : 'critical'
                }
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-[#E5E7EB] p-3">
                <div className="text-[#64748B]">Type</div>
                <div className="mt-1 font-semibold capitalize text-[#111827]">{selectedService.service_type}</div>
              </div>
              <div className="rounded-xl border border-[#E5E7EB] p-3">
                <div className="text-[#64748B]">Criticality</div>
                <div className="mt-1 font-semibold capitalize text-[#111827]">{selectedService.criticality}</div>
              </div>
            </div>
            {selectedService.description ? (
              <div className="rounded-xl border border-[#E5E7EB] p-3">
                <div className="text-[#64748B]">Description</div>
                <p className="mt-1 text-[#111827]">{selectedService.description}</p>
              </div>
            ) : null}
            <Link
              to={`${baseRoute}/infrastructure`}
              className="inline-flex w-full items-center justify-center rounded-xl bg-[#7C3AED] px-4 py-2.5 text-xs font-medium text-white hover:bg-[#6D28D9]"
            >
              Open Full Infrastructure View
            </Link>
          </div>
        ) : null}
      </Drawer>

      {/* Incident Details Drawer */}
      <Drawer
        open={Boolean(selectedIncident)}
        onClose={() => setSelectedIncident(null)}
        title={selectedIncident ? `${selectedIncident.incident_number} — ${selectedIncident.title}` : 'Incident'}
        subtitle={selectedIncident ? `Source: ${selectedIncident.source}` : undefined}
      >
        {selectedIncident ? (
          <div className="space-y-4 text-xs">
            <div className="flex items-center gap-2">
              <StatusBadge label={selectedIncident.severity} tone={severityTone(selectedIncident.severity)} />
              <StatusBadge
                label={selectedIncident.status.replace(/_/g, ' ')}
                tone={statusTone(selectedIncident.status)}
              />
            </div>
            <div className="rounded-xl border border-[#E5E7EB] p-3">
              <div className="text-[#64748B]">Description</div>
              <p className="mt-1 text-[#111827]">{selectedIncident.description || 'No description provided.'}</p>
            </div>
            <div className="rounded-xl border border-[#E5E7EB] p-3">
              <div className="text-[#64748B]">Detected At</div>
              <div className="mt-1 font-medium text-[#111827]">
                {new Date(selectedIncident.detected_at).toLocaleString()}
              </div>
            </div>
            <Link
              to={`${baseRoute}/incidents`}
              className="inline-flex w-full items-center justify-center rounded-xl bg-[#7C3AED] px-4 py-2.5 text-xs font-medium text-white hover:bg-[#6D28D9]"
            >
              Manage in Incidents Workspace
            </Link>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}
