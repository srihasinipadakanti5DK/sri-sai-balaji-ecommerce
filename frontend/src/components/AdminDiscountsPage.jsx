import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const CATEGORY_LABELS = {
  customer_bill: "Type A: Customer Bill Discount",
  customer_product: "Type B: Customer + Product/Variant",
  product_offer: "Type C: General Product/Variant Offer",
  bill_offer: "Type C: Bill-Wide Offer",
};

export default function AdminDiscountsPage() {
  const { t, formatCurrency } = useLanguage();
  const [activeTab, setActiveTab] = useState("discounts"); // discounts | loyalty
  const [discounts, setDiscounts] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Discount form
  const [editingId, setEditingId] = useState(null);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [category, setCategory] = useState("customer_bill");
  const [customerId, setCustomerId] = useState("");
  const [productId, setProductId] = useState("");
  const [variantId, setVariantId] = useState("");
  const [discountType, setDiscountType] = useState("percentage");
  const [discountValue, setDiscountValue] = useState("10");
  const [minPurchase, setMinPurchase] = useState("0");
  const [minQty, setMinQty] = useState("1");
  const [maxDiscount, setMaxDiscount] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [maxUses, setMaxUses] = useState("");
  const [channel, setChannel] = useState("both");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  // Redemptions modal/panel
  const [redemptionsFor, setRedemptionsFor] = useState(null);
  const [redemptions, setRedemptions] = useState([]);

  // Loyalty settings & lookup
  const [loyalty, setLoyalty] = useState(null);
  const [savingLoyalty, setSavingLoyalty] = useState(false);
  const [lookupCustId, setLookupCustId] = useState("");
  const [custLoyalty, setCustLoyalty] = useState(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [dRes, uRes, pRes, lRes] = await Promise.all([
        apiRequest("/api/admin/discounts"),
        apiRequest("/api/admin/users"),
        apiRequest("/api/admin/products"),
        apiRequest("/api/admin/loyalty/settings"),
      ]);
      setDiscounts(dRes.discounts || []);
      setCustomers((uRes.users || []).filter((u) => u.role === "customer"));
      setProducts(pRes.products || []);
      setLoyalty(lRes.settings || null);
    } catch (err) {
      setError(err.message || "Failed to load discounts and loyalty settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const selectedProductVariants = useMemo(() => {
    const p = products.find((item) => String(item.id) === String(productId));
    return p?.variants || [];
  }, [products, productId]);

  async function handleCreateDiscount(e) {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setError("");
    setSuccess("");

    const payload = {
      name: name.trim(),
      code: code.trim() || null,
      discount_category: category,
      customer_id: customerId ? Number(customerId) : null,
      product_id: productId ? Number(productId) : null,
      variant_id: variantId ? Number(variantId) : null,
      discount_type: discountType,
      discount_value: Number(discountValue),
      min_purchase_amount: Number(minPurchase || 0),
      min_quantity: Number(minQty || 1),
      max_discount_amount: maxDiscount.trim() ? Number(maxDiscount) : null,
      start_date: startDate || null,
      end_date: endDate || null,
      max_uses: maxUses.trim() ? Number(maxUses) : null,
      channel,
      is_active: true,
      reason: reason.trim() || null,
    };

    try {
      if (editingId) {
        await apiRequest(`/api/admin/discounts/${editingId}`, { method: "PUT", body: payload });
        setSuccess(`Updated discount '${payload.name}'.`);
      } else {
        await apiRequest("/api/admin/discounts", { method: "POST", body: payload });
        setSuccess(`Created discount '${payload.name}'.`);
      }
      setEditingId(null);
      setName("");
      setCode("");
      setReason("");
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not save discount.");
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleDiscount(d) {
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/discounts/${d.id}/status`, {
        method: "PUT",
        body: { is_active: !d.is_active },
      });
      setSuccess(`Discount '${d.name}' is now ${!d.is_active ? "active" : "inactive"}.`);
      await loadAll();
    } catch (err) {
      setError(err.message || "Could not update discount status.");
    }
  }

  async function viewRedemptions(d) {
    try {
      const res = await apiRequest(`/api/admin/discounts/${d.id}/redemptions`);
      setRedemptionsFor(d);
      setRedemptions(res.redemptions || []);
    } catch (err) {
      setError(err.message || "Could not load redemption history.");
    }
  }

  async function handleSaveLoyalty(e) {
    e.preventDefault();
    if (!loyalty || savingLoyalty) return;
    setSavingLoyalty(true);
    setError("");
    setSuccess("");
    try {
      const res = await apiRequest("/api/admin/loyalty/settings", {
        method: "PUT",
        body: {
          earning_enabled: Boolean(loyalty.earning_enabled),
          redemption_enabled: Boolean(loyalty.redemption_enabled),
          points_per_amount: Number(loyalty.points_per_amount || 0),
          spend_unit_amount: Number(loyalty.spend_unit_amount || 100),
          min_eligible_purchase: Number(loyalty.min_eligible_purchase || 0),
          earning_channel: loyalty.earning_channel || "both",
          earn_on_cancelled: Boolean(loyalty.earn_on_cancelled),
          earn_on_refunded: Boolean(loyalty.earn_on_refunded),
          min_points_to_redeem: Number(loyalty.min_points_to_redeem || 0),
          point_value_rupees: Number(loyalty.point_value_rupees || 0),
          max_redeem_percent: Number(loyalty.max_redeem_percent ?? 50),
          max_redeem_amount:
            loyalty.max_redeem_amount !== null && loyalty.max_redeem_amount !== ""
              ? Number(loyalty.max_redeem_amount)
              : null,
          allow_combine_with_discount: Boolean(loyalty.allow_combine_with_discount),
          points_expiry_days:
            loyalty.points_expiry_days !== null && loyalty.points_expiry_days !== ""
              ? Number(loyalty.points_expiry_days)
              : null,
        },
      });
      setLoyalty(res.settings);
      setSuccess("Loyalty settings saved.");
    } catch (err) {
      setError(err.message || "Could not update loyalty settings.");
    } finally {
      setSavingLoyalty(false);
    }
  }

  async function handleLookupCustomerLoyalty(cid) {
    setLookupCustId(cid);
    if (!cid) {
      setCustLoyalty(null);
      return;
    }
    try {
      const res = await apiRequest(`/api/admin/loyalty/customers/${cid}`);
      setCustLoyalty(res);
    } catch (err) {
      setError(err.message || "Could not load customer loyalty ledger.");
    }
  }

  return (
    <section className="discounts-page" aria-label="Discounts, Offers and Loyalty">
      <div className="tab-bar" role="tablist" style={{ marginBottom: 16 }}>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "discounts"}
          className={`tab-btn ${activeTab === "discounts" ? "is-active" : ""}`}
          onClick={() => setActiveTab("discounts")}
        >
          Discounts &amp; Special Offers ({discounts.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "loyalty"}
          className={`tab-btn ${activeTab === "loyalty" ? "is-active" : ""}`}
          onClick={() => setActiveTab("loyalty")}
        >
          Loyalty Rewards &amp; Ledger
        </button>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      {success && (
        <div className="alert alert-success" role="status">
          {success}
        </div>
      )}

      {activeTab === "discounts" && (
        <div className="order-detail-grid">
          {/* Create / Edit Discount Form */}
          <div className="panel">
            <div className="panel-head">
              <h2>{editingId ? "Edit Discount / Offer" : "Create Discount / Offer"}</h2>
              {editingId && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    setEditingId(null);
                    setName("");
                    setCode("");
                    setReason("");
                  }}
                >
                  Cancel Edit
                </button>
              )}
            </div>
            <form onSubmit={handleCreateDiscount} className="auth-form">
              <label className="field-label" htmlFor="disc-cat">
                Offer Type
              </label>
              <select
                id="disc-cat"
                className="form-control"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="customer_bill">Type A: Customer-Specific Bill Discount</option>
                <option value="customer_product">Type B: Customer + Product/Variant</option>
                <option value="product_offer">Type C: General Product/Variant Offer</option>
                <option value="bill_offer">Type C: Bill-Wide Offer</option>
              </select>

              <label className="field-label" htmlFor="disc-name">
                Offer Name
              </label>
              <input
                id="disc-name"
                type="text"
                required
                minLength={2}
                className="form-control"
                placeholder="e.g., Loyal Customer 10% Off"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />

              <div className="pos-filters">
                <div>
                  <label className="field-label" htmlFor="disc-code">
                    Promo Code (Optional)
                  </label>
                  <input
                    id="disc-code"
                    type="text"
                    className="form-control"
                    placeholder="e.g., BALAJI10"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="disc-chan">
                    Channel
                  </label>
                  <select
                    id="disc-chan"
                    className="form-control"
                    value={channel}
                    onChange={(e) => setChannel(e.target.value)}
                  >
                    <option value="both">Online + POS</option>
                    <option value="online">Online Only</option>
                    <option value="pos">Physical POS Only</option>
                  </select>
                </div>
              </div>

              {(category === "customer_bill" ||
                category === "customer_product" ||
                category === "bill_offer") && (
                <>
                  <label className="field-label" htmlFor="disc-cust">
                    Customer{" "}
                    {category === "bill_offer" ? "(Optional — leave blank for all)" : "(Required)"}
                  </label>
                  <select
                    id="disc-cust"
                    className="form-control"
                    required={category !== "bill_offer"}
                    value={customerId}
                    onChange={(e) => setCustomerId(e.target.value)}
                  >
                    <option value="">All Registered Customers</option>
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.email})
                      </option>
                    ))}
                  </select>
                </>
              )}

              {(category === "customer_product" || category === "product_offer") && (
                <div className="pos-filters">
                  <div>
                    <label className="field-label" htmlFor="disc-prod">
                      Product (Required)
                    </label>
                    <select
                      id="disc-prod"
                      className="form-control"
                      required
                      value={productId}
                      onChange={(e) => {
                        setProductId(e.target.value);
                        setVariantId("");
                      }}
                    >
                      <option value="">Select Product...</option>
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="field-label" htmlFor="disc-var">
                      Variant (Optional)
                    </label>
                    <select
                      id="disc-var"
                      className="form-control"
                      value={variantId}
                      onChange={(e) => setVariantId(e.target.value)}
                    >
                      <option value="">All Variants of Product</option>
                      {selectedProductVariants.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.variant_name} ({formatCurrency(v.price)})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              <div className="pos-filters">
                <div>
                  <label className="field-label" htmlFor="disc-type">
                    Discount Type
                  </label>
                  <select
                    id="disc-type"
                    className="form-control"
                    value={discountType}
                    onChange={(e) => setDiscountType(e.target.value)}
                  >
                    <option value="percentage">Percentage (%)</option>
                    <option value="fixed">Fixed Amount (₹)</option>
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="disc-val">
                    Value
                  </label>
                  <input
                    id="disc-val"
                    type="number"
                    step="0.01"
                    min={0}
                    required
                    className="form-control"
                    value={discountValue}
                    onChange={(e) => setDiscountValue(e.target.value)}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label className="field-label" htmlFor="disc-minp">
                    Min Purchase (₹)
                  </label>
                  <input
                    id="disc-minp"
                    type="number"
                    step="0.01"
                    min={0}
                    className="form-control"
                    value={minPurchase}
                    onChange={(e) => setMinPurchase(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="disc-maxd">
                    Max Discount Cap (₹)
                  </label>
                  <input
                    id="disc-maxd"
                    type="number"
                    step="0.01"
                    min={0}
                    className="form-control"
                    placeholder="No cap"
                    value={maxDiscount}
                    onChange={(e) => setMaxDiscount(e.target.value)}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label className="field-label" htmlFor="disc-minq">
                    Min Quantity
                  </label>
                  <input
                    id="disc-minq"
                    type="number"
                    min={1}
                    className="form-control"
                    value={minQty}
                    onChange={(e) => setMinQty(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="disc-uses">
                    Max Uses (Optional)
                  </label>
                  <input
                    id="disc-uses"
                    type="number"
                    min={1}
                    className="form-control"
                    placeholder="Unlimited"
                    value={maxUses}
                    onChange={(e) => setMaxUses(e.target.value)}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label className="field-label" htmlFor="disc-sd">
                    Start Date
                  </label>
                  <input
                    id="disc-sd"
                    type="date"
                    className="form-control"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="disc-ed">
                    End Date
                  </label>
                  <input
                    id="disc-ed"
                    type="date"
                    className="form-control"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                  />
                </div>
              </div>

              <label className="field-label" htmlFor="disc-reason">
                Reason / Notes (Optional)
              </label>
              <input
                id="disc-reason"
                type="text"
                maxLength={300}
                className="form-control"
                placeholder="Reason for granting this offer"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />

              <button type="submit" className="btn btn-primary" disabled={saving} style={{ marginTop: 10 }}>
                {saving ? "Saving..." : editingId ? "Update Discount Offer" : "Create Discount Offer"}
              </button>
            </form>
          </div>

          {/* Discounts List */}
          <div className="panel">
            <div className="panel-head">
              <h2>{t("admin:discountsTitle")}</h2>
              <button type="button" className="btn btn-secondary btn-sm" onClick={loadAll}>
                Refresh
              </button>
            </div>

            {loading ? (
              <div className="empty-state">Loading offers...</div>
            ) : discounts.length === 0 ? (
              <div className="empty-state">No discount offers configured yet.</div>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Offer</th>
                      <th>Type &amp; Value</th>
                      <th>Channel &amp; Uses</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {discounts.map((d) => (
                      <tr key={d.id}>
                        <td>
                          <strong>{d.name}</strong>
                          <div className="muted-text">
                            {CATEGORY_LABELS[d.discount_category] || d.discount_category}
                            {d.code ? ` · Code: ${d.code}` : ""}
                            {d.customer_name ? ` · Customer: ${d.customer_name}` : ""}
                          </div>
                        </td>
                        <td>
                          {d.discount_type === "percentage"
                            ? `${d.discount_value}%`
                            : formatCurrency(d.discount_value)}
                          {d.max_discount_amount ? ` (max ${formatCurrency(d.max_discount_amount)})` : ""}
                        </td>
                        <td>
                          {d.channel} · {d.used_count}
                          {d.max_uses ? ` / ${d.max_uses}` : ""}
                        </td>
                        <td>
                          <span className={`badge ${d.is_active ? "badge-ok" : "badge-muted"}`}>
                            {d.is_active ? "Active" : "Inactive"}
                          </span>
                        </td>
                        <td>
                          <div className="btn-row">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => {
                                setEditingId(d.id);
                                setName(d.name || "");
                                setCode(d.code || "");
                                setCategory(d.discount_category || "customer_bill");
                                setCustomerId(d.customer_id ? String(d.customer_id) : "");
                                setProductId(d.product_id ? String(d.product_id) : "");
                                setVariantId(d.variant_id ? String(d.variant_id) : "");
                                setDiscountType(d.discount_type || "percentage");
                                setDiscountValue(String(d.discount_value ?? 0));
                                setMinPurchase(String(d.min_purchase_amount ?? 0));
                                setMinQty(String(d.min_quantity ?? 1));
                                setMaxDiscount(
                                  d.max_discount_amount !== null && d.max_discount_amount !== undefined
                                    ? String(d.max_discount_amount)
                                    : ""
                                );
                                setStartDate(d.start_date || "");
                                setEndDate(d.end_date || "");
                                setMaxUses(
                                  d.max_uses !== null && d.max_uses !== undefined ? String(d.max_uses) : ""
                                );
                                setChannel(d.channel || "both");
                                setReason(d.reason || "");
                              }}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => handleToggleDiscount(d)}
                            >
                              {d.is_active ? "Deactivate" : "Activate"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => viewRedemptions(d)}
                            >
                              History
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {redemptionsFor && (
              <div className="confirm-box" style={{ marginTop: 14 }}>
                <div className="panel-head">
                  <strong>Redemptions for {redemptionsFor.name}</strong>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setRedemptionsFor(null)}
                  >
                    Close
                  </button>
                </div>
                {redemptions.length === 0 ? (
                  <p className="muted-text">No redemptions recorded yet.</p>
                ) : (
                  <div className="sub-list">
                    {redemptions.map((r) => (
                      <div key={r.id} className="sub-list-item">
                        {r.channel.toUpperCase()} · {formatCurrency(r.discount_amount)} ·{" "}
                        {r.customer_name || "Guest"} · {r.redeemed_at}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "loyalty" && loyalty && (
        <div className="order-detail-grid">
          <div className="panel">
            <h2>{t("admin:loyaltySettingsTitle")}</h2>
            <p className="muted-text">
              Earning and redemption are disabled by default until you configure your store rates.
            </p>
            <form onSubmit={handleSaveLoyalty} className="auth-form">
              <label>
                <input
                  type="checkbox"
                  checked={Boolean(loyalty.earning_enabled)}
                  onChange={(e) => setLoyalty({ ...loyalty, earning_enabled: e.target.checked })}
                />{" "}
                Enable Loyalty Points Earning
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={Boolean(loyalty.redemption_enabled)}
                  onChange={(e) => setLoyalty({ ...loyalty, redemption_enabled: e.target.checked })}
                />{" "}
                Enable Loyalty Points Redemption
              </label>

              <div className="pos-filters">
                <div>
                  <label className="field-label">Points Earned</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    className="form-control"
                    value={loyalty.points_per_amount}
                    onChange={(e) => setLoyalty({ ...loyalty, points_per_amount: e.target.value })}
                  />
                </div>
                <div>
                  <label className="field-label">Per Spend Unit (₹)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={1}
                    className="form-control"
                    value={loyalty.spend_unit_amount}
                    onChange={(e) => setLoyalty({ ...loyalty, spend_unit_amount: e.target.value })}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label className="field-label">1 Point Value (₹)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    className="form-control"
                    value={loyalty.point_value_rupees}
                    onChange={(e) => setLoyalty({ ...loyalty, point_value_rupees: e.target.value })}
                  />
                </div>
                <div>
                  <label className="field-label">Min Points to Redeem</label>
                  <input
                    type="number"
                    min={0}
                    className="form-control"
                    value={loyalty.min_points_to_redeem}
                    onChange={(e) => setLoyalty({ ...loyalty, min_points_to_redeem: e.target.value })}
                  />
                </div>
              </div>

              <div className="pos-filters">
                <div>
                  <label className="field-label">Max Bill % Using Points</label>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    className="form-control"
                    value={loyalty.max_redeem_percent}
                    onChange={(e) => setLoyalty({ ...loyalty, max_redeem_percent: e.target.value })}
                  />
                </div>
                <div>
                  <label className="field-label">Earning Channel</label>
                  <select
                    className="form-control"
                    value={loyalty.earning_channel}
                    onChange={(e) => setLoyalty({ ...loyalty, earning_channel: e.target.value })}
                  >
                    <option value="both">Online + POS</option>
                    <option value="online">Online Only</option>
                    <option value="pos">POS Only</option>
                  </select>
                </div>
              </div>

              <label>
                <input
                  type="checkbox"
                  checked={Boolean(loyalty.allow_combine_with_discount)}
                  onChange={(e) =>
                    setLoyalty({ ...loyalty, allow_combine_with_discount: e.target.checked })
                  }
                />{" "}
                Allow combining points with promotional discounts
              </label>

              <button type="submit" className="btn btn-primary" disabled={savingLoyalty} style={{ marginTop: 10 }}>
                {savingLoyalty ? "Saving..." : "Save Loyalty Settings"}
              </button>
            </form>
          </div>

          <div className="panel">
            <h2>Customer Loyalty Ledger</h2>
            <select
              className="form-control"
              value={lookupCustId}
              onChange={(e) => handleLookupCustomerLoyalty(e.target.value)}
              aria-label="Select customer to view loyalty balance"
            >
              <option value="">Select Registered Customer...</option>
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.email})
                </option>
              ))}
            </select>

            {custLoyalty && (
              <div style={{ marginTop: 14 }}>
                <div className="kpi-card" style={{ marginBottom: 12 }}>
                  <div className="kpi-label">Available Balance ({custLoyalty.customer.name})</div>
                  <div className="kpi-value">{custLoyalty.balance} pts</div>
                </div>
                {(custLoyalty.ledger || []).length === 0 ? (
                  <div className="empty-state">No loyalty transactions recorded for this customer.</div>
                ) : (
                  <div className="sub-list">
                    {custLoyalty.ledger.map((l) => (
                      <div key={l.id} className="sub-list-item">
                        <strong>{l.entry_type.toUpperCase()}</strong> ({l.points_change > 0 ? `+${l.points_change}` : l.points_change} pts) · {l.reason} · {l.created_at}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
