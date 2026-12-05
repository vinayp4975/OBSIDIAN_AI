import type { PaymentTransaction } from './types';

const STORAGE_KEY = 'nova_store_payment_history_v1';

export function loadPaymentHistory(): PaymentTransaction[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed as PaymentTransaction[];
  } catch {
    return [];
  }
}

export function savePaymentTransaction(txn: PaymentTransaction): PaymentTransaction[] {
  const existing = loadPaymentHistory();
  const updated = [txn, ...existing.filter((t) => t.transactionId !== txn.transactionId)];
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  } catch {
    // Ignore storage quota errors in restricted environments
  }
  return updated;
}

export function updatePaymentTransactionOrder(
  transactionId: string,
  orderId: string,
  orderRecordId: string | null = null
): PaymentTransaction[] {
  const existing = loadPaymentHistory();
  const updated = existing.map((t) =>
    t.transactionId === transactionId ? { ...t, orderId, orderRecordId } : t
  );
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  } catch {
    // Ignore storage quota errors
  }
  return updated;
}

export function clearPaymentHistory(): PaymentTransaction[] {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore
  }
  return [];
}
