import { useEffect, useState } from 'react';
import { CheckCircle2, Clock, ShieldAlert, ShieldCheck, X, XCircle } from 'lucide-react';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  ApprovalItem,
  decideApproval,
  getApprovalDetail,
  listApprovals,
  SafetyDecisionItem,
} from '../../services/safetyService';

const TABS = [
  { key: 'pending', label: 'Pending' },
  { key: 'approved', label: 'Approved' },
  { key: 'rejected', label: 'Rejected' },
  { key: 'expired', label: 'Expired' },
  { key: 'superseded', label: 'Superseded' },
  { key: 'all', label: 'History (All)' },
] as const;

function toneForApprovalStatus(status: string): 'healthy' | 'warning' | 'critical' | 'neutral' {
  if (status === 'approved') return 'healthy';
  if (status === 'pending') return 'warning';
  if (status === 'rejected' || status === 'cancelled') return 'critical';
  return 'neutral';
}

export function ClientApprovalsPage() {
  const { activeOrgId } = useAuth();
  const [activeTab, setActiveTab] = useState<string>('pending');
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reviewing, setReviewing] = useState<{
    approval: ApprovalItem;
    safety_decision: SafetyDecisionItem | null;
  } | null>(null);
  const [decisionReason, setDecisionReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const res = await listApprovals(activeOrgId, activeTab);
      setApprovals(res.items);
      setCounts(res.counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load approvals');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeOrgId, activeTab]);

  async function openReview(approvalId: string) {
    setError(null);
    try {
      const detail = await getApprovalDetail(approvalId);
      setReviewing({ approval: detail.approval, safety_decision: detail.safety_decision });
      setDecisionReason('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load approval details');
    }
  }

  async function handleDecide(decision: 'approve' | 'reject') {
    if (!reviewing) return;
    setSubmitting(true);
    setError(null);
    try {
      await decideApproval(reviewing.approval.id, decision, decisionReason.trim() || undefined);
      setReviewing(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${decision} recovery plan`);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <PageShell
      eyebrow="CLIENT GOVERNANCE"
      title="Approvals"
      description="Review and authorize exact recovery plan revisions. Approvals never auto-execute infrastructure mutations."
    >
      {error && (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Status Tabs */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
        {TABS.map((tab) => {
          const isActive = activeTab === tab.key;
          const count = tab.key === 'all' ? approvals.length : (counts[tab.key] ?? 0);
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`rounded-2xl border p-3.5 text-left shadow-xs transition-all ${
                isActive ? 'border-[#7C3AED] bg-[#F5F3FF]/70' : 'border-[#E5E7EB]/80 bg-[#FFFFFF] hover:border-[#CBD5E1]'
              }`}
            >
              <div className="text-[11px] text-[#64748B]">{tab.label}</div>
              <div className="mt-0.5 text-lg font-bold text-[#111827]">{count}</div>
            </button>
          );
        })}
      </div>

      {/* Approval List */}
      <div className="space-y-3">
        {loading ? (
          <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-8 text-center text-xs text-[#64748B]">
            Loading approval requests...
          </div>
        ) : approvals.length === 0 ? (
          <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-8 text-center text-xs text-[#64748B]">
            No approval requests in "{activeTab}".
          </div>
        ) : (
          approvals.map((app) => (
            <div
              key={app.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold text-[#111827]">
                    {app.approval_snapshot?.incident_number ?? 'Incident'} · {app.requested_action ?? 'Recovery Plan'}
                  </span>
                  <StatusBadge label={app.status} tone={toneForApprovalStatus(app.status)} />
                  <span className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-[11px] text-[#475569]">
                    Rev {app.plan_revision}
                  </span>
                </div>
                <div className="text-xs text-[#64748B]">
                  Service: {app.approval_snapshot?.service_name ?? '—'} · Risk:{' '}
                  <span className="capitalize">{app.risk_level ?? 'unknown'}</span> · Readiness:{' '}
                  {app.readiness_score ?? 0}/100
                  {app.expires_at ? ` · Expires: ${new Date(app.expires_at).toLocaleTimeString()}` : ''}
                </div>
                {app.status === 'approved' && (
                  <div className="text-[11px] font-medium text-[#065F46]">
                    Approved — execution not started (awaiting Stage 7 executor)
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => void openReview(app.id)}
                className="rounded-xl border border-[#7C3AED]/30 bg-[#F5F3FF] px-3.5 py-2 text-xs font-medium text-[#6D28D9] hover:bg-[#EDE9FE]"
              >
                Review
              </button>
            </div>
          ))
        )}
      </div>

      {/* Approval Review Dialog */}
      {reviewing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-6 shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-3 border-b border-[#E5E7EB] pb-3">
              <div>
                <div className="text-[11px] font-medium uppercase tracking-wider text-[#7C3AED]">
                  Immutable Approval Review · Plan Rev {reviewing.approval.plan_revision}
                </div>
                <h2 className="mt-1 text-base font-semibold text-[#111827]">
                  {reviewing.approval.approval_snapshot?.incident_number} — {reviewing.approval.requested_action}
                </h2>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Hash: {reviewing.approval.plan_content_hash?.slice(0, 16) ?? '—'} · Policy Rev{' '}
                  {reviewing.approval.policy_revision ?? 1}
                </p>
              </div>
              <button
                type="button"
                aria-label="Cancel review"
                onClick={() => setReviewing(null)}
                className="rounded-lg p-1 text-[#64748B] hover:bg-[#F1F5F9]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
              <div className="rounded-xl bg-[#F8FAFC] p-3">
                <div className="text-[11px] text-[#64748B]">Risk</div>
                <div className="mt-0.5 font-semibold capitalize text-[#111827]">{reviewing.approval.risk_level}</div>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3">
                <div className="text-[11px] text-[#64748B]">Readiness</div>
                <div className="mt-0.5 font-semibold text-[#111827]">{reviewing.approval.readiness_score ?? 0}/100</div>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3">
                <div className="text-[11px] text-[#64748B]">Rollback</div>
                <div className="mt-0.5 font-semibold capitalize text-[#111827]">
                  {(reviewing.approval.approval_snapshot?.rollback_status ?? 'unknown').replace(/_/g, ' ')}
                </div>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3">
                <div className="text-[11px] text-[#64748B]">Expires</div>
                <div className="mt-0.5 font-semibold text-[#111827]">
                  {reviewing.approval.expires_at ? new Date(reviewing.approval.expires_at).toLocaleTimeString() : '—'}
                </div>
              </div>
            </div>

            {reviewing.approval.approval_snapshot?.what_if_disruption && (
              <div className="rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] p-3 text-xs">
                <div className="font-semibold text-[#111827]">What-If Impact Summary</div>
                <p className="mt-1 text-[#475569]">{reviewing.approval.approval_snapshot.what_if_disruption}</p>
              </div>
            )}

            {reviewing.safety_decision?.decision_data?.mandatory_checks && (
              <div>
                <div className="text-xs font-semibold text-[#111827]">Mandatory Safety Checks</div>
                <div className="mt-2 space-y-1.5">
                  {reviewing.safety_decision.decision_data.mandatory_checks.slice(0, 6).map((chk) => (
                    <div key={chk.code} className="flex items-center gap-2 text-xs text-[#334155]">
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#10B981]" />
                      <span>{chk.message}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {reviewing.approval.status === 'pending' ? (
              <div className="space-y-3 border-t border-[#E5E7EB] pt-3">
                <textarea
                  value={decisionReason}
                  onChange={(e) => setDecisionReason(e.target.value)}
                  placeholder="Optional decision reason for audit log..."
                  rows={2}
                  className="w-full rounded-xl border border-[#E5E7EB] p-2.5 text-xs text-[#111827] outline-none focus:border-[#7C3AED]"
                />
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => setReviewing(null)}
                    className="rounded-xl border border-[#E5E7EB] px-3.5 py-2 text-xs font-medium text-[#475569] hover:bg-[#F8FAFC]"
                  >
                    Cancel Review
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleDecide('reject')}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2 text-xs font-medium text-[#991B1B] hover:bg-[#FEE2E2] disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject Recovery Plan
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleDecide('approve')}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#6D28D9] disabled:opacity-50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" /> Approve Recovery Plan
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between border-t border-[#E5E7EB] pt-3 text-xs text-[#64748B]">
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5" /> Status: {reviewing.approval.status}
                  {reviewing.approval.decision_reason ? ` — ${reviewing.approval.decision_reason}` : ''}
                </span>
                {reviewing.approval.status === 'approved' && (
                  <span className="inline-flex items-center gap-1 font-medium text-[#065F46]">
                    <ShieldAlert className="h-3.5 w-3.5" /> Execution not started (Stage 7)
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </PageShell>
  );
}
