import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const SECTIONS = [
  ["profile", "1. Store Profile"],
  ["contact", "2. Contact Info"],
  ["hours", "3. Store Hours"],
  ["delivery", "4. Delivery & Pickup"],
  ["payments", "5. Payment Methods"],
  ["orders", "6. Order Settings"],
  ["invoice", "7. Tax & Invoice"],
  ["loyalty", "8. Discounts & Loyalty"],
  ["notifications", "9. Notifications"],
  ["policies", "10. Business Policies"],
  ["audit", "Audit Log"],
];

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export default function AdminStoreSettingsPage({ navigate }) {
  const { t } = useLanguage();
  const [section, setSection] = useState("profile");
  const [settings, setSettings] = useState(null);
  const [initialJson, setInitialJson] = useState("");
  const [meta, setMeta] = useState({
    delivery_areas_summary: [],
    loyalty_summary: null,
    providers_status: null,
    razorpay_configured: false,
  });
  const [audit, setAudit] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [confirmSensitive, setConfirmSensitive] = useState(false);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [res, audRes] = await Promise.all([
        apiRequest("/api/admin/settings"),
        apiRequest("/api/admin/settings/audit?limit=40"),
      ]);
      setSettings(res.settings);
      setInitialJson(JSON.stringify(res.settings));
      setMeta({
        delivery_areas_summary: res.delivery_areas_summary || [],
        loyalty_summary: res.loyalty_summary || null,
        providers_status: res.providers_status || null,
        razorpay_configured: Boolean(res.razorpay_configured),
      });
      setAudit(audRes.audit || []);
    } catch (err) {
      setError(err.message || "Could not load store settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const isDirty = settings ? JSON.stringify(settings) !== initialJson : false;

  function updateField(key, value) {
    setSettings((prev) => ({ ...prev, [key]: value }));
    setConfirmSensitive(false);
  }

  function updateDayHour(day, field, value) {
    setSettings((prev) => ({
      ...prev,
      operating_hours: {
        ...(prev.operating_hours || {}),
        [day]: {
          ...((prev.operating_hours || {})[day] || { is_open: false, open: "", close: "", note: "" }),
          [field]: value,
        },
      },
    }));
  }

  async function handleSave(e) {
    e.preventDefault();
    if (!settings) return;
    const sensitiveDisabled =
      !settings.allow_new_orders ||
      !settings.home_delivery_enabled ||
      !settings.store_pickup_enabled ||
      !settings.cod_enabled ||
      !settings.razorpay_enabled;
    if (sensitiveDisabled && !confirmSensitive) {
      setConfirmSensitive(true);
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/admin/settings", {
        method: "PUT",
        body: { settings },
      });
      setSettings(res.settings);
      setInitialJson(JSON.stringify(res.settings));
      setConfirmSensitive(false);
      setSuccess(
        res.changed_keys?.length
          ? `Saved ${res.changed_keys.length} updated setting(s).`
          : "Settings saved (no changes)."
      );
      const audRes = await apiRequest("/api/admin/settings/audit?limit=40");
      setAudit(audRes.audit || []);
    } catch (err) {
      setError(err.message || "Could not save store settings.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <p className="muted-text">Loading store settings...</p>;
  }
  if (!settings) {
    return <div className="alert-banner alert-error">{error || "Settings unavailable."}</div>;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}
      {isDirty && (
        <div className="alert-banner" style={{ background: "#fef3c7", color: "#92400e", border: "1px solid #f59e0b" }}>
          You have unsaved changes. Click <strong>Save Settings</strong> to apply them.
        </div>
      )}

      <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
        {SECTIONS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`btn btn-sm ${section === key ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setSection(key)}
          >
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={handleSave} className="panel" style={{ display: "grid", gap: "1rem" }}>
        {section === "profile" && (
          <>
            <h2 style={{ margin: 0 }}>{t("admin:storeProfileTitle")}</h2>
            <div style={{ display: "grid", gap: "0.75rem", maxWidth: 680 }}>
              <label>
                Full Business Name
                <input type="text" value={settings.business_name} onChange={(e) => updateField("business_name", e.target.value)} required style={{ width: "100%" }} />
              </label>
              <label>
                Public Brand Name
                <input type="text" value={settings.brand_name} onChange={(e) => updateField("brand_name", e.target.value)} required style={{ width: "100%" }} />
              </label>
              <label>
                Store Description
                <textarea rows={3} value={settings.store_description} onChange={(e) => updateField("store_description", e.target.value)} style={{ width: "100%" }} />
              </label>
              <label>
                Logo URL (optional)
                <input type="text" value={settings.logo_url} onChange={(e) => updateField("logo_url", e.target.value)} placeholder="https://... or /logo.png" style={{ width: "100%" }} />
              </label>
              <label>
                Business Address
                <input type="text" value={settings.address} onChange={(e) => updateField("address", e.target.value)} style={{ width: "100%" }} />
              </label>
              <div style={{ display: "grid", gap: "0.65rem", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))" }}>
                <label>City <input type="text" value={settings.city} onChange={(e) => updateField("city", e.target.value)} style={{ width: "100%" }} /></label>
                <label>State <input type="text" value={settings.state} onChange={(e) => updateField("state", e.target.value)} style={{ width: "100%" }} /></label>
                <label>Postal Code <input type="text" value={settings.postal_code} onChange={(e) => updateField("postal_code", e.target.value)} style={{ width: "100%" }} /></label>
                <label>Country <input type="text" value={settings.country} onChange={(e) => updateField("country", e.target.value)} style={{ width: "100%" }} /></label>
              </div>
            </div>
          </>
        )}

        {section === "contact" && (
          <>
            <h2 style={{ margin: 0 }}>Contact Information</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              Leave blank if not yet published. Never invent customer contact details.
            </p>
            <div style={{ display: "grid", gap: "0.75rem", maxWidth: 520 }}>
              <label>
                Store Contact Phone (optional)
                <input type="tel" value={settings.contact_phone} onChange={(e) => updateField("contact_phone", e.target.value)} placeholder="10-15 digits" style={{ width: "100%" }} />
              </label>
              <label>
                Support Email (optional)
                <input type="email" value={settings.support_email} onChange={(e) => updateField("support_email", e.target.value)} style={{ width: "100%" }} />
              </label>
              <label>
                Store Website URL (optional)
                <input type="text" value={settings.website_url} onChange={(e) => updateField("website_url", e.target.value)} placeholder="https://..." style={{ width: "100%" }} />
              </label>
            </div>
          </>
        )}

        {section === "hours" && (
          <>
            <h2 style={{ margin: 0 }}>Store Operating Hours ({settings.timezone})</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              Store operating hours do not represent automatic delivery time promises.
            </p>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.hours_configured)} onChange={(e) => updateField("hours_configured", e.target.checked)} />
              <span>Display configured store hours on the public storefront</span>
            </label>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Day</th><th>Open?</th><th>Opening (HH:MM)</th><th>Closing (HH:MM)</th><th>Special Note</th></tr>
                </thead>
                <tbody>
                  {DAYS.map((day) => {
                    const d = (settings.operating_hours || {})[day] || { is_open: false, open: "", close: "", note: "" };
                    return (
                      <tr key={day}>
                        <td style={{ textTransform: "capitalize" }}><strong>{day}</strong></td>
                        <td><input type="checkbox" checked={Boolean(d.is_open)} onChange={(e) => updateDayHour(day, "is_open", e.target.checked)} /></td>
                        <td><input type="time" value={d.open || ""} disabled={!d.is_open} onChange={(e) => updateDayHour(day, "open", e.target.value)} /></td>
                        <td><input type="time" value={d.close || ""} disabled={!d.is_open} onChange={(e) => updateDayHour(day, "close", e.target.value)} /></td>
                        <td><input type="text" value={d.note || ""} placeholder="Optional note" onChange={(e) => updateDayHour(day, "note", e.target.value)} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}

        {section === "delivery" && (
          <>
            <h2 style={{ margin: 0 }}>Delivery &amp; Pickup Settings</h2>
            <div className="alert-banner" style={{ background: "#f0fdf4", border: "1px solid #86efac" }}>
              Delivery timing will be confirmed by the store after receiving your order.
            </div>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.home_delivery_enabled)} onChange={(e) => updateField("home_delivery_enabled", e.target.checked)} />
              <span>Enable new Home Delivery orders</span>
            </label>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.store_pickup_enabled)} onChange={(e) => updateField("store_pickup_enabled", e.target.checked)} />
              <span>Enable new Store Pickup orders</span>
            </label>
            <label>
              Delivery Info Notice
              <input type="text" value={settings.delivery_info_notice} onChange={(e) => updateField("delivery_info_notice", e.target.value)} style={{ width: "100%" }} />
            </label>
            <label>
              Delivery Timing Notice
              <input type="text" value={settings.delivery_timing_notice} onChange={(e) => updateField("delivery_timing_notice", e.target.value)} style={{ width: "100%" }} />
            </label>
            <label>
              Store Pickup Address
              <input type="text" value={settings.pickup_address} onChange={(e) => updateField("pickup_address", e.target.value)} style={{ width: "100%" }} />
            </label>
            <label>
              Pickup Instructions
              <textarea rows={2} value={settings.pickup_instructions} onChange={(e) => updateField("pickup_instructions", e.target.value)} style={{ width: "100%" }} />
            </label>
            <div style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.85rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                <strong>Configured Delivery Areas ({meta.delivery_areas_summary.length})</strong>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/admin/delivery")}>
                  Manage Delivery Areas &amp; Charges
                </button>
              </div>
              <p className="muted-text" style={{ margin: "0.35rem 0 0", fontSize: "0.86rem" }}>
                Note: Default seeded Medak Town (502110) values (₹49 charge / free above ₹999) should be confirmed by the store owner in Delivery &amp; Pickup.
              </p>
            </div>
          </>
        )}

        {section === "payments" && (
          <>
            <h2 style={{ margin: 0 }}>Payment Method Settings</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              Changes affect new checkout / POS transactions only. Historical orders and payments remain untouched.
            </p>
            <strong>Online Store Checkout</strong>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.cod_enabled)} onChange={(e) => updateField("cod_enabled", e.target.checked)} />
              <span>Enable Cash on Delivery (COD)</span>
            </label>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.razorpay_enabled)} onChange={(e) => updateField("razorpay_enabled", e.target.checked)} />
              <span>Enable Razorpay Online Payments (Gateway env configured: {meta.razorpay_configured ? "Yes" : "No"})</span>
            </label>
            <hr style={{ border: "none", borderTop: "1px solid #e2e8f0" }} />
            <strong>Physical Store Counter POS (Independent of Online Settings)</strong>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.pos_cash_enabled)} onChange={(e) => updateField("pos_cash_enabled", e.target.checked)} />
              <span>Enable POS CASH</span>
            </label>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.pos_upi_enabled)} onChange={(e) => updateField("pos_upi_enabled", e.target.checked)} />
              <span>Enable POS UPI</span>
            </label>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.pos_card_enabled)} onChange={(e) => updateField("pos_card_enabled", e.target.checked)} />
              <span>Enable POS CARD</span>
            </label>
          </>
        )}

        {section === "orders" && (
          <>
            <h2 style={{ margin: 0 }}>Order Settings</h2>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input type="checkbox" checked={Boolean(settings.allow_new_orders)} onChange={(e) => updateField("allow_new_orders", e.target.checked)} />
              <span>Allow new customer online orders</span>
            </label>
            <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", maxWidth: 520 }}>
              <label>
                Minimum Order Subtotal (₹, 0 = none)
                <input type="number" min="0" step="1" value={settings.min_order_amount} onChange={(e) => updateField("min_order_amount", Number(e.target.value || 0))} style={{ width: "100%" }} />
              </label>
              <label>
                Maximum Order Subtotal (₹, 0 = none)
                <input type="number" min="0" step="1" value={settings.max_order_amount} onChange={(e) => updateField("max_order_amount", Number(e.target.value || 0))} style={{ width: "100%" }} />
              </label>
            </div>
            <label>
              Order Confirmation Notice
              <input type="text" value={settings.order_confirmation_notice} onChange={(e) => updateField("order_confirmation_notice", e.target.value)} style={{ width: "100%" }} />
            </label>
            <label>
              Store Processing Notice (optional)
              <input type="text" value={settings.store_processing_notice} onChange={(e) => updateField("store_processing_notice", e.target.value)} style={{ width: "100%" }} />
            </label>
          </>
        )}

        {section === "invoice" && (
          <>
            <h2 style={{ margin: 0 }}>Tax &amp; Invoice Configuration</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              Automatic tax rate calculation is not enabled. Configure invoice header/footer details for future invoices; historical invoices and totals are never modified.
            </p>
            <div style={{ display: "grid", gap: "0.75rem", maxWidth: 640 }}>
              <label>Invoice Business Name <input type="text" value={settings.invoice_business_name} onChange={(e) => updateField("invoice_business_name", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Invoice Address <input type="text" value={settings.invoice_address} onChange={(e) => updateField("invoice_address", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Invoice Contact <input type="text" value={settings.invoice_contact} onChange={(e) => updateField("invoice_contact", e.target.value)} style={{ width: "100%" }} /></label>
              <label>GSTIN (optional, 15-char Indian GSTIN) <input type="text" value={settings.invoice_gstin} onChange={(e) => updateField("invoice_gstin", e.target.value.toUpperCase())} placeholder="Leave blank if unregistered" style={{ width: "100%" }} /></label>
              <label>Invoice Prefix <input type="text" value={settings.invoice_prefix} onChange={(e) => updateField("invoice_prefix", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Invoice Footer <input type="text" value={settings.invoice_footer} onChange={(e) => updateField("invoice_footer", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Invoice Terms / Payment Note <textarea rows={2} value={settings.invoice_terms} onChange={(e) => updateField("invoice_terms", e.target.value)} style={{ width: "100%" }} /></label>
            </div>
          </>
        )}

        {section === "loyalty" && (
          <>
            <h2 style={{ margin: 0 }}>Discount &amp; Loyalty Configuration</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              Managed in the dedicated Discounts &amp; Loyalty module.
            </p>
            {meta.loyalty_summary && (
              <div className="kpi-grid">
                <div className="kpi-card">
                  <span className="kpi-label">Loyalty Earning</span>
                  <strong className="kpi-value">{meta.loyalty_summary.earning_enabled ? "Enabled" : "Disabled"}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Loyalty Redemption</span>
                  <strong className="kpi-value">{meta.loyalty_summary.redemption_enabled ? "Enabled" : "Disabled"}</strong>
                </div>
              </div>
            )}
            <div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/admin/discounts")}>
                Open Discounts &amp; Loyalty Settings
              </button>
            </div>
          </>
        )}

        {section === "notifications" && (
          <>
            <h2 style={{ margin: 0 }}>Notification Configuration</h2>
            <p className="muted-text" style={{ margin: 0 }}>
              External messaging providers require backend environment variables. Credentials are never stored here.
            </p>
            {meta.providers_status && (
              <div className="kpi-grid">
                {Object.entries(meta.providers_status).map(([k, v]) => (
                  <div className="kpi-card" key={k}>
                    <span className="kpi-label" style={{ textTransform: "uppercase" }}>{k}</span>
                    <strong className="kpi-value" style={{ fontSize: "1rem" }}>{v.configured ? "Configured" : "Not configured"}</strong>
                  </div>
                ))}
              </div>
            )}
            <div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/admin/notifications")}>
                Open Notifications &amp; Templates
              </button>
            </div>
          </>
        )}

        {section === "policies" && (
          <>
            <h2 style={{ margin: 0 }}>Business Policies</h2>
            <div style={{ display: "grid", gap: "0.75rem", maxWidth: 680 }}>
              <label>Delivery Policy <textarea rows={2} value={settings.delivery_policy} onChange={(e) => updateField("delivery_policy", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Store Pickup Policy <textarea rows={2} value={settings.pickup_policy} onChange={(e) => updateField("pickup_policy", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Cancellation Policy <textarea rows={2} value={settings.cancellation_policy} onChange={(e) => updateField("cancellation_policy", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Return Policy <textarea rows={2} value={settings.return_policy} onChange={(e) => updateField("return_policy", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Refund Policy <textarea rows={2} value={settings.refund_policy} onChange={(e) => updateField("refund_policy", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Support Contact Instructions <textarea rows={2} value={settings.support_contact_instructions} onChange={(e) => updateField("support_contact_instructions", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Privacy Policy URL (optional) <input type="text" value={settings.privacy_policy_url} onChange={(e) => updateField("privacy_policy_url", e.target.value)} style={{ width: "100%" }} /></label>
              <label>Terms &amp; Conditions URL (optional) <input type="text" value={settings.terms_url} onChange={(e) => updateField("terms_url", e.target.value)} style={{ width: "100%" }} /></label>
            </div>
          </>
        )}

        {section === "audit" && (
          <>
            <h2 style={{ margin: 0 }}>Settings Change Audit Log</h2>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Setting</th><th>Old Value</th><th>New Value</th><th>Changed By</th><th>When</th></tr>
                </thead>
                <tbody>
                  {audit.length === 0 ? (
                    <tr><td colSpan={5} className="muted-text">No setting changes recorded yet.</td></tr>
                  ) : audit.map((a) => (
                    <tr key={a.id}>
                      <td><code>{a.setting_key}</code></td>
                      <td style={{ maxWidth: 200 }}>{a.old_value}</td>
                      <td style={{ maxWidth: 200 }}>{a.new_value}</td>
                      <td>{a.changed_by_name || "-"}</td>
                      <td>{a.changed_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {section !== "audit" && section !== "loyalty" && section !== "notifications" && (
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap", paddingTop: "0.5rem" }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : confirmSensitive ? "Confirm Sensitive Change & Save" : "Save Settings"}
            </button>
            {confirmSensitive && (
              <button type="button" className="btn btn-secondary" onClick={() => setConfirmSensitive(false)}>
                Cancel Confirmation
              </button>
            )}
          </div>
        )}
      </form>
    </div>
  );
}
