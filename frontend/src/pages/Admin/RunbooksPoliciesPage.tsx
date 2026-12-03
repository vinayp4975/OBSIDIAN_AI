import { useEffect, useState } from 'react';
import { BookOpenCheck, CheckCircle2, PauseCircle, PlayCircle, ShieldCheck, ToggleLeft, ToggleRight } from 'lucide-react';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { listRunbooks, RunbookItem, updateRunbookStatus } from '../../services/recoveryService';
import {
  getGlobalPolicy,
  getSafetyActivity,
  GlobalPolicyResponse,
  pauseAutomation,
  resumeAutomation,
  updateGlobalPolicy,
} from '../../services/safetyService';

export function RunbooksPoliciesPage() {
  const [runbooks, setRunbooks] = useState<RunbookItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [globalPolicy, setGlobalPolicy] = useState<GlobalPolicyResponse | null>(null);
  const [activity, setActivity] = useState<{
    total_evaluations: number;
    blocked_count: number;
    approval_required_count: number;
    authorized_count: number;
    global_policy_revision: number;
    global_is_paused: boolean;
  } | null>(null);
  const [pauseReason, setPauseReason] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [policyBusy, setPolicyBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [rbRes, polRes, actRes] = await Promise.all([
        listRunbooks(true),
        getGlobalPolicy(),
        getSafetyActivity().catch(() => null),
      ]);
      setRunbooks(rbRes.items);
      setGlobalPolicy(polRes);
      if (actRes) setActivity(actRes);
      if (rbRes.items.length > 0 && !selectedId) {
        setSelectedId(rbRes.items[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load runbook library');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selected = runbooks.find((r) => r.id === selectedId) ?? runbooks[0] ?? null;

  async function handleToggle(rb: RunbookItem) {
    setSavingId(rb.id);
    setError(null);
    try {
      const updated = await updateRunbookStatus(rb.id, !rb.is_enabled);
      setRunbooks((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update runbook status');
    } finally {
      setSavingId(null);
    }
  }

  return (
    <PageShell
      eyebrow="PLATFORM GOVERNANCE"
      title="Runbooks & Policies"
      description="Inspect approved versioned runbook templates, capability requirements, and platform safety posture."
    >
      {error && (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-5">
          <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#111827]">
                <BookOpenCheck className="h-4 w-4 text-[#7C3AED]" /> Approved Runbook Library ({runbooks.length})
              </div>
              <span className="text-[11px] text-[#64748B]">Structured action keys only</span>
            </div>

            {loading ? (
              <div className="py-8 text-center text-xs text-[#64748B]">Loading approved runbooks...</div>
            ) : (
              <div className="mt-3 space-y-2.5">
                {runbooks.map((rb) => {
                  const isActive = selected?.id === rb.id;
                  return (
                    <div
                      key={rb.id}
                      onClick={() => setSelectedId(rb.id)}
                      className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
                        isActive
                          ? 'border-[#7C3AED] bg-[#F5F3FF]/60'
                          : 'border-[#E5E7EB] bg-[#FFFFFF] hover:border-[#CBD5E1]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-xs font-semibold text-[#111827]">{rb.name}</div>
                          <div className="mt-0.5 text-[11px] text-[#64748B]">
                            {rb.runbook_key} · v{rb.version} · {rb.category}
                          </div>
                        </div>
                        <StatusBadge
                          label={rb.is_enabled ? 'Active' : 'Inactive'}
                          tone={rb.is_enabled ? 'healthy' : 'neutral'}
                        />
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                        <span className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-[#334155]">
                          Risk: {rb.risk_level}
                        </span>
                        <span className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-[#334155]">
                          {rb.is_diagnostic_only ? 'Diagnostic-only' : `Caps: ${rb.required_capabilities.join(', ')}`}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#111827]">
                <ShieldCheck className="h-4 w-4 text-[#7C3AED]" /> Global Safety Policy (Rev{' '}
                {globalPolicy?.policy_revision ?? 1})
              </div>
              <StatusBadge
                label={globalPolicy?.is_paused ? 'Global Pause Active' : 'Enforced'}
                tone={globalPolicy?.is_paused ? 'critical' : 'healthy'}
              />
            </div>

            {globalPolicy && (
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <label className="space-y-1">
                  <span className="text-[11px] text-[#64748B]">Max Automation Risk</span>
                  <select
                    aria-label="Max automation risk"
                    value={globalPolicy.configuration.max_automation_risk}
                    disabled={policyBusy}
                    onChange={async (e) => {
                      setPolicyBusy(true);
                      try {
                        const updated = await updateGlobalPolicy({ max_automation_risk: e.target.value });
                        setGlobalPolicy((prev) => (prev ? { ...prev, ...updated } : updated));
                      } catch (err) {
                        setError(err instanceof Error ? err.message : 'Failed to update policy');
                      } finally {
                        setPolicyBusy(false);
                      }
                    }}
                    className="w-full rounded-lg border border-[#E5E7EB] px-2 py-1.5 text-xs"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </label>
                <div className="rounded-lg bg-[#F8FAFC] p-2">
                  <div className="text-[11px] text-[#64748B]">Approval Expiry</div>
                  <div className="font-semibold text-[#111827]">
                    {globalPolicy.configuration.approval_expiry_minutes} min
                  </div>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-2">
                  <div className="text-[11px] text-[#64748B]">Incident Budget</div>
                  <div className="font-semibold text-[#111827]">
                    {globalPolicy.configuration.max_authorizations_per_incident} / incident
                  </div>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-2">
                  <div className="text-[11px] text-[#64748B]">Concurrent Limit</div>
                  <div className="font-semibold text-[#111827]">
                    {globalPolicy.configuration.max_concurrent_recoveries_per_env} / env
                  </div>
                </div>
              </div>
            )}

            {activity && (
              <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
                <div className="rounded-lg bg-[#F8FAFC] p-2">
                  <div className="text-[#64748B]">Evaluated</div>
                  <div className="font-semibold text-[#111827]">{activity.total_evaluations}</div>
                </div>
                <div className="rounded-lg bg-[#FEF2F2] p-2">
                  <div className="text-[#991B1B]">Blocked</div>
                  <div className="font-semibold text-[#991B1B]">{activity.blocked_count}</div>
                </div>
                <div className="rounded-lg bg-[#FFFBEB] p-2">
                  <div className="text-[#92400E]">Approval Req</div>
                  <div className="font-semibold text-[#92400E]">{activity.approval_required_count}</div>
                </div>
              </div>
            )}

            <div className="space-y-2 border-t border-[#E5E7EB] pt-2">
              <input
                type="text"
                value={pauseReason}
                onChange={(e) => setPauseReason(e.target.value)}
                placeholder="Reason for global platform pause..."
                className="w-full rounded-lg border border-[#E5E7EB] px-2.5 py-1.5 text-xs"
              />
              {globalPolicy?.is_paused ? (
                <button
                  type="button"
                  disabled={policyBusy}
                  onClick={async () => {
                    setPolicyBusy(true);
                    try {
                      await resumeAutomation({ scope: 'global' });
                      await load();
                    } finally {
                      setPolicyBusy(false);
                    }
                  }}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#10B981] px-3 py-2 text-xs font-medium text-white hover:bg-[#059669]"
                >
                  <PlayCircle className="h-3.5 w-3.5" /> Resume Global Automation
                </button>
              ) : (
                <button
                  type="button"
                  disabled={policyBusy}
                  onClick={async () => {
                    setPolicyBusy(true);
                    try {
                      await pauseAutomation({
                        scope: 'global',
                        reason: pauseReason.trim() || 'Platform-wide emergency stop by Project Admin',
                      });
                      setPauseReason('');
                      await load();
                    } finally {
                      setPolicyBusy(false);
                    }
                  }}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#EF4444] px-3 py-2 text-xs font-medium text-white hover:bg-[#DC2626]"
                >
                  <PauseCircle className="h-3.5 w-3.5" /> Pause Global Automation
                </button>
              )}
            </div>
          </div>
        </div>

        <div className="lg:col-span-7">
          {selected ? (
            <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E5E7EB] pb-4">
                <div>
                  <div className="text-[11px] font-medium uppercase tracking-wider text-[#7C3AED]">
                    {selected.runbook_key} · Version {selected.version}
                  </div>
                  <h2 className="mt-1 text-base font-semibold text-[#111827]">{selected.name}</h2>
                  <p className="mt-1 text-xs text-[#64748B]">{selected.description}</p>
                </div>
                <button
                  type="button"
                  disabled={savingId === selected.id}
                  onClick={() => void handleToggle(selected)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F1F5F9] disabled:opacity-50"
                >
                  {selected.is_enabled ? (
                    <>
                      <ToggleRight className="h-4 w-4 text-[#10B981]" /> Deactivate Template
                    </>
                  ) : (
                    <>
                      <ToggleLeft className="h-4 w-4 text-[#64748B]" /> Activate Template
                    </>
                  )}
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div className="rounded-xl bg-[#F8FAFC] p-3">
                  <div className="text-[11px] text-[#64748B]">Risk Level</div>
                  <div className="mt-0.5 font-semibold capitalize text-[#111827]">{selected.risk_level}</div>
                </div>
                <div className="rounded-xl bg-[#F8FAFC] p-3">
                  <div className="text-[11px] text-[#64748B]">Service Types</div>
                  <div className="mt-0.5 font-semibold text-[#111827]">
                    {selected.supported_service_types.join(', ') || 'Any'}
                  </div>
                </div>
                <div className="rounded-xl bg-[#F8FAFC] p-3">
                  <div className="text-[11px] text-[#64748B]">Rollback</div>
                  <div className="mt-0.5 font-semibold text-[#111827]">
                    {selected.is_diagnostic_only ? 'Not applicable' : selected.rollback_available ? 'Available' : 'Unavailable'}
                  </div>
                </div>
                <div className="rounded-xl bg-[#F8FAFC] p-3">
                  <div className="text-[11px] text-[#64748B]">Estimated Duration</div>
                  <div className="mt-0.5 font-semibold text-[#111827]">
                    {selected.estimated_duration_range?.label || 'Unknown'}
                  </div>
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold text-[#111827]">Predefined Action Sequence</h3>
                <div className="mt-2 space-y-2">
                  {selected.steps.map((step) => (
                    <div key={step.id} className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#111827]">
                          {step.step_order}. {step.title}
                        </span>
                        <code className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[11px] text-[#475569]">
                          {step.action_key}
                        </code>
                      </div>
                      {step.description && <p className="mt-1 text-[#64748B]">{step.description}</p>}
                      <div className="mt-1.5 text-[11px] text-[#64748B]">
                        Timeout: {step.timeout_seconds}s · Retries: {step.max_retries} ·{' '}
                        {step.approval_required ? 'Requires Stage 6 Approval' : 'Read-only / Verification step'}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold text-[#111827]">Future Verification Requirements (Stage 8)</h3>
                <ul className="mt-2 space-y-1.5 text-xs text-[#475569]">
                  {selected.verification_requirements.map((vr, idx) => (
                    <li key={idx} className="flex items-center gap-2">
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                      <span>
                        <strong>{vr.check}:</strong> {vr.expected}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-8 text-center text-xs text-[#64748B]">
              Select a runbook template to inspect its details.
            </div>
          )}
        </div>
      </div>
    </PageShell>
  );
}
