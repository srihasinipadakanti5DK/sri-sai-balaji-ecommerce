import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminCustomersPage() {
  const { t, formatCurrency } = useLanguage();
  const [customers, setCustomers] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [hasOrdersFilter, setHasOrdersFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailTab, setDetailTab] = useState("orders");
  const [detailData, setDetailData] = useState({
    orders: [],
    addresses: [],
    payments: [],
    refunds: [],
    loyalty: null,
    discounts: [],
    notifications: [],
    tickets: [],
    notes: [],
  });
  const [newNote, setNewNote] = useState("");
  const [confirmToggle, setConfirmToggle] = useState(false);

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      params.set("limit", String(limit));
      params.set("offset", String(offset));
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter === "active") params.set("is_active", "1");
      if (statusFilter === "inactive") params.set("is_active", "0");
      if (hasOrdersFilter === "yes") params.set("has_orders", "true");
      if (hasOrdersFilter === "no") params.set("has_orders", "false");
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      const res = await apiRequest(`/api/admin/customers?${params.toString()}`);
      setCustomers(res.customers || []);
      setTotal(res.total || 0);
    } catch (err) {
      setError(err.message || "Could not load customers.");
    } finally {
      setLoading(false);
    }
  }, [offset, search, statusFilter, hasOrdersFilter, dateFrom, dateTo]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  const loadCustomerProfile = useCallback(async (cid) => {
    if (!cid) return;
    setError("");
    setConfirmToggle(false);
    try {
      const [det, ord, addr, pay, loy, disc, notif, tkt, notes] = await Promise.all([
        apiRequest(`/api/admin/customers/${cid}`),
        apiRequest(`/api/admin/customers/${cid}/orders`),
        apiRequest(`/api/admin/customers/${cid}/addresses`),
        apiRequest(`/api/admin/customers/${cid}/payments`),
        apiRequest(`/api/admin/customers/${cid}/loyalty`),
        apiRequest(`/api/admin/customers/${cid}/discounts`),
        apiRequest(`/api/admin/customers/${cid}/notifications`),
        apiRequest(`/api/admin/support/tickets?customer_id=${cid}`),
        apiRequest(`/api/admin/customers/${cid}/notes`),
      ]);
      setDetail(det.customer);
      setDetailData({
        orders: ord.orders || [],
        addresses: addr.addresses || [],
        payments: pay.payments || [],
        refunds: pay.refunds || [],
        loyalty: loy,
        discounts: disc.redemptions || [],
        notifications: notif.notifications || [],
        tickets: tkt.tickets || [],
        notes: notes.notes || [],
      });
    } catch (err) {
      setError(err.message || "Could not load customer profile.");
    }
  }, []);

  async function handleToggleStatus() {
    if (!detail) return;
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest(`/api/admin/customers/${detail.id}/status`, {
        method: "PATCH",
        body: { is_active: !detail.is_active },
      });
      setSuccess(res.message || "Customer status updated.");
      setConfirmToggle(false);
      await Promise.all([loadCustomers(), loadCustomerProfile(detail.id)]);
    } catch (err) {
      setError(err.message || "Could not update customer status.");
    }
  }

  async function handleAddNote(e) {
    e.preventDefault();
    if (!detail || !newNote.trim()) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/customers/${detail.id}/notes`, {
        method: "POST",
        body: { note: newNote.trim() },
      });
      setNewNote("");
      setSuccess("Internal note added.");
      await loadCustomerProfile(detail.id);
    } catch (err) {
      setError(err.message || "Could not add internal note.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}

      <section className="panel">
        <div className="panel-header" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
          <h2 style={{ margin: 0, marginRight: "auto" }}>{t("admin:customersTitle", { count: total })}</h2>
          <input
            type="text"
            placeholder="Search ID, name, email, phone..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setOffset(0); }}
          />
          <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setOffset(0); }}>
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
          <select value={hasOrdersFilter} onChange={(e) => { setHasOrdersFilter(e.target.value); setOffset(0); }}>
            <option value="">All Customers</option>
            <option value="yes">With Orders</option>
            <option value="no">No Orders Yet</option>
          </select>
          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setOffset(0); }} />
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setOffset(0); }} />
        </div>

        {loading ? (
          <p className="muted-text">Loading customers...</p>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Email</th>
                    <th>Phone</th>
                    <th>Registered</th>
                    <th>Status</th>
                    <th>Orders</th>
                    <th>Total Order Value</th>
                    <th>Last Order</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {customers.length === 0 ? (
                    <tr><td colSpan={10} className="muted-text">No customers match the current filters.</td></tr>
                  ) : customers.map((c) => (
                    <tr key={c.id}>
                      <td>#{c.id}</td>
                      <td><strong>{c.name}</strong></td>
                      <td>{c.email}</td>
                      <td>{c.phone || "-"}</td>
                      <td>{c.created_at}</td>
                      <td>
                        <span className={`badge ${c.is_active ? "badge-success" : "badge-danger"}`}>
                          {c.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td>{c.order_count}</td>
                      <td>{formatCurrency(c.total_order_value)}</td>
                      <td>{c.last_order_date || "-"}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            setSelectedId(c.id);
                            loadCustomerProfile(c.id);
                          }}
                        >
                          View Profile
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "0.75rem" }}>
              <span className="muted-text">
                Showing {customers.length === 0 ? 0 : offset + 1}–{offset + customers.length} of {total}
              </span>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={offset === 0}
                  onClick={() => setOffset((o) => Math.max(0, o - limit))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={offset + limit >= total}
                  onClick={() => setOffset((o) => o + limit)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </section>

      {selectedId && detail && (
        <section className="panel">
          <div className="panel-header" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "0.75rem", alignItems: "center" }}>
            <div>
              <h2 style={{ margin: 0 }}>{detail.name} (Customer #{detail.id})</h2>
              <p className="muted-text" style={{ margin: "0.25rem 0 0" }}>
                {detail.email} · {detail.phone || "No phone"} · Registered {detail.created_at}
              </p>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
              {!confirmToggle ? (
                <button
                  type="button"
                  className={`btn btn-sm ${detail.is_active ? "btn-secondary" : "btn-primary"}`}
                  onClick={() => setConfirmToggle(true)}
                >
                  {detail.is_active ? "Deactivate Account" : "Activate Account"}
                </button>
              ) : (
                <>
                  <button type="button" className="btn btn-primary btn-sm" onClick={handleToggleStatus}>
                    Confirm {detail.is_active ? "Deactivation" : "Activation"}
                  </button>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmToggle(false)}>
                    Cancel
                  </button>
                </>
              )}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setSelectedId(null); setDetail(null); }}>
                Close
              </button>
            </div>
          </div>

          <div className="kpi-grid" style={{ marginBottom: "1rem" }}>
            <div className="kpi-card">
              <span className="kpi-label">Orders</span>
              <strong className="kpi-value">{detail.order_count}</strong>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Total Order Value</span>
              <strong className="kpi-value">{formatCurrency(detail.total_order_value)}</strong>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Loyalty Balance</span>
              <strong className="kpi-value">{detail.loyalty_balance} pts</strong>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Support Tickets</span>
              <strong className="kpi-value">{detail.support_ticket_count}</strong>
            </div>
          </div>

          <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginBottom: "1rem" }}>
            {[
              ["orders", `Orders (${detailData.orders.length})`],
              ["addresses", `Addresses (${detailData.addresses.length})`],
              ["payments", `Payments & Refunds (${detailData.payments.length})`],
              ["loyalty", "Loyalty Ledger"],
              ["discounts", `Discounts (${detailData.discounts.length})`],
              ["notifications", `Notifications (${detailData.notifications.length})`],
              ["tickets", `Support Tickets (${detailData.tickets.length})`],
              ["notes", `Internal Notes (${detailData.notes.length})`],
            ].map(([k, label]) => (
              <button
                key={k}
                type="button"
                className={`btn btn-sm ${detailTab === k ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setDetailTab(k)}
              >
                {label}
              </button>
            ))}
          </div>

          {detailTab === "orders" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Order #</th><th>Date</th><th>Fulfillment</th><th>Status</th><th>Payment</th><th>Total</th></tr>
                </thead>
                <tbody>
                  {detailData.orders.length === 0 ? (
                    <tr><td colSpan={6} className="muted-text">No orders yet.</td></tr>
                  ) : detailData.orders.map((o) => (
                    <tr key={o.id}>
                      <td>{o.order_number}</td>
                      <td>{o.created_at}</td>
                      <td>{o.fulfillment_type}</td>
                      <td>{o.order_status}</td>
                      <td>{o.payment_method} ({o.payment_status})</td>
                      <td>{formatCurrency(o.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "addresses" && (
            <div style={{ display: "grid", gap: "0.75rem" }}>
              {detailData.addresses.length === 0 ? <p className="muted-text">No saved addresses.</p> : detailData.addresses.map((a) => (
                <div key={a.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem" }}>
                  <strong>{a.full_name}</strong> ({a.phone}) {a.is_default ? <span className="badge badge-success">Default</span> : null}
                  <div>{a.line1}{a.line2 ? `, ${a.line2}` : ""}, {a.city}, {a.state} - {a.postal_code}</div>
                </div>
              ))}
            </div>
          )}

          {detailTab === "payments" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Order #</th><th>Provider</th><th>Amount</th><th>Status</th><th>Date</th></tr>
                </thead>
                <tbody>
                  {detailData.payments.length === 0 ? (
                    <tr><td colSpan={5} className="muted-text">No payment records.</td></tr>
                  ) : detailData.payments.map((p) => (
                    <tr key={p.id}>
                      <td>{p.order_number}</td>
                      <td>{p.provider}</td>
                      <td>{formatCurrency(p.amount)}</td>
                      <td>{p.status}</td>
                      <td>{p.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "loyalty" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Type</th><th>Points</th><th>Value</th><th>Reason</th><th>Date</th></tr>
                </thead>
                <tbody>
                  {!(detailData.loyalty?.ledger || []).length ? (
                    <tr><td colSpan={5} className="muted-text">No loyalty transactions.</td></tr>
                  ) : detailData.loyalty.ledger.map((l) => (
                    <tr key={l.id}>
                      <td>{l.entry_type}</td>
                      <td>{l.points_change > 0 ? `+${l.points_change}` : l.points_change}</td>
                      <td>{formatCurrency(l.rupee_value)}</td>
                      <td>{l.reason}</td>
                      <td>{l.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "discounts" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Offer</th><th>Code</th><th>Channel</th><th>Saved</th><th>Date</th></tr>
                </thead>
                <tbody>
                  {detailData.discounts.length === 0 ? (
                    <tr><td colSpan={5} className="muted-text">No discount redemptions.</td></tr>
                  ) : detailData.discounts.map((d) => (
                    <tr key={d.id}>
                      <td>{d.discount_name_snapshot}</td>
                      <td>{d.code || "-"}</td>
                      <td>{d.channel}</td>
                      <td>{formatCurrency(d.discount_amount)}</td>
                      <td>{d.redeemed_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "notifications" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Type</th><th>Title</th><th>Message</th><th>Read</th><th>Created</th></tr>
                </thead>
                <tbody>
                  {detailData.notifications.length === 0 ? (
                    <tr><td colSpan={5} className="muted-text">No notifications.</td></tr>
                  ) : detailData.notifications.map((n) => (
                    <tr key={n.id}>
                      <td>{n.notification_type}</td>
                      <td>{n.title}</td>
                      <td>{n.message}</td>
                      <td>{n.is_read ? "Read" : "Unread"}</td>
                      <td>{n.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "tickets" && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Ticket #</th><th>Category</th><th>Subject</th><th>Status</th><th>Created</th></tr>
                </thead>
                <tbody>
                  {detailData.tickets.length === 0 ? (
                    <tr><td colSpan={5} className="muted-text">No support tickets.</td></tr>
                  ) : detailData.tickets.map((t) => (
                    <tr key={t.id}>
                      <td>{t.ticket_number}</td>
                      <td>{t.category}</td>
                      <td>{t.subject}</td>
                      <td>{t.status}</td>
                      <td>{t.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {detailTab === "notes" && (
            <div style={{ display: "grid", gap: "0.75rem" }}>
              <p className="muted-text" style={{ margin: 0 }}>
                Internal administrative notes are private and never visible to customers. Do not store passwords or payment secrets.
              </p>
              <form onSubmit={handleAddNote} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <input
                  type="text"
                  placeholder="Add an internal note..."
                  value={newNote}
                  onChange={(e) => setNewNote(e.target.value)}
                  style={{ flex: 1, minWidth: 240 }}
                  required
                />
                <button type="submit" className="btn btn-primary btn-sm">Add Note</button>
              </form>
              {detailData.notes.length === 0 ? (
                <p className="muted-text">No internal notes yet.</p>
              ) : detailData.notes.map((n) => (
                <div key={n.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem", background: "#fffbeb" }}>
                  <div style={{ fontSize: "0.82rem" }} className="muted-text">
                    <strong>{n.created_by_name}</strong> · {n.created_at}
                  </div>
                  <div>{n.note}</div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
