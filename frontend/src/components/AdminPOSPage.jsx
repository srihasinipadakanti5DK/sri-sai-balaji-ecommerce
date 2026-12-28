import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, downloadAuthenticatedPdf } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const PAYMENT_METHODS = [
  { id: "CASH", labelKey: "pos_inventory:cash" },
  { id: "UPI", labelKey: "pos_inventory:upi" },
  { id: "CARD", labelKey: "pos_inventory:card" },
];

function generateSaleReference() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const datePart = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
  const timePart = `${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
  const rand = Math.random().toString(36).slice(2, 6).toUpperCase();
  return `POS-${datePart}-${timePart}-${rand}`;
}

export default function AdminPOSPage() {
  const { t, lv, formatCurrency } = useLanguage();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  // Catalog filters
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [selectedVariants, setSelectedVariants] = useState({});

  // Current bill / cart
  const [saleReference, setSaleReference] = useState(() => generateSaleReference());
  const [cart, setCart] = useState([]);
  const [paymentMethod, setPaymentMethod] = useState("CASH");
  const [customers, setCustomers] = useState([]);
  const [posDiscounts, setPosDiscounts] = useState([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [selectedDiscountId, setSelectedDiscountId] = useState("");
  const [promoCode, setPromoCode] = useState("");
  const [redeemPoints, setRedeemPoints] = useState("0");
  const [discountPreview, setDiscountPreview] = useState({ total_discount: 0, final_total: 0 });
  const [customerName, setCustomerName] = useState("");
  const [notes, setNotes] = useState("");

  // Submission & receipt state
  const [submitting, setSubmitting] = useState(false);
  const [saleError, setSaleError] = useState("");
  const [completedReceipt, setCompletedReceipt] = useState(null);
  const [sessionSales, setSessionSales] = useState([]);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const [prodRes, catRes, userRes, discRes] = await Promise.all([
        apiRequest("/api/admin/products"),
        apiRequest("/api/admin/categories"),
        apiRequest("/api/admin/users"),
        apiRequest("/api/admin/discounts"),
      ]);
      const prodList = prodRes.products || [];
      setProducts(prodList);
      setCategories(catRes.categories || []);
      setCustomers((userRes.users || []).filter((u) => u.role === "customer"));
      setPosDiscounts((discRes.discounts || []).filter((d) => d.is_active && (d.channel === "pos" || d.channel === "both")));

      // Initialize default selected variant per active product
      setSelectedVariants((prev) => {
        const next = { ...prev };
        for (const p of prodList) {
          const activeVars = (p.variants || []).filter((v) => v.is_active);
          if (activeVars.length > 0 && !activeVars.some((v) => v.id === next[p.id])) {
            const inStockVar = activeVars.find((v) => Number(v.stock) > 0) || activeVars[0];
            next[p.id] = inStockVar.id;
          }
        }
        return next;
      });
    } catch (err) {
      setLoadError(err.message || "Failed to load products for POS.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCatalog();
  }, [loadCatalog]);

  const activeProducts = useMemo(() => {
    return products
      .map((p) => ({
        ...p,
        activeVariants: (p.variants || []).filter((v) => v.is_active),
      }))
      .filter((p) => p.is_active && p.activeVariants.length > 0);
  }, [products]);

  const filteredProducts = useMemo(() => {
    const q = search.trim().normalize("NFC").toLowerCase();
    return activeProducts.filter((p) => {
      if (categoryFilter && p.category !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      const productMatch =
        (p.name || "").normalize("NFC").toLowerCase().includes(q) ||
        (p.name_te || "").normalize("NFC").toLowerCase().includes(q) ||
        (p.description_te || "").normalize("NFC").toLowerCase().includes(q) ||
        (p.brand || "").toLowerCase().includes(q) ||
        (p.sku || "").toLowerCase().includes(q);
      const variantMatch = p.activeVariants.some(
        (v) =>
          (v.variant_name || "").toLowerCase().includes(q) ||
          (v.sku || "").toLowerCase().includes(q)
      );
      return productMatch || variantMatch;
    });
  }, [activeProducts, search, categoryFilter]);

  // Live stock lookup from latest backend catalog
  const variantLookup = useMemo(() => {
    const map = new Map();
    for (const p of activeProducts) {
      for (const v of p.activeVariants) {
        map.set(v.id, { product: p, variant: v });
      }
    }
    return map;
  }, [activeProducts]);

  const cartQtyByVariant = useMemo(() => {
    const map = new Map();
    for (const item of cart) {
      map.set(item.variant_id, item.quantity);
    }
    return map;
  }, [cart]);

  const grandTotal = useMemo(() => {
    return cart.reduce((sum, item) => sum + Number(item.unit_price) * Number(item.quantity), 0);
  }, [cart]);

  const totalUnits = useMemo(() => {
    return cart.reduce((sum, item) => sum + Number(item.quantity), 0);
  }, [cart]);

  function handleSelectVariant(productId, variantId) {
    setSelectedVariants((prev) => ({ ...prev, [productId]: Number(variantId) }));
  }

  function handleAddToCart(product, variant) {
    setSaleError("");
    setCompletedReceipt(null);
    const availableStock = Number(variant.stock || 0);
    if (availableStock <= 0) {
      setSaleError(`${product.name} (${variant.variant_name}) is out of stock.`);
      return;
    }

    setCart((prev) => {
      const existing = prev.find((it) => it.variant_id === variant.id);
      if (existing) {
        if (existing.quantity >= availableStock) {
          setSaleError(
            `Cannot add more ${product.name} (${variant.variant_name}). Only ${availableStock} in stock.`
          );
          return prev;
        }
        return prev.map((it) =>
          it.variant_id === variant.id
            ? { ...it, quantity: it.quantity + 1, max_stock: availableStock }
            : it
        );
      }
      return [
        ...prev,
        {
          product_id: product.id,
          variant_id: variant.id,
          product_name: product.name,
          variant_name: variant.variant_name,
          unit: variant.unit,
          sku: variant.sku || product.sku || "",
          unit_price: Number(variant.price),
          quantity: 1,
          max_stock: availableStock,
        },
      ];
    });
  }

  function handleUpdateQty(variantId, nextQty) {
    setSaleError("");
    const parsed = Number.parseInt(String(nextQty), 10);
    if (Number.isNaN(parsed) || parsed < 1) {
      return;
    }
    const live = variantLookup.get(variantId);
    const maxStock = live ? Number(live.variant.stock) : 0;
    if (parsed > maxStock) {
      setSaleError(`Only ${maxStock} unit(s) available in stock.`);
      return;
    }
    setCart((prev) =>
      prev.map((it) =>
        it.variant_id === variantId ? { ...it, quantity: parsed, max_stock: maxStock } : it
      )
    );
  }

  function handleRemoveItem(variantId) {
    setSaleError("");
    setCart((prev) => prev.filter((it) => it.variant_id !== variantId));
  }

  function handleClearBill() {
    setCart([]);
    setCustomerName("");
    setNotes("");
    setPaymentMethod("CASH");
    setSaleError("");
    setCompletedReceipt(null);
    setSaleReference(generateSaleReference());
  }

  async function handleCompleteSale(e) {
    e.preventDefault();
    if (cart.length === 0 || submitting) return;

    setSubmitting(true);
    setSaleError("");

    const payload = {
      sale_reference: saleReference,
      payment_method: paymentMethod,
      customer_id: selectedCustomerId ? Number(selectedCustomerId) : null,
      customer_name: customerName.trim() || null,
      notes: notes.trim() || null,
      discount_id: selectedDiscountId ? Number(selectedDiscountId) : null,
      discount_code: promoCode.trim() || null,
      redeem_points: Number(redeemPoints || 0),
      items: cart.map((it) => ({
        variant_id: it.variant_id,
        product_id: it.product_id,
        quantity: it.quantity,
      })),
    };

    try {
      const res = await apiRequest("/api/admin/inventory/in-store-sale", {
        method: "POST",
        body: payload,
      });

      const receipt = {
        already_recorded: Boolean(res.already_recorded),
        sale: res.sale,
        items: res.items || [],
      };

      setCompletedReceipt(receipt);
      setSessionSales((prev) => {
        if (prev.some((s) => s.sale.sale_reference === receipt.sale.sale_reference)) {
          return prev;
        }
        return [receipt, ...prev];
      });

      // Reset bill for next customer and refresh shared inventory
      setCart([]);
      setSelectedCustomerId("");
      setSelectedDiscountId("");
      setPromoCode("");
      setRedeemPoints("0");
      setDiscountPreview({ total_discount: 0, final_total: 0 });
      setCustomerName("");
      setNotes("");
      setPaymentMethod("CASH");
      setSaleReference(generateSaleReference());
      await loadCatalog();
    } catch (err) {
      setSaleError(err.message || "Failed to complete in-store sale.");
      // Refresh catalog in case stock changed concurrently
      await loadCatalog();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="pos-page" aria-label="Physical Store POS">
      <div className="pos-layout">
        {/* LEFT SIDE: Product Search & Selection */}
        <div className="panel pos-catalog-panel">
          <div className="panel-head">
            <div>
              <h2>Store Catalog</h2>
              <p className="muted-text">
                Select active products &amp; package sizes. Stock is shared live with online orders.
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={loadCatalog}
              disabled={loading}
            >
              {loading ? "Refreshing..." : "Refresh Stock"}
            </button>
          </div>

          <div className="pos-filters">
            <input
              type="search"
              className="form-control"
              placeholder={t("pos_inventory:searchProduct")}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label={t("pos_inventory:searchProduct")}
            />
            <select
              className="form-control"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label={t("common:categories")}
            >
              <option value="">{t("storefront:allCategories")}</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.name}>
                  {lv(cat, "name")}
                </option>
              ))}
            </select>
          </div>

          {loadError && (
            <div className="alert alert-error" role="alert">
              {loadError}
            </div>
          )}

          {loading ? (
            <div className="empty-state">Loading products and live stock...</div>
          ) : filteredProducts.length === 0 ? (
            <div className="empty-state">
              No active products match your search or category filter.
            </div>
          ) : (
            <div className="pos-product-grid">
              {filteredProducts.map((product) => {
                const selectedVarId =
                  selectedVariants[product.id] || product.activeVariants[0].id;
                const activeVariant =
                  product.activeVariants.find((v) => v.id === selectedVarId) ||
                  product.activeVariants[0];
                const stock = Number(activeVariant.stock || 0);
                const inCartQty = cartQtyByVariant.get(activeVariant.id) || 0;
                const remainingAddable = Math.max(0, stock - inCartQty);

                return (
                  <article key={product.id} className="pos-product-card">
                    <div className="pos-product-top">
                      {product.image_url ? (
                        <img
                          src={product.image_url}
                          alt={product.name}
                          className="pos-product-thumb"
                        />
                      ) : (
                        <div className="pos-product-thumb pos-thumb-placeholder" aria-hidden="true">
                          {(product.name || "P").slice(0, 1).toUpperCase()}
                        </div>
                      )}
                      <div className="pos-product-meta">
                        <div className="pos-product-cat">{product.category}</div>
                        <h3 className="pos-product-name">{lv(product, "name")}</h3>
                        {product.brand && <div className="pos-product-brand">{product.brand}</div>}
                      </div>
                    </div>

                    <div className="pos-variant-pills" role="group" aria-label={`Variants for ${product.name}`}>
                      {product.activeVariants.map((v) => {
                        const isSelected = v.id === activeVariant.id;
                        return (
                          <button
                            key={v.id}
                            type="button"
                            className={`pos-variant-pill ${isSelected ? "is-selected" : ""}`}
                            onClick={() => handleSelectVariant(product.id, v.id)}
                          >
                            {v.variant_name}
                          </button>
                        );
                      })}
                    </div>

                    <div className="pos-product-pricing">
                      <div>
                        <strong className="pos-price">{formatCurrency(activeVariant.price)}</strong>
                        {activeVariant.mrp && Number(activeVariant.mrp) > Number(activeVariant.price) && (
                          <span className="pos-mrp">{formatCurrency(activeVariant.mrp)}</span>
                        )}
                        <div className="pos-sku">
                          SKU: {activeVariant.sku || product.sku || "N/A"} · Unit: {activeVariant.unit}
                        </div>
                      </div>
                      <span
                        className={`badge ${
                          stock === 0
                            ? "badge-err"
                            : stock <= Number(activeVariant.low_stock_threshold ?? 5)
                            ? "badge-warn"
                            : "badge-ok"
                        }`}
                      >
                        {stock === 0 ? "Out of Stock" : `${stock} in stock`}
                      </span>
                    </div>

                    <button
                      type="button"
                      className="btn btn-primary pos-add-btn"
                      disabled={remainingAddable <= 0}
                      onClick={() => handleAddToCart(product, activeVariant)}
                    >
                      {stock === 0
                        ? "Out of Stock"
                        : remainingAddable === 0
                        ? `Max in Bill (${inCartQty})`
                        : inCartQty > 0
                        ? `Add Another (${inCartQty} in bill)`
                        : "Add to Bill"}
                    </button>
                  </article>
                );
              })}
            </div>
          )}
        </div>

        {/* RIGHT SIDE: Current Bill & Checkout */}
        <div className="pos-bill-col">
          <div className="panel pos-bill-panel">
            <div className="panel-head">
              <div>
                <h2>{t("pos_inventory:counterCart")}</h2>
                <div className="pos-ref-tag">Ref: {saleReference}</div>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleClearBill}
                disabled={submitting}
              >
                {t("pos_inventory:clearCart")}
              </button>
            </div>

            {saleError && (
              <div className="alert alert-error" role="alert">
                {saleError}
              </div>
            )}

            {cart.length === 0 ? (
              <div className="empty-state">
                {t("pos_inventory:emptyCounterCart")}
              </div>
            ) : (
              <div className="pos-cart-list">
                {cart.map((item) => {
                  const live = variantLookup.get(item.variant_id);
                  const liveStock = live ? Number(live.variant.stock) : item.max_stock;
                  const lineTotal = Number(item.unit_price) * Number(item.quantity);
                  return (
                    <div key={item.variant_id} className="pos-cart-row">
                      <div className="pos-cart-info">
                        <strong>{item.product_name}</strong>
                        <span className="pos-cart-sub">
                          {item.variant_name} · {formatCurrency(item.unit_price)} each
                          {item.sku ? ` · ${item.sku}` : ""}
                        </span>
                      </div>

                      <div className="pos-cart-controls">
                        <div className="pos-qty-box">
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            aria-label={`Decrease ${item.product_name} quantity`}
                            disabled={item.quantity <= 1 || submitting}
                            onClick={() => handleUpdateQty(item.variant_id, item.quantity - 1)}
                          >
                            −
                          </button>
                          <input
                            type="number"
                            min={1}
                            max={liveStock}
                            value={item.quantity}
                            disabled={submitting}
                            onChange={(e) => handleUpdateQty(item.variant_id, e.target.value)}
                            aria-label={`Quantity for ${item.product_name} ${item.variant_name}`}
                            className="pos-qty-input"
                          />
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            aria-label={`Increase ${item.product_name} quantity`}
                            disabled={item.quantity >= liveStock || submitting}
                            onClick={() => handleUpdateQty(item.variant_id, item.quantity + 1)}
                          >
                            +
                          </button>
                        </div>

                        <div className="pos-line-total">{formatCurrency(lineTotal)}</div>

                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleRemoveItem(item.variant_id)}
                          disabled={submitting}
                          aria-label={`Remove ${item.product_name}`}
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <form onSubmit={handleCompleteSale} className="pos-checkout-form">
              <div className="pos-totals-box">
                <div className="pos-total-row">
                  <span>Items / Units</span>
                  <span>
                    {cart.length} line(s) · {totalUnits} unit(s)
                  </span>
                </div>
                <div className="pos-total-row">
                  <span>{t("pos_inventory:subtotal")}</span>
                  <span>{formatCurrency(grandTotal)}</span>
                </div>
                {Number(discountPreview.total_discount) > 0 && (
                  <div className="pos-total-row">
                    <span>{t("common:discount")}</span>
                    <strong>−{formatCurrency(discountPreview.total_discount)}</strong>
                  </div>
                )}
                <div className="pos-total-row pos-grand-total">
                  <span>{t("pos_inventory:grandTotal")}</span>
                  <strong>
                    {formatCurrency(
                      Number(discountPreview.total_discount) > 0
                        ? discountPreview.final_total
                        : grandTotal
                    )}
                  </strong>
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="pos-reg-cust" className="form-label">
                  Registered Customer (Optional — for Offers &amp; Loyalty)
                </label>
                <select
                  id="pos-reg-cust"
                  className="form-control"
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  disabled={submitting}
                >
                  <option value="">Walk-in Customer</option>
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.email})
                    </option>
                  ))}
                </select>
              </div>

              <div className="pos-filters">
                <div>
                  <label htmlFor="pos-disc-sel" className="form-label">
                    Offer (Optional)
                  </label>
                  <select
                    id="pos-disc-sel"
                    className="form-control"
                    value={selectedDiscountId}
                    onChange={(e) => setSelectedDiscountId(e.target.value)}
                    disabled={submitting}
                  >
                    <option value="">No Offer Selected</option>
                    {posDiscounts.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.discount_type === "percentage" ? `${d.discount_value}%` : `₹${d.discount_value}`})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="pos-promo-code" className="form-label">
                    Promo Code
                  </label>
                  <input
                    id="pos-promo-code"
                    type="text"
                    className="form-control"
                    placeholder="Optional code"
                    value={promoCode}
                    onChange={(e) => setPromoCode(e.target.value)}
                    disabled={submitting}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label htmlFor="pos-redeem-pts" className="form-label">
                    Redeem Loyalty Pts
                  </label>
                  <input
                    id="pos-redeem-pts"
                    type="number"
                    min={0}
                    className="form-control"
                    value={redeemPoints}
                    onChange={(e) => setRedeemPoints(e.target.value)}
                    disabled={submitting || !selectedCustomerId}
                  />
                </div>
                <div style={{ display: "flex", alignItems: "flex-end" }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={cart.length === 0 || submitting}
                    onClick={async () => {
                      setSaleError("");
                      try {
                        const prevRes = await apiRequest("/api/admin/inventory/in-store-sale/preview-discount", {
                          method: "POST",
                          body: {
                            customer_id: selectedCustomerId ? Number(selectedCustomerId) : null,
                            discount_id: selectedDiscountId ? Number(selectedDiscountId) : null,
                            discount_code: promoCode.trim() || null,
                            redeem_points: Number(redeemPoints || 0),
                            items: cart.map((it) => ({
                              variant_id: it.variant_id,
                              product_id: it.product_id,
                              quantity: it.quantity,
                            })),
                          },
                        });
                        setDiscountPreview(prevRes);
                      } catch (err) {
                        setDiscountPreview({ total_discount: 0, final_total: grandTotal });
                        setSaleError(err.message || "Discount preview failed.");
                      }
                    }}
                  >
                    Apply / Preview Discount
                  </button>
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">{t("pos_inventory:paymentMethod")}</label>
                <div className="pos-payment-methods" role="group" aria-label={t("pos_inventory:paymentMethod")}>
                  {PAYMENT_METHODS.map((pm) => (
                    <button
                      key={pm.id}
                      type="button"
                      className={`pos-pay-btn ${paymentMethod === pm.id ? "is-selected" : ""}`}
                      onClick={() => setPaymentMethod(pm.id)}
                      disabled={submitting}
                    >
                      {t(pm.labelKey)}
                    </button>
                  ))}
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="pos-customer-name" className="form-label">
                  {t("pos_inventory:customerNameOptional")}
                </label>
                <input
                  id="pos-customer-name"
                  type="text"
                  maxLength={100}
                  className="form-control"
                  placeholder="Walk-in customer name"
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <div className="form-group">
                <label htmlFor="pos-notes" className="form-label">
                  {t("pos_inventory:notesOptional")}
                </label>
                <input
                  id="pos-notes"
                  type="text"
                  maxLength={500}
                  className="form-control"
                  placeholder="Counter note or reference"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary pos-complete-btn"
                disabled={cart.length === 0 || submitting}
              >
                {submitting
                  ? t("pos_inventory:completingSale")
                  : `${t("pos_inventory:completeSale")} · ${formatCurrency(grandTotal)}`}
              </button>
            </form>
          </div>

          {/* COMPLETED RECEIPT */}
          {completedReceipt && (
            <div className="panel pos-receipt-panel" aria-live="polite">
              <div className="panel-head">
                <div>
                  <h3>Counter Receipt</h3>
                  <p className="muted-text">
                    {completedReceipt.already_recorded
                      ? "Idempotent retry: existing sale returned without duplicate stock deduction."
                      : "Sale recorded and shared inventory updated."}
                  </p>
                </div>
                <div className="no-print" style={{ display: "flex", gap: "0.5rem" }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => window.print()}
                  >
                    {t("pos_inventory:printReceipt")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() =>
                      downloadAuthenticatedPdf(
                        `/api/admin/inventory/in-store-sales/${completedReceipt.sale.id}/receipt/pdf`,
                        `POS-${completedReceipt.sale.sale_reference || completedReceipt.sale.id}.pdf`
                      ).catch((err) => setError(err.message || "Could not download POS receipt PDF."))
                    }
                  >
                    {t("pos_inventory:downloadReceiptPdf")}
                  </button>
                </div>
              </div>

              <div className="pos-receipt-box">
                <div className="pos-receipt-header">
                  <strong>Sri Sai Balaji Kirana and General Stores</strong>
                  <span>Medak, Telangana – 502110</span>
                  <span>Bill Ref: {completedReceipt.sale.sale_reference}</span>
                  <span>
                    Payment: {completedReceipt.sale.payment_method} · Date:{" "}
                    {completedReceipt.sale.created_at}
                  </span>
                  {completedReceipt.sale.customer_name && (
                    <span>Customer: {completedReceipt.sale.customer_name}</span>
                  )}
                </div>

                <table className="data-table pos-receipt-table">
                  <thead>
                    <tr>
                      <th>Item</th>
                      <th>Qty</th>
                      <th>Rate</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {completedReceipt.items.map((it) => (
                      <tr key={it.id}>
                        <td>
                          {it.product_name} ({it.variant_label})
                        </td>
                        <td>{it.quantity}</td>
                        <td>{formatCurrency(it.unit_price)}</td>
                        <td>{formatCurrency(it.line_total)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="pos-receipt-total">
                  <span>Total Paid ({completedReceipt.sale.payment_method})</span>
                  <strong>{formatCurrency(completedReceipt.sale.total_amount)}</strong>
                </div>
              </div>
            </div>
          )}

          {/* CURRENT SHIFT SESSION SALES */}
          {sessionSales.length > 0 && (
            <div className="panel no-print">
              <div className="panel-head">
                <h3>Recent Counter Bills (This Session)</h3>
                <span className="muted-text">{sessionSales.length} bill(s)</span>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Reference</th>
                      <th>Payment</th>
                      <th>Total</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sessionSales.map((entry) => (
                      <tr key={entry.sale.sale_reference}>
                        <td>{entry.sale.sale_reference}</td>
                        <td>{entry.sale.payment_method}</td>
                        <td>{formatCurrency(entry.sale.total_amount)}</td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setCompletedReceipt(entry)}
                          >
                            View Receipt
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
