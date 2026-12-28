import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminCategoriesPage() {
  const { t, lv } = useLanguage();
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const [newName, setNewName] = useState("");
  const [newNameTe, setNewNameTe] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newDescTe, setNewDescTe] = useState("");
  const [creating, setCreating] = useState(false);

  const [editingCat, setEditingCat] = useState(null);
  const [editName, setEditName] = useState("");
  const [editNameTe, setEditNameTe] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editDescTe, setEditDescTe] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const loadCategories = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest("/api/admin/categories");
      setCategories(res.categories || []);
    } catch (err) {
      setError(err.message || "Failed to load categories.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCategories();
  }, [loadCategories]);

  async function handleCreate(event) {
    event.preventDefault();
    setActionError("");
    setSuccessMsg("");
    if (!newName.trim()) {
      setActionError("Category name is required.");
      return;
    }
    setCreating(true);
    try {
      const res = await apiRequest("/api/admin/categories", {
        method: "POST",
        body: {
          name: newName.trim(),
          name_te: newNameTe.trim() || null,
          description: newDesc.trim() || null,
          description_te: newDescTe.trim() || null,
        },
      });
      setNewName("");
      setNewNameTe("");
      setNewDesc("");
      setNewDescTe("");
      setSuccessMsg(`Category "${res.category.name}" added.`);
      await loadCategories();
    } catch (err) {
      setActionError(err.message || "Could not create category.");
    } finally {
      setCreating(false);
    }
  }

  function startEdit(cat) {
    setActionError("");
    setSuccessMsg("");
    setEditingCat(cat);
    setEditName(cat.name || "");
    setEditNameTe(cat.name_te || "");
    setEditDesc(cat.description || "");
    setEditDescTe(cat.description_te || "");
  }

  async function handleUpdate(event) {
    event.preventDefault();
    if (!editingCat) return;
    setActionError("");
    setSuccessMsg("");
    if (!editName.trim()) {
      setActionError("Category name is required.");
      return;
    }
    setSavingEdit(true);
    try {
      await apiRequest(`/api/admin/categories/${editingCat.id}`, {
        method: "PUT",
        body: {
          name: editName.trim(),
          name_te: editNameTe.trim() || null,
          description: editDesc.trim() || null,
          description_te: editDescTe.trim() || null,
        },
      });
      setSuccessMsg(`Category "${editName.trim()}" updated.`);
      setEditingCat(null);
      await loadCategories();
    } catch (err) {
      setActionError(err.message || "Could not update category.");
    } finally {
      setSavingEdit(false);
    }
  }

  return (
    <div className="overview-stack">
      <div className="page-toolbar">
        <div>
          <h2 className="section-title">Product Categories</h2>
          <p className="muted-text">
            Organize grocery and general-store products for Sri Sai Balaji Kirana and General Stores.
          </p>
        </div>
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

      <section className="panel" aria-label={t("admin:addCategory")}>
        <div className="panel-header">
          <h2>{t("admin:addCategory")}</h2>
        </div>
        <form onSubmit={handleCreate} className="form-grid">
          <div>
            <label className="field-label" htmlFor="cat-name">Category Name *</label>
            <input
              id="cat-name"
              className="text-input"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Rice & Grains"
            />
          </div>
          <div>
            <label className="field-label" htmlFor="cat-name-te">{t("admin:teluguNameLabel")}</label>
            <input
              id="cat-name-te"
              className="text-input"
              value={newNameTe}
              onChange={(e) => setNewNameTe(e.target.value)}
              placeholder="ఉదా. బియ్యం & ధాన్యాలు"
            />
          </div>
          <div>
            <label className="field-label" htmlFor="cat-desc">Description</label>
            <input
              id="cat-desc"
              className="text-input"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              placeholder="Optional description"
            />
          </div>
          <div>
            <label className="field-label" htmlFor="cat-desc-te">{t("admin:teluguDescLabel")}</label>
            <input
              id="cat-desc-te"
              className="text-input"
              value={newDescTe}
              onChange={(e) => setNewDescTe(e.target.value)}
              placeholder="ఐచ్ఛిక తెలుగు వివరణ"
            />
          </div>
          <div className="form-actions form-span-2">
            <button type="submit" className="btn btn-primary" disabled={creating}>
              {creating ? "Adding..." : "+ Add Category"}
            </button>
          </div>
        </form>
      </section>

      {editingCat && (
        <section className="panel" aria-label="Edit category">
          <div className="panel-header">
            <h2>Edit Category: {editingCat.name}</h2>
          </div>
          <form onSubmit={handleUpdate} className="form-grid">
            <div>
              <label className="field-label" htmlFor="edit-cat-name">Category Name *</label>
              <input
                id="edit-cat-name"
                className="text-input"
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-cat-name-te">{t("admin:teluguNameLabel")}</label>
              <input
                id="edit-cat-name-te"
                className="text-input"
                value={editNameTe}
                onChange={(e) => setEditNameTe(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-cat-desc">Description</label>
              <input
                id="edit-cat-desc"
                className="text-input"
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="edit-cat-desc-te">{t("admin:teluguDescLabel")}</label>
              <input
                id="edit-cat-desc-te"
                className="text-input"
                value={editDescTe}
                onChange={(e) => setEditDescTe(e.target.value)}
              />
            </div>
            <div className="form-actions form-span-2">
              <button type="submit" className="btn btn-primary" disabled={savingEdit}>
                {savingEdit ? "Saving..." : "Save Category"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setEditingCat(null)}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="panel-header">
          <h2>All Categories</h2>
          <span className="badge badge-muted">{categories.length} total</span>
        </div>
        {loading ? (
          <div className="state-box">Loading categories...</div>
        ) : categories.length === 0 ? (
          <div className="state-box">No categories found.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Description</th>
                  <th>Products</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {categories.map((cat) => (
                  <tr key={cat.id}>
                    <td><strong>{lv(cat, "name")}</strong></td>
                    <td>{lv(cat, "description") || "—"}</td>
                    <td>{cat.product_count ?? 0}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => startEdit(cat)}
                      >
                        Edit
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
  );
}
