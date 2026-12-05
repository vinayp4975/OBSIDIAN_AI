import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Minus,
  Package,
  Plus,
  RefreshCw,
  Search,
  ShoppingBag,
  Trash2,
  X,
} from 'lucide-react';
import { PaymentCheckoutModal } from './payment/PaymentCheckoutModal';
import { PaymentHistoryView } from './payment/PaymentHistoryView';
import { clearPaymentHistory, loadPaymentHistory } from './payment/historyStorage';
import type { CreatedOrderResult, PaymentTransaction } from './payment/types';
import { validateCustomerDetails } from './payment/validation';

interface Product {
  id: string;
  sku: string;
  slug: string;
  name: string;
  category: string;
  price_cents: number;
  stock_quantity: number;
  tagline: string;
  description: string;
  accent_color: string;
  is_featured: boolean;
  is_demo_data: boolean;
}

interface CartItem {
  product: Product;
  quantity: number;
}

interface OrderRecord {
  id: string;
  order_reference: string;
  customer_name: string;
  shipping_city: string;
  status: string;
  total_cents: number;
  created_at: string;
  processed_at: string | null;
  items: { product_name: string; quantity: number; unit_price_cents: number }[];
}

interface StoreStatus {
  storefront_unavailable: boolean;
  api_unavailable: boolean;
  db_unavailable: boolean;
  worker_unavailable: boolean;
  degraded: boolean;
}

const CATEGORIES = ['All', 'Electronics', 'Desk accessories', 'Lifestyle accessories', 'Home products'];

const USD_TO_INR_RATE = 84;

function formatUsd(cents: number): string {
  const inr = Math.round((cents / 100) * USD_TO_INR_RATE);
  return `₹${inr.toLocaleString('en-IN')}`;
}

function ProductIllustration({ category, accent }: { category: string; accent: string }) {
  return (
    <div
      className="flex h-44 w-full items-center justify-center rounded-2xl border border-zinc-200/80 bg-gradient-to-br from-zinc-100 via-white to-zinc-100"
      aria-hidden="true"
    >
      <div
        className="flex h-20 w-20 items-center justify-center rounded-2xl shadow-sm transition-transform duration-300 group-hover:scale-105"
        style={{ backgroundColor: accent }}
      >
        <span className="text-xs font-semibold tracking-widest text-white uppercase">
          {category.slice(0, 4)}
        </span>
      </div>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<'store' | 'orders' | 'payments'>('store');
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
  const [detailQty, setDetailQty] = useState(1);

  const [cart, setCart] = useState<CartItem[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);

  const [customerName, setCustomerName] = useState('Alex Rivera (Demo)');
  const [customerEmail, setCustomerEmail] = useState('alex.demo@novastore.example');
  const [shippingCity, setShippingCity] = useState('San Francisco');
  const [orderSubmitting] = useState(false);
  const [orderConfirmation, setOrderConfirmation] = useState<string | null>(null);
  const [paymentModalOpen, setPaymentModalOpen] = useState(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(null);
  const [paymentHistory, setPaymentHistory] = useState<PaymentTransaction[]>(() => loadPaymentHistory());

  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [storeStatus, setStoreStatus] = useState<StoreStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [latencyWarning, setLatencyWarning] = useState(false);

  const fetchStoreData = useCallback(async () => {
    setLoading(true);
    const start = performance.now();
    try {
      const statusResp = await fetch('/api/store-status');
      if (statusResp.ok) {
        const st: StoreStatus = await statusResp.json();
        setStoreStatus(st);
        if (st.storefront_unavailable) {
          setApiError('NOVA Storefront is currently unavailable (503 Service Unavailable).');
          setProducts([]);
          setLoading(false);
          return;
        }
      }

      const params = new URLSearchParams();
      if (selectedCategory !== 'All') params.set('category', selectedCategory);
      if (searchQuery.trim()) params.set('q', searchQuery.trim());

      const resp = await fetch(`/api/products?${params.toString()}`);
      const elapsed = performance.now() - start;
      setLatencyWarning(elapsed > 1200);

      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        const detail = errBody?.detail?.message || `Application API error (HTTP ${resp.status})`;
        setApiError(detail);
        setProducts([]);
      } else {
        const data = await resp.json();
        setProducts(data.items ?? []);
        setApiError(null);
      }
    } catch {
      setApiError('Unable to reach NOVA Application API. Please try again shortly.');
      setProducts([]);
    } finally {
      setLoading(false);
    }
  }, [selectedCategory, searchQuery]);

  const fetchOrders = useCallback(async () => {
    try {
      const resp = await fetch('/api/orders');
      if (resp.ok) {
        const data = await resp.json();
        setOrders(data.items ?? []);
        setApiError(null);
      } else {
        const errBody = await resp.json().catch(() => ({}));
        setApiError(errBody?.detail?.message || `Unable to load orders (HTTP ${resp.status})`);
      }
    } catch {
      setApiError('Unable to reach NOVA Application API for orders.');
    }
  }, []);

  useEffect(() => {
    void fetchStoreData();
  }, [fetchStoreData]);

  useEffect(() => {
    if (view === 'orders') {
      void fetchOrders();
      const id = window.setInterval(() => {
        void fetchOrders();
      }, 4000);
      return () => window.clearInterval(id);
    }
  }, [view, fetchOrders]);

  const cartCount = useMemo(() => cart.reduce((acc, item) => acc + item.quantity, 0), [cart]);
  const cartSubtotal = useMemo(
    () => cart.reduce((acc, item) => acc + item.product.price_cents * item.quantity, 0),
    [cart]
  );

  const addToCart = (product: Product, quantity: number) => {
    setCart((prev) => {
      const existing = prev.find((i) => i.product.id === product.id);
      if (existing) {
        return prev.map((i) =>
          i.product.id === product.id
            ? { ...i, quantity: Math.min(product.stock_quantity, i.quantity + quantity) }
            : i
        );
      }
      return [...prev, { product, quantity: Math.min(product.stock_quantity, quantity) }];
    });
    setCartOpen(true);
  };

  const updateCartQty = (productId: string, delta: number) => {
    setCart((prev) =>
      prev
        .map((i) => (i.product.id === productId ? { ...i, quantity: i.quantity + delta } : i))
        .filter((i) => i.quantity > 0)
    );
  };

  const handleCheckoutSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (cart.length === 0) return;
    const validation = validateCustomerDetails({
      customerName,
      customerEmail,
      shippingCity,
    });
    if (!validation.valid) {
      const firstError = Object.values(validation.errors)[0] || 'Please enter valid delivery details.';
      setDeliveryError(firstError);
      return;
    }
    setDeliveryError(null);
    setPaymentModalOpen(true);
  };

  const placeOrderViaApi = async (): Promise<CreatedOrderResult> => {
    const resp = await fetch('/api/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customer_name: customerName,
        customer_email: customerEmail,
        shipping_city: shippingCity,
        items: cart.map((c) => ({ product_id: c.product.id, quantity: c.quantity })),
      }),
    });
    if (!resp.ok) {
      const errBody = await resp.json().catch(() => ({}));
      const message = errBody?.detail?.message || errBody?.detail || `Order failed (HTTP ${resp.status})`;
      setApiError(message);
      throw new Error(message);
    }
    setApiError(null);
    return (await resp.json()) as CreatedOrderResult;
  };

  const handleOrderConfirmed = (created: CreatedOrderResult, txn: PaymentTransaction) => {
    setOrderConfirmation(`${created.order_reference} (Payment ${txn.transactionId})`);
    setCart([]);
    setCheckoutOpen(false);
    setCartOpen(false);
    void fetchOrders();
    void fetchStoreData();
  };

  const featuredProducts = useMemo(() => products.filter((p) => p.is_featured).slice(0, 4), [products]);

  if (storeStatus?.storefront_unavailable) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-neutral-50 px-6 text-center">
        <div className="max-w-md rounded-3xl border border-zinc-200 bg-white p-10 shadow-sm">
          <AlertTriangle className="mx-auto mb-4 h-10 w-10 text-rose-600" />
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">NOVA STORE Temporarily Unavailable</h1>
          <p className="mt-3 text-sm leading-relaxed text-zinc-600">
            The storefront web tier is currently returning HTTP 503. Please retry in a few moments.
          </p>
          <button
            type="button"
            onClick={() => void fetchStoreData()}
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800"
          >
            <RefreshCw className="h-4 w-4" /> Retry Connection
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-neutral-50 text-zinc-900">
      {/* Top Demonstration Notice */}
      <div className="flex items-center justify-center gap-3 border-b border-zinc-200 bg-zinc-900 px-4 py-1.5 text-center text-xs text-zinc-300">
        <span>NOVA STORE Independent Customer Application · Demonstration Catalogue &amp; Synthetic Test Orders Only (No Real Payments)</span>
        <a
          href="/controlpanel"
          className="text-[11px] text-zinc-500 underline-offset-2 transition hover:text-zinc-300 hover:underline"
        >
          Operator Console
        </a>
      </div>

      {/* Navigation */}
      <header className="sticky top-0 z-30 border-b border-zinc-200/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-8">
            <button
              type="button"
              onClick={() => {
                setView('store');
                setSelectedProduct(null);
              }}
              className="text-lg font-semibold tracking-tight text-zinc-900"
            >
              NOVA <span className="font-normal text-zinc-400">STORE</span>
            </button>
            <nav className="flex items-center gap-6 text-sm font-medium">
              <button
                type="button"
                onClick={() => {
                  setView('store');
                  setSelectedProduct(null);
                }}
                className={view === 'store' ? 'text-zinc-900' : 'text-zinc-500 hover:text-zinc-900'}
              >
                Storefront
              </button>
              <button
                type="button"
                onClick={() => setView('orders')}
                className={view === 'orders' ? 'text-zinc-900' : 'text-zinc-500 hover:text-zinc-900'}
              >
                Demo Orders
              </button>
              <button
                type="button"
                onClick={() => setView('payments')}
                className={view === 'payments' ? 'text-zinc-900' : 'text-zinc-500 hover:text-zinc-900'}
              >
                Payment History
              </button>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {latencyWarning && (
              <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800">
                Slow API response detected
              </span>
            )}
            <button
              type="button"
              onClick={() => setCartOpen(true)}
              className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-4 py-2 text-sm font-medium text-zinc-900 transition hover:border-zinc-300"
            >
              <ShoppingBag className="h-4 w-4" />
              <span>Bag ({cartCount})</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">
        {apiError && (
          <div className="mb-8 flex items-start justify-between gap-4 rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-900">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
              <div>
                <p className="font-semibold">Application Service Error</p>
                <p className="mt-0.5 text-rose-700">{apiError}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void (view === 'store' ? fetchStoreData() : fetchOrders())}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Retry
            </button>
          </div>
        )}

        {orderConfirmation && (
          <div className="mb-8 flex items-center justify-between rounded-2xl border border-emerald-200 bg-emerald-50 px-5 py-4 text-sm text-emerald-900">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              <span>
                Demo order <strong>{orderConfirmation}</strong> created and queued for background worker processing.
              </span>
            </div>
            <button type="button" onClick={() => setOrderConfirmation(null)} className="text-emerald-700">
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {view === 'payments' ? (
          <PaymentHistoryView
            transactions={paymentHistory}
            onClearHistory={() => setPaymentHistory(clearPaymentHistory())}
          />
        ) : view === 'orders' ? (
          <section>
            <div className="mb-6 flex items-center justify-between">
              <div>
                <h1 className="text-2xl font-semibold tracking-tight">Demo Orders</h1>
                <p className="mt-1 text-sm text-zinc-500">
                  Persisted in isolated <code className="text-xs">nova_store</code> PostgreSQL and processed asynchronously by NOVA Worker.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void fetchOrders()}
                className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </button>
            </div>

            {orders.length === 0 ? (
              <div className="rounded-3xl border border-zinc-200 bg-white p-12 text-center text-sm text-zinc-500">
                No demo orders placed yet. Add items from the Storefront to test order processing.
              </div>
            ) : (
              <div className="space-y-4">
                {orders.map((order) => (
                  <div key={order.id} className="rounded-2xl border border-zinc-200 bg-white p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                      <div>
                        <div className="flex items-center gap-3">
                          <span className="font-mono text-sm font-semibold">{order.order_reference}</span>
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                              order.status === 'processed'
                                ? 'bg-emerald-50 text-emerald-700'
                                : 'bg-amber-50 text-amber-700'
                            }`}
                          >
                            {order.status === 'processed' ? (
                              <CheckCircle2 className="h-3 w-3" />
                            ) : (
                              <Clock className="h-3 w-3" />
                            )}
                            {order.status}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-zinc-500">
                          {order.customer_name} · {order.shipping_city} · Placed {new Date(order.created_at).toLocaleString()}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="text-base font-semibold">{formatUsd(order.total_cents)}</p>
                        <p className="text-xs text-zinc-400">Demo total</p>
                      </div>
                    </div>
                    <div className="mt-4 border-t border-zinc-100 pt-3 text-xs text-zinc-600">
                      {order.items.map((it, idx) => (
                        <span key={idx} className="mr-4 inline-block">
                          {it.quantity}× {it.product_name} ({formatUsd(it.unit_price_cents)})
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        ) : selectedProduct ? (
          <section>
            <button
              type="button"
              onClick={() => {
                setSelectedProduct(null);
                setDetailQty(1);
              }}
              className="mb-6 inline-flex items-center gap-2 text-sm font-medium text-zinc-500 hover:text-zinc-900"
            >
              <ArrowLeft className="h-4 w-4" /> Back to Catalogue
            </button>

            <div className="grid gap-10 rounded-3xl border border-zinc-200 bg-white p-8 md:grid-cols-2">
              <ProductIllustration category={selectedProduct.category} accent={selectedProduct.accent_color} />
              <div className="flex flex-col justify-between">
                <div>
                  <span className="text-xs font-medium tracking-wider text-zinc-400 uppercase">
                    {selectedProduct.category} · {selectedProduct.sku}
                  </span>
                  <h1 className="mt-2 text-3xl font-semibold tracking-tight">{selectedProduct.name}</h1>
                  <p className="mt-2 text-base text-zinc-500">{selectedProduct.tagline}</p>
                  <p className="mt-5 text-2xl font-semibold">{formatUsd(selectedProduct.price_cents)}</p>
                  <p className="mt-4 text-sm leading-relaxed text-zinc-600">{selectedProduct.description}</p>
                  <p className="mt-4 text-xs font-medium text-zinc-500">
                    {selectedProduct.stock_quantity > 0
                      ? `${selectedProduct.stock_quantity} units available in demo inventory`
                      : 'Out of stock'}
                  </p>
                </div>

                <div className="mt-8 flex items-center gap-4">
                  <div className="flex items-center rounded-full border border-zinc-200 px-3 py-1.5">
                    <button
                      type="button"
                      onClick={() => setDetailQty((q) => Math.max(1, q - 1))}
                      className="p-1 text-zinc-500 hover:text-zinc-900"
                    >
                      <Minus className="h-4 w-4" />
                    </button>
                    <span className="w-8 text-center text-sm font-medium">{detailQty}</span>
                    <button
                      type="button"
                      onClick={() => setDetailQty((q) => Math.min(selectedProduct.stock_quantity, q + 1))}
                      className="p-1 text-zinc-500 hover:text-zinc-900"
                    >
                      <Plus className="h-4 w-4" />
                    </button>
                  </div>
                  <button
                    type="button"
                    disabled={selectedProduct.stock_quantity === 0}
                    onClick={() => addToCart(selectedProduct, detailQty)}
                    className="flex-1 rounded-full bg-zinc-900 px-6 py-3 text-sm font-medium text-white transition hover:bg-zinc-800 disabled:opacity-40"
                  >
                    Add to Bag
                  </button>
                </div>
              </div>
            </div>
          </section>
        ) : (
          <>
            {/* Minimalist Hero */}
            <section className="mb-12 rounded-3xl border border-zinc-200 bg-white px-8 py-12 md:px-12">
              <p className="text-xs font-semibold tracking-widest text-zinc-400 uppercase">NOVA STUDIO SERIES</p>
              <h1 className="mt-3 max-w-2xl text-4xl font-semibold tracking-tight text-zinc-900">
                Thoughtful hardware & workspace essentials.
              </h1>
              <p className="mt-3 max-w-xl text-base text-zinc-500">
                Independent demonstration e-commerce storefront backed by isolated PostgreSQL storage and asynchronous order processing.
              </p>
            </section>

            {/* Featured Strip */}
            {featuredProducts.length > 0 && selectedCategory === 'All' && !searchQuery.trim() && (
              <section className="mb-12">
                <h2 className="mb-4 text-sm font-semibold tracking-wider text-zinc-500 uppercase">Featured</h2>
                <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                  {featuredProducts.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelectedProduct(p)}
                      className="group rounded-2xl border border-zinc-200 bg-white p-4 text-left transition hover:border-zinc-300 hover:shadow-sm"
                    >
                      <ProductIllustration category={p.category} accent={p.accent_color} />
                      <p className="mt-3 text-sm font-semibold text-zinc-900">{p.name}</p>
                      <p className="mt-1 text-xs text-zinc-500">{formatUsd(p.price_cents)}</p>
                    </button>
                  ))}
                </div>
              </section>
            )}

            {/* Search & Category Filter */}
            <section className="mb-6 flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-2">
                {CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedCategory(cat)}
                    className={`rounded-full px-4 py-1.5 text-xs font-medium transition ${
                      selectedCategory === cat
                        ? 'bg-zinc-900 text-white'
                        : 'border border-zinc-200 bg-white text-zinc-600 hover:border-zinc-300'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
              <div className="relative w-full sm:w-64">
                <Search className="pointer-events-none absolute top-2.5 left-3.5 h-4 w-4 text-zinc-400" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search products..."
                  className="w-full rounded-full border border-zinc-200 bg-white py-2 pr-4 pl-9 text-sm outline-none focus:border-zinc-400"
                />
              </div>
            </section>

            {/* Product Catalogue Grid */}
            {loading ? (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-72 animate-pulse rounded-2xl border border-zinc-200 bg-white p-4" />
                ))}
              </div>
            ) : products.length === 0 ? (
              <div className="rounded-3xl border border-zinc-200 bg-white p-12 text-center text-sm text-zinc-500">
                <Package className="mx-auto mb-3 h-8 w-8 text-zinc-300" />
                {apiError ? 'Product catalogue unavailable due to service error.' : 'No products match your filter.'}
              </div>
            ) : (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
                {products.map((product) => (
                  <div
                    key={product.id}
                    className="group flex flex-col justify-between rounded-2xl border border-zinc-200 bg-white p-4 transition hover:border-zinc-300 hover:shadow-sm"
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedProduct(product)}
                      className="text-left"
                    >
                      <ProductIllustration category={product.category} accent={product.accent_color} />
                      <p className="mt-3 text-xs text-zinc-400">{product.category}</p>
                      <h3 className="mt-0.5 text-sm font-semibold text-zinc-900">{product.name}</h3>
                      <p className="mt-1 line-clamp-2 text-xs text-zinc-500">{product.tagline}</p>
                    </button>
                    <div className="mt-4 flex items-center justify-between border-t border-zinc-100 pt-3">
                      <span className="text-sm font-semibold">{formatUsd(product.price_cents)}</span>
                      <button
                        type="button"
                        disabled={product.stock_quantity === 0}
                        onClick={() => addToCart(product, 1)}
                        className="rounded-full bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
                      >
                        Add
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </main>

      {/* Shopping Bag Drawer */}
      {cartOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-xs">
          <div className="flex h-full w-full max-w-md flex-col bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-4">
              <h2 className="text-lg font-semibold">Your Bag</h2>
              <button type="button" onClick={() => setCartOpen(false)} className="text-zinc-400 hover:text-zinc-900">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto py-4">
              {cart.length === 0 ? (
                <p className="py-12 text-center text-sm text-zinc-500">Your bag is empty.</p>
              ) : checkoutOpen ? (
                <form id="demo-checkout-form" onSubmit={handleCheckoutSubmit} className="space-y-4">
                  <div className="rounded-xl bg-zinc-50 p-3 text-xs text-zinc-600">
                    Demo checkout only. No real payment or shipping occurs.
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-zinc-600">Demo Customer Name</label>
                    <input
                      required
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-zinc-200 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-zinc-600">Demo Email</label>
                    <input
                      required
                      type="email"
                      value={customerEmail}
                      onChange={(e) => setCustomerEmail(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-zinc-200 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-zinc-600">Demo City</label>
                    <input
                      required
                      value={shippingCity}
                      onChange={(e) => setShippingCity(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-zinc-200 px-3 py-2 text-sm"
                    />
                  </div>
                  {deliveryError && (
                    <p className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                      {deliveryError}
                    </p>
                  )}
                </form>
              ) : (
                <div className="space-y-4">
                  {cart.map((item) => (
                    <div key={item.product.id} className="flex items-center justify-between gap-4 border-b border-zinc-100 pb-4">
                      <div>
                        <p className="text-sm font-medium">{item.product.name}</p>
                        <p className="text-xs text-zinc-500">{formatUsd(item.product.price_cents)}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => updateCartQty(item.product.id, -1)}
                          className="rounded-full border border-zinc-200 p-1 text-zinc-600"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="w-6 text-center text-xs font-medium">{item.quantity}</span>
                        <button
                          type="button"
                          onClick={() => updateCartQty(item.product.id, 1)}
                          className="rounded-full border border-zinc-200 p-1 text-zinc-600"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => updateCartQty(item.product.id, -item.quantity)}
                          className="ml-1 text-zinc-400 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {cart.length > 0 && (
              <div className="border-t border-zinc-100 pt-4">
                <div className="mb-4 flex items-center justify-between text-sm">
                  <span className="text-zinc-500">Demo Subtotal</span>
                  <span className="font-semibold">{formatUsd(cartSubtotal)}</span>
                </div>
                {checkoutOpen ? (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setCheckoutOpen(false)}
                      className="rounded-full border border-zinc-200 px-4 py-2.5 text-sm font-medium"
                    >
                      Back
                    </button>
                    <button
                      type="submit"
                      form="demo-checkout-form"
                      disabled={orderSubmitting}
                      className="flex-1 rounded-full bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                    >
                      Continue to Payment
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setCheckoutOpen(true)}
                    className="w-full rounded-full bg-zinc-900 px-5 py-3 text-sm font-medium text-white hover:bg-zinc-800"
                  >
                    Proceed to Demo Checkout
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <PaymentCheckoutModal
        isOpen={paymentModalOpen}
        items={cart.map((c) => ({
          productId: c.product.id,
          name: c.product.name,
          priceCents: c.product.price_cents,
          quantity: c.quantity,
        }))}
        subtotalCents={cartSubtotal}
        customer={{ customerName, customerEmail, shippingCity }}
        onBackToDelivery={() => setPaymentModalOpen(false)}
        onClose={() => setPaymentModalOpen(false)}
        onPlaceOrder={placeOrderViaApi}
        onTransactionRecorded={() => setPaymentHistory(loadPaymentHistory())}
        onOrderConfirmed={handleOrderConfirmed}
        onViewOrders={() => {
          setPaymentModalOpen(false);
          setView('orders');
        }}
        onViewPaymentHistory={() => {
          setPaymentModalOpen(false);
          setView('payments');
        }}
      />
    </div>
  );
}
