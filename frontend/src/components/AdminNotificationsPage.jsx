import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminNotificationsPage() {
  const { t } = useLanguage();
  const [tab, setTab] = useState("history");
  const [summary, setSummary] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [outbox, setOutbox] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [providers, setProviders] = useState(null);
  const [customers, setCustomers] = useState([]);

  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [outboxStatusFilter, setOutboxStatusFilter] = useState("");

  const [editingTpl, setEditingTpl] = useState(null);
  const [previewResult, setPreviewResult] = useState(null);

  const [annForm, setAnnForm] = useState({
    title: "",
    message: "",
    category: "promotional",
    audience: "all_opted_in",
    customer_ids: [],
    channels: ["in_app"],
  });
  const [annConfirm, setAnnConfirm] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadSummaryAndProviders = useCallback(async () => {
    try {
      const [sumRes, provRes] = await Promise.all([
        apiRequest("/api/admin/notifications/summary"),
        apiRequest("/api/admin/notifications/providers/status"),
      ]);
      setSummary(sumRes.summary || null);
      setProviders(provRes.providers || null);
    } catch (err) {
      setError(err.message || "Could not load notification summary.");
    }
  }, []);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      if (typeFilter) params.set("notification_type", typeFilter);
      params.set("limit", "50");
      const res = await apiRequest(`/api/admin/notifications?${params.toString()}`);
      setNotifications(res.notifications || []);
    } catch (err) {
      setError(err.message || "Could not load notification history.");
    } finally {
      setLoading(false);
    }
  }, [search, dateFrom, dateTo, typeFilter]);

  const loadOutbox = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (outboxStatusFilter) params.set("status", outboxStatusFilter);
      params.set("limit", "60");
      const res = await apiRequest(`/api/admin/notifications/outbox?${params.toString()}`);
      setOutbox(res.outbox || []);
    } catch (err) {
      setError(err.message || "Could not load outbox queue.");
    } finally {
      setLoading(false);
    }
  }, [outboxStatusFilter]);

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest("/api/admin/notifications/templates");
      setTemplates(res.templates || []);
    } catch (err) {
      setError(err.message || "Could not load templates.");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadCustomers = useCallback(async () => {
    try {
      const res = await apiRequest("/api/admin/users");
      setCustomers((res.users || []).filter((u) => u.role === "customer" && u.is_active));
    } catch {
      // Optional for announcement audience selector
    }
  }, []);

  useEffect(() => {
    loadSummaryAndProviders();
    loadCustomers();
  }, [loadSummaryAndProviders, loadCustomers]);

  useEffect(() => {
    if (tab === "history") loadHistory();
    else if (tab === "outbox") loadOutbox();
    else if (tab === "templates") loadTemplates();
  }, [tab, loadHistory, loadOutbox, loadTemplates]);

  async function handleRetryOutbox(id) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/notifications/outbox/${id}/retry`, { method: "POST" });
      setSuccess(`Outbox #${id} queued for retry.`);
      await Promise.all([loadOutbox(), loadSummaryAndProviders()]);
    } catch (err) {
      setError(err.message || "Could not retry outbox entry.");
    }
  }

  async function handleCancelOutbox(id) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/notifications/outbox/${id}/cancel`, { method: "POST" });
      setSuccess(`Outbox #${id} cancelled.`);
      await Promise.all([loadOutbox(), loadSummaryAndProviders()]);
    } catch (err) {
      setError(err.message || "Could not cancel outbox entry.");
    }
  }

  async function handleProcessOutbox() {
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/admin/notifications/outbox/process", { method: "POST" });
      setSuccess(`Processed ${res.claimed} outbox item(s): ${res.sent} sent, ${res.failed} failed, ${res.permanently_failed} permanently failed.`);
      await Promise.all([loadOutbox(), loadSummaryAndProviders()]);
    } catch (err) {
      setError(err.message || "Could not process outbox.");
    }
  }

  async function handleSaveTemplate(e) {
    e.preventDefault();
    if (!editingTpl) return;
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/notifications/templates/${editingTpl.id}`, {
        method: "PUT",
        body: {
          subject: editingTpl.subject,
          body: editingTpl.body,
          is_active: Boolean(editingTpl.is_active),
        },
      });
      setSuccess(`Template '${editingTpl.template_key}' saved.`);
      setEditingTpl(null);
      setPreviewResult(null);
      await loadTemplates();
    } catch (err) {
      setError(err.message || "Could not update template.");
    }
  }

  async function handlePreviewTemplate() {
    if (!editingTpl) return;
    setError("");
    try {
      const res = await apiRequest(`/api/admin/notifications/templates/${editingTpl.id}/preview`, {
        method: "POST",
        body: { subject: editingTpl.subject, body: editingTpl.body, variables: {} },
      });
      setPreviewResult(res);
    } catch (err) {
      setError(err.message || "Template preview failed.");
    }
  }

  async function handleSendAnnouncement(e) {
    e.preventDefault();
    if (!annConfirm) {
      setAnnConfirm(true);
      return;
    }
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/admin/notifications/announcement", {
        method: "POST",
        body: annForm,
      });
      setSuccess(res.message || "Announcement sent.");
      setAnnForm({
        title: "",
        message: "",
        category: "promotional",
        audience: "all_opted_in",
        customer_ids: [],
        channels: ["in_app"],
      });
      setAnnConfirm(false);
      await loadSummaryAndProviders();
    } catch (err) {
      setError(err.message || "Could not send announcement.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}

      {summary && (
        <section className="kpi-grid" aria-label="Notification summary">
          <div className="kpi-card">
            <span className="kpi-label">Total Notifications</span>
            <strong className="kpi-value">{summary.total_notifications}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">In-App Unread</span>
            <strong className="kpi-value">{summary.in_app_unread_count}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Outbox Sent</span>
            <strong className="kpi-value">{summary.sent_messages}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Outbox Pending</span>
            <strong className="kpi-value">{summary.pending_messages}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Outbox Failed</span>
            <strong className="kpi-value">{summary.failed_messages}</strong>
          </div>
        </section>
      )}

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {[
          ["history", "Notification History"],
          ["outbox", "Outbox & Failures"],
          ["templates", "Templates"],
          ["providers", "Provider Status"],
          ["announce", "Send Announcement"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`btn btn-sm ${tab === key ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "history" && (
        <section className="panel">
          <div className="panel-header" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
            <h2 style={{ margin: 0, marginRight: "auto" }}>{t("admin:notificationsHistoryTitle")}</h2>
            <input
              type="text"
              placeholder="Search title, message, customer..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
            <input
              type="text"
              placeholder="Type (e.g. order_placed)"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            />
            <button type="button" className="btn btn-primary btn-sm" onClick={loadHistory}>
              Filter
            </button>
          </div>

          {loading ? (
            <p className="muted-text">Loading history...</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Recipient</th>
                    <th>Type</th>
                    <th>Title &amp; Message</th>
                    <th>Status</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {notifications.length === 0 ? (
                    <tr><td colSpan={6} className="muted-text">No notifications found.</td></tr>
                  ) : notifications.map((n) => (
                    <tr key={n.id}>
                      <td>#{n.id}</td>
                      <td>{n.user_name} ({n.user_role})</td>
                      <td><span className="badge">{n.notification_type}</span></td>
                      <td>
                        <strong>{n.title}</strong>
                        <div className="muted-text" style={{ fontSize: "0.85rem" }}>{n.message}</div>
                      </td>
                      <td>{n.is_read ? "Read" : "Unread"}</td>
                      <td>{n.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "outbox" && (
        <section className="panel">
          <div className="panel-header" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
            <h2 style={{ margin: 0, marginRight: "auto" }}>Outbox &amp; Failed Deliveries</h2>
            <select value={outboxStatusFilter} onChange={(e) => setOutboxStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="sent">Sent</option>
              <option value="failed">Failed</option>
              <option value="permanently_failed">Permanently Failed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadOutbox}>Refresh</button>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleProcessOutbox}>
              Process Pending Outbox
            </button>
          </div>
          {loading ? (
            <p className="muted-text">Loading outbox...</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Channel</th>
                    <th>Recipient</th>
                    <th>Event</th>
                    <th>Status</th>
                    <th>Attempts</th>
                    <th>Last Error</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {outbox.length === 0 ? (
                    <tr><td colSpan={8} className="muted-text">No outbox records found.</td></tr>
                  ) : outbox.map((o) => (
                    <tr key={o.id}>
                      <td>#{o.id}</td>
                      <td>{o.channel}</td>
                      <td>{o.recipient || "-"}</td>
                      <td>{o.event_type}</td>
                      <td><span className="badge">{o.status}</span></td>
                      <td>{o.attempt_count}/{o.max_attempts}</td>
                      <td style={{ maxWidth: 260, fontSize: "0.85rem" }}>{o.last_error || "-"}</td>
                      <td style={{ display: "flex", gap: "0.35rem" }}>
                        {(o.status === "failed" || o.status === "permanently_failed") && o.channel !== "in_app" && (
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => handleRetryOutbox(o.id)}>
                            Retry
                          </button>
                        )}
                        {o.status !== "sent" && o.status !== "cancelled" && (
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleCancelOutbox(o.id)}>
                            Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "templates" && (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>{t("admin:templatesTitle")}</h2>
          {editingTpl && (
            <form onSubmit={handleSaveTemplate} style={{ marginBottom: "1rem", padding: "1rem", border: "1px solid #cbd5e1", borderRadius: 8, display: "grid", gap: "0.65rem" }}>
              <strong>Editing: {editingTpl.template_key} ({editingTpl.channel})</strong>
              <label>
                Subject
                <input
                  type="text"
                  value={editingTpl.subject}
                  onChange={(e) => setEditingTpl({ ...editingTpl, subject: e.target.value })}
                  required
                  style={{ width: "100%" }}
                />
              </label>
              <label>
                Body
                <textarea
                  rows={3}
                  value={editingTpl.body}
                  onChange={(e) => setEditingTpl({ ...editingTpl, body: e.target.value })}
                  required
                  style={{ width: "100%" }}
                />
              </label>
              <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={Boolean(editingTpl.is_active)}
                  onChange={(e) => setEditingTpl({ ...editingTpl, is_active: e.target.checked ? 1 : 0 })}
                />
                <span>Active</span>
              </label>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <button type="submit" className="btn btn-primary btn-sm">Save Template</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={handlePreviewTemplate}>Preview Sample</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setEditingTpl(null); setPreviewResult(null); }}>Cancel</button>
              </div>
              {previewResult && (
                <div style={{ background: "#f8fafc", padding: "0.75rem", borderRadius: 6 }}>
                  <div><strong>Preview Subject:</strong> {previewResult.rendered_subject}</div>
                  <div><strong>Preview Body:</strong> {previewResult.rendered_body}</div>
                </div>
              )}
            </form>
          )}
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Key</th>
                  <th>Channel</th>
                  <th>Category</th>
                  <th>Subject</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {templates.map((t) => (
                  <tr key={t.id}>
                    <td><code>{t.template_key}</code></td>
                    <td>{t.channel}</td>
                    <td>{t.category}</td>
                    <td>{t.subject}</td>
                    <td>{t.is_active ? "Active" : "Inactive"}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => { setEditingTpl({ ...t }); setPreviewResult(null); }}
                      >
                        Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "providers" && providers && (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>Messaging Provider Configuration Status</h2>
          <p className="muted-text">
            External providers are configured exclusively via backend environment variables. Credentials are never exposed in the browser.
          </p>
          <div className="kpi-grid">
            {Object.entries(providers).map(([key, info]) => (
              <div className="kpi-card" key={key}>
                <span className="kpi-label" style={{ textTransform: "uppercase" }}>{key}</span>
                <strong className="kpi-value" style={{ fontSize: "1.05rem" }}>
                  {info.configured ? "Configured" : "Not Configured"}
                </strong>
                <span className="muted-text" style={{ fontSize: "0.82rem" }}>{info.note}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {tab === "announce" && (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>Send Store Announcement</h2>
          <p className="muted-text">
            Promotional announcements are delivered only to customers who opted in to promotional updates.
          </p>
          <form onSubmit={handleSendAnnouncement} style={{ display: "grid", gap: "0.75rem", maxWidth: 640 }}>
            <label>
              Title
              <input
                type="text"
                value={annForm.title}
                onChange={(e) => { setAnnForm({ ...annForm, title: e.target.value }); setAnnConfirm(false); }}
                required
                minLength={3}
                style={{ width: "100%" }}
              />
            </label>
            <label>
              Message
              <textarea
                rows={4}
                value={annForm.message}
                onChange={(e) => { setAnnForm({ ...annForm, message: e.target.value }); setAnnConfirm(false); }}
                required
                minLength={5}
                style={{ width: "100%" }}
              />
            </label>
            <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
              <label>
                Category
                <select
                  value={annForm.category}
                  onChange={(e) => { setAnnForm({ ...annForm, category: e.target.value }); setAnnConfirm(false); }}
                  style={{ width: "100%" }}
                >
                  <option value="promotional">Promotional (Opted-in only)</option>
                  <option value="transactional">Important Store Notice</option>
                </select>
              </label>
              <label>
                Audience
                <select
                  value={annForm.audience}
                  onChange={(e) => { setAnnForm({ ...annForm, audience: e.target.value }); setAnnConfirm(false); }}
                  style={{ width: "100%" }}
                >
                  <option value="all_opted_in">All Eligible Customers</option>
                  <option value="recent_customers">Customers With Orders</option>
                  <option value="selected">Selected Customers</option>
                </select>
              </label>
            </div>
            {annForm.audience === "selected" && (
              <label>
                Select Customers
                <select
                  multiple
                  value={annForm.customer_ids.map(String)}
                  onChange={(e) =>
                    setAnnForm({
                      ...annForm,
                      customer_ids: Array.from(e.target.selectedOptions).map((opt) => Number(opt.value)),
                    })
                  }
                  style={{ width: "100%", minHeight: 110 }}
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.email})
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div style={{ background: "#f8fafc", padding: "0.75rem", borderRadius: 6, border: "1px solid #e2e8f0" }}>
              <strong>Preview:</strong>
              <div>{annForm.title || "(Title)"}</div>
              <div className="muted-text">{annForm.message || "(Message)"}</div>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <button type="submit" className="btn btn-primary">
                {annConfirm ? "Confirm & Send Announcement" : "Review & Send"}
              </button>
              {annConfirm && (
                <button type="button" className="btn btn-secondary" onClick={() => setAnnConfirm(false)}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </section>
      )}
    </div>
  );
}
