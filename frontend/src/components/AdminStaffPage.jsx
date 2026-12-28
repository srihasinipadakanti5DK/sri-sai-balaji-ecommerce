import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminStaffPage() {
  const { user, hasPermission, refreshUser } = useAuth();
  const { t } = useLanguage();
  const [tab, setTab] = useState("staff");
  const [staff, setStaff] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [roles, setRoles] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [audit, setAudit] = useState([]);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [createForm, setCreateForm] = useState({
    name: "", email: "", phone: "", temporary_password: "", role_key: "pos_cashier", is_active: true,
  });
  const [confirmCreate, setConfirmCreate] = useState(false);

  const [editingStaff, setEditingStaff] = useState(null);
  const [confirmDeactivateId, setConfirmDeactivateId] = useState(null);

  const [selectedRole, setSelectedRole] = useState(null);
  const [rolePermsDraft, setRolePermsDraft] = useState([]);
  const [confirmRoleSave, setConfirmRoleSave] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const canViewStaff = hasPermission("staff.view");
  const canCreateStaff = hasPermission("staff.create");
  const canUpdateStaff = hasPermission("staff.update");
  const canDeactivateStaff = hasPermission("staff.deactivate");
  const canAssignRoles = hasPermission("staff.assign_roles");
  const canViewRoles = hasPermission("roles.view");
  const canManagePerms = hasPermission("roles.manage_permissions");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const promises = [];
      if (canViewStaff) {
        const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
        if (search.trim()) params.set("search", search.trim());
        if (roleFilter) params.set("role_key", roleFilter);
        if (statusFilter === "active") params.set("is_active", "1");
        if (statusFilter === "inactive") params.set("is_active", "0");
        promises.push(apiRequest(`/api/admin/staff?${params.toString()}`));
        promises.push(apiRequest("/api/admin/rbac/audit?limit=40"));
      } else {
        promises.push(Promise.resolve({ staff: [], total: 0 }));
        promises.push(Promise.resolve({ audit: [] }));
      }
      if (canViewRoles) {
        promises.push(apiRequest("/api/admin/roles"));
        promises.push(apiRequest("/api/admin/permissions"));
      } else {
        promises.push(Promise.resolve({ roles: [] }));
        promises.push(Promise.resolve({ permissions: [] }));
      }
      const [sRes, aRes, rRes, pRes] = await Promise.all(promises);
      setStaff(sRes.staff || []);
      setTotal(sRes.total || 0);
      setAudit(aRes.audit || []);
      setRoles(rRes.roles || []);
      setPermissions(pRes.permissions || []);
    } catch (err) {
      setError(err.message || "Could not load staff management data.");
    } finally {
      setLoading(false);
    }
  }, [canViewStaff, canViewRoles, offset, search, roleFilter, statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const permsByModule = useMemo(() => {
    const grouped = {};
    for (const p of permissions) {
      if (!grouped[p.module]) grouped[p.module] = [];
      grouped[p.module].push(p);
    }
    return grouped;
  }, [permissions]);

  async function handleCreateStaff(e) {
    e.preventDefault();
    if (!confirmCreate) {
      setConfirmCreate(true);
      return;
    }
    setError("");
    setSuccess("");
    try {
      await apiRequest("/api/admin/staff", {
        method: "POST",
        body: {
          name: createForm.name.trim(),
          email: createForm.email.trim(),
          phone: createForm.phone.trim() || null,
          temporary_password: createForm.temporary_password,
          role_key: createForm.role_key,
          is_active: Boolean(createForm.is_active),
        },
      });
      setSuccess("Staff account created. Share the temporary password securely; they should change it on first login.");
      setCreateForm({ name: "", email: "", phone: "", temporary_password: "", role_key: "pos_cashier", is_active: true });
      setConfirmCreate(false);
      await loadData();
    } catch (err) {
      setError(err.message || "Could not create staff account.");
    }
  }

  async function handleSaveEditStaff(e) {
    e.preventDefault();
    if (!editingStaff) return;
    setError("");
    setSuccess("");
    try {
      if (canUpdateStaff) {
        await apiRequest(`/api/admin/staff/${editingStaff.id}`, {
          method: "PUT",
          body: { name: editingStaff.name.trim(), phone: editingStaff.phone?.trim() || null },
        });
      }
      if (canAssignRoles && editingStaff.role_key && editingStaff.id !== user?.id) {
        await apiRequest(`/api/admin/staff/${editingStaff.id}/roles`, {
          method: "PUT",
          body: { role_keys: [editingStaff.role_key] },
        });
      }
      setSuccess("Staff member updated.");
      setEditingStaff(null);
      await Promise.all([loadData(), refreshUser()]);
    } catch (err) {
      setError(err.message || "Could not update staff member.");
    }
  }

  async function handleToggleActive(member) {
    setError("");
    setSuccess("");
    try {
      const endpoint = member.is_active ? "deactivate" : "reactivate";
      await apiRequest(`/api/admin/staff/${member.id}/${endpoint}`, { method: "POST" });
      setConfirmDeactivateId(null);
      setSuccess(`Staff account ${member.is_active ? "deactivated" : "reactivated"}.`);
      await loadData();
    } catch (err) {
      setError(err.message || "Could not update staff status.");
    }
  }

  async function handleSaveRolePermissions(e) {
    e.preventDefault();
    if (!selectedRole) return;
    if (!confirmRoleSave) {
      setConfirmRoleSave(true);
      return;
    }
    setError("");
    setSuccess("");
    try {
      await apiRequest(`/api/admin/roles/${selectedRole.id}/permissions`, {
        method: "PUT",
        body: { permission_keys: rolePermsDraft },
      });
      setSuccess(`Permissions updated for role '${selectedRole.role_name}'.`);
      setConfirmRoleSave(false);
      setSelectedRole(null);
      await Promise.all([loadData(), refreshUser()]);
    } catch (err) {
      setError(err.message || "Could not update role permissions.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {error && <div className="alert-banner alert-error" role="alert">{error}</div>}
      {success && <div className="alert-banner alert-success" role="status">{success}</div>}

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {canViewStaff && (
          <button type="button" className={`btn btn-sm ${tab === "staff" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("staff")}>
            Staff Users ({total})
          </button>
        )}
        {canViewRoles && (
          <button type="button" className={`btn btn-sm ${tab === "roles" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("roles")}>
            Roles &amp; Permission Matrix ({roles.length})
          </button>
        )}
        {canViewStaff && (
          <button type="button" className={`btn btn-sm ${tab === "audit" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("audit")}>
            Security Audit Log
          </button>
        )}
      </div>

      {loading ? <p className="muted-text">Loading staff &amp; permissions...</p> : tab === "staff" ? (
        <>
          {canCreateStaff && (
            <section className="panel">
              <h2 style={{ marginTop: 0 }}>Create Staff Account</h2>
              <p className="muted-text" style={{ marginTop: 0 }}>
                Passwords are stored hashed and never displayed after creation. Staff will be prompted to change their temporary password on first login.
              </p>
              <form onSubmit={handleCreateStaff} style={{ display: "grid", gap: "0.65rem", maxWidth: 680 }}>
                <div style={{ display: "grid", gap: "0.65rem", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
                  <input type="text" placeholder="Full Name" value={createForm.name} onChange={(e) => { setCreateForm({ ...createForm, name: e.target.value }); setConfirmCreate(false); }} required />
                  <input type="email" placeholder="Staff Email" value={createForm.email} onChange={(e) => { setCreateForm({ ...createForm, email: e.target.value }); setConfirmCreate(false); }} required />
                  <input type="tel" placeholder="Phone (optional)" value={createForm.phone} onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })} />
                  <input type="password" placeholder="Temporary Password (min 8 chars)" value={createForm.temporary_password} onChange={(e) => setCreateForm({ ...createForm, temporary_password: e.target.value })} required minLength={8} />
                </div>
                <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
                  <label>
                    Initial Role{" "}
                    <select value={createForm.role_key} onChange={(e) => { setCreateForm({ ...createForm, role_key: e.target.value }); setConfirmCreate(false); }}>
                      {roles.filter((r) => r.is_active).map((r) => (
                        <option key={r.id} value={r.role_key}>{r.role_name}</option>
                      ))}
                    </select>
                  </label>
                  <label style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                    <input type="checkbox" checked={createForm.is_active} onChange={(e) => setCreateForm({ ...createForm, is_active: e.target.checked })} />
                    <span>Active</span>
                  </label>
                  <button type="submit" className="btn btn-primary btn-sm">
                    {confirmCreate ? "Confirm & Create Staff" : "Create Staff"}
                  </button>
                  {confirmCreate && (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmCreate(false)}>Cancel</button>
                  )}
                </div>
              </form>
            </section>
          )}

          {editingStaff && (
            <section className="panel">
              <h2 style={{ marginTop: 0 }}>Edit Staff: {editingStaff.email}</h2>
              <form onSubmit={handleSaveEditStaff} style={{ display: "grid", gap: "0.65rem", maxWidth: 520 }}>
                <input type="text" value={editingStaff.name} onChange={(e) => setEditingStaff({ ...editingStaff, name: e.target.value })} required />
                <input type="tel" placeholder="Phone" value={editingStaff.phone || ""} onChange={(e) => setEditingStaff({ ...editingStaff, phone: e.target.value })} />
                {canAssignRoles && editingStaff.id !== user?.id && (
                  <label>
                    Assigned Role{" "}
                    <select value={editingStaff.role_key} onChange={(e) => setEditingStaff({ ...editingStaff, role_key: e.target.value })}>
                      {roles.filter((r) => r.is_active).map((r) => (
                        <option key={r.id} value={r.role_key}>{r.role_name}</option>
                      ))}
                    </select>
                  </label>
                )}
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button type="submit" className="btn btn-primary btn-sm">Save Changes</button>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditingStaff(null)}>Cancel</button>
                </div>
              </form>
            </section>
          )}

          <section className="panel">
            <div className="panel-header" style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
              <h2 style={{ margin: 0, marginRight: "auto" }}>{t("admin:staffAccountsTitle")}</h2>
              <input type="text" placeholder="Search name, email, phone..." value={search} onChange={(e) => { setSearch(e.target.value); setOffset(0); }} />
              <select value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setOffset(0); }}>
                <option value="">All Roles</option>
                {roles.map((r) => <option key={r.id} value={r.role_key}>{r.role_name}</option>)}
              </select>
              <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setOffset(0); }}>
                <option value="">All Statuses</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Name</th><th>Email</th><th>Phone</th><th>Role</th><th>Status</th><th>Created</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {staff.length === 0 ? <tr><td colSpan={7} className="muted-text">No staff accounts found.</td></tr> : staff.map((s) => (
                    <tr key={s.id}>
                      <td><strong>{s.name}</strong></td>
                      <td>{s.email}</td>
                      <td>{s.phone || "-"}</td>
                      <td>{(s.assigned_roles || []).map((r) => r.role_name).join(", ") || s.role}</td>
                      <td><span className={`badge ${s.is_active ? "badge-success" : "badge-danger"}`}>{s.is_active ? "Active" : "Inactive"}</span></td>
                      <td>{s.created_at}</td>
                      <td style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                        {(canUpdateStaff || canAssignRoles) && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setEditingStaff({ ...s, role_key: s.assigned_roles?.[0]?.role_key || "pos_cashier" })}
                          >
                            Edit
                          </button>
                        )}
                        {canDeactivateStaff && s.id !== user?.id && (
                          confirmDeactivateId === s.id ? (
                            <>
                              <button type="button" className="btn btn-primary btn-sm" onClick={() => handleToggleActive(s)}>
                                Confirm {s.is_active ? "Deactivate" : "Reactivate"}
                              </button>
                              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmDeactivateId(null)}>Cancel</button>
                            </>
                          ) : (
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmDeactivateId(s.id)}>
                              {s.is_active ? "Deactivate" : "Reactivate"}
                            </button>
                          )
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "0.75rem" }}>
              <span className="muted-text">Showing {staff.length} of {total}</span>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button type="button" className="btn btn-secondary btn-sm" disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - limit))}>Previous</button>
                <button type="button" className="btn btn-secondary btn-sm" disabled={offset + limit >= total} onClick={() => setOffset((o) => o + limit)}>Next</button>
              </div>
            </div>
          </section>
        </>
      ) : tab === "roles" ? (
        <section className="panel" style={{ display: "grid", gap: "1rem" }}>
          <h2 style={{ margin: 0 }}>Roles &amp; Permission Matrix</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Role</th><th>Description</th><th>Permissions</th><th>Action</th></tr></thead>
              <tbody>
                {roles.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.role_name}</strong> (<code>{r.role_key}</code>)</td>
                    <td>{r.description}</td>
                    <td>{(r.permissions || []).length} permissions</td>
                    <td>
                      {canManagePerms && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            setSelectedRole(r);
                            setRolePermsDraft(r.permissions || []);
                            setConfirmRoleSave(false);
                          }}
                        >
                          Configure Permissions
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selectedRole && (
            <form onSubmit={handleSaveRolePermissions} style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: "1rem", display: "grid", gap: "0.85rem" }}>
              <strong>Editing Permissions for: {selectedRole.role_name}</strong>
              <div style={{ display: "grid", gap: "0.85rem", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))" }}>
                {Object.entries(permsByModule).map(([mod, plist]) => (
                  <div key={mod} style={{ border: "1px solid #e2e8f0", borderRadius: 6, padding: "0.65rem" }}>
                    <strong style={{ textTransform: "capitalize" }}>{mod}</strong>
                    <div style={{ display: "grid", gap: "0.35rem", marginTop: "0.4rem" }}>
                      {plist.map((p) => (
                        <label key={p.permission_key} style={{ display: "flex", gap: "0.4rem", alignItems: "center", fontSize: "0.86rem" }}>
                          <input
                            type="checkbox"
                            checked={rolePermsDraft.includes(p.permission_key)}
                            onChange={(e) => {
                              setConfirmRoleSave(false);
                              if (e.target.checked) setRolePermsDraft((prev) => [...prev, p.permission_key]);
                              else setRolePermsDraft((prev) => prev.filter((k) => k !== p.permission_key));
                            }}
                          />
                          <span>{p.permission_key}</span>
                          {p.is_sensitive ? <span className="badge badge-danger" style={{ fontSize: "0.7rem" }}>Sensitive</span> : null}
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button type="submit" className="btn btn-primary btn-sm">
                  {confirmRoleSave ? "Confirm Save Permissions" : "Save Role Permissions"}
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedRole(null)}>Cancel</button>
              </div>
            </form>
          )}
        </section>
      ) : (
        <section className="panel">
          <h2 style={{ marginTop: 0 }}>RBAC Security Audit Log</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Action</th><th>Actor</th><th>Target</th><th>Detail</th><th>When</th></tr></thead>
              <tbody>
                {audit.length === 0 ? <tr><td colSpan={5} className="muted-text">No security events recorded.</td></tr> : audit.map((a) => (
                  <tr key={a.id}>
                    <td><code>{a.action}</code></td>
                    <td>{a.actor_name || "-"}</td>
                    <td>{a.target_name || "-"}</td>
                    <td>{a.detail}</td>
                    <td>{a.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
