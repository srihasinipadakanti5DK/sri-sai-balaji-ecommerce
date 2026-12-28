import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";

export default function CustomerAccountPage({ navigate }) {
  const { user, logout, refreshUser } = useAuth();
  const { language, setLanguage, t, formatCurrency } = useLanguage();
  const [tab, setTab] = useState("profile");
  const [profileForm, setProfileForm] = useState({ name: "", phone: "", preferred_language: language });
  const [addresses, setAddresses] = useState([]);
  const [orders, setOrders] = useState([]);
  const [loyalty, setLoyalty] = useState({ balance: 0, ledger: [] });
  const [discounts, setDiscounts] = useState([]);

  const [addrForm, setAddrForm] = useState({
    id: null,
    full_name: "",
    phone: "",
    line1: "",
    line2: "",
    city: "Medak",
    state: "Telangana",
    postal_code: "502110",
    country: "India",
    is_default: false,
  });
  const [showAddrForm, setShowAddrForm] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadAccountData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError("");
    try {
      const [meRes, addrRes, ordRes, loyRes, discRes] = await Promise.all([
        apiRequest("/api/users/me"),
        apiRequest("/api/addresses"),
        apiRequest("/api/orders"),
        apiRequest("/api/loyalty/me"),
        apiRequest("/api/discounts/available"),
      ]);
      const me = meRes.user || user;
      setProfileForm({
        name: me.name || "",
        phone: me.phone || "",
        preferred_language: me.preferred_language || "te-IN",
      });
      setAddresses(addrRes.addresses || []);
      setOrders(ordRes.orders || []);
      setLoyalty({ balance: loyRes.balance || 0, ledger: loyRes.ledger || [] });
      setDiscounts(discRes.discounts || []);
    } catch (err) {
      setError(err.message || "Could not load account details.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (user) loadAccountData();
    else setLoading(false);
  }, [user, loadAccountData]);

  async function handleSaveProfile(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      await apiRequest("/api/users/me/profile", {
        method: "PUT",
        body: {
          name: profileForm.name.trim(),
          phone: profileForm.phone.trim() || null,
          preferred_language: profileForm.preferred_language || language,
        },
      });
      if (profileForm.preferred_language) {
        setLanguage(profileForm.preferred_language);
      }
      await refreshUser();
      setSuccess(t("orders_account.profileTitle"));
    } catch (err) {
      setError(err.message || "Could not update profile.");
    }
  }

  async function handleSaveAddress(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const payload = {
        full_name: addrForm.full_name.trim(),
        phone: addrForm.phone.trim(),
        line1: addrForm.line1.trim(),
        line2: addrForm.line2.trim() || null,
        city: addrForm.city.trim(),
        state: addrForm.state.trim(),
        postal_code: addrForm.postal_code.trim(),
        country: addrForm.country.trim() || "India",
        is_default: Boolean(addrForm.is_default),
      };
      if (addrForm.id) {
        await apiRequest(`/api/addresses/${addrForm.id}`, { method: "PUT", body: payload });
        setSuccess("Address updated.");
      } else {
        await apiRequest("/api/addresses", { method: "POST", body: payload });
        setSuccess("Address added.");
      }
      setShowAddrForm(false);
      setAddrForm({
        id: null, full_name: "", phone: "", line1: "", line2: "",
        city: "Medak", state: "Telangana", postal_code: "502110", country: "India", is_default: false,
      });
      await loadAccountData();
    } catch (err) {
      setError(err.message || "Could not save address.");
    }
  }

  async function handleDeleteAddress(id) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/addresses/${id}`, { method: "DELETE" });
      setSuccess("Address removed.");
      await loadAccountData();
    } catch (err) {
      setError(err.message || "Could not delete address.");
    }
  }

  if (!user) {
    return (
      <div className="store-shell">
        <header className="store-header">
          <div className="store-brand" onClick={() => navigate("/")} style={{ cursor: "pointer" }}>
            <div className="brand-badge" aria-hidden="true">SB</div>
            <div>
              <strong>Sri Sai Balaji Kirana &amp; General Stores</strong>
              <span className="store-sub">Medak, Telangana – 502110</span>
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>Back to Store</button>
        </header>
        <main className="store-main">
          <section className="panel" style={{ maxWidth: 500, margin: "2rem auto", textAlign: "center" }}>
            <h2>Sign in to manage your account</h2>
            <button type="button" className="btn btn-primary" onClick={() => navigate("/login", { redirectTo: "/account" })}>
              Sign In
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
            <strong>Sri Sai Balaji Kirana &amp; General Stores</strong>
            <span className="store-sub">Medak, Telangana – 502110</span>
          </div>
        </div>
        <div className="store-actions">
          <LanguageSwitcher />
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>Storefront</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/orders")}>My Orders</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/notifications")}>Notifications</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/support")}>Support</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>Logout</button>
        </div>
      </header>

      <main className="store-main" style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
        {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
        {success && <div className="alert-banner alert-success" role="status">{success}</div>}

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          {[
            ["profile", "Profile"],
            ["addresses", `Addresses (${addresses.length})`],
            ["orders", `Orders (${orders.length})`],
            ["loyalty", `Loyalty (${loyalty.balance} pts)`],
            ["discounts", `Offers (${discounts.length})`],
          ].map(([k, label]) => (
            <button
              key={k}
              type="button"
              className={`btn btn-sm ${tab === k ? "btn-primary" : "btn-secondary"}`}
              onClick={() => setTab(k)}
            >
              {label}
            </button>
          ))}
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/notifications")}>
            Notification Preferences
          </button>
        </div>

        {loading ? (
          <p className="muted-text">Loading account...</p>
        ) : tab === "profile" ? (
          <section className="panel">
            <h1 style={{ marginTop: 0, fontSize: "1.3rem" }}>{t("orders_account:profileTitle")}</h1>
            <form onSubmit={handleSaveProfile} style={{ display: "grid", gap: "0.75rem", maxWidth: 460 }}>
              <label>
                {t("common:email")}
                <input type="email" value={user.email} disabled style={{ width: "100%" }} />
              </label>
              <label>
                {t("orders_account:fullName")}
                <input
                  type="text"
                  value={profileForm.name}
                  onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })}
                  required
                  minLength={2}
                  style={{ width: "100%" }}
                />
              </label>
              <label>
                {t("orders_account:phoneNumber")}
                <input
                  type="tel"
                  value={profileForm.phone}
                  onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                  placeholder="10-digit mobile number"
                  style={{ width: "100%" }}
                />
              </label>
              <label>
                {t("orders_account:preferredLanguage")}
                <select
                  value={profileForm.preferred_language || "te-IN"}
                  onChange={(e) => setProfileForm({ ...profileForm, preferred_language: e.target.value })}
                  style={{ width: "100%" }}
                >
                  <option value="te-IN">{t("orders_account:languageOptionTe")}</option>
                  <option value="en-IN">{t("orders_account:languageOptionEn")}</option>
                </select>
              </label>
              <div>
                <button type="submit" className="btn btn-primary btn-sm">{t("orders_account:saveProfile")}</button>
              </div>
            </form>
          </section>
        ) : tab === "addresses" ? (
          <section className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
              <h2 style={{ margin: 0 }}>Saved Addresses</h2>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  setAddrForm({
                    id: null, full_name: user.name || "", phone: user.phone || "",
                    line1: "", line2: "", city: "Medak", state: "Telangana", postal_code: "502110", country: "India", is_default: false,
                  });
                  setShowAddrForm((v) => !v);
                }}
              >
                {showAddrForm ? "Cancel" : "Add Address"}
              </button>
            </div>
            {showAddrForm && (
              <form onSubmit={handleSaveAddress} style={{ display: "grid", gap: "0.65rem", marginBottom: "1rem", padding: "0.85rem", border: "1px solid #cbd5e1", borderRadius: 8 }}>
                <input type="text" placeholder="Full name" value={addrForm.full_name} onChange={(e) => setAddrForm({ ...addrForm, full_name: e.target.value })} required />
                <input type="tel" placeholder="Phone" value={addrForm.phone} onChange={(e) => setAddrForm({ ...addrForm, phone: e.target.value })} required />
                <input type="text" placeholder="Address line 1" value={addrForm.line1} onChange={(e) => setAddrForm({ ...addrForm, line1: e.target.value })} required />
                <input type="text" placeholder="Landmark / Line 2 (optional)" value={addrForm.line2} onChange={(e) => setAddrForm({ ...addrForm, line2: e.target.value })} />
                <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))" }}>
                  <input type="text" placeholder="City" value={addrForm.city} onChange={(e) => setAddrForm({ ...addrForm, city: e.target.value })} required />
                  <input type="text" placeholder="State" value={addrForm.state} onChange={(e) => setAddrForm({ ...addrForm, state: e.target.value })} required />
                  <input type="text" placeholder="PIN Code" value={addrForm.postal_code} onChange={(e) => setAddrForm({ ...addrForm, postal_code: e.target.value })} required />
                </div>
                <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                  <input type="checkbox" checked={addrForm.is_default} onChange={(e) => setAddrForm({ ...addrForm, is_default: e.target.checked })} />
                  <span>Set as default address</span>
                </label>
                <div>
                  <button type="submit" className="btn btn-primary btn-sm">Save Address</button>
                </div>
              </form>
            )}
            <div style={{ display: "grid", gap: "0.75rem" }}>
              {addresses.length === 0 ? <p className="muted-text">No saved addresses yet.</p> : addresses.map((a) => (
                <div key={a.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem", display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                  <div>
                    <strong>{a.full_name}</strong> ({a.phone}) {a.is_default ? <span className="badge badge-success">Default</span> : null}
                    <div>{a.line1}{a.line2 ? `, ${a.line2}` : ""}, {a.city}, {a.state} - {a.postal_code}</div>
                  </div>
                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => { setAddrForm({ ...a, line2: a.line2 || "", is_default: Boolean(a.is_default) }); setShowAddrForm(true); }}
                    >
                      Edit
                    </button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleDeleteAddress(a.id)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : tab === "orders" ? (
          <section className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h2 style={{ marginTop: 0 }}>Recent Orders</h2>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/orders")}>Open Full Orders Page</button>
            </div>
            {orders.length === 0 ? <p className="muted-text">No orders placed yet.</p> : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>Order #</th><th>Status</th><th>Payment</th><th>Total</th><th>Date</th></tr></thead>
                  <tbody>
                    {orders.map((o) => (
                      <tr key={o.id}>
                        <td>{o.order_number}</td>
                        <td>{o.order_status}</td>
                        <td>{o.payment_method} ({o.payment_status})</td>
                        <td>{formatCurrency(o.total)}</td>
                        <td>{o.created_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ) : tab === "loyalty" ? (
          <section className="panel">
            <h2 style={{ marginTop: 0 }}>Loyalty Balance: {loyalty.balance} points</h2>
            {loyalty.ledger.length === 0 ? <p className="muted-text">No loyalty point transactions yet.</p> : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>Type</th><th>Points</th><th>Reason</th><th>Date</th></tr></thead>
                  <tbody>
                    {loyalty.ledger.map((l) => (
                      <tr key={l.id}>
                        <td>{l.entry_type}</td>
                        <td>{l.points_change > 0 ? `+${l.points_change}` : l.points_change}</td>
                        <td>{l.reason}</td>
                        <td>{l.created_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ) : (
          <section className="panel">
            <h2 style={{ marginTop: 0 }}>Available Discounts &amp; Offers</h2>
            {discounts.length === 0 ? <p className="muted-text">No active offers available right now.</p> : (
              <div style={{ display: "grid", gap: "0.65rem" }}>
                {discounts.map((d) => (
                  <div key={d.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem" }}>
                    <strong>{d.name}</strong> {d.code ? <span className="badge">Code: {d.code}</span> : null}
                    <div className="muted-text">
                      {d.discount_type === "percentage" ? `${d.discount_value}% off` : `${formatCurrency(d.discount_value)} off`}
                      {d.min_purchase_amount > 0 ? ` · Min purchase ${formatCurrency(d.min_purchase_amount)}` : ""}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
