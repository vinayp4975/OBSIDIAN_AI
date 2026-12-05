import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  ExternalLink,
  History,
  Lock,
  LogOut,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldAlert,
  Terminal,
  Zap,
} from 'lucide-react';
import {
  activateScenario,
  authenticateOperator,
  fetchHistory,
  fetchOverview,
  fetchScenarios,
  getStoredOperatorToken,
  logoutOperator,
  recoverScenario,
  resetAllScenarios,
} from './api';
import type {
  ControlCenterOverview,
  ControlScenario,
  LifecycleStatus,
  ScenarioHistoryEntry,
  ServiceHealthState,
  SeverityCode,
} from './types';

function serviceStatusBadge(status: ServiceHealthState) {
  switch (status) {
    case 'HEALTHY':
      return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
    case 'DEGRADED':
      return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
    case 'UNHEALTHY':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300';
    case 'UNKNOWN':
      return 'border-zinc-700 bg-zinc-800 text-zinc-400';
  }
}

function serviceDotColor(status: ServiceHealthState) {
  switch (status) {
    case 'HEALTHY':
      return 'bg-emerald-400';
    case 'DEGRADED':
      return 'bg-amber-400';
    case 'UNHEALTHY':
      return 'bg-rose-400 animate-pulse';
    case 'UNKNOWN':
      return 'bg-zinc-500';
  }
}

function severityBadge(severity: SeverityCode) {
  switch (severity) {
    case 'SEV-1':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300';
    case 'SEV-2':
      return 'border-orange-500/40 bg-orange-500/15 text-orange-300';
    case 'SEV-3':
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300';
    case 'SEV-4':
      return 'border-sky-500/40 bg-sky-500/15 text-sky-300';
  }
}

function lifecycleBadge(status: LifecycleStatus) {
  switch (status) {
    case 'ACTIVE':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300';
    case 'ACTIVATING':
    case 'RECOVERING':
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300';
    case 'RESOLVED':
      return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
    case 'FAILED':
      return 'border-rose-600/50 bg-rose-900/40 text-rose-200';
    case 'IDLE':
    default:
      return 'border-zinc-700 bg-zinc-800/80 text-zinc-400';
  }
}

export default function ControlPanel() {
  const [operatorToken, setOperatorToken] = useState<string | null>(() => getStoredOperatorToken());
  const [passcode, setPasscode] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [authLoading, setAuthLoading] = useState(false);

  const [overview, setOverview] = useState<ControlCenterOverview | null>(null);
  const [scenarios, setScenarios] = useState<ControlScenario[]>([]);
  const [history, setHistory] = useState<ScenarioHistoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [pollingPaused, setPollingPaused] = useState(false);

  const [severityFilter, setSeverityFilter] = useState<string>('ALL');
  const [serviceFilter, setServiceFilter] = useState<string>('ALL');
  const [localLifecycle, setLocalLifecycle] = useState<Record<string, LifecycleStatus>>({});
  const [confirmScenario, setConfirmScenario] = useState<ControlScenario | null>(null);
  const [showGuide, setShowGuide] = useState(false);
  const [actionBanner, setActionBanner] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const refreshAll = useCallback(async () => {
    if (!operatorToken) return;
    setLoading(true);
    try {
      const [ov, sc, hist] = await Promise.all([
        fetchOverview(),
        fetchScenarios(),
        fetchHistory(),
      ]);
      setOverview(ov);
      setScenarios(sc.scenarios);
      setHistory(hist.items);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to load Control Center telemetry.';
      if (!getStoredOperatorToken()) {
        setOperatorToken(null);
      }
      setActionBanner({ type: 'error', text: msg });
    } finally {
      setLoading(false);
    }
  }, [operatorToken]);

  useEffect(() => {
    if (!operatorToken) return;
    void refreshAll();
    if (pollingPaused) return;
    const id = window.setInterval(() => {
      void refreshAll();
    }, 5000);
    return () => window.clearInterval(id);
  }, [operatorToken, pollingPaused, refreshAll]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setAuthLoading(true);
    try {
      const tok = await authenticateOperator(passcode);
      setPasscode('');
      setOperatorToken(tok);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    await logoutOperator();
    setOperatorToken(null);
    setOverview(null);
    setScenarios([]);
    setHistory([]);
  };

  const handleInject = async (scenario: ControlScenario) => {
    setConfirmScenario(null);
    setActionBanner(null);
    setLocalLifecycle((prev) => ({ ...prev, [scenario.id]: 'ACTIVATING' }));
    try {
      await activateScenario(scenario.id, 300);
      setActionBanner({
        type: 'success',
        text: `Scenario "${scenario.name}" (${scenario.severity}) is now ACTIVE. OBSIDIAN AI will independently observe and investigate.`,
      });
      await refreshAll();
    } catch (err) {
      setLocalLifecycle((prev) => ({ ...prev, [scenario.id]: 'FAILED' }));
      setActionBanner({
        type: 'error',
        text: err instanceof Error ? err.message : 'Failed to inject scenario.',
      });
    } finally {
      setLocalLifecycle((prev) => {
        const next = { ...prev };
        delete next[scenario.id];
        return next;
      });
    }
  };

  const handleRecover = async (scenario: ControlScenario) => {
    setActionBanner(null);
    setLocalLifecycle((prev) => ({ ...prev, [scenario.id]: 'RECOVERING' }));
    try {
      await recoverScenario(scenario.id);
      setActionBanner({
        type: 'success',
        text: `Scenario "${scenario.name}" recovered cleanly.`,
      });
      await refreshAll();
    } catch (err) {
      setLocalLifecycle((prev) => ({ ...prev, [scenario.id]: 'FAILED' }));
      setActionBanner({
        type: 'error',
        text: err instanceof Error ? err.message : 'Recovery failed.',
      });
    } finally {
      setLocalLifecycle((prev) => {
        const next = { ...prev };
        delete next[scenario.id];
        return next;
      });
    }
  };

  const handleResetAll = async () => {
    setActionBanner(null);
    try {
      await resetAllScenarios();
      setActionBanner({ type: 'success', text: 'All active incident simulations have been reset.' });
      await refreshAll();
    } catch (err) {
      setActionBanner({
        type: 'error',
        text: err instanceof Error ? err.message : 'Failed to reset scenarios.',
      });
    }
  };

  const uniqueServices = useMemo(() => {
    const set = new Set<string>();
    scenarios.forEach((s) => {
      s.affected_service.split(',').forEach((svc) => set.add(svc.trim()));
    });
    return ['ALL', ...Array.from(set)];
  }, [scenarios]);

  const filteredScenarios = useMemo(() => {
    return scenarios.filter((s) => {
      if (severityFilter !== 'ALL' && s.severity !== severityFilter) return false;
      if (serviceFilter !== 'ALL' && !s.affected_service.includes(serviceFilter)) return false;
      return true;
    });
  }, [scenarios, severityFilter, serviceFilter]);

  const anyActiveScenario = scenarios.some((s) => s.lifecycle_status === 'ACTIVE');

  if (!operatorToken) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950 px-4 text-zinc-100">
        <div className="w-full max-w-md rounded-xl border border-zinc-800 bg-zinc-900 p-8 shadow-2xl">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-zinc-700 bg-zinc-800 text-zinc-200">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[11px] font-semibold tracking-widest text-zinc-400 uppercase">
                NOVA STORE // Operations
              </p>
              <h1 className="text-lg font-semibold text-zinc-100">
                Incident Simulation Control Center
              </h1>
            </div>
          </div>

          <p className="mt-4 text-xs leading-relaxed text-zinc-400">
            Restricted demonstration operator console. Enter the local operator passcode to manage controlled fault injections.
          </p>

          <form onSubmit={handleLogin} className="mt-6 space-y-4">
            <div>
              <label htmlFor="operator-passcode" className="block text-xs font-medium text-zinc-300">
                Operator Passcode
              </label>
              <input
                id="operator-passcode"
                type="password"
                required
                autoFocus
                value={passcode}
                onChange={(e) => setPasscode(e.target.value)}
                placeholder="Enter local operator passcode"
                className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-zinc-100 placeholder-zinc-600 outline-none focus:border-zinc-400"
              />
            </div>

            {authError && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
                {authError}
              </div>
            )}

            <button
              type="submit"
              disabled={authLoading}
              className="w-full rounded-lg bg-zinc-100 px-4 py-2.5 text-sm font-semibold text-zinc-950 transition hover:bg-white disabled:opacity-50"
            >
              {authLoading ? 'Verifying...' : 'Authenticate Operator'}
            </button>
          </form>

          <div className="mt-6 flex items-center justify-between border-t border-zinc-800 pt-4 text-xs text-zinc-500">
            <span>Local dev/demo environment only</span>
            <a href="/" className="text-zinc-300 hover:text-white">
              Return to Storefront
            </a>
          </div>
        </div>
      </div>
    );
  }

  const mon = overview?.monitoring;

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-700 bg-zinc-900">
              <Terminal className="h-4 w-4 text-zinc-200" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-base font-semibold tracking-tight text-zinc-100">
                  NOVA STORE — Incident Simulation Control Center
                </h1>
                <span className="rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 font-mono text-[10px] font-medium text-zinc-300 uppercase">
                  DEMO / SANDBOX
                </span>
              </div>
              <p className="text-xs text-zinc-400">
                Controlled fault injection console for independent OBSIDIAN AI detection &amp; recovery
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowGuide((g) => !g)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-zinc-700 hover:text-white"
            >
              <BookOpen className="h-3.5 w-3.5" /> Demo Guide
            </button>
            <button
              type="button"
              onClick={() => setPollingPaused((p) => !p)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-zinc-700 hover:text-white"
            >
              {pollingPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
              {pollingPaused ? 'Resume Polling' : 'Live (5s)'}
            </button>
            <button
              type="button"
              onClick={() => void refreshAll()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-zinc-700 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            {anyActiveScenario && (
              <button
                type="button"
                onClick={() => void handleResetAll()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/25"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset All Active
              </button>
            )}
            <a
              href="/"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-zinc-700 hover:text-white"
            >
              Storefront <ExternalLink className="h-3 w-3" />
            </a>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-8 px-6 py-8">
        {actionBanner && (
          <div
            className={`flex items-start justify-between gap-4 rounded-xl border px-4 py-3 text-xs ${
              actionBanner.type === 'success'
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
                : 'border-rose-500/40 bg-rose-500/10 text-rose-200'
            }`}
          >
            <div className="flex items-center gap-2.5">
              {actionBanner.type === 'success' ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              ) : (
                <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
              )}
              <span>{actionBanner.text}</span>
            </div>
            <button
              type="button"
              onClick={() => setActionBanner(null)}
              className="text-zinc-400 hover:text-white"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Collapsible Demo Guide */}
        {showGuide && (
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
            <h2 className="text-sm font-semibold text-zinc-100">Hackathon Demonstration Guide</h2>
            <p className="mt-1 text-xs text-zinc-400">
              Follow this sequence to demonstrate independent AI observability and recovery:
            </p>
            <ol className="mt-4 grid gap-3 text-xs text-zinc-300 sm:grid-cols-2 lg:grid-cols-4">
              <li className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                <span className="font-mono text-zinc-500">01.</span> Select a failure scenario below (SEV-1 through SEV-3).
              </li>
              <li className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                <span className="font-mono text-zinc-500">02.</span> Click <strong>Inject Failure</strong> to activate the controlled fault.
              </li>
              <li className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                <span className="font-mono text-zinc-500">03.</span> Observe NOVA Storefront and Live Monitoring reflect real degradation.
              </li>
              <li className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                <span className="font-mono text-zinc-500">04.</span> Open <strong>OBSIDIAN AI</strong> to watch independent detection, root-cause analysis, Safety Gate, and verified recovery.
              </li>
            </ol>
          </section>
        )}

        {/* Section A: System Overview */}
        <section>
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-zinc-400" />
              <h2 className="text-sm font-semibold tracking-wider text-zinc-300 uppercase">
                System Overview
              </h2>
            </div>
            {overview && (
              <span className="font-mono text-[11px] text-zinc-500">
                Last probe: {new Date(overview.observed_at).toLocaleTimeString()}
              </span>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(overview?.services ?? []).map((svc) => (
              <div
                key={svc.key}
                className="rounded-xl border border-zinc-800 bg-zinc-900 p-4 transition hover:border-zinc-700"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <span className={`h-2.5 w-2.5 rounded-full ${serviceDotColor(svc.status)}`} />
                    <h3 className="text-sm font-semibold text-zinc-100">{svc.name}</h3>
                  </div>
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${serviceStatusBadge(
                      svc.status
                    )}`}
                  >
                    {svc.status}
                  </span>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-y-2 text-xs">
                  <div>
                    <span className="text-zinc-500">Response Time</span>
                    <p className="font-mono text-zinc-200">
                      {svc.response_time_ms !== null ? `${svc.response_time_ms} ms` : 'N/A'}
                    </p>
                  </div>
                  <div>
                    <span className="text-zinc-500">Active Incidents</span>
                    <p className="font-mono text-zinc-200">{svc.active_incidents}</p>
                  </div>
                  <div>
                    <span className="text-zinc-500">Simulation State</span>
                    <p className="font-mono text-zinc-300">{svc.simulation_state}</p>
                  </div>
                  <div>
                    <span className="text-zinc-500">Last Check</span>
                    <p className="font-mono text-zinc-400">
                      {new Date(svc.last_checked_at).toLocaleTimeString()}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Live Monitoring Panel */}
        <section>
          <div className="mb-4 flex items-center gap-2">
            <Activity className="h-4 w-4 text-zinc-400" />
            <h2 className="text-sm font-semibold tracking-wider text-zinc-300 uppercase">
              Live Monitoring Telemetry
            </h2>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
              <p className="text-xs text-zinc-500">API Response Time</p>
              <p className="mt-1 font-mono text-xl font-semibold text-zinc-100">
                {mon?.api_response_time_ms !== null && mon?.api_response_time_ms !== undefined
                  ? `${mon.api_response_time_ms} ms`
                  : 'N/A'}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
              <p className="text-xs text-zinc-500">API Error Rate</p>
              <p className="mt-1 font-mono text-xl font-semibold text-zinc-100">
                {mon ? `${mon.api_error_rate_percent}%` : 'N/A'}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                {mon ? `${mon.api_error_count} failed / ${mon.api_total_requests} total` : 'N/A'}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
              <p className="text-xs text-zinc-500">Worker Heartbeat Age</p>
              <p className="mt-1 font-mono text-xl font-semibold text-zinc-100">
                {mon?.worker_heartbeat_age_seconds !== null &&
                mon?.worker_heartbeat_age_seconds !== undefined
                  ? `${mon.worker_heartbeat_age_seconds}s`
                  : 'N/A'}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                {mon ? `${mon.pending_orders} pending / ${mon.processed_orders} processed` : 'N/A'}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
              <p className="text-xs text-zinc-500">Connectivity &amp; Scenarios</p>
              <p className="mt-1 font-mono text-xl font-semibold text-zinc-100">
                {mon ? `${mon.active_scenario_count} Active` : 'N/A'}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                DB: {mon?.db_connected ? 'OK' : 'DOWN'} | Int: {mon?.integration_connected ? 'OK' : 'DEGRADED'}
              </p>
            </div>
          </div>
        </section>

        {/* Section B: Inject a Failure */}
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-amber-400" />
              <h2 className="text-sm font-semibold tracking-wider text-zinc-100 uppercase">
                Inject a Failure
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200 outline-none focus:border-zinc-600"
              >
                <option value="ALL">All Severities</option>
                <option value="SEV-1">SEV-1: Critical</option>
                <option value="SEV-2">SEV-2: High</option>
                <option value="SEV-3">SEV-3: Medium</option>
                <option value="SEV-4">SEV-4: Low</option>
              </select>

              <select
                aria-label="Filter by affected service"
                value={serviceFilter}
                onChange={(e) => setServiceFilter(e.target.value)}
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-200 outline-none focus:border-zinc-600"
              >
                {uniqueServices.map((svc) => (
                  <option key={svc} value={svc}>
                    {svc === 'ALL' ? 'All Services' : svc}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {filteredScenarios.map((sc) => {
              const effectiveStatus = localLifecycle[sc.id] || sc.lifecycle_status;
              const isActive = effectiveStatus === 'ACTIVE';
              const isBusy = effectiveStatus === 'ACTIVATING' || effectiveStatus === 'RECOVERING';

              return (
                <div
                  key={sc.id}
                  className={`flex flex-col justify-between rounded-xl border p-5 transition ${
                    isActive
                      ? 'border-rose-500/50 bg-zinc-900'
                      : 'border-zinc-800 bg-zinc-900 hover:border-zinc-700'
                  }`}
                >
                  <div>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${severityBadge(
                              sc.severity
                            )}`}
                          >
                            {sc.severity} ({sc.severity_label})
                          </span>
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${lifecycleBadge(
                              effectiveStatus
                            )}`}
                          >
                            {effectiveStatus}
                          </span>
                        </div>
                        <h3 className="mt-2.5 text-base font-semibold text-zinc-100">{sc.name}</h3>
                      </div>

                      <span className="rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1 font-mono text-[11px] text-zinc-400">
                        {sc.affected_service}
                      </span>
                    </div>

                    <p className="mt-2 text-xs leading-relaxed text-zinc-400">{sc.description}</p>

                    <div className="mt-4 space-y-2 rounded-lg border border-zinc-800/80 bg-zinc-950 p-3 text-xs">
                      <div>
                        <span className="font-medium text-zinc-400">Expected Impact: </span>
                        <span className="text-zinc-300">{sc.expected_impact}</span>
                      </div>
                      <div>
                        <span className="font-medium text-zinc-400">OBSIDIAN Detection: </span>
                        <span className="text-zinc-300">{sc.expected_obsidian_detection}</span>
                      </div>
                      {isActive && sc.activated_at && (
                        <div className="flex items-center gap-1.5 pt-1 font-mono text-[11px] text-rose-300">
                          <Clock className="h-3 w-3" />
                          Activated at {new Date(sc.activated_at).toLocaleTimeString()}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="mt-4 flex items-center gap-2.5 border-t border-zinc-800 pt-4">
                    {isActive || effectiveStatus === 'RECOVERING' ? (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleRecover(sc)}
                        className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-4 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25 disabled:opacity-50"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        {effectiveStatus === 'RECOVERING' ? 'Recovering...' : 'Recover / Reset'}
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={isBusy || anyActiveScenario}
                        onClick={() => {
                          if (sc.requires_confirmation) {
                            setConfirmScenario(sc);
                          } else {
                            void handleInject(sc);
                          }
                        }}
                        className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        <ShieldAlert className="h-3.5 w-3.5" />
                        {effectiveStatus === 'ACTIVATING'
                          ? 'Injecting...'
                          : anyActiveScenario
                            ? 'Another Scenario Active'
                            : 'Inject Failure'}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Scenario History */}
        <section>
          <div className="mb-4 flex items-center gap-2">
            <History className="h-4 w-4 text-zinc-400" />
            <h2 className="text-sm font-semibold tracking-wider text-zinc-300 uppercase">
              Simulated Scenario History
            </h2>
          </div>

          {history.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-8 text-center text-xs text-zinc-500">
              No simulated incidents have been triggered in this session yet.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-zinc-800 bg-zinc-900">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-zinc-800 bg-zinc-950 text-[11px] font-semibold tracking-wider text-zinc-400 uppercase">
                  <tr>
                    <th className="px-4 py-3">Scenario</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Service</th>
                    <th className="px-4 py-3">Lifecycle</th>
                    <th className="px-4 py-3">Activated</th>
                    <th className="px-4 py-3">Recovered</th>
                    <th className="px-4 py-3">Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {history.map((item) => (
                    <tr key={item.id} className="hover:bg-zinc-800/40">
                      <td className="px-4 py-3 font-medium text-zinc-200">
                        <div>{item.scenario_name}</div>
                        <div className="font-mono text-[10px] text-zinc-500">SIMULATED · {item.scenario_id}</div>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${severityBadge(
                            item.severity
                          )}`}
                        >
                          {item.severity}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-zinc-300">{item.affected_service}</td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded border px-2 py-0.5 font-mono text-[10px] ${lifecycleBadge(
                            item.lifecycle_status
                          )}`}
                        >
                          {item.lifecycle_status}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-zinc-400">
                        {new Date(item.activated_at).toLocaleTimeString()}
                      </td>
                      <td className="px-4 py-3 font-mono text-zinc-400">
                        {item.recovered_at ? new Date(item.recovered_at).toLocaleTimeString() : '—'}
                      </td>
                      <td className="px-4 py-3 text-zinc-300">{item.outcome}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>

      {/* SEV-1 Confirmation Dialog */}
      {confirmScenario && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Confirm Critical Incident Injection"
        >
          <div className="w-full max-w-md rounded-xl border border-rose-500/40 bg-zinc-900 p-6 shadow-2xl">
            <div className="flex items-start gap-3">
              <AlertOctagon className="mt-0.5 h-6 w-6 shrink-0 text-rose-400" />
              <div>
                <p className="font-mono text-[11px] font-semibold text-rose-300 uppercase">
                  {confirmScenario.severity} Critical Confirmation
                </p>
                <h3 className="mt-1 text-base font-semibold text-zinc-100">
                  Inject {confirmScenario.name}?
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-zinc-400">
                  {confirmScenario.expected_impact}
                </p>
              </div>
            </div>

            <div className="mt-6 flex justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setConfirmScenario(null)}
                className="rounded-lg border border-zinc-700 bg-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleInject(confirmScenario)}
                className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500"
              >
                Confirm &amp; Inject Failure
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
