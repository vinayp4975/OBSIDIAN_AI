import { CheckCircle2, Clock, RefreshCw, ShieldAlert, XCircle } from 'lucide-react';
import { StatusBadge } from '../ui/StatusBadge';
import type { VerificationResultItem } from '../../services/verificationService';

function toneForVerification(status: string): 'healthy' | 'warning' | 'critical' | 'info' | 'neutral' {
  if (status === 'verified') return 'healthy';
  if (status === 'pending') return 'info';
  if (status === 'partially_recovered' || status === 'unstable' || status === 'inconclusive') return 'warning';
  if (status === 'failed' || status === 'escalated') return 'critical';
  return 'neutral';
}

export function VerificationPanel({
  verifications,
  onStartVerification,
  onReassess,
  busy,
}: {
  verifications: VerificationResultItem[];
  onStartVerification: () => void;
  onReassess: (verificationId: string) => void;
  busy: boolean;
}) {
  const latest = verifications[0] ?? null;

  if (!latest) {
    return (
      <div className="py-8 text-center space-y-3">
        <p className="text-xs text-[#64748B]">
          No independent recovery verification has started for this incident yet.
        </p>
        <button
          type="button"
          disabled={busy}
          onClick={onStartVerification}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#7C3AED] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#6D28D9] disabled:opacity-50"
        >
          <CheckCircle2 className="h-3.5 w-3.5" /> Start Independent Verification
        </button>
      </div>
    );
  }

  const checks = latest.result_data?.checks ?? [];
  const before = latest.result_data?.before_after?.before;
  const after = latest.result_data?.before_after?.after;
  const timeline = latest.result_data?.timeline ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-[#E5E7EB] bg-[#F8FAFC] p-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[#111827]">Independent Verification</span>
            <StatusBadge
              label={latest.verification_status.replace(/_/g, ' ')}
              tone={toneForVerification(latest.verification_status)}
            />
            <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-medium text-[#334155]">
              Coverage: {latest.verification_score}/100
            </span>
          </div>
          <p className="text-xs text-[#475569]">{latest.summary}</p>
          <div className="text-[11px] text-[#64748B]">
            Stabilization: {latest.stabilization_observed_count}/{latest.stabilization_required_count} distinct healthy
            observations · Attribution: {latest.recovery_attribution.replace(/_/g, ' ')}
          </div>
          {latest.result_data?.quick_connect_scope_note && (
            <div className="text-[11px] text-[#6D28D9]">{latest.result_data.quick_connect_scope_note}</div>
          )}
        </div>

        {latest.is_active && (
          <button
            type="button"
            disabled={busy}
            onClick={() => onReassess(latest.id)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F1F5F9] disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Reassess Verification
          </button>
        )}
      </div>

      {/* Before & After Comparison */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
          <div className="font-semibold text-[#111827]">Before Recovery</div>
          <div className="mt-1 text-[#475569]">
            Health: <span className="capitalize font-medium">{before?.health_status ?? 'unknown'}</span> · Latency:{' '}
            {before?.response_time_ms !== null && before?.response_time_ms !== undefined
              ? `${before.response_time_ms}ms`
              : 'Unavailable'}
          </div>
          {before?.timestamp && (
            <div className="mt-0.5 text-[11px] text-[#64748B]">{new Date(before.timestamp).toLocaleString()}</div>
          )}
        </div>
        <div className="rounded-xl border border-[#E5E7EB] p-3 text-xs">
          <div className="font-semibold text-[#111827]">After Recovery (Fresh Observations)</div>
          <div className="mt-1 text-[#475569]">
            Health: <span className="capitalize font-medium">{after?.health_status ?? 'unavailable'}</span> · Latency:{' '}
            {after?.response_time_ms !== null && after?.response_time_ms !== undefined
              ? `${after.response_time_ms}ms`
              : 'Unavailable'}
          </div>
          {after?.timestamp && (
            <div className="mt-0.5 text-[11px] text-[#64748B]">{new Date(after.timestamp).toLocaleString()}</div>
          )}
        </div>
      </div>

      {/* Verification Checks */}
      {checks.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] text-[11px] text-[#64748B]">
                <th className="py-2 pr-3">Check</th>
                <th className="py-2 pr-3">Actual Observation</th>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {checks.map((chk) => (
                <tr key={chk.check_id}>
                  <td className="py-2 pr-3 font-medium text-[#111827]">
                    {chk.name} {chk.mandatory ? '' : '(Optional)'}
                  </td>
                  <td className="py-2 pr-3 text-[#475569]">{chk.actual_observation}</td>
                  <td className="py-2 pr-3 text-[#64748B]">{chk.evidence_source}</td>
                  <td className="py-2">
                    <span className="inline-flex items-center gap-1 capitalize font-medium">
                      {chk.result === 'pass' ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                      ) : chk.result === 'fail' ? (
                        <XCircle className="h-3.5 w-3.5 text-[#EF4444]" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B]" />
                      )}
                      {chk.result.replace(/_/g, ' ')}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Timeline */}
      {timeline.length > 0 && (
        <div className="space-y-1.5 border-t border-[#E5E7EB] pt-3">
          <div className="text-xs font-semibold text-[#111827]">Verification Timeline</div>
          {timeline.map((ev, idx) => (
            <div key={idx} className="flex items-center justify-between gap-2 text-[11px] text-[#475569]">
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3 w-3 text-[#64748B]" /> {ev.detail}
              </span>
              <span className="text-[#64748B]">{new Date(ev.timestamp).toLocaleTimeString()}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
