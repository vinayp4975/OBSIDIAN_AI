import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Download, FileSearch, FileText, RefreshCw, ShieldAlert } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { PageShell } from '../../components/common/PageShell';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  fetchAnalyticsOverview,
  fetchBusinessImpact,
  fetchIncidentIntelligence,
  fetchIncidentReportPreview,
  fetchIncidentTimeline,
  fetchInfrastructureReliability,
  fetchRecoveryEffectiveness,
  upsertBusinessMapping,
  upsertCostModel,
  type AnalyticsOverviewData,
  type BusinessImpactData,
  type IncidentIntelligenceData,
  type IncidentTimelineItem,
  type RecoveryEffectivenessData,
  type ServiceReliabilityItem,
} from '../../services/analyticsService';
import {
  listAuditEvents,
  listIncidents,
  listOrganizationEnvironments,
  listServices,
} from '../../services/operationsService';
import type { AuditEventItem, ServiceItem, TargetEnvironmentItem } from '../../types/operations';
import type { IncidentSummaryItem } from '../../types/system';

type TabKey = 'overview' | 'reliability' | 'incidents' | 'recovery' | 'impact' | 'reports' | 'audit';

const PIE_COLORS = ['#7C3AED', '#EF4444', '#F59E0B', '#16A34A', '#64748B'];

export function ClientReportsPage() {
  const { activeOrgId } = useAuth();
  const [tab, setTab] = useState<TabKey>('overview');
  const [period, setPeriod] = useState<'24h' | '7d' | '30d'>('7d');
  const [envId, setEnvId] = useState('');
  const [environments, setEnvironments] = useState<TargetEnvironmentItem[]>([]);
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentSummaryItem[]>([]);

  const [overview, setOverview] = useState<AnalyticsOverviewData | null>(null);
  const [reliability, setReliability] = useState<ServiceReliabilityItem[]>([]);
  const [incIntel, setIncIntel] = useState<IncidentIntelligenceData | null>(null);
  const [recovery, setRecovery] = useState<RecoveryEffectivenessData | null>(null);
  const [impact, setImpact] = useState<BusinessImpactData | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [auditActionFilter, setAuditActionFilter] = useState('');

  const [selectedIncidentId, setSelectedIncidentId] = useState('');
  const [timeline, setTimeline] = useState<IncidentTimelineItem[]>([]);
  const [reportPreview, setReportPreview] = useState<Record<string, unknown> | null>(null);

  // Mapping & Cost Model forms
  const [mapServiceId, setMapServiceId] = useState('');
  const [mapFunctionName, setMapFunctionName] = useState('');
  const [costCurrency, setCostCurrency] = useState('USD');
  const [costPerMin, setCostPerMin] = useState('25');
  const [costAssumptions, setCostAssumptions] = useState('Sandbox estimate — not actual revenue loss.');
  const [savingMsg, setSavingMsg] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    const scope = {
      organization_id: activeOrgId ?? undefined,
      environment_id: envId || undefined,
      period,
    };
    try {
      const [ov, rel, ii, rec, bi, aud, envRes, svcRes, incRes] = await Promise.all([
        fetchAnalyticsOverview(scope),
        fetchInfrastructureReliability(scope),
        fetchIncidentIntelligence(scope),
        fetchRecoveryEffectiveness(scope),
        fetchBusinessImpact(scope),
        listAuditEvents({
          organization_id: activeOrgId ?? undefined,
          action: auditActionFilter.trim() || undefined,
          limit: 30,
        }),
        activeOrgId ? listOrganizationEnvironments(activeOrgId) : Promise.resolve({ items: [] }),
        listServices({ organization_id: activeOrgId ?? undefined, limit: 100 }),
        listIncidents({ organization_id: activeOrgId ?? undefined, limit: 30 }),
      ]);
      setOverview(ov);
      setReliability(rel.services);
      setIncIntel(ii);
      setRecovery(rec);
      setImpact(bi);
      setAuditEvents(aud.items);
      setEnvironments(envRes.items);
      setServices(svcRes.items);
      setIncidents(incRes.items);
      if (!selectedIncidentId && incRes.items.length > 0) {
        setSelectedIncidentId(incRes.items[0].id);
      }
      if (!mapServiceId && svcRes.items.length > 0) {
        setMapServiceId(svcRes.items[0].id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics');
    } finally {
      setLoading(false);
    }
  }, [activeOrgId, envId, period, auditActionFilter, selectedIncidentId, mapServiceId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleLoadIncidentDetail = async (incId: string) => {
    setSelectedIncidentId(incId);
    try {
      const [tl, rep] = await Promise.all([
        fetchIncidentTimeline(incId),
        fetchIncidentReportPreview(incId),
      ]);
      setTimeline(tl.timeline);
      setReportPreview(rep);
    } catch {
      setTimeline([]);
    }
  };

  const handleSaveMapping = async (e: FormEvent) => {
    e.preventDefault();
    if (!mapServiceId || !mapFunctionName.trim()) return;
    await upsertBusinessMapping({
      organization_id: activeOrgId ?? undefined,
      service_id: mapServiceId,
      business_function_name: mapFunctionName.trim(),
      business_criticality: 'high',
      is_demo_data: true,
    });
    setMapFunctionName('');
    setSavingMsg('Business function mapping saved.');
    await loadAll();
  };

  const handleSaveCostModel = async (e: FormEvent) => {
    e.preventDefault();
    await upsertCostModel({
      organization_id: activeOrgId ?? undefined,
      environment_id: envId || undefined,
      currency: costCurrency,
      cost_per_minute: Number(costPerMin) || 0,
      assumptions: costAssumptions,
      is_demo_estimate: true,
    });
    setSavingMsg('Cost model saved.');
    await loadAll();
  };

  const csvParams = new URLSearchParams({ period });
  if (activeOrgId) csvParams.set('organization_id', activeOrgId);
  if (envId) csvParams.set('environment_id', envId);

  return (
    <PageShell
      eyebrow="BUSINESS IMPACT & REPORTING"
      title="Reports & Analytics"
      description="Evidence-backed operational KPIs, infrastructure reliability, business impact estimates, and downloadable PDF/CSV reports."
    >
      {error ? <ErrorState message={error} onRetry={() => void loadAll()} /> : null}
      {savingMsg ? (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {savingMsg}
        </div>
      ) : null}

      {/* Global Filters */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E5E7EB] bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          {(['24h', '7d', '30d'] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriod(p)}
              className={`rounded-xl px-3 py-1.5 text-xs font-medium ${
                period === p ? 'bg-[#7C3AED] text-white' : 'border border-[#E5E7EB] text-[#64748B] hover:text-[#111827]'
              }`}
            >
              Last {p}
            </button>
          ))}
          <select
            value={envId}
            onChange={(e) => setEnvId(e.target.value)}
            className="rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs text-[#111827]"
          >
            <option value="">All Environments</option>
            {environments.map((env) => (
              <option key={env.id} value={env.id}>
                {env.name} ({env.environment_type})
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F9FAFB]"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Tabs */}
      <div className="mb-5 flex flex-wrap gap-2">
        {(
          [
            ['overview', 'Overview'],
            ['reliability', 'Infrastructure Reliability'],
            ['incidents', 'Incident Intelligence'],
            ['recovery', 'Recovery Performance'],
            ['impact', 'Business Impact'],
            ['reports', 'Reports'],
            ['audit', 'Audit Activity'],
          ] as [TabKey, string][]
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`rounded-xl px-3.5 py-2 text-xs font-medium transition ${
              tab === k ? 'bg-[#111827] text-white' : 'border border-[#E5E7EB] bg-white text-[#64748B] hover:text-[#111827]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading && !overview ? (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-8 text-xs text-[#64748B]">
          Loading analytics...
        </div>
      ) : null}

      {tab === 'overview' && overview ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { label: 'Total Incidents', value: String(overview.total_incidents), sub: `${overview.active_incidents} active` },
              {
                label: 'MTTD',
                value: overview.mttd.available ? `${Math.round(overview.mttd.value ?? 0)}s` : 'Not available',
                sub: `${overview.mttd.sample_count} sample(s)`,
              },
              {
                label: 'MTTR (Verified)',
                value: overview.mttr.available ? `${Math.round(overview.mttr.value ?? 0)}s` : 'Not available',
                sub: `${overview.mttr.sample_count} verified`,
              },
              {
                label: 'Automation Success',
                value: overview.verified_automation_success_rate.available
                  ? `${overview.verified_automation_success_rate.value}%`
                  : 'No history',
                sub: `${overview.verified_automation_success_rate.sample_count} determinate`,
              },
              {
                label: 'Observed Availability',
                value: overview.observed_availability.available ? `${overview.observed_availability.value}%` : 'No data',
                sub: `Coverage ${overview.observed_availability.coverage_pct ?? 0}%`,
              },
              {
                label: 'Estimated Impact',
                value: impact?.financial_estimate.configured
                  ? `${impact.financial_estimate.currency} ${impact.financial_estimate.estimated_downtime_cost}`
                  : 'Not configured',
                sub: impact?.financial_estimate.label ?? '',
              },
            ].map((card) => (
              <div key={card.label} className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                <p className="text-[11px] font-medium text-[#64748B]">{card.label}</p>
                <p className="mt-1.5 text-lg font-semibold text-[#111827]">{card.value}</p>
                <p className="mt-1 truncate text-[10px] text-[#64748B]">{card.sub}</p>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-[#111827]">Incident Volume Trend</h2>
            {incIntel && incIntel.trend.length > 0 ? (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={incIntel.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="count" stroke="#7C3AED" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState icon={FileSearch} title="No incidents in reporting period" description="Adjust the period filter or wait for monitoring observations." />
            )}
          </div>
        </div>
      ) : null}

      {tab === 'reliability' ? (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#111827]">Service Reliability & Monitoring Coverage</h2>
          {reliability.length === 0 ? (
            <EmptyState icon={FileSearch} title="No services found" description="Connect infrastructure to populate service reliability analytics." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E5E7EB] text-[11px] uppercase text-[#64748B]">
                    <th className="py-2 pr-3">Service</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Observed Availability</th>
                    <th className="py-2 pr-3">Observations</th>
                    <th className="py-2 pr-3">Avg Latency</th>
                    <th className="py-2 pr-3">Incidents</th>
                    <th className="py-2">Verified Recoveries</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7EB]/60">
                  {reliability.map((s) => (
                    <tr key={s.service_id}>
                      <td className="py-2.5 pr-3 font-medium text-[#111827]">{s.service_name}</td>
                      <td className="py-2.5 pr-3">
                        <StatusBadge label={s.health_status} tone={s.health_status === 'healthy' ? 'healthy' : 'warning'} />
                      </td>
                      <td className="py-2.5 pr-3">
                        {s.observed_availability_pct !== null ? `${s.observed_availability_pct}%` : 'Insufficient observations'}
                      </td>
                      <td className="py-2.5 pr-3">{s.total_observations}</td>
                      <td className="py-2.5 pr-3">{s.avg_latency_ms !== null ? `${s.avg_latency_ms}ms` : '—'}</td>
                      <td className="py-2.5 pr-3">{s.incident_count}</td>
                      <td className="py-2.5">{s.verified_recovery_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}

      {tab === 'incidents' && incIntel ? (
        <div className="grid gap-5 md:grid-cols-2">
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-[#111827]">Severity Distribution</h2>
            {incIntel.by_severity.length === 0 ? (
              <EmptyState icon={FileSearch} title="No incidents" description="No severity data for the selected period." />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={incIntel.by_severity} dataKey="value" nameKey="name" outerRadius={75} label>
                      {incIntel.by_severity.map((entry, idx) => (
                        <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-[#111827]">Most Affected Services</h2>
            {incIntel.top_services.length === 0 ? (
              <EmptyState icon={FileSearch} title="No service incidents" description="No affected services recorded in this period." />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={incIntel.top_services}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                    <XAxis dataKey="service_name" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="incident_count" fill="#7C3AED" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      ) : null}

      {tab === 'recovery' && recovery ? (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            {Object.entries(recovery.funnel).map(([k, v]) => (
              <div key={k} className="rounded-2xl border border-[#E5E7EB] bg-white p-3.5">
                <p className="text-[10px] uppercase text-[#64748B]">{k.replace(/_/g, ' ')}</p>
                <p className="mt-1 text-base font-semibold text-[#111827]">{v}</p>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-[#111827]">Runbook Effectiveness</h2>
            {recovery.runbooks.length === 0 ? (
              <EmptyState icon={FileSearch} title="No recovery plans" description="No runbook usage recorded in this period." />
            ) : (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E5E7EB] text-[11px] uppercase text-[#64748B]">
                    <th className="py-2">Runbook</th>
                    <th className="py-2">Usage</th>
                    <th className="py-2">Executions</th>
                    <th className="py-2">Verified</th>
                    <th className="py-2">Failed</th>
                    <th className="py-2">Pending/Unknown</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7EB]/60">
                  {recovery.runbooks.map((rb) => (
                    <tr key={rb.runbook_key}>
                      <td className="py-2 font-medium text-[#111827]">{rb.name}</td>
                      <td className="py-2">{rb.usage_count}</td>
                      <td className="py-2">{rb.executions}</td>
                      <td className="py-2 text-emerald-700">{rb.verified_recoveries}</td>
                      <td className="py-2 text-rose-700">{rb.determinate_failures}</td>
                      <td className="py-2">{rb.pending_or_unknown}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      ) : null}

      {tab === 'impact' && impact ? (
        <div className="space-y-5">
          <div className="grid gap-5 md:grid-cols-2">
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
              <h2 className="text-sm font-semibold text-[#111827]">Financial Impact Estimate</h2>
              <p className="mt-1 text-xs text-[#64748B]">{impact.financial_estimate.label}</p>
              {impact.financial_estimate.configured ? (
                <div className="mt-3 space-y-1 text-xs text-[#374151]">
                  <p className="text-xl font-semibold text-[#7C3AED]">
                    {impact.financial_estimate.currency} {impact.financial_estimate.estimated_downtime_cost}
                  </p>
                  <p>Merged Downtime: {impact.financial_estimate.merged_downtime_minutes} min</p>
                  <p>Formula: <code>{impact.financial_estimate.formula}</code></p>
                  <p className="text-[11px] text-[#64748B]">{impact.financial_estimate.assumptions}</p>
                </div>
              ) : (
                <p className="mt-3 text-xs text-[#64748B]">Configure an optional cost model below to estimate downtime cost.</p>
              )}

              <form onSubmit={handleSaveCostModel} className="mt-4 space-y-2 border-t border-[#E5E7EB] pt-3 text-xs">
                <p className="font-semibold text-[#111827]">Configure Cost Model</p>
                <div className="grid grid-cols-2 gap-2">
                  <input value={costCurrency} onChange={(e) => setCostCurrency(e.target.value)} placeholder="USD" className="rounded-xl border border-[#E5E7EB] px-3 py-1.5" />
                  <input type="number" step="0.01" value={costPerMin} onChange={(e) => setCostPerMin(e.target.value)} placeholder="Cost/min" className="rounded-xl border border-[#E5E7EB] px-3 py-1.5" />
                </div>
                <input value={costAssumptions} onChange={(e) => setCostAssumptions(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-1.5" />
                <button type="submit" className="rounded-xl bg-[#7C3AED] px-3.5 py-1.5 text-xs font-medium text-white">
                  Save Cost Model
                </button>
              </form>
            </div>

            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
              <h2 className="text-sm font-semibold text-[#111827]">Business Service Mapping</h2>
              <p className="mt-1 text-xs text-[#64748B]">
                Direct impacts: {impact.direct_impacts.length} · Potential dependency impacts: {impact.potential_impacts.length}
              </p>
              {impact.unmapped_affected_services.length > 0 ? (
                <p className="mt-2 text-xs text-amber-700">
                  Unmapped services: {impact.unmapped_affected_services.join(', ')}
                </p>
              ) : null}
              <form onSubmit={handleSaveMapping} className="mt-4 space-y-2 border-t border-[#E5E7EB] pt-3 text-xs">
                <select value={mapServiceId} onChange={(e) => setMapServiceId(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-1.5">
                  {services.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
                <input
                  value={mapFunctionName}
                  onChange={(e) => setMapFunctionName(e.target.value)}
                  placeholder="Business function (e.g., Customer Checkout)"
                  className="w-full rounded-xl border border-[#E5E7EB] px-3 py-1.5"
                />
                <button type="submit" className="rounded-xl bg-[#111827] px-3.5 py-1.5 text-xs font-medium text-white">
                  Save Mapping
                </button>
              </form>
            </div>
          </div>
        </div>
      ) : null}

      {tab === 'reports' ? (
        <div className="space-y-5">
          <div className="grid gap-5 md:grid-cols-2">
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
              <h2 className="text-sm font-semibold text-[#111827]">Infrastructure Operations Report & CSV Exports</h2>
              <p className="mt-1 text-xs text-[#64748B]">Download genuine PDF reports and formula-safe CSV datasets for the active filters.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <a
                  href={`/api/v1/analytics/reports/operations/pdf?${csvParams.toString()}`}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#6D28D9]"
                >
                  <FileText className="h-3.5 w-3.5" /> Operations PDF
                </a>
                {(['incidents', 'executions', 'verifications', 'reliability', 'audit'] as const).map((ds) => (
                  <a
                    key={ds}
                    href={`/api/v1/analytics/exports/${ds}.csv?${csvParams.toString()}`}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs font-medium text-[#111827] hover:bg-[#F9FAFB]"
                  >
                    <Download className="h-3.5 w-3.5" /> {ds}.csv
                  </a>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
              <h2 className="text-sm font-semibold text-[#111827]">Incident Resolution Report & Timeline</h2>
              <div className="mt-3 flex flex-wrap gap-2">
                <select
                  value={selectedIncidentId}
                  onChange={(e) => setSelectedIncidentId(e.target.value)}
                  className="flex-1 rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs"
                >
                  {incidents.map((inc) => (
                    <option key={inc.id} value={inc.id}>
                      {inc.incident_number} — {inc.title}
                    </option>
                  ))}
                </select>
                {selectedIncidentId ? (
                  <>
                    <button
                      type="button"
                      onClick={() => void handleLoadIncidentDetail(selectedIncidentId)}
                      className="rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs font-medium"
                    >
                      Preview
                    </button>
                    <a
                      href={`/api/v1/analytics/reports/incident/${selectedIncidentId}/pdf`}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3 py-1.5 text-xs font-medium text-white"
                    >
                      <FileText className="h-3.5 w-3.5" /> Incident PDF
                    </a>
                  </>
                ) : null}
              </div>
              {reportPreview ? (
                <div className="mt-3 rounded-xl bg-[#FAFAFC] p-3 text-xs text-[#374151]">
                  <p className="font-semibold">{String(reportPreview.report_title ?? '')}</p>
                  <p className="mt-1">{String(reportPreview.executive_summary ?? '')}</p>
                </div>
              ) : null}
            </div>
          </div>

          {timeline.length > 0 ? (
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
              <h3 className="mb-3 text-sm font-semibold text-[#111827]">Incident Audit Timeline</h3>
              <div className="space-y-2 text-xs">
                {timeline.map((item, i) => (
                  <div key={i} className="flex items-start justify-between gap-4 border-b border-[#E5E7EB]/60 pb-2">
                    <div>
                      <span className="font-semibold text-[#111827]">{item.title}</span>
                      <p className="text-[#64748B]">{item.explanation}</p>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-[#64748B]">
                      {new Date(item.timestamp).toLocaleString()}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {tab === 'audit' ? (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#111827]">Organization Audit Trail</h2>
            <input
              value={auditActionFilter}
              onChange={(e) => setAuditActionFilter(e.target.value)}
              placeholder="Filter by action..."
              className="rounded-xl border border-[#E5E7EB] px-3 py-1.5 text-xs"
            />
          </div>
          {auditEvents.length === 0 ? (
            <EmptyState icon={ShieldAlert} title="No audit events" description="No operational audit events match your filter." />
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
      ) : null}
    </PageShell>
  );
}
