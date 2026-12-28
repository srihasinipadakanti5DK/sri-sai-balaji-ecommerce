import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const UNITS = ["piece", "packet", "kg", "g", "litre", "ml", "box", "dozen"];
const PAGE_SIZE = 10;

const EMPTY_CREATE_FORM = {
  name: "",
  name_te: "",
  description: "",
  description_te: "",
  brand: "",
  category: "",
  image_url: "",
  unit: "piece",
  sku: "",
  mrp: "",
  price: "",
  initial_stock: "0",
  low_stock_threshold: "5",
  is_active: true,
};

export default function AdminProductsPage({ onManageVariants }) {
  const { t, lv } = useLanguage();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState(EMPTY_CREATE_FORM);
  const [savingCreate, setSavingCreate] = useState(false);

  const [editingProduct, setEditingProduct] = useState(null);
  const [editForm, setEditForm] = useState(null);
  const [savingEdit, setSavingEdit] = useState(false);

  const [confirmToggle, setConfirmToggle] = useState(null);
  const [togglingStatus, setTogglingStatus] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [prodRes, catRes] = await Promise.all([
        apiRequest("/api/admin/products"),
        apiRequest("/api/admin/categories"),
      ]);
      setProducts(prodRes.products || []);
      setCategories(catRes.categories || []);
    } catch (err) {
      setError(err.message || "Failed to load products.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredProducts = useMemo(() => {
    const term = search.trim().toLowerCase();
    return products.filter((p) => {
      if (categoryFilter && (p.category || "").toLowerCase() !== categoryFilter.toLowerCase()) {
        return false;
      }
      if (statusFilter === "active" && !p.is_active) return false;
      if (statusFilter === "inactive" && p.is_active) return false;
      if (!term) return true;
      const inName = (p.name || "").toLowerCase().includes(term);
      const inBrand = (p.brand || "").toLowerCase().includes(term);
      const inProductSku = (p.sku || "").toLowerCase().includes(term);
      const inVariantSku = (p.variants || []).some((v) =>
        (v.sku || "").toLowerCase().includes(term)
      );
      return inName || inBrand || inProductSku || inVariantSku;
    });
  }, [products, search, categoryFilter, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filteredProducts.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedProducts = filteredProducts.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  async function handleCreateSubmit(event) {
    event.preventDefault();
    setActionError("");
    setSuccessMsg("");

    const priceNum = Number(createForm.price);
    const mrpNum = createForm.mrp.trim() === "" ? null : Number(createForm.mrp);
    const stockNum = Number(createForm.initial_stock);
    const threshNum = Number(createForm.low_stock_threshold);

    if (!createForm.name.trim() || !createForm.category.trim()) {
      setActionError("Product name and category are required.");
      return;
    }
    if (!Number.isFinite(priceNum) || priceNum < 0) {
      setActionError("Selling price must be 0 or greater.");
      return;
    }
    if (mrpNum !== null && (!Number.isFinite(mrpNum) || mrpNum < priceNum)) {
      setActionError("MRP must be greater than or equal to selling price.");
      return;
    }
    if (!Number.isInteger(stockNum) || stockNum < 0) {
      setActionError("Initial stock must be a whole number (0 or greater).");
      return;
    }
    if (!Number.isInteger(threshNum) || threshNum < 0) {
      setActionError("Low-stock threshold must be a whole number (0 or greater).");
      return;
    }

    setSavingCreate(true);
    try {
      const created = await apiRequest("/api/admin/products", {
        method: "POST",
        body: {
          name: createForm.name.trim(),
          name_te: createForm.name_te.trim() || null,
          description: createForm.description.trim(),
          description_te: createForm.description_te.trim() || null,
          brand: createForm.brand.trim() || null,
          category: createForm.category.trim(),
          image_url: createForm.image_url.trim() || null,
          unit: createForm.unit.trim() || "piece",
          sku: createForm.sku.trim() || null,
          mrp: mrpNum,
          price: priceNum,
          low_stock_threshold: threshNum,
          is_active: createForm.is_active,
        },
      });

      const defaultVariant = created.product?.variants?.[0];
      if (stockNum > 0 && defaultVariant) {
        await apiRequest("/api/admin/inventory/restock", {
          method: "POST",
          body: {
            variant_id: defaultVariant.id,
            quantity: stockNum,
            reason: "Initial product stock",
          },
        });
      }

      setCreateForm(EMPTY_CREATE_FORM);
      setShowCreate(false);
      setSuccessMsg(`Product "${created.product.name}" created.`);
      await loadData();
    } catch (err) {
      setActionError(err.message || "Could not create product.");
    } finally {
      setSavingCreate(false);
    }
  }

  function startEdit(product) {
    setActionError("");
    setSuccessMsg("");
    setEditingProduct(product);
    setEditForm({
      name: product.name || "",
      name_te: product.name_te || "",
      description: product.description || "",
      description_te: product.description_te || "",
      brand: product.brand || "",
      category: product.category || "",
      image_url: product.image_url || "",
      unit: product.unit || "piece",
      is_active: Boolean(product.is_active),
    });
  }

  async function handleEditSubmit(event) {
    event.preventDefault();
    if (!editingProduct) return;
    setActionError("");
    setSuccessMsg("");

    if (!editForm.name.trim() || !editForm.category.trim()) {
      setActionError("Product name and category are required.");
      return;
    }

    setSavingEdit(true);
    try {
      await apiRequest(`/api/admin/products/${editingProduct.id}`, {
        method: "PUT",
        body: {
          name: editForm.name.trim(),
          name_te: editForm.name_te.trim() || null,
          description: editForm.description.trim(),
          description_te: editForm.description_te.trim() || null,
          brand: editForm.brand.trim() || null,
          category: editForm.category.trim(),
          image_url: editForm.image_url.trim() || null,
          unit: editForm.unit.trim() || "piece",
          is_active: editForm.is_active,
        },
      });
      setSuccessMsg(`Updated metadata for "${editForm.name.trim()}" (variant stock preserved).`);
      setEditingProduct(null);
      setEditForm(null);
      await loadData();
    } catch (err) {
      setActionError(err.message || "Could not update product.");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleConfirmStatusToggle() {
    if (!confirmToggle) return;
    setActionError("");
    setSuccessMsg("");
    setTogglingStatus(true);
    try {
      const nextActive = !confirmToggle.is_active;
      await apiRequest(`/api/admin/products/${confirmToggle.id}/status`, {
        method: "PATCH",
        body: { is_active: nextActive },
      });
      setSuccessMsg(
        `Product "${confirmToggle.name}" ${nextActive ? "activated" : "deactivated"}.`
      );
      setConfirmToggle(null);
      await loadData();
    } catch (err) {
      setActionError(err.message || "Could not update product status.");
    } finally {
      setTogglingStatus(false);
    }
  }

  return (
    <div className="overview-stack">
      <div className="page-toolbar">
        <div>
          <h2 className="section-title">Grocery &amp; General Store Products</h2>
          <p className="muted-text">
            Manage catalog details. Variant stock is protected and updated only via Shared Inventory.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            setActionError("");
            setSuccessMsg("");
            setShowCreate((prev) => !prev);
          }}
        >
          {showCreate ? "Close Add Form" : "+ Add Product"}
        </button>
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

      {showCreate && (
        <section className="panel" aria-label={t("admin:addProduct")}>
          <div className="panel-header">
            <h2>{t("admin:addProduct")}</h2>
          </div>
          <form onSubmit={handleCreateSubmit} className="form-grid">
            <div>
              <label className="field-label" htmlFor="add-prod-name">Product Name *</label>
              <input
                id="add-prod-name"
                className="text-input"
                required
                value={createForm.name}
                onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                placeholder="e.g. Sona Masoori Rice"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-name-te">{t("admin:teluguNameLabel")}</label>
              <input
                id="add-prod-name-te"
                className="text-input"
                value={createForm.name_te}
                onChange={(e) => setCreateForm({ ...createForm, name_te: e.target.value })}
                placeholder="ఉదా. సోనా మసూరి బియ్యం"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-brand">Brand</label>
              <input
                id="add-prod-brand"
                className="text-input"
                value={createForm.brand}
                onChange={(e) => setCreateForm({ ...createForm, brand: e.target.value })}
                placeholder="e.g. Sri Sai Balaji"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-cat">Category *</label>
              <input
                id="add-prod-cat"
                list="admin-category-options"
                className="text-input"
                required
                value={createForm.category}
                onChange={(e) => setCreateForm({ ...createForm, category: e.target.value })}
                placeholder="Select or type category"
              />
              <datalist id="admin-category-options">
                {categories.map((c) => (
                  <option key={c.id} value={c.name} />
                ))}
              </datalist>
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-unit">Unit *</label>
              <select
                id="add-prod-unit"
                className="text-input"
                value={createForm.unit}
                onChange={(e) => setCreateForm({ ...createForm, unit: e.target.value })}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-sku">Default Variant SKU</label>
              <input
                id="add-prod-sku"
                className="text-input"
                value={createForm.sku}
                onChange={(e) => setCreateForm({ ...createForm, sku: e.target.value })}
                placeholder="e.g. RICE-1KG"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-mrp">MRP (Rs.)</label>
              <input
                id="add-prod-mrp"
                type="number"
                step="0.01"
                min="0"
                className="text-input"
                value={createForm.mrp}
                onChange={(e) => setCreateForm({ ...createForm, mrp: e.target.value })}
                placeholder="Optional"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-price">Selling Price (Rs.) *</label>
              <input
                id="add-prod-price"
                type="number"
                step="0.01"
                min="0"
                required
                className="text-input"
                value={createForm.price}
                onChange={(e) => setCreateForm({ ...createForm, price: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-stock">Initial Stock</label>
              <input
                id="add-prod-stock"
                type="number"
                min="0"
                step="1"
                className="text-input"
                value={createForm.initial_stock}
                onChange={(e) => setCreateForm({ ...createForm, initial_stock: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-thresh">Low-Stock Threshold</label>
              <input
                id="add-prod-thresh"
                type="number"
                min="0"
                step="1"
                className="text-input"
                value={createForm.low_stock_threshold}
                onChange={(e) => setCreateForm({ ...createForm, low_stock_threshold: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-prod-img">Image URL</label>
              <input
                id="add-prod-img"
                className="text-input"
                value={createForm.image_url}
                onChange={(e) => setCreateForm({ ...createForm, image_url: e.target.value })}
                placeholder="https://... or /images/..."
              />
            </div>
            <div className="form-span-2">
              <label className="field-label" htmlFor="add-prod-desc">Description</label>
              <textarea
                id="add-prod-desc"
                rows={2}
                className="text-input"
                value={createForm.description}
                onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
              />
            </div>
            <div className="form-span-2">
              <label className="field-label" htmlFor="add-prod-desc-te">{t("admin:teluguDescLabel")}</label>
              <textarea
                id="add-prod-desc-te"
                rows={2}
                className="text-input"
                value={createForm.description_te}
                onChange={(e) => setCreateForm({ ...createForm, description_te: e.target.value })}
              />
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="add-prod-active"
                type="checkbox"
                checked={createForm.is_active}
                onChange={(e) => setCreateForm({ ...createForm, is_active: e.target.checked })}
              />
              <label htmlFor="add-prod-active">Product is active (visible in storefront)</label>
            </div>
            <div className="form-actions form-span-2">
              <button type="submit" className="btn btn-primary" disabled={savingCreate}>
                {savingCreate ? "Saving..." : "Create Product"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowCreate(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      {editingProduct && editForm && (
        <section className="panel" aria-label={t("admin:editProduct")}>
          <div className="panel-header">
            <h2>{t("admin:editProduct")}: {lv(editingProduct, "name")}</h2>
          </div>
          <form onSubmit={handleEditSubmit} className="form-grid">
            <div>
              <label className="field-label" htmlFor="edit-prod-name">Product Name *</label>
              <input
                id="edit-prod-name"
                className="text-input"
                required
                value={editForm.name}
                onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-prod-name-te">{t("admin:teluguNameLabel")}</label>
              <input
                id="edit-prod-name-te"
                className="text-input"
                value={editForm.name_te}
                onChange={(e) => setEditForm({ ...editForm, name_te: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-prod-brand">Brand</label>
              <input
                id="edit-prod-brand"
                className="text-input"
                value={editForm.brand}
                onChange={(e) => setEditForm({ ...editForm, brand: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-prod-cat">Category *</label>
              <input
                id="edit-prod-cat"
                list="admin-category-options"
                className="text-input"
                required
                value={editForm.category}
                onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-prod-unit">Unit *</label>
              <select
                id="edit-prod-unit"
                className="text-input"
                value={editForm.unit}
                onChange={(e) => setEditForm({ ...editForm, unit: e.target.value })}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </select>
            </div>
            <div className="form-span-2">
              <label className="field-label" htmlFor="edit-prod-img">Image URL</label>
              <input
                id="edit-prod-img"
                className="text-input"
                value={editForm.image_url}
                onChange={(e) => setEditForm({ ...editForm, image_url: e.target.value })}
              />
            </div>
            <div className="form-span-2">
              <label className="field-label" htmlFor="edit-prod-desc">Description</label>
              <textarea
                id="edit-prod-desc"
                rows={2}
                className="text-input"
                value={editForm.description}
                onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
              />
            </div>
            <div className="form-span-2">
              <label className="field-label" htmlFor="edit-prod-desc-te">{t("admin:teluguDescLabel")}</label>
              <textarea
                id="edit-prod-desc-te"
                rows={2}
                className="text-input"
                value={editForm.description_te}
                onChange={(e) => setEditForm({ ...editForm, description_te: e.target.value })}
              />
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="edit-prod-active"
                type="checkbox"
                checked={editForm.is_active}
                onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })}
              />
              <label htmlFor="edit-prod-active">Active in storefront</label>
            </div>
            <div className="form-actions form-span-2">
              <button type="submit" className="btn btn-primary" disabled={savingEdit}>
                {savingEdit ? "Updating..." : "Save Metadata"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setEditingProduct(null);
                  setEditForm(null);
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      {confirmToggle && (
        <section className="panel confirm-panel" role="alertdialog" aria-label="Confirm status change">
          <h3>
            {confirmToggle.is_active ? "Deactivate Product?" : "Activate Product?"}
          </h3>
          <p className="muted-text">
            {confirmToggle.is_active
              ? `Deactivating "${confirmToggle.name}" hides it from customers while preserving all historical orders and inventory movements.`
              : `Activating "${confirmToggle.name}" makes it visible in the storefront again.`}
          </p>
          <div className="form-actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={togglingStatus}
              onClick={handleConfirmStatusToggle}
            >
              {togglingStatus ? "Updating..." : confirmToggle.is_active ? "Confirm Deactivate" : "Confirm Activate"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setConfirmToggle(null)}
            >
              Cancel
            </button>
          </div>
        </section>
      )}

      <section className="panel">
        <div className="filter-bar">
          <input
            type="search"
            className="text-input"
            placeholder="Search by product name, brand, or SKU..."
            aria-label="Search products by name, brand, or SKU"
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
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All Statuses</option>
            <option value="active">Active Only</option>
            <option value="inactive">Inactive Only</option>
          </select>
        </div>

        {loading ? (
          <div className="state-box">Loading products...</div>
        ) : pagedProducts.length === 0 ? (
          <div className="state-box">No products match the current filters.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Image</th>
                    <th>Product &amp; Brand</th>
                    <th>Category</th>
                    <th>SKU</th>
                    <th>Price / MRP</th>
                    <th>Variants</th>
                    <th>Stock</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {pagedProducts.map((p) => {
                    const skus = (p.variants || []).map((v) => v.sku).filter(Boolean);
                    const skuText = skus.length > 0 ? skus.join(", ") : p.sku || "—";
                    const priceText =
                      p.has_multiple_variants && p.price_range
                        ? `Rs. ${p.price_range.min.toFixed(2)} - ${p.price_range.max.toFixed(2)}`
                        : `Rs. ${Number(p.price).toFixed(2)}`;
                    return (
                      <tr key={p.id}>
                        <td>
                          {p.image_url ? (
                            <img
                              src={p.image_url}
                              alt={p.name}
                              className="thumb-img"
                            />
                          ) : (
                            <div className="thumb-placeholder" aria-hidden="true">
                              {p.name.slice(0, 2).toUpperCase()}
                            </div>
                          )}
                        </td>
                        <td>
                          <strong>{lv(p, "name")}</strong>
                          {p.name_te && p.name_te !== lv(p, "name") ? <div className="muted-text">{p.name_te}</div> : null}
                          {p.brand && <div className="muted-text">{p.brand}</div>}
                        </td>
                        <td>{p.category || "—"}</td>
                        <td>{skuText}</td>
                        <td>
                          <div>{priceText}</div>
                          {p.mrp != null && (
                            <div className="muted-text">MRP: Rs. {Number(p.mrp).toFixed(2)}</div>
                          )}
                        </td>
                        <td>{p.variant_count ?? (p.variants || []).length}</td>
                        <td>{p.stock}</td>
                        <td>
                          <span className={p.is_active ? "badge badge-ok" : "badge badge-muted"}>
                            {p.is_active ? "Active" : "Inactive"}
                          </span>
                        </td>
                        <td>
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => startEdit(p)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => onManageVariants(p.id)}
                            >
                              Variants
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setConfirmToggle(p)}
                            >
                              {p.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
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
                  Page {safePage} of {totalPages} ({filteredProducts.length} products)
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
    </div>
  );
}
