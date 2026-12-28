import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";
import AdminCategoriesPage from "./AdminCategoriesPage";
import AdminCustomersPage from "./AdminCustomersPage";
import AdminDeliveryAreasPage from "./AdminDeliveryAreasPage";
import AdminDiscountsPage from "./AdminDiscountsPage";
import AdminHomepageContentPage from "./AdminHomepageContentPage";
import AdminInventoryPage from "./AdminInventoryPage";
import AdminNotificationsPage from "./AdminNotificationsPage";
import AdminInvoicesPage from "./AdminInvoicesPage";
import AdminOrdersPage from "./AdminOrdersPage";
import AdminPOSPage from "./AdminPOSPage";
import AdminPaymentsPage from "./AdminPaymentsPage";
import AdminProductsPage from "./AdminProductsPage";
import AdminReportsPage from "./AdminReportsPage";
import AdminStaffPage from "./AdminStaffPage";
import AdminStoreSettingsPage from "./AdminStoreSettingsPage";
import AdminSupportPage from "./AdminSupportPage";
import AdminVariantsPage from "./AdminVariantsPage";

export const ADMIN_NAV_ITEMS = [
  { id: "overview", path: "/admin", label: "Overview", icon: "grid", perms: ["dashboard.view"] },
  { id: "products", path: "/admin/products", label: "Products", icon: "box", perms: ["products.view"] },
  { id: "categories", path: "/admin/categories", label: "Categories", icon: "tag", perms: ["categories.manage", "products.view"] },
  { id: "variants", path: "/admin/variants", label: "Variants", icon: "layers", perms: ["variants.view"] },
  { id: "inventory", path: "/admin/inventory", label: "Inventory", icon: "warehouse", perms: ["inventory.view"] },
  { id: "pos", path: "/admin/pos", label: "Physical Store POS", icon: "pos", perms: ["pos.view", "pos.create_sale"] },
  { id: "orders", path: "/admin/orders", label: "Online Orders", icon: "cart", perms: ["orders.view"] },
  { id: "delivery", path: "/admin/delivery", label: "Delivery & Pickup", icon: "truck", perms: ["delivery.view", "delivery.manage"] },
  { id: "discounts", path: "/admin/discounts", label: "Discounts & Loyalty", icon: "tag", perms: ["discounts.view", "loyalty.view"] },
  { id: "notifications", path: "/admin/notifications", label: "Notifications", icon: "bell", perms: ["notifications.view"] },
  { id: "customers", path: "/admin/customers", label: "Customers", icon: "users", perms: ["customers.view"] },
  { id: "support", path: "/admin/support", label: "Support Desk", icon: "help", perms: ["support.view"] },
  { id: "payments", path: "/admin/payments", label: "Payments", icon: "card", perms: ["payments.view"] },
  { id: "invoices", path: "/admin/invoices", label: "Invoices & Receipts", icon: "card", perms: ["invoices.view", "orders.view", "payments.view", "receipts.view", "pos.view_history"] },
  { id: "reports", path: "/admin/reports", label: "Reports", icon: "chart", perms: ["reports.view"] },
  { id: "content", path: "/admin/content", label: "Homepage & Pages", icon: "layers", perms: ["content.view"] },
  { id: "staff", path: "/admin/staff", label: "Staff & Roles", icon: "users", perms: ["staff.view", "roles.view"] },
  { id: "settings", path: "/admin/settings", label: "Settings", icon: "settings", perms: ["settings.view"] },
];

function NavIcon({ name }) {
  const props = {
    width: 18,
    height: 18,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 2,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
  };

  switch (name) {
    case "grid":
      return (
        <svg {...props}>
          <rect x="3" y="3" width="7" height="7" />
          <rect x="14" y="3" width="7" height="7" />
          <rect x="14" y="14" width="7" height="7" />
          <rect x="3" y="14" width="7" height="7" />
        </svg>
      );
    case "box":
      return (
        <svg {...props}>
          <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
          <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
          <line x1="12" y1="22.08" x2="12" y2="12" />
        </svg>
      );
    case "tag":
      return (
        <svg {...props}>
          <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z" />
          <line x1="7" y1="7" x2="7.01" y2="7" />
        </svg>
      );
    case "layers":
      return (
        <svg {...props}>
          <polygon points="12 2 2 7 12 12 22 7 12 2" />
          <polyline points="2 17 12 22 22 17" />
          <polyline points="2 12 12 17 22 12" />
        </svg>
      );
    case "warehouse":
      return (
        <svg {...props}>
          <path d="M3 9l9-6 9 6v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
          <polyline points="9 22 9 12 15 12 15 22" />
        </svg>
      );
    case "pos":
      return (
        <svg {...props}>
          <rect x="2" y="4" width="20" height="14" rx="2" />
          <line x1="6" y1="20" x2="18" y2="20" />
          <line x1="8" y1="10" x2="16" y2="10" />
        </svg>
      );
    case "cart":
      return (
        <svg {...props}>
          <circle cx="9" cy="21" r="1" />
          <circle cx="20" cy="21" r="1" />
          <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
        </svg>
      );
    case "truck":
      return (
        <svg {...props}>
          <rect x="1" y="3" width="15" height="13" />
          <polygon points="16 8 20 8 23 11 23 16 16 16 16 8" />
          <circle cx="5.5" cy="18.5" r="2.5" />
          <circle cx="18.5" cy="18.5" r="2.5" />
        </svg>
      );
    case "users":
      return (
        <svg {...props}>
          <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
          <path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      );
    case "card":
      return (
        <svg {...props}>
          <rect x="1" y="4" width="22" height="16" rx="2" ry="2" />
          <line x1="1" y1="10" x2="23" y2="10" />
        </svg>
      );
    case "chart":
      return (
        <svg {...props}>
          <line x1="18" y1="20" x2="18" y2="10" />
          <line x1="12" y1="20" x2="12" y2="4" />
          <line x1="6" y1="20" x2="6" y2="14" />
        </svg>
      );
    case "bell":
      return (
        <svg {...props}>
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </svg>
      );
    case "help":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
          <line x1="12" y1="17" x2="12.01" y2="17" />
        </svg>
      );
    default:
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      );
  }
}

function OverviewPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      setLoading(true);
      setError("");
      try {
        const res = await apiRequest("/api/admin/dashboard");
        if (active) setData(res);
      } catch (err) {
        if (active) setError(err.message || "Failed to load admin dashboard.");
      } finally {
        if (active) setLoading(false);
      }
    }
    loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return <div className="state-box">Loading store overview...</div>;
  }

  if (error) {
    return (
      <div className="alert alert-error" role="alert">
        {error}
      </div>
    );
  }

  if (!data) {
    return <div className="state-box">No dashboard data available.</div>;
  }

  const lowStockList = data.low_stock_products || [];

  return (
    <div className="overview-stack">
      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Active Products</span>
          <strong className="kpi-value">{data.active_products}</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Registered Customers</span>
          <strong className="kpi-value">{data.customers}</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Total Orders</span>
          <strong className="kpi-value">{data.orders}</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Paid Sales</span>
          <strong className="kpi-value">Rs. {Number(data.sales_paid || 0).toFixed(2)}</strong>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h2>Low-Stock Variants</h2>
          <span className="badge badge-muted">{lowStockList.length} flagged</span>
        </div>
        {lowStockList.length === 0 ? (
          <div className="empty-inline">All active product variants are above their low-stock thresholds.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Variant</th>
                  <th>SKU</th>
                  <th>Stock</th>
                  <th>Threshold</th>
                </tr>
              </thead>
              <tbody>
                {lowStockList.map((item) => (
                  <tr key={item.variant_id}>
                    <td>{item.name}</td>
                    <td>{item.variant_name}</td>
                    <td>{item.sku || "—"}</td>
                    <td>{item.stock}</td>
                    <td>{item.low_stock_threshold}</td>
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

function SectionPlaceholder({ item }) {
  return (
    <section className="panel">
      <div className="panel-header">
        <h2>{item.label}</h2>
        <span className="badge badge-muted">Step 6.1 Placeholder</span>
      </div>
      <p className="muted-text">
        The <strong>{item.label}</strong> module for Sri Sai Balaji Kirana and General Stores
        is scheduled for upcoming Phase 6 steps. Navigation and administrator route protection
        are active.
      </p>
    </section>
  );
}

export default function AdminLayout({ currentPath, navigate }) {
  const { user, logout, hasAnyPermission } = useAuth();
  const { t } = useLanguage();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [variantProductId, setVariantProductId] = useState(null);

  const visibleNavItems = ADMIN_NAV_ITEMS.filter((item) => hasAnyPermission(...(item.perms || [])));
  const normalizedPath = currentPath === "/admin/" ? "/admin" : currentPath;
  const activeItem =
    ADMIN_NAV_ITEMS.find((item) => item.path === normalizedPath) || ADMIN_NAV_ITEMS[0];
  const hasRouteAccess = hasAnyPermission(...(activeItem.perms || []));

  function handleNavClick(path) {
    setSidebarOpen(false);
    navigate(path);
  }

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  return (
    <div className="admin-shell">
      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`admin-sidebar ${sidebarOpen ? "is-open" : ""}`}
        aria-label="Admin navigation"
      >
        <div className="sidebar-brand">
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <strong>Sri Sai Balaji</strong>
            <span>Kirana &amp; General Stores</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          {visibleNavItems.map((item) => {
            const isActive = item.path === activeItem.path;
            return (
              <button
                key={item.id}
                type="button"
                className={`sidebar-link ${isActive ? "is-active" : ""}`}
                onClick={() => handleNavClick(item.path)}
                aria-current={isActive ? "page" : undefined}
              >
                <NavIcon name={item.icon} />
                <span>{t(`admin.${item.id}`, { defaultValue: item.label })}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div style={{ marginBottom: "0.5rem" }}>
            <LanguageSwitcher compact />
          </div>
          <button
            type="button"
            className="sidebar-link"
            onClick={() => handleNavClick("/")}
          >
            <span>← View Storefront</span>
          </button>
        </div>
      </aside>

      <div className="admin-main-col">
        <header className="admin-header">
          <div className="header-left">
            <button
              type="button"
              className="menu-toggle"
              onClick={() => setSidebarOpen((open) => !open)}
              aria-label="Toggle navigation menu"
              aria-expanded={sidebarOpen}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
            <div>
              <div className="header-store-name">
                Sri Sai Balaji Kirana and General Stores · Medak, Telangana 502110
              </div>
              <h1 className="header-page-title">{activeItem.label}</h1>
            </div>
          </div>

          <div className="header-right">
            <div className="admin-profile" aria-label="Administrator profile">
              <div className="profile-avatar" aria-hidden="true">
                {(user?.name || "A").slice(0, 1).toUpperCase()}
              </div>
              <div className="profile-meta">
                <strong>{user?.name}</strong>
                <span>{user?.role}</span>
              </div>
            </div>
            <button type="button" className="btn btn-secondary" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </header>

        <main className="admin-content">
          {!hasRouteAccess ? (
            <section className="panel">
              <h2 style={{ marginTop: 0 }}>403 — Access Denied</h2>
              <p className="muted-text">
                Your current staff role does not have permission to access <strong>{activeItem.label}</strong>.
              </p>
            </section>
          ) : activeItem.id === "overview" ? (
            <OverviewPage />
          ) : activeItem.id === "products" ? (
            <AdminProductsPage
              onManageVariants={(pid) => {
                setVariantProductId(pid);
                navigate("/admin/variants");
              }}
            />
          ) : activeItem.id === "categories" ? (
            <AdminCategoriesPage />
          ) : activeItem.id === "variants" ? (
            <AdminVariantsPage initialProductId={variantProductId} />
          ) : activeItem.id === "inventory" ? (
            <AdminInventoryPage />
          ) : activeItem.id === "pos" ? (
            <AdminPOSPage />
          ) : activeItem.id === "orders" ? (
            <AdminOrdersPage />
          ) : activeItem.id === "delivery" ? (
            <AdminDeliveryAreasPage />
          ) : activeItem.id === "discounts" ? (
            <AdminDiscountsPage />
          ) : activeItem.id === "notifications" ? (
            <AdminNotificationsPage />
          ) : activeItem.id === "customers" ? (
            <AdminCustomersPage />
          ) : activeItem.id === "support" ? (
            <AdminSupportPage />
          ) : activeItem.id === "payments" ? (
            <AdminPaymentsPage />
          ) : activeItem.id === "invoices" ? (
            <AdminInvoicesPage />
          ) : activeItem.id === "reports" ? (
            <AdminReportsPage />
          ) : activeItem.id === "content" ? (
            <AdminHomepageContentPage />
          ) : activeItem.id === "staff" ? (
            <AdminStaffPage />
          ) : activeItem.id === "settings" ? (
            <AdminStoreSettingsPage navigate={navigate} />
          ) : (
            <SectionPlaceholder item={activeItem} />
          )}
        </main>
      </div>
    </div>
  );
}
