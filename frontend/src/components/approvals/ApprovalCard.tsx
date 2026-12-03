import { ShieldAlert } from 'lucide-react';
import { Modal } from '../ui/Modal';
import { StatusBadge } from '../ui/StatusBadge';

export interface PendingApprovalPreview {
  id: string;
  incidentNumber: string;
  actionTitle: string;
  riskLevel: string;
  estimatedDuration: string;
  planRevision: number;
  rollbackAvailable: boolean;
  affectedServices: string[];
  expiresAt?: string;
}

export function ApprovalCard({
  item,
  onReview,
  disabled = true,
}: {
  item: PendingApprovalPreview;
  onReview: (item: PendingApprovalPreview) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-[#F59E0B]/25 bg-[#FFFBEB]/70 p-3.5">
      <div className="min-w-0">
        <div className="truncate text-xs font-semibold text-[#111827]">{item.actionTitle}</div>
        <div className="mt-0.5 truncate text-[11px] text-[#64748B]">
          {item.incidentNumber} · {item.riskLevel} risk · Est. {item.estimatedDuration}
        </div>
      </div>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onReview(item)}
        className="shrink-0 rounded-full bg-[#7C3AED] px-3.5 py-1.5 text-xs font-medium text-white shadow-xs transition hover:bg-[#6D28D9] disabled:opacity-50"
      >
        Review →
      </button>
    </div>
  );
}

export function ApprovalReviewDialog({
  item,
  onClose,
}: {
  item: PendingApprovalPreview | null;
  onClose: () => void;
}) {
  return (
    <Modal
      open={Boolean(item)}
      onClose={onClose}
      title="Recovery Approval Review"
      description={item ? `${item.incidentNumber} · Plan Revision v${item.planRevision}` : undefined}
    >
      {item ? (
        <div className="space-y-3 text-xs">
          <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
            <span className="font-medium text-[#111827]">{item.actionTitle}</span>
            <StatusBadge label={`${item.riskLevel} risk`} tone="warning" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-xl border border-[#E5E7EB] p-3">
              <div className="text-[#64748B]">Estimated Duration</div>
              <div className="mt-1 font-semibold text-[#111827]">{item.estimatedDuration}</div>
            </div>
            <div className="rounded-xl border border-[#E5E7EB] p-3">
              <div className="text-[#64748B]">Rollback Available</div>
              <div className="mt-1 font-semibold text-[#111827]">
                {item.rollbackAvailable ? 'Yes' : 'No'}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3 text-[#64748B]">
            <ShieldAlert className="h-4 w-4 shrink-0 text-[#7C3AED]" />
            <span>Approval execution is disabled until the Stage 6 safety gate is active.</span>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}
