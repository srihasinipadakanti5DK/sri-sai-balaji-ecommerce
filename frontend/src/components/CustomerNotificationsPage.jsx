import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";

function formatDate(val) {
  if (!val) return "";
  try {
    return new Date(val.replace(" ", "T") + (val.includes("Z") ? "" : "Z")).toLocaleString("en-IN", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return val;
  }
}

export default function CustomerNotificationsPage({ navigate }) {
  const { user, logout } = useAuth();
  const { t } = useLanguage();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [prefs, setPrefs] = useState(null);
  const [policyNote, setPolicyNote] = useState("");
  const [savingPrefs, setSavingPrefs] = useState(false);

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError("");
    try {
      const [listRes, prefRes] = await Promise.all([
        apiRequest(`/api/notifications?unread_only=${unreadOnly ? "true" : "false"}&limit=50`),
        apiRequest("/api/notifications/preferences"),
      ]);
      setNotifications(listRes.notifications || []);
      setUnreadCount(listRes.unread_count || 0);
      setPrefs(prefRes.preferences || null);
      setPolicyNote(prefRes.policy || "");
    } catch (err) {
      setError(err.message || "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }, [user, unreadOnly]);

  useEffect(() => {
    if (user) {
      loadData();
    } else {
      setLoading(false);
    }
  }, [user, loadData]);

  async function handleMarkRead(notif, openTarget = false) {
    setError("");
    try {
      if (!notif.is_read) {
        await apiRequest(`/api/notifications/${notif.id}/read`, { method: "PATCH" });
        setNotifications((prev) =>
          prev.map((item) => (item.id === notif.id ? { ...item, is_read: 1 } : item))
        );
        setUnreadCount((c) => Math.max(0, c - 1));
      }
      if (openTarget && notif.action_url && notif.action_url.startsWith("/")) {
        navigate(notif.action_url);
      }
    } catch (err) {
      setError(err.message || "Could not mark notification as read.");
    }
  }

  async function handleMarkAllRead() {
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((item) => ({ ...item, is_read: 1 })));
      setUnreadCount(0);
      setSuccess(`Marked ${res.marked_count || 0} notification(s) as read.`);
    } catch (err) {
      setError(err.message || "Could not mark all notifications as read.");
    }
  }

  async function handleSavePreferences(e) {
    e.preventDefault();
    if (!prefs) return;
    setSavingPrefs(true);
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/notifications/preferences", {
        method: "PUT",
        body: {
          in_app_enabled: Boolean(prefs.in_app_enabled),
          email_enabled: Boolean(prefs.email_enabled),
          sms_enabled: Boolean(prefs.sms_enabled),
          whatsapp_enabled: Boolean(prefs.whatsapp_enabled),
          order_updates_enabled: Boolean(prefs.order_updates_enabled),
          payment_updates_enabled: Boolean(prefs.payment_updates_enabled),
          promotional_updates_enabled: Boolean(prefs.promotional_updates_enabled),
          loyalty_updates_enabled: Boolean(prefs.loyalty_updates_enabled),
        },
      });
      setPrefs(res.preferences);
      setSuccess("Notification preferences saved.");
    } catch (err) {
      setError(err.message || "Could not save notification preferences.");
    } finally {
      setSavingPrefs(false);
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
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>
              {t("orders_account:backToStore")}
            </button>
          </div>
        </header>
        <main className="store-main">
          <section className="panel" style={{ maxWidth: 520, margin: "2rem auto", textAlign: "center" }}>
            <h2>{t("orders_account:signInNotifications")}</h2>
            <p className="muted-text">
              Track your order updates, payment confirmations, loyalty rewards, and store announcements.
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/login", { redirectTo: "/notifications" })}
            >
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
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>
            {t("orders_account:storefront")}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/orders")}>
            {t("common:myOrders")}
          </button>
          <span className="user-pill">{user.name}</span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>
            {t("common:logout")}
          </button>
        </div>
      </header>

      <main className="store-main" style={{ display: "grid", gap: "1.25rem", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", alignItems: "start" }}>
        <section className="panel" style={{ gridColumn: "1 / -1" }}>
          <div className="panel-header" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "0.75rem" }}>
            <div>
              <h1 style={{ margin: 0, fontSize: "1.35rem" }}>
                {t("orders_account:notificationsTitle")} {unreadCount > 0 ? `(${unreadCount})` : ""}
              </h1>
              <p className="muted-text" style={{ margin: "0.25rem 0 0" }}>
                Order status, payment verification, delivery timing, and loyalty updates from Sri Sai Balaji.
              </p>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              <button
                type="button"
                className={`btn btn-sm ${unreadOnly ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setUnreadOnly((v) => !v)}
              >
                {unreadOnly ? t("orders_account:showingUnreadOnly") : t("orders_account:showUnreadOnly")}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleMarkAllRead}
                disabled={unreadCount === 0}
              >
                {t("orders_account:markAllRead")}
              </button>
            </div>
          </div>

          {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
          {success && <div className="alert-banner alert-success" role="status">{success}</div>}

          {loading ? (
            <p className="muted-text">{t("common:loading")}</p>
          ) : notifications.length === 0 ? (
            <div style={{ padding: "1.5rem 0", textAlign: "center" }}>
              <p className="muted-text">
                {t("orders_account:noNotifications")}
              </p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {notifications.map((n) => (
                <article
                  key={n.id}
                  style={{
                    border: "1px solid #e2e8f0",
                    borderLeft: n.is_read ? "4px solid #cbd5e1" : "4px solid #15803d",
                    borderRadius: 8,
                    padding: "0.85rem 1rem",
                    background: n.is_read ? "#ffffff" : "#f0fdf4",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.4rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", flexWrap: "wrap" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                      <strong>{n.title}</strong>
                      {!n.is_read && <span className="badge badge-success">New</span>}
                      <span className="badge">{n.category}</span>
                    </div>
                    <span className="muted-text" style={{ fontSize: "0.82rem" }}>
                      {formatDate(n.created_at)}
                    </span>
                  </div>
                  <p style={{ margin: 0, color: "#334155", lineHeight: 1.45 }}>{n.message}</p>
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.25rem" }}>
                    {n.action_url && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => handleMarkRead(n, true)}
                      >
                        {t("orders_account:viewDetails")}
                      </button>
                    )}
                    {!n.is_read && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => handleMarkRead(n, false)}
                      >
                        {t("orders_account:markAsRead")}
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {prefs && (
          <section className="panel" style={{ gridColumn: "1 / -1" }}>
            <h2 style={{ marginTop: 0, fontSize: "1.15rem" }}>{t("orders_account:notificationPrefs")}</h2>
            {policyNote && (
              <p className="muted-text" style={{ fontSize: "0.88rem", marginBottom: "0.75rem" }}>
                {policyNote}
              </p>
            )}
            <form onSubmit={handleSavePreferences} style={{ display: "grid", gap: "0.75rem", maxWidth: 640 }}>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <input
                  type="checkbox"
                  checked={Boolean(prefs.promotional_updates_enabled)}
                  onChange={(e) => setPrefs({ ...prefs, promotional_updates_enabled: e.target.checked ? 1 : 0 })}
                />
                <span>Receive promotional offers &amp; store announcements (opt-in)</span>
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <input
                  type="checkbox"
                  checked={Boolean(prefs.loyalty_updates_enabled)}
                  onChange={(e) => setPrefs({ ...prefs, loyalty_updates_enabled: e.target.checked ? 1 : 0 })}
                />
                <span>Receive loyalty points earned &amp; redeemed updates</span>
              </label>
              <hr style={{ border: "none", borderTop: "1px solid #e2e8f0", margin: "0.25rem 0" }} />
              <strong style={{ fontSize: "0.92rem" }}>Optional External Channels (when enabled by store)</strong>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <input
                  type="checkbox"
                  checked={Boolean(prefs.email_enabled)}
                  onChange={(e) => setPrefs({ ...prefs, email_enabled: e.target.checked ? 1 : 0 })}
                />
                <span>Email updates</span>
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <input
                  type="checkbox"
                  checked={Boolean(prefs.sms_enabled)}
                  onChange={(e) => setPrefs({ ...prefs, sms_enabled: e.target.checked ? 1 : 0 })}
                />
                <span>SMS updates</span>
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <input
                  type="checkbox"
                  checked={Boolean(prefs.whatsapp_enabled)}
                  onChange={(e) => setPrefs({ ...prefs, whatsapp_enabled: e.target.checked ? 1 : 0 })}
                />
                <span>WhatsApp Business updates</span>
              </label>
              <div>
                <button type="submit" className="btn btn-primary btn-sm" disabled={savingPrefs}>
                  {savingPrefs ? t("common:loading") : t("orders_account:savePreferences")}
                </button>
              </div>
            </form>
          </section>
        )}
      </main>
    </div>
  );
}
