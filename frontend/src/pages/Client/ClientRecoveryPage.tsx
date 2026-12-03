import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertCircle,
  BookOpenCheck,
  CheckCircle2,
  CheckSquare,
  Eye,
  FlaskConical,
  GitBranch,
  History,
  Play,
  RefreshCw,
  Save,
  ShieldAlert,
} from 'lucide-react';
import { PageShell } from '../../components/common/PageShell';
import { ExecutionTimelinePanel } from '../../components/execution/ExecutionTimelinePanel';
import { WhatIfVisualizer } from '../../components/recovery/WhatIfVisualizer';
import { VerificationPanel } from '../../components/verification/VerificationPanel';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  executeRecoveryPlan,
  ExecutionItem,
  listExecutions,
  rollbackExecution,
} from '../../services/executionService';
import {
  listVerifications,
  reassessVerification,
  startIncidentVerification,
  VerificationResultItem,
} from '../../services/verificationService';
import {
  evaluateRecoveryPlan,
  getRecoveryPlanHistory,
  listRecoveryQueue,
  RecoveryPlanItem,
  RecoveryQueueRow,
  runWhatIfSimulation,
  WhatIfSimulationResult,
} from '../../services/recoveryService';
import { evaluatePlanSafety, SafetyDecisionItem } from '../../services/safetyService';

function toneForPlanStatus(status: string): 'healthy' | 'warning' | 'critical' | 'neutral' {
  if (status === 'ready_for_safety_evaluation' || status === 'evaluated') return 'healthy';
  if (status === 'blocked') return 'critical';
  if (status === 'draft') return 'warning';
  return 'neutral';
}

export function ClientRecoveryPage() {
  const { activeOrgId } = useAuth();
  const [queue, setQueue] = useState<RecoveryQueueRow[]>([]);
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const [activePlan, setActivePlan] = useState<RecoveryPlanItem | null>(null);
  const [safetyDecision, setSafetyDecision] = useState<SafetyDecisionItem | null>(null);
  const [history, setHistory] = useState<RecoveryPlanItem[]>([]);
  const [executions, setExecutions] = useState<ExecutionItem[]>([]);
  const [verifications, setVerifications] = useState<VerificationResultItem[]>([]);
  const [selectedRunbookId, setSelectedRunbookId] = useState<string | null>(null);
  const [whatIfOverride, setWhatIfOverride] = useState<{
    what_if_simulation: WhatIfSimulationResult;
    dry_run_preview: RecoveryPlanItem['plan_data']['dry_run_preview'];
  } | null>(null);
  const [activeTab, setActiveTab] = useState<'what_if' | 'comparison' | 'dry_run' | 'execution' | 'verification' | 'history'>('what_if');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadQueue(keepSelection = true) {
    setLoading(true);
    setError(null);
    try {
      const res = await listRecoveryQueue(activeOrgId);
      setQueue(res.items);
      if (res.items.length > 0) {
        const nextId =
          keepSelection && selectedIncidentId && res.items.some((r) => r.incident_id === selectedIncidentId)
            ? selectedIncidentId
            : res.items[0].incident_id;
        setSelectedIncidentId(nextId);
      } else {
        setSelectedIncidentId(null);
        setActivePlan(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load recovery queue');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadQueue(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeOrgId]);

  const selectedRow = useMemo(
    () => queue.find((q) => q.incident_id === selectedIncidentId) ?? null,
    [queue, selectedIncidentId],
  );

  useEffect(() => {
    setWhatIfOverride(null);
    if (!selectedRow) {
      setActivePlan(null);
      setHistory([]);
      setSelectedRunbookId(null);
      return;
    }
    setActivePlan(selectedRow.recovery_plan);
    setSafetyDecision(selectedRow.safety_decision ?? null);
    setSelectedRunbookId(selectedRow.recovery_plan?.runbook_id ?? null);
    void getRecoveryPlanHistory(selectedRow.incident_id)
      .then((res) => setHistory(res.items))
      .catch(() => setHistory([]));
    void listExecutions(activeOrgId, selectedRow.incident_id)
      .then((res) => setExecutions(res.items))
      .catch(() => setExecutions([]));
    void listVerifications(activeOrgId, selectedRow.incident_id)
      .then((res) => setVerifications(res.items))
      .catch(() => setVerifications([]));
  }, [selectedRow, activeOrgId]);

  async function handleSaveOrReassess(force: boolean) {
    if (!selectedRow) return;
    setBusy(true);
    setError(null);
    try {
      const res = await evaluateRecoveryPlan(selectedRow.incident_id, {
        runbook_id: selectedRunbookId,
        force,
      });
      setActivePlan(res.recovery_plan);
      setWhatIfOverride(null);
      await loadQueue(true);
      const hist = await getRecoveryPlanHistory(selectedRow.incident_id);
      setHistory(hist.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to evaluate recovery plan');
    } finally {
      setBusy(false);
    }
  }

  async function handleRunWhatIf(runbookId?: string | null) {
    if (!selectedRow) return;
    setBusy(true);
    setError(null);
    try {
      const targetRb = runbookId !== undefined ? runbookId : selectedRunbookId;
      const res = await runWhatIfSimulation(selectedRow.incident_id, { runbook_id: targetRb });
      setWhatIfOverride({
        what_if_simulation: res.what_if_simulation,
        dry_run_preview: res.dry_run_preview,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run What-If simulation');
    } finally {
      setBusy(false);
    }
  }

  const displayedWhatIf = whatIfOverride?.what_if_simulation ?? activePlan?.plan_data?.what_if_simulation ?? null;
  const displayedDryRun = whatIfOverride?.dry_run_preview ?? activePlan?.plan_data?.dry_run_preview ?? null;
  const candidates = activePlan?.plan_data?.candidates ?? [];
  const strategies = activePlan?.plan_data?.strategy_comparison ?? [];
  const selectedCand = activePlan?.plan_data?.selected_candidate ?? null;

  return (
    <PageShell
      eyebrow="RECOVERY & RUNBOOKS"
      title="Runbooks & Recovery"
      description="Evaluate matched runbooks, compare strategies, run non-mutating What-If simulations, and prepare versioned recovery plans."
    >
      {error && (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Recovery Queue */}
        <div className="lg:col-span-4">
          <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#111827]">
                <Activity className="h-4 w-4 text-[#7C3AED]" /> Recovery Queue ({queue.length})
              </div>
              <button
                type="button"
                onClick={() => void loadQueue(true)}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#111827]"
                title="Refresh recovery queue"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>

            {loading ? (
              <div className="py-10 text-center text-xs text-[#64748B]">Loading active incidents...</div>
            ) : queue.length === 0 ? (
              <div className="py-10 text-center text-xs text-[#64748B]">
                No active incidents requiring recovery planning.
              </div>
            ) : (
              <div className="mt-3 space-y-2.5">
                {queue.map((item) => {
                  const isSelected = item.incident_id === selectedIncidentId;
                  const planStatus = item.recovery_plan?.status ?? 'not_evaluated';
                  return (
                    <div
                      key={item.incident_id}
                      onClick={() => setSelectedIncidentId(item.incident_id)}
                      className={`cursor-pointer rounded-xl border p-3 transition-all ${
                        isSelected
                          ? 'border-[#7C3AED] bg-[#F5F3FF]/70'
                          : 'border-[#E5E7EB] bg-[#FFFFFF] hover:border-[#CBD5E1]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#111827]">{item.incident_number}</span>
                        <StatusBadge
                          label={planStatus.replace(/_/g, ' ')}
                          tone={toneForPlanStatus(planStatus)}
                        />
                      </div>
                      <div className="mt-1 truncate text-xs font-medium text-[#334155]">{item.title}</div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
                        <span>{item.service_name ?? 'Unassigned service'}</span>
                        <span>·</span>
                        <span className="capitalize">{item.severity}</span>
                        <span>·</span>
                        <span>{item.priority_band} ({item.priority_score})</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Recovery Planning Workspace */}
        <div className="space-y-4 lg:col-span-8">
          {!selectedRow ? (
            <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-10 text-center text-xs text-[#64748B]">
              Select an incident from the recovery queue to inspect runbook candidates, run What-If analysis, and preview recovery steps.
            </div>
          ) : (
            <>
              {/* Recommended Recovery & Actions */}
              <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-[#7C3AED]">
                      <BookOpenCheck className="h-3.5 w-3.5" /> Recommended Recovery · {selectedRow.incident_number}
                    </div>
                    <h2 className="mt-1 text-base font-semibold text-[#111827]">
                      {selectedCand?.runbook_name ?? 'No Automated Recovery Plan Prepared Yet'}
                    </h2>
                    <p className="mt-1 text-xs text-[#475569]">
                      {activePlan?.strategy_summary ??
                        'Run a non-mutating evaluation to match predefined runbooks, check capabilities, and generate a versioned recovery plan.'}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleRunWhatIf()}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#7C3AED]/30 bg-[#F5F3FF] px-3 py-1.5 text-xs font-medium text-[#6D28D9] hover:bg-[#EDE9FE] disabled:opacity-50"
                    >
                      <FlaskConical className="h-3.5 w-3.5" /> Run What-If Analysis
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleSaveOrReassess(false)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#6D28D9] disabled:opacity-50"
                    >
                      <Save className="h-3.5 w-3.5" /> {activePlan ? 'Save Plan' : 'Evaluate & Save Plan'}
                    </button>
                    {activePlan && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleSaveOrReassess(true)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F8FAFC] disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Reassess Plan
                      </button>
                    )}
                  </div>
                </div>

                {activePlan && (
                  <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5">
                      <div className="text-[11px] text-[#64748B]">Plan Revision</div>
                      <div className="mt-0.5 font-semibold text-[#111827]">
                        v{activePlan.plan_revision} ({activePlan.status.replace(/_/g, ' ')})
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5">
                      <div className="text-[11px] text-[#64748B]">Preliminary Risk</div>
                      <div className="mt-0.5 font-semibold capitalize text-[#111827]">{activePlan.risk_level}</div>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5">
                      <div className="text-[11px] text-[#64748B]">Duration Estimate</div>
                      <div className="mt-0.5 font-semibold text-[#111827]">
                        {activePlan.plan_data?.duration_estimate?.label ?? 'Unknown duration'}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5">
                      <div className="text-[11px] text-[#64748B]">Rollback Readiness</div>
                      <div className="mt-0.5 font-semibold capitalize text-[#111827]">
                        {(activePlan.rollback_status ?? 'unknown').replace(/_/g, ' ')}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5">
                      <div className="text-[11px] text-[#64748B]">Historical Outcomes</div>
                      <div className="mt-0.5 font-semibold text-[#111827]">
                        {activePlan.plan_data?.historical_recovery?.verified_count
                          ? `${activePlan.plan_data.historical_recovery.verified_count} verified`
                          : 'No verified history'}
                      </div>
                    </div>
                  </div>
                )}

                {activePlan?.status === 'blocked' && (
                  <div className="mt-3 flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs text-[#991B1B]">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                    <div>
                      <span className="font-semibold">Plan Blocked from Future Execution: </span>
                      {selectedCand?.ineligible_reasons?.join(' ') ||
                        'Mandatory preconditions or required integration capabilities are unsatisfied.'}
                    </div>
                  </div>
                )}

                {safetyDecision && (
                  <div className="mt-3 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] p-3 text-xs space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-semibold text-[#111827]">
                        Safety Gate:{' '}
                        <span className="capitalize">{safetyDecision.decision.replace(/_/g, ' ')}</span> ·{' '}
                        <span className="capitalize">{safetyDecision.agent_mode} Mode</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          label={`Readiness ${safetyDecision.readiness_score}/100 (${safetyDecision.readiness_label})`}
                          tone={safetyDecision.readiness_score >= 70 ? 'healthy' : 'warning'}
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={async () => {
                            if (!activePlan) return;
                            setBusy(true);
                            try {
                              const res = await evaluatePlanSafety(activePlan.id);
                              setSafetyDecision(res.safety_decision);
                            } finally {
                              setBusy(false);
                            }
                          }}
                          className="rounded-lg border border-[#E5E7EB] bg-white px-2 py-1 text-[11px] font-medium text-[#111827] hover:bg-[#F1F5F9]"
                        >
                          Re-check Safety
                        </button>
                        {safetyDecision.decision === 'authorized_for_future_execution' && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={async () => {
                              if (!activePlan) return;
                              setBusy(true);
                              setError(null);
                              try {
                                await executeRecoveryPlan(activePlan.id);
                                const exRes = await listExecutions(activeOrgId, selectedRow.incident_id);
                                setExecutions(exRes.items);
                                setActiveTab('execution');
                              } catch (err) {
                                setError(err instanceof Error ? err.message : 'Execution failed');
                              } finally {
                                setBusy(false);
                              }
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-[#10B981] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#059669] disabled:opacity-50"
                          >
                            <Play className="h-3 w-3" /> Execute Authorized Sandbox Plan
                          </button>
                        )}
                      </div>
                    </div>
                    <p className="text-[#475569]">{safetyDecision.decision_data?.explanation}</p>
                  </div>
                )}
              </div>

              {/* Workspace Tabs */}
              <div className="flex flex-wrap gap-2 border-b border-[#E5E7EB] pb-2">
                {[
                  { key: 'what_if', label: 'What-If Simulator', icon: GitBranch },
                  { key: 'comparison', label: 'Compare Strategies', icon: BookOpenCheck },
                  { key: 'dry_run', label: 'Preview Recovery Plan', icon: Eye },
                  { key: 'execution', label: `Execution (${executions.length})`, icon: Play },
                  { key: 'verification', label: `Verification (${verifications.length})`, icon: CheckSquare },
                  { key: 'history', label: `Revision History (${history.length})`, icon: History },
                ].map((tab) => {
                  const Icon = tab.icon;
                  const active = activeTab === tab.key;
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      onClick={() => setActiveTab(tab.key as typeof activeTab)}
                      className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition-all ${
                        active
                          ? 'bg-[#111827] text-white'
                          : 'bg-[#FFFFFF] text-[#475569] hover:bg-[#F1F5F9]'
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" /> {tab.label}
                    </button>
                  );
                })}
              </div>

              {/* Tab Content */}
              {activeTab === 'what_if' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold text-[#111827]">What-If Recovery Simulator</h3>
                      <p className="text-xs text-[#64748B]">
                        Non-mutating dependency scenario analysis. Predicted outcomes are never shown as verified healthy.
                      </p>
                    </div>
                    {candidates.length > 0 && (
                      <select
                        aria-label="Select recovery strategy for What-If simulation"
                        value={selectedRunbookId ?? ''}
                        onChange={(e) => {
                          const val = e.target.value || null;
                          setSelectedRunbookId(val);
                          void handleRunWhatIf(val);
                        }}
                        className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs text-[#111827]"
                      >
                        {candidates.map((c) => (
                          <option key={c.runbook_id} value={c.runbook_id}>
                            {c.runbook_name} ({c.match_score}/100{c.eligible ? '' : ' · Blocked'})
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {displayedWhatIf ? (
                    <WhatIfVisualizer simulation={displayedWhatIf} />
                  ) : (
                    <div className="py-8 text-center text-xs text-[#64748B]">
                      Click <strong>Run What-If Analysis</strong> or <strong>Evaluate & Save Plan</strong> to inspect dependency effects.
                    </div>
                  )}
                </div>
              )}

              {activeTab === 'comparison' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
                  <h3 className="text-sm font-semibold text-[#111827]">Strategy Comparison</h3>
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#E5E7EB] text-[11px] text-[#64748B]">
                          <th className="py-2 pr-3">Strategy</th>
                          <th className="py-2 pr-3">Match</th>
                          <th className="py-2 pr-3">Risk</th>
                          <th className="py-2 pr-3">Capabilities</th>
                          <th className="py-2 pr-3">Duration</th>
                          <th className="py-2 pr-3">Rollback</th>
                          <th className="py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#F1F5F9]">
                        {strategies.map((st) => (
                          <tr key={st.strategy_id}>
                            <td className="py-2.5 pr-3 font-medium text-[#111827]">{st.name}</td>
                            <td className="py-2.5 pr-3">{st.match_score !== null ? `${st.match_score}/100` : '—'}</td>
                            <td className="py-2.5 pr-3 capitalize">{st.risk_level}</td>
                            <td className="py-2.5 pr-3 text-[#475569]">
                              {st.missing_capabilities.length > 0
                                ? `Missing: ${st.missing_capabilities.join(', ')}`
                                : st.required_capabilities.join(', ') || 'None (Read-only)'}
                            </td>
                            <td className="py-2.5 pr-3 text-[#475569]">{st.estimated_duration_label}</td>
                            <td className="py-2.5 pr-3">{st.rollback_available ? 'Available' : 'Unavailable / N/A'}</td>
                            <td className="py-2.5">
                              <StatusBadge
                                label={st.eligible ? 'Eligible' : 'Blocked'}
                                tone={st.eligible ? 'healthy' : 'critical'}
                              />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {activeTab === 'dry_run' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-[#111827]">Non-Mutating Dry-Run Preview</h3>
                    <span className="rounded-full bg-[#F1F5F9] px-2.5 py-0.5 text-[11px] font-medium text-[#475569]">
                      Zero infrastructure mutations
                    </span>
                  </div>
                  {displayedDryRun ? (
                    <>
                      <div className="rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] p-3 text-xs text-[#475569]">
                        {displayedDryRun.preview_disclaimer}
                      </div>
                      <div>
                        <div className="text-xs font-semibold text-[#111827]">Preconditions</div>
                        <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {displayedDryRun.preconditions.map((pre) => (
                            <div key={pre.key} className="flex items-center justify-between rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs">
                              <span className="text-[#334155]">{pre.label}</span>
                              <span className="inline-flex items-center gap-1 font-medium capitalize">
                                {pre.status === 'satisfied' ? (
                                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                                ) : (
                                  <AlertCircle className="h-3.5 w-3.5 text-[#F59E0B]" />
                                )}
                                {pre.status.replace(/_/g, ' ')}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs font-semibold text-[#111827]">Proposed Action Sequence</div>
                        <div className="mt-2 space-y-2">
                          {displayedDryRun.proposed_action_sequence.map((step) => (
                            <div key={step.step_order} className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-[#111827]">
                                  {step.step_order}. {step.title}
                                </span>
                                <code className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[11px] text-[#475569]">
                                  {step.action_key}
                                </code>
                              </div>
                              {step.description && <p className="mt-1 text-[#64748B]">{step.description}</p>}
                            </div>
                          ))}
                        </div>
                      </div>
                    </>
                  ) : (
                    <div className="py-8 text-center text-xs text-[#64748B]">
                      Evaluate a plan or run a What-If simulation to view the dry-run preview.
                    </div>
                  )}
                </div>
              )}

              {activeTab === 'execution' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-4">
                  <div>
                    <h3 className="text-sm font-semibold text-[#111827]">Controlled Execution & Rollback Timeline</h3>
                    <p className="text-xs text-[#64748B]">
                      Executes only authorized sandbox plans. Completed actions remain awaiting independent Stage 8 verification.
                    </p>
                  </div>
                  <ExecutionTimelinePanel
                    executions={executions}
                    busy={busy}
                    onRollback={async (exeId) => {
                      setBusy(true);
                      setError(null);
                      try {
                        await rollbackExecution(exeId);
                        const exRes = await listExecutions(activeOrgId, selectedRow.incident_id);
                        setExecutions(exRes.items);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : 'Rollback failed');
                      } finally {
                        setBusy(false);
                      }
                    }}
                  />
                </div>
              )}

              {activeTab === 'verification' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs space-y-4">
                  <div>
                    <h3 className="text-sm font-semibold text-[#111827]">Independent Recovery Verification</h3>
                    <p className="text-xs text-[#64748B]">
                      Evaluates fresh independent observations, dependency recovery, and stabilization before resolving incidents.
                    </p>
                  </div>
                  <VerificationPanel
                    verifications={verifications}
                    busy={busy}
                    onStartVerification={async () => {
                      if (!selectedRow) return;
                      setBusy(true);
                      setError(null);
                      try {
                        await startIncidentVerification(selectedRow.incident_id);
                        const vRes = await listVerifications(activeOrgId, selectedRow.incident_id);
                        setVerifications(vRes.items);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : 'Failed to start verification');
                      } finally {
                        setBusy(false);
                      }
                    }}
                    onReassess={async (vrId) => {
                      setBusy(true);
                      setError(null);
                      try {
                        await reassessVerification(vrId);
                        const vRes = await listVerifications(activeOrgId, selectedRow.incident_id);
                        setVerifications(vRes.items);
                        await loadQueue(true);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : 'Failed to reassess verification');
                      } finally {
                        setBusy(false);
                      }
                    }}
                  />
                </div>
              )}

              {activeTab === 'history' && (
                <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
                  <h3 className="text-sm font-semibold text-[#111827]">Versioned Recovery Plan Revisions</h3>
                  <div className="mt-3 space-y-2">
                    {history.map((rev) => (
                      <div key={rev.id} className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[#111827]">
                            Revision {rev.plan_revision} {rev.is_active ? '(Active)' : '(Superseded)'}
                          </span>
                          <StatusBadge label={rev.status.replace(/_/g, ' ')} tone={toneForPlanStatus(rev.status)} />
                        </div>
                        <p className="mt-1 text-[#475569]">{rev.strategy_summary}</p>
                        <div className="mt-1 text-[11px] text-[#64748B]">
                          Hash: {rev.content_hash?.slice(0, 16) ?? '—'} · Created: {new Date(rev.created_at).toLocaleString()}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </PageShell>
  );
}
