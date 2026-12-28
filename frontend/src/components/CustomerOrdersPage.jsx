import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, downloadAuthenticatedPdf } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";
import "../styles/storefront.css";
import { startRazorpayPaymentForOrder } from "../utils/razorpay";
import PrintableDocumentModal from "./PrintableDocumentModal";

const PAGE_SIZE = 10;

const HOME_DELIVERY_STEPS = [
  { key: "placed", label: "Order Placed" },
  { key: "confirmed", label: "Order Confirmed" },
  { key: "processing", label: "Processing" },
  { key: "packed", label: "Packed" },
  { key: "shipped", label: "Shipped" },
  { key: "out_for_delivery", label: "Out for Delivery" },
  { key: "delivered", label: "Delivered" },
];

const STORE_PICKUP_STEPS = [
  { key: "placed", label: "Order Placed" },
  { key: "confirmed", label: "Order Confirmed" },
  { key: "processing", label: "Processing" },
  { key: "packed", label: "Ready for Pickup" },
  { key: "delivered", label: "Picked Up / Completed" },
];

function parseAddressSnapshot(raw) {
  if (!raw) return null;
  if (typeof raw === "object") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function getOrderStatusLabel(status, fulfillmentType) {
  if (status === "placed") return "Order Placed";
  if (status === "confirmed") return "Order Confirmed";
  if (status === "processing") return "Processing";
  if (status === "packed") {
    return fulfillmentType === "store_pickup" ? "Ready for Pickup" : "Packed";
  }
  if (status === "shipped") return "Shipped";
  if (status === "out_for_delivery") return "Out for Delivery";
  if (status === "delivered") {
    return fulfillmentType === "store_pickup" ? "Picked Up / Completed" : "Delivered";
  }
  if (status === "cancelled") return "Cancelled";
  return status;
}

function getOrderBadgeClass(status) {
  if (status === "delivered") return "badge badge-ok";
  if (status === "cancelled") return "badge badge-err";
  if (status === "placed" || status === "out_for_delivery" || status === "packed") {
    return "badge badge-warn";
  }
  return "badge badge-muted";
}

function getPaymentStatusLabel(paymentMethod, paymentStatus) {
  if (paymentMethod === "COD") {
    if (paymentStatus === "paid") return "Collected";
    if (paymentStatus === "failed") return "Collection Failed";
    return "Pending Collection";
  }
  if (paymentStatus === "paid") return "Paid";
  if (paymentStatus === "failed") return "Failed";
  if (paymentStatus === "refund_pending") return "Refund Pending";
  if (paymentStatus === "refund_processing") return "Refund Processing";
  if (paymentStatus === "refunded") return "Refunded";
  if (paymentStatus === "refund_failed") return "Refund Failed";
  return "Pending";
}

function getPaymentBadgeClass(paymentStatus) {
  if (paymentStatus === "paid" || paymentStatus === "refunded") return "badge badge-ok";
  if (paymentStatus === "failed" || paymentStatus === "refund_failed") return "badge badge-err";
  if (paymentStatus === "refund_pending" || paymentStatus === "refund_processing") {
    return "badge badge-warn";
  }
  return "badge badge-muted";
}

export default function CustomerOrdersPage({ navigate }) {
  const { user, loading: authLoading, logout } = useAuth();
  const { t, formatCurrency } = useLanguage();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filterTab, setFilterTab] = useState("all"); // all | active | completed | cancelled
  const [page, setPage] = useState(1);

  const [selectedOrder, setSelectedOrder] = useState(null);
  const [invoiceDoc, setInvoiceDoc] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");

  // Cancel confirmation
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelling, setCancelling] = useState(false);

  // Payment retry lock
  const [retryingPayment, setRetryingPayment] = useState(false);

  const loadOrders = useCallback(async () => {
    if (!user) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest("/api/orders");
      setOrders(res.orders || []);
    } catch (err) {
      setError(err.message || "Failed to load your orders.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (!authLoading) {
      loadOrders();
    }
  }, [authLoading, loadOrders]);

  async function openOrderDetails(orderId) {
    setLoadingDetail(true);
    setActionError("");
    setActionSuccess("");
    setConfirmCancel(false);
    setCancelReason("");
    try {
      const res = await apiRequest(`/api/orders/${orderId}`);
      setSelectedOrder(res.order || null);
    } catch (err) {
      setActionError(err.message || "Unable to load order details.");
    } finally {
      setLoadingDetail(false);
    }
  }

  async function handleCancelOrder(e) {
    e.preventDefault();
    if (!selectedOrder || cancelling) return;
    setCancelling(true);
    setActionError("");
    setActionSuccess("");
    try {
      const res = await apiRequest(`/api/orders/${selectedOrder.id}/cancel`, {
        method: "POST",
        body: { reason: cancelReason.trim() || "Cancelled by customer" },
      });
      setSelectedOrder(res.order);
      setConfirmCancel(false);
      setCancelReason("");
      setActionSuccess(
        res.order?.payment_status === "refund_pending"
          ? `Order ${selectedOrder.order_number} cancelled. Your paid amount is marked refund_pending until gateway confirmation.`
          : `Order ${selectedOrder.order_number} has been cancelled.`
      );
      await loadOrders();
    } catch (err) {
      setActionError(err.message || "Could not cancel this order.");
    } finally {
      setCancelling(false);
    }
  }

  async function handleRetryPayment(order) {
    if (!order || retryingPayment) return;
    setRetryingPayment(true);
    setActionError("");
    setActionSuccess("");
    try {
      await startRazorpayPaymentForOrder({
        order,
        user,
        apiRequest,
        onVerified: async (verifiedOrder) => {
          setSelectedOrder(verifiedOrder);
          setActionSuccess(`Payment verified for order ${verifiedOrder.order_number}.`);
          setRetryingPayment(false);
          await loadOrders();
        },
        onFailed: async (msg, updatedOrder) => {
          if (updatedOrder) {
            setSelectedOrder(updatedOrder);
          }
          setActionError(msg);
          setRetryingPayment(false);
          await loadOrders();
        },
      });
    } catch (err) {
      setActionError(err.message || "Unable to start Razorpay payment.");
      setRetryingPayment(false);
    }
  }

  const filteredOrders = useMemo(() => {
    return orders.filter((o) => {
      if (filterTab === "active") {
        return ["placed", "confirmed", "processing", "packed", "shipped", "out_for_delivery"].includes(
          o.order_status
        );
      }
      if (filterTab === "completed") return o.order_status === "delivered";
      if (filterTab === "cancelled") return o.order_status === "cancelled";
      return true;
    });
  }, [orders, filterTab]);

  const totalPages = Math.max(1, Math.ceil(filteredOrders.length / PAGE_SIZE));
  const pagedOrders = useMemo(() => {
    const safe = Math.min(page, totalPages);
    const start = (safe - 1) * PAGE_SIZE;
    return filteredOrders.slice(start, start + PAGE_SIZE);
  }, [filteredOrders, page, totalPages]);

  const timelineSteps = useMemo(() => {
    if (!selectedOrder) return [];
    const steps =
      selectedOrder.fulfillment_type === "store_pickup"
        ? STORE_PICKUP_STEPS
        : HOME_DELIVERY_STEPS;
    const statusOrder = steps.map((s) => s.key);
    const currentIdx = statusOrder.indexOf(selectedOrder.order_status);
    const isCancelled = selectedOrder.order_status === "cancelled";

    return steps.map((step, idx) => ({
      ...step,
      reached: !isCancelled && currentIdx >= idx,
      current: !isCancelled && currentIdx === idx,
    }));
  }, [selectedOrder]);

  const parsedAddress = useMemo(
    () => parseAddressSnapshot(selectedOrder?.address_snapshot),
    [selectedOrder]
  );

  return (
    <div className="store-shell">
      <header className="store-header">
        <div className="store-brand">
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <strong>{t("common:storeName")}</strong>
            <span className="store-sub">{t("common:storeLocation")} · {t("orders_account:myOrdersTitle")}</span>
          </div>
        </div>

        <div className="store-actions">
          <LanguageSwitcher />
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>
            ← {t("orders_account:storefront")}
          </button>
          {user && (
            <>
              <span className="user-pill">{user.name}</span>
              {user.role === "admin" && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => navigate("/admin/orders")}
                >
                  {t("common:adminPanel")}
                </button>
              )}
              <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>
                {t("common:logout")}
              </button>
            </>
          )}
        </div>
      </header>

      <main className="store-main">
        {authLoading ? (
          <div className="state-box">{t("common:loading")}</div>
        ) : !user ? (
          <div className="panel" style={{ maxWidth: 520, margin: "24px auto", textAlign: "center" }}>
            <h2>{t("orders_account:myOrdersTitle")}</h2>
            <p className="muted-text" style={{ marginBottom: 14 }}>
              {t("orders_account:signInAccount")}
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/login", { redirectTo: "/orders" })}
            >
              {t("common:signInRegister")}
            </button>
          </div>
        ) : (
          <>
            <div className="store-section-head">
              <h1>{t("orders_account:myOrdersTitle")}</h1>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={loadOrders}
                disabled={loading}
              >
                {loading ? t("orders_account:refreshing") : t("orders_account:refresh")}
              </button>
            </div>

            {error && (
              <div className="alert alert-error" role="alert">
                {error}
              </div>
            )}
            {actionError && (
              <div className="alert alert-error" role="alert">
                {actionError}
              </div>
            )}
            {actionSuccess && (
              <div className="alert alert-success" role="status">
                {actionSuccess}
              </div>
            )}

            <div className="tab-bar" role="tablist" aria-label={t("orders_account:myOrdersTitle")}>
              {[
                { id: "all", label: t("orders_account:allOrdersTab") },
                { id: "active", label: t("orders_account:activeTab") },
                { id: "completed", label: t("orders_account:completedTab") },
                { id: "cancelled", label: t("orders_account:cancelledTab") },
              ].map((tabItem) => (
                <button
                  key={tabItem.id}
                  type="button"
                  role="tab"
                  aria-selected={filterTab === tabItem.id}
                  className={`tab-btn ${filterTab === tabItem.id ? "is-active" : ""}`}
                  onClick={() => {
                    setFilterTab(tabItem.id);
                    setPage(1);
                  }}
                >
                  {tabItem.label}
                </button>
              ))}
            </div>

            {loading ? (
              <div className="state-box">{t("common:loading")}</div>
            ) : pagedOrders.length === 0 ? (
              <div className="state-box">
                {t("orders_account:noOrdersInView")}{" "}
                <button
                  type="button"
                  className="btn-link"
                  onClick={() => navigate("/")}
                >
                  {t("orders_account:browseGroceries")}
                </button>
              </div>
            ) : (
              <>
                <div className="orders-card-list">
                  {pagedOrders.map((ord) => (
                    <article key={ord.id} className="panel customer-order-card">
                      <div className="cart-item-top">
                        <div>
                          <strong>{ord.order_number}</strong>
                          <div className="muted-text">
                            Placed: {ord.created_at} ·{" "}
                            {ord.fulfillment_type === "store_pickup"
                              ? "Store Pickup"
                              : "Home Delivery"}
                          </div>
                        </div>
                        <strong>{formatCurrency(ord.total)}</strong>
                      </div>

                      <div className="cart-item-controls" style={{ marginTop: 10 }}>
                        <div className="btn-row">
                          <span className={getOrderBadgeClass(ord.order_status)}>
                            {getOrderStatusLabel(ord.order_status, ord.fulfillment_type)}
                          </span>
                          <span className={getPaymentBadgeClass(ord.payment_status)}>
                            {ord.payment_method}:{" "}
                            {getPaymentStatusLabel(ord.payment_method, ord.payment_status)}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => openOrderDetails(ord.id)}
                        >
                          {t("orders_account:viewDetails")}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>

                {totalPages > 1 && (
                  <div className="pagination-row">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </button>
                    <span>
                      Page {page} of {totalPages}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    >
                      Next
                    </button>
                  </div>
                )}
              </>
            )}

            {/* Order Detail Section */}
            {loadingDetail ? (
              <div className="panel" style={{ marginTop: 18 }}>
                <div className="empty-state">Loading order details...</div>
              </div>
            ) : (
              selectedOrder && (
                <section className="panel" style={{ marginTop: 18 }} aria-label="Order Details">
                  <div className="panel-head">
                    <div>
                      <h2>Order {selectedOrder.order_number}</h2>
                      <p className="muted-text">
                        Placed: {selectedOrder.created_at} ·{" "}
                        {selectedOrder.fulfillment_type === "store_pickup"
                          ? "Store Pickup"
                          : "Home Delivery"}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setSelectedOrder(null)}
                    >
                      {t("orders_account:closeDetails")}
                    </button>
                  </div>

                  {/* Lifecycle Timeline */}
                  <div className="timeline-strip" aria-label="Order progress timeline">
                    {selectedOrder.order_status === "cancelled" ? (
                      <div className="alert alert-error">This order was cancelled.</div>
                    ) : (
                      timelineSteps.map((step) => (
                        <div
                          key={step.key}
                          className={`timeline-step ${step.reached ? "is-reached" : ""} ${
                            step.current ? "is-current" : ""
                          }`}
                        >
                          <span className="timeline-dot" aria-hidden="true" />
                          <span>{step.label}</span>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="order-detail-grid">
                    <div className="order-detail-card">
                      <h3>Fulfillment Details</h3>
                      {selectedOrder.fulfillment_type === "store_pickup" ? (
                        <>
                          <p>
                            <strong>Store Pickup Location:</strong>
                          </p>
                          <p>Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110</p>
                          <p className="muted-text">
                            Pickup readiness is confirmed by the store in tracking updates below.
                          </p>
                        </>
                      ) : (
                        <>
                          <p>
                            <strong>Delivery Address:</strong>
                          </p>
                          {parsedAddress ? (
                            <p>
                              {parsedAddress.full_name} ({parsedAddress.phone})
                              <br />
                              {parsedAddress.line1}
                              {parsedAddress.line2 ? `, ${parsedAddress.line2}` : ""}
                              <br />
                              {parsedAddress.city}, {parsedAddress.state} –{" "}
                              {parsedAddress.postal_code}
                            </p>
                          ) : (
                            <p className="muted-text">Address snapshot unavailable.</p>
                          )}
                          <p className="muted-text">
                            Sri Sai Balaji confirms delivery timing after reviewing your order.
                          </p>
                        </>
                      )}
                    </div>

                    <div className="order-detail-card">
                      <h3>Payment &amp; Refund Status</h3>
                      <p>
                        <strong>Method:</strong> {selectedOrder.payment_method}
                      </p>
                      <p>
                        <strong>Status:</strong>{" "}
                        <span className={getPaymentBadgeClass(selectedOrder.payment_status)}>
                          {getPaymentStatusLabel(
                            selectedOrder.payment_method,
                            selectedOrder.payment_status
                          )}
                        </span>
                      </p>

                      {selectedOrder.payment_method === "RAZORPAY" &&
                        selectedOrder.order_status !== "cancelled" &&
                        ["pending", "failed"].includes(selectedOrder.payment_status) && (
                          <div className="action-subsection">
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              disabled={retryingPayment}
                              onClick={() => handleRetryPayment(selectedOrder)}
                            >
                              {retryingPayment ? "Opening Razorpay..." : "Pay Now / Retry Payment"}
                            </button>
                          </div>
                        )}

                      {(selectedOrder.payments || []).length > 0 && (
                        <div className="sub-list">
                          <strong>Payment Attempts:</strong>
                          {selectedOrder.payments.map((p) => (
                            <div key={p.id} className="sub-list-item">
                              {p.provider} · {formatCurrency(p.amount)} · {p.status}
                              {p.provider_payment_id ? ` (${p.provider_payment_id})` : ""}
                              {p.failure_reason ? ` — ${p.failure_reason}` : ""}
                            </div>
                          ))}
                        </div>
                      )}

                      {(selectedOrder.refunds || []).length > 0 && (
                        <div className="sub-list">
                          <strong>Refund Status:</strong>
                          {selectedOrder.refunds.map((r) => (
                            <div key={r.id} className="sub-list-item">
                              {formatCurrency(r.amount)} · {r.status}
                              {r.reason ? ` — ${r.reason}` : ""}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>

                  <h3>Ordered Items (Saved Order Prices)</h3>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Product</th>
                          <th>Variant</th>
                          <th>SKU</th>
                          <th>Qty</th>
                          <th>Unit Price</th>
                          <th>Line Total</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(selectedOrder.items || []).map((it) => (
                          <tr key={it.id}>
                            <td>{it.product_name}</td>
                            <td>{it.variant_label || "Standard"}</td>
                            <td>{it.sku || "—"}</td>
                            <td>{it.quantity}</td>
                            <td>{formatCurrency(it.unit_price)}</td>
                            <td>{formatCurrency(it.line_total)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="order-summary-strip">
                    <span>Subtotal: {formatCurrency(selectedOrder.subtotal)}</span>
                    <span>Delivery: {formatCurrency(selectedOrder.delivery_charge)}</span>
                    <span>Tax: {formatCurrency(selectedOrder.tax)}</span>
                    <span>Discount: {formatCurrency(selectedOrder.discount)}</span>
                    <strong>Total: {formatCurrency(selectedOrder.total)}</strong>
                  </div>

                  {/* Tracking History */}
                  <div className="sub-list" style={{ marginTop: 14 }}>
                    <strong>{t("orders_account:trackingUpdates")}</strong>
                    {(selectedOrder.tracking || []).length === 0 ? (
                      <div className="muted-text">No tracking updates recorded yet.</div>
                    ) : (
                      selectedOrder.tracking.map((tr) => (
                        <div key={tr.id} className="sub-list-item">
                          <strong>
                            {getOrderStatusLabel(tr.status, selectedOrder.fulfillment_type)}
                          </strong>{" "}
                          · {tr.created_at}
                          {tr.location ? ` · ${tr.location}` : ""}
                          {tr.note ? ` — ${tr.note}` : ""}
                        </div>
                      ))
                    )}
                  </div>

                  {/* Customer Cancellation */}
                  <div className="btn-row" style={{ marginTop: 12 }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={async () => {
                        try {
                          const res = await apiRequest(`/api/orders/${selectedOrder.id}/invoice`);
                          const inv = res.invoice;
                          const ord = res.order;
                          setInvoiceDoc({
                            type: "invoice",
                            document_number: inv.invoice_number,
                            created_at: inv.created_at,
                            reference_number: ord.order_number,
                            fulfillment_type: ord.fulfillment_type,
                            payment_method: ord.payment_method,
                            payment_status: ord.payment_status,
                            subtotal: ord.subtotal,
                            discount: ord.discount,
                            delivery_charge: ord.delivery_charge,
                            total: ord.total,
                            items: ord.items || [],
                            header: inv,
                          });
                        } catch (err) {
                          setError(err.message || "Could not load invoice.");
                        }
                      }}
                    >
                      {t("orders_account:viewPrintInvoice")}
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() =>
                        downloadAuthenticatedPdf(
                          `/api/orders/${selectedOrder.id}/invoice/pdf`,
                          `Invoice-${selectedOrder.order_number || selectedOrder.id}.pdf`
                        ).catch((err) => setError(err.message || "Could not download invoice PDF."))
                      }
                    >
                      {t("orders_account:downloadInvoice")}
                    </button>
                    {(selectedOrder.payment_status === "paid" || selectedOrder.payment_status === "refunded") && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={async () => {
                          setError("");
                          try {
                            const rRes = await apiRequest("/api/receipts");
                            const match = (rRes.receipts || []).find((rc) => rc.order_id === selectedOrder.id);
                            if (!match) {
                              setError("No payment/refund receipt found for this order yet.");
                              return;
                            }
                            await downloadAuthenticatedPdf(`/api/receipts/${match.id}/pdf`, `${match.receipt_number}.pdf`);
                          } catch (err) {
                            setError(err.message || "Could not download receipt PDF.");
                          }
                        }}
                      >
                        {t("orders_account:downloadPaymentReceipt")}
                      </button>
                    )}
                  </div>
                  {["placed", "confirmed"].includes(selectedOrder.order_status) && (
                    <div className="action-subsection" style={{ marginTop: 16 }}>
                      {!confirmCancel ? (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setConfirmCancel(true)}
                        >
                          {t("orders_account:cancelOrder")}
                        </button>
                      ) : (
                        <form onSubmit={handleCancelOrder} className="confirm-box">
                          <p>
                            Are you sure you want to cancel order{" "}
                            <strong>{selectedOrder.order_number}</strong>?
                            {selectedOrder.payment_status === "paid" &&
                              " Since this order is paid, it will enter refund_pending status until confirmed."}
                          </p>
                          <input
                            type="text"
                            className="form-control"
                            placeholder="Reason for cancellation (optional)"
                            value={cancelReason}
                            onChange={(e) => setCancelReason(e.target.value)}
                            disabled={cancelling}
                          />
                          <div className="btn-row">
                            <button
                              type="submit"
                              className="btn btn-primary btn-sm"
                              disabled={cancelling}
                            >
                              {cancelling ? t("orders_account:cancelling") : t("orders_account:confirmCancelBtn")}
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setConfirmCancel(false)}
                              disabled={cancelling}
                            >
                              {t("orders_account:keepOrder")}
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  )}
                </section>
              )
            )}
          </>
        )}
      </main>

      <PrintableDocumentModal doc={invoiceDoc} onClose={() => setInvoiceDoc(null)} />

      <footer className="store-footer">
        <strong>{t("common:storeName")}</strong> · {t("common:storeLocation")}
      </footer>
    </div>
  );
}
