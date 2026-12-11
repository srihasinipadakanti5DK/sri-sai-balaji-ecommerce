# Sri Sai Balaji Kirana and General Stores — Role & Permission Matrix

## 1. Predefined System Roles

| Role Key | Role Name | Scope Summary |
|---|---|---|
| `owner` | Owner | Full administrative, financial, settings, and staff/role management access (all 52 permissions). |
| `manager` | Manager | Operational management across catalog, inventory, POS, orders, customers, support, discounts, loyalty, reports, notifications, content, delivery, and read-only settings. Excludes `staff.*`, `roles.*`, `settings.manage`, `payments.refund`. |
| `inventory_staff` | Inventory Staff | `dashboard.view`, `products.view`, `variants.view`, `inventory.view`, `inventory.restock`, `inventory.adjust`, `inventory.return`. |
| `order_staff` | Order Staff | `dashboard.view`, `orders.view`, `orders.view_details`, `orders.update_status`, `orders.add_notes`, `delivery.view`. |
| `pos_cashier` | POS Cashier | `dashboard.view`, `products.view`, `variants.view`, `pos.view`, `pos.create_sale`, `pos.view_history`, `discounts.view`. |
| `support_staff` | Support Staff | `dashboard.view`, `support.view`, `support.reply`, `support.assign`, `support.manage_status`, `support.internal_notes`, `customers.view`, `orders.view`, `orders.view_details`. |

---

## 2. Permission Registry & Endpoint Mapping

| Permission Key | Sensitive | Backend Endpoints | Frontend Module |
|---|---|---|---|
| `dashboard.view` | No | `GET /api/admin/dashboard` | Overview |
| `products.view` | No | `GET /api/admin/products`, `GET /api/admin/products/{id}`, `GET /api/admin/categories` | Products |
| `products.create` | No | `POST /api/products`, `POST /api/admin/products` | Products (Create) |
| `products.update` | Yes | `PUT /api/products/{id}`, `PUT /api/admin/products/{id}` | Products (Edit) |
| `products.deactivate` | Yes | `DELETE /api/products/{id}`, `PUT /api/admin/products/{id}/status` | Products (Toggle) |
| `categories.manage` | No | `GET/POST /api/admin/categories`, `PUT /api/admin/categories/{id}` | Categories |
| `variants.view` | No | `GET /api/admin/products/{id}/variants`, `GET /api/admin/products/{id}/variants/{vid}` | Variants |
| `variants.manage` | Yes | `POST/PUT /api/admin/products/{id}/variants*` | Variants (Create/Edit) |
| `inventory.view` | No | `GET /api/admin/inventory/movements`, `GET /api/admin/inventory/low-stock` | Inventory |
| `inventory.restock` | No | `POST /api/admin/inventory/restock` | Inventory (Restock) |
| `inventory.adjust` | Yes | `POST /api/admin/inventory/adjust` | Inventory (Adjust) |
| `inventory.return` | Yes | `POST /api/admin/inventory/return` | Inventory (Return) |
| `pos.view` / `pos.create_sale` | No | `POST /api/admin/inventory/in-store-sale`, `POST .../preview-discount` | Physical Store POS |
| `pos.view_history` | No | `GET /api/admin/inventory/in-store-sales`, `GET .../in-store-sales/{id}` | POS History |
| `orders.view` | No | `GET /api/admin/orders` | Online Orders |
| `orders.view_details` | No | `GET /api/admin/orders/{id}` | Online Orders (Detail) |
| `orders.update_status` | No | `PUT /api/admin/orders/{id}/tracking` (status change) | Online Orders (Status) |
| `orders.add_notes` | No | `PUT /api/admin/orders/{id}/tracking` (same-status note) | Online Orders (Notes) |
| `orders.cancel` | Yes | `PUT /api/admin/orders/{id}/tracking` (`cancelled`) | Online Orders (Cancel) |
| `payments.view` | No | `GET /api/admin/payments`, `GET /api/admin/orders/{id}/refunds` | Payments & Refunds |
| `payments.cod_collect` | Yes | `PUT /api/admin/payments/cod/{id}` | COD Collection |
| `payments.refund` | Yes | `POST /api/admin/orders/{id}/refund` | Razorpay Refunds |
| `customers.view` | No | `GET /api/admin/users`, `GET /api/admin/customers*` | Customers |
| `customers.update` | Yes | `PUT /api/admin/users/{id}/deactivate`, `PATCH /api/admin/customers/{id}/status` | Customers (Status) |
| `customers.add_notes` | No | `GET/POST /api/admin/customers/{id}/notes` | Customers (Notes) |
| `support.view` | No | `GET /api/admin/support/tickets`, `GET /api/admin/support/tickets/{id}` | Support Desk |
| `support.reply` | No | `POST /api/admin/support/tickets/{id}/messages` (`is_internal_note=false`) | Support Desk (Reply) |
| `support.internal_notes` | No | `POST /api/admin/support/tickets/{id}/messages` (`is_internal_note=true`) | Support Desk (Notes) |
| `support.assign` | No | `PATCH /api/admin/support/tickets/{id}/assign` | Support Desk (Assign) |
| `support.manage_status` | No | `PATCH /api/admin/support/tickets/{id}/status` | Support Desk (Status) |
| `discounts.view` / `discounts.manage` | Yes (`manage`) | `GET/POST/PUT /api/admin/discounts*` | Discounts & Loyalty |
| `loyalty.view` / `loyalty.manage` | Yes (`manage`) | `GET/PUT /api/admin/loyalty/settings`, `GET/POST /api/admin/loyalty/customers/{id}*` | Discounts & Loyalty |
| `reports.view` | No | `GET /api/admin/reports/{summary,sales-trend,online-sales,product-sales,payment-breakdown}` | Reports |
| `reports.export` | Yes | Reserved for CSV export permission | Reports (CSV Export) |
| `notifications.view` / `notifications.manage` | Yes (`manage`) | `GET/POST/PUT /api/admin/notifications*` | Notifications |
| `content.view` / `content.manage` | Yes (`manage`) | `GET/POST/PUT/DELETE /api/admin/content/*` | Homepage & Pages |
| `delivery.view` / `delivery.manage` | Yes (`manage`) | `GET/POST/PUT /api/admin/delivery-areas*` | Delivery & Pickup |
| `settings.view` / `settings.manage` | Yes (`manage`) | `GET/PUT /api/admin/settings*` | Settings |
| `staff.view` / `staff.create` / `staff.update` / `staff.deactivate` / `staff.assign_roles` | Yes (except `view`) | `GET/POST/PUT /api/admin/staff*`, `GET /api/admin/rbac/audit` | Staff & Roles |
| `roles.view` / `roles.manage_permissions` | Yes (`manage`) | `GET /api/admin/roles*`, `GET /api/admin/permissions`, `PUT /api/admin/roles/{id}/permissions` | Staff & Roles (Matrix) |
