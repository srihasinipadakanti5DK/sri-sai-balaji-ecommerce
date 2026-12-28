import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const ALLOWED_TRANSITIONS = {
  open: ["in_progress", "waiting_for_customer", "resolved", "closed"],
  in_progress: ["waiting_for_customer", "resolved", "closed"],
  waiting_for_customer: ["in_progress", "resolved", "closed"],
  resolved: ["closed", "open", "in_progress"],
  closed: [],
};

export default function AdminSupportPage() {
  const { t } = useLanguage();
  const [tickets, setTickets] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [selectedTicket, setSelectedTicket] = useState(null);
  const [messages, setMessages] = useState([]);
  const [replyText, setReplyText] = useState("");
  const [isInternalNote, setIsInternalNote] = useState(false);

  const loadTickets = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status", statusFilter);
      if (categoryFilter) params.set("category", categoryFilter);
      if (search.trim()) params.set("search", search.trim());
      const res = await apiRequest(`/api/admin/support/tickets?${params.toString()}`);
      setTickets(res.tickets || []);
    } catch (err) {
      setError(err.message || "Could not load support tickets.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, categoryFilter, search]);

  useEffect(() => {
    loadTickets();
  }, [loadTickets]);

  async function openTicket(ticketId) {
    setError("");
    try {
      const res = await apiRequest(`/api/admin/support/tickets/${ticketId}`);
      setSelectedTicket(res.ticket);
      setMessages(res.messages || []);
    } catch (err) {
      setError(err.message || "Could not load ticket details.");
    }
  }

  async function handlePostMessage(e) {
    e.preventDefault();
    if (!selectedTicket || !replyText.trim()) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/support/tickets/${selectedTicket.id}/messages`, {
        method: "POST",
        body: { message: replyText.trim(), is_internal_note: isInternalNote },
      });
      setReplyText("");
      setIsInternalNote(false);
      setSuccess(isInternalNote ? "Internal note saved." : "Reply sent to customer.");
      await Promise.all([openTicket(selectedTicket.id), loadTickets()]);
    } catch (err) {
      setError(err.message || "Could not post message.");
    }
  }

  async function handleStatusChange(newStatus) {
    if (!selectedTicket) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/support/tickets/${selectedTicket.id}/status`, {
        method: "PATCH",
        body: { status: newStatus },
      });
      setSuccess(`Ticket status updated to '${newStatus}'.`);
      await Promise.all([openTicket(selectedTicket.id), loadTickets()]);
    } catch (err) {
      setError(err.message || "Could not update ticket status.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}

      <section className="panel">
        <div className="panel-header" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
          <h2 style={{ margin: 0, marginRight: "auto" }}>{t("admin:supportDeskTitle")}</h2>
          <input
            type="text"
            placeholder="Search ticket #, subject, customer..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="in_progress">In Progress</option>
            <option value="waiting_for_customer">Waiting for Customer</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
            <option value="">All Categories</option>
            <option value="order_issue">Order Issue</option>
            <option value="delivery_issue">Delivery Issue</option>
            <option value="store_pickup_issue">Store Pickup Issue</option>
            <option value="payment_issue">Payment Issue</option>
            <option value="refund_issue">Refund Issue</option>
            <option value="product_issue">Product Issue</option>
            <option value="missing_or_damaged_item">Missing or Damaged Item</option>
            <option value="account_issue">Account Issue</option>
            <option value="discount_or_loyalty_issue">Discount or Loyalty Issue</option>
            <option value="other">Other</option>
          </select>
        </div>

        {loading ? (
          <p className="muted-text">Loading tickets...</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ticket #</th>
                  <th>Customer</th>
                  <th>Category</th>
                  <th>Subject</th>
                  <th>Order</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {tickets.length === 0 ? (
                  <tr><td colSpan={7} className="muted-text">No support tickets found.</td></tr>
                ) : tickets.map((t) => (
                  <tr key={t.id}>
                    <td><strong>{t.ticket_number}</strong></td>
                    <td>{t.customer_name}</td>
                    <td>{t.category.replace(/_/g, " ")}</td>
                    <td>{t.subject}</td>
                    <td>{t.order_number || "-"}</td>
                    <td><span className="badge">{t.status}</span></td>
                    <td>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => openTicket(t.id)}>
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedTicket && (
        <section className="panel">
          <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem" }}>
            <div>
              <h2 style={{ margin: 0 }}>{selectedTicket.ticket_number}: {selectedTicket.subject}</h2>
              <p className="muted-text" style={{ margin: "0.25rem 0 0" }}>
                Customer: {selectedTicket.customer_name} ({selectedTicket.customer_email}) · Status: <strong>{selectedTicket.status}</strong>
                {selectedTicket.order_number ? ` · Order ${selectedTicket.order_number}` : ""}
              </p>
            </div>
            <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", alignItems: "center" }}>
              {(ALLOWED_TRANSITIONS[selectedTicket.status] || []).map((st) => (
                <button
                  key={st}
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleStatusChange(st)}
                >
                  Mark {st.replace(/_/g, " ")}
                </button>
              ))}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedTicket(null)}>
                Close
              </button>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem", marginBottom: "1rem" }}>
            {messages.map((m) => (
              <div
                key={m.id}
                style={{
                  border: "1px solid #e2e8f0",
                  borderRadius: 8,
                  padding: "0.75rem",
                  background: m.is_internal_note ? "#fffbeb" : m.sender_role === "admin" ? "#f0fdf4" : "#ffffff",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem" }} className="muted-text">
                  <span>
                    <strong>{m.sender_name}</strong> ({m.sender_role})
                    {m.is_internal_note ? " · PRIVATE INTERNAL NOTE" : ""}
                  </span>
                  <span>{m.created_at}</span>
                </div>
                <p style={{ margin: "0.35rem 0 0" }}>{m.message}</p>
              </div>
            ))}
          </div>

          <form onSubmit={handlePostMessage} style={{ display: "grid", gap: "0.65rem" }}>
            <textarea
              rows={3}
              placeholder={isInternalNote ? "Write a private internal note (never visible to customer)..." : "Write a reply to the customer..."}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              required
            />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={isInternalNote}
                  onChange={(e) => setIsInternalNote(e.target.checked)}
                />
                <span>Save as private internal note</span>
              </label>
              <button type="submit" className="btn btn-primary btn-sm">
                {isInternalNote ? "Add Internal Note" : "Send Reply"}
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  );
}
