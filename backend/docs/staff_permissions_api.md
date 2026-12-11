# Sri Sai Balaji Kirana and General Stores — Staff, Roles & Permissions (RBAC) API

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Module:** Phase 6, Step 6.16

---

## 1. Authentication & Live Permission Enforcement

- `get_current_user()` queries `users` on **every request** and rejects deactivated (`is_active = 0`) or missing accounts with `401`.
- `get_user_roles_and_permissions()` resolves active roles from `user_roles JOIN roles` and permissions from `role_permissions JOIN permissions` on **every request** (never relying on stale JWT permission claims).
- Legacy `users.role = 'admin'` accounts without `user_roles` rows are safely migrated to the `owner` role during `init_db()` and retain full owner access.
- Public `/api/auth/register` always creates `customer` accounts only.

---

## 2. Current-User Endpoints (`get_current_user`)

- `GET /api/users/me/permissions` — Returns active `roles`, sorted `permissions`, `is_owner`, and `must_change_password`.
- `POST /api/users/me/change-password` — Verifies `current_password`, hashes `new_password` with PBKDF2-SHA256, and clears `must_change_password = 0`.

---

## 3. Staff Management Endpoints

- `GET /api/admin/staff` (`staff.view`) — Paginated staff list (`role IN ('admin','staff')`), searchable and filterable by `role_key` and `is_active`. Never returns `password_hash`.
- `POST /api/admin/staff` (`staff.create`) — Creates staff account with hashed temporary password (`must_change_password = 1`) and assigns initial active role. Only `owner` can create another `owner`.
- `GET /api/admin/staff/{user_id}` (`staff.view`) — Staff details, assigned roles, and effective permissions.
- `PUT /api/admin/staff/{user_id}` (`staff.update`) — Updates `name` and `phone` only.
- `POST /api/admin/staff/{user_id}/deactivate` (`staff.deactivate`) — Deactivates staff (`400` on self; `409` on last active owner; `403` if non-owner tries to deactivate owner).
- `POST /api/admin/staff/{user_id}/reactivate` (`staff.deactivate`) — Reactivates staff.
- `PUT /api/admin/staff/{user_id}/roles` (`staff.assign_roles`) — Replaces assigned roles (`403` on self-role edit or non-owner assigning/removing `owner`; `409` on removing last active owner; `422` on inactive/nonexistent role).
- `GET /api/admin/rbac/audit` (`staff.view`) — Security audit log (`staff_created`, `staff_updated`, `staff_deactivated`, `staff_reactivated`, `roles_assigned`, `role_permissions_updated`, `unauthorized_access`). Never logs passwords or tokens.

---

## 4. Role & Permission Endpoints

- `GET /api/admin/roles` (`roles.view`) — Lists roles with their assigned permission keys.
- `GET /api/admin/roles/{role_id}` (`roles.view`) — Role detail and permission keys.
- `GET /api/admin/permissions` (`roles.view`) — Full permission registry grouped by module with `is_sensitive` flag.
- `PUT /api/admin/roles/{role_id}/permissions` (`roles.manage_permissions`) — Updates role permissions inside `BEGIN IMMEDIATE` (rejects unknown permission keys `422`, prevents non-owners from editing `owner` or granting permissions they don't possess `403`, and protects `owner` from losing `staff.*`/`roles.*` `422`).
