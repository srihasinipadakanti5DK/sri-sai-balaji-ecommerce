import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";

const CATEGORIES = [
  ["order_issue", "Order issue"],
  ["delivery_issue", "Delivery issue"],
  ["store_pickup_issue", "Store pickup issue"],
  ["payment_issue", "Payment issue"],
  ["refund_issue", "Refund issue"],
  ["product_issue", "Product issue"],
  ["missing_or_damaged_item", "Missing or damaged item"],
  ["account_issue", "Account issue"],
  ["discount_or_loyalty_issue", "Discount or loyalty issue"],
  ["other", "Other"],
];

export default function CustomerSupportPage({ navigate }) {
  const { user, logout } = useAuth();
  const { t } = useLanguage();
  const [tickets, setTickets] = useState([]);
  const [orders, setOrders] = useState([]);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [messages, setMessages] = useState([]);

  const [form, setForm] = useState({
    category: "order_issue",
    subject: "",
    description: "",
    order_id: "",
    contact_preference: "in_app",
  });
  const [replyText, setReplyText] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError("");
    try {
      const [tRes, oRes] = await Promise.all([
        apiRequest("/api/support/tickets"),
        apiRequest("/api/orders"),
      ]);
      setTickets(tRes.tickets || []);
      setOrders(oRes.orders || []);
    } catch (err) {
      setError(err.message || "Could not load support desk.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (user) loadData();
    else setLoading(false);
  }, [user, loadData]);

  async function openTicket(ticketId) {
    setError("");
    try {
      const res = await apiRequest(`/api/support/tickets/${ticketId}`);
      setSelectedTicket(res.ticket);
      setMessages(res.messages || []);
    } catch (err) {
      setError(err.message || "Could not load ticket conversation.");
    }
  }

  async function handleCreateTicket(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const payload = {
        category: form.category,
        subject: form.subject.trim(),
        description: form.description.trim(),
        order_id: form.order_id ? Number(form.order_id) : null,
        contact_preference: form.contact_preference,
      };
      const res = await apiRequest("/api/support/tickets", { method: "POST", body: payload });
      setSuccess(`Support ticket ${res.ticket.ticket_number} submitted.`);
      setForm({ category: "order_issue", subject: "", description: "", order_id: "", contact_preference: "in_app" });
      await loadData();
      await openTicket(res.ticket.id);
    } catch (err) {
      setError(err.message || "Could not submit support ticket.");
    }
  }

  async function handleReply(e) {
    e.preventDefault();
    if (!selectedTicket || !replyText.trim()) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/support/tickets/${selectedTicket.id}/messages`, {
        method: "POST",
        body: { message: replyText.trim() },
      });
      setReplyText("");
      setSuccess("Reply sent.");
      await Promise.all([openTicket(selectedTicket.id), loadData()]);
    } catch (err) {
      setError(err.message || "Could not send reply.");
    }
  }

  async function handleReopen() {
    if (!selectedTicket) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/support/tickets/${selectedTicket.id}/reopen`, { method: "POST" });
      setSuccess("Ticket reopened.");
      await Promise.all([openTicket(selectedTicket.id), loadData()]);
    } catch (err) {
      setError(err.message || "Could not reopen ticket.");
    }
  }

  if (!user) {
    return (
      <div className="store-shell">
        <header className="store-header">
          <div className="store-brand" onClick={() => navigate("/")} style={{ cursor: "pointer" }}>
            <div className="brand-badge" aria-hidden="true">SB</div>
            <div>
              <strong>{t("common:storeName")}</strong>
              <span className="store-sub">{t("common:storeLocation")}</span>
            </div>
          </div>
          <div className="store-actions">
            <LanguageSwitcher />
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>{t("orders_account:backToStore")}</button>
          </div>
        </header>
        <main className="store-main">
          <section className="panel" style={{ maxWidth: 500, margin: "2rem auto", textAlign: "center" }}>
            <h2>{t("orders_account:signInSupport")}</h2>
            <button type="button" className="btn btn-primary" onClick={() => navigate("/login", { redirectTo: "/support" })}>
              {t("common:login")}
            </button>
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="store-shell">
      <header className="store-header">
        <div className="store-brand" onClick={() => navigate("/")} style={{ cursor: "pointer" }}>
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <strong>{t("common:storeName")}</strong>
            <span className="store-sub">{t("common:storeLocation")}</span>
          </div>
        </div>
        <div className="store-actions">
          <LanguageSwitcher />
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>{t("orders_account:storefront")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/account")}>{t("common:account")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/orders")}>{t("common:myOrders")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>{t("common:logout")}</button>
        </div>
      </header>

      <main className="store-main" style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: "1rem" }}>
        {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
        {success && <div className="alert-banner alert-success" role="status">{success}</div>}

        <section className="panel" style={{ minWidth: 0 }}>
          <h1 style={{ marginTop: 0, fontSize: "1.3rem" }}>{t("orders_account:supportDeskTitle")}</h1>
          <div className="alert-banner" style={{ background: "#fef3c7", color: "#92400e", border: "1px solid #f59e0b", marginBottom: "0.85rem" }}>
            {t("orders_account:securityWarning")}
          </div>

          <form onSubmit={handleCreateTicket} style={{ display: "grid", gap: "0.75rem", maxWidth: 640 }}>
            <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))" }}>
              <label>
                Category
                <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} style={{ width: "100%" }}>
                  {CATEGORIES.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                </select>
              </label>
              <label>
                Related Order (Optional)
                <select value={form.order_id} onChange={(e) => setForm({ ...form, order_id: e.target.value })} style={{ width: "100%" }}>
                  <option value="">None</option>
                  {orders.map((o) => (
                    <option key={o.id} value={o.id}>{o.order_number} ({o.order_status})</option>
                  ))}
                </select>
              </label>
            </div>
            <label>
              Subject
              <input
                type="text"
                value={form.subject}
                onChange={(e) => setForm({ ...form, subject: e.target.value })}
                required
                minLength={3}
                placeholder="Brief summary of your question or issue"
                style={{ width: "100%" }}
              />
            </label>
            <label>
              Description
              <textarea
                rows={3}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                required
                minLength={5}
                placeholder="Describe how our store team can help you..."
                style={{ width: "100%" }}
              />
            </label>
            <div>
              <button type="submit" className="btn btn-primary btn-sm">{t("orders_account:submitTicket")}</button>
            </div>
          </form>
        </section>

        <section className="panel" style={{ minWidth: 0 }}>
          <h2 style={{ marginTop: 0 }}>{t("orders_account:myTickets")}</h2>
          {loading ? <p className="muted-text">{t("common:loading")}</p> : tickets.length === 0 ? (
            <p className="muted-text">{t("orders_account:noTickets")}</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead><tr><th>Ticket #</th><th>Category</th><th>Subject</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>
                  {tickets.map((t) => (
                    <tr key={t.id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{t.category.replace(/_/g, " ")}</td>
                      <td>{t.subject}</td>
                      <td><span className="badge">{t.status}</span></td>
                      <td>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => openTicket(t.id)}>View</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {selectedTicket && (
          <section className="panel" style={{ minWidth: 0 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <div>
                <h2 style={{ margin: 0 }}>{selectedTicket.ticket_number}: {selectedTicket.subject}</h2>
                <span className="muted-text">Status: <strong>{selectedTicket.status}</strong></span>
              </div>
              {selectedTicket.status === "resolved" && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={handleReopen}>{t("orders_account:reopenTicket")}</button>
              )}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", margin: "1rem 0" }}>
              {messages.map((m) => (
                <div key={m.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem", background: m.sender_role === "admin" ? "#f0fdf4" : "#ffffff" }}>
                  <div className="muted-text" style={{ fontSize: "0.82rem" }}>
                    <strong>{m.sender_name}</strong> · {m.created_at}
                  </div>
                  <p style={{ margin: "0.3rem 0 0" }}>{m.message}</p>
                </div>
              ))}
            </div>
            {selectedTicket.status !== "closed" && (
              <form onSubmit={handleReply} style={{ display: "grid", gap: "0.5rem" }}>
                <textarea
                  rows={2}
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder="Write a reply..."
                  required
                />
                <div>
                  <button type="submit" className="btn btn-primary btn-sm">{t("orders_account:sendReply")}</button>
                </div>
              </form>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
