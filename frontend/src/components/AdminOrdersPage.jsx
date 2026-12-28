import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, downloadAuthenticatedPdf } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";
import PrintableDocumentModal from "./PrintableDocumentModal";

const PAGE_SIZE = 15;

const ALLOWED_TRANSITIONS = {
  placed: ["confirmed", "processing", "cancelled"],
  confirmed: ["processing", "packed", "cancelled"],
  processing: ["packed", "cancelled"],
  packed: ["shipped", "cancelled"],
  shipped: ["out_for_delivery"],
  out_for_delivery: ["delivered"],
  delivered: [],
  cancelled: [],
};

const ALLOWED_PICKUP_TRANSITIONS = {
  placed: ["confirmed", "processing", "cancelled"],
  confirmed: ["processing", "packed", "cancelled"],
  processing: ["packed", "cancelled"],
  packed: ["delivered", "cancelled"],
  shipped: ["delivered"],
  out_for_delivery: ["delivered"],
  delivered: [],
  cancelled: [],
};

const STATUS_LABELS = {
  placed: "New (Placed)",
  confirmed: "Accepted (Confirmed)",
  processing: "Processing",
  packed: "Packed / Ready",
  shipped: "Dispatched (Shipped)",
  out_for_delivery: "Out for Delivery",
  delivered: "Completed (Delivered)",
  cancelled: "Cancelled",
};

function getOrderStatusBadge(status) {
  if (status === "delivered") return "badge badge-ok";
  if (status === "cancelled") return "badge badge-err";
  if (status === "placed" || status === "out_for_delivery") return "badge badge-warn";
  return "badge badge-muted";
}

function getPaymentStatusBadge(status) {
  if (status === "paid" || status === "refunded") return "badge badge-ok";
  if (status === "failed" || status === "refund_failed") return "badge badge-err";
  if (status === "refund_pending" || status === "refund_processing") return "badge badge-warn";
  return "badge badge-muted";
}

function parseAddressSnapshot(raw) {
  if (!raw) return null;
  if (typeof raw === "object") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function getTransitionLabel(nextStatus, fulfillmentType) {
  if (nextStatus === "confirmed") return "Accept Order";
  if (nextStatus === "cancelled") return "Reject / Cancel Order";
  if (fulfillmentType === "store_pickup") {
    if (nextStatus === "packed") return "Mark Ready for Pickup";
    if (nextStatus === "delivered") return "Mark Picked Up (Completed)";
  }
  return STATUS_LABELS[nextStatus] || nextStatus;
}

export default function AdminOrdersPage() {
  const { t, formatCurrency } = useLanguage();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [paymentFilter, setPaymentFilter] = useState("");
  const [fulfillmentFilter, setFulfillmentFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

  // Selected order details
  const [selectedOrderId, setSelectedOrderId] = useState(null);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [adminInvoiceDoc, setAdminInvoiceDoc] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Tracking / Timing / Cancellation form
  const [timingNote, setTimingNote] = useState("");
  const [trackingLocation, setTrackingLocation] = useState("");
  const [pendingTransition, setPendingTransition] = useState(null);
  const [cancelReason, setCancelReason] = useState("");
  const [submittingAction, setSubmittingAction] = useState(false);

  // COD & Refund confirmation states
  const [confirmCodStatus, setConfirmCodStatus] = useState(null);
  const [codNote, setCodNote] = useState("");
  const [confirmRefund, setConfirmRefund] = useState(false);
  const [refundReason, setRefundReason] = useState("Admin initiated refund");

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest("/api/admin/orders");
      setOrders(res.orders || []);
    } catch (err) {
      setError(err.message || "Failed to load online orders.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const loadOrderDetail = useCallback(async (orderId) => {
    if (!orderId) return;
    setLoadingDetail(true);
    setActionError("");
    try {
      const res = await apiRequest(`/api/admin/orders/${orderId}`);
      setSelectedOrder(res.order || null);
      setSelectedOrderId(orderId);
      setPendingTransition(null);
      setCancelReason("");
      setConfirmCodStatus(null);
      setCodNote("");
      setConfirmRefund(false);
    } catch (err) {
      setActionError(err.message || "Failed to load order details.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  const kpis = useMemo(() => {
    let pending = 0;
    let processing = 0;
    let readyPickup = 0;
    let outForDelivery = 0;
    let completed = 0;
    let cancelled = 0;
    let refundPending = 0;

    for (const o of orders) {
      if (o.order_status === "placed") pending += 1;
      if (["confirmed", "processing", "packed"].includes(o.order_status)) processing += 1;
      if (
        o.fulfillment_type === "store_pickup" &&
        o.order_status === "packed"
      ) {
        readyPickup += 1;
      }
      if (o.fulfillment_type !== "store_pickup" && o.order_status === "out_for_delivery") {
        outForDelivery += 1;
      }
      if (o.order_status === "delivered") completed += 1;
      if (o.order_status === "cancelled") cancelled += 1;
      if (["refund_pending", "refund_processing"].includes(o.payment_status)) {
        refundPending += 1;
      }
    }

    return {
      total: orders.length,
      pending,
      processing,
      readyPickup,
      outForDelivery,
      completed,
      cancelled,
      refundPending,
    };
  }, [orders]);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return orders.filter((o) => {
      if (statusFilter && o.order_status !== statusFilter) return false;
      if (paymentFilter && o.payment_status !== paymentFilter) return false;
      if (fulfillmentFilter && (o.fulfillment_type || "home_delivery") !== fulfillmentFilter) {
        return false;
      }
      if (dateFrom) {
        const created = (o.created_at || "").slice(0, 10);
        if (created && created < dateFrom) return false;
      }
      if (dateTo) {
        const created = (o.created_at || "").slice(0, 10);
        if (created && created > dateTo) return false;
      }
      if (!q) return true;
      return (
        (o.order_number || "").toLowerCase().includes(q) ||
        (o.customer_name || "").toLowerCase().includes(q) ||
        (o.customer_email || "").toLowerCase().includes(q) ||
        (o.customer_phone || "").toLowerCase().includes(q)
      );
    });
  }, [orders, search, statusFilter, paymentFilter, fulfillmentFilter, dateFrom, dateTo]);

  const totalPages = Math.max(1, Math.ceil(filteredOrders.length / PAGE_SIZE));
  const pagedOrders = useMemo(() => {
    const safePage = Math.min(page, totalPages);
    const start = (safePage - 1) * PAGE_SIZE;
    return filteredOrders.slice(start, start + PAGE_SIZE);
  }, [filteredOrders, page, totalPages]);

  async function executeTrackingUpdate(targetStatus) {
    if (!selectedOrder || submittingAction) return;
    setSubmittingAction(true);
    setActionError("");
    setActionSuccess("");

    const finalNote =
      targetStatus === "cancelled"
        ? cancelReason.trim() || "Cancelled by administrator"
        : timingNote.trim() || null;

    try {
      const res = await apiRequest(`/api/admin/orders/${selectedOrder.id}/tracking`, {
        method: "PUT",
        body: {
          status: targetStatus,
          note: finalNote,
          location: trackingLocation.trim() || null,
        },
      });
      setSelectedOrder((prev) => ({
        ...res.order,
        customer_name: prev?.customer_name,
        customer_email: prev?.customer_email,
        customer_phone: prev?.customer_phone,
      }));
      setPendingTransition(null);
      setTimingNote("");
      setTrackingLocation("");
      setCancelReason("");
      setActionSuccess(
        targetStatus === selectedOrder.order_status
          ? `Timing / tracking note saved for ${selectedOrder.order_number}.`
          : `Order ${selectedOrder.order_number} updated to '${STATUS_LABELS[targetStatus] || targetStatus}'.`
      );
      await loadOrders();
    } catch (err) {
      setActionError(err.message || "Failed to update order status.");
    } finally {
      setSubmittingAction(false);
    }
  }

  async function executeCodUpdate(codStatus) {
    if (!selectedOrder || submittingAction) return;
    setSubmittingAction(true);
    setActionError("");
    setActionSuccess("");
    try {
      const res = await apiRequest(`/api/admin/payments/cod/${selectedOrder.id}`, {
        method: "PUT",
        body: {
          status: codStatus,
          note: codNote.trim() || null,
        },
      });
      setSelectedOrder((prev) => ({
        ...res.order,
        customer_name: prev?.customer_name,
        customer_email: prev?.customer_email,
        customer_phone: prev?.customer_phone,
      }));
      setConfirmCodStatus(null);
      setCodNote("");
      setActionSuccess(res.message || `COD payment marked as ${codStatus}.`);
      await loadOrders();
    } catch (err) {
      setActionError(err.message || "Failed to update COD payment.");
    } finally {
      setSubmittingAction(false);
    }
  }

  async function executeRefund() {
    if (!selectedOrder || submittingAction) return;
    setSubmittingAction(true);
    setActionError("");
    setActionSuccess("");
    try {
      const res = await apiRequest(`/api/admin/orders/${selectedOrder.id}/refund`, {
        method: "POST",
        body: {
          reason: refundReason.trim() || "Admin initiated refund",
        },
      });
      setConfirmRefund(false);
      setActionSuccess(res.message || "Refund initiated.");
      await Promise.all([loadOrders(), loadOrderDetail(selectedOrder.id)]);
    } catch (err) {
      setActionError(err.message || "Failed to initiate refund.");
    } finally {
      setSubmittingAction(false);
    }
  }

  const parsedAddress = useMemo(
    () => parseAddressSnapshot(selectedOrder?.address_snapshot),
    [selectedOrder]
  );

  const validNextStatuses = selectedOrder
    ? (selectedOrder.fulfillment_type === "store_pickup"
        ? ALLOWED_PICKUP_TRANSITIONS[selectedOrder.order_status]
        : ALLOWED_TRANSITIONS[selectedOrder.order_status]) || []
    : [];

  const hasActiveOrSucceededRefund = (selectedOrder?.refunds || []).some((r) =>
    ["processing", "succeeded"].includes(r.status)
  );

  return (
    <section className="orders-page" aria-label="Online Order Management">
      {/* KPI CARDS */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Total Orders</div>
          <div className="kpi-value">{kpis.total}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">New / Placed</div>
          <div className="kpi-value">{kpis.pending}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Accepted / Processing</div>
          <div className="kpi-value">{kpis.processing}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Ready for Pickup</div>
          <div className="kpi-value">{kpis.readyPickup}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Out for Delivery</div>
          <div className="kpi-value">{kpis.outForDelivery}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Completed</div>
          <div className="kpi-value">{kpis.completed}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Cancelled</div>
          <div className="kpi-value">{kpis.cancelled}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Refund Pending</div>
          <div className="kpi-value">{kpis.refundPending}</div>
        </div>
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

      {/* ORDER LIST & FILTERS */}
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>{t("admin:ordersTitle")}</h2>
            <p className="muted-text">
              Manage customer delivery &amp; pickup orders. Delivery timing is confirmed by the store after review.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={loadOrders}
            disabled={loading}
          >
            {loading ? "Refreshing..." : "Refresh Orders"}
          </button>
        </div>

        <div className="orders-filters">
          <input
            type="search"
            className="form-control"
            placeholder="Search order #, customer name, email, or phone..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            aria-label="Search orders"
          />
          <select
            className="form-control"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by order status"
          >
            <option value="">All Order Statuses</option>
            {Object.entries(STATUS_LABELS).map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>
          <select
            className="form-control"
            value={paymentFilter}
            onChange={(e) => {
              setPaymentFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by payment status"
          >
            <option value="">All Payment Statuses</option>
            <option value="pending">Pending</option>
            <option value="paid">Paid</option>
            <option value="failed">Failed</option>
            <option value="refund_pending">Refund Pending</option>
            <option value="refund_processing">Refund Processing</option>
            <option value="refunded">Refunded</option>
            <option value="refund_failed">Refund Failed</option>
          </select>
          <select
            className="form-control"
            value={fulfillmentFilter}
            onChange={(e) => {
              setFulfillmentFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by fulfillment type"
          >
            <option value="">All Fulfillment Types</option>
            <option value="home_delivery">Home Delivery</option>
            <option value="store_pickup">Store Pickup</option>
          </select>
          <input
            type="date"
            className="form-control"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            aria-label="Order date from"
          />
          <input
            type="date"
            className="form-control"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            aria-label="Order date to"
          />
        </div>

        {loading ? (
          <div className="empty-state">Loading online orders...</div>
        ) : pagedOrders.length === 0 ? (
          <div className="empty-state">No orders match the current filters.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Date</th>
                    <th>Customer</th>
                    <th>Phone</th>
                    <th>Total</th>
                    <th>Fulfillment</th>
                    <th>Payment</th>
                    <th>Pay Status</th>
                    <th>Order Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {pagedOrders.map((ord) => (
                    <tr
                      key={ord.id}
                      className={selectedOrderId === ord.id ? "is-row-selected" : ""}
                    >
                      <td>
                        <strong>{ord.order_number || `#${ord.id}`}</strong>
                      </td>
                      <td>{ord.created_at}</td>
                      <td>{ord.customer_name}</td>
                      <td>{ord.customer_phone || "—"}</td>
                      <td>{formatCurrency(ord.total)}</td>
                      <td>
                        {ord.fulfillment_type === "store_pickup"
                          ? "Store Pickup"
                          : "Home Delivery"}
                      </td>
                      <td>{ord.payment_method || "—"}</td>
                      <td>
                        <span className={getPaymentStatusBadge(ord.payment_status)}>
                          {ord.payment_status}
                        </span>
                      </td>
                      <td>
                        <span className={getOrderStatusBadge(ord.order_status)}>
                          {STATUS_LABELS[ord.order_status] || ord.order_status}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => loadOrderDetail(ord.id)}
                        >
                          Manage
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
                  Page {page} of {totalPages} ({filteredOrders.length} orders)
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
      </div>

      {/* ORDER DETAIL & LIFECYCLE PANEL */}
      {loadingDetail ? (
        <div className="panel">
          <div className="empty-state">Loading order details...</div>
        </div>
      ) : (
        selectedOrder && (
          <div className="panel order-detail-panel">
            <div className="panel-head">
              <div>
                <h2>
                  Order {selectedOrder.order_number || `#${selectedOrder.id}`}
                </h2>
                <p className="muted-text">
                  Placed on {selectedOrder.created_at} ·{" "}
                  {selectedOrder.fulfillment_type === "store_pickup"
                    ? "Store Pickup"
                    : "Home Delivery"}
                </p>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  setSelectedOrder(null);
                  setSelectedOrderId(null);
                }}
              >
                Close Details
              </button>
            </div>

            <div className="order-detail-grid">
              {/* Customer & Fulfillment */}
              <div className="order-detail-card">
                <h3>Customer &amp; Fulfillment</h3>
                <p>
                  <strong>Name:</strong> {selectedOrder.customer_name || parsedAddress?.full_name || "—"}
                </p>
                <p>
                  <strong>Phone:</strong> {selectedOrder.customer_phone || parsedAddress?.phone || "—"}
                </p>
                <p>
                  <strong>Email:</strong> {selectedOrder.customer_email || "—"}
                </p>

                {selectedOrder.fulfillment_type === "store_pickup" ? (
                  <div className="fulfillment-box">
                    <strong>Store Pickup Location</strong>
                    <p>Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110</p>
                    <p className="muted-text">
                      Confirm pickup readiness via status updates below; orders are never auto-marked ready.
                    </p>
                  </div>
                ) : (
                  <div className="fulfillment-box">
                    <strong>Delivery Address Snapshot</strong>
                    {parsedAddress ? (
                      <p>
                        {parsedAddress.full_name} ({parsedAddress.phone})
                        <br />
                        {parsedAddress.line1}
                        {parsedAddress.line2 ? `, ${parsedAddress.line2}` : ""}
                        <br />
                        {parsedAddress.city}, {parsedAddress.state} – {parsedAddress.postal_code}
                      </p>
                    ) : (
                      <p className="muted-text">No address snapshot recorded.</p>
                    )}
                    <p className="muted-text">
                      Delivery timing is confirmed by Sri Sai Balaji after reviewing the order.
                    </p>
                  </div>
                )}
              </div>

              {/* Payment & Refund */}
              <div className="order-detail-card">
                <h3>Payment &amp; Refund Status</h3>
                <p>
                  <strong>Method:</strong> {selectedOrder.payment_method}
                </p>
                <p>
                  <strong>Status:</strong>{" "}
                  <span className={getPaymentStatusBadge(selectedOrder.payment_status)}>
                    {selectedOrder.payment_status}
                  </span>
                </p>
                <div style={{ marginBottom: 10 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={async () => {
                      try {
                        const res = await apiRequest(`/api/admin/orders/${selectedOrder.id}/invoice`);
                        const inv = res.invoice;
                        const ord = res.order;
                        setAdminInvoiceDoc({
                          type: "invoice",
                          document_number: inv.invoice_number,
                          created_at: inv.created_at,
                          reference_number: ord.order_number,
                          customer_name: ord.customer_name,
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
                        setActionError(err.message || "Could not load invoice.");
                      }
                    }}
                  >
                    View / Print Invoice
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() =>
                      downloadAuthenticatedPdf(
                        `/api/admin/orders/${selectedOrder.id}/invoice/pdf`,
                        `Invoice-${selectedOrder.order_number || selectedOrder.id}.pdf`
                      ).catch((err) => setActionError(err.message || "Could not download invoice PDF."))
                    }
                  >
                    Download Invoice PDF
                  </button>
                </div>

                {(selectedOrder.payments || []).length > 0 && (
                  <div className="sub-list">
                    <strong>Gateway / Payment Records:</strong>
                    {selectedOrder.payments.map((p) => (
                      <div key={p.id} className="sub-list-item">
                        {p.provider} · {formatCurrency(p.amount)} · {p.status}
                        {p.provider_payment_id ? ` (ID: ${p.provider_payment_id})` : ""}
                        {p.failure_reason ? ` — ${p.failure_reason}` : ""}
                      </div>
                    ))}
                  </div>
                )}

                {/* COD Actions */}
                {selectedOrder.payment_method === "COD" &&
                  selectedOrder.order_status !== "cancelled" &&
                  selectedOrder.payment_status !== "paid" && (
                    <div className="action-subsection">
                      {!confirmCodStatus ? (
                        <div className="btn-row">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => setConfirmCodStatus("collected")}
                            disabled={submittingAction}
                          >
                            Mark COD Collected
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setConfirmCodStatus("failed")}
                            disabled={submittingAction}
                          >
                            Mark COD Failed
                          </button>
                        </div>
                      ) : (
                        <div className="confirm-box">
                          <p>
                            Confirm marking COD as <strong>{confirmCodStatus}</strong>? Only mark
                            collected after cash is received.
                          </p>
                          {confirmCodStatus === "failed" && (
                            <input
                              type="text"
                              className="form-control"
                              placeholder="Reason for COD failure"
                              value={codNote}
                              onChange={(e) => setCodNote(e.target.value)}
                            />
                          )}
                          <div className="btn-row">
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => executeCodUpdate(confirmCodStatus)}
                              disabled={submittingAction}
                            >
                              Confirm
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setConfirmCodStatus(null)}
                              disabled={submittingAction}
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                {/* Razorpay Refund Action */}
                {selectedOrder.payment_method !== "COD" &&
                  ["paid", "refund_pending", "refund_failed"].includes(
                    selectedOrder.payment_status
                  ) &&
                  !hasActiveOrSucceededRefund && (
                    <div className="action-subsection">
                      {!confirmRefund ? (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setConfirmRefund(true)}
                          disabled={submittingAction}
                        >
                          Initiate Razorpay Refund
                        </button>
                      ) : (
                        <div className="confirm-box">
                          <p>
                            Initiate gateway refund for {formatCurrency(selectedOrder.total)}?
                            Final status depends on gateway confirmation.
                          </p>
                          <input
                            type="text"
                            className="form-control"
                            placeholder="Refund reason"
                            value={refundReason}
                            onChange={(e) => setRefundReason(e.target.value)}
                          />
                          <div className="btn-row">
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={executeRefund}
                              disabled={submittingAction}
                            >
                              Confirm Refund Request
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setConfirmRefund(false)}
                              disabled={submittingAction}
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                {(selectedOrder.refunds || []).length > 0 && (
                  <div className="sub-list">
                    <strong>Refund Records:</strong>
                    {selectedOrder.refunds.map((r) => (
                      <div key={r.id} className="sub-list-item">
                        {formatCurrency(r.amount)} · {r.status}
                        {r.provider_refund_id ? ` (Ref: ${r.provider_refund_id})` : ""}
                        {r.reason ? ` — ${r.reason}` : ""}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Historical Line Items */}
            <h3>Saved Order Items (Historical Prices)</h3>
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
                  {(selectedOrder.items || []).map((item) => (
                    <tr key={item.id}>
                      <td>{item.product_name}</td>
                      <td>{item.variant_label || "Standard"}</td>
                      <td>{item.sku || "—"}</td>
                      <td>{item.quantity}</td>
                      <td>{formatCurrency(item.unit_price)}</td>
                      <td>{formatCurrency(item.line_total)}</td>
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
              <strong>Grand Total: {formatCurrency(selectedOrder.total)}</strong>
            </div>

            {/* Status Transitions & Store-Confirmed Timing */}
            <div className="order-lifecycle-box">
              <h3>Order Processing &amp; Store-Confirmed Timing</h3>
              <p>
                <strong>Current Status:</strong>{" "}
                <span className={getOrderStatusBadge(selectedOrder.order_status)}>
                  {STATUS_LABELS[selectedOrder.order_status] || selectedOrder.order_status}
                </span>
              </p>

              {validNextStatuses.length === 0 ? (
                <p className="muted-text">
                  This order is in a terminal state ({selectedOrder.order_status}) and cannot be
                  reopened.
                </p>
              ) : (
                <div className="lifecycle-controls">
                  <div className="lifecycle-inputs">
                    <div className="form-group">
                      <label htmlFor="order-timing-note" className="form-label">
                        {selectedOrder.fulfillment_type === "store_pickup"
                          ? "Store-Confirmed Pickup Timing / Note"
                          : "Store-Confirmed Delivery Timing / Note"}
                      </label>
                      <input
                        id="order-timing-note"
                        type="text"
                        className="form-control"
                        placeholder={
                          selectedOrder.fulfillment_type === "store_pickup"
                            ? "e.g., Ready for pickup today after 4:00 PM"
                            : "e.g., Confirmed delivery slot: Today 5:00 PM - 7:00 PM"
                        }
                        value={timingNote}
                        onChange={(e) => setTimingNote(e.target.value)}
                        disabled={submittingAction}
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="order-location-note" className="form-label">
                        Location (Optional)
                      </label>
                      <input
                        id="order-location-note"
                        type="text"
                        className="form-control"
                        placeholder="e.g., Sri Sai Balaji Store, Medak"
                        value={trackingLocation}
                        onChange={(e) => setTrackingLocation(e.target.value)}
                        disabled={submittingAction}
                      />
                    </div>
                  </div>

                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={submittingAction || !timingNote.trim()}
                      onClick={() => executeTrackingUpdate(selectedOrder.order_status)}
                    >
                      Save Timing / Note Only
                    </button>
                    {validNextStatuses.map((nextStatus) => (
                      <button
                        key={nextStatus}
                        type="button"
                        className={`btn btn-sm ${
                          nextStatus === "cancelled" ? "btn-secondary" : "btn-primary"
                        }`}
                        disabled={submittingAction}
                        onClick={() => {
                          if (nextStatus === "cancelled") {
                            setPendingTransition("cancelled");
                          } else {
                            executeTrackingUpdate(nextStatus);
                          }
                        }}
                      >
                        {getTransitionLabel(nextStatus, selectedOrder.fulfillment_type)}
                      </button>
                    ))}
                  </div>

                  {pendingTransition === "cancelled" && (
                    <div className="confirm-box">
                      <p>
                        <strong>Confirm Order Cancellation / Rejection:</strong> Stock will be
                        restored once to variant inventory. If already paid online, payment status
                        will move to <code>refund_pending</code>.
                      </p>
                      <input
                        type="text"
                        className="form-control"
                        placeholder="Reason for rejection/cancellation"
                        value={cancelReason}
                        onChange={(e) => setCancelReason(e.target.value)}
                        disabled={submittingAction}
                      />
                      <div className="btn-row">
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => executeTrackingUpdate("cancelled")}
                          disabled={submittingAction}
                        >
                          Confirm Cancel Order
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setPendingTransition(null)}
                          disabled={submittingAction}
                        >
                          Keep Order
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Tracking History */}
              {(selectedOrder.tracking || []).length > 0 && (
                <div className="sub-list">
                  <strong>Tracking &amp; Timing History:</strong>
                  {selectedOrder.tracking.map((tr) => (
                    <div key={tr.id} className="sub-list-item">
                      <strong>{STATUS_LABELS[tr.status] || tr.status}</strong> · {tr.created_at}
                      {tr.location ? ` · ${tr.location}` : ""}
                      {tr.note ? ` — ${tr.note}` : ""}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )
      )}
      <PrintableDocumentModal doc={adminInvoiceDoc} onClose={() => setAdminInvoiceDoc(null)} />
    </section>
  );
}
