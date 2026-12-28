import { useCallback, useEffect, useState } from "react";
import { apiRequest, downloadAuthenticatedPdf } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import PrintableDocumentModal from "./PrintableDocumentModal";

export default function AdminInvoicesPage() {
  const { hasPermission } = useAuth();
  const { t, formatCurrency } = useLanguage();
  const canDownloadInv = hasPermission("invoices.download") || hasPermission("orders.view_details") || hasPermission("payments.view");
  const canDownloadRcpt = hasPermission("receipts.download") || hasPermission("payments.view") || hasPermission("pos.view_history");
  const canManageConfig = hasPermission("invoices.manage_config");

  const [activeTab, setActiveTab] = useState("invoices");
  const [search, setSearch] = useState("");
  const [receiptType, setReceiptType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [invoices, setInvoices] = useState([]);
  const [paymentReceipts, setPaymentReceipts] = useState([]);
  const [posReceipts, setPosReceipts] = useState([]);
  const [config, setConfig] = useState(null);
  const [configForm, setConfigForm] = useState({});

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [savingConfig, setSavingConfig] = useState(false);
  const [previewDoc, setPreviewDoc] = useState(null);

  const fetchCurrentTab = useCallback(async () => {
    if (activeTab === "invoices") {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      const res = await apiRequest(`/api/admin/invoices?${params.toString()}`);
      return { tab: "invoices", data: res.invoices || [] };
    }
    if (activeTab === "receipts") {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (receiptType) params.set("receipt_type", receiptType);
      const res = await apiRequest(`/api/admin/payment-receipts?${params.toString()}`);
      return { tab: "receipts", data: res.receipts || [] };
    }
    if (activeTab === "pos") {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      const res = await apiRequest(`/api/admin/receipts?${params.toString()}`);
      return { tab: "pos", data: res.receipts || [] };
    }
    const res = await apiRequest("/api/admin/invoices/config");
    return { tab: "config", data: res.config || {} };
  }, [activeTab, search, receiptType, dateFrom, dateTo]);

  const applyTabResult = useCallback((result) => {
    if (result.tab === "invoices") {
      setInvoices(result.data);
    } else if (result.tab === "receipts") {
      setPaymentReceipts(result.data);
    } else if (result.tab === "pos") {
      setPosReceipts(result.data);
    } else if (result.tab === "config") {
      const cfg = result.data;
      setConfig(cfg);
      setConfigForm({
        invoice_business_name: cfg.invoice_business_name || "",
        invoice_legal_name: cfg.invoice_legal_name || "",
        invoice_address: cfg.invoice_address || "",
        invoice_state: cfg.invoice_state || "Telangana",
        invoice_state_code: cfg.invoice_state_code || "36",
        invoice_contact: cfg.invoice_contact || "",
        invoice_gstin: cfg.invoice_gstin || "",
        invoice_tax_enabled: String(cfg.invoice_tax_enabled) === "true",
        invoice_prefix: cfg.invoice_prefix || "INV-SHP-",
        invoice_fy_format: cfg.invoice_fy_format || "YYYY-YY",
        invoice_footer: cfg.invoice_footer || "",
        invoice_terms: cfg.invoice_terms || "",
      });
    }
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await fetchCurrentTab();
      applyTabResult(result);
    } catch (err) {
      setError(err.message || "Failed to load invoice/receipt records.");
    } finally {
      setLoading(false);
    }
  }, [fetchCurrentTab, applyTabResult]);

  useEffect(() => {
    let cancelled = false;
    fetchCurrentTab()
      .then((result) => {
        if (!cancelled) {
          setError("");
          applyTabResult(result);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message || "Failed to load invoice/receipt records.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [fetchCurrentTab, applyTabResult]);

  async function openInvoicePreview(invId) {
    setError("");
    try {
      const res = await apiRequest(`/api/admin/invoices/${invId}`);
      const inv = res.invoice;
      const ord = res.order;
      setPreviewDoc({
        type: "invoice",
        document_number: inv.invoice_number,
        created_at: inv.issued_at || inv.created_at,
        reference_number: ord.order_number,
        customer_name: inv.customer_name_snapshot || ord.customer_name,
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
      setError(err.message || "Could not load invoice details.");
    }
  }

  async function saveConfig(e) {
    e.preventDefault();
    setSavingConfig(true);
    setError("");
    setMessage("");
    try {
      const res = await apiRequest("/api/admin/invoices/config", {
        method: "PUT",
        body: configForm,
      });
      setConfig(res.config || {});
      setMessage("Invoice configuration saved.");
    } catch (err) {
      setError(err.message || "Failed to save invoice configuration.");
    } finally {
      setSavingConfig(false);
    }
  }

  return (
    <div className="admin-page">
      <div className="page-header-row">
        <div>
          <h2>{t("admin:invoicesTitle")}</h2>
          <p className="muted-text">
            Customer retail invoices, payment receipts, refund confirmations, POS receipts, and numbering configuration.
          </p>
        </div>
      </div>

      <div className="tab-row" role="tablist">
        {[
          { id: "invoices", label: "Online Invoices" },
          { id: "receipts", label: "Payment & Refund Receipts" },
          { id: "pos", label: "POS Receipts" },
          { id: "config", label: "Invoice Config" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab-btn ${activeTab === t.id ? "is-active" : ""}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-success">{message}</div>}

      {activeTab !== "config" && (
        <div className="filter-bar" style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", marginBottom: "1rem" }}>
          <input
            type="text"
            className="input"
            placeholder="Search invoice / order / receipt / customer..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ minWidth: "240px", flex: 1 }}
          />
          {activeTab === "invoices" && (
            <>
              <input type="date" className="input" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} aria-label="From date" />
              <input type="date" className="input" value={dateTo} onChange={(e) => setDateTo(e.target.value)} aria-label="To date" />
            </>
          )}
          {activeTab === "receipts" && (
            <select className="input" value={receiptType} onChange={(e) => setReceiptType(e.target.value)}>
              <option value="">All Receipt Types</option>
              <option value="online_payment">Online Payment</option>
              <option value="cod_collection">COD Collection</option>
              <option value="pos_payment">POS Payment</option>
              <option value="refund_confirmation">Refund Confirmation</option>
            </select>
          )}
          <button type="button" className="btn btn-secondary" onClick={loadData} disabled={loading}>
            {loading ? "Loading..." : "Refresh"}
          </button>
        </div>
      )}

      {activeTab === "invoices" && (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Invoice #</th>
                  <th>Order #</th>
                  <th>Customer</th>
                  <th>Fulfillment</th>
                  <th>Payment</th>
                  <th>Total</th>
                  <th>Issued</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {invoices.length === 0 ? (
                  <tr><td colSpan={8} className="muted-text">No invoices found.</td></tr>
                ) : invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td><strong>{inv.invoice_number}</strong></td>
                    <td>{inv.order_number}</td>
                    <td>{inv.customer_name}</td>
                    <td>{inv.fulfillment_type === "store_pickup" ? "Store Pickup" : "Home Delivery"}</td>
                    <td>{inv.payment_method} ({inv.payment_status})</td>
                    <td>{formatCurrency(inv.total)}</td>
                    <td>{inv.issued_at}</td>
                    <td style={{ display: "flex", gap: "0.4rem" }}>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => openInvoicePreview(inv.id)}>
                        Preview
                      </button>
                      {canDownloadInv && (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => downloadAuthenticatedPdf(`/api/admin/invoices/${inv.id}/pdf`, `${inv.invoice_number}.pdf`).catch((e) => setError(e.message))}
                        >
                          PDF
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "receipts" && (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Receipt #</th>
                  <th>Type</th>
                  <th>Order / Ref</th>
                  <th>Method</th>
                  <th>Amount</th>
                  <th>Issued</th>
                  <th>PDF</th>
                </tr>
              </thead>
              <tbody>
                {paymentReceipts.length === 0 ? (
                  <tr><td colSpan={7} className="muted-text">No payment or refund receipts issued yet.</td></tr>
                ) : paymentReceipts.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.receipt_number}</strong></td>
                    <td>{r.receipt_type.replace("_", " ")}</td>
                    <td>{r.order_number || r.provider_reference || "-"}</td>
                    <td>{r.payment_method}</td>
                    <td>{formatCurrency(r.amount)}</td>
                    <td>{r.issued_at}</td>
                    <td>
                      {canDownloadRcpt && (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => downloadAuthenticatedPdf(`/api/admin/payment-receipts/${r.id}/pdf`, `${r.receipt_number}.pdf`).catch((e) => setError(e.message))}
                        >
                          Download PDF
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "pos" && (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Receipt #</th>
                  <th>Sale Ref</th>
                  <th>Customer</th>
                  <th>Payment</th>
                  <th>Total</th>
                  <th>Created</th>
                  <th>PDF</th>
                </tr>
              </thead>
              <tbody>
                {posReceipts.length === 0 ? (
                  <tr><td colSpan={7} className="muted-text">No POS receipts found.</td></tr>
                ) : posReceipts.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.receipt_number}</strong></td>
                    <td>{r.sale_reference}</td>
                    <td>{r.customer_name || "Walk-in"}</td>
                    <td>{r.payment_method}</td>
                    <td>{formatCurrency(r.total_amount)}</td>
                    <td>{r.created_at}</td>
                    <td>
                      {canDownloadRcpt && (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => downloadAuthenticatedPdf(`/api/admin/inventory/in-store-sales/${r.in_store_sale_id}/receipt/pdf`, `${r.receipt_number}.pdf`).catch((e) => setError(e.message))}
                        >
                          Download PDF
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "config" && config && (
        <form className="panel" onSubmit={saveConfig} style={{ display: "grid", gap: "0.9rem", maxWidth: "680px" }}>
          <h3>Invoice Numbering &amp; Business Details</h3>
          <label className="field-label">
            Display Business Name
            <input className="input" value={configForm.invoice_business_name || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_business_name: e.target.value })} disabled={!canManageConfig} />
          </label>
          <label className="field-label">
            Legal Name (Optional)
            <input className="input" value={configForm.invoice_legal_name || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_legal_name: e.target.value })} disabled={!canManageConfig} />
          </label>
          <label className="field-label">
            Business Address
            <input className="input" value={configForm.invoice_address || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_address: e.target.value })} disabled={!canManageConfig} />
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
            <label className="field-label">
              Invoice Prefix
              <input className="input" value={configForm.invoice_prefix || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_prefix: e.target.value })} disabled={!canManageConfig} />
            </label>
            <label className="field-label">
              Financial Year Format
              <select className="input" value={configForm.invoice_fy_format || "YYYY-YY"} onChange={(e) => setConfigForm({ ...configForm, invoice_fy_format: e.target.value })} disabled={!canManageConfig}>
                <option value="YYYY-YY">YYYY-YY (e.g. 2026-27)</option>
                <option value="YYYY">YYYY (e.g. 2026)</option>
              </select>
            </label>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" }}>
            <label className="field-label">
              State
              <input className="input" value={configForm.invoice_state || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_state: e.target.value })} disabled={!canManageConfig} />
            </label>
            <label className="field-label">
              GSTIN (Leave blank for non-GST)
              <input className="input" value={configForm.invoice_gstin || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_gstin: e.target.value })} disabled={!canManageConfig} />
            </label>
          </div>
          <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <input type="checkbox" checked={Boolean(configForm.invoice_tax_enabled)} onChange={(e) => setConfigForm({ ...configForm, invoice_tax_enabled: e.target.checked })} disabled={!canManageConfig} />
            <span>Enable GST Tax Invoice labeling (only when GSTIN is configured)</span>
          </label>
          <label className="field-label">
            Footer Text
            <input className="input" value={configForm.invoice_footer || ""} onChange={(e) => setConfigForm({ ...configForm, invoice_footer: e.target.value })} disabled={!canManageConfig} />
          </label>
          {canManageConfig && (
            <button type="submit" className="btn btn-primary" disabled={savingConfig}>
              {savingConfig ? "Saving..." : "Save Invoice Configuration"}
            </button>
          )}
        </form>
      )}

      <PrintableDocumentModal doc={previewDoc} onClose={() => setPreviewDoc(null)} />
    </div>
  );
}
