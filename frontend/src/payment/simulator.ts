import type {
  CheckoutProductItem,
  CustomerDetails,
  PaymentMethodKey,
  PaymentMethodLabel,
  PaymentStatus,
  PaymentTransaction,
  SimulationOutcomeOverride,
} from './types';
import { detectCardNetwork, maskCardNumber, stripCardDigits } from './validation';

const USD_TO_INR_RATE = 84;

export function formatUsd(cents: number): string {
  const inr = Math.round((cents / 100) * USD_TO_INR_RATE);
  return `₹${inr.toLocaleString('en-IN')}`;
}

export function generateTransactionId(): string {
  const now = new Date();
  const datePart = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(
    now.getDate()
  ).padStart(2, '0')}`;

  let randomPart = '';
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = new Uint8Array(4);
    crypto.getRandomValues(bytes);
    randomPart = Array.from(bytes, (b) => b.toString(16).padStart(2, '0'))
      .join('')
      .toUpperCase();
  } else {
    randomPart = Math.random().toString(16).slice(2, 10).toUpperCase().padEnd(8, '0');
  }

  return `TXN-${datePart}-${randomPart}`;
}

export const DEMO_UPI_PRESETS = [
  { label: 'Success UPI', upiId: 'success@novapay', outcome: 'success' as const },
  { label: 'Fail UPI', upiId: 'fail@novapay', outcome: 'failed' as const },
  { label: 'Pending UPI', upiId: 'pending@novapay', outcome: 'pending' as const },
];

export const DEMO_CARD_PRESETS = [
  { label: 'Visa (Success)', number: '4111 1111 1111 1111', outcome: 'success' as const },
  { label: 'Mastercard (Success)', number: '5500 0000 0000 0004', outcome: 'success' as const },
  { label: 'Declined Card (Fail)', number: '4000 0000 0000 0002', outcome: 'failed' as const },
  { label: '3DS Timeout (Pending)', number: '4000 0000 0000 0069', outcome: 'pending' as const },
];

export const DEMO_BANKS = [
  { id: 'hdfc', name: 'HDFC Bank (Demo)', defaultOutcome: 'success' as const },
  { id: 'icici', name: 'ICICI Bank (Demo)', defaultOutcome: 'success' as const },
  { id: 'sbi', name: 'State Bank of India (Demo)', defaultOutcome: 'success' as const },
  { id: 'axis', name: 'Axis Bank (Demo)', defaultOutcome: 'success' as const },
  { id: 'kotak', name: 'Kotak Mahindra Bank (Demo)', defaultOutcome: 'success' as const },
  { id: 'demo_fail', name: 'Demo Bank — Simulate Failure', defaultOutcome: 'failed' as const },
  { id: 'demo_pending', name: 'Demo Bank — Simulate Pending', defaultOutcome: 'pending' as const },
];

export const STATUS_LABELS: Record<PaymentStatus, string> = {
  success: 'Success',
  failed: 'Failed',
  pending: 'Pending',
  cancelled: 'Cancelled',
  pending_cod: 'Pending — Cash on Delivery',
};

const METHOD_LABELS: Record<PaymentMethodKey, PaymentMethodLabel> = {
  upi: 'UPI',
  card: 'Debit/Credit Card',
  net_banking: 'Net Banking',
  cod: 'Cash on Delivery',
};

export interface SimulationInput {
  methodKey: Exclude<PaymentMethodKey, 'cod'>;
  amountCents: number;
  customer: CustomerDetails;
  items: CheckoutProductItem[];
  outcomeOverride: SimulationOutcomeOverride;
  upiId?: string;
  cardNumber?: string;
  bankId?: string;
  signal?: AbortSignal;
}

function resolveOutcome(input: SimulationInput): { status: 'success' | 'failed' | 'pending'; reason?: string } {
  if (input.outcomeOverride !== 'auto') {
    if (input.outcomeOverride === 'failed') {
      return {
        status: 'failed',
        reason: 'Simulated payment declined (test scenario: Forced Failure).',
      };
    }
    if (input.outcomeOverride === 'pending') {
      return {
        status: 'pending',
        reason: 'Simulated payment awaiting bank/app confirmation (test scenario: Forced Pending).',
      };
    }
    return { status: 'success' };
  }

  if (input.methodKey === 'upi') {
    const upi = (input.upiId || '').trim().toLowerCase();
    if (upi.startsWith('fail@') || upi.includes('decline')) {
      return {
        status: 'failed',
        reason: 'UPI collect request declined by simulated issuing bank.',
      };
    }
    if (upi.startsWith('pending@') || upi.includes('timeout')) {
      return {
        status: 'pending',
        reason: 'UPI approval timed out; transaction remains pending in UPI app.',
      };
    }
    return { status: 'success' };
  }

  if (input.methodKey === 'card') {
    const digits = stripCardDigits(input.cardNumber || '');
    if (digits === '4000000000000002' || digits.endsWith('0002')) {
      return {
        status: 'failed',
        reason: 'Card authorization declined by simulated card issuer (insufficient funds / do not honor).',
      };
    }
    if (digits === '4000000000000069' || digits.endsWith('0069')) {
      return {
        status: 'pending',
        reason: '3-D Secure verification timed out; authorization is pending.',
      };
    }
    return { status: 'success' };
  }

  if (input.methodKey === 'net_banking') {
    const bank = DEMO_BANKS.find((b) => b.id === input.bankId);
    if (bank?.defaultOutcome === 'failed') {
      return {
        status: 'failed',
        reason: 'Net Banking authentication rejected by simulated bank portal.',
      };
    }
    if (bank?.defaultOutcome === 'pending') {
      return {
        status: 'pending',
        reason: 'Bank confirmation delayed; transaction is pending settlement.',
      };
    }
    return { status: 'success' };
  }

  return { status: 'success' };
}

function buildMethodSummary(input: SimulationInput): string {
  if (input.methodKey === 'upi') {
    return (input.upiId || '').trim();
  }
  if (input.methodKey === 'card') {
    const digits = stripCardDigits(input.cardNumber || '');
    const network = detectCardNetwork(digits);
    return maskCardNumber(digits, network);
  }
  if (input.methodKey === 'net_banking') {
    const bank = DEMO_BANKS.find((b) => b.id === input.bankId);
    return bank ? bank.name : 'Net Banking (Demo)';
  }
  return 'Cash on Delivery';
}

function delayWithAbort(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Payment cancelled by customer.', 'AbortError'));
      return;
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);

    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException('Payment cancelled by customer.', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export async function simulateOnlinePayment(input: SimulationInput): Promise<PaymentTransaction> {
  const transactionId = generateTransactionId();
  const methodSummary = buildMethodSummary(input);
  const paymentMethod = METHOD_LABELS[input.methodKey];

  try {
    await delayWithAbort(1400, input.signal);
    const outcome = resolveOutcome(input);

    return {
      transactionId,
      paymentMethod,
      methodKey: input.methodKey,
      methodSummary,
      amountCents: input.amountCents,
      status: outcome.status,
      statusLabel: STATUS_LABELS[outcome.status],
      timestamp: new Date().toISOString(),
      orderId: null,
      orderRecordId: null,
      customerName: input.customer.customerName.trim(),
      customerEmail: input.customer.customerEmail.trim(),
      shippingCity: input.customer.shippingCity.trim(),
      itemsSummary: input.items.map((it) => ({
        productName: it.name,
        quantity: it.quantity,
        unitPriceCents: it.priceCents,
      })),
      failureReason: outcome.reason,
      isSimulated: true,
    };
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return {
        transactionId,
        paymentMethod,
        methodKey: input.methodKey,
        methodSummary,
        amountCents: input.amountCents,
        status: 'cancelled',
        statusLabel: STATUS_LABELS.cancelled,
        timestamp: new Date().toISOString(),
        orderId: null,
        orderRecordId: null,
        customerName: input.customer.customerName.trim(),
        customerEmail: input.customer.customerEmail.trim(),
        shippingCity: input.customer.shippingCity.trim(),
        itemsSummary: input.items.map((it) => ({
          productName: it.name,
          quantity: it.quantity,
          unitPriceCents: it.priceCents,
        })),
        failureReason: 'Payment cancelled by customer before completion.',
        isSimulated: true,
      };
    }
    throw err;
  }
}

export function buildCancelledTransaction(
  methodKey: Exclude<PaymentMethodKey, 'cod'>,
  amountCents: number,
  customer: CustomerDetails,
  items: CheckoutProductItem[],
  methodSummary: string,
  reason = 'Payment cancelled by customer.'
): PaymentTransaction {
  return {
    transactionId: generateTransactionId(),
    paymentMethod: METHOD_LABELS[methodKey],
    methodKey,
    methodSummary,
    amountCents,
    status: 'cancelled',
    statusLabel: STATUS_LABELS.cancelled,
    timestamp: new Date().toISOString(),
    orderId: null,
    orderRecordId: null,
    customerName: customer.customerName.trim(),
    customerEmail: customer.customerEmail.trim(),
    shippingCity: customer.shippingCity.trim(),
    itemsSummary: items.map((it) => ({
      productName: it.name,
      quantity: it.quantity,
      unitPriceCents: it.priceCents,
    })),
    failureReason: reason,
    isSimulated: true,
  };
}

export function buildCodTransaction(
  amountCents: number,
  customer: CustomerDetails,
  items: CheckoutProductItem[],
  orderId: string,
  orderRecordId: string
): PaymentTransaction {
  return {
    transactionId: generateTransactionId(),
    paymentMethod: 'Cash on Delivery',
    methodKey: 'cod',
    methodSummary: 'Pay upon delivery',
    amountCents,
    status: 'pending_cod',
    statusLabel: STATUS_LABELS.pending_cod,
    timestamp: new Date().toISOString(),
    orderId,
    orderRecordId,
    customerName: customer.customerName.trim(),
    customerEmail: customer.customerEmail.trim(),
    shippingCity: customer.shippingCity.trim(),
    itemsSummary: items.map((it) => ({
      productName: it.name,
      quantity: it.quantity,
      unitPriceCents: it.priceCents,
    })),
    isSimulated: true,
  };
}
