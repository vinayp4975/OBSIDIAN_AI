import {
  AlertCircle,
  BrainCircuit,
  ChevronDown,
  ChevronRight,
  Clock,
  GitBranch,
  History,
  Play,
  RefreshCw,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { usePolling } from '../../hooks/usePolling';
import {
  fetchIncidentBlastRadius,
  fetchSimilarIncidents,
  listIncidentInvestigations,
  triggerInvestigation,
  type BlastRadiusData,
  type InvestigationItem,
  type SimilarIncidentItem,
} from '../../services/investigationService';
import { listIncidentEvidence, listIncidents } from '../../services/operationsService';
import type { EvidenceItem } from '../../types/operations';
import type { IncidentSummaryItem } from '../../types/system';
import { PageShell } from '../common/PageShell';
import { StatusBadge, type BadgeTone } from '../ui/StatusBadge';
import { BlastRadiusGraph } from './BlastRadiusGraph';

interface InvestigationWorkspaceSharedProps {
  isAdmin: boolean;
  organizationId?: string | null;
}

type TabKey = 'summary' | 'blast' | 'evidence' | 'recommendations';

function supportTone(label: string | null | undefined): BadgeTone {
  switch (label) {
    case 'strong_evidence':
      return 'healthy';
    case 'moderate_evidence':
      return 'info';
    case 'limited_evidence':
      return 'warning';
    default:
      return 'neutral';
  }
}

function statusTone(status: string | undefined): BadgeTone {
  switch (status) {
    case 'completed':
      return 'healthy';
    case 'failed':
      return 'critical';
    case 'insufficient_evidence':
      return 'warning';
    case 'pending':
    case 'collecting_evidence':
    case 'analyzing':
    case 'validating':
      return 'info';
    default:
      return 'neutral';
  }
}

export function InvestigationWorkspaceShared({
  isAdmin,
  organizationId,
}: InvestigationWorkspaceSharedProps) {
  const [incidents, setIncidents] = useState<IncidentSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [investigations, setInvestigations] = useState<InvestigationItem[]>([]);
  const [blastRadius, setBlastRadius] = useState<BlastRadiusData | null>(null);
  const [similarIncidents, setSimilarIncidents] = useState<SimilarIncidentItem[]>([]);
  const [rawEvidence, setRawEvidence] = useState<EvidenceItem[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>('summary');
  const [highlightedEvidenceId, setHighlightedEvidenceId] = useState<string | null>(null);
  const [expandedAltIdx, setExpandedAltIdx] = useState<number | null>(0);
  const [running, setRunning] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    try {
      const res = await listIncidents({
        organization_id: isAdmin ? undefined : organizationId ?? undefined,
        limit: 25,
      });
      setIncidents(res.items);
      if (res.items.length > 0 && !res.items.some((i) => i.id === selectedId)) {
        setSelectedId(res.items[0].id);
      }
    } catch {
      setIncidents([]);
    }
  }, [isAdmin, organizationId, selectedId]);

  const loadSelectedDetails = useCallback(async () => {
    if (!selectedId) {
      setInvestigations([]);
      setBlastRadius(null);
      setSimilarIncidents([]);
      setRawEvidence([]);
      return;
    }
    try {
      const [invRes, brRes, simRes, evRes] = await Promise.all([
        listIncidentInvestigations(selectedId).catch(() => ({ items: [], total: 0 })),
        fetchIncidentBlastRadius(selectedId).catch(() => null),
        fetchSimilarIncidents(selectedId).catch(() => ({ items: [], total: 0 })),
        listIncidentEvidence(selectedId).catch(() => ({ items: [], total: 0, limit: 20, offset: 0 })),
      ]);
      setInvestigations(invRes.items);
      setBlastRadius(brRes);
      setSimilarIncidents(simRes.items);
      setRawEvidence(evRes.items);
    } catch {
      // handled per call
    }
  }, [selectedId]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    void loadSelectedDetails();
  }, [loadSelectedDetails]);

  const latest = investigations[0] ?? null;
  const isInFlight = Boolean(
    latest &&
      ['pending', 'collecting_evidence', 'analyzing', 'validating', 'in_progress'].includes(
        latest.investigation_status,
      ),
  );

  usePolling(() => loadSelectedDetails(), 3000, isInFlight);

  const handleRunInvestigation = async (force = false) => {
    if (!selectedId) return;
    setActionError(null);
    setRunning(true);
    try {
      await triggerInvestigation(selectedId, force);
      await loadSelectedDetails();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to queue investigation');
    } finally {
      setRunning(false);
    }
  };

  const handleEvidenceClick = (evId: string) => {
    setHighlightedEvidenceId(evId);
    setActiveTab('evidence');
  };

  const selectedIncident = incidents.find((i) => i.id === selectedId) ?? null;
  const runbooksPath = isAdmin ? '/admin/runbooks' : '/client/recovery';

  return (
    <PageShell
      eyebrow="AI INVESTIGATION"
      title="AI Investigation"
      description={
        isAdmin
          ? 'Evidence-backed probable root cause analysis, historical incident memory, and blast radius intelligence.'
          : 'Review authorized root cause findings, supporting evidence, and affected service dependencies.'
      }
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Investigation Queue */}
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs lg:col-span-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#111827]">Investigation Queue</h2>
            <button
              type="button"
              onClick={() => void loadQueue()}
              className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F7F7FB] hover:text-[#111827]"
              title="Refresh queue"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="mt-3 space-y-2 max-h-[560px] overflow-y-auto">
            {incidents.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#E5E7EB] p-6 text-center text-xs text-[#64748B]">
                No incidents available for investigation.
              </div>
            ) : (
              incidents.map((inc) => {
                const active = inc.id === selectedId;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => setSelectedId(inc.id)}
                    className={`w-full rounded-xl border p-3 text-left transition ${
                      active
                        ? 'border-[#7C3AED] bg-[#F0E9FF]/50'
                        : 'border-[#E5E7EB] bg-[#FFFFFF] hover:bg-[#F7F7FB]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-[#7C3AED]">{inc.incident_number}</span>
                      <StatusBadge
                        tone={
                          inc.severity === 'critical'
                            ? 'critical'
                            : inc.severity === 'high'
                              ? 'warning'
                              : 'info'
                        }
                        label={inc.severity}
                        showDot={false}
                      />
                    </div>
                    <div className="mt-1 line-clamp-1 text-xs font-medium text-[#111827]">{inc.title}</div>
                    <div className="mt-1 flex items-center justify-between text-[11px] text-[#64748B]">
                      <span>{inc.status.replace(/_/g, ' ')}</span>
                      <span>{new Date(inc.detected_at).toLocaleTimeString()}</span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* Right: Active Investigation Details */}
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs lg:col-span-8">
          {!selectedIncident ? (
            <div className="py-12 text-center text-xs text-[#64748B]">
              Select an incident from the queue to inspect AI investigation findings and blast radius.
            </div>
          ) : (
            <div className="space-y-4">
              {/* Top Action Header */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E5E7EB] pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-[#7C3AED]">
                      {selectedIncident.incident_number}
                    </span>
                    <StatusBadge
                      tone={statusTone(latest?.investigation_status)}
                      label={
                        latest
                          ? latest.investigation_status.replace(/_/g, ' ')
                          : 'not investigated'
                      }
                    />
                    {latest ? (
                      <span className="text-[11px] text-[#64748B]">Rev {latest.revision}</span>
                    ) : null}
                  </div>
                  <h2 className="mt-1 text-base font-semibold text-[#111827]">
                    {selectedIncident.title}
                  </h2>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={running || isInFlight}
                    onClick={() => void handleRunInvestigation(Boolean(latest))}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-[#6D28D9] disabled:opacity-60"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {running || isInFlight
                      ? 'Investigating...'
                      : latest
                        ? 'Re-run Investigation'
                        : 'Run Investigation'}
                  </button>
                </div>
              </div>

              {actionError ? (
                <div className="rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/5 px-3.5 py-2.5 text-xs text-[#DC2626]">
                  {actionError}
                </div>
              ) : null}

              {latest?.investigation_status === 'failed' ? (
                <div className="flex items-start gap-2.5 rounded-xl border border-[#F59E0B]/40 bg-[#FFFBEB] p-3.5 text-xs text-[#92400E]">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
                  <div>
                    <div className="font-semibold">
                      External LLM analysis unavailable ({latest.error_category ?? 'provider_error'})
                    </div>
                    <p className="mt-0.5">
                      {latest.error_message ||
                        'Configure LLM_ENABLED=true and a valid provider API key in backend/.env to generate AI root cause analysis.'}{' '}
                      Deterministic blast radius, evidence explorer, and historical incident matching remain active below.
                    </p>
                  </div>
                </div>
              ) : null}

              {/* Navigation Tabs */}
              <div className="flex flex-wrap gap-1.5 border-b border-[#E5E7EB] pb-2 text-xs">
                {(
                  [
                    ['summary', 'Summary & Root Cause', BrainCircuit],
                    ['blast', 'Blast Radius', GitBranch],
                    ['evidence', `Evidence & History (${latest?.evidence_references.length ?? rawEvidence.length})`, History],
                    ['recommendations', 'Recommendations & Timeline', Wrench],
                  ] as const
                ).map(([key, label, Icon]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setActiveTab(key)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-medium transition ${
                      activeTab === key
                        ? 'bg-[#F0E9FF] text-[#7C3AED]'
                        : 'text-[#64748B] hover:bg-[#F7F7FB] hover:text-[#111827]'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {label}
                  </button>
                ))}
              </div>

              {/* Tab 1: Summary & Root Cause */}
              {activeTab === 'summary' ? (
                <div className="space-y-4 text-xs">
                  {!latest || latest.investigation_status === 'pending' ? (
                    <div className="rounded-xl border border-dashed border-[#E5E7EB] p-6 text-center text-[#64748B]">
                      Click <strong>Run Investigation</strong> to analyze collected evidence, historical matches, and dependency impact.
                    </div>
                  ) : ['collecting_evidence', 'analyzing', 'validating', 'in_progress'].includes(latest.investigation_status) ? (
                    <div className="rounded-xl border border-[#7C3AED]/20 bg-[#F0E9FF]/25 p-6 text-center text-[#5B21B6]">
                      Investigation in progress ({latest.investigation_status.replace(/_/g, ' ')})...
                    </div>
                  ) : latest.investigation_status === 'insufficient_evidence' ? (
                    <div className="rounded-xl border border-[#F59E0B]/30 bg-[#FFFBEB] p-4 text-[#92400E]">
                      <div className="font-semibold">Insufficient Diagnostic Evidence</div>
                      <p className="mt-1">{latest.summary}</p>
                    </div>
                  ) : latest.investigation_status === 'completed' ? (
                    <>
                      <div className="rounded-2xl border border-[#7C3AED]/20 bg-[#F0E9FF]/35 p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#7C3AED]">
                            Probable Root Cause ({latest.primary_hypothesis.cause_type?.replace(/_/g, ' ') ?? 'hypothesis'})
                          </span>
                          <StatusBadge
                            tone={supportTone(latest.evidence_support_label)}
                            label={`${(latest.evidence_support_label ?? 'limited_evidence').replace(/_/g, ' ')} (${latest.evidence_support_score ?? 0}/100)`}
                          />
                        </div>
                        <h3 className="mt-1.5 text-sm font-semibold text-[#111827]">
                          {latest.probable_root_cause}
                        </h3>
                        <p className="mt-1.5 text-[#334155] leading-relaxed">
                          {latest.primary_hypothesis.explanation ?? latest.summary}
                        </p>
                        {(latest.supporting_evidence?.length ?? 0) > 0 ? (
                          <div className="mt-3 flex flex-wrap items-center gap-1.5">
                            <span className="text-[11px] text-[#64748B]">Citations:</span>
                            {latest.supporting_evidence.map((eid) => (
                              <button
                                key={eid}
                                type="button"
                                onClick={() => handleEvidenceClick(eid)}
                                className="rounded-md bg-[#FFFFFF] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#7C3AED] border border-[#7C3AED]/30 hover:bg-[#F0E9FF]"
                              >
                                {eid}
                              </button>
                            ))}
                          </div>
                        ) : null}
                      </div>

                      {latest.observed_symptoms.length > 0 ? (
                        <div className="rounded-xl border border-[#E5E7EB] p-3.5">
                          <div className="font-semibold text-[#111827]">Observed Symptoms</div>
                          <ul className="mt-2 list-disc space-y-1 pl-4 text-[#475569]">
                            {latest.observed_symptoms.map((sym, idx) => (
                              <li key={idx}>{sym}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      {(latest.missing_evidence.length > 0 || latest.uncertainties.length > 0) ? (
                        <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3.5">
                          <div className="font-semibold text-[#111827]">Missing Evidence &amp; Uncertainties</div>
                          <ul className="mt-2 list-disc space-y-1 pl-4 text-[#64748B]">
                            {latest.missing_evidence.map((m, i) => (
                              <li key={`m-${i}`}>{m}</li>
                            ))}
                            {latest.uncertainties.map((u, i) => (
                              <li key={`u-${i}`}>{u}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      {latest.alternative_hypotheses.length > 0 ? (
                        <div className="space-y-2">
                          <div className="font-semibold text-[#111827]">Alternative Hypotheses</div>
                          {latest.alternative_hypotheses.map((alt, idx) => {
                            const open = expandedAltIdx === idx;
                            return (
                              <div key={idx} className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF]">
                                <button
                                  type="button"
                                  onClick={() => setExpandedAltIdx(open ? null : idx)}
                                  className="flex w-full items-center justify-between px-3.5 py-2.5 text-left font-medium text-[#111827]"
                                >
                                  <span>{alt.title}</span>
                                  {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                                </button>
                                {open ? (
                                  <div className="border-t border-[#E5E7EB] px-3.5 py-2.5 text-[#475569] space-y-1.5">
                                    <p>{alt.explanation}</p>
                                    {alt.diagnostic_checks.length > 0 ? (
                                      <div className="text-[11px] text-[#64748B]">
                                        Checks: {alt.diagnostic_checks.join('; ')}
                                      </div>
                                    ) : null}
                                  </div>
                                ) : null}
                              </div>
                            );
                          })}
                        </div>
                      ) : null}

                      {isAdmin && latest.ai_provider ? (
                        <div className="text-[11px] text-[#64748B]">
                          Provider: {latest.ai_provider} / {latest.ai_model} · Prompt: {latest.prompt_version} · Latency:{' '}
                          {String(latest.usage_metadata?.latency_ms ?? '—')}ms
                        </div>
                      ) : null}
                    </>
                  ) : null}
                </div>
              ) : null}

              {/* Tab 2: Blast Radius */}
              {activeTab === 'blast' ? <BlastRadiusGraph data={blastRadius} /> : null}

              {/* Tab 3: Evidence & History */}
              {activeTab === 'evidence' ? (
                <div className="space-y-4 text-xs">
                  <div>
                    <h3 className="mb-2 font-semibold text-[#111827]">
                      Evidence Catalog ({latest?.evidence_references.length || rawEvidence.length})
                    </h3>
                    {latest && latest.evidence_references.length > 0 ? (
                      <div className="space-y-2 max-h-64 overflow-y-auto">
                        {latest.evidence_references.map((ev) => (
                          <div
                            key={ev.evidence_id}
                            className={`rounded-xl border p-3 transition ${
                              highlightedEvidenceId === ev.evidence_id
                                ? 'border-[#7C3AED] bg-[#F0E9FF]/40'
                                : 'border-[#E5E7EB] bg-[#FFFFFF]'
                            }`}
                          >
                            <div className="flex items-center justify-between text-[11px] text-[#64748B]">
                              <span>
                                <strong className="font-mono text-[#7C3AED]">{ev.evidence_id}</strong> · {ev.source}
                              </span>
                              <span>{new Date(ev.timestamp).toLocaleString()}</span>
                            </div>
                            <p className="mt-1 font-mono text-[11px] text-[#111827]">{ev.summary}</p>
                          </div>
                        ))}
                      </div>
                    ) : rawEvidence.length > 0 ? (
                      <div className="space-y-2 max-h-64 overflow-y-auto">
                        {rawEvidence.map((ev) => (
                          <div key={ev.id} className="rounded-xl border border-[#E5E7EB] p-3">
                            <div className="flex justify-between text-[11px] text-[#64748B]">
                              <span>{ev.source}</span>
                              <span>{new Date(ev.observed_at).toLocaleString()}</span>
                            </div>
                            <p className="mt-1 font-mono text-[11px] text-[#111827]">{ev.content}</p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                        No evidence attached to this incident yet.
                      </div>
                    )}
                  </div>

                  <div>
                    <h3 className="mb-2 font-semibold text-[#111827]">
                      Similar Historical Incidents ({similarIncidents.length})
                    </h3>
                    {similarIncidents.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                        No similar historical incidents found in this organization.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {similarIncidents.map((sim) => (
                          <div key={sim.incident_id} className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-[#111827]">
                                {sim.incident_number} · {sim.title}
                              </span>
                              <StatusBadge
                                tone={sim.verified_recovery ? 'healthy' : 'neutral'}
                                label={sim.outcome}
                              />
                            </div>
                            <div className="mt-1 text-[11px] text-[#64748B]">
                              Score: {sim.similarity_score}/100 · {sim.similarity_reasons.join('; ')}
                            </div>
                            {sim.previous_hypothesis ? (
                              <div className="mt-1 text-[11px] text-[#334155]">
                                Prior finding: {sim.previous_hypothesis}
                              </div>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : null}

              {/* Tab 4: Recommendations & Timeline */}
              {activeTab === 'recommendations' ? (
                <div className="space-y-4 text-xs">
                  <div>
                    <div className="mb-2 flex items-center justify-between">
                      <h3 className="font-semibold text-[#111827]">
                        Advisory Recovery Recommendations (Human Review Required)
                      </h3>
                      <Link
                        to={runbooksPath}
                        className="text-xs font-medium text-[#7C3AED] hover:underline"
                      >
                        Open Runbooks →
                      </Link>
                    </div>
                    {!latest || latest.recovery_recommendations.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                        No advisory recovery recommendations generated yet.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {latest.recovery_recommendations.map((rec, idx) => (
                          <div key={idx} className="rounded-xl border border-[#E5E7EB] p-3.5 space-y-1.5">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-[#111827]">{rec.objective}</span>
                              <StatusBadge
                                tone={rec.operational_risk === 'high' || rec.operational_risk === 'critical' ? 'warning' : 'info'}
                                label={`Risk: ${rec.operational_risk}`}
                              />
                            </div>
                            <div className="text-[11px] text-[#64748B]">
                              Service: {rec.affected_service} · Advisory Only (Stage 5–7 execution deferred)
                            </div>
                            <p className="text-[#334155]">{rec.justification}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h3 className="mb-2 flex items-center gap-1.5 font-semibold text-[#111827]">
                      <Clock className="h-3.5 w-3.5 text-[#7C3AED]" />
                      Investigation Timeline
                    </h3>
                    {!latest || latest.timeline_events.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                        No investigation timeline events recorded yet.
                      </div>
                    ) : (
                      <div className="space-y-1.5">
                        {latest.timeline_events.map((ev, idx) => (
                          <div
                            key={idx}
                            className="flex items-center justify-between rounded-lg bg-[#F7F7FB] px-3 py-2"
                          >
                            <div>
                              <div className="font-medium text-[#111827]">{ev.title}</div>
                              {ev.details ? <div className="text-[11px] text-[#64748B]">{ev.details}</div> : null}
                            </div>
                            <span className="text-[11px] text-[#64748B]">
                              {new Date(ev.timestamp).toLocaleTimeString()}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </section>
      </div>
    </PageShell>
  );
}

export { ShieldAlert };
