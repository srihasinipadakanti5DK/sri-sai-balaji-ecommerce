import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminDeliveryAreasPage() {
  const { t, lv, formatCurrency } = useLanguage();
  const [areas, setAreas] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  // Add / Edit form
  const [editingId, setEditingId] = useState(null);
  const [areaName, setAreaName] = useState("");
  const [areaNameTe, setAreaNameTe] = useState("");
  const [city, setCity] = useState("Medak");
  const [postalCode, setPostalCode] = useState("502110");
  const [deliveryCharge, setDeliveryCharge] = useState("49");
  const [freeAbove, setFreeAbove] = useState("999");
  const [isActive, setIsActive] = useState(true);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const loadAreas = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest("/api/admin/delivery-areas");
      setAreas(res.delivery_areas || []);
    } catch (err) {
      setError(err.message || "Failed to load delivery areas.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAreas();
  }, [loadAreas]);

  function resetForm() {
    setEditingId(null);
    setAreaName("");
    setAreaNameTe("");
    setCity("Medak");
    setPostalCode("502110");
    setDeliveryCharge("49");
    setFreeAbove("");
    setIsActive(true);
    setNotes("");
  }

  function startEdit(area) {
    setEditingId(area.id);
    setAreaName(area.area_name || "");
    setAreaNameTe(area.area_name_te || "");
    setCity(area.city || "Medak");
    setPostalCode(area.postal_code || "");
    setDeliveryCharge(String(area.delivery_charge ?? 0));
    setFreeAbove(
      area.free_delivery_above !== null && area.free_delivery_above !== undefined
        ? String(area.free_delivery_above)
        : ""
    );
    setIsActive(Boolean(area.is_active));
    setNotes(area.notes || "");
    setActionError("");
    setActionSuccess("");
  }

  async function handleSave(e) {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setActionError("");
    setActionSuccess("");

    const chargeNum = Number(deliveryCharge);
    if (Number.isNaN(chargeNum) || chargeNum < 0) {
      setActionError("Delivery charge must be 0 or greater.");
      setSaving(false);
      return;
    }
    const freeNum = freeAbove.trim() === "" ? null : Number(freeAbove);
    if (freeNum !== null && (Number.isNaN(freeNum) || freeNum < 0)) {
      setActionError("Free delivery threshold must be 0 or greater.");
      setSaving(false);
      return;
    }

    const payload = {
      area_name: areaName.trim(),
      area_name_te: areaNameTe.trim() || null,
      city: city.trim(),
      postal_code: postalCode.trim(),
      delivery_charge: chargeNum,
      free_delivery_above: freeNum,
      is_active: isActive,
      notes: notes.trim() || null,
    };

    try {
      if (editingId) {
        await apiRequest(`/api/admin/delivery-areas/${editingId}`, {
          method: "PUT",
          body: payload,
        });
        setActionSuccess(`Updated delivery area '${payload.area_name}'.`);
      } else {
        await apiRequest("/api/admin/delivery-areas", {
          method: "POST",
          body: payload,
        });
        setActionSuccess(`Added delivery area '${payload.area_name}'.`);
      }
      resetForm();
      await loadAreas();
    } catch (err) {
      setActionError(err.message || "Could not save delivery area.");
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleStatus(area) {
    setActionError("");
    setActionSuccess("");
    try {
      await apiRequest(`/api/admin/delivery-areas/${area.id}/status`, {
        method: "PUT",
        body: { is_active: !area.is_active },
      });
      setActionSuccess(
        `${area.area_name} is now ${!area.is_active ? "active (serviceable)" : "inactive"}.`
      );
      await loadAreas();
    } catch (err) {
      setActionError(err.message || "Could not update area status.");
    }
  }

  const filteredAreas = useMemo(() => {
    const q = search.trim().toLowerCase();
    return areas.filter((a) => {
      if (statusFilter === "active" && !a.is_active) return false;
      if (statusFilter === "inactive" && a.is_active) return false;
      if (!q) return true;
      return (
        (a.area_name || "").toLowerCase().includes(q) ||
        (a.city || "").toLowerCase().includes(q) ||
        (a.postal_code || "").toLowerCase().includes(q)
      );
    });
  }, [areas, search, statusFilter]);

  return (
    <section className="delivery-areas-page" aria-label="Delivery Areas and Pickup Management">
      <div className="panel" style={{ marginBottom: 16 }}>
        <div className="panel-head">
          <div>
            <h2>Store Pickup &amp; Delivery Rules</h2>
            <p className="muted-text">
              Store Pickup at <strong>Sri Sai Balaji Kirana and General Stores, Medak – 502110</strong>{" "}
              is always free and requires no delivery address. Home delivery is restricted strictly to
              the active areas configured below, and delivery timing is confirmed by the store after
              order review.
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      {actionError && (
        <div className="alert alert-error" role="alert">
          {actionError}
        </div>
      )}
      {actionSuccess && (
        <div className="alert alert-success" role="status">
          {actionSuccess}
        </div>
      )}

      <div className="order-detail-grid">
        {/* Form Panel */}
        <div className="panel">
          <div className="panel-head">
            <h3>{editingId ? t("admin:editDeliveryArea") : t("admin:addDeliveryArea")}</h3>
            {editingId && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={resetForm}>
                {t("common:cancel")}
              </button>
            )}
          </div>

          <form onSubmit={handleSave} className="auth-form">
            <label className="field-label" htmlFor="da-name">
              Area / Village / Locality Name
            </label>
            <input
              id="da-name"
              type="text"
              required
              minLength={2}
              className="form-control"
              placeholder="e.g., Medak Town or nearby village name"
              value={areaName}
              onChange={(e) => setAreaName(e.target.value)}
            />
            <label className="field-label" htmlFor="da-name-te">
              {t("admin:teluguAreaLabel")}
            </label>
            <input
              id="da-name-te"
              type="text"
              className="form-control"
              placeholder="ఉదా. మెదక్ పట్టణం"
              value={areaNameTe}
              onChange={(e) => setAreaNameTe(e.target.value)}
            />

            <div className="pos-filters">
              <div>
                <label className="field-label" htmlFor="da-city">
                  City / Town
                </label>
                <input
                  id="da-city"
                  type="text"
                  required
                  className="form-control"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                />
              </div>
              <div>
                <label className="field-label" htmlFor="da-pin">
                  PIN Code
                </label>
                <input
                  id="da-pin"
                  type="text"
                  required
                  minLength={4}
                  maxLength={12}
                  className="form-control"
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                />
              </div>
            </div>

            <div className="pos-filters">
              <div>
                <label className="field-label" htmlFor="da-charge">
                  Delivery Charge (₹)
                </label>
                <input
                  id="da-charge"
                  type="number"
                  step="0.01"
                  min={0}
                  required
                  className="form-control"
                  value={deliveryCharge}
                  onChange={(e) => setDeliveryCharge(e.target.value)}
                />
              </div>
              <div>
                <label className="field-label" htmlFor="da-free">
                  Free Delivery Above ₹ (Optional)
                </label>
                <input
                  id="da-free"
                  type="number"
                  step="0.01"
                  min={0}
                  className="form-control"
                  placeholder="Leave blank if always charged"
                  value={freeAbove}
                  onChange={(e) => setFreeAbove(e.target.value)}
                />
              </div>
            </div>

            <label className="field-label" htmlFor="da-notes">
              Notes (Optional)
            </label>
            <input
              id="da-notes"
              type="text"
              maxLength={300}
              className="form-control"
              placeholder="Coverage notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />

            <label style={{ marginTop: 8 }}>
              <input
                type="checkbox"
                checked={isActive}
                onChange={(e) => setIsActive(e.target.checked)}
              />{" "}
              Serviceable (Active for Home Delivery)
            </label>

            <button type="submit" className="btn btn-primary" disabled={saving} style={{ marginTop: 10 }}>
              {saving ? "Saving..." : editingId ? "Update Delivery Area" : "Add Delivery Area"}
            </button>
          </form>
        </div>

        {/* List Panel */}
        <div className="panel">
          <div className="panel-head">
            <h3>Configured Delivery Areas ({filteredAreas.length})</h3>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadAreas}>
              Refresh
            </button>
          </div>

          <div className="pos-filters">
            <input
              type="search"
              className="form-control"
              placeholder="Search area, city, or PIN..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search delivery areas"
            />
            <select
              className="form-control"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter delivery areas by status"
            >
              <option value="all">All Statuses</option>
              <option value="active">Active Only</option>
              <option value="inactive">Inactive Only</option>
            </select>
          </div>

          {loading ? (
            <div className="empty-state">Loading delivery areas...</div>
          ) : filteredAreas.length === 0 ? (
            <div className="empty-state">No delivery areas match your filter.</div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Area / Village</th>
                    <th>City &amp; PIN</th>
                    <th>Charge</th>
                    <th>Free Above</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAreas.map((area) => (
                    <tr key={area.id}>
                      <td>
                        <strong>{lv(area, "area_name")}</strong>
                        {area.area_name_te && area.area_name_te !== lv(area, "area_name") && (
                          <div className="muted-text">{area.area_name_te}</div>
                        )}
                        {area.notes && <div className="muted-text">{area.notes}</div>}
                      </td>
                      <td>
                        {area.city} – {area.postal_code}
                      </td>
                      <td>{formatCurrency(area.delivery_charge)}</td>
                      <td>
                        {area.free_delivery_above !== null && area.free_delivery_above !== undefined
                          ? formatCurrency(area.free_delivery_above)
                          : "—"}
                      </td>
                      <td>
                        <span className={`badge ${area.is_active ? "badge-ok" : "badge-muted"}`}>
                          {area.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td>
                        <div className="btn-row">
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => startEdit(area)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleToggleStatus(area)}
                          >
                            {area.is_active ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
