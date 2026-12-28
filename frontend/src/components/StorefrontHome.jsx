import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import "../styles/storefront.css";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";
import CartCheckoutDrawer from "./CartCheckoutDrawer";

const PAGE_SIZE = 12;

export default function StorefrontHome({ navigate }) {
  const { user, logout } = useAuth();
  const { t, lv, formatCurrency } = useLanguage();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("newest");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Variant selection per product card
  const [selectedVariants, setSelectedVariants] = useState({});
  const [addingKey, setAddingKey] = useState("");
  const [feedback, setFeedback] = useState("");
  const [feedbackError, setFeedbackError] = useState("");
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [storeSettings, setStoreSettings] = useState(null);
  const [homepageData, setHomepageData] = useState({ sections: [], banners: [] });

  // Product detail modal
  const [detailProduct, setDetailProduct] = useState(null);
  const [detailQty, setDetailQty] = useState(1);

  // Cart drawer
  const [cart, setCart] = useState({ items: [], item_count: 0, subtotal: 0 });
  const [cartOpen, setCartOpen] = useState(false);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (selectedCategory) params.set("category", selectedCategory);
      if (search.trim()) params.set("search", search.trim());
      if (sortBy) params.set("sort", sortBy);
      const query = params.toString() ? `?${params.toString()}` : "";

      const [prodRes, catRes] = await Promise.all([
        apiRequest(`/api/products${query}`, { auth: false }),
        apiRequest("/api/categories", { auth: false }),
      ]);
      const prodList = prodRes.products || [];
      setProducts(prodList);
      setCategories(catRes.categories || []);

      setSelectedVariants((prev) => {
        const next = { ...prev };
        for (const p of prodList) {
          const activeVars = (p.variants || []).filter((v) => v.is_active);
          if (activeVars.length > 0 && !activeVars.some((v) => v.id === next[p.id])) {
            const inStock = activeVars.find((v) => Number(v.stock) > 0) || activeVars[0];
            next[p.id] = inStock.id;
          }
        }
        return next;
      });
    } catch (err) {
      setError(err.message || "Unable to load store catalog.");
    } finally {
      setLoading(false);
    }
  }, [selectedCategory, search, sortBy]);

  const loadCart = useCallback(async () => {
    if (!user) {
      setCart({ items: [], item_count: 0, subtotal: 0 });
      return;
    }
    try {
      const res = await apiRequest("/api/cart");
      setCart(res);
    } catch {
      // Handled by AuthContext if 401
    }
  }, [user]);

  const loadUnreadNotifications = useCallback(async () => {
    if (!user) {
      setUnreadNotifications(0);
      return;
    }
    try {
      const res = await apiRequest("/api/notifications/unread-count");
      setUnreadNotifications(Number(res.unread_count || 0));
    } catch {
      // Ignore transient errors
    }
  }, [user]);

  useEffect(() => {
    loadCatalog();
  }, [loadCatalog]);

  useEffect(() => {
    loadCart();
  }, [loadCart]);

  useEffect(() => {
    loadUnreadNotifications();
  }, [loadUnreadNotifications]);

  useEffect(() => {
    apiRequest("/api/store/settings/public", { auth: false })
      .then((res) => setStoreSettings(res.settings || null))
      .catch(() => {});
    apiRequest("/api/store/homepage", { auth: false })
      .then((res) => setHomepageData({ sections: res.sections || [], banners: res.banners || [] }))
      .catch(() => {});
  }, []);

  const totalPages = Math.max(1, Math.ceil(products.length / PAGE_SIZE));
  const pagedProducts = useMemo(() => {
    const safePage = Math.min(page, totalPages);
    const start = (safePage - 1) * PAGE_SIZE;
    return products.slice(start, start + PAGE_SIZE);
  }, [products, page, totalPages]);

  const featuredProducts = useMemo(() => {
    if (selectedCategory || search.trim()) return [];
    return products
      .filter((p) => (p.variants || []).some((v) => v.is_active && Number(v.stock) > 0))
      .slice(0, 4);
  }, [products, selectedCategory, search]);

  async function handleAddToCart(product, variant, quantity = 1) {
    setFeedback("");
    setFeedbackError("");

    if (!user) {
      navigate("/login", { redirectTo: "/" });
      return;
    }
    if (!variant || Number(variant.stock) <= 0) {
      setFeedbackError(t("storefront:variantOutOfStock", { name: lv(product, "name"), variant: variant?.variant_name || "Standard" }));
      return;
    }

    const key = `${product.id}-${variant.id}`;
    setAddingKey(key);
    try {
      const res = await apiRequest("/api/cart/items", {
        method: "POST",
        body: {
          product_id: product.id,
          variant_id: variant.id,
          quantity,
        },
      });
      setCart(res);
      setFeedback(t("storefront:addedToCart", { name: lv(product, "name"), variant: variant.variant_name }));
    } catch (err) {
      setFeedbackError(err.message || t("storefront:addToCartFailed"));
    } finally {
      setAddingKey("");
    }
  }

  function openMyOrders() {
    navigate("/orders");
  }

  function renderProductCard(product) {
    const activeVars = (product.variants || []).filter((v) => v.is_active);
    const chosenVarId = selectedVariants[product.id] || activeVars[0]?.id;
    const activeVariant = activeVars.find((v) => v.id === chosenVarId) || activeVars[0];
    const stock = activeVariant ? Number(activeVariant.stock || 0) : Number(product.stock || 0);
    const price = activeVariant ? Number(activeVariant.price) : Number(product.price);
    const mrp = activeVariant?.mrp ?? product.mrp;
    const unit = activeVariant?.unit || product.unit || "unit";
    const isBusy = addingKey === `${product.id}-${activeVariant?.id}`;

    return (
      <article key={product.id} className="product-card">
        <div className="product-card-img-wrap">
          {product.image_url ? (
            <img src={product.image_url} alt={lv(product, "name")} className="product-card-img" />
          ) : (
            <div className="product-card-placeholder" aria-hidden="true">
              {(lv(product, "name") || "G").slice(0, 1).toUpperCase()}
            </div>
          )}
        </div>

        <div className="product-cat">{product.category || t("common:products")}</div>
        <h3>{lv(product, "name")}</h3>
        {product.brand && <div className="muted-text">{product.brand}</div>}
        <p className="product-desc">{lv(product, "description") || t("storefront:qualityEssential")}</p>

        {activeVars.length > 0 && (
          <div className="variant-pill-row" role="group" aria-label={lv(product, "name")}>
            {activeVars.map((v) => (
              <button
                key={v.id}
                type="button"
                className={`variant-pill ${v.id === activeVariant?.id ? "is-selected" : ""}`}
                onClick={() =>
                  setSelectedVariants((prev) => ({ ...prev, [product.id]: v.id }))
                }
              >
                {v.variant_name}
              </button>
            ))}
          </div>
        )}

        <div className="product-price-row">
          <div>
            <strong className="product-price">{formatCurrency(price)}</strong>
            {mrp && Number(mrp) > price && (
              <span className="product-mrp">{formatCurrency(mrp)}</span>
            )}
            <div className="muted-text">{t("storefront:perUnit", { unit })}</div>
          </div>
          <span
            className={`badge ${
              stock === 0
                ? "badge-err"
                : stock <= Number(activeVariant?.low_stock_threshold ?? 5)
                ? "badge-warn"
                : "badge-ok"
            }`}
          >
            {stock === 0 ? t("common.outOfStock") : `${stock} ${t("common.inStock")}`}
          </span>
        </div>

        <div className="product-card-actions">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setDetailProduct(product);
              setDetailQty(1);
            }}
          >
            {t("storefront.viewDetails")}
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={stock === 0 || !activeVariant || isBusy}
            onClick={() => handleAddToCart(product, activeVariant, 1)}
          >
            {stock === 0 ? t("common.outOfStock") : isBusy ? t("common.loading") : t("common.addToCart")}
          </button>
        </div>
      </article>
    );
  }

  return (
    <div className="store-shell">
      <header className="store-header">
        <div className="store-brand">
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <strong>{t("common.storeName")}</strong>
            <span className="store-sub">{t("common.storeLocation")}</span>
          </div>
        </div>

        <div className="store-actions">
          <LanguageSwitcher compact />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setCartOpen(true)}
          >
            {t("common.cart")} ({cart?.item_count ?? cart?.total_items ?? 0})
          </button>

          {user ? (
            <>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigate("/notifications")}
                aria-label={`${t("common.notifications")} (${unreadNotifications})`}
              >
                {t("common.notifications")}{unreadNotifications > 0 ? ` (${unreadNotifications})` : ""}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={openMyOrders}
              >
                {t("common.myOrders")}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigate("/account")}
              >
                {t("common.account")}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigate("/support")}
              >
                {t("common:support")}
              </button>
              <span className="user-pill">{user.name}</span>
              {(user.role === "admin" || user.role === "staff") && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => navigate("/admin")}
                >
                  {t("common:adminPanel")}
                </button>
              )}
              <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>
                {t("common:logout")}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate("/login", { redirectTo: "/" })}
            >
              {t("common:signInRegister")}
            </button>
          )}
        </div>
      </header>

      <main className="store-main">
        {(() => {
          const heroSec = homepageData.sections.find((s) => s.section_key === "hero");
          if (homepageData.sections.length > 0 && !heroSec) return null;
          return (
            <section className="store-hero" aria-label={t("common:storeName")}>
              <div>
                <h1>{lv(heroSec, "heading") || t("common:storeName")}</h1>
                <p>
                  {lv(heroSec, "description") || t("storefront:heroSubtitle")}
                </p>
                {heroSec && (lv(heroSec, "primary_btn_text") || lv(heroSec, "secondary_btn_text")) && (
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.65rem" }}>
                    {lv(heroSec, "primary_btn_text") && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => {
                          if (heroSec.primary_btn_url?.startsWith("/")) navigate(heroSec.primary_btn_url);
                        }}
                      >
                        {lv(heroSec, "primary_btn_text")}
                      </button>
                    )}
                    {lv(heroSec, "secondary_btn_text") && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          if (heroSec.secondary_btn_url?.startsWith("/")) navigate(heroSec.secondary_btn_url);
                        }}
                      >
                        {lv(heroSec, "secondary_btn_text")}
                      </button>
                    )}
                  </div>
                )}
              </div>
              <div className="hero-highlights">
                <strong>{t("storefront:howOrderingWorks")}</strong>
                <span>{t("storefront:highlightDelivery")}</span>
                <span>{t("storefront:highlightPickup")}</span>
                <span>{t("storefront:highlightTiming")}</span>
                <span>{t("storefront:highlightPayment")}</span>
              </div>
            </section>
          );
        })()}

        {homepageData.banners.length > 0 && (
          <section style={{ display: "grid", gap: "0.75rem", marginBottom: "1rem" }} aria-label="Store Announcements and Banners">
            {homepageData.banners.map((b) => (
              <div
                key={b.id}
                className="panel"
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem", flexWrap: "wrap", background: "#f0fdf4", borderColor: "#86efac" }}
              >
                <div>
                  <strong>{b.title}</strong>
                  {b.description && <div className="muted-text">{b.description}</div>}
                </div>
                {b.button_text && b.button_url && (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => {
                      if (b.button_url.startsWith("/")) navigate(b.button_url);
                    }}
                  >
                    {b.button_text}
                  </button>
                )}
              </div>
            ))}
          </section>
        )}

        {feedback && (
          <div className="alert alert-success" role="status">
            {feedback}
          </div>
        )}
        {feedbackError && (
          <div className="alert alert-error" role="alert">
            {feedbackError}
          </div>
        )}

        {/* Category Strip */}
        <div className="store-cat-strip" role="navigation" aria-label={t("common:categories")}>
          <button
            type="button"
            className={`cat-chip ${selectedCategory === "" ? "is-active" : ""}`}
            onClick={() => {
              setSelectedCategory("");
              setPage(1);
            }}
          >
            {t("storefront:allCategories")}
          </button>
          {categories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              className={`cat-chip ${selectedCategory === cat.name ? "is-active" : ""}`}
              onClick={() => {
                setSelectedCategory(cat.name);
                setPage(1);
              }}
            >
              {lv(cat, "name")}
            </button>
          ))}
        </div>

        {/* Search & Sort Controls */}
        <div className="store-controls">
          <input
            type="search"
            className="form-control"
            placeholder={t("storefront:searchPlaceholder")}
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            aria-label={t("storefront:searchPlaceholder")}
          />
          <select
            className="form-control"
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value);
              setPage(1);
            }}
            aria-label={t("storefront:sortNewest")}
          >
            <option value="newest">{t("storefront:sortNewest")}</option>
            <option value="price_low">{t("storefront:sortPriceLow")}</option>
            <option value="price_high">{t("storefront:sortPriceHigh")}</option>
            <option value="name">{t("storefront:sortName")}</option>
          </select>
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {/* Dynamic Configured Homepage Sections (in display_order) */}
        {homepageData.sections
          .filter((sec) => sec.section_key !== "hero")
          .map((sec) => {
            if (sec.section_key === "featured_categories") {
              const chosenCats =
                Array.isArray(sec.selected_ids) && sec.selected_ids.length > 0
                  ? categories.filter((c) => sec.selected_ids.includes(c.id))
                  : categories;
              if (chosenCats.length === 0) return null;
              return (
                <section key={sec.section_key} aria-label={lv(sec, "heading") || t("storefront:shopByCategory")} style={{ marginBottom: 20 }}>
                  <div className="store-section-head">
                    <h2>{lv(sec, "heading") || t("storefront:shopByCategory")}</h2>
                    {lv(sec, "description") && <span className="muted-text">{lv(sec, "description")}</span>}
                  </div>
                  <div className="store-cat-strip">
                    {chosenCats.map((cat) => (
                      <button
                        key={cat.id}
                        type="button"
                        className={`cat-chip ${selectedCategory === cat.name ? "is-active" : ""}`}
                        onClick={() => {
                          setSelectedCategory(cat.name);
                          setPage(1);
                        }}
                      >
                        {lv(cat, "name")}
                      </button>
                    ))}
                  </div>
                </section>
              );
            }
            if (sec.section_key === "featured_products") {
              const chosenProds =
                Array.isArray(sec.selected_ids) && sec.selected_ids.length > 0
                  ? products.filter((p) => sec.selected_ids.includes(p.id))
                  : featuredProducts;
              if (chosenProds.length === 0) return null;
              return (
                <section key={sec.section_key} aria-label={lv(sec, "heading") || t("storefront:featuredProducts")} style={{ marginBottom: 24 }}>
                  <div className="store-section-head">
                    <h2>{lv(sec, "heading") || t("storefront:featuredProducts")}</h2>
                    {lv(sec, "description") && <span className="muted-text">{lv(sec, "description")}</span>}
                  </div>
                  <div className="product-grid">{chosenProds.map(renderProductCard)}</div>
                </section>
              );
            }
            return (
              <section key={sec.section_key} className="panel" style={{ marginBottom: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
                  <div>
                    <h2 style={{ margin: "0 0 0.25rem", fontSize: "1.1rem" }}>{lv(sec, "heading")}</h2>
                    {lv(sec, "description") && <p className="muted-text" style={{ margin: 0 }}>{lv(sec, "description")}</p>}
                  </div>
                  {(lv(sec, "primary_btn_text") || lv(sec, "secondary_btn_text")) && (
                    <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                      {lv(sec, "primary_btn_text") && sec.primary_btn_url && (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => {
                            if (sec.primary_btn_url.startsWith("/")) navigate(sec.primary_btn_url);
                          }}
                        >
                          {lv(sec, "primary_btn_text")}
                        </button>
                      )}
                      {lv(sec, "secondary_btn_text") && sec.secondary_btn_url && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            if (sec.secondary_btn_url.startsWith("/")) navigate(sec.secondary_btn_url);
                          }}
                        >
                          {lv(sec, "secondary_btn_text")}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </section>
            );
          })}

        {/* Full Catalogue */}
        <section aria-label={t("storefront:allProducts")}>
          <div className="store-section-head">
            <h2>{selectedCategory ? (lv(categories.find((c) => c.name === selectedCategory), "name") || selectedCategory) : t("storefront:allProducts")}</h2>
            <span className="muted-text">{t("storefront:productCount", { count: products.length })}</span>
          </div>

          {loading ? (
            <div className="state-box">{t("storefront:loadingCatalog")}</div>
          ) : pagedProducts.length === 0 ? (
            <div className="state-box">
              {t("storefront:noMatchingProducts")}
            </div>
          ) : (
            <>
              <div className="product-grid">{pagedProducts.map(renderProductCard)}</div>
              {totalPages > 1 && (
                <div className="pagination-row">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    {t("common:previous")}
                  </button>
                  <span>
                    {t("common:pageOf", { page, total: totalPages })}
                  </span>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    {t("common:next")}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </main>

      <footer className="store-footer">
        <strong>{t("common:storeName")}</strong> · {t("common:storeLocation")} ·{" "}
        {t("storefront:footerSummary")}
      </footer>

      {/* Product Details Modal */}
      {detailProduct && (
        <div
          className="store-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={lv(detailProduct, "name")}
        >
          <div className="store-modal">
            <div className="drawer-head">
              <h2>{lv(detailProduct, "name")}</h2>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setDetailProduct(null)}
              >
                {t("common:close")}
              </button>
            </div>
            {(() => {
              const activeVars = (detailProduct.variants || []).filter((v) => v.is_active);
              const chosenId = selectedVariants[detailProduct.id] || activeVars[0]?.id;
              const activeVar = activeVars.find((v) => v.id === chosenId) || activeVars[0];
              const maxStock = activeVar ? Number(activeVar.stock || 0) : 0;

              return (
                <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 12 }}>
                  {detailProduct.image_url && (
                    <img
                      src={detailProduct.image_url}
                      alt={lv(detailProduct, "name")}
                      style={{ maxHeight: 220, objectFit: "contain", borderRadius: 8 }}
                    />
                  )}
                  <div className="muted-text">
                    {t("storefront:categoryLabel")}: {detailProduct.category}
                    {detailProduct.brand ? ` · ${t("storefront:brandLabel")}: ${detailProduct.brand}` : ""}
                  </div>
                  <p>{lv(detailProduct, "description") || t("storefront:availableAtStore")}</p>

                  <div>
                    <strong>{t("storefront:selectPackageSize")}</strong>
                    <div className="variant-pill-row" style={{ marginTop: 8 }}>
                      {activeVars.map((v) => (
                        <button
                          key={v.id}
                          type="button"
                          className={`variant-pill ${v.id === activeVar?.id ? "is-selected" : ""}`}
                          onClick={() => {
                            setSelectedVariants((prev) => ({
                              ...prev,
                              [detailProduct.id]: v.id,
                            }));
                            setDetailQty(1);
                          }}
                        >
                          {v.variant_name} — {formatCurrency(v.price)}
                        </button>
                      ))}
                    </div>
                  </div>

                  {activeVar && (
                    <div className="pos-totals-box">
                      <div className="pos-total-row">
                        <span>{t("storefront:sellingPrice", { unit: activeVar.unit })}</span>
                        <strong>{formatCurrency(activeVar.price)}</strong>
                      </div>
                      {activeVar.mrp && Number(activeVar.mrp) > Number(activeVar.price) && (
                        <div className="pos-total-row">
                          <span>{t("storefront:mrpLabel")}</span>
                          <span className="product-mrp">{formatCurrency(activeVar.mrp)}</span>
                        </div>
                      )}
                      <div className="pos-total-row">
                        <span>{t("storefront:availableStock")}</span>
                        <span>{t("storefront:unitsAvailable", { count: maxStock })}</span>
                      </div>
                    </div>
                  )}

                  {maxStock > 0 && (
                    <div className="btn-row" style={{ alignItems: "center" }}>
                      <label htmlFor="detail-qty">{t("storefront:quantityLabel")}</label>
                      <input
                        id="detail-qty"
                        type="number"
                        min={1}
                        max={maxStock}
                        value={detailQty}
                        onChange={(e) => {
                          const val = Number.parseInt(e.target.value, 10);
                          if (!Number.isNaN(val)) {
                            setDetailQty(Math.max(1, Math.min(maxStock, val)));
                          }
                        }}
                        className="pos-qty-input"
                      />
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={async () => {
                          await handleAddToCart(detailProduct, activeVar, detailQty);
                          setDetailProduct(null);
                        }}
                      >
                        {t("storefront:addQtyToCart", { qty: detailQty })}
                      </button>
                    </div>
                  )}
                </div>
              );
            })()}
          </div>
        </div>
      )}

      {/* Cart & Checkout Drawer */}
      <CartCheckoutDrawer
        isOpen={cartOpen}
        onClose={() => setCartOpen(false)}
        cart={cart}
        onCartUpdated={(nextCart) => setCart(nextCart)}
        onOrderPlaced={() => {
          loadCart();
          loadCatalog();
        }}
        onOpenMyOrders={openMyOrders}
        user={user}
        navigate={navigate}
      />

      {storeSettings && (
        <footer className="panel" style={{ margin: "1.5rem auto 1rem", maxWidth: 1200, fontSize: "0.88rem" }}>
          <div style={{ display: "grid", gap: "1rem", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))" }}>
            <div>
              <strong>{storeSettings.business_name || t("common:storeName")}</strong>
              <div className="muted-text">
                {storeSettings.address || "Medak, Telangana"} – {storeSettings.postal_code || "502110"}
              </div>
              {storeSettings.contact_phone && <div>{t("common:phone")}: {storeSettings.contact_phone}</div>}
              {storeSettings.support_email && <div>{t("common:email")}: {storeSettings.support_email}</div>}
            </div>
            <div>
              <strong>{t("storefront:fulfillmentDelivery")}</strong>
              <div className="muted-text">{storeSettings.delivery_timing_notice}</div>
              {storeSettings.delivery_info_notice && (
                <div className="muted-text">{storeSettings.delivery_info_notice}</div>
              )}
            </div>
            {storeSettings.hours_configured && storeSettings.operating_hours && (
              <div>
                <strong>{t("storefront:storeHours", { tz: storeSettings.timezone || "Asia/Kolkata" })}</strong>
                <div className="muted-text">
                  {Object.entries(storeSettings.operating_hours)
                    .filter(([, h]) => h && h.is_open)
                    .map(([day, h]) => `${day.slice(0, 3)}: ${h.open}–${h.close}`)
                    .join(" · ") || t("storefront:seeStoreHours")}
                </div>
              </div>
            )}
            <div>
              <strong>{t("storefront:quickLinks")}</strong>
              <div style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", marginTop: "0.35rem" }}>
                {[
                  ["/about", t("storefront:aboutUs")],
                  ["/contact", t("storefront:contactUs")],
                  ["/faq", t("storefront:faq")],
                  ["/delivery-policy", t("storefront:deliveryPolicy")],
                  ["/return-policy", t("storefront:returnPolicy")],
                  ["/cancellation-policy", t("storefront:cancellationPolicy")],
                  ["/privacy-policy", t("storefront:privacyPolicy")],
                  ["/terms", t("storefront:terms")],
                ].map(([path, label]) => (
                  <button
                    key={path}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate(path)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </footer>
      )}
    </div>
  );
}
