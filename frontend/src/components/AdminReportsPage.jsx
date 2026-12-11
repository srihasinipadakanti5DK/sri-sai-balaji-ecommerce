import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";

const PAGE_SIZE = 20;

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toFixed(2)}`;
}

function getIstDateString(offsetDays = 0) {
  const now = new Date();
  const istMs = now.getTime() + (5 * 60 + 30) * 60 * 1000 + offsetDays * 86400 * 1000;
  return new Date(istMs).toISOString().slice(0, 10);
}

function getPresetRange(preset) {
  const today = getIstDateString(0);
  if (preset === "today") return { start: today, end: today };
  if (preset === "yesterday") {
    const y = getIstDateString(-1);
    return { start: y, end: y };
  }
  if (preset === "last7") return { start: getIstDateString(-6), end: today };
  if (preset === "this_month") return { start: `${today.slice(0, 7)}-01`, end: today };
  if (preset === "prev_month") {
    const [y, m] = today.slice(0, 7).split("-").map(Number);
    const prevYear = m === 1 ? y - 1 : y;
    const prevMonth = m === 1 ? 12 : m - 1;
    const lastDay = new Date(Date.UTC(prevYear, prevMonth, 0)).getUTCDate();
    const mm = String(prevMonth).padStart(2, "0");
    return {
      start: `${prevYear}-${mm}-01`,
      end: `${prevYear}-${mm}-${String(lastDay).padStart(2, "0")}`,
    };
  }
  return { start: "", end: "" };
}

function csvEscape(val) {
  if (val === null || val === undefined) return "";
  const str = String(val);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function downloadCsv(filename, headers, rows) {
  const lines = [
    headers.map(csvEscape).join(","),
    ...rows.map((r) => r.map(csvEscape).join(",")),
  ];
  const blob = new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export default function AdminReportsPage() {
  const [preset, setPreset] = useState("this_month");
  const [startDate, setStartDate] = useState(() => getPresetRange("this_month").start);
  const [endDate, setEndDate] = useState(() => getPresetRange("this_month").end);
  const [source, setSource] = useState("all");
  const [paymentMethod, setPaymentMethod] = useState("");

  const [summaryData, setSummaryData] = useState(null);
  const [trend, setTrend] = useState([]);
  const [breakdown, setBreakdown] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Detailed report tabs
  const [activeTab, setActiveTab] = useState("online"); // online | physical | products

  // Online sales tab
  const [onlineRows, setOnlineRows] = useState([]);
  const [onlineTotal, setOnlineTotal] = useState(0);
  const [onlineOffset, setOnlineOffset] = useState(0);
  const [onlineSearch, setOnlineSearch] = useState("");
  const [onlineOrderStatus, setOnlineOrderStatus] = useState("");
  const [onlinePayStatus, setOnlinePayStatus] = useState("");
  const [onlineFulfillment, setOnlineFulfillment] = useState("");

  // Physical sales tab
  const [posRows, setPosRows] = useState([]);
  const [posTotal, setPosTotal] = useState(0);
  const [posOffset, setPosOffset] = useState(0);
  const [posSearch, setPosSearch] = useState("");
  const [posDetail, setPosDetail] = useState(null);

  // Product sales tab
  const [prodRows, setProdRows] = useState([]);
  const [prodSearch, setProdSearch] = useState("");
  const [prodCategory, setProdCategory] = useState("");
  const [prodSort, setProdSort] = useState("qty_desc");

  function applyPreset(nextPreset) {
    setPreset(nextPreset);
    if (nextPreset !== "custom") {
      const r = getPresetRange(nextPreset);
      setStartDate(r.start);
      setEndDate(r.end);
      setOnlineOffset(0);
      setPosOffset(0);
    }
  }

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (startDate) params.set("start_date", startDate);
      if (endDate) params.set("end_date", endDate);
      if (source) params.set("source", source);
      if (paymentMethod) params.set("payment_method", paymentMethod);
      const q = params.toString() ? `?${params.toString()}` : "";

      const bParams = new URLSearchParams();
      if (startDate) bParams.set("start_date", startDate);
      if (endDate) bParams.set("end_date", endDate);
      const bq = bParams.toString() ? `?${bParams.toString()}` : "";

      const [sumRes, trRes, brRes, catRes] = await Promise.all([
        apiRequest(`/api/admin/reports/summary${q}`),
        apiRequest(`/api/admin/reports/sales-trend${q}`),
        apiRequest(`/api/admin/reports/payment-breakdown${bq}`),
        apiRequest("/api/admin/categories"),
      ]);
      setSummaryData(sumRes);
      setTrend(trRes.trend || []);
      setBreakdown(brRes.breakdown || []);
      setCategories(catRes.categories || []);
    } catch (err) {
      setError(err.message || "Failed to load sales reports.");
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate, source, paymentMethod]);

  const loadOnlineSales = useCallback(async () => {
    try {
      const p = new URLSearchParams();
      p.set("limit", String(PAGE_SIZE));
      p.set("offset", String(onlineOffset));
      if (startDate) p.set("start_date", startDate);
      if (endDate) p.set("end_date", endDate);
      if (onlineSearch.trim()) p.set("search", onlineSearch.trim());
      if (onlineOrderStatus) p.set("order_status", onlineOrderStatus);
      if (onlinePayStatus) p.set("payment_status", onlinePayStatus);
      if (onlineFulfillment) p.set("fulfillment_type", onlineFulfillment);
      if (paymentMethod && ["COD", "RAZORPAY"].includes(paymentMethod)) {
        p.set("payment_method", paymentMethod);
      }
      const res = await apiRequest(`/api/admin/reports/online-sales?${p.toString()}`);
      setOnlineRows(res.orders || []);
      setOnlineTotal(res.total || 0);
    } catch (err) {
      setError(err.message || "Failed to load online sales report.");
    }
  }, [startDate, endDate, onlineOffset, onlineSearch, onlineOrderStatus, onlinePayStatus, onlineFulfillment, paymentMethod]);

  const loadPosSales = useCallback(async () => {
    try {
      const p = new URLSearchParams();
      p.set("limit", String(PAGE_SIZE));
      p.set("offset", String(posOffset));
      if (startDate) p.set("start_date", startDate);
      if (endDate) p.set("end_date", endDate);
      if (posSearch.trim()) p.set("search", posSearch.trim());
      if (paymentMethod && ["CASH", "UPI", "CARD"].includes(paymentMethod)) {
        p.set("payment_method", paymentMethod);
      }
      const res = await apiRequest(`/api/admin/inventory/in-store-sales?${p.toString()}`);
      setPosRows(res.sales || []);
      setPosTotal(res.total || 0);
    } catch (err) {
      setError(err.message || "Failed to load physical counter sales.");
    }
  }, [startDate, endDate, posOffset, posSearch, paymentMethod]);

  const loadProductSales = useCallback(async () => {
    try {
      const p = new URLSearchParams();
      if (startDate) p.set("start_date", startDate);
      if (endDate) p.set("end_date", endDate);
      if (prodSearch.trim()) p.set("search", prodSearch.trim());
      if (prodCategory) p.set("category", prodCategory);
      p.set("sort", prodSort);
      const res = await apiRequest(`/api/admin/reports/product-sales?${p.toString()}`);
      setProdRows(res.products || []);
    } catch (err) {
      setError(err.message || "Failed to load product sales report.");
    }
  }, [startDate, endDate, prodSearch, prodCategory, prodSort]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    loadOnlineSales();
  }, [loadOnlineSales]);

  useEffect(() => {
    loadPosSales();
  }, [loadPosSales]);

  useEffect(() => {
    loadProductSales();
  }, [loadProductSales]);

  async function viewPosSaleDetail(saleId) {
    try {
      const res = await apiRequest(`/api/admin/inventory/in-store-sales/${saleId}`);
      setPosDetail(res);
    } catch (err) {
      setError(err.message || "Could not load physical sale details.");
    }
  }

  const s = summaryData?.summary || {};
  const periods = summaryData?.periods || {};
  const maxTrendVal = useMemo(
    () => Math.max(1, ...trend.map((d) => Number(d.combined_sales || 0))),
    [trend]
  );
  const topProducts = useMemo(() => prodRows.slice(0, 6), [prodRows]);
  const maxProdVal = useMemo(
    () => Math.max(1, ...topProducts.map((p) => Number(p.sales_value || 0))),
    [topProducts]
  );

  return (
    <section className="reports-page" aria-label="Sales, Revenue and Business Reports">
      {/* SECTION B: DATE & CHANNEL FILTERS */}
      <div className="panel" style={{ marginBottom: 16 }}>
        <div className="panel-head">
          <div>
            <h2>Sales &amp; Revenue Filters (IST · Asia/Kolkata)</h2>
            <p className="muted-text">
              Sales booked exclude cancelled orders. Collected revenue includes only verified online payments, collected COD, and counter sales.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              loadOverview();
              loadOnlineSales();
              loadPosSales();
              loadProductSales();
            }}
            disabled={loading}
          >
            {loading ? "Refreshing..." : "Refresh Reports"}
          </button>
        </div>

        <div className="tab-bar" role="group" aria-label="Date presets">
          {[
            { id: "today", label: "Today" },
            { id: "yesterday", label: "Yesterday" },
            { id: "last7", label: "Last 7 Days" },
            { id: "this_month", label: "This Month" },
            { id: "prev_month", label: "Previous Month" },
            { id: "all", label: "All Time" },
            { id: "custom", label: "Custom Range" },
          ].map((p) => (
            <button
              key={p.id}
              type="button"
              className={`tab-btn ${preset === p.id ? "is-active" : ""}`}
              onClick={() => applyPreset(p.id)}
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="orders-filters" style={{ marginTop: 12 }}>
          <input
            type="date"
            className="form-control"
            value={startDate}
            onChange={(e) => {
              setPreset("custom");
              setStartDate(e.target.value);
              setOnlineOffset(0);
              setPosOffset(0);
            }}
            aria-label="Start date"
          />
          <input
            type="date"
            className="form-control"
            value={endDate}
            onChange={(e) => {
              setPreset("custom");
              setEndDate(e.target.value);
              setOnlineOffset(0);
              setPosOffset(0);
            }}
            aria-label="End date"
          />
          <select
            className="form-control"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            aria-label="Sales channel"
          >
            <option value="all">All Channels (Online + POS)</option>
            <option value="online">Online Store Only</option>
            <option value="physical">Physical Counter POS Only</option>
          </select>
          <select
            className="form-control"
            value={paymentMethod}
            onChange={(e) => {
              setPaymentMethod(e.target.value);
              setOnlineOffset(0);
              setPosOffset(0);
            }}
            aria-label="Payment method filter"
          >
            <option value="">All Payment Methods</option>
            <option value="COD">COD (Online)</option>
            <option value="RAZORPAY">Razorpay (Online)</option>
            <option value="CASH">Cash (POS)</option>
            <option value="UPI">UPI (POS)</option>
            <option value="CARD">Card (POS)</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {/* SECTION A: KPI CARDS */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Online Orders (Valid / Total)</div>
          <div className="kpi-value">
            {s.valid_online_orders ?? 0} / {s.total_online_orders ?? 0}
          </div>
          <div className="muted-text">Cancelled: {s.cancelled_online_orders ?? 0}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Physical Counter Sales</div>
          <div className="kpi-value">{s.total_physical_sales ?? 0}</div>
          <div className="muted-text">POS Value: {formatCurrency(s.physical_sales_value)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Combined Sales Value</div>
          <div className="kpi-value">{formatCurrency(s.total_combined_sales_value)}</div>
          <div className="muted-text">
            Delivery incl.: {formatCurrency(s.online_delivery_charges)}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Actual Amount Collected</div>
          <div className="kpi-value">{formatCurrency(s.actual_amount_collected)}</div>
          <div className="muted-text">
            Online: {formatCurrency(s.online_collected)} · POS: {formatCurrency(s.physical_collected)}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending COD Amount</div>
          <div className="kpi-value">{formatCurrency(s.pending_cod_amount)}</div>
          <div className="muted-text">Pending Online: {formatCurrency(s.pending_online_amount)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Successful Refunds</div>
          <div className="kpi-value">{formatCurrency(s.successful_refunds)}</div>
          <div className="muted-text">
            Pending: {formatCurrency(s.pending_refunds)} · Failed: {formatCurrency(s.failed_refunds)}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Net Collected Revenue</div>
          <div className="kpi-value">{formatCurrency(s.net_collected_revenue)}</div>
          <div className="muted-text">Collected minus succeeded refunds</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Avg Order / Sale Value</div>
          <div className="kpi-value">{formatCurrency(s.average_order_value)}</div>
          <div className="muted-text">Cancelled val: {formatCurrency(s.cancelled_order_value)}</div>
        </div>
      </div>

      {/* PERIOD SNAPSHOT STRIP */}
      <div className="panel" style={{ marginBottom: 16 }}>
        <div className="order-summary-strip" style={{ justifyContent: "space-between", borderTop: "none", marginTop: 0 }}>
          <span>
            <strong>Today (IST):</strong> {formatCurrency(periods.today?.total_combined_sales_value)} (Collected:{" "}
            {formatCurrency(periods.today?.actual_amount_collected)})
          </span>
          <span>
            <strong>This Week:</strong> {formatCurrency(periods.this_week?.total_combined_sales_value)} (Collected:{" "}
            {formatCurrency(periods.this_week?.actual_amount_collected)})
          </span>
          <span>
            <strong>This Month:</strong> {formatCurrency(periods.this_month?.total_combined_sales_value)} (Collected:{" "}
            {formatCurrency(periods.this_month?.actual_amount_collected)})
          </span>
        </div>
      </div>

      {/* SECTION C: CHARTS & BREAKDOWN */}
      <div className="order-detail-grid" style={{ marginBottom: 16 }}>
        <div className="panel">
          <h3>Daily Sales Trend</h3>
          {trend.length === 0 ? (
            <div className="empty-state">No sales recorded in the selected date range.</div>
          ) : (
            <div className="trend-list">
              {trend.map((d) => {
                const pct = Math.round((Number(d.combined_sales) / maxTrendVal) * 100);
                return (
                  <div key={d.date} className="trend-row">
                    <span className="trend-date">{d.date}</span>
                    <div className="trend-bar-track" aria-label={`${d.date}: ${formatCurrency(d.combined_sales)}`}>
                      <div className="trend-bar-fill" style={{ width: `${Math.max(4, pct)}%` }} />
                    </div>
                    <strong className="trend-val">{formatCurrency(d.combined_sales)}</strong>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="panel">
          <h3>Channel &amp; Top Products</h3>
          <div className="pos-totals-box">
            <div className="pos-total-row">
              <span>Online Store Sales</span>
              <strong>{formatCurrency(s.online_sales_value)}</strong>
            </div>
            <div className="pos-total-row">
              <span>Physical Counter POS Sales</span>
              <strong>{formatCurrency(s.physical_sales_value)}</strong>
            </div>
          </div>

          <h4 style={{ margin: "12px 0 8px" }}>Top-Selling Products</h4>
          {topProducts.length === 0 ? (
            <div className="empty-state">No product sales in this period.</div>
          ) : (
            <div className="trend-list">
              {topProducts.map((tp, idx) => {
                const pct = Math.round((Number(tp.sales_value) / maxProdVal) * 100);
                return (
                  <div key={`${tp.variant_id || idx}-${tp.product_name}`} className="trend-row">
                    <span className="trend-date" title={`${tp.product_name} (${tp.variant_name})`}>
                      {tp.product_name} ({tp.variant_name})
                    </span>
                    <div className="trend-bar-track">
                      <div className="trend-bar-fill" style={{ width: `${Math.max(4, pct)}%` }} />
                    </div>
                    <strong className="trend-val">
                      {tp.combined_quantity} · {formatCurrency(tp.sales_value)}
                    </strong>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* SECTION G: PAYMENT BREAKDOWN */}
      <div className="panel" style={{ marginBottom: 16 }}>
        <h3>Payment Method Breakdown</h3>
        {breakdown.length === 0 ? (
          <div className="empty-state">No transactions recorded in the selected date range.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Channel</th>
                  <th>Method</th>
                  <th>Transactions</th>
                  <th>Collected</th>
                  <th>Pending</th>
                  <th>Failed</th>
                  <th>Refunded</th>
                </tr>
              </thead>
              <tbody>
                {breakdown.map((b) => (
                  <tr key={`${b.channel}-${b.payment_method}`}>
                    <td>{b.channel === "online" ? "Online" : "Physical POS"}</td>
                    <td>
                      <strong>{b.payment_method}</strong>
                    </td>
                    <td>{b.transactions}</td>
                    <td>{formatCurrency(b.collected_amount)}</td>
                    <td>{formatCurrency(b.pending_amount)}</td>
                    <td>{formatCurrency(b.failed_amount)}</td>
                    <td>{formatCurrency(b.refunded_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* SECTION D / E / F: TABBED DETAILED REPORTS */}
      <div className="panel">
        <div className="tab-bar" role="tablist" aria-label="Detailed business reports">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "online"}
            className={`tab-btn ${activeTab === "online" ? "is-active" : ""}`}
            onClick={() => setActiveTab("online")}
          >
            Online Orders ({onlineTotal})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "physical"}
            className={`tab-btn ${activeTab === "physical" ? "is-active" : ""}`}
            onClick={() => setActiveTab("physical")}
          >
            Physical Counter Sales ({posTotal})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "products"}
            className={`tab-btn ${activeTab === "products" ? "is-active" : ""}`}
            onClick={() => setActiveTab("products")}
          >
            Product-Wise Sales ({prodRows.length})
          </button>
        </div>

        {activeTab === "online" && (
          <div style={{ marginTop: 14 }}>
            <div className="panel-head">
              <h3>Online Sales Report</h3>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={onlineRows.length === 0}
                onClick={() =>
                  downloadCsv(
                    "sri_sai_balaji_online_sales.csv",
                    [
                      "Order Number",
                      "Order Date",
                      "Customer Name",
                      "Fulfillment",
                      "Order Status",
                      "Payment Method",
                      "Payment Status",
                      "Subtotal",
                      "Delivery Charge",
                      "Total",
                      "Collected",
                      "Refunded",
                    ],
                    onlineRows.map((r) => [
                      r.order_number,
                      r.created_at,
                      r.customer_name,
                      r.fulfillment_type,
                      r.order_status,
                      r.payment_method,
                      r.payment_status,
                      r.subtotal,
                      r.delivery_charge,
                      r.total,
                      r.amount_collected,
                      r.refunded_amount,
                    ])
                  )
                }
              >
                Export CSV
              </button>
            </div>

            <div className="orders-filters">
              <input
                type="search"
                className="form-control"
                placeholder="Search order # or customer..."
                value={onlineSearch}
                onChange={(e) => {
                  setOnlineSearch(e.target.value);
                  setOnlineOffset(0);
                }}
              />
              <select
                className="form-control"
                value={onlineOrderStatus}
                onChange={(e) => {
                  setOnlineOrderStatus(e.target.value);
                  setOnlineOffset(0);
                }}
              >
                <option value="">All Order Statuses</option>
                <option value="placed">Placed</option>
                <option value="confirmed">Confirmed</option>
                <option value="processing">Processing</option>
                <option value="packed">Packed</option>
                <option value="shipped">Shipped</option>
                <option value="out_for_delivery">Out for Delivery</option>
                <option value="delivered">Delivered</option>
                <option value="cancelled">Cancelled</option>
              </select>
              <select
                className="form-control"
                value={onlinePayStatus}
                onChange={(e) => {
                  setOnlinePayStatus(e.target.value);
                  setOnlineOffset(0);
                }}
              >
                <option value="">All Payment Statuses</option>
                <option value="pending">Pending</option>
                <option value="paid">Paid</option>
                <option value="failed">Failed</option>
                <option value="refund_pending">Refund Pending</option>
                <option value="refund_processing">Refund Processing</option>
                <option value="refunded">Refunded</option>
              </select>
              <select
                className="form-control"
                value={onlineFulfillment}
                onChange={(e) => {
                  setOnlineFulfillment(e.target.value);
                  setOnlineOffset(0);
                }}
              >
                <option value="">All Fulfillment</option>
                <option value="home_delivery">Home Delivery</option>
                <option value="store_pickup">Store Pickup</option>
              </select>
            </div>

            {onlineRows.length === 0 ? (
              <div className="empty-state">No online orders match the current filters.</div>
            ) : (
              <>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Order #</th>
                        <th>Date</th>
                        <th>Customer</th>
                        <th>Fulfillment</th>
                        <th>Status</th>
                        <th>Payment</th>
                        <th>Subtotal</th>
                        <th>Delivery</th>
                        <th>Total</th>
                        <th>Collected</th>
                        <th>Refunded</th>
                      </tr>
                    </thead>
                    <tbody>
                      {onlineRows.map((o) => (
                        <tr key={o.id}>
                          <td>
                            <strong>{o.order_number}</strong>
                          </td>
                          <td>{o.created_at}</td>
                          <td>
                            {o.customer_name}
                            {o.customer_phone ? ` (${o.customer_phone})` : ""}
                          </td>
                          <td>{o.fulfillment_type}</td>
                          <td>{o.order_status}</td>
                          <td>
                            {o.payment_method} ({o.payment_status})
                          </td>
                          <td>{formatCurrency(o.subtotal)}</td>
                          <td>{formatCurrency(o.delivery_charge)}</td>
                          <td>{formatCurrency(o.total)}</td>
                          <td>{formatCurrency(o.amount_collected)}</td>
                          <td>{formatCurrency(o.refunded_amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {onlineTotal > PAGE_SIZE && (
                  <div className="pagination-row">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={onlineOffset === 0}
                      onClick={() => setOnlineOffset((v) => Math.max(0, v - PAGE_SIZE))}
                    >
                      Previous
                    </button>
                    <span>
                      Showing {onlineOffset + 1}–{Math.min(onlineOffset + PAGE_SIZE, onlineTotal)} of{" "}
                      {onlineTotal}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={onlineOffset + PAGE_SIZE >= onlineTotal}
                      onClick={() => setOnlineOffset((v) => v + PAGE_SIZE)}
                    >
                      Next
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {activeTab === "physical" && (
          <div style={{ marginTop: 14 }}>
            <div className="panel-head">
              <h3>Physical Counter Sales History</h3>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={posRows.length === 0}
                onClick={() =>
                  downloadCsv(
                    "sri_sai_balaji_pos_sales.csv",
                    ["Sale Reference", "Date", "Customer", "Method", "Units", "Total Amount"],
                    posRows.map((sRow) => [
                      sRow.sale_reference,
                      sRow.created_at,
                      sRow.customer_name || "",
                      sRow.payment_method,
                      sRow.total_units,
                      sRow.total_amount,
                    ])
                  )
                }
              >
                Export CSV
              </button>
            </div>

            <div className="pos-filters">
              <input
                type="search"
                className="form-control"
                placeholder="Search sale reference or customer name..."
                value={posSearch}
                onChange={(e) => {
                  setPosSearch(e.target.value);
                  setPosOffset(0);
                }}
              />
            </div>

            {posRows.length === 0 ? (
              <div className="empty-state">No physical counter sales recorded for this filter.</div>
            ) : (
              <>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Sale Reference</th>
                        <th>Date</th>
                        <th>Customer</th>
                        <th>Method</th>
                        <th>Items / Units</th>
                        <th>Total</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {posRows.map((sRow) => (
                        <tr key={sRow.id}>
                          <td>
                            <strong>{sRow.sale_reference}</strong>
                          </td>
                          <td>{sRow.created_at}</td>
                          <td>{sRow.customer_name || "Walk-in"}</td>
                          <td>{sRow.payment_method}</td>
                          <td>
                            {sRow.item_lines} line(s) · {sRow.total_units} unit(s)
                          </td>
                          <td>{formatCurrency(sRow.total_amount)}</td>
                          <td>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => viewPosSaleDetail(sRow.id)}
                            >
                              View Items
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {posTotal > PAGE_SIZE && (
                  <div className="pagination-row">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={posOffset === 0}
                      onClick={() => setPosOffset((v) => Math.max(0, v - PAGE_SIZE))}
                    >
                      Previous
                    </button>
                    <span>
                      Showing {posOffset + 1}–{Math.min(posOffset + PAGE_SIZE, posTotal)} of{" "}
                      {posTotal}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={posOffset + PAGE_SIZE >= posTotal}
                      onClick={() => setPosOffset((v) => v + PAGE_SIZE)}
                    >
                      Next
                    </button>
                  </div>
                )}
              </>
            )}

            {posDetail && (
              <div className="confirm-box" style={{ marginTop: 14 }}>
                <div className="panel-head">
                  <strong>
                    Counter Sale {posDetail.sale.sale_reference} ({posDetail.sale.payment_method})
                  </strong>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setPosDetail(null)}
                  >
                    Close
                  </button>
                </div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Product</th>
                        <th>Variant</th>
                        <th>SKU</th>
                        <th>Qty</th>
                        <th>Price Snapshot</th>
                        <th>Line Total</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(posDetail.items || []).map((it) => (
                        <tr key={it.id}>
                          <td>{it.product_name}</td>
                          <td>{it.variant_label}</td>
                          <td>{it.sku || "—"}</td>
                          <td>{it.quantity}</td>
                          <td>{formatCurrency(it.unit_price)}</td>
                          <td>{formatCurrency(it.line_total)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === "products" && (
          <div style={{ marginTop: 14 }}>
            <div className="panel-head">
              <h3>Product &amp; Variant Sales Performance</h3>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={prodRows.length === 0}
                onClick={() =>
                  downloadCsv(
                    "sri_sai_balaji_product_sales.csv",
                    [
                      "Product",
                      "Brand",
                      "Variant",
                      "SKU",
                      "Online Qty",
                      "POS Qty",
                      "Combined Qty",
                      "Sales Value",
                      "Current Stock",
                    ],
                    prodRows.map((pRow) => [
                      pRow.product_name,
                      pRow.brand || "",
                      pRow.variant_name,
                      pRow.sku || "",
                      pRow.online_quantity,
                      pRow.physical_quantity,
                      pRow.combined_quantity,
                      pRow.sales_value,
                      pRow.current_stock ?? "",
                    ])
                  )
                }
              >
                Export CSV
              </button>
            </div>

            <div className="orders-filters">
              <input
                type="search"
                className="form-control"
                placeholder="Search product, brand, or SKU..."
                value={prodSearch}
                onChange={(e) => setProdSearch(e.target.value)}
              />
              <select
                className="form-control"
                value={prodCategory}
                onChange={(e) => setProdCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
              <select
                className="form-control"
                value={prodSort}
                onChange={(e) => setProdSort(e.target.value)}
              >
                <option value="qty_desc">Sort: Quantity Sold</option>
                <option value="value_desc">Sort: Sales Value</option>
              </select>
            </div>

            {prodRows.length === 0 ? (
              <div className="empty-state">No product sales recorded in this period.</div>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Brand</th>
                      <th>Variant</th>
                      <th>SKU</th>
                      <th>Online Qty</th>
                      <th>POS Qty</th>
                      <th>Combined Qty</th>
                      <th>Sales Value</th>
                      <th>Current Stock</th>
                    </tr>
                  </thead>
                  <tbody>
                    {prodRows.map((pRow, idx) => (
                      <tr key={`${pRow.variant_id || idx}-${pRow.product_name}`}>
                        <td>
                          <strong>{pRow.product_name}</strong>
                        </td>
                        <td>{pRow.brand || "—"}</td>
                        <td>{pRow.variant_name}</td>
                        <td>{pRow.sku || "—"}</td>
                        <td>{pRow.online_quantity}</td>
                        <td>{pRow.physical_quantity}</td>
                        <td>
                          <strong>{pRow.combined_quantity}</strong>
                        </td>
                        <td>{formatCurrency(pRow.sales_value)}</td>
                        <td>{pRow.current_stock ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
