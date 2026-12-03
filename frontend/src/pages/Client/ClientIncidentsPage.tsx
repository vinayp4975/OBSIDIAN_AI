import { AlertTriangle, Plus, Search } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import {
  IncidentDetectionPanel,
  priorityBadgeLabel,
} from '../../components/monitoring/IncidentDetectionPanel';
import { Drawer } from '../../components/ui/Drawer';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { Modal } from '../../components/ui/Modal';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  createIncident,
  createIncidentEvidence,
  listIncidentEvents,
  listIncidentEvidence,
  listIncidents,
  listServices,
} from '../../services/operationsService';
import type { EvidenceItem, IncidentEventItem, ServiceItem } from '../../types/operations';
import type { IncidentSummaryItem } from '../../types/system';

export function ClientIncidentsPage() {
  const { activeOrgId } = useAuth();
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentSummaryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const limit = 10;

  const [search, setSearch] = useState('');
  const [sevFilter, setSevFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<IncidentSummaryItem | null>(null);
  const [events, setEvents] = useState<IncidentEventItem[]>([]);
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);

  const [createOpen, setCreateOpen] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState<'low' | 'medium' | 'high' | 'critical'>('medium');
  const [primaryServiceId, setPrimaryServiceId] = useState('');
  const [observation, setObservation] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [svcRes, incRes] = await Promise.all([
        listServices({ organization_id: activeOrgId ?? undefined, limit: 100 }),
        listIncidents({
          organization_id: activeOrgId ?? undefined,
          severity: sevFilter || undefined,
          status: statusFilter || undefined,
          limit,
          offset: page * limit,
        }),
      ]);
      setServices(svcRes.items);
      setIncidents(incRes.items);
      setTotal(incRes.total);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load incidents');
    } finally {
      setLoading(false);
    }
  }, [activeOrgId, sevFilter, statusFilter, page]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const openIncident = async (inc: IncidentSummaryItem) => {
    setSelected(inc);
    try {
      const [evts, evs] = await Promise.all([listIncidentEvents(inc.id), listIncidentEvidence(inc.id)]);
      setEvents(evts.items);
      setEvidence(evs.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load incident details');
    }
  };

  const handleReportIncident = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const created = await createIncident({
        organization_id: activeOrgId ?? undefined,
        title: title.trim(),
        description: description.trim() || undefined,
        severity,
        primary_service_id: primaryServiceId || undefined,
      });
      if (observation.trim()) {
        await createIncidentEvidence(created.id, {
          service_id: primaryServiceId || undefined,
          evidence_type: 'operator_observation',
          source: 'client-portal',
          content: observation.trim(),
          observed_at: new Date().toISOString(),
        });
      }
      setCreateOpen(false);
      setTitle('');
      setDescription('');
      setObservation('');
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to report incident');
    } finally {
      setSubmitting(false);
    }
  };

  const visibleIncidents = incidents.filter(
    (i) =>
      !search.trim() ||
      i.title.toLowerCase().includes(search.trim().toLowerCase()) ||
      i.incident_number.toLowerCase().includes(search.trim().toLowerCase()),
  );

  return (
    <PageShell
      eyebrow="INCIDENT MANAGEMENT"
      title="Organization Incidents"
      description="Report incidents, inspect supporting evidence, and track resolution progress."
      actions={
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white shadow-xs hover:bg-[#6D28D9]"
        >
          <Plus className="h-4 w-4" />
          Report Incident
        </button>
      }
    >
      {error ? <ErrorState message={error} onRetry={() => void loadData()} /> : null}

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by incident ID or title..."
            className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] py-2 pl-9 pr-3 text-xs outline-none focus:border-[#7C3AED] focus:bg-[#FFFFFF]"
          />
        </div>
        <select
          value={sevFilter}
          onChange={(e) => {
            setPage(0);
            setSevFilter(e.target.value);
          }}
          aria-label="Filter by severity"
          className="rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs"
        >
          <option value="">All severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => {
            setPage(0);
            setStatusFilter(e.target.value);
          }}
          aria-label="Filter by status"
          className="rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs"
        >
          <option value="">All statuses</option>
          <option value="detected">Detected</option>
          <option value="investigating">Investigating</option>
          <option value="escalated">Escalated</option>
          <option value="resolved">Resolved</option>
        </select>
      </div>

      {loading ? (
        <div className="h-48 animate-pulse rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF]" />
      ) : visibleIncidents.length === 0 ? (
        <EmptyState
          icon={AlertTriangle}
          title="No incidents found"
          description="Your organization has no incidents matching the current filters."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F7FB] text-[#64748B]">
                <tr>
                  <th className="px-5 py-3 font-medium">Incident</th>
                  <th className="px-5 py-3 font-medium">Title</th>
                  <th className="px-5 py-3 font-medium">Severity</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Detected</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {visibleIncidents.map((inc) => (
                  <tr
                    key={inc.id}
                    onClick={() => void openIncident(inc)}
                    className="cursor-pointer hover:bg-[#F7F7FB]/70"
                  >
                    <td className="px-5 py-3.5 font-semibold text-[#7C3AED]">{inc.incident_number}</td>
                    <td className="px-5 py-3.5 font-medium text-[#111827]">
                      <div>{inc.title}</div>
                      <div className="mt-0.5 flex items-center gap-2 text-[11px] text-[#64748B]">
                        <span>{inc.source === 'monitoring' ? 'Auto-detected' : inc.source}</span>
                        <span>·</span>
                        <span>{priorityBadgeLabel(inc.priority_score)}</span>
                        {(inc.occurrence_count ?? 1) > 1 ? <span>· {inc.occurrence_count}x</span> : null}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge label={inc.severity} tone="neutral" showDot={false} />
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge label={inc.status.replace(/_/g, ' ')} tone="neutral" />
                    </td>
                    <td className="px-5 py-3.5 text-[#64748B]">
                      {new Date(inc.detected_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {total > limit ? (
            <div className="flex items-center justify-between border-t border-[#E5E7EB] px-5 py-3 text-xs text-[#64748B]">
              <span>Page {page + 1} · {total} total</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded-lg border border-[#E5E7EB] px-2.5 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={(page + 1) * limit >= total}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-lg border border-[#E5E7EB] px-2.5 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          ) : null}
        </div>
      )}

      <Drawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.incident_number} — ${selected.title}` : 'Incident'}
        subtitle={selected ? `Status: ${selected.status}` : undefined}
      >
        {selected ? (
          <div className="space-y-5 text-xs">
            <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
              <div className="text-[#64748B]">Description</div>
              <p className="mt-1 text-[#111827]">{selected.description || 'No description provided.'}</p>
            </div>
            <IncidentDetectionPanel incident={selected} />
            <div className="flex gap-2">
              <Link
                to="/client/investigation"
                className="flex-1 rounded-xl border border-[#E5E7EB] px-3 py-2 text-center font-medium text-[#111827] hover:border-[#7C3AED]/40"
              >
                AI Investigation
              </Link>
              <Link
                to="/client/recovery"
                className="flex-1 rounded-xl border border-[#E5E7EB] px-3 py-2 text-center font-medium text-[#111827] hover:border-[#7C3AED]/40"
              >
                Recovery &amp; Runbooks
              </Link>
            </div>
            <div>
              <h3 className="mb-2 font-semibold text-[#111827]">Evidence ({evidence.length})</h3>
              <div className="space-y-2">
                {evidence.map((ev) => (
                  <div key={ev.id} className="rounded-xl border border-[#E5E7EB] p-3">
                    <div className="font-mono text-[11px] text-[#111827]">{ev.content}</div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h3 className="mb-2 font-semibold text-[#111827]">Lifecycle Events ({events.length})</h3>
              <div className="space-y-2">
                {events.map((ev) => (
                  <div key={ev.id} className="rounded-xl border border-[#E5E7EB] p-3">
                    <div className="font-medium text-[#111827]">{ev.title}</div>
                    <div className="text-[11px] text-[#64748B]">{new Date(ev.created_at).toLocaleString()}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : null}
      </Drawer>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Report Incident">
        <form onSubmit={(e) => void handleReportIncident(e)} className="space-y-3 text-xs">
          <div>
            <label className="block font-medium text-[#111827]">Incident Title</label>
            <input
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Checkout latency spike"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-medium text-[#111827]">Severity</label>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as 'low' | 'medium' | 'high' | 'critical')}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-[#111827]">Affected Service</label>
              <select
                value={primaryServiceId}
                onChange={(e) => setPrimaryServiceId(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              >
                <option value="">Unassigned</option>
                {services.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Description</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Operator Observation (optional)</label>
            <textarea
              rows={2}
              value={observation}
              onChange={(e) => setObservation(e.target.value)}
              placeholder="Initial error logs or symptoms..."
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Submitting...' : 'Submit Incident'}
            </button>
          </div>
        </form>
      </Modal>
    </PageShell>
  );
}
