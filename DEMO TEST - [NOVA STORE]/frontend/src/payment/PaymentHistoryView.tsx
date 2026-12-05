import { useState } from 'react';
import {
  AlertCircle,
  Banknote,
  Building2,
  CheckCircle2,
  Clock,
  CreditCard,
  Eye,
  Receipt,
  Smartphone,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { formatUsd } from './simulator';
import type { PaymentMethodKey, PaymentStatus, PaymentTransaction } from './types';

interface PaymentHistoryViewProps {
  transactions: PaymentTransaction[];
  onClearHistory: () => void;
}

function getStatusBadge(status: PaymentStatus, label: string) {
  switch (status) {
    case 'success':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
          <CheckCircle2 className="h-3 w-3" />
          {label}
        </span>
      );
    case 'pending':
    case 'pending_cod':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700">
          <Clock className="h-3 w-3" />
          {label}
        </span>
      );
    case 'failed':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-medium text-rose-700">
          <XCircle className="h-3 w-3" />
          {label}
        </span>
      );
    case 'cancelled':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-zinc-100 px-2.5 py-0.5 text-xs font-medium text-zinc-700">
          <AlertCircle className="h-3 w-3" />
          {label}
        </span>
      );
  }
}

function getMethodIcon(methodKey: PaymentMethodKey) {
  switch (methodKey) {
    case 'upi':
      return <Smartphone className="h-4 w-4 text-zinc-600" />;
    case 'card':
      return <CreditCard className="h-4 w-4 text-zinc-600" />;
    case 'net_banking':
      return <Building2 className="h-4 w-4 text-zinc-600" />;
    case 'cod':
      return <Banknote className="h-4 w-4 text-zinc-600" />;
  }
}

export function PaymentHistoryView({ transactions, onClearHistory }: PaymentHistoryViewProps) {
  const [selectedTxn, setSelectedTxn] = useState<PaymentTransaction | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  const successCount = transactions.filter((t) => t.status === 'success').length;
  const pendingCount = transactions.filter((t) => t.status === 'pending' || t.status === 'pending_cod').length;
  const failedOrCancelledCount = transactions.filter(
    (t) => t.status === 'failed' || t.status === 'cancelled'
  ).length;

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Simulated Payment History</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Stored locally in browser <code className="text-xs">localStorage</code> for demonstration &amp; testing only. No real payments are processed.
          </p>
        </div>

        {transactions.length > 0 && (
          <div className="flex items-center gap-2">
            {confirmClear ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    onClearHistory();
                    setConfirmClear(false);
                    setSelectedTxn(null);
                  }}
                  className="rounded-full bg-rose-600 px-4 py-2 text-xs font-medium text-white hover:bg-rose-700"
                >
                  Confirm Clear
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="rounded-full border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-50"
                >
                  Cancel
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
              >
                <Trash2 className="h-3.5 w-3.5" /> Clear History
              </button>
            )}
          </div>
        )}
      </div>

      {/* Summary Cards */}
      <div className="mb-6 grid gap-4 sm:grid-cols-4">
        <div className="rounded-2xl border border-zinc-200 bg-white p-4">
          <p className="text-xs font-medium text-zinc-500">Total Attempts</p>
          <p className="mt-1 text-2xl font-semibold">{transactions.length}</p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-4">
          <p className="text-xs font-medium text-zinc-500">Successful</p>
          <p className="mt-1 text-2xl font-semibold text-emerald-700">{successCount}</p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-4">
          <p className="text-xs font-medium text-zinc-500">Pending / COD</p>
          <p className="mt-1 text-2xl font-semibold text-amber-700">{pendingCount}</p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-4">
          <p className="text-xs font-medium text-zinc-500">Failed / Cancelled</p>
          <p className="mt-1 text-2xl font-semibold text-rose-700">{failedOrCancelledCount}</p>
        </div>
      </div>

      {transactions.length === 0 ? (
        <div className="rounded-3xl border border-zinc-200 bg-white p-12 text-center text-sm text-zinc-500">
          <Receipt className="mx-auto mb-3 h-8 w-8 text-zinc-300" />
          No simulated payment transactions recorded yet. Complete a checkout from the Storefront to inspect payment history.
        </div>
      ) : (
        <div className="space-y-3">
          {transactions.map((txn) => (
            <div
              key={txn.transactionId}
              className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-zinc-200 bg-white p-5 transition hover:border-zinc-300"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-sm font-semibold text-zinc-900">{txn.transactionId}</span>
                  {getStatusBadge(txn.status, txn.statusLabel)}
                  {txn.orderId ? (
                    <span className="rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 font-mono text-xs text-zinc-700">
                      Order: {txn.orderId}
                    </span>
                  ) : (
                    <span className="rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 text-xs text-zinc-500">
                      No order created
                    </span>
                  )}
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-zinc-500">
                  <span className="inline-flex items-center gap-1.5 font-medium text-zinc-700">
                    {getMethodIcon(txn.methodKey)}
                    {txn.paymentMethod} ({txn.methodSummary})
                  </span>
                  <span>·</span>
                  <span>{new Date(txn.timestamp).toLocaleString()}</span>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <div className="text-right">
                  <p className="text-base font-semibold text-zinc-900">{formatUsd(txn.amountCents)}</p>
                  <p className="text-[11px] text-zinc-400">Simulated</p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedTxn(txn)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3.5 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                >
                  <Eye className="h-3.5 w-3.5" /> Details
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Transaction Inspection Modal */}
      {selectedTxn && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-label="Simulated Transaction Receipt"
        >
          <div className="w-full max-w-lg rounded-3xl border border-zinc-200 bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between border-b border-zinc-100 pb-4">
              <div>
                <p className="text-xs font-medium tracking-wider text-zinc-400 uppercase">
                  Simulated Transaction Receipt
                </p>
                <h2 className="mt-1 font-mono text-lg font-semibold text-zinc-900">
                  {selectedTxn.transactionId}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedTxn(null)}
                className="rounded-full p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-4 space-y-3 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Status</span>
                {getStatusBadge(selectedTxn.status, selectedTxn.statusLabel)}
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Amount</span>
                <span className="font-semibold text-zinc-900">{formatUsd(selectedTxn.amountCents)}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Payment Method</span>
                <span className="font-medium text-zinc-900">{selectedTxn.paymentMethod}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Method Reference</span>
                <span className="font-mono text-xs text-zinc-700">{selectedTxn.methodSummary}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Date &amp; Time</span>
                <span className="text-zinc-700">{new Date(selectedTxn.timestamp).toLocaleString()}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Associated Order ID</span>
                <span className="font-mono text-xs font-medium text-zinc-900">
                  {selectedTxn.orderId || 'None (Order not placed)'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Customer</span>
                <span className="text-zinc-700">
                  {selectedTxn.customerName} ({selectedTxn.shippingCity})
                </span>
              </div>

              {selectedTxn.failureReason && (
                <div className="rounded-2xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                  <strong>Outcome Note:</strong> {selectedTxn.failureReason}
                </div>
              )}

              <div className="border-t border-zinc-100 pt-3">
                <p className="mb-2 text-xs font-medium text-zinc-500">Items in Transaction</p>
                <div className="space-y-1.5">
                  {selectedTxn.itemsSummary.map((item, idx) => (
                    <div key={idx} className="flex items-center justify-between text-xs text-zinc-700">
                      <span>
                        {item.quantity}× {item.productName}
                      </span>
                      <span>{formatUsd(item.unitPriceCents * item.quantity)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl bg-zinc-50 p-3 text-[11px] text-zinc-500">
                This record is a simulated payment entry stored in your browser&apos;s localStorage. No real financial transaction occurred.
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
