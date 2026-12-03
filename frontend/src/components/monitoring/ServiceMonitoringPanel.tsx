import { Activity, Clock, Cpu, HardDrive, ShieldCheck } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import {
  fetchServiceHealthChecks,
  fetchServiceLogs,
  fetchServiceMetrics,
  fetchServiceMonitoringConfig,
  upsertServiceMonitoringConfig,
  type HealthCheckItem,
  type MonitoringConfigItem,
  type ServiceLogItem,
  type ServiceMetricsResponse,
} from '../../services/monitoringService';
import type { ServiceItem } from '../../types/operations';
import { StatusBadge } from '../ui/StatusBadge';

interface ServiceMonitoringPanelProps {
  service: ServiceItem;
  canApprove: boolean;
  onConfigUpdated?: () => void;
}

function fmtMetric(value: number | null, suffix: string): string {
  return value === null ? 'Unavailable' : `${value}${suffix}`;
}

export function ServiceMonitoringPanel({
  service,
  canApprove,
  onConfigUpdated,
}: ServiceMonitoringPanelProps) {
  const [config, setConfig] = useState<MonitoringConfigItem | null>(null);
  const [metrics, setMetrics] = useState<ServiceMetricsResponse | null>(null);
  const [checks, setChecks] = useState<HealthCheckItem[]>([]);
  const [logs, setLogs] = useState<ServiceLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [collectorType, setCollectorType] = useState<'http' | 'database' | 'worker'>('http');
  const [targetUrl, setTargetUrl] = useState('');
  const [healthEndpoint, setHealthEndpoint] = useState('/health');
  const [maintenanceMode, setMaintenanceMode] = useState(false);
  const [isEnabled, setIsEnabled] = useState(true);
  const [isApproved, setIsApproved] = useState(false);

  const loadMonitoring = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cfgRes, metRes, chkRes, logRes] = await Promise.all([
        fetchServiceMonitoringConfig(service.id),
        fetchServiceMetrics(service.id, 10),
        fetchServiceHealthChecks(service.id, 8),
        fetchServiceLogs(service.id, 8),
      ]);
      setConfig(cfgRes.config);
      if (cfgRes.config) {
        setCollectorType(cfgRes.config.collector_type);
        setTargetUrl(cfgRes.config.target_url ?? '');
        setHealthEndpoint(cfgRes.config.health_endpoint ?? '');
        setMaintenanceMode(cfgRes.config.maintenance_mode);
        setIsEnabled(cfgRes.config.is_enabled);
        setIsApproved(cfgRes.config.is_approved);
      } else {
        setCollectorType(
          service.service_type === 'database'
            ? 'database'
            : service.service_type === 'worker'
              ? 'worker'
              : 'http',
        );
        setTargetUrl('');
        setHealthEndpoint('/health');
        setMaintenanceMode(false);
        setIsEnabled(true);
        setIsApproved(false);
      }
      setMetrics(metRes);
      setChecks(chkRes.items);
      setLogs(logRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load monitoring telemetry');
    } finally {
      setLoading(false);
    }
  }, [service.id, service.service_type]);

  useEffect(() => {
    void loadMonitoring();
  }, [loadMonitoring]);

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await upsertServiceMonitoringConfig(service.id, {
        collector_type: collectorType,
        target_url: targetUrl.trim() || null,
        health_endpoint: healthEndpoint.trim() || null,
        maintenance_mode: maintenanceMode,
        is_enabled: isEnabled,
        ...(canApprove ? { is_approved: isApproved } : {}),
      });
      await loadMonitoring();
      onConfigUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update monitoring configuration');
    } finally {
      setSaving(false);
    }
  };

  const summary = metrics?.summary;

  return (
    <div className="space-y-4">
      {error ? (
        <div className="rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/5 px-3 py-2 text-xs text-[#DC2626]">
          {error}
        </div>
      ) : null}

      {/* Telemetry Summary */}
      <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-xs font-semibold text-[#111827]">Live Telemetry</span>
          <span className="text-[11px] text-[#64748B]">
            {service.last_checked_at
              ? `Last checked ${new Date(service.last_checked_at).toLocaleTimeString()}`
              : 'Awaiting first check'}
          </span>
        </div>
        {loading ? (
          <div className="text-xs text-[#64748B]">Loading telemetry...</div>
        ) : (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="rounded-lg bg-[#FFFFFF] p-2 border border-[#E5E7EB]">
              <div className="flex items-center gap-1 text-[11px] text-[#64748B]">
                <Clock className="h-3 w-3" /> Latency
              </div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {fmtMetric(summary?.response_latency ?? summary?.db_connection_latency ?? null, ' ms')}
              </div>
            </div>
            <div className="rounded-lg bg-[#FFFFFF] p-2 border border-[#E5E7EB]">
              <div className="flex items-center gap-1 text-[11px] text-[#64748B]">
                <Activity className="h-3 w-3" /> Availability (30m)
              </div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {fmtMetric(summary?.availability_pct ?? null, '%')}
              </div>
            </div>
            <div className="rounded-lg bg-[#FFFFFF] p-2 border border-[#E5E7EB]">
              <div className="flex items-center gap-1 text-[11px] text-[#64748B]">
                <Cpu className="h-3 w-3" /> CPU Utilization
              </div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {fmtMetric(summary?.cpu_utilization ?? null, '%')}
              </div>
            </div>
            <div className="rounded-lg bg-[#FFFFFF] p-2 border border-[#E5E7EB]">
              <div className="flex items-center gap-1 text-[11px] text-[#64748B]">
                <HardDrive className="h-3 w-3" /> Memory Utilization
              </div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {fmtMetric(summary?.memory_utilization ?? null, '%')}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Monitoring Configuration */}
      <form onSubmit={(e) => void handleSaveConfig(e)} className="rounded-xl border border-[#E5E7EB] p-3 space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-[#111827]">Monitoring Configuration</span>
          <StatusBadge
            tone={
              config?.maintenance_mode
                ? 'warning'
                : config?.is_enabled && config?.is_approved
                  ? 'healthy'
                  : 'neutral'
            }
            label={service.monitoring_status ?? 'unconfigured'}
          />
        </div>

        <div className="grid grid-cols-2 gap-2 text-xs">
          <label className="block">
            <span className="text-[11px] text-[#64748B]">Collector</span>
            <select
              value={collectorType}
              onChange={(e) => setCollectorType(e.target.value as 'http' | 'database' | 'worker')}
              className="mt-1 w-full rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#111827]"
            >
              <option value="http">HTTP / API</option>
              <option value="database">PostgreSQL</option>
              <option value="worker">Worker Heartbeat</option>
            </select>
          </label>
          <label className="block">
            <span className="text-[11px] text-[#64748B]">Health Endpoint</span>
            <input
              type="text"
              value={healthEndpoint}
              onChange={(e) => setHealthEndpoint(e.target.value)}
              placeholder="/health"
              disabled={collectorType !== 'http'}
              className="mt-1 w-full rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#111827] disabled:bg-[#F7F7FB]"
            />
          </label>
        </div>

        {collectorType !== 'worker' ? (
          <label className="block text-xs">
            <span className="text-[11px] text-[#64748B]">
              {collectorType === 'database' ? 'Approved PostgreSQL Target DSN' : 'Approved Target Base URL'}
            </span>
            <input
              type="text"
              value={targetUrl}
              onChange={(e) => setTargetUrl(e.target.value)}
              placeholder={
                collectorType === 'database'
                  ? 'postgresql://monitor@localhost:5433/target_db'
                  : 'http://localhost:5000/api/v1/dev/test-target'
              }
              className="mt-1 w-full rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#111827]"
            />
          </label>
        ) : null}

        <div className="flex flex-wrap items-center gap-4 pt-1 text-xs text-[#111827]">
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={isEnabled}
              onChange={(e) => setIsEnabled(e.target.checked)}
              className="rounded border-[#E5E7EB]"
            />
            <span>Enabled</span>
          </label>
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={maintenanceMode}
              onChange={(e) => setMaintenanceMode(e.target.checked)}
              className="rounded border-[#E5E7EB]"
            />
            <span>Maintenance Mode</span>
          </label>
          {canApprove ? (
            <label className="inline-flex items-center gap-1.5 text-[#7C3AED] font-medium">
              <input
                type="checkbox"
                checked={isApproved}
                onChange={(e) => setIsApproved(e.target.checked)}
                className="rounded border-[#E5E7EB]"
              />
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>Allowlist Approved</span>
            </label>
          ) : null}
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-xl bg-[#7C3AED] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#6D28D9] disabled:opacity-60"
        >
          {saving ? 'Saving...' : 'Save Monitoring Config'}
        </button>
      </form>

      {/* Recent Health Checks */}
      <div className="rounded-xl border border-[#E5E7EB] p-3">
        <div className="mb-2 text-xs font-semibold text-[#111827]">
          Recent Health Checks ({checks.length})
        </div>
        {checks.length === 0 ? (
          <div className="text-xs text-[#64748B]">No health checks recorded yet.</div>
        ) : (
          <div className="space-y-1.5 max-h-40 overflow-y-auto">
            {checks.map((chk) => (
              <div
                key={chk.id}
                className="flex items-center justify-between rounded-lg bg-[#F7F7FB] px-2.5 py-1.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  <StatusBadge
                    tone={
                      chk.status === 'healthy'
                        ? 'healthy'
                        : chk.status === 'degraded'
                          ? 'warning'
                          : chk.status === 'unknown'
                            ? 'neutral'
                            : 'critical'
                    }
                    label={chk.status}
                  />
                  <span className="text-[#64748B]">{chk.check_type}</span>
                </div>
                <div className="text-right text-[11px] text-[#64748B]">
                  {chk.response_time_ms !== null ? `${chk.response_time_ms}ms · ` : ''}
                  {new Date(chk.checked_at).toLocaleTimeString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recent Logs */}
      <div className="rounded-xl border border-[#E5E7EB] p-3">
        <div className="mb-2 text-xs font-semibold text-[#111827]">
          Recent Service Logs ({logs.length})
        </div>
        {logs.length === 0 ? (
          <div className="text-xs text-[#64748B]">No structured logs ingested yet.</div>
        ) : (
          <div className="space-y-1.5 max-h-40 overflow-y-auto">
            {logs.map((log) => (
              <div key={log.id} className="rounded-lg bg-[#F7F7FB] px-2.5 py-1.5 text-xs">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-[#111827]">
                    [{log.level}] {log.component}
                  </span>
                  <span className="text-[#64748B]">{new Date(log.logged_at).toLocaleTimeString()}</span>
                </div>
                <div className="mt-0.5 truncate text-[#475569]">{log.message}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
