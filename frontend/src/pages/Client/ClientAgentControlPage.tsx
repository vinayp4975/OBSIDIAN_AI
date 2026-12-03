import { useEffect, useState } from 'react';
import {
  Activity,
  Hand,
  PauseCircle,
  PlayCircle,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  ExecutionBudgetStatus,
  getExecutionBudgetStatus,
} from '../../services/executionService';
import {
  activateHumanTakeover,
  AgentControlStatusResponse,
  changeAgentMode,
  getAgentControlStatus,
  pauseAutomation,
  releaseHumanTakeover,
  resumeAutomation,
} from '../../services/safetyService';

const MODE_OPTIONS: Array<{
  mode: 'observe' | 'assisted' | 'autonomous';
  title: string;
  summary: string;
}> = [
  {
    mode: 'observe',
    title: 'Observe Mode',
    summary: 'Monitoring, incident detection, investigation, and recovery planning only. Never authorizes mutations.',
  },
  {
    mode: 'assisted',
    title: 'Assisted Mode',
    summary: 'Creates persistent approval requests for eligible plans. Requires Client Admin approval bound to exact revision.',
  },
  {
    mode: 'autonomous',
    title: 'Autonomous Mode',
    summary: 'May auto-authorize eligible low-risk non-production plans when all safety checks pass. Higher risk still requires approval.',
  },
];

export function ClientAgentControlPage() {
  const { activeOrgId } = useAuth();
  const [status, setStatus] = useState<AgentControlStatusResponse | null>(null);
  const [budgetStatus, setBudgetStatus] = useState<ExecutionBudgetStatus | null>(null);
  const [selectedEnvId, setSelectedEnvId] = useState<string | null>(null);
  const [reasonInput, setReasonInput] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(envId?: string | null) {
    setLoading(true);
    setError(null);
    try {
      const [res, bud] = await Promise.all([
        getAgentControlStatus(activeOrgId, envId ?? selectedEnvId),
        getExecutionBudgetStatus(activeOrgId).catch(() => null),
      ]);
      setStatus(res);
      setBudgetStatus(bud);
      if (res.selected_environment_id) {
        setSelectedEnvId(res.selected_environment_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Agent Control status');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeOrgId]);

  const selectedEnv = status?.environments.find((e) => e.id === selectedEnvId) ?? status?.environments[0] ?? null;
  const eff = status?.effective_policy ?? null;
  const latestDecision = status?.recent_decisions?.[0] ?? null;

  async function handleModeChange(mode: 'observe' | 'assisted' | 'autonomous') {
    if (!selectedEnv) return;
    setBusy(true);
    setError(null);
    try {
      await changeAgentMode(selectedEnv.id, mode);
      await load(selectedEnv.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update operating mode');
    } finally {
      setBusy(false);
    }
  }

  async function handlePauseToggle(paused: boolean) {
    setBusy(true);
    setError(null);
    try {
      if (paused) {
        await pauseAutomation({
          scope: 'organization',
          organization_id: activeOrgId,
          reason: reasonInput.trim() || 'Emergency pause activated by Client Admin',
        });
      } else {
        await resumeAutomation({ scope: 'organization', organization_id: activeOrgId });
      }
      setReasonInput('');
      await load(selectedEnv?.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update automation pause state');
    } finally {
      setBusy(false);
    }
  }

  async function handleTakeoverToggle(activate: boolean) {
    if (!selectedEnv) return;
    setBusy(true);
    setError(null);
    try {
      if (activate) {
        await activateHumanTakeover(
          selectedEnv.id,
          reasonInput.trim() || 'Manual operator takeover requested by Client Admin',
        );
      } else {
        await releaseHumanTakeover(selectedEnv.id);
      }
      setReasonInput('');
      await load(selectedEnv.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update human takeover state');
    } finally {
      setBusy(false);
    }
  }

  return (
    <PageShell
      eyebrow="AGENT SUPERVISION"
      title="Agent Control"
      description="Manage persisted operating modes, emergency automation stop, human takeover, and inspect live safety decisions."
    >
      {error && (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Agent Status Bar */}
      <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F0E9FF] text-[#7C3AED]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs text-[#64748B]">Persisted Effective Operating Mode</div>
              <div className="mt-0.5 flex items-center gap-2 text-base font-semibold capitalize text-[#111827]">
                <span>{eff?.agent_mode ?? 'observe'} Mode</span>
                {eff?.is_paused && <StatusBadge label="Automation Paused" tone="critical" />}
                {eff?.human_takeover_active && <StatusBadge label="Human Takeover Active" tone="warning" />}
              </div>
            </div>
          </div>

          {status && status.environments.length > 0 && (
            <select
              aria-label="Select target environment"
              value={selectedEnv?.id ?? ''}
              onChange={(e) => {
                setSelectedEnvId(e.target.value);
                void load(e.target.value);
              }}
              className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-2 text-xs font-medium text-[#111827]"
            >
              {status.environments.map((env) => (
                <option key={env.id} value={env.id}>
                  {env.name} ({env.environment_type})
                </option>
              ))}
            </select>
          )}
        </div>

        {eff && (
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-xl bg-[#F8FAFC] p-3">
              <div className="text-[11px] text-[#64748B]">Max Automation Risk</div>
              <div className="mt-0.5 font-semibold capitalize text-[#111827]">
                {eff.configuration.max_automation_risk}
              </div>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3">
              <div className="text-[11px] text-[#64748B]">Policy Revision</div>
              <div className="mt-0.5 font-semibold text-[#111827]">Rev {eff.policy_revision}</div>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3">
              <div className="text-[11px] text-[#64748B]">Approval Expiry</div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {eff.configuration.approval_expiry_minutes} min
              </div>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3">
              <div className="text-[11px] text-[#64748B]">Last Safety Decision</div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {latestDecision ? new Date(latestDecision.created_at).toLocaleTimeString() : 'None recorded'}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Mode Selection Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {MODE_OPTIONS.map((opt) => {
          const isCurrent = eff?.agent_mode === opt.mode;
          const isAllowed = eff?.allowed_modes?.includes(opt.mode) ?? opt.mode === 'observe';
          return (
            <button
              key={opt.mode}
              type="button"
              disabled={loading || busy || !selectedEnv || !isAllowed || isCurrent}
              onClick={() => void handleModeChange(opt.mode)}
              className={`rounded-2xl border p-5 text-left shadow-xs transition-all ${
                isCurrent
                  ? 'border-[#7C3AED] bg-[#F5F3FF]/60'
                  : isAllowed
                    ? 'border-[#E5E7EB]/80 bg-[#FFFFFF] hover:border-[#7C3AED]/50'
                    : 'cursor-not-allowed border-[#E5E7EB] bg-[#F8FAFC] opacity-60'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-[#111827]">{opt.title}</span>
                <StatusBadge
                  label={isCurrent ? 'Active' : isAllowed ? 'Available' : 'Restricted'}
                  tone={isCurrent ? 'healthy' : 'neutral'}
                />
              </div>
              <p className="mt-2 text-xs text-[#64748B]">{opt.summary}</p>
            </button>
          );
        })}
      </div>

      {/* Safety Controls & Latest Readiness */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#111827]">
            <ShieldAlert className="h-4 w-4 text-[#7C3AED]" /> Emergency Safety Controls
          </div>
          <input
            type="text"
            value={reasonInput}
            onChange={(e) => setReasonInput(e.target.value)}
            placeholder="Reason for automation pause or human takeover..."
            className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs text-[#111827] outline-none focus:border-[#7C3AED]"
          />
          <div className="flex flex-wrap gap-2">
            {eff?.is_paused ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handlePauseToggle(false)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#10B981] px-3 py-2 text-xs font-medium text-white hover:bg-[#059669] disabled:opacity-50"
              >
                <PlayCircle className="h-3.5 w-3.5" /> Resume Automation
              </button>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handlePauseToggle(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#EF4444] px-3 py-2 text-xs font-medium text-white hover:bg-[#DC2626] disabled:opacity-50"
              >
                <PauseCircle className="h-3.5 w-3.5" /> Pause Automation
              </button>
            )}

            {selectedEnv?.human_takeover_active ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleTakeoverToggle(false)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-2 text-xs font-medium text-[#111827] hover:bg-[#F8FAFC] disabled:opacity-50"
              >
                <UserCheck className="h-3.5 w-3.5 text-[#10B981]" /> Release Human Takeover
              </button>
            ) : (
              <button
                type="button"
                disabled={busy || !selectedEnv}
                onClick={() => void handleTakeoverToggle(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#F59E0B] bg-[#FFFBEB] px-3 py-2 text-xs font-medium text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
              >
                <Hand className="h-3.5 w-3.5" /> Human Takeover
              </button>
            )}
          </div>
        </div>

        {/* Incident-Specific Readiness Score */}
        <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#111827]">
              <Activity className="h-4 w-4 text-[#7C3AED]" /> Latest Recovery Readiness
            </div>
            {latestDecision && (
              <StatusBadge
                label={`${latestDecision.readiness_score}/100 · ${latestDecision.readiness_label}`}
                tone={latestDecision.readiness_score >= 70 ? 'healthy' : 'warning'}
              />
            )}
          </div>

          {latestDecision ? (
            <div className="mt-3 space-y-2 text-xs">
              <div className="text-[#334155]">{latestDecision.decision_data?.explanation}</div>
              <div className="text-[11px] text-[#64748B]">
                Passed checks: {latestDecision.decision_data?.passed_checks?.length ?? 0} · Failed:{' '}
                {latestDecision.decision_data?.failed_checks?.length ?? 0} · Unknown:{' '}
                {latestDecision.decision_data?.unknown_checks?.length ?? 0}
              </div>
              {latestDecision.decision_data?.blocking_reasons &&
                latestDecision.decision_data.blocking_reasons.length > 0 && (
                  <div className="rounded-xl bg-[#FEF2F2] p-2.5 text-[11px] text-[#991B1B]">
                    {latestDecision.decision_data.blocking_reasons.join(' ')}
                  </div>
                )}
            </div>
          ) : (
            <p className="mt-3 text-xs text-[#64748B]">
              No evaluated recovery plan yet. Readiness scores are computed per evaluated incident plan, never fabricated.
            </p>
          )}
        </div>
      </div>

      {/* Execution Budgets & Circuit Breakers */}
      {budgetStatus && (
        <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#111827]">Execution Budgets & Circuit Breakers</h3>
            <span className="text-xs text-[#64748B]">
              Active: {budgetStatus.active_executions} / {budgetStatus.max_concurrent_recoveries_per_env} env limit
            </span>
          </div>
          {budgetStatus.circuit_breakers.length > 0 ? (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {budgetStatus.circuit_breakers.map((cb) => (
                <div key={cb.connection_id} className="flex items-center justify-between rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs">
                  <span className="font-medium text-[#111827]">{cb.name}</span>
                  <StatusBadge
                    label={`Circuit ${cb.circuit_state}`}
                    tone={cb.circuit_state === 'closed' ? 'healthy' : cb.circuit_state === 'half_open' ? 'warning' : 'critical'}
                  />
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#64748B]">No Advanced Connect execution adapters connected.</p>
          )}
        </div>
      )}

      {/* Agent Activity */}
      <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
        <h3 className="text-sm font-semibold text-[#111827]">Recent Safety Decisions</h3>
        {status?.recent_decisions && status.recent_decisions.length > 0 ? (
          <div className="mt-3 space-y-2">
            {status.recent_decisions.map((dec) => (
              <div key={dec.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E5E7EB] px-3.5 py-2.5 text-xs">
                <div>
                  <span className="font-semibold capitalize text-[#111827]">
                    {dec.decision.replace(/_/g, ' ')}
                  </span>{' '}
                  <span className="text-[#64748B]">
                    · Plan rev {dec.plan_revision} · {dec.agent_mode} mode · Readiness {dec.readiness_score}/100
                  </span>
                </div>
                <span className="text-[11px] text-[#64748B]">{new Date(dec.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-2 text-xs text-[#64748B]">No safety decisions recorded yet.</p>
        )}
      </div>
    </PageShell>
  );
}
