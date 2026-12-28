import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

const UNITS = ["piece", "packet", "kg", "g", "litre", "ml", "box", "dozen"];

const EMPTY_VARIANT_FORM = {
  variant_name: "",
  sku: "",
  unit: "kg",
  mrp: "",
  price: "",
  initial_stock: "0",
  low_stock_threshold: "5",
  is_default: false,
  is_active: true,
};

export default function AdminVariantsPage({ initialProductId = null }) {
  const { t } = useLanguage();
  const [products, setProducts] = useState([]);
  const [selectedProductId, setSelectedProductId] = useState(
    initialProductId ? String(initialProductId) : ""
  );
  const [variants, setVariants] = useState([]);
  const [loadingProducts, setLoadingProducts] = useState(true);
  const [loadingVariants, setLoadingVariants] = useState(false);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const [showAdd, setShowAdd] = useState(false);
  const [addForm, setAddForm] = useState(EMPTY_VARIANT_FORM);
  const [savingAdd, setSavingAdd] = useState(false);

  const [editingVariant, setEditingVariant] = useState(null);
  const [editForm, setEditForm] = useState(null);
  const [savingEdit, setSavingEdit] = useState(false);

  useEffect(() => {
    if (initialProductId) {
      setSelectedProductId(String(initialProductId));
    }
  }, [initialProductId]);

  useEffect(() => {
    let active = true;
    async function loadProducts() {
      setLoadingProducts(true);
      setError("");
      try {
        const res = await apiRequest("/api/admin/products");
        if (!active) return;
        const list = res.products || [];
        setProducts(list);
        if (!selectedProductId && list.length > 0) {
          setSelectedProductId(String(list[0].id));
        }
      } catch (err) {
        if (active) setError(err.message || "Failed to load products.");
      } finally {
        if (active) setLoadingProducts(false);
      }
    }
    loadProducts();
    return () => {
      active = false;
    };
  }, [selectedProductId]);

  const loadVariants = useCallback(async (pid) => {
    if (!pid) {
      setVariants([]);
      return;
    }
    setLoadingVariants(true);
    setError("");
    try {
      const res = await apiRequest(`/api/admin/products/${pid}/variants`);
      setVariants(res.variants || []);
    } catch (err) {
      setError(err.message || "Failed to load variants.");
    } finally {
      setLoadingVariants(false);
    }
  }, []);

  useEffect(() => {
    loadVariants(selectedProductId);
  }, [selectedProductId, loadVariants]);

  const selectedProduct = products.find((p) => String(p.id) === String(selectedProductId));

  async function handleAddSubmit(event) {
    event.preventDefault();
    if (!selectedProductId) return;
    setActionError("");
    setSuccessMsg("");

    const priceNum = Number(addForm.price);
    const mrpNum = addForm.mrp.trim() === "" ? null : Number(addForm.mrp);
    const stockNum = Number(addForm.initial_stock);
    const threshNum = Number(addForm.low_stock_threshold);

    if (!addForm.variant_name.trim()) {
      setActionError("Variant name / package size is required.");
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

    setSavingAdd(true);
    try {
      const created = await apiRequest(`/api/admin/products/${selectedProductId}/variants`, {
        method: "POST",
        body: {
          variant_name: addForm.variant_name.trim(),
          sku: addForm.sku.trim() || null,
          unit: addForm.unit.trim() || "piece",
          mrp: mrpNum,
          price: priceNum,
          low_stock_threshold: threshNum,
          is_default: addForm.is_default,
          is_active: addForm.is_active,
        },
      });

      if (stockNum > 0 && created.variant?.id) {
        await apiRequest("/api/admin/inventory/restock", {
          method: "POST",
          body: {
            variant_id: created.variant.id,
            quantity: stockNum,
            reason: "Initial variant stock",
          },
        });
      }

      setAddForm(EMPTY_VARIANT_FORM);
      setShowAdd(false);
      setSuccessMsg(`Variant "${created.variant.variant_name}" created.`);
      await loadVariants(selectedProductId);
    } catch (err) {
      setActionError(err.message || "Could not create variant.");
    } finally {
      setSavingAdd(false);
    }
  }

  function startEditVariant(v) {
    setActionError("");
    setSuccessMsg("");
    setEditingVariant(v);
    setEditForm({
      variant_name: v.variant_name || "",
      sku: v.sku || "",
      unit: v.unit || "piece",
      mrp: v.mrp != null ? String(v.mrp) : "",
      price: String(v.price ?? 0),
      low_stock_threshold: String(v.low_stock_threshold ?? 5),
      is_default: Boolean(v.is_default),
      is_active: Boolean(v.is_active),
    });
  }

  async function handleEditSubmit(event) {
    event.preventDefault();
    if (!editingVariant || !selectedProductId) return;
    setActionError("");
    setSuccessMsg("");

    const priceNum = Number(editForm.price);
    const mrpNum = editForm.mrp.trim() === "" ? null : Number(editForm.mrp);
    const threshNum = Number(editForm.low_stock_threshold);

    if (!editForm.variant_name.trim()) {
      setActionError("Variant name is required.");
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
    if (!Number.isInteger(threshNum) || threshNum < 0) {
      setActionError("Low-stock threshold must be a whole number (0 or greater).");
      return;
    }

    setSavingEdit(true);
    try {
      await apiRequest(`/api/admin/products/${selectedProductId}/variants/${editingVariant.id}`, {
        method: "PUT",
        body: {
          variant_name: editForm.variant_name.trim(),
          sku: editForm.sku.trim() || null,
          unit: editForm.unit.trim() || "piece",
          mrp: mrpNum,
          price: priceNum,
          low_stock_threshold: threshNum,
          is_default: editForm.is_default,
          is_active: editForm.is_active,
        },
      });
      setSuccessMsg(`Variant "${editForm.variant_name.trim()}" updated (stock preserved).`);
      setEditingVariant(null);
      setEditForm(null);
      await loadVariants(selectedProductId);
    } catch (err) {
      setActionError(err.message || "Could not update variant.");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleToggleVariantStatus(v) {
    setActionError("");
    setSuccessMsg("");
    try {
      const nextActive = !v.is_active;
      await apiRequest(`/api/admin/products/${selectedProductId}/variants/${v.id}/status`, {
        method: "PATCH",
        body: { is_active: nextActive },
      });
      setSuccessMsg(`Variant "${v.variant_name}" ${nextActive ? "activated" : "deactivated"}.`);
      await loadVariants(selectedProductId);
    } catch (err) {
      setActionError(err.message || "Could not change variant status.");
    }
  }

  return (
    <div className="overview-stack">
      <div className="page-toolbar">
        <div>
          <h2 className="section-title">{t("admin:variantsTitle")}</h2>
          <p className="muted-text">
            Manage pack sizes (e.g. 500 g, 1 kg, 5 kg), SKUs, MRP, selling price, and low-stock thresholds.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={!selectedProductId}
          onClick={() => {
            setActionError("");
            setSuccessMsg("");
            setShowAdd((prev) => !prev);
          }}
        >
          {showAdd ? "Close Add Form" : "+ Add Variant"}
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

      <section className="panel">
        <label className="field-label" htmlFor="variant-product-select">
          Select Product
        </label>
        <select
          id="variant-product-select"
          className="text-input"
          disabled={loadingProducts}
          value={selectedProductId}
          onChange={(e) => {
            setSelectedProductId(e.target.value);
            setEditingVariant(null);
            setEditForm(null);
          }}
        >
          {products.length === 0 && <option value="">No products available</option>}
          {products.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name} ({p.category || "General"}) {p.is_active ? "" : "[Inactive]"}
            </option>
          ))}
        </select>
        {selectedProduct && !selectedProduct.is_active && (
          <p className="muted-text">
            Note: This product is currently inactive. Active variants cannot be added until it is activated.
          </p>
        )}
      </section>

      {showAdd && selectedProductId && (
        <section className="panel" aria-label="Add product variant">
          <div className="panel-header">
            <h2>Add Variant for {selectedProduct?.name}</h2>
          </div>
          <form onSubmit={handleAddSubmit} className="form-grid">
            <div>
              <label className="field-label" htmlFor="add-var-name">Variant / Pack Size *</label>
              <input
                id="add-var-name"
                className="text-input"
                required
                value={addForm.variant_name}
                onChange={(e) => setAddForm({ ...addForm, variant_name: e.target.value })}
                placeholder="e.g. 5 kg Bag"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-sku">SKU</label>
              <input
                id="add-var-sku"
                className="text-input"
                value={addForm.sku}
                onChange={(e) => setAddForm({ ...addForm, sku: e.target.value })}
                placeholder="e.g. RICE-5KG"
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-unit">Unit *</label>
              <select
                id="add-var-unit"
                className="text-input"
                value={addForm.unit}
                onChange={(e) => setAddForm({ ...addForm, unit: e.target.value })}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-mrp">MRP (Rs.)</label>
              <input
                id="add-var-mrp"
                type="number"
                step="0.01"
                min="0"
                className="text-input"
                value={addForm.mrp}
                onChange={(e) => setAddForm({ ...addForm, mrp: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-price">Selling Price (Rs.) *</label>
              <input
                id="add-var-price"
                type="number"
                step="0.01"
                min="0"
                required
                className="text-input"
                value={addForm.price}
                onChange={(e) => setAddForm({ ...addForm, price: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-stock">Initial Stock</label>
              <input
                id="add-var-stock"
                type="number"
                step="1"
                min="0"
                className="text-input"
                value={addForm.initial_stock}
                onChange={(e) => setAddForm({ ...addForm, initial_stock: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="add-var-thresh">Low-Stock Threshold</label>
              <input
                id="add-var-thresh"
                type="number"
                step="1"
                min="0"
                className="text-input"
                value={addForm.low_stock_threshold}
                onChange={(e) => setAddForm({ ...addForm, low_stock_threshold: e.target.value })}
              />
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="add-var-default"
                type="checkbox"
                checked={addForm.is_default}
                onChange={(e) => setAddForm({ ...addForm, is_default: e.target.checked })}
              />
              <label htmlFor="add-var-default">Set as default variant</label>
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="add-var-active"
                type="checkbox"
                checked={addForm.is_active}
                onChange={(e) => setAddForm({ ...addForm, is_active: e.target.checked })}
              />
              <label htmlFor="add-var-active">Variant is active</label>
            </div>
            <div className="form-actions form-span-2">
              <button type="submit" className="btn btn-primary" disabled={savingAdd}>
                {savingAdd ? "Saving..." : "Create Variant"}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setShowAdd(false)}>
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      {editingVariant && editForm && (
        <section className="panel" aria-label="Edit variant">
          <div className="panel-header">
            <h2>Edit Variant: {editingVariant.variant_name}</h2>
          </div>
          <form onSubmit={handleEditSubmit} className="form-grid">
            <div>
              <label className="field-label" htmlFor="edit-var-name">Variant / Pack Size *</label>
              <input
                id="edit-var-name"
                className="text-input"
                required
                value={editForm.variant_name}
                onChange={(e) => setEditForm({ ...editForm, variant_name: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-var-sku">SKU</label>
              <input
                id="edit-var-sku"
                className="text-input"
                value={editForm.sku}
                onChange={(e) => setEditForm({ ...editForm, sku: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-var-unit">Unit *</label>
              <select
                id="edit-var-unit"
                className="text-input"
                value={editForm.unit}
                onChange={(e) => setEditForm({ ...editForm, unit: e.target.value })}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label" htmlFor="edit-var-mrp">MRP (Rs.)</label>
              <input
                id="edit-var-mrp"
                type="number"
                step="0.01"
                min="0"
                className="text-input"
                value={editForm.mrp}
                onChange={(e) => setEditForm({ ...editForm, mrp: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-var-price">Selling Price (Rs.) *</label>
              <input
                id="edit-var-price"
                type="number"
                step="0.01"
                min="0"
                required
                className="text-input"
                value={editForm.price}
                onChange={(e) => setEditForm({ ...editForm, price: e.target.value })}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-var-thresh">Low-Stock Threshold *</label>
              <input
                id="edit-var-thresh"
                type="number"
                step="1"
                min="0"
                required
                className="text-input"
                value={editForm.low_stock_threshold}
                onChange={(e) => setEditForm({ ...editForm, low_stock_threshold: e.target.value })}
              />
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="edit-var-default"
                type="checkbox"
                checked={editForm.is_default}
                onChange={(e) => setEditForm({ ...editForm, is_default: e.target.checked })}
              />
              <label htmlFor="edit-var-default">Default variant</label>
            </div>
            <div className="checkbox-row form-span-2">
              <input
                id="edit-var-active"
                type="checkbox"
                checked={editForm.is_active}
                onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })}
              />
              <label htmlFor="edit-var-active">Variant is active</label>
            </div>
            <div className="form-actions form-span-2">
              <button type="submit" className="btn btn-primary" disabled={savingEdit}>
                {savingEdit ? "Updating..." : "Save Variant"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setEditingVariant(null);
                  setEditForm(null);
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="panel-header">
          <h2>Variants {selectedProduct ? `— ${selectedProduct.name}` : ""}</h2>
          <span className="badge badge-muted">{variants.length} total</span>
        </div>

        {loadingVariants ? (
          <div className="state-box">Loading variants...</div>
        ) : variants.length === 0 ? (
          <div className="state-box">No variants found for this product.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Pack Size</th>
                  <th>SKU</th>
                  <th>Unit</th>
                  <th>MRP</th>
                  <th>Selling Price</th>
                  <th>Stock</th>
                  <th>Threshold</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {variants.map((v) => (
                  <tr key={v.id}>
                    <td>
                      <strong>{v.variant_name}</strong>
                      {Boolean(v.is_default) && (
                        <span className="badge badge-ok" style={{ marginLeft: "0.4rem" }}>Default</span>
                      )}
                    </td>
                    <td>{v.sku || "—"}</td>
                    <td>{v.unit}</td>
                    <td>{v.mrp != null ? `Rs. ${Number(v.mrp).toFixed(2)}` : "—"}</td>
                    <td>Rs. {Number(v.price).toFixed(2)}</td>
                    <td>{v.stock}</td>
                    <td>{v.low_stock_threshold}</td>
                    <td>
                      <span className={v.is_active ? "badge badge-ok" : "badge badge-muted"}>
                        {v.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => startEditVariant(v)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleToggleVariantStatus(v)}
                        >
                          {v.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
