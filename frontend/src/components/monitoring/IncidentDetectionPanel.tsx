import { BrainCircuit, GitMerge, Gauge, ShieldAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { listIncidentInvestigations, type InvestigationItem } from '../../services/investigationService';
import {
  fetchIncidentCorrelations,
  fetchIncidentPriorityBreakdown,
  type IncidentCorrelationItem,
  type PriorityBreakdownData,
} from '../../services/monitoringService';
import type { IncidentSummaryItem } from '../../types/system';
import { StatusBadge } from '../ui/StatusBadge';

interface IncidentDetectionPanelProps {
  incident: IncidentSummaryItem;
}

// eslint-disable-next-line react-refresh/only-export-components
export function priorityBadgeLabel(score: number | null | undefined): string {
  if (score === null || score === undefined) return 'Unscored';
  if (score >= 85) return `P0 (${score})`;
  if (score >= 65) return `P1 (${score})`;
  if (score >= 40) return `P2 (${score})`;
  return `P3 (${score})`;
}

export function IncidentDetectionPanel({ incident }: IncidentDetectionPanelProps) {
  const { user } = useAuth();
  const [breakdown, setBreakdown] = useState<PriorityBreakdownData | null>(null);
  const [correlations, setCorrelations] = useState<IncidentCorrelationItem[]>([]);
  const [latestInvestigation, setLatestInvestigation] = useState<InvestigationItem | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    void Promise.all([
      fetchIncidentPriorityBreakdown(incident.id).catch(() => null),
      fetchIncidentCorrelations(incident.id).catch(() => ({ items: [], total: 0 })),
      listIncidentInvestigations(incident.id).catch(() => ({ items: [], total: 0 })),
    ]).then(([prioData, corrData, invData]) => {
      if (!active) return;
      setBreakdown(prioData);
      setCorrelations(corrData.items);
      setLatestInvestigation(invData.items[0] ?? null);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [incident.id]);

  const investigationPath = user?.role === 'PROJECT_ADMIN' ? '/admin/investigation' : '/client/investigation';

  const factors = breakdown?.breakdown?.factors ?? {};

  return (
    <div className="space-y-3">
      {/* Detection Metadata */}
      <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3 text-xs space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-semibold text-[#111827]">
            <ShieldAlert className="h-3.5 w-3.5 text-[#7C3AED]" />
            Detection & Triage
          </span>
          <StatusBadge
            tone={incident.source === 'monitoring' ? 'info' : 'neutral'}
            label={incident.source === 'monitoring' ? 'Auto-Detected' : incident.source}
          />
        </div>
        <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
          <div>
            <span className="text-[#64748B]">Rule: </span>
            <span className="font-medium text-[#111827]">{incident.detection_rule ?? 'manual_report'}</span>
          </div>
          <div>
            <span className="text-[#64748B]">Occurrences: </span>
            <span className="font-medium text-[#111827]">{incident.occurrence_count ?? 1}</span>
          </div>
        </div>
        {incident.severity_explanation ? (
          <p className="pt-1 text-[11px] text-[#475569]">{incident.severity_explanation}</p>
        ) : null}
      </div>

      {/* AI Investigation Summary */}
      <div className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-semibold text-[#111827]">
            <BrainCircuit className="h-3.5 w-3.5 text-[#7C3AED]" />
            AI Investigation
          </span>
          <Link to={investigationPath} className="text-[11px] font-medium text-[#7C3AED] hover:underline">
            View Investigation →
          </Link>
        </div>
        {latestInvestigation ? (
          <div className="mt-1.5 space-y-1 text-[11px]">
            <div className="flex items-center gap-2">
              <StatusBadge
                tone={latestInvestigation.investigation_status === 'completed' ? 'healthy' : 'info'}
                label={latestInvestigation.investigation_status.replace(/_/g, ' ')}
              />
              {latestInvestigation.evidence_support_label ? (
                <span className="text-[#64748B]">
                  {latestInvestigation.evidence_support_label.replace(/_/g, ' ')}
                </span>
              ) : null}
            </div>
            {latestInvestigation.probable_root_cause ? (
              <div className="text-[#111827]">{latestInvestigation.probable_root_cause}</div>
            ) : null}
          </div>
        ) : (
          <div className="mt-1 text-[11px] text-[#64748B]">Not yet investigated.</div>
        )}
      </div>

      {/* Priority Breakdown */}
      <div className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
        <div className="mb-2 flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-semibold text-[#111827]">
            <Gauge className="h-3.5 w-3.5 text-[#7C3AED]" />
            Priority Breakdown
          </span>
          <span className="rounded-full bg-[#F0E9FF] px-2.5 py-0.5 text-[11px] font-semibold text-[#7C3AED]">
            {priorityBadgeLabel(breakdown?.priority_score ?? incident.priority_score)}
          </span>
        </div>
        {loading ? (
          <div className="text-[#64748B]">Loading priority breakdown...</div>
        ) : Object.keys(factors).length === 0 ? (
          <div className="text-[#64748B]">No automated priority breakdown recorded for this incident.</div>
        ) : (
          <div className="space-y-1.5">
            {Object.entries(factors).map(([key, info]) => {
              const score = Number(info.score ?? 0);
              const max = Number(info.max ?? 1);
              const pct = Math.min(100, Math.round((score / Math.max(1, max)) * 100));
              return (
                <div key={key} className="space-y-0.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="capitalize text-[#475569]">{key.replace(/_/g, ' ')}</span>
                    <span className="font-medium text-[#111827]">
                      {score} / {max}
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
                    <div className="h-full rounded-full bg-[#7C3AED]" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Correlated Incidents */}
      <div className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
        <div className="mb-2 flex items-center gap-1.5 font-semibold text-[#111827]">
          <GitMerge className="h-3.5 w-3.5 text-[#7C3AED]" />
          Potentially Related Incidents ({correlations.length})
        </div>
        {correlations.length === 0 ? (
          <div className="text-[#64748B]">No correlated active incidents found in topology window.</div>
        ) : (
          <div className="space-y-1.5">
            {correlations.map((corr) => (
              <div key={corr.id} className="rounded-lg bg-[#F7F7FB] p-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#111827]">
                    {corr.related_incident_number ?? 'Incident'} · {corr.related_incident_title}
                  </span>
                  {corr.related_incident_severity ? (
                    <StatusBadge tone="warning" label={corr.related_incident_severity} />
                  ) : null}
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">{corr.reason}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
