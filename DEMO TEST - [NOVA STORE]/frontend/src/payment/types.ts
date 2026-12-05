export type PaymentMethodKey = 'upi' | 'card' | 'net_banking' | 'cod';

export type PaymentMethodLabel =
  | 'UPI'
  | 'Debit/Credit Card'
  | 'Net Banking'
  | 'Cash on Delivery';

export type PaymentStatus =
  | 'success'
  | 'failed'
  | 'pending'
  | 'cancelled'
  | 'pending_cod';

export type SimulationOutcomeOverride = 'auto' | 'success' | 'failed' | 'pending';

export interface CheckoutProductItem {
  productId: string;
  name: string;
  priceCents: number;
  quantity: number;
}

export interface CustomerDetails {
  customerName: string;
  customerEmail: string;
  shippingCity: string;
}

export interface CreatedOrderResult {
  id: string;
  order_reference: string;
  status: string;
  total_cents: number;
  created_at: string;
}

export interface PaymentTransaction {
  transactionId: string;
  paymentMethod: PaymentMethodLabel;
  methodKey: PaymentMethodKey;
  methodSummary: string;
  amountCents: number;
  status: PaymentStatus;
  statusLabel: string;
  timestamp: string;
  orderId: string | null;
  orderRecordId: string | null;
  customerName: string;
  customerEmail: string;
  shippingCity: string;
  itemsSummary: { productName: string; quantity: number; unitPriceCents: number }[];
  failureReason?: string;
  isSimulated: true;
}
