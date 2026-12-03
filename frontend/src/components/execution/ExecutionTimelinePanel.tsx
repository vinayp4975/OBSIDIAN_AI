import { AlertTriangle, CheckCircle2, Clock, RotateCcw, ShieldAlert, XCircle } from 'lucide-react';
import { StatusBadge } from '../ui/StatusBadge';
import type { ExecutionItem } from '../../services/executionService';

function toneForExecStatus(status: string): 'healthy' | 'warning' | 'critical' | 'info' | 'neutral' {
  if (status === 'awaiting_verification' || status === 'action_completed' || status === 'rolled_back') return 'healthy';
  if (status === 'running' || status === 'queued' || status === 'rollback_running') return 'info';
  if (status === 'paused' || status === 'outcome_uncertain') return 'warning';
  if (status === 'failed' || status === 'blocked' || status === 'rollback_failed') return 'critical';
  return 'neutral';
}

function stepDotClass(status: string): string {
  if (status === 'succeeded') return 'bg-[#10B981]';
  if (status === 'running') return 'bg-[#7C3AED]';
  if (status === 'outcome_uncertain') return 'bg-[#F59E0B]';
  if (status === 'failed' || status === 'blocked') return 'bg-[#EF4444]';
  return 'bg-[#94A3B8]';
}

export function ExecutionTimelinePanel({
  executions,
  onRollback,
  busy,
}: {
  executions: ExecutionItem[];
  onRollback: (executionId: string) => void;
  busy: boolean;
}) {
  if (executions.length === 0) {
    return (
      <div className="py-8 text-center text-xs text-[#64748B]">
        No controlled recovery executions recorded for this incident yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {executions.map((exe) => {
        const canRollback =
          exe.rollback_eligible &&
          !exe.is_rollback &&
          exe.status !== 'outcome_uncertain' &&
          !executions.some((other) => other.parent_execution_id === exe.id);

        return (
          <div key={exe.id} className="rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F5F9] pb-3">
              <div>
                <div className="flex items-center gap-2 text-xs font-semibold text-[#111827]">
                  <span>
                    {exe.is_rollback ? 'Controlled Rollback' : `Execution ${exe.id.slice(0, 8)}`} · Plan Rev{' '}
                    {exe.plan_revision ?? '—'}
                  </span>
                  <StatusBadge label={exe.status.replace(/_/g, ' ')} tone={toneForExecStatus(exe.status)} />
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  Trigger: {exe.trigger_source} · Mode: {exe.agent_mode ?? '—'} ·{' '}
                  {exe.started_at ? `Started ${new Date(exe.started_at).toLocaleTimeString()}` : 'Queued'}
                </div>
              </div>

              {canRollback && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onRollback(exe.id)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#F59E0B] bg-[#FFFBEB] px-3 py-1.5 text-xs font-medium text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Execute Rollback
                </button>
              )}
            </div>

            {exe.status === 'awaiting_verification' && (
              <div className="flex items-center gap-2 rounded-xl border border-[#A7F3D0] bg-[#ECFDF5] px-3 py-2 text-xs text-[#065F46]">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>
                  <strong>Action completed — awaiting independent verification.</strong> Incident remains open until Stage 8 confirms service health.
                </span>
              </div>
            )}

            {exe.status === 'outcome_uncertain' && (
              <div className="flex items-center gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E]">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>Outcome uncertain: {exe.error_summary}</span>
              </div>
            )}

            {(exe.status === 'failed' || exe.status === 'blocked') && exe.error_summary && (
              <div className="flex items-center gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]">
                {exe.status === 'blocked' ? (
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                ) : (
                  <XCircle className="h-4 w-4 shrink-0" />
                )}
                <span>{exe.error_summary}</span>
              </div>
            )}

            {exe.steps.length > 0 && (
              <div className="space-y-2 pl-2">
                {exe.steps.map((step) => (
                  <div key={step.id} className="flex items-start gap-3 text-xs">
                    <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${stepDotClass(step.status)}`} />
                    <div className="min-w-0 flex-1 rounded-xl border border-[#F1F5F9] bg-[#F8FAFC] px-3 py-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[#111827]">
                          {step.step_order}. {step.title ?? step.action_key}
                        </span>
                        <span className="inline-flex items-center gap-1 text-[11px] capitalize text-[#64748B]">
                          <Clock className="h-3 w-3" /> {step.status.replace(/_/g, ' ')}
                          {step.duration_ms !== null ? ` (${step.duration_ms}ms)` : ''}
                        </span>
                      </div>
                      {step.error_message && <p className="mt-1 text-[11px] text-[#991B1B]">{step.error_message}</p>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
