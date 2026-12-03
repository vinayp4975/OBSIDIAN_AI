import { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Flame, Play, RefreshCw, RotateCcw, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import { EmptyModuleState, PageShell } from '../../components/common/PageShell';
import { StatusBadge, type BadgeTone } from '../../components/ui/StatusBadge';

function toneForStatus(status: string): BadgeTone {
  const s = status.toLowerCase();
  if (s === 'healthy' || s === 'resolved' || s === 'verified') return 'healthy';
  if (s === 'critical' || s === 'unhealthy' || s === 'unreachable' || s === 'failed') return 'critical';
  if (s === 'degraded' || s === 'high' || s === 'warning') return 'warning';
  return 'neutral';
}
import { useAuth } from '../../context/AuthContext';
import {
  activateSimulatorScenario,
  getSimulatorStatus,
  resetSimulatorSandbox,
  type SimulatorStatusResponse,
} from '../../services/simulatorService';

export function ClientFailureSimulatorPage() {
  const { activeOrgId } = useAuth();
  const [data, setData] = useState<SimulatorStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyScenario, setBusyScenario] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    try {
      const res = await getSimulatorStatus(activeOrgId ?? undefined);
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load simulator status');
    } finally {
      setLoading(false);
    }
  }, [activeOrgId]);

  useEffect(() => {
    void loadStatus();
    const id = window.setInterval(() => {
      void loadStatus();
    }, 6000);
    return () => window.clearInterval(id);
  }, [loadStatus]);

  const handleActivate = async (scenarioId: string) => {
    if (!data?.sandbox) return;
    setBusyScenario(scenarioId);
    setError(null);
    setFeedback(null);
    try {
      await activateSimulatorScenario({
        connection_id: data.sandbox.connection_id,
        scenario_id: scenarioId,
        duration_seconds: 300,
      });
      setFeedback(
        `Scenario '${scenarioId}' activated in ${data.sandbox.connection_name}. OBSIDIAN monitoring will independently detect the resulting symptoms.`
      );
      await loadStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Scenario activation failed');
    } finally {
      setBusyScenario(null);
    }
  };

  const handleReset = async () => {
    if (!data?.sandbox) return;
    setResetting(true);
    setError(null);
    setFeedback(null);
    try {
      await resetSimulatorSandbox(data.sandbox.connection_id);
      setFeedback('Sandbox application state restored to healthy baseline. Historical OBSIDIAN incidents are preserved.');
      await loadStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sandbox reset failed');
    } finally {
      setResetting(false);
    }
  };

  return (
    <PageShell
      eyebrow="SANDBOX VALIDATION"
      title="Failure Simulator"
      description="Controlled fault injection restricted to explicitly registered, verified demonstration sandbox environments."
    >
      {loading && !data ? (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-8 text-xs text-[#64748B]">
          Loading sandbox environment status...
        </div>
      ) : !data?.connected || !data.sandbox ? (
        <EmptyModuleState
          icon={Flame}
          title="Sandbox environment not connected"
          summary="Failure simulation is restricted to authorized demonstration sandbox environments and is never permitted against production targets. Connect NOVA STORE via My Infrastructure → Advanced Connect with Environment Type = Demonstration Sandbox."
          statusLabel="Sandbox Required"
        />
      ) : (
        <div className="space-y-6">
          {error && (
            <div className="flex items-center gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {feedback && (
            <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>{feedback}</span>
            </div>
          )}

          {/* Connected Sandbox Header */}
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <ShieldCheck className="h-4 w-4 text-[#7C3AED]" />
                  <h2 className="text-sm font-semibold text-[#111827]">{data.sandbox.connection_name}</h2>
                  <StatusBadge
                    label={data.active_scenario ? 'Scenario Active' : 'Healthy Baseline'}
                    tone={data.active_scenario ? 'warning' : 'healthy'}
                  />
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  Environment: <strong>{data.sandbox.environment_name}</strong> ({data.sandbox.environment_type}) · Integration:{' '}
                  <code className="text-[11px]">{data.sandbox.integration_api_url}</code>
                </p>
                {data.active_scenario && (
                  <p className="mt-1.5 text-xs font-medium text-amber-700">
                    Active Scenario: <code>{data.active_scenario}</code>
                    {data.scenario_started_at ? ` · Started ${new Date(data.scenario_started_at).toLocaleTimeString()}` : ''}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void loadStatus()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-medium text-[#111827] hover:bg-[#F9FAFB]"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Refresh
                </button>
                <button
                  type="button"
                  disabled={resetting}
                  onClick={() => void handleReset()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#111827] px-3.5 py-2 text-xs font-medium text-white hover:bg-black disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> {resetting ? 'Resetting...' : 'Reset Demonstration'}
                </button>
              </div>
            </div>

            {/* Current Service States */}
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(data.services).map(([svcKey, info]) => (
                <div key={svcKey} className="rounded-xl border border-[#E5E7EB] bg-[#FAFAFC] p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-semibold text-[#111827]">{svcKey}</span>
                    <StatusBadge label={info.health_status} tone={toneForStatus(info.health_status)} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Independently Detected OBSIDIAN Incidents */}
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-[#7C3AED]" />
                <h3 className="text-sm font-semibold text-[#111827]">Independently Observed Incidents & Recovery Progress</h3>
              </div>
              <Link to="/client/incidents" className="text-xs font-medium text-[#7C3AED] hover:underline">
                View All Incidents →
              </Link>
            </div>
            {data.observed_incidents.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No incidents detected in this sandbox environment yet. Activate a scenario below to observe automatic detection.
              </p>
            ) : (
              <div className="space-y-2">
                {data.observed_incidents.map((inc) => (
                  <div
                    key={inc.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E5E7EB] px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <span className="font-mono font-semibold text-[#111827]">{inc.incident_number}</span>{' '}
                      <span className="text-[#374151]">{inc.title}</span>
                      <p className="mt-0.5 text-[11px] text-[#64748B]">
                        Detected {new Date(inc.detected_at).toLocaleString()}
                        {inc.verification_status ? ` · Verification: ${inc.verification_status}` : ''}
                        {inc.verification_score !== null ? ` (${inc.verification_score}/100)` : ''}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge label={inc.severity} tone={toneForStatus(inc.severity)} />
                      <StatusBadge label={inc.status} tone={toneForStatus(inc.status)} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Predefined Controlled Scenarios */}
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h3 className="mb-1 text-sm font-semibold text-[#111827]">Controlled Sandbox Scenarios</h3>
            <p className="mb-4 text-xs text-[#64748B]">
              Activating a scenario alters only NOVA STORE&apos;s isolated sandbox state. OBSIDIAN AI independently detects, investigates, plans, and verifies recovery.
            </p>
            <div className="grid gap-3 md:grid-cols-2">
              {data.scenarios.map((sc) => {
                const isActive = data.active_scenario === sc.id;
                return (
                  <div
                    key={sc.id}
                    className={`flex flex-col justify-between rounded-xl border p-4 ${
                      isActive ? 'border-[#7C3AED] bg-[#F5F3FF]' : 'border-[#E5E7EB] bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#111827]">
                          Scenario {sc.code}: {sc.name}
                        </span>
                        <span className="rounded-md bg-[#F3F4F6] px-2 py-0.5 font-mono text-[10px] text-[#4B5563]">
                          {sc.affected_service}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-[#4B5563]">{sc.description}</p>
                      <p className="mt-1 text-[11px] text-[#6B7280]">
                        <strong>Expected symptoms:</strong> {sc.expected_symptoms}
                      </p>
                    </div>
                    <div className="mt-3 flex justify-end">
                      <button
                        type="button"
                        disabled={busyScenario !== null}
                        onClick={() => void handleActivate(sc.id)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#6D28D9] disabled:opacity-50"
                      >
                        <Play className="h-3 w-3" />
                        {busyScenario === sc.id ? 'Activating...' : isActive ? 'Re-activate' : 'Activate Scenario'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
