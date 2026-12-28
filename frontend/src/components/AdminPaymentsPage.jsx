import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import PrintableDocumentModal from "./PrintableDocumentModal";

export default function AdminPaymentsPage() {
  const { hasPermission } = useAuth();
  const { t, formatCurrency } = useLanguage();
  const [tab, setTab] = useState("payments");
  const [payments, setPayments] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [receipts, setReceipts] = useState([]);
  const [search, setSearch] = useState("");
  const [docModal, setDocModal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const canViewPayments = hasPermission("payments.view");
  const canViewPosHistory = hasPermission("pos.view_history");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const calls = [
        canViewPayments ? apiRequest("/api/admin/payments") : Promise.resolve({ payments: [] }),
        canViewPayments
          ? apiRequest(`/api/admin/invoices${search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ""}`)
          : Promise.resolve({ invoices: [] }),
        canViewPosHistory
          ? apiRequest(`/api/admin/receipts${search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ""}`)
          : Promise.resolve({ receipts: [] }),
      ];
      const [payRes, invRes, rcpRes] = await Promise.all(calls);
      setPayments(payRes.payments || []);
      setInvoices(invRes.invoices || []);
      setReceipts(rcpRes.receipts || []);
    } catch (err) {
      setError(err.message || "Could not load payments and billing records.");
    } finally {
      setLoading(false);
    }
  }, [canViewPayments, canViewPosHistory, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function openInvoice(orderId) {
    setError("");
    try {
      const res = await apiRequest(`/api/admin/orders/${orderId}/invoice`);
      const inv = res.invoice;
      const ord = res.order;
      setDocModal({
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
      setError(err.message || "Could not load invoice.");
    }
  }

  async function openReceipt(saleId) {
    setError("");
    try {
      const res = await apiRequest(`/api/admin/inventory/in-store-sales/${saleId}/receipt`);
      const rcp = res.receipt;
      const sale = res.sale;
      setDocModal({
        type: "receipt",
        document_number: rcp.receipt_number,
        created_at: rcp.created_at,
        reference_number: sale.sale_reference,
        customer_name: sale.customer_name,
        payment_method: sale.payment_method,
        subtotal: sale.subtotal ?? sale.total_amount,
        discount: sale.discount_amount || 0,
        delivery_charge: 0,
        total: sale.total_amount,
        items: res.items || [],
        header: rcp,
      });
    } catch (err) {
      setError(err.message || "Could not load receipt.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
        {canViewPayments && (
          <>
            <button type="button" className={`btn btn-sm ${tab === "payments" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("payments")}>
              Payments ({payments.length})
            </button>
            <button type="button" className={`btn btn-sm ${tab === "invoices" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("invoices")}>
              Online Invoices ({invoices.length})
            </button>
          </>
        )}
        {canViewPosHistory && (
          <button type="button" className={`btn btn-sm ${tab === "receipts" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("receipts")}>
            POS Receipts ({receipts.length})
          </button>
        )}
        {tab !== "payments" && (
          <input
            type="text"
            placeholder="Search invoice/receipt/order..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ marginLeft: "auto" }}
          />
        )}
      </div>

      {loading ? <p className="muted-text">Loading records...</p> : tab === "payments" ? (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>{t("admin:paymentsTitle")}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>ID</th><th>Order ID</th><th>Provider</th><th>Amount</th><th>Status</th><th>Gateway ID</th><th>Created</th></tr></thead>
              <tbody>
                {payments.length === 0 ? <tr><td colSpan={7} className="muted-text">No payment records.</td></tr> : payments.map((p) => (
                  <tr key={p.id}>
                    <td>#{p.id}</td>
                    <td>Order #{p.order_id}</td>
                    <td>{p.provider}</td>
                    <td>{formatCurrency(p.amount)}</td>
                    <td><span className="badge">{p.status}</span></td>
                    <td>{p.provider_payment_id || p.provider_order_id || "-"}</td>
                    <td>{p.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : tab === "invoices" ? (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>Online Order Invoices</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Invoice #</th><th>Order #</th><th>Customer</th><th>Payment</th><th>Total</th><th>Action</th></tr></thead>
              <tbody>
                {invoices.length === 0 ? <tr><td colSpan={6} className="muted-text">No invoices found.</td></tr> : invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td><strong>{inv.invoice_number}</strong></td>
                    <td>{inv.order_number}</td>
                    <td>{inv.customer_name}</td>
                    <td>{inv.payment_method} ({inv.payment_status})</td>
                    <td>{formatCurrency(inv.total)}</td>
                    <td>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => openInvoice(inv.order_id)}>
                        View / Print
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>Physical Store POS Receipts</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Receipt #</th><th>Sale Ref</th><th>Customer</th><th>Method</th><th>Total</th><th>Action</th></tr></thead>
              <tbody>
                {receipts.length === 0 ? <tr><td colSpan={6} className="muted-text">No POS receipts found.</td></tr> : receipts.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.receipt_number}</strong></td>
                    <td>{r.sale_reference}</td>
                    <td>{r.customer_name || "Walk-in"}</td>
                    <td>{r.payment_method}</td>
                    <td>{formatCurrency(r.total_amount)}</td>
                    <td>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => openReceipt(r.in_store_sale_id)}>
                        View / Print
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <PrintableDocumentModal doc={docModal} onClose={() => setDocModal(null)} />
    </div>
  );
}
