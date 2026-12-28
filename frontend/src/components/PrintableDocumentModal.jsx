import { useLanguage } from "../i18n/LanguageContext";

export default function PrintableDocumentModal({ doc, onClose }) {
  const { t, formatCurrency } = useLanguage();
  if (!doc) return null;

  const isInvoice = doc.type === "invoice";
  const header = doc.header || {};
  const items = doc.items || [];

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15, 23, 42, 0.55)",
        zIndex: 1000,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1rem",
      }}
      role="dialog"
      aria-modal="true"
      aria-label={isInvoice ? "Printable Invoice" : "Printable Receipt"}
    >
      <div
        className="panel"
        style={{
          maxWidth: 720,
          width: "100%",
          maxHeight: "90vh",
          overflowY: "auto",
          background: "#ffffff",
          padding: "1.5rem",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "1rem", borderBottom: "1px solid #e2e8f0", paddingBottom: "0.85rem", marginBottom: "1rem" }}>
          <div>
            <h2 style={{ margin: 0 }}>{header.business_name_snapshot || "Sri Sai Balaji Kirana and General Stores"}</h2>
            <div className="muted-text">{header.business_address_snapshot || "Medak, Telangana - 502110, India"}</div>
            {header.business_contact_snapshot && <div className="muted-text">Contact: {header.business_contact_snapshot}</div>}
            {header.gstin_snapshot && <div className="muted-text">GSTIN: {header.gstin_snapshot}</div>}
          </div>
          <div style={{ textAlign: "right" }}>
            <span className="badge badge-success">{isInvoice ? t("documents.taxInvoice") : t("documents.posReceipt")}</span>
            <div style={{ marginTop: "0.35rem" }}><strong>{doc.document_number}</strong></div>
            <div className="muted-text" style={{ fontSize: "0.84rem" }}>{doc.created_at}</div>
          </div>
        </div>

        <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", marginBottom: "1rem", fontSize: "0.9rem" }}>
          <div>
            <div><strong>Reference:</strong> {doc.reference_number}</div>
            {doc.customer_name && <div><strong>Customer:</strong> {doc.customer_name}</div>}
          </div>
          <div>
            {doc.fulfillment_type && <div><strong>Fulfillment:</strong> {doc.fulfillment_type.replace(/_/g, " ")}</div>}
            <div><strong>Payment:</strong> {doc.payment_method} {doc.payment_status ? `(${doc.payment_status})` : ""}</div>
          </div>
        </div>

        <div className="table-wrap" style={{ marginBottom: "1rem" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("documents:item")}</th>
                <th>{t("documents:variant")}</th>
                <th>{t("documents:qty")}</th>
                <th>{t("documents:rate")}</th>
                <th>{t("documents:amount")}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it, idx) => (
                <tr key={it.id || idx}>
                  <td>{it.product_name}</td>
                  <td>{it.variant_label || "-"}</td>
                  <td>{it.quantity}</td>
                  <td>{formatCurrency(it.unit_price)}</td>
                  <td>{formatCurrency(it.line_total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div style={{ display: "grid", gap: "0.35rem", maxWidth: 320, marginLeft: "auto", fontSize: "0.95rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <span>{t("documents:subtotal")}</span>
            <span>{formatCurrency(doc.subtotal)}</span>
          </div>
          {Number(doc.discount || 0) > 0 && (
            <div style={{ display: "flex", justifyContent: "space-between", color: "#15803d" }}>
              <span>{t("documents:discount")}</span>
              <span>-{formatCurrency(doc.discount)}</span>
            </div>
          )}
          {Number(doc.delivery_charge || 0) > 0 && (
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>{t("documents:deliveryCharge")}</span>
              <span>{formatCurrency(doc.delivery_charge)}</span>
            </div>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, borderTop: "1px solid #cbd5e1", paddingTop: "0.4rem", fontSize: "1.05rem" }}>
            <span>{t("documents:grandTotal")}</span>
            <span>{formatCurrency(doc.total)}</span>
          </div>
        </div>

        {(header.footer_snapshot || header.terms_snapshot) && (
          <div style={{ marginTop: "1rem", borderTop: "1px solid #e2e8f0", paddingTop: "0.75rem", fontSize: "0.85rem" }} className="muted-text">
            {header.footer_snapshot && <div>{header.footer_snapshot}</div>}
            {header.terms_snapshot && <div>{header.terms_snapshot}</div>}
          </div>
        )}

        <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end", marginTop: "1.25rem" }}>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => window.print()}>
            {t("documents:printSavePdf")}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            {t("documents:closePreview")}
          </button>
        </div>
      </div>
    </div>
  );
}
