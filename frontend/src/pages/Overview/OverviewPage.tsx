import { AlertCircle, Cpu, Database, Globe, Server } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge, type BadgeTone } from '../../components/ui/StatusBadge';
import type { AppOutletContext } from '../../layouts/AppLayout';
import { fetchDashboardSummary } from '../../services/systemService';
import type { DashboardSummaryData } from '../../types/system';

function mapStatusTone(status: string | undefined): BadgeTone {
  switch (status) {
    case 'healthy':
    case 'configured':
      return 'healthy';
    case 'unconfigured':
    case 'not_connected':
      return 'warning';
    case 'unhealthy':
      return 'critical';
    default:
      return 'neutral';
  }
}

export function OverviewPage() {
  const { status, loading, error, errorCode, lastCheckedAt } =
    useOutletContext<AppOutletContext>();
  const [summary, setSummary] = useState<DashboardSummaryData | null>(null);
  const [summaryLoading, setSummaryLoading] = useState<boolean>(true);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadSummary = async () => {
      if (error) {
        setSummary(null);
        setSummaryLoading(false);
        return;
      }
      setSummaryLoading(true);
      try {
        const data = await fetchDashboardSummary();
        if (active) {
          setSummary(data);
          setSummaryError(null);
        }
      } catch (err) {
        if (active) {
          setSummary(null);
          setSummaryError(err instanceof Error ? err.message : 'Unable to load dashboard summary');
        }
      } finally {
        if (active) {
          setSummaryLoading(false);
        }
      }
    };
    void loadSummary();
    return () => {
      active = false;
    };
  }, [error, lastCheckedAt]);

  return (
    <PageShell
      title="Platform Overview"
      description="Live backend connectivity, PostgreSQL readiness, and operational summary for OBSIDIAN AI."
      stageTag="Stage 1B Operational Foundation"
    >
      {error ? (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 p-4 text-sm text-[#F4F4F5]"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#EF4444]" aria-hidden="true" />
          <div>
            <div className="font-semibold text-[#EF4444]">
              Backend API Unavailable ({errorCode ?? 'ERROR'})
            </div>
            <p className="mt-1 text-[#A1A1AA]">
              {error}. Start the backend service on port 5000 or verify{' '}
              <code className="rounded bg-[#111318] px-1.5 py-0.5 text-xs text-[#F4F4F5]">
                VITE_API_BASE_URL
              </code>
              .
            </p>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-lg border border-[#272B35] bg-[#16191F] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
              Backend Service
            </span>
            <Server className="h-4 w-4 text-[#6366F1]" aria-hidden="true" />
          </div>
          <div className="mt-3">
            {loading && !status ? (
              <StatusBadge label="Checking..." tone="accent" />
            ) : status ? (
              <StatusBadge label={status.backend.status} tone="healthy" />
            ) : (
              <StatusBadge label="unavailable" tone="critical" />
            )}
          </div>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            {status
              ? `${status.backend.service} v${status.version} (${status.environment})`
              : 'Waiting for Express API response'}
          </p>
        </div>

        <div className="rounded-lg border border-[#272B35] bg-[#16191F] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
              PostgreSQL Store
            </span>
            <Database className="h-4 w-4 text-[#22D3EE]" aria-hidden="true" />
          </div>
          <div className="mt-3">
            {loading && !status ? (
              <StatusBadge label="Checking..." tone="accent" />
            ) : status ? (
              <StatusBadge
                label={status.database.status}
                tone={mapStatusTone(status.database.status)}
              />
            ) : (
              <StatusBadge label="not_checked" tone="neutral" />
            )}
          </div>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            {status ? status.database.message : 'Requires active backend connection'}
          </p>
        </div>

        <div className="rounded-lg border border-[#272B35] bg-[#16191F] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
              AI Provider
            </span>
            <Cpu className="h-4 w-4 text-[#6366F1]" aria-hidden="true" />
          </div>
          <div className="mt-3">
            {loading && !status ? (
              <StatusBadge label="Checking..." tone="accent" />
            ) : status ? (
              <StatusBadge
                label={status.aiProvider.status}
                tone={mapStatusTone(status.aiProvider.status)}
              />
            ) : (
              <StatusBadge label="not_checked" tone="neutral" />
            )}
          </div>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            {status?.aiProvider.provider
              ? `Provider: ${status.aiProvider.provider}`
              : 'AI investigation engine deferred to Stage 4'}
          </p>
        </div>

        <div className="rounded-lg border border-[#272B35] bg-[#16191F] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
              Target Environment
            </span>
            <Globe className="h-4 w-4 text-[#22D3EE]" aria-hidden="true" />
          </div>
          <div className="mt-3">
            {loading && !status ? (
              <StatusBadge label="Checking..." tone="accent" />
            ) : status ? (
              <StatusBadge
                label={status.targetEnvironment.status}
                tone={mapStatusTone(status.targetEnvironment.status)}
              />
            ) : (
              <StatusBadge label="not_checked" tone="neutral" />
            )}
          </div>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            Separate Demo IT Environment deferred to Stage 3
          </p>
        </div>
      </div>

      <section className="rounded-lg border border-[#272B35] bg-[#16191F] p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#F4F4F5]">Database-Backed Operational Summary</h2>
          <span className="text-xs text-[#A1A1AA]">
            {summaryLoading ? 'Loading...' : summary ? 'Live PostgreSQL' : 'Unavailable'}
          </span>
        </div>
        {summaryError ? (
          <p className="mt-2 text-sm text-[#EF4444]">{summaryError}</p>
        ) : summary ? (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-md border border-[#272B35] bg-[#111318] p-3">
              <div className="text-xs text-[#A1A1AA]">Registered Services</div>
              <div className="mt-1 text-lg font-semibold text-[#F4F4F5]">{summary.total_services}</div>
            </div>
            <div className="rounded-md border border-[#272B35] bg-[#111318] p-3">
              <div className="text-xs text-[#A1A1AA]">Active Incidents</div>
              <div className="mt-1 text-lg font-semibold text-[#F4F4F5]">{summary.active_incidents}</div>
            </div>
            <div className="rounded-md border border-[#272B35] bg-[#111318] p-3">
              <div className="text-xs text-[#A1A1AA]">Critical Active</div>
              <div className="mt-1 text-lg font-semibold text-[#F4F4F5]">
                {summary.critical_active_incidents}
              </div>
            </div>
            <div className="rounded-md border border-[#272B35] bg-[#111318] p-3">
              <div className="text-xs text-[#A1A1AA]">Verified Resolved</div>
              <div className="mt-1 text-lg font-semibold text-[#F4F4F5]">
                {summary.verified_resolved_incidents}
              </div>
            </div>
          </div>
        ) : (
          <p className="mt-2 text-sm text-[#A1A1AA]">
            Dashboard summary unavailable while backend or PostgreSQL is disconnected.
          </p>
        )}
        {lastCheckedAt ? (
          <p className="mt-3 font-mono text-xs text-[#A1A1AA]">
            Last status check: {new Date(lastCheckedAt).toLocaleString()}
          </p>
        ) : null}
      </section>
    </PageShell>
  );
}
