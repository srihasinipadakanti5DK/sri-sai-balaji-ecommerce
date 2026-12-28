import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const PAGE_SIZE = 12;
const MOVEMENT_PAGE_SIZE = 20;

const MOVEMENT_TYPES = [
  "online_sale",
  "online_cancellation",
  "in_store_sale",
  "restock",
  "adjustment",
  "return",
];

function getVariantStockStatus(product, variant) {
  if (!product.is_active || !variant.is_active) return "Inactive";
  if (Number(variant.stock) === 0) return "Out of Stock";
  if (Number(variant.stock) <= Number(variant.low_stock_threshold)) return "Low Stock";
  return "In Stock";
}

function getStatusBadgeClass(status) {
  if (status === "In Stock") return "badge badge-ok";
  if (status === "Low Stock") return "badge badge-warn";
  if (status === "Out of Stock") return "badge badge-err";
  return "badge badge-muted";
}

export default function AdminInventoryPage() {
  const { t } = useLanguage();
  const [activeTab, setActiveTab] = useState("overview");
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [lowStockData, setLowStockData] = useState({ out_of_stock: [], approaching_low_stock: [] });
  const [recentMovements, setRecentMovements] = useState([]);
  const [totalMovementsCount, setTotalMovementsCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  // Overview table filters
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);

  // Restock state
  const [restockProductId, setRestockProductId] = useState("");
  const [restockVariantId, setRestockVariantId] = useState("");
  const [restockQty, setRestockQty] = useState("1");
  const [restockReason, setRestockReason] = useState("Supplier delivery");
  const [restockRef, setRestockRef] = useState("");
  const [restockNotes, setRestockNotes] = useState("");
  const [confirmRestock, setConfirmRestock] = useState(false);
  const [submittingRestock, setSubmittingRestock] = useState(false);

  // Adjust state
  const [adjustProductId, setAdjustProductId] = useState("");
  const [adjustVariantId, setAdjustVariantId] = useState("");
  const [adjustQty, setAdjustQty] = useState("");
  const [adjustReason, setAdjustReason] = useState("");
  const [adjustNotes, setAdjustNotes] = useState("");
  const [confirmAdjust, setConfirmAdjust] = useState(false);
  const [submittingAdjust, setSubmittingAdjust] = useState(false);

  // Return state
  const [returnSourceType, setReturnSourceType] = useState("in_store_sale");
  const [returnSourceRef, setReturnSourceRef] = useState("");
  const [returnRef, setReturnRef] = useState("");
  const [returnProductId, setReturnProductId] = useState("");
  const [returnVariantId, setReturnVariantId] = useState("");
  const [returnQty, setReturnQty] = useState("1");
  const [returnReason, setReturnReason] = useState("");
  const [returnSellable, setReturnSellable] = useState(true);
  const [returnNotes, setReturnNotes] = useState("");
  const [confirmReturn, setConfirmReturn] = useState(false);
  const [submittingReturn, setSubmittingReturn] = useState(false);

  // Movement history filters
  const [mvProductId, setMvProductId] = useState("");
  const [mvVariantId, setMvVariantId] = useState("");
  const [mvType, setMvType] = useState("");
  const [mvDateFrom, setMvDateFrom] = useState("");
  const [mvDateTo, setMvDateTo] = useState("");
  const [mvOffset, setMvOffset] = useState(0);
  const [movements, setMovements] = useState([]);
  const [movementsTotal, setMovementsTotal] = useState(0);
  const [loadingMovements, setLoadingMovements] = useState(false);

  const loadOverviewData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [prodRes, catRes, lowRes, mvRes] = await Promise.all([
        apiRequest("/api/admin/products"),
        apiRequest("/api/admin/categories"),
        apiRequest("/api/admin/inventory/low-stock"),
        apiRequest("/api/admin/inventory/movements?limit=5&offset=0"),
      ]);
      const prodList = prodRes.products || [];
      setProducts(prodList);
      setCategories(catRes.categories || []);
      setLowStockData({
        out_of_stock: lowRes.out_of_stock || [],
        approaching_low_stock: lowRes.approaching_low_stock || [],
      });
      setRecentMovements(mvRes.movements || []);
      setTotalMovementsCount(mvRes.total || 0);

      if (prodList.length > 0) {
        const firstActive = prodList.find((p) => p.is_active) || prodList[0];
        const firstVar = (firstActive.variants || [])[0];
        setRestockProductId((prev) => prev || String(firstActive.id));
        setRestockVariantId((prev) => prev || (firstVar ? String(firstVar.id) : ""));
        setAdjustProductId((prev) => prev || String(firstActive.id));
        setAdjustVariantId((prev) => prev || (firstVar ? String(firstVar.id) : ""));
        setReturnProductId((prev) => prev || String(firstActive.id));
        setReturnVariantId((prev) => prev || (firstVar ? String(firstVar.id) : ""));
      }
    } catch (err) {
      setError(err.message || "Failed to load inventory data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverviewData();
  }, [loadOverviewData]);

  const loadMovements = useCallback(async () => {
    setLoadingMovements(true);
    try {
      const params = new URLSearchParams();
      params.set("limit", String(MOVEMENT_PAGE_SIZE));
      params.set("offset", String(mvOffset));
      if (mvProductId) params.set("product_id", mvProductId);
      if (mvVariantId) params.set("variant_id", mvVariantId);
      if (mvType) params.set("movement_type", mvType);
      if (mvDateFrom) params.set("date_from", `${mvDateFrom} 00:00:00`);
      if (mvDateTo) params.set("date_to", `${mvDateTo} 23:59:59`);
      const res = await apiRequest(`/api/admin/inventory/movements?${params.toString()}`);
      setMovements(res.movements || []);
      setMovementsTotal(res.total || 0);
    } catch (err) {
      setActionError(err.message || "Failed to load stock movement history.");
    } finally {
      setLoadingMovements(false);
    }
  }, [mvOffset, mvProductId, mvVariantId, mvType, mvDateFrom, mvDateTo]);

  useEffect(() => {
    if (activeTab === "history") {
      loadMovements();
    }
  }, [activeTab, loadMovements]);

  // Flatten product variants for the Stock Overview table
  const allVariantRows = useMemo(() => {
    const rows = [];
    for (const p of products) {
      for (const v of p.variants || []) {
        rows.push({
          product: p,
          variant: v,
          status: getVariantStockStatus(p, v),
        });
      }
    }
    return rows;
  }, [products]);

  const dashboardMetrics = useMemo(() => {
    const activeProducts = products.filter((p) => p.is_active).length;
    let activeVariants = 0;
    let totalStockUnits = 0;
    for (const p of products) {
      if (!p.is_active) continue;
      for (const v of p.variants || []) {
        if (v.is_active) {
          activeVariants += 1;
          totalStockUnits += Number(v.stock || 0);
        }
      }
    }
    return {
      activeProducts,
      activeVariants,
      totalStockUnits,
      lowStockCount: lowStockData.approaching_low_stock.length,
      outOfStockCount: lowStockData.out_of_stock.length,
    };
  }, [products, lowStockData]);

  const filteredRows = useMemo(() => {
    const term = search.trim().toLowerCase();
    return allVariantRows.filter(({ product, variant, status }) => {
      if (categoryFilter && (product.category || "").toLowerCase() !== categoryFilter.toLowerCase()) {
        return false;
      }
      if (statusFilter === "in_stock" && status !== "In Stock") return false;
      if (statusFilter === "low_stock" && status !== "Low Stock") return false;
      if (statusFilter === "out_of_stock" && status !== "Out of Stock") return false;
      if (statusFilter === "inactive" && status !== "Inactive") return false;
      if (!term) return true;
      return (
        (product.name || "").toLowerCase().includes(term) ||
        (product.brand || "").toLowerCase().includes(term) ||
        (variant.variant_name || "").toLowerCase().includes(term) ||
        (variant.sku || "").toLowerCase().includes(term)
      );
    });
  }, [allVariantRows, search, categoryFilter, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedRows = filteredRows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function findVariant(pid, vid) {
    const prod = products.find((p) => String(p.id) === String(pid));
    if (!prod) return null;
    return (prod.variants || []).find((v) => String(v.id) === String(vid)) || null;
  }

  function openQuickRestock(pid, vid) {
    setActionError("");
    setSuccessMsg("");
    setRestockProductId(String(pid));
    setRestockVariantId(String(vid));
    setConfirmRestock(false);
    setActiveTab("restock");
  }

  function openQuickAdjust(pid, vid) {
    setActionError("");
    setSuccessMsg("");
    setAdjustProductId(String(pid));
    setAdjustVariantId(String(vid));
    setConfirmAdjust(false);
    setActiveTab("adjust");
  }

  // Restock handlers
  const selectedRestockProd = products.find((p) => String(p.id) === String(restockProductId));
  const selectedRestockVar = findVariant(restockProductId, restockVariantId);

  function handleRestockPrecheck(e) {
    e.preventDefault();
    setActionError("");
    setSuccessMsg("");
    const qty = Number(restockQty);
    if (!selectedRestockProd || !selectedRestockVar) {
      setActionError("Please select a valid product and variant.");
      return;
    }
    if (!selectedRestockProd.is_active || !selectedRestockVar.is_active) {
      setActionError("Inactive products or variants cannot be restocked here.");
      return;
    }
    if (!Number.isInteger(qty) || qty <= 0) {
      setActionError("Restock quantity must be a positive whole number.");
      return;
    }
    if (!restockReason.trim()) {
      setActionError("Restock reason is required.");
      return;
    }
    setConfirmRestock(true);
  }

  async function handleRestockConfirm() {
    setActionError("");
    setSubmittingRestock(true);
    try {
      const res = await apiRequest("/api/admin/inventory/restock", {
        method: "POST",
        body: {
          variant_id: Number(restockVariantId),
          quantity: Number(restockQty),
          reason: restockReason.trim(),
          supplier_reference: restockRef.trim() || null,
          notes: restockNotes.trim() || null,
        },
      });
      setConfirmRestock(false);
      setRestockQty("1");
      setRestockRef("");
      setRestockNotes("");
      setSuccessMsg(
        `Restocked ${selectedRestockProd?.name} (${selectedRestockVar?.variant_name}): ${res.stock_before} -> ${res.stock_after}.`
      );
      await loadOverviewData();
    } catch (err) {
      setConfirmRestock(false);
      setActionError(err.message || "Restock failed.");
    } finally {
      setSubmittingRestock(false);
    }
  }

  // Adjust handlers
  const selectedAdjustProd = products.find((p) => String(p.id) === String(adjustProductId));
  const selectedAdjustVar = findVariant(adjustProductId, adjustVariantId);
  const parsedAdjustQty = Number(adjustQty);
  const adjustPreviewAfter =
    selectedAdjustVar && Number.isInteger(parsedAdjustQty)
      ? Number(selectedAdjustVar.stock) + parsedAdjustQty
      : null;

  function handleAdjustPrecheck(e) {
    e.preventDefault();
    setActionError("");
    setSuccessMsg("");
    if (!selectedAdjustVar) {
      setActionError("Please select a valid product and variant.");
      return;
    }
    if (!Number.isInteger(parsedAdjustQty) || parsedAdjustQty === 0) {
      setActionError("Adjustment quantity must be a non-zero whole number.");
      return;
    }
    if (adjustPreviewAfter !== null && adjustPreviewAfter < 0) {
      setActionError("Adjustment cannot result in negative stock.");
      return;
    }
    if (!adjustReason.trim()) {
      setActionError("A meaningful reason is required for stock adjustments.");
      return;
    }
    setConfirmAdjust(true);
  }

  async function handleAdjustConfirm() {
    setActionError("");
    setSubmittingAdjust(true);
    try {
      const res = await apiRequest("/api/admin/inventory/adjust", {
        method: "POST",
        body: {
          variant_id: Number(adjustVariantId),
          quantity_change: parsedAdjustQty,
          reason: adjustReason.trim(),
          notes: adjustNotes.trim() || null,
        },
      });
      setConfirmAdjust(false);
      setAdjustQty("");
      setAdjustReason("");
      setAdjustNotes("");
      setSuccessMsg(
        `Adjusted ${selectedAdjustProd?.name} (${selectedAdjustVar?.variant_name}): ${res.stock_before} -> ${res.stock_after}.`
      );
      await loadOverviewData();
    } catch (err) {
      setConfirmAdjust(false);
      setActionError(err.message || "Stock adjustment failed.");
    } finally {
      setSubmittingAdjust(false);
    }
  }

  // Return handlers
  const selectedReturnProd = products.find((p) => String(p.id) === String(returnProductId));
  const selectedReturnVar = findVariant(returnProductId, returnVariantId);

  function handleReturnPrecheck(e) {
    e.preventDefault();
    setActionError("");
    setSuccessMsg("");
    const qty = Number(returnQty);
    if (!returnSourceRef.trim() || !returnRef.trim()) {
      setActionError("Original source reference and unique return reference are required.");
      return;
    }
    if (!selectedReturnVar) {
      setActionError("Please select a valid product and variant.");
      return;
    }
    if (!Number.isInteger(qty) || qty <= 0) {
      setActionError("Return quantity must be a positive whole number.");
      return;
    }
    if (!returnReason.trim()) {
      setActionError("Return reason is required.");
      return;
    }
    if (!returnSellable) {
      setActionError("Damaged, expired, or unsellable items cannot be restocked into sellable inventory.");
      return;
    }
    setConfirmReturn(true);
  }

  async function handleReturnConfirm() {
    setActionError("");
    setSubmittingReturn(true);
    try {
      const res = await apiRequest("/api/admin/inventory/return", {
        method: "POST",
        body: {
          variant_id: Number(returnVariantId),
          quantity: Number(returnQty),
          reason: returnReason.trim(),
          return_reference: returnRef.trim(),
          source_type: returnSourceType,
          source_reference: returnSourceRef.trim(),
          is_sellable: returnSellable,
          notes: returnNotes.trim() || null,
        },
      });
      setConfirmReturn(false);
      setReturnRef("");
      setReturnQty("1");
      setReturnReason("");
      setReturnNotes("");
      setSuccessMsg(
        `Return restocked for ${selectedReturnProd?.name} (${selectedReturnVar?.variant_name}): ${res.stock_before} -> ${res.stock_after}.`
      );
      await loadOverviewData();
    } catch (err) {
      setConfirmReturn(false);
      setActionError(err.message || "Return processing failed.");
    } finally {
      setSubmittingReturn(false);
    }
  }

  const mvFilterProd = products.find((p) => String(p.id) === String(mvProductId));

  return (
    <div className="overview-stack">
      <div className="page-toolbar">
        <div>
          <h2 className="section-title">{t("admin:inventoryTitle")}</h2>
          <p className="muted-text">
            Authoritative variant stock shared across online orders and Sri Sai Balaji counter sales.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={loadOverviewData}>
          Refresh Inventory
        </button>
      </div>

      <div className="tab-bar" role="tablist" aria-label="Inventory sections">
        {[
          { id: "overview", label: "Stock Overview" },
          { id: "restock", label: "Restock" },
          { id: "adjust", label: "Adjust Stock" },
          { id: "return", label: "Returns" },
          { id: "low_stock", label: `Low Stock (${dashboardMetrics.lowStockCount + dashboardMetrics.outOfStockCount})` },
          { id: "history", label: "Movement History" },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={`tab-btn ${activeTab === tab.id ? "is-active" : ""}`}
            onClick={() => {
              setActionError("");
              setSuccessMsg("");
              setActiveTab(tab.id);
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {successMsg && (
        <div className="alert alert-success" role="status">
          {successMsg}
        </div>
      )}
      {actionError && (
        <div className="alert alert-error" role="alert">
          {actionError}
        </div>
      )}
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <div className="state-box">Loading shared inventory...</div>
      ) : (
        <>
          {activeTab === "overview" && (
            <>
              <div className="kpi-grid">
                <div className="kpi-card">
                  <span className="kpi-label">Active Products</span>
                  <strong className="kpi-value">{dashboardMetrics.activeProducts}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Active Variants</span>
                  <strong className="kpi-value">{dashboardMetrics.activeVariants}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Total Stock Units</span>
                  <strong className="kpi-value">{dashboardMetrics.totalStockUnits}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Low-Stock Variants</span>
                  <strong className="kpi-value">{dashboardMetrics.lowStockCount}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Out-of-Stock Variants</span>
                  <strong className="kpi-value">{dashboardMetrics.outOfStockCount}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Recorded Movements</span>
                  <strong className="kpi-value">{totalMovementsCount}</strong>
                </div>
              </div>

              <section className="panel">
                <div className="filter-bar">
                  <input
                    type="search"
                    className="text-input"
                    placeholder="Search by product name, brand, pack size, or SKU..."
                    aria-label="Search inventory"
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                  />
                  <select
                    className="text-input"
                    aria-label="Filter by category"
                    value={categoryFilter}
                    onChange={(e) => {
                      setCategoryFilter(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="">All Categories</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.name}>{c.name}</option>
                    ))}
                  </select>
                  <select
                    className="text-input"
                    aria-label="Filter by stock status"
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="all">All Stock Statuses</option>
                    <option value="in_stock">In Stock</option>
                    <option value="low_stock">Low Stock</option>
                    <option value="out_of_stock">Out of Stock</option>
                    <option value="inactive">Inactive</option>
                  </select>
                </div>

                {pagedRows.length === 0 ? (
                  <div className="state-box">No product variants match your filters.</div>
                ) : (
                  <>
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Image</th>
                            <th>Product &amp; Brand</th>
                            <th>Category</th>
                            <th>Variant</th>
                            <th>SKU</th>
                            <th>Stock</th>
                            <th>Threshold</th>
                            <th>Price</th>
                            <th>Status</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {pagedRows.map(({ product, variant, status }) => (
                            <tr key={variant.id}>
                              <td>
                                {product.image_url ? (
                                  <img src={product.image_url} alt={product.name} className="thumb-img" />
                                ) : (
                                  <div className="thumb-placeholder" aria-hidden="true">
                                    {product.name.slice(0, 2).toUpperCase()}
                                  </div>
                                )}
                              </td>
                              <td>
                                <strong>{product.name}</strong>
                                {product.brand && <div className="muted-text">{product.brand}</div>}
                              </td>
                              <td>{product.category || "—"}</td>
                              <td>{variant.variant_name} ({variant.unit})</td>
                              <td>{variant.sku || "—"}</td>
                              <td><strong>{variant.stock}</strong></td>
                              <td>{variant.low_stock_threshold}</td>
                              <td>Rs. {Number(variant.price).toFixed(2)}</td>
                              <td>
                                <span className={getStatusBadgeClass(status)}>{status}</span>
                              </td>
                              <td>
                                <div className="row-actions">
                                  <button
                                    type="button"
                                    className="btn btn-secondary btn-sm"
                                    disabled={!product.is_active || !variant.is_active}
                                    onClick={() => openQuickRestock(product.id, variant.id)}
                                  >
                                    Restock
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-secondary btn-sm"
                                    onClick={() => openQuickAdjust(product.id, variant.id)}
                                  >
                                    Adjust
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {totalPages > 1 && (
                      <div className="pagination-bar">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={safePage <= 1}
                          onClick={() => setPage((p) => Math.max(1, p - 1))}
                        >
                          Previous
                        </button>
                        <span className="muted-text">
                          Page {safePage} of {totalPages} ({filteredRows.length} variants)
                        </span>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={safePage >= totalPages}
                          onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                        >
                          Next
                        </button>
                      </div>
                    )}
                  </>
                )}
              </section>

              <section className="panel">
                <div className="panel-header">
                  <h2>Recent Stock Movements</h2>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setActiveTab("history")}
                  >
                    View Full History
                  </button>
                </div>
                {recentMovements.length === 0 ? (
                  <div className="empty-inline">No stock movements recorded yet.</div>
                ) : (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Time</th>
                          <th>Product &amp; Variant</th>
                          <th>Type</th>
                          <th>Change</th>
                          <th>Before → After</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {recentMovements.map((m) => (
                          <tr key={m.id}>
                            <td>{m.created_at}</td>
                            <td>{m.product_name} ({m.variant_label})</td>
                            <td><span className="badge badge-muted">{m.movement_type}</span></td>
                            <td>
                              <span className={m.quantity_change > 0 ? "badge badge-ok" : "badge badge-err"}>
                                {m.quantity_change > 0 ? `+${m.quantity_change}` : m.quantity_change}
                              </span>
                            </td>
                            <td>{m.stock_before} → {m.stock_after}</td>
                            <td>{m.reason}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}

          {activeTab === "restock" && (
            <section className="panel" aria-label="Restock variant">
              <div className="panel-header">
                <h2>Restock Supplier Inventory</h2>
              </div>
              <form onSubmit={handleRestockPrecheck} className="form-grid">
                <div>
                  <label className="field-label" htmlFor="restock-prod">Product *</label>
                  <select
                    id="restock-prod"
                    className="text-input"
                    value={restockProductId}
                    onChange={(e) => {
                      const pid = e.target.value;
                      setRestockProductId(pid);
                      const p = products.find((x) => String(x.id) === pid);
                      const fv = (p?.variants || [])[0];
                      setRestockVariantId(fv ? String(fv.id) : "");
                      setConfirmRestock(false);
                    }}
                  >
                    {products.map((p) => (
                      <option key={p.id} value={String(p.id)}>
                        {p.name} {p.is_active ? "" : "[Inactive]"}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="restock-var">Variant *</label>
                  <select
                    id="restock-var"
                    className="text-input"
                    value={restockVariantId}
                    onChange={(e) => {
                      setRestockVariantId(e.target.value);
                      setConfirmRestock(false);
                    }}
                  >
                    {(selectedRestockProd?.variants || []).map((v) => (
                      <option key={v.id} value={String(v.id)}>
                        {v.variant_name} — Stock: {v.stock} {v.is_active ? "" : "[Inactive]"}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="restock-qty">Quantity to Add *</label>
                  <input
                    id="restock-qty"
                    type="number"
                    min="1"
                    step="1"
                    required
                    className="text-input"
                    value={restockQty}
                    onChange={(e) => {
                      setRestockQty(e.target.value);
                      setConfirmRestock(false);
                    }}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="restock-ref">Supplier Reference</label>
                  <input
                    id="restock-ref"
                    className="text-input"
                    value={restockRef}
                    onChange={(e) => setRestockRef(e.target.value)}
                    placeholder="e.g. SUP-BILL-104"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="restock-reason">Reason *</label>
                  <input
                    id="restock-reason"
                    className="text-input"
                    required
                    value={restockReason}
                    onChange={(e) => setRestockReason(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="restock-notes">Notes</label>
                  <input
                    id="restock-notes"
                    className="text-input"
                    value={restockNotes}
                    onChange={(e) => setRestockNotes(e.target.value)}
                    placeholder="Optional batch notes"
                  />
                </div>
                <div className="form-actions form-span-2">
                  <button type="submit" className="btn btn-primary">
                    Review Restock
                  </button>
                </div>
              </form>

              {confirmRestock && selectedRestockVar && (
                <div className="confirm-box" role="alertdialog" aria-label="Confirm restock">
                  <p>
                    Add <strong>{restockQty}</strong> units to{" "}
                    <strong>{selectedRestockProd?.name} ({selectedRestockVar.variant_name})</strong>?
                    Stock will change from <strong>{selectedRestockVar.stock}</strong> to{" "}
                    <strong>{Number(selectedRestockVar.stock) + Number(restockQty)}</strong>.
                  </p>
                  <div className="form-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={submittingRestock}
                      onClick={handleRestockConfirm}
                    >
                      {submittingRestock ? "Restocking..." : "Confirm Restock"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setConfirmRestock(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}

          {activeTab === "adjust" && (
            <section className="panel" aria-label="Stock adjustment">
              <div className="panel-header">
                <h2>Manual Stock Adjustment</h2>
              </div>
              <form onSubmit={handleAdjustPrecheck} className="form-grid">
                <div>
                  <label className="field-label" htmlFor="adj-prod">Product *</label>
                  <select
                    id="adj-prod"
                    className="text-input"
                    value={adjustProductId}
                    onChange={(e) => {
                      const pid = e.target.value;
                      setAdjustProductId(pid);
                      const p = products.find((x) => String(x.id) === pid);
                      const fv = (p?.variants || [])[0];
                      setAdjustVariantId(fv ? String(fv.id) : "");
                      setConfirmAdjust(false);
                    }}
                  >
                    {products.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="adj-var">Variant *</label>
                  <select
                    id="adj-var"
                    className="text-input"
                    value={adjustVariantId}
                    onChange={(e) => {
                      setAdjustVariantId(e.target.value);
                      setConfirmAdjust(false);
                    }}
                  >
                    {(selectedAdjustProd?.variants || []).map((v) => (
                      <option key={v.id} value={String(v.id)}>
                        {v.variant_name} — Current Stock: {v.stock}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="adj-qty">Adjustment Quantity (+/-) *</label>
                  <input
                    id="adj-qty"
                    type="number"
                    step="1"
                    required
                    className="text-input"
                    value={adjustQty}
                    onChange={(e) => {
                      setAdjustQty(e.target.value);
                      setConfirmAdjust(false);
                    }}
                    placeholder="e.g. -2 for damage or +3 for audit"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="adj-reason">Reason *</label>
                  <input
                    id="adj-reason"
                    className="text-input"
                    required
                    value={adjustReason}
                    onChange={(e) => setAdjustReason(e.target.value)}
                    placeholder="e.g. Damaged packet / Physical count correction"
                  />
                </div>
                <div className="form-span-2">
                  <label className="field-label" htmlFor="adj-notes">Notes</label>
                  <input
                    id="adj-notes"
                    className="text-input"
                    value={adjustNotes}
                    onChange={(e) => setAdjustNotes(e.target.value)}
                  />
                </div>
                {selectedAdjustVar && (
                  <div className="form-span-2 muted-text">
                    Previous stock: <strong>{selectedAdjustVar.stock}</strong> · Adjustment:{" "}
                    <strong>{adjustQty || 0}</strong> · Resulting stock:{" "}
                    <strong>{adjustPreviewAfter !== null ? adjustPreviewAfter : "—"}</strong>
                  </div>
                )}
                <div className="form-actions form-span-2">
                  <button type="submit" className="btn btn-primary">
                    Review Adjustment
                  </button>
                </div>
              </form>

              {confirmAdjust && selectedAdjustVar && (
                <div className="confirm-box" role="alertdialog" aria-label="Confirm stock adjustment">
                  <p>
                    Apply adjustment of <strong>{parsedAdjustQty}</strong> to{" "}
                    <strong>{selectedAdjustProd?.name} ({selectedAdjustVar.variant_name})</strong>?
                    Stock will change from <strong>{selectedAdjustVar.stock}</strong> to{" "}
                    <strong>{adjustPreviewAfter}</strong>.
                  </p>
                  <div className="form-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={submittingAdjust}
                      onClick={handleAdjustConfirm}
                    >
                      {submittingAdjust ? "Applying..." : "Confirm Adjustment"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setConfirmAdjust(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}

          {activeTab === "return" && (
            <section className="panel" aria-label="Sellable return processing">
              <div className="panel-header">
                <h2>Process Customer Return</h2>
              </div>
              <form onSubmit={handleReturnPrecheck} className="form-grid">
                <div>
                  <label className="field-label" htmlFor="ret-src-type">Original Source Type *</label>
                  <select
                    id="ret-src-type"
                    className="text-input"
                    value={returnSourceType}
                    onChange={(e) => setReturnSourceType(e.target.value)}
                  >
                    <option value="in_store_sale">Physical Counter Sale</option>
                    <option value="online_order">Online Order</option>
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-src-ref">
                    {returnSourceType === "online_order" ? "Order Number *" : "Sale Reference *"}
                  </label>
                  <input
                    id="ret-src-ref"
                    className="text-input"
                    required
                    value={returnSourceRef}
                    onChange={(e) => setReturnSourceRef(e.target.value)}
                    placeholder={returnSourceType === "online_order" ? "e.g. SHP-..." : "e.g. POS-..."}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-ref">Unique Return Reference *</label>
                  <input
                    id="ret-ref"
                    className="text-input"
                    required
                    value={returnRef}
                    onChange={(e) => setReturnRef(e.target.value)}
                    placeholder="e.g. RET-20261209-001"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-qty">Return Quantity *</label>
                  <input
                    id="ret-qty"
                    type="number"
                    min="1"
                    step="1"
                    required
                    className="text-input"
                    value={returnQty}
                    onChange={(e) => setReturnQty(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-prod">Product *</label>
                  <select
                    id="ret-prod"
                    className="text-input"
                    value={returnProductId}
                    onChange={(e) => {
                      const pid = e.target.value;
                      setReturnProductId(pid);
                      const p = products.find((x) => String(x.id) === pid);
                      const fv = (p?.variants || [])[0];
                      setReturnVariantId(fv ? String(fv.id) : "");
                    }}
                  >
                    {products.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-var">Variant *</label>
                  <select
                    id="ret-var"
                    className="text-input"
                    value={returnVariantId}
                    onChange={(e) => setReturnVariantId(e.target.value)}
                  >
                    {(selectedReturnProd?.variants || []).map((v) => (
                      <option key={v.id} value={String(v.id)}>
                        {v.variant_name} — Stock: {v.stock}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-reason">Return Reason *</label>
                  <input
                    id="ret-reason"
                    className="text-input"
                    required
                    value={returnReason}
                    onChange={(e) => setReturnReason(e.target.value)}
                    placeholder="e.g. Unopened item returned by customer"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="ret-notes">Notes</label>
                  <input
                    id="ret-notes"
                    className="text-input"
                    value={returnNotes}
                    onChange={(e) => setReturnNotes(e.target.value)}
                  />
                </div>
                <div className="checkbox-row form-span-2">
                  <input
                    id="ret-sellable"
                    type="checkbox"
                    checked={returnSellable}
                    onChange={(e) => setReturnSellable(e.target.checked)}
                  />
                  <label htmlFor="ret-sellable">
                    Confirmed physically received &amp; sellable (damaged/expired items cannot be restocked)
                  </label>
                </div>
                <div className="form-actions form-span-2">
                  <button type="submit" className="btn btn-primary">
                    Review Return
                  </button>
                </div>
              </form>

              {confirmReturn && selectedReturnVar && (
                <div className="confirm-box" role="alertdialog" aria-label="Confirm sellable return">
                  <p>
                    Restock <strong>{returnQty}</strong> sellable units of{" "}
                    <strong>{selectedReturnProd?.name} ({selectedReturnVar.variant_name})</strong>{" "}
                    from <strong>{returnSourceRef}</strong>?
                  </p>
                  <div className="form-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={submittingReturn}
                      onClick={handleReturnConfirm}
                    >
                      {submittingReturn ? "Processing..." : "Confirm Return"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setConfirmReturn(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}

          {activeTab === "low_stock" && (
            <div className="overview-stack">
              <section className="panel">
                <div className="panel-header">
                  <h2>Out of Stock Variants</h2>
                  <span className="badge badge-err">{lowStockData.out_of_stock.length}</span>
                </div>
                {lowStockData.out_of_stock.length === 0 ? (
                  <div className="empty-inline">No out-of-stock active variants.</div>
                ) : (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Product</th>
                          <th>Variant</th>
                          <th>SKU</th>
                          <th>Available Stock</th>
                          <th>Threshold</th>
                          <th>Status</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {lowStockData.out_of_stock.map((item) => (
                          <tr key={item.variant_id}>
                            <td><strong>{item.product_name}</strong></td>
                            <td>{item.variant_name}</td>
                            <td>{item.sku || "—"}</td>
                            <td>{item.stock}</td>
                            <td>{item.low_stock_threshold}</td>
                            <td><span className="badge badge-err">Out of Stock</span></td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                onClick={() => openQuickRestock(item.product_id, item.variant_id)}
                              >
                                Restock
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="panel">
                <div className="panel-header">
                  <h2>Approaching Low Stock</h2>
                  <span className="badge badge-warn">{lowStockData.approaching_low_stock.length}</span>
                </div>
                {lowStockData.approaching_low_stock.length === 0 ? (
                  <div className="empty-inline">No variants approaching low stock.</div>
                ) : (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Product</th>
                          <th>Variant</th>
                          <th>SKU</th>
                          <th>Available Stock</th>
                          <th>Threshold</th>
                          <th>Status</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {lowStockData.approaching_low_stock.map((item) => (
                          <tr key={item.variant_id}>
                            <td><strong>{item.product_name}</strong></td>
                            <td>{item.variant_name}</td>
                            <td>{item.sku || "—"}</td>
                            <td>{item.stock}</td>
                            <td>{item.low_stock_threshold}</td>
                            <td><span className="badge badge-warn">Low Stock</span></td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => openQuickRestock(item.product_id, item.variant_id)}
                              >
                                Restock
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          )}

          {activeTab === "history" && (
            <section className="panel" aria-label="Stock movement history">
              <div className="panel-header">
                <h2>Immutable Stock Movement History</h2>
                <span className="badge badge-muted">{movementsTotal} matching</span>
              </div>

              <div className="form-grid" style={{ marginBottom: "1rem" }}>
                <div>
                  <label className="field-label" htmlFor="mv-prod">Product</label>
                  <select
                    id="mv-prod"
                    className="text-input"
                    value={mvProductId}
                    onChange={(e) => {
                      setMvProductId(e.target.value);
                      setMvVariantId("");
                      setMvOffset(0);
                    }}
                  >
                    <option value="">All Products</option>
                    {products.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="mv-var">Variant</label>
                  <select
                    id="mv-var"
                    className="text-input"
                    value={mvVariantId}
                    onChange={(e) => {
                      setMvVariantId(e.target.value);
                      setMvOffset(0);
                    }}
                  >
                    <option value="">All Variants</option>
                    {(mvFilterProd ? mvFilterProd.variants || [] : allVariantRows.map((r) => r.variant)).map((v) => (
                      <option key={v.id} value={String(v.id)}>
                        {v.variant_name} {v.sku ? `(${v.sku})` : ""}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="mv-type">Movement Type</label>
                  <select
                    id="mv-type"
                    className="text-input"
                    value={mvType}
                    onChange={(e) => {
                      setMvType(e.target.value);
                      setMvOffset(0);
                    }}
                  >
                    <option value="">All Types</option>
                    {MOVEMENT_TYPES.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <div className="form-grid">
                  <div>
                    <label className="field-label" htmlFor="mv-from">Date From</label>
                    <input
                      id="mv-from"
                      type="date"
                      className="text-input"
                      value={mvDateFrom}
                      onChange={(e) => {
                        setMvDateFrom(e.target.value);
                        setMvOffset(0);
                      }}
                    />
                  </div>
                  <div>
                    <label className="field-label" htmlFor="mv-to">Date To</label>
                    <input
                      id="mv-to"
                      type="date"
                      className="text-input"
                      value={mvDateTo}
                      onChange={(e) => {
                        setMvDateTo(e.target.value);
                        setMvOffset(0);
                      }}
                    />
                  </div>
                </div>
              </div>

              {loadingMovements ? (
                <div className="state-box">Loading stock movements...</div>
              ) : movements.length === 0 ? (
                <div className="state-box">No stock movements match the selected filters.</div>
              ) : (
                <>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Date &amp; Time</th>
                          <th>Product</th>
                          <th>Variant</th>
                          <th>Type</th>
                          <th>Change</th>
                          <th>Before</th>
                          <th>After</th>
                          <th>Reason</th>
                          <th>Reference</th>
                          <th>User ID</th>
                        </tr>
                      </thead>
                      <tbody>
                        {movements.map((m) => (
                          <tr key={m.id}>
                            <td>{m.created_at}</td>
                            <td>{m.product_name}</td>
                            <td>{m.variant_label}</td>
                            <td><span className="badge badge-muted">{m.movement_type}</span></td>
                            <td>
                              <span className={m.quantity_change > 0 ? "badge badge-ok" : "badge badge-err"}>
                                {m.quantity_change > 0 ? `+${m.quantity_change}` : m.quantity_change}
                              </span>
                            </td>
                            <td>{m.stock_before}</td>
                            <td>{m.stock_after}</td>
                            <td>{m.reason}</td>
                            <td>
                              {m.reference_id || "—"}
                              {m.source_reference && (
                                <div className="muted-text">Src: {m.source_reference}</div>
                              )}
                            </td>
                            <td>{m.created_by ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="pagination-bar">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={mvOffset === 0}
                      onClick={() => setMvOffset((o) => Math.max(0, o - MOVEMENT_PAGE_SIZE))}
                    >
                      Previous
                    </button>
                    <span className="muted-text">
                      Showing {mvOffset + 1}–{Math.min(mvOffset + MOVEMENT_PAGE_SIZE, movementsTotal)} of {movementsTotal}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={mvOffset + MOVEMENT_PAGE_SIZE >= movementsTotal}
                      onClick={() => setMvOffset((o) => o + MOVEMENT_PAGE_SIZE)}
                    >
                      Next
                    </button>
                  </div>
                </>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
