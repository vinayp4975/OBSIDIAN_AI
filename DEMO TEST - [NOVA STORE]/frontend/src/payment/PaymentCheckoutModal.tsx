import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Banknote,
  Building2,
  CheckCircle2,
  Clock,
  CreditCard,
  Info,
  Loader2,
  Lock,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  X,
  XCircle,
} from 'lucide-react';
import {
  buildCancelledTransaction,
  buildCodTransaction,
  DEMO_BANKS,
  DEMO_CARD_PRESETS,
  DEMO_UPI_PRESETS,
  formatUsd,
  simulateOnlinePayment,
} from './simulator';
import {
  savePaymentTransaction,
  updatePaymentTransactionOrder,
} from './historyStorage';
import type {
  CheckoutProductItem,
  CreatedOrderResult,
  CustomerDetails,
  PaymentMethodKey,
  PaymentTransaction,
  SimulationOutcomeOverride,
} from './types';
import {
  detectCardNetwork,
  formatCardNumberInput,
  formatExpiryInput,
  stripCardDigits,
  validateCardDetails,
  validateCustomerDetails,
  validateUpiId,
} from './validation';

interface PaymentCheckoutModalProps {
  isOpen: boolean;
  items: CheckoutProductItem[];
  subtotalCents: number;
  customer: CustomerDetails;
  onBackToDelivery: () => void;
  onClose: () => void;
  onPlaceOrder: () => Promise<CreatedOrderResult>;
  onTransactionRecorded: (txn: PaymentTransaction) => void;
  onOrderConfirmed: (order: CreatedOrderResult, txn: PaymentTransaction) => void;
  onViewOrders: () => void;
  onViewPaymentHistory: () => void;
}

type CheckoutStage =
  | 'select_method'
  | 'net_banking_auth'
  | 'processing'
  | 'payment_issue'
  | 'order_error_after_payment'
  | 'confirmed';

export function PaymentCheckoutModal({
  isOpen,
  items,
  subtotalCents,
  customer,
  onBackToDelivery,
  onClose,
  onPlaceOrder,
  onTransactionRecorded,
  onOrderConfirmed,
  onViewOrders,
  onViewPaymentHistory,
}: PaymentCheckoutModalProps) {
  const [selectedMethod, setSelectedMethod] = useState<PaymentMethodKey>('upi');
  const [stage, setStage] = useState<CheckoutStage>('select_method');
  const [outcomeOverride, setOutcomeOverride] = useState<SimulationOutcomeOverride>('auto');

  // UPI state
  const [upiId, setUpiId] = useState('success@novapay');
  const [upiError, setUpiError] = useState<string | null>(null);

  // Card state (never persisted or logged)
  const [cardHolder, setCardHolder] = useState(customer.customerName);
  const [cardNumber, setCardNumber] = useState('');
  const [cardExpiry, setCardExpiry] = useState('12/28');
  const [cardCvv, setCardCvv] = useState('');
  const [cardErrors, setCardErrors] = useState<Record<string, string>>({});

  // Net Banking state
  const [selectedBankId, setSelectedBankId] = useState(DEMO_BANKS[0].id);
  const [bankUserId, setBankUserId] = useState('NOVA_DEMO_USER');
  const [bankPin, setBankPin] = useState('123456');
  const [bankAuthError, setBankAuthError] = useState<string | null>(null);

  // COD state
  const [codConfirmed, setCodConfirmed] = useState(false);
  const [codError, setCodError] = useState<string | null>(null);

  // Transaction & Order result state
  const [activeTxn, setActiveTxn] = useState<PaymentTransaction | null>(null);
  const [confirmedOrder, setConfirmedOrder] = useState<CreatedOrderResult | null>(null);
  const [orderError, setOrderError] = useState<string | null>(null);
  const [retryingOrder, setRetryingOrder] = useState(false);

  const inFlightRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (isOpen) {
      setStage('select_method');
      setActiveTxn(null);
      setConfirmedOrder(null);
      setOrderError(null);
      setUpiError(null);
      setCardErrors({});
      setBankAuthError(null);
      setCodError(null);
      setCodConfirmed(false);
      setCardHolder(customer.customerName);
    } else {
      // Clear sensitive card fields when modal closes
      setCardNumber('');
      setCardCvv('');
      abortControllerRef.current?.abort();
      inFlightRef.current = false;
    }
  }, [isOpen, customer.customerName]);

  if (!isOpen) return null;

  const cardNetwork = detectCardNetwork(cardNumber);

  const clearSensitiveCardFields = () => {
    setCardNumber('');
    setCardCvv('');
  };

  const executeOrderAfterSuccess = async (txn: PaymentTransaction) => {
    try {
      const created = await onPlaceOrder();
      updatePaymentTransactionOrder(txn.transactionId, created.order_reference, created.id);
      const finalizedTxn: PaymentTransaction = {
        ...txn,
        orderId: created.order_reference,
        orderRecordId: created.id,
      };
      onTransactionRecorded(finalizedTxn);
      setActiveTxn(finalizedTxn);
      setConfirmedOrder(created);
      setOrderError(null);
      clearSensitiveCardFields();
      setStage('confirmed');
      onOrderConfirmed(created, finalizedTxn);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to place order with NOVA Store API.';
      setOrderError(msg);
      setStage('order_error_after_payment');
    }
  };

  const handleStartOnlinePayment = async (method: Exclude<PaymentMethodKey, 'cod'>) => {
    if (inFlightRef.current) return;

    const customerCheck = validateCustomerDetails(customer);
    if (!customerCheck.valid) {
      setOrderError('Please complete valid customer delivery details before paying.');
      return;
    }

    if (items.length === 0) {
      setOrderError('Your bag is empty.');
      return;
    }

    if (method === 'upi') {
      const err = validateUpiId(upiId);
      if (err) {
        setUpiError(err);
        return;
      }
      setUpiError(null);
    }

    if (method === 'card') {
      const validation = validateCardDetails({
        holderName: cardHolder,
        number: cardNumber,
        expiry: cardExpiry,
        cvv: cardCvv,
      });
      if (!validation.valid) {
        setCardErrors(validation.errors as Record<string, string>);
        return;
      }
      setCardErrors({});
    }

    if (method === 'net_banking' && stage !== 'net_banking_auth') {
      setBankAuthError(null);
      setStage('net_banking_auth');
      return;
    }

    if (method === 'net_banking' && stage === 'net_banking_auth') {
      if (!bankUserId.trim() || bankPin.trim().length < 4) {
        setBankAuthError('Enter demo Customer ID and 4+ digit PIN/OTP.');
        return;
      }
      setBankAuthError(null);
    }

    inFlightRef.current = true;
    setOrderError(null);
    setStage('processing');

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const txn = await simulateOnlinePayment({
        methodKey: method,
        amountCents: subtotalCents,
        customer,
        items,
        outcomeOverride,
        upiId: method === 'upi' ? upiId : undefined,
        cardNumber: method === 'card' ? cardNumber : undefined,
        bankId: method === 'net_banking' ? selectedBankId : undefined,
        signal: controller.signal,
      });

      savePaymentTransaction(txn);
      onTransactionRecorded(txn);
      setActiveTxn(txn);

      if (txn.status === 'success') {
        await executeOrderAfterSuccess(txn);
      } else {
        setStage('payment_issue');
      }
    } finally {
      inFlightRef.current = false;
      abortControllerRef.current = null;
    }
  };

  const handleCancelProcessing = () => {
    abortControllerRef.current?.abort();
  };

  const handleCancelNetBankingAuth = () => {
    const bank = DEMO_BANKS.find((b) => b.id === selectedBankId);
    const txn = buildCancelledTransaction(
      'net_banking',
      subtotalCents,
      customer,
      items,
      bank?.name || 'Net Banking (Demo)',
      'Customer cancelled authentication at simulated bank portal.'
    );
    savePaymentTransaction(txn);
    onTransactionRecorded(txn);
    setActiveTxn(txn);
    setStage('payment_issue');
  };

  const handleCodConfirm = async () => {
    if (inFlightRef.current) return;
    if (!codConfirmed) {
      setCodError('Please confirm that payment will be collected on delivery.');
      return;
    }

    const customerCheck = validateCustomerDetails(customer);
    if (!customerCheck.valid) {
      setCodError('Please complete valid customer delivery details.');
      return;
    }

    inFlightRef.current = true;
    setCodError(null);
    setOrderError(null);
    setStage('processing');

    try {
      const created = await onPlaceOrder();
      const txn = buildCodTransaction(
        subtotalCents,
        customer,
        items,
        created.order_reference,
        created.id
      );
      savePaymentTransaction(txn);
      onTransactionRecorded(txn);
      setActiveTxn(txn);
      setConfirmedOrder(created);
      setStage('confirmed');
      onOrderConfirmed(created, txn);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to place COD order.';
      setCodError(msg);
      setStage('select_method');
    } finally {
      inFlightRef.current = false;
    }
  };

  const handleRetryOrderPlacement = async () => {
    if (!activeTxn || activeTxn.status !== 'success' || retryingOrder || inFlightRef.current) return;
    inFlightRef.current = true;
    setRetryingOrder(true);
    setOrderError(null);
    try {
      await executeOrderAfterSuccess(activeTxn);
    } finally {
      setRetryingOrder(false);
      inFlightRef.current = false;
    }
  };

  const selectedBank = DEMO_BANKS.find((b) => b.id === selectedBankId) ?? DEMO_BANKS[0];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-3 sm:p-6 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="NOVA STORE Payment Simulation"
    >
      <div className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-3xl border border-zinc-200 bg-neutral-50 shadow-2xl">
        {/* Top Bar */}
        <div className="flex items-center justify-between border-b border-zinc-200 bg-white px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-zinc-900 text-white">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-zinc-900">NOVA Pay · Checkout</h2>
              <p className="text-xs text-zinc-500">
                Simulated Payment System (Demonstration Only — No Real Charges)
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={stage === 'processing'}
            onClick={onClose}
            aria-label="Close payment modal"
            className="rounded-full p-1.5 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-40"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Simulation Notice Banner */}
        <div className="flex items-center justify-center gap-2 border-b border-amber-200/80 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-900">
          <Info className="h-3.5 w-3.5 shrink-0 text-amber-600" />
          <span>
            Simulated Payment Environment: Use demo credentials below. Never enter real card or banking credentials.
          </span>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 sm:p-6">
          <div className="grid gap-6 lg:grid-cols-5">
            {/* Left Column: Payment Workflow */}
            <div className="lg:col-span-3">
              {stage === 'select_method' && (
                <div className="space-y-5">
                  {/* Method Tabs */}
                  <div>
                    <p className="mb-2.5 text-xs font-semibold tracking-wider text-zinc-500 uppercase">
                      Select Payment Method
                    </p>
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                      {(
                        [
                          { key: 'upi', label: 'UPI', icon: Smartphone },
                          { key: 'card', label: 'Card', icon: CreditCard },
                          { key: 'net_banking', label: 'Net Banking', icon: Building2 },
                          { key: 'cod', label: 'Cash on Delivery', icon: Banknote },
                        ] as const
                      ).map(({ key, label, icon: Icon }) => (
                        <button
                          key={key}
                          type="button"
                          onClick={() => setSelectedMethod(key)}
                          className={`flex flex-col items-center gap-1.5 rounded-2xl border px-3 py-3 text-xs font-medium transition ${
                            selectedMethod === key
                              ? 'border-zinc-900 bg-zinc-900 text-white shadow-xs'
                              : 'border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300'
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                          <span>{label}</span>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Test Outcome Override (for UPI / Card / Net Banking) */}
                  {selectedMethod !== 'cod' && (
                    <div className="rounded-2xl border border-zinc-200 bg-white p-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-medium text-zinc-600">
                          Simulation Outcome Mode:
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {(
                            [
                              { id: 'auto', label: 'Auto (By Demo ID)' },
                              { id: 'success', label: 'Force Success' },
                              { id: 'failed', label: 'Force Failure' },
                              { id: 'pending', label: 'Force Pending' },
                            ] as const
                          ).map((opt) => (
                            <button
                              key={opt.id}
                              type="button"
                              onClick={() => setOutcomeOverride(opt.id)}
                              className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                                outcomeOverride === opt.id
                                  ? 'bg-zinc-900 text-white'
                                  : 'bg-zinc-100 text-zinc-600 hover:bg-zinc-200'
                              }`}
                            >
                              {opt.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Method-Specific Form */}
                  <div className="rounded-3xl border border-zinc-200 bg-white p-5">
                    {selectedMethod === 'upi' && (
                      <div className="space-y-4">
                        <div className="flex items-start justify-between gap-4">
                          <div>
                            <h3 className="text-sm font-semibold text-zinc-900">UPI Instant Payment</h3>
                            <p className="mt-0.5 text-xs text-zinc-500">
                              Enter your simulated UPI ID or pick a deterministic demo preset.
                            </p>
                          </div>
                          <div className="hidden rounded-xl border border-zinc-200 bg-zinc-50 p-2 sm:block">
                            <QrCode className="h-8 w-8 text-zinc-700" />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-upi-id">
                            UPI ID
                          </label>
                          <input
                            id="nova-upi-id"
                            type="text"
                            value={upiId}
                            onChange={(e) => {
                              setUpiId(e.target.value);
                              setUpiError(null);
                            }}
                            placeholder="username@bank"
                            className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 text-sm outline-none focus:border-zinc-900"
                          />
                          {upiError && <p className="mt-1 text-xs text-rose-600">{upiError}</p>}
                        </div>

                        <div>
                          <p className="mb-1.5 text-[11px] font-medium text-zinc-500">Demo UPI Presets:</p>
                          <div className="flex flex-wrap gap-1.5">
                            {DEMO_UPI_PRESETS.map((preset) => (
                              <button
                                key={preset.upiId}
                                type="button"
                                onClick={() => {
                                  setUpiId(preset.upiId);
                                  setUpiError(null);
                                  setOutcomeOverride('auto');
                                }}
                                className="rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1 text-xs text-zinc-700 hover:border-zinc-300 hover:bg-zinc-100"
                              >
                                {preset.label}: <span className="font-mono">{preset.upiId}</span>
                              </button>
                            ))}
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => void handleStartOnlinePayment('upi')}
                          className="w-full rounded-full bg-zinc-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-zinc-800"
                        >
                          Pay {formatUsd(subtotalCents)} via UPI
                        </button>
                      </div>
                    )}

                    {selectedMethod === 'card' && (
                      <div className="space-y-4">
                        <div className="flex items-center justify-between">
                          <div>
                            <h3 className="text-sm font-semibold text-zinc-900">Debit / Credit Card</h3>
                            <p className="mt-0.5 text-xs text-zinc-500">
                              Fictional demo cards only. CVV and full card numbers are never stored.
                            </p>
                          </div>
                          <span className="rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-xs font-semibold text-zinc-700">
                            {cardNetwork}
                          </span>
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-card-holder">
                            Cardholder Name
                          </label>
                          <input
                            id="nova-card-holder"
                            type="text"
                            value={cardHolder}
                            onChange={(e) => setCardHolder(e.target.value)}
                            placeholder="Alex Rivera"
                            className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 text-sm outline-none focus:border-zinc-900"
                          />
                          {cardErrors.holderName && (
                            <p className="mt-1 text-xs text-rose-600">{cardErrors.holderName}</p>
                          )}
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-card-number">
                            Card Number
                          </label>
                          <input
                            id="nova-card-number"
                            type="text"
                            inputMode="numeric"
                            value={cardNumber}
                            onChange={(e) => setCardNumber(formatCardNumberInput(e.target.value))}
                            placeholder="4111 1111 1111 1111"
                            className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 font-mono text-sm outline-none focus:border-zinc-900"
                          />
                          {cardErrors.number && (
                            <p className="mt-1 text-xs text-rose-600">{cardErrors.number}</p>
                          )}
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                          <div>
                            <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-card-expiry">
                              Expiry (MM/YY)
                            </label>
                            <input
                              id="nova-card-expiry"
                              type="text"
                              inputMode="numeric"
                              value={cardExpiry}
                              onChange={(e) => setCardExpiry(formatExpiryInput(e.target.value))}
                              placeholder="12/28"
                              className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 font-mono text-sm outline-none focus:border-zinc-900"
                            />
                            {cardErrors.expiry && (
                              <p className="mt-1 text-xs text-rose-600">{cardErrors.expiry}</p>
                            )}
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-card-cvv">
                              CVV
                            </label>
                            <input
                              id="nova-card-cvv"
                              type="password"
                              inputMode="numeric"
                              maxLength={4}
                              value={cardCvv}
                              onChange={(e) => setCardCvv(stripCardDigits(e.target.value).slice(0, 4))}
                              placeholder="123"
                              className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 font-mono text-sm outline-none focus:border-zinc-900"
                            />
                            {cardErrors.cvv && (
                              <p className="mt-1 text-xs text-rose-600">{cardErrors.cvv}</p>
                            )}
                          </div>
                        </div>

                        <div>
                          <p className="mb-1.5 text-[11px] font-medium text-zinc-500">Demo Card Presets:</p>
                          <div className="flex flex-wrap gap-1.5">
                            {DEMO_CARD_PRESETS.map((preset) => (
                              <button
                                key={preset.number}
                                type="button"
                                onClick={() => {
                                  setCardNumber(preset.number);
                                  setCardExpiry('12/28');
                                  setCardCvv('123');
                                  setCardErrors({});
                                  setOutcomeOverride('auto');
                                }}
                                className="rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-[11px] text-zinc-700 hover:border-zinc-300 hover:bg-zinc-100"
                              >
                                {preset.label}
                              </button>
                            ))}
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => void handleStartOnlinePayment('card')}
                          className="w-full rounded-full bg-zinc-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-zinc-800"
                        >
                          Pay {formatUsd(subtotalCents)} with Card
                        </button>
                      </div>
                    )}

                    {selectedMethod === 'net_banking' && (
                      <div className="space-y-4">
                        <div>
                          <h3 className="text-sm font-semibold text-zinc-900">Net Banking</h3>
                          <p className="mt-0.5 text-xs text-zinc-500">
                            Select a bank to proceed to the simulated bank authentication portal.
                          </p>
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-bank-select">
                            Choose Your Bank
                          </label>
                          <select
                            id="nova-bank-select"
                            value={selectedBankId}
                            onChange={(e) => setSelectedBankId(e.target.value)}
                            className="mt-1 w-full rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-sm outline-none focus:border-zinc-900"
                          >
                            {DEMO_BANKS.map((bank) => (
                              <option key={bank.id} value={bank.id}>
                                {bank.name}
                              </option>
                            ))}
                          </select>
                        </div>

                        <button
                          type="button"
                          onClick={() => void handleStartOnlinePayment('net_banking')}
                          className="w-full rounded-full bg-zinc-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-zinc-800"
                        >
                          Continue to {selectedBank.name}
                        </button>
                      </div>
                    )}

                    {selectedMethod === 'cod' && (
                      <div className="space-y-4">
                        <div>
                          <h3 className="text-sm font-semibold text-zinc-900">Cash on Delivery (COD)</h3>
                          <p className="mt-1 text-xs leading-relaxed text-zinc-600">
                            Payment of <strong>{formatUsd(subtotalCents)}</strong> will be collected at the time of delivery. Your order will be placed immediately and marked with payment status{' '}
                            <strong>&ldquo;Pending — Cash on Delivery&rdquo;</strong>.
                          </p>
                        </div>

                        <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-zinc-200 bg-zinc-50 p-3.5 text-xs text-zinc-700">
                          <input
                            type="checkbox"
                            checked={codConfirmed}
                            onChange={(e) => {
                              setCodConfirmed(e.target.checked);
                              setCodError(null);
                            }}
                            className="mt-0.5 h-4 w-4 rounded border-zinc-300 accent-zinc-900"
                          />
                          <span>
                            I confirm this Cash on Delivery order and understand payment is due upon delivery.
                          </span>
                        </label>

                        {codError && (
                          <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800">
                            {codError}
                          </div>
                        )}

                        <button
                          type="button"
                          onClick={() => void handleCodConfirm()}
                          className="w-full rounded-full bg-zinc-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-zinc-800"
                        >
                          Confirm Cash on Delivery Order ({formatUsd(subtotalCents)})
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {stage === 'net_banking_auth' && (
                <div className="rounded-3xl border border-zinc-200 bg-white p-6">
                  <div className="flex items-center justify-between border-b border-zinc-100 pb-4">
                    <div className="flex items-center gap-2.5">
                      <Building2 className="h-5 w-5 text-zinc-700" />
                      <div>
                        <p className="text-xs text-zinc-500">Simulated Bank Portal</p>
                        <h3 className="text-sm font-semibold text-zinc-900">{selectedBank.name}</h3>
                      </div>
                    </div>
                    <span className="rounded-full bg-zinc-100 px-2.5 py-1 text-[11px] font-medium text-zinc-600">
                      Demo Auth
                    </span>
                  </div>

                  <div className="mt-4 space-y-4">
                    <div>
                      <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-bank-uid">
                        Demo Customer ID
                      </label>
                      <input
                        id="nova-bank-uid"
                        type="text"
                        value={bankUserId}
                        onChange={(e) => setBankUserId(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 text-sm outline-none focus:border-zinc-900"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-zinc-700" htmlFor="nova-bank-pin">
                        Demo Password / OTP
                      </label>
                      <input
                        id="nova-bank-pin"
                        type="password"
                        value={bankPin}
                        onChange={(e) => setBankPin(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-zinc-200 px-3.5 py-2.5 text-sm outline-none focus:border-zinc-900"
                      />
                    </div>

                    {bankAuthError && <p className="text-xs text-rose-600">{bankAuthError}</p>}

                    <div className="flex flex-wrap gap-2.5 pt-2">
                      <button
                        type="button"
                        onClick={handleCancelNetBankingAuth}
                        className="rounded-full border border-zinc-200 px-4 py-2.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                      >
                        Cancel &amp; Return to Store
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleStartOnlinePayment('net_banking')}
                        className="flex-1 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800"
                      >
                        Authorize {formatUsd(subtotalCents)}
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {stage === 'processing' && (
                <div className="flex flex-col items-center justify-center rounded-3xl border border-zinc-200 bg-white px-6 py-14 text-center">
                  <Loader2 className="h-10 w-10 animate-spin text-zinc-900" />
                  <h3 className="mt-4 text-base font-semibold text-zinc-900">
                    Processing Simulated Payment...
                  </h3>
                  <p className="mt-1.5 max-w-sm text-xs text-zinc-500">
                    Verifying your {selectedMethod === 'cod' ? 'Cash on Delivery order' : 'payment credentials'} with the NOVA Pay simulator. Please do not close this window.
                  </p>
                  {selectedMethod !== 'cod' && (
                    <button
                      type="button"
                      onClick={handleCancelProcessing}
                      className="mt-6 rounded-full border border-zinc-200 px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      Cancel Payment
                    </button>
                  )}
                </div>
              )}

              {stage === 'payment_issue' && activeTxn && (
                <div className="rounded-3xl border border-zinc-200 bg-white p-6">
                  <div className="flex items-start gap-3">
                    {activeTxn.status === 'pending' ? (
                      <Clock className="mt-0.5 h-7 w-7 shrink-0 text-amber-600" />
                    ) : (
                      <XCircle className="mt-0.5 h-7 w-7 shrink-0 text-rose-600" />
                    )}
                    <div>
                      <h3 className="text-base font-semibold text-zinc-900">
                        Payment {activeTxn.statusLabel} — Order Not Placed
                      </h3>
                      <p className="mt-1 text-xs leading-relaxed text-zinc-600">
                        {activeTxn.failureReason || 'The simulated payment did not complete.'}
                      </p>
                    </div>
                  </div>

                  <div className="mt-5 space-y-2 rounded-2xl border border-zinc-200 bg-zinc-50 p-4 text-xs">
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Simulated Transaction ID</span>
                      <span className="font-mono font-semibold text-zinc-900">{activeTxn.transactionId}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Payment Method</span>
                      <span className="font-medium text-zinc-800">
                        {activeTxn.paymentMethod} ({activeTxn.methodSummary})
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Amount</span>
                      <span className="font-semibold text-zinc-900">{formatUsd(activeTxn.amountCents)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Order Status</span>
                      <span className="font-medium text-rose-700">Not created</span>
                    </div>
                  </div>

                  <div className="mt-5 flex flex-wrap gap-2.5">
                    <button
                      type="button"
                      onClick={() => {
                        setStage('select_method');
                        setOrderError(null);
                      }}
                      className="flex-1 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800"
                    >
                      Try Another Payment Method
                    </button>
                    <button
                      type="button"
                      onClick={onClose}
                      className="rounded-full border border-zinc-200 px-4 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      Close
                    </button>
                  </div>
                </div>
              )}

              {stage === 'order_error_after_payment' && activeTxn && (
                <div className="rounded-3xl border border-rose-200 bg-white p-6">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="mt-0.5 h-7 w-7 shrink-0 text-rose-600" />
                    <div>
                      <h3 className="text-base font-semibold text-zinc-900">
                        Payment Succeeded, But Order Was Not Placed
                      </h3>
                      <p className="mt-1 text-xs leading-relaxed text-zinc-600">
                        Your simulated payment (<span className="font-mono">{activeTxn.transactionId}</span>) succeeded, but the NOVA STORE order API returned an error. You can safely retry order placement without charging again.
                      </p>
                    </div>
                  </div>

                  {orderError && (
                    <div className="mt-4 rounded-2xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-900">
                      <strong>Backend Error:</strong> {orderError}
                    </div>
                  )}

                  <div className="mt-5 flex flex-wrap gap-2.5">
                    <button
                      type="button"
                      disabled={retryingOrder}
                      onClick={() => void handleRetryOrderPlacement()}
                      className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-4 w-4 ${retryingOrder ? 'animate-spin' : ''}`} />
                      {retryingOrder ? 'Retrying Order...' : 'Retry Order Placement (No Re-Charge)'}
                    </button>
                    <button
                      type="button"
                      onClick={onClose}
                      className="rounded-full border border-zinc-200 px-4 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      Return to Bag
                    </button>
                  </div>
                </div>
              )}

              {stage === 'confirmed' && activeTxn && confirmedOrder && (
                <div className="rounded-3xl border border-emerald-200 bg-white p-6">
                  <div className="flex items-start gap-3">
                    <CheckCircle2 className="mt-0.5 h-8 w-8 shrink-0 text-emerald-600" />
                    <div>
                      <p className="text-xs font-semibold tracking-wider text-emerald-700 uppercase">
                        Order Confirmed
                      </p>
                      <h3 className="mt-0.5 text-lg font-semibold text-zinc-900">
                        Thank you, {customer.customerName}!
                      </h3>
                      <p className="mt-1 text-xs text-zinc-600">
                        Your order has been created in NOVA STORE and queued for background processing.
                      </p>
                    </div>
                  </div>

                  <div className="mt-5 space-y-2.5 rounded-2xl border border-zinc-200 bg-zinc-50 p-4 text-xs">
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Order ID</span>
                      <span className="font-mono font-semibold text-zinc-900">
                        {confirmedOrder.order_reference}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Simulated Transaction ID</span>
                      <span className="font-mono font-semibold text-zinc-900">
                        {activeTxn.transactionId}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Payment Method</span>
                      <span className="font-medium text-zinc-800">
                        {activeTxn.paymentMethod} ({activeTxn.methodSummary})
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Payment Status</span>
                      <span className="font-semibold text-zinc-900">{activeTxn.statusLabel}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Amount</span>
                      <span className="font-semibold text-zinc-900">
                        {formatUsd(confirmedOrder.total_cents)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-zinc-500">Date &amp; Time</span>
                      <span className="text-zinc-700">
                        {new Date(activeTxn.timestamp).toLocaleString()}
                      </span>
                    </div>
                  </div>

                  <div className="mt-5 flex flex-wrap gap-2.5">
                    <button
                      type="button"
                      onClick={onViewOrders}
                      className="flex-1 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800"
                    >
                      View Demo Orders
                    </button>
                    <button
                      type="button"
                      onClick={onViewPaymentHistory}
                      className="rounded-full border border-zinc-200 bg-white px-4 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      Payment History
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Right Column: Order Summary & Delivery Details */}
            <aside className="space-y-4 lg:col-span-2">
              <div className="rounded-3xl border border-zinc-200 bg-white p-5">
                <h3 className="text-xs font-semibold tracking-wider text-zinc-500 uppercase">
                  Order Summary
                </h3>
                <div className="mt-3 max-h-48 space-y-2.5 overflow-y-auto pr-1">
                  {(stage === 'confirmed' && activeTxn
                    ? activeTxn.itemsSummary.map((it, idx) => (
                        <div key={idx} className="flex items-start justify-between gap-3 text-xs">
                          <div>
                            <p className="font-medium text-zinc-900">{it.productName}</p>
                            <p className="text-zinc-500">
                              {it.quantity} × {formatUsd(it.unitPriceCents)}
                            </p>
                          </div>
                          <span className="font-semibold text-zinc-900">
                            {formatUsd(it.unitPriceCents * it.quantity)}
                          </span>
                        </div>
                      ))
                    : items.map((item) => (
                        <div key={item.productId} className="flex items-start justify-between gap-3 text-xs">
                          <div>
                            <p className="font-medium text-zinc-900">{item.name}</p>
                            <p className="text-zinc-500">
                              {item.quantity} × {formatUsd(item.priceCents)}
                            </p>
                          </div>
                          <span className="font-semibold text-zinc-900">
                            {formatUsd(item.priceCents * item.quantity)}
                          </span>
                        </div>
                      )))}
                </div>

                <div className="mt-4 space-y-1.5 border-t border-zinc-100 pt-3 text-xs">
                  <div className="flex justify-between text-zinc-500">
                    <span>Subtotal</span>
                    <span>
                      {formatUsd(stage === 'confirmed' && confirmedOrder ? confirmedOrder.total_cents : subtotalCents)}
                    </span>
                  </div>
                  <div className="flex justify-between text-zinc-500">
                    <span>Demo Shipping</span>
                    <span>Free</span>
                  </div>
                  <div className="flex justify-between border-t border-zinc-100 pt-2 text-sm font-semibold text-zinc-900">
                    <span>Total</span>
                    <span>
                      {formatUsd(stage === 'confirmed' && confirmedOrder ? confirmedOrder.total_cents : subtotalCents)}
                    </span>
                  </div>
                </div>
              </div>

              <div className="rounded-3xl border border-zinc-200 bg-white p-5">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold tracking-wider text-zinc-500 uppercase">
                    Delivery Information
                  </h3>
                  {stage === 'select_method' && (
                    <button
                      type="button"
                      onClick={onBackToDelivery}
                      className="inline-flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-900"
                    >
                      <ArrowLeft className="h-3 w-3" /> Edit
                    </button>
                  )}
                </div>
                <div className="mt-3 space-y-1 text-xs text-zinc-600">
                  <p className="font-medium text-zinc-900">{customer.customerName}</p>
                  <p>{customer.customerEmail}</p>
                  <p>{customer.shippingCity}</p>
                </div>
              </div>

              <div className="flex items-center gap-2 rounded-2xl border border-zinc-200 bg-white px-4 py-3 text-[11px] text-zinc-500">
                <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
                <span>Orders are created only after payment simulation succeeds (or COD confirmation).</span>
              </div>
            </aside>
          </div>
        </div>
      </div>
    </div>
  );
}
