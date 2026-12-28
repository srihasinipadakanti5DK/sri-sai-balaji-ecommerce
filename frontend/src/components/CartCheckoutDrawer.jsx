import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";
import { startRazorpayPaymentForOrder } from "../utils/razorpay";

function parseAddressSnapshot(raw) {
  if (!raw) return null;
  if (typeof raw === "object") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export default function CartCheckoutDrawer({
  isOpen,
  onClose,
  cart,
  onCartUpdated,
  onOrderPlaced,
  onOpenMyOrders,
  user,
  navigate,
}) {
  const { t, lv, formatCurrency } = useLanguage();
  const [busyId, setBusyId] = useState(null);
  const [cartError, setCartError] = useState("");
  const [addresses, setAddresses] = useState([]);
  const [selectedAddressId, setSelectedAddressId] = useState(null);
  const [fulfillmentType, setFulfillmentType] = useState("home_delivery");
  const [paymentMethod, setPaymentMethod] = useState("COD");

  // Add / Edit address form
  const [showAddressForm, setShowAddressForm] = useState(false);
  const [editingAddressId, setEditingAddressId] = useState(null);
  const [addrFullName, setAddrFullName] = useState("");
  const [addrPhone, setAddrPhone] = useState("");
  const [addrLine1, setAddrLine1] = useState("");
  const [addrLine2, setAddrLine2] = useState("");
  const [addrCity, setAddrCity] = useState("Medak");
  const [addrState, setAddrState] = useState("Telangana");
  const [addrPostalCode, setAddrPostalCode] = useState("502110");
  const [addrDefault, setAddrDefault] = useState(true);
  const [savingAddr, setSavingAddr] = useState(false);

  const [placingOrder, setPlacingOrder] = useState(false);
  const [payingOrder, setPayingOrder] = useState(false);
  const [placedOrder, setPlacedOrder] = useState(null);
  const [paymentError, setPaymentError] = useState("");
  const [availableDiscounts, setAvailableDiscounts] = useState([]);
  const [selectedDiscountId, setSelectedDiscountId] = useState("");
  const [promoCode, setPromoCode] = useState("");
  const [loyaltyInfo, setLoyaltyInfo] = useState({ balance: 0, settings: null });
  const [redeemPoints, setRedeemPoints] = useState("0");
  const [discountPreview, setDiscountPreview] = useState({ total_discount: 0 });
  const [serviceAreas, setServiceAreas] = useState([]);
  const [storeSettings, setStoreSettings] = useState(null);
  const [loadingQuote, setLoadingQuote] = useState(false);
  const [deliveryQuote, setDeliveryQuote] = useState({
    serviceable: true,
    delivery_charge: 0,
    estimated_total: 0,
    message: "",
  });

  const loadDeliveryAreas = useCallback(async () => {
    try {
      const res = await apiRequest("/api/delivery-areas", { auth: false });
      setServiceAreas(res.delivery_areas || []);
    } catch {
      // Non-blocking; backend checkout enforces serviceability
    }
  }, []);

  const loadAddresses = useCallback(async () => {
    if (!user) return;
    try {
      const res = await apiRequest("/api/addresses");
      const list = res.addresses || [];
      setAddresses(list);
      if (list.length > 0) {
        const def = list.find((a) => a.is_default) || list[0];
        setSelectedAddressId((prev) =>
          prev && list.some((a) => a.id === prev) ? prev : def.id
        );
      } else {
        setSelectedAddressId(null);
      }
    } catch {
      // Handled when placing order or by AuthContext on 401
    }
  }, [user]);

  useEffect(() => {
    if (isOpen) {
      loadDeliveryAreas();
      apiRequest("/api/store/settings/public", { auth: false })
        .then((r) => {
          const cfg = r.settings || null;
          setStoreSettings(cfg);
          if (cfg) {
            if (cfg.home_delivery_enabled === false && cfg.store_pickup_enabled !== false) {
              setFulfillmentType("store_pickup");
            } else if (cfg.store_pickup_enabled === false && cfg.home_delivery_enabled !== false) {
              setFulfillmentType("home_delivery");
            }
            if (cfg.cod_enabled === false && cfg.razorpay_enabled !== false) {
              setPaymentMethod("RAZORPAY");
            } else if (cfg.razorpay_enabled === false && cfg.cod_enabled !== false) {
              setPaymentMethod("COD");
            }
          }
        })
        .catch(() => {});
    }
    if (isOpen && user) {
      loadAddresses();
      apiRequest("/api/discounts/available").then((r) => setAvailableDiscounts(r.discounts || [])).catch(() => {});
      apiRequest("/api/loyalty/me").then((r) => setLoyaltyInfo({ balance: r.balance || 0, settings: r.settings || null })).catch(() => {});
      setCartError("");
      setPaymentError("");
    }
  }, [isOpen, user, loadAddresses, loadDeliveryAreas]);

  useEffect(() => {
    if (!isOpen || !user) return;
    let active = true;
    async function fetchQuote() {
      setLoadingQuote(true);
      try {
        const params = new URLSearchParams();
        params.set("fulfillment_type", fulfillmentType);
        if (fulfillmentType === "home_delivery" && selectedAddressId) {
          params.set("address_id", String(selectedAddressId));
        }
        const res = await apiRequest(`/api/cart/delivery-quote?${params.toString()}`);
        if (active) {
          setDeliveryQuote(res);
        }
      } catch (err) {
        if (active) {
          setDeliveryQuote({
            serviceable: fulfillmentType === "store_pickup",
            delivery_charge: 0,
            estimated_total: Number(cart?.subtotal || 0),
            message: err.message || "Unable to verify delivery availability.",
          });
        }
      } finally {
        if (active) {
          setLoadingQuote(false);
        }
      }
    }
    fetchQuote();
    return () => {
      active = false;
    };
  }, [isOpen, user, fulfillmentType, selectedAddressId, cart?.subtotal]);

  if (!isOpen) return null;

  const items = cart?.items || [];
  const subtotal = Number(cart?.subtotal || 0);
  const backendDeliveryCharge =
    items.length === 0 ? 0 : Number(deliveryQuote?.delivery_charge || 0);
  const estimatedTotal =
    items.length === 0 ? 0 : Number(deliveryQuote?.estimated_total ?? subtotal);

  async function handleUpdateQty(cartItemId, newQty) {
    if (newQty < 1) return;
    setBusyId(cartItemId);
    setCartError("");
    try {
      const res = await apiRequest(`/api/cart/items/${cartItemId}`, {
        method: "PUT",
        body: { quantity: newQty },
      });
      onCartUpdated(res);
    } catch (err) {
      setCartError(err.message || "Could not update item quantity.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleRemoveItem(cartItemId) {
    setBusyId(cartItemId);
    setCartError("");
    try {
      const res = await apiRequest(`/api/cart/items/${cartItemId}`, {
        method: "DELETE",
      });
      onCartUpdated(res);
    } catch (err) {
      setCartError(err.message || "Could not remove item.");
    } finally {
      setBusyId(null);
    }
  }

  function openNewAddressForm() {
    setEditingAddressId(null);
    setAddrFullName(user?.name || "");
    setAddrPhone(user?.phone || "");
    setAddrLine1("");
    setAddrLine2("");
    setAddrCity("Medak");
    setAddrState("Telangana");
    setAddrPostalCode("502110");
    setAddrDefault(addresses.length === 0);
    setShowAddressForm(true);
  }

  function openEditAddressForm(addr) {
    setEditingAddressId(addr.id);
    setAddrFullName(addr.full_name || "");
    setAddrPhone(addr.phone || "");
    setAddrLine1(addr.line1 || "");
    setAddrLine2(addr.line2 || "");
    setAddrCity(addr.city || "Medak");
    setAddrState(addr.state || "Telangana");
    setAddrPostalCode(addr.postal_code || "502110");
    setAddrDefault(Boolean(addr.is_default));
    setShowAddressForm(true);
  }

  async function handleSaveAddress(e) {
    e.preventDefault();
    setSavingAddr(true);
    setCartError("");
    const payload = {
      full_name: addrFullName.trim(),
      phone: addrPhone.trim(),
      line1: addrLine1.trim(),
      line2: addrLine2.trim() || null,
      city: addrCity.trim(),
      state: addrState.trim(),
      postal_code: addrPostalCode.trim(),
      country: "India",
      is_default: addrDefault,
    };
    try {
      const path = editingAddressId
        ? `/api/addresses/${editingAddressId}`
        : "/api/addresses";
      const method = editingAddressId ? "PUT" : "POST";
      const res = await apiRequest(path, { method, body: payload });
      setShowAddressForm(false);
      await loadAddresses();
      if (res.address?.id) {
        setSelectedAddressId(res.address.id);
      }
    } catch (err) {
      setCartError(err.message || "Could not save address.");
    } finally {
      setSavingAddr(false);
    }
  }

  async function launchRazorpayForOrder(orderObj) {
    setPayingOrder(true);
    setPaymentError("");
    try {
      await startRazorpayPaymentForOrder({
        order: orderObj,
        user,
        apiRequest,
        onVerified: (verifiedOrder) => {
          setPlacedOrder(verifiedOrder);
          setPaymentError("");
          setPayingOrder(false);
        },
        onFailed: (msg, updatedOrder) => {
          if (updatedOrder) {
            setPlacedOrder(updatedOrder);
          }
          setPaymentError(msg);
          setPayingOrder(false);
        },
      });
    } catch (err) {
      setPaymentError(err.message || "Unable to open Razorpay checkout.");
      setPayingOrder(false);
    }
  }

  async function handleCheckout(e) {
    e.preventDefault();
    if (items.length === 0 || placingOrder) return;
    if (fulfillmentType === "home_delivery" && !selectedAddressId) {
      setCartError("Please select or add a delivery address for Home Delivery.");
      return;
    }

    setPlacingOrder(true);
    setCartError("");
    setPaymentError("");
    setPlacedOrder(null);
    try {
      const res = await apiRequest("/api/orders/checkout", {
        method: "POST",
        body: {
          address_id: fulfillmentType === "home_delivery" ? selectedAddressId : null,
          payment_method: paymentMethod,
          fulfillment_type: fulfillmentType,
          discount_id: selectedDiscountId ? Number(selectedDiscountId) : null,
          discount_code: promoCode.trim() || null,
          redeem_points: Number(redeemPoints || 0),
        },
      });
      const createdOrder = res.order;
      setPlacedOrder(createdOrder);
      setSelectedDiscountId("");
      setPromoCode("");
      setRedeemPoints("0");
      setDiscountPreview({ total_discount: 0 });
      onOrderPlaced(createdOrder);

      if (createdOrder.payment_method === "RAZORPAY") {
        await launchRazorpayForOrder(createdOrder);
      }
    } catch (err) {
      setCartError(err.message || "Unable to complete checkout.");
    } finally {
      setPlacingOrder(false);
    }
  }

  const confirmedAddress = parseAddressSnapshot(placedOrder?.address_snapshot);

  return (
    <div
      className="store-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={t("cart_checkout:cartAndCheckout")}
    >
      <div className="store-drawer">
        <div className="drawer-head">
          <h2>{t("cart_checkout:cartAndCheckout")}</h2>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            {t("common:close")}
          </button>
        </div>

        {cartError && (
          <div className="alert alert-error" role="alert">
            {cartError}
          </div>
        )}
        {paymentError && (
          <div className="alert alert-warning" role="alert">
            {paymentError}
          </div>
        )}

        {placedOrder && (
          <div className="confirm-box" role="status" aria-live="polite">
            <div className="panel-head">
              <strong>
                {placedOrder.payment_method === "RAZORPAY" &&
                placedOrder.payment_status !== "paid"
                  ? t("cart_checkout:orderCreatedPayment", { status: placedOrder.payment_status })
                  : t("cart_checkout:orderConfirmed")}
              </strong>
              <span className="badge badge-ok">{placedOrder.order_number}</span>
            </div>

            <div className="muted-text">{t("cart_checkout:placedAt", { date: placedOrder.created_at })}</div>
            <div>
              <strong>{t("cart_checkout:fulfillment")}:</strong>{" "}
              {placedOrder.fulfillment_type === "store_pickup"
                ? t("cart_checkout:pickupAddress")
                : t("cart_checkout:homeDelivery")}
            </div>
            {placedOrder.fulfillment_type !== "store_pickup" && confirmedAddress && (
              <div className="muted-text">
                Deliver to: {confirmedAddress.full_name} ({confirmedAddress.phone}),{" "}
                {confirmedAddress.line1}
                {confirmedAddress.line2 ? `, ${confirmedAddress.line2}` : ""},{" "}
                {confirmedAddress.city}, {confirmedAddress.state} – {confirmedAddress.postal_code}
              </div>
            )}

            <div className="sub-list">
              {(placedOrder.items || []).map((it) => (
                <div key={it.id} className="pos-total-row">
                  <span>
                    {it.product_name} ({it.variant_label || "Standard"}) × {it.quantity}
                  </span>
                  <span>{formatCurrency(it.line_total)}</span>
                </div>
              ))}
            </div>

            <div className="pos-totals-box">
              <div className="pos-total-row">
                <span>{t("cart_checkout:subtotal")}</span>
                <span>{formatCurrency(placedOrder.subtotal)}</span>
              </div>
              <div className="pos-total-row">
                <span>{t("common:deliveryCharge")}</span>
                <span>
                  {Number(placedOrder.delivery_charge) === 0
                    ? t("common:freeDelivery")
                    : formatCurrency(placedOrder.delivery_charge)}
                </span>
              </div>
              <div className="pos-total-row pos-grand-total">
                <span>{t("cart_checkout:payableTotal")}</span>
                <strong>{formatCurrency(placedOrder.total)}</strong>
              </div>
            </div>

            <div>
              <strong>Payment:</strong> {placedOrder.payment_method} · Status:{" "}
              <strong>{placedOrder.payment_status}</strong>
            </div>

            {placedOrder.payment_method === "COD" ? (
              <p className="muted-text">
                Cash will be collected upon{" "}
                {placedOrder.fulfillment_type === "store_pickup" ? "store pickup" : "delivery"}.
              </p>
            ) : (
              ["pending", "failed"].includes(placedOrder.payment_status) &&
              placedOrder.order_status !== "cancelled" && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={payingOrder}
                  onClick={() => launchRazorpayForOrder(placedOrder)}
                >
                  {payingOrder ? "Opening Razorpay..." : "Retry / Complete Razorpay Payment"}
                </button>
              )
            )}

            <p className="muted-text">
              Sri Sai Balaji will confirm your{" "}
              {placedOrder.fulfillment_type === "store_pickup" ? "pickup" : "delivery"} timing
              after reviewing the order.
            </p>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                onClose();
                if (onOpenMyOrders) onOpenMyOrders();
              }}
            >
              {t("cart_checkout:viewInMyOrders")}
            </button>
          </div>
        )}

        {!user ? (
          <div className="empty-state">
            <p>{t("cart_checkout:signInForCart")}</p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                onClose();
                navigate("/login", { redirectTo: "/" });
              }}
            >
              {t("common:signInRegister")}
            </button>
          </div>
        ) : items.length === 0 ? (
          !placedOrder && (
            <div className="empty-state">
              {t("cart_checkout:emptyCart")}
            </div>
          )
        ) : (
          <>
            <div className="cart-items-list">
              {items.map((item) => (
                <div key={item.cart_item_id} className="cart-item-card">
                  <div className="cart-item-top">
                    <div>
                      <strong>{lv(item, "name")}</strong>
                      <div className="muted-text">
                        {item.variant_name || "Standard"} · {item.unit || "unit"} ·{" "}
                        {formatCurrency(item.price)} {t("cart_checkout:each")}
                      </div>
                      <div className="muted-text">{t("cart_checkout:availableStock", { count: item.stock })}</div>
                    </div>
                    <strong>{formatCurrency(item.line_total)}</strong>
                  </div>

                  <div className="cart-item-controls">
                    <div className="pos-qty-box">
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={item.quantity <= 1 || busyId === item.cart_item_id}
                        onClick={() => handleUpdateQty(item.cart_item_id, item.quantity - 1)}
                        aria-label={`Decrease quantity for ${lv(item, "name")}`}
                      >
                        −
                      </button>
                      <span className="pos-qty-input">{item.quantity}</span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={item.quantity >= item.stock || busyId === item.cart_item_id}
                        onClick={() => handleUpdateQty(item.cart_item_id, item.quantity + 1)}
                        aria-label={`Increase quantity for ${lv(item, "name")}`}
                      >
                        +
                      </button>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busyId === item.cart_item_id}
                      onClick={() => handleRemoveItem(item.cart_item_id)}
                    >
                      {t("cart_checkout:remove")}
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <form onSubmit={handleCheckout} className="checkout-box">
              <h3>{t("cart_checkout:fulfillmentAndCheckout")}</h3>

              {storeSettings && storeSettings.allow_new_orders === false && (
                <div className="alert-banner alert-error" role="alert">
                  {t("cart_checkout:storePausedOrders")}
                </div>
              )}

              <div className="tab-bar" role="group" aria-label={t("cart_checkout:fulfillmentMethod")}>
                {(!storeSettings || storeSettings.home_delivery_enabled !== false) && (
                  <button
                    type="button"
                    className={`tab-btn ${fulfillmentType === "home_delivery" ? "is-active" : ""}`}
                    onClick={() => setFulfillmentType("home_delivery")}
                  >
                    {t("cart_checkout:homeDelivery")}
                  </button>
                )}
                {(!storeSettings || storeSettings.store_pickup_enabled !== false) && (
                  <button
                    type="button"
                    className={`tab-btn ${fulfillmentType === "store_pickup" ? "is-active" : ""}`}
                    onClick={() => setFulfillmentType("store_pickup")}
                  >
                    {t("cart_checkout:storePickup")}
                  </button>
                )}
              </div>

              {fulfillmentType === "store_pickup" ? (
                <div className="fulfillment-box">
                  <strong>Pickup at {storeSettings?.business_name || "Sri Sai Balaji Kirana & General Stores"}</strong>
                  <p className="muted-text">
                    {storeSettings?.pickup_instructions || "Medak, Telangana – 502110. No delivery address required. Store will confirm when your order is ready for pickup."}
                  </p>
                </div>
              ) : (
                <div className="fulfillment-box">
                  <div className="panel-head">
                    <strong>Delivery Address</strong>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={openNewAddressForm}
                    >
                      + Add Address
                    </button>
                  </div>
                  <p className="muted-text">
                    Home delivery is available in Medak and configured nearby villages (subject to
                    store confirmation). Store confirms delivery timing after order review.
                  </p>

                  {addresses.length === 0 ? (
                    <p className="muted-text">No saved addresses yet. Add a delivery address above.</p>
                  ) : (
                    <div className="sub-list">
                      {addresses.map((addr) => (
                        <label
                          key={addr.id}
                          className={`address-option ${selectedAddressId === addr.id ? "is-selected" : ""}`}
                        >
                          <input
                            type="radio"
                            name="delivery_address"
                            checked={selectedAddressId === addr.id}
                            onChange={() => setSelectedAddressId(addr.id)}
                          />
                          <div style={{ flex: 1 }}>
                            <strong>{addr.full_name}</strong> ({addr.phone})
                            <div className="muted-text">
                              {addr.line1}
                              {addr.line2 ? `, ${addr.line2}` : ""}, {addr.city}, {addr.state} –{" "}
                              {addr.postal_code}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={(ev) => {
                              ev.preventDefault();
                              openEditAddressForm(addr);
                            }}
                          >
                            Edit
                          </button>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {showAddressForm && fulfillmentType === "home_delivery" && (
                <div className="confirm-box">
                  <strong>{editingAddressId ? "Edit Address" : "New Delivery Address"}</strong>
                  {serviceAreas.length > 0 && (
                    <select
                      className="form-control"
                      defaultValue=""
                      aria-label="Select serviceable locality or village"
                      onChange={(e) => {
                        const chosen = serviceAreas.find(
                          (a) => String(a.id) === e.target.value
                        );
                        if (chosen) {
                          setAddrLine2(chosen.area_name);
                          setAddrCity(chosen.city);
                          setAddrPostalCode(chosen.postal_code);
                        }
                      }}
                    >
                      <option value="">{t("cart_checkout:quickFillArea")}</option>
                      {serviceAreas.map((a) => (
                        <option key={a.id} value={a.id}>
                          {lv(a, "area_name")} ({a.postal_code}) — {formatCurrency(a.delivery_charge)}
                        </option>
                      ))}
                    </select>
                  )}
                  <input
                    type="text"
                    required
                    placeholder="Full Name"
                    className="form-control"
                    value={addrFullName}
                    onChange={(e) => setAddrFullName(e.target.value)}
                  />
                  <input
                    type="tel"
                    required
                    placeholder="Phone Number"
                    className="form-control"
                    value={addrPhone}
                    onChange={(e) => setAddrPhone(e.target.value)}
                  />
                  <input
                    type="text"
                    required
                    placeholder="House / Street / Locality"
                    className="form-control"
                    value={addrLine1}
                    onChange={(e) => setAddrLine1(e.target.value)}
                  />
                  <input
                    type="text"
                    placeholder="Landmark / Village (Optional)"
                    className="form-control"
                    value={addrLine2}
                    onChange={(e) => setAddrLine2(e.target.value)}
                  />
                  <div className="pos-filters">
                    <input
                      type="text"
                      required
                      placeholder="City / Town"
                      className="form-control"
                      value={addrCity}
                      onChange={(e) => setAddrCity(e.target.value)}
                    />
                    <input
                      type="text"
                      required
                      placeholder="PIN Code"
                      className="form-control"
                      value={addrPostalCode}
                      onChange={(e) => setAddrPostalCode(e.target.value)}
                    />
                  </div>
                  <input
                    type="text"
                    required
                    placeholder="State"
                    className="form-control"
                    value={addrState}
                    onChange={(e) => setAddrState(e.target.value)}
                  />
                  <label>
                    <input
                      type="checkbox"
                      checked={addrDefault}
                      onChange={(e) => setAddrDefault(e.target.checked)}
                    />{" "}
                    Set as default address
                  </label>
                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={savingAddr}
                      onClick={handleSaveAddress}
                    >
                      {savingAddr ? "Saving..." : "Save Address"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setShowAddressForm(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              <div className="form-group">
                <label className="form-label">{t("cart_checkout:paymentMethod")}</label>
                <div className="pos-payment-methods">
                  {(!storeSettings || storeSettings.cod_enabled !== false) && (
                    <button
                      type="button"
                      className={`pos-pay-btn ${paymentMethod === "COD" ? "is-selected" : ""}`}
                      onClick={() => setPaymentMethod("COD")}
                    >
                      {t("cart_checkout:cod")}
                    </button>
                  )}
                  {(!storeSettings || storeSettings.razorpay_enabled !== false) && (
                    <button
                      type="button"
                      className={`pos-pay-btn ${paymentMethod === "RAZORPAY" ? "is-selected" : ""}`}
                      onClick={() => setPaymentMethod("RAZORPAY")}
                    >
                      {t("cart_checkout:onlinePayment")}
                    </button>
                  )}
                </div>
                {storeSettings?.delivery_timing_notice && (
                  <p className="muted-text" style={{ marginTop: "0.4rem", fontSize: "0.84rem" }}>
                    {storeSettings.delivery_timing_notice}
                  </p>
                )}
              </div>

              <div className="form-group">
                <label className="form-label">{t("cart_checkout:offersAndLoyalty")}</label>
                <div className="pos-filters">
                  <select
                    className="form-control"
                    value={selectedDiscountId}
                    onChange={(e) => setSelectedDiscountId(e.target.value)}
                    aria-label={t("cart_checkout:offersAndLoyalty")}
                  >
                    <option value="">{t("cart_checkout:noOfferSelected")}</option>
                    {availableDiscounts.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.discount_type === "percentage" ? `${d.discount_value}%` : formatCurrency(d.discount_value)})
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    className="form-control"
                    placeholder={t("cart_checkout:promoCodePlaceholder")}
                    value={promoCode}
                    onChange={(e) => setPromoCode(e.target.value)}
                  />
                </div>
                {loyaltyInfo.settings?.redemption_enabled && loyaltyInfo.balance > 0 && (
                  <div className="pos-filters" style={{ marginTop: 8 }}>
                    <input
                      type="number"
                      min={0}
                      max={loyaltyInfo.balance}
                      className="form-control"
                      placeholder={`${t("cart_checkout:loyaltyPoints")} (${loyaltyInfo.balance})`}
                      value={redeemPoints}
                      onChange={(e) => setRedeemPoints(e.target.value)}
                    />
                  </div>
                )}
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ marginTop: 6 }}
                  onClick={async () => {
                    setCartError("");
                    try {
                      const prev = await apiRequest("/api/cart/apply-discount", {
                        method: "POST",
                        body: {
                          discount_id: selectedDiscountId ? Number(selectedDiscountId) : null,
                          discount_code: promoCode.trim() || null,
                          redeem_points: Number(redeemPoints || 0),
                        },
                      });
                      setDiscountPreview(prev);
                    } catch (err) {
                      setDiscountPreview({ total_discount: 0 });
                      setCartError(err.message || "Could not apply discount.");
                    }
                  }}
                >
                  {t("cart_checkout:applyOfferPoints")}
                </button>
              </div>

              <div className="pos-totals-box">
                <div className="pos-total-row">
                  <span>{t("cart_checkout:subtotal")}</span>
                  <span>{formatCurrency(subtotal)}</span>
                </div>
                {Number(discountPreview.total_discount) > 0 && (
                  <div className="pos-total-row">
                    <span>{t("common:discount")}</span>
                    <strong>−{formatCurrency(discountPreview.total_discount)}</strong>
                  </div>
                )}
                {fulfillmentType !== "store_pickup" && (
                  <div className="pos-total-row">
                    <span>{t("cart_checkout:deliveryChargeBackend")}</span>
                    <span>
                      {backendDeliveryCharge === 0 ? t("common:freeDelivery") : formatCurrency(backendDeliveryCharge)}
                    </span>
                  </div>
                )}
                <div className="pos-total-row pos-grand-total">
                  <span>{t("cart_checkout:payableTotal")}</span>
                  <strong>
                    {formatCurrency(
                      Math.max(0, estimatedTotal - Number(discountPreview.total_discount || 0))
                    )}
                  </strong>
                </div>
                {loadingQuote ? (
                  <div className="muted-text">{t("cart_checkout:checkingDelivery")}</div>
                ) : (
                  deliveryQuote?.message && (
                    <div
                      className={
                        fulfillmentType === "home_delivery" && !deliveryQuote.serviceable
                          ? "alert alert-warning"
                          : "muted-text"
                      }
                    >
                      {deliveryQuote.message}
                    </div>
                  )
                )}
              </div>

              <button
                type="submit"
                className="btn btn-primary pos-complete-btn"
                disabled={
                  placingOrder ||
                  payingOrder ||
                  loadingQuote ||
                  (fulfillmentType === "home_delivery" && !deliveryQuote.serviceable)
                }
              >
                {placingOrder
                  ? t("cart_checkout:placingOrder")
                  : payingOrder
                  ? t("cart_checkout:waitingRazorpay")
                  : `${t("cart_checkout:placeOrder")} (${paymentMethod})`}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
