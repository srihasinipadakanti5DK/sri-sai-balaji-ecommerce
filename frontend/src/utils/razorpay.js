const RAZORPAY_SDK_URL = "https://checkout.razorpay.com/v1/checkout.js";

let sdkLoadPromise = null;

export function loadRazorpaySdk() {
  if (typeof window !== "undefined" && typeof window.Razorpay === "function") {
    return Promise.resolve(window.Razorpay);
  }
  if (sdkLoadPromise) {
    return sdkLoadPromise;
  }

  sdkLoadPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${RAZORPAY_SDK_URL}"]`);
    if (existing) {
      existing.addEventListener("load", () => {
        if (typeof window.Razorpay === "function") {
          resolve(window.Razorpay);
        } else {
          sdkLoadPromise = null;
          reject(new Error("Razorpay SDK loaded but checkout is unavailable."));
        }
      });
      existing.addEventListener("error", () => {
        sdkLoadPromise = null;
        reject(new Error("Unable to load Razorpay payment gateway. Check your internet connection."));
      });
      return;
    }

    const script = document.createElement("script");
    script.src = RAZORPAY_SDK_URL;
    script.async = true;
    script.onload = () => {
      if (typeof window.Razorpay === "function") {
        resolve(window.Razorpay);
      } else {
        sdkLoadPromise = null;
        reject(new Error("Razorpay checkout could not be initialized."));
      }
    };
    script.onerror = () => {
      sdkLoadPromise = null;
      reject(new Error("Unable to load Razorpay payment gateway. Check your internet connection."));
    };
    document.body.appendChild(script);
  });

  return sdkLoadPromise;
}

export async function startRazorpayPaymentForOrder({
  order,
  user,
  apiRequest,
  onVerified,
  onFailed,
}) {
  const RazorpayConstructor = await loadRazorpaySdk();
  const createRes = await apiRequest(`/api/payments/razorpay/create/${order.id}`, {
    method: "POST",
  });

  if (!createRes.key_id || !createRes.razorpay_order_id) {
    throw new Error("Payment gateway did not return a valid Razorpay order.");
  }

  let settled = false;

  const options = {
    key: createRes.key_id,
    amount: createRes.amount,
    currency: createRes.currency || "INR",
    name: "Sri Sai Balaji Kirana and General Stores",
    description: `Order ${order.order_number}`,
    order_id: createRes.razorpay_order_id,
    prefill: {
      name: user?.name || "",
      email: user?.email || "",
      contact: user?.phone || "",
    },
    theme: {
      color: "#15803d",
    },
    handler: async (response) => {
      if (settled) return;
      settled = true;
      try {
        const verifyRes = await apiRequest(`/api/payments/razorpay/verify/${order.id}`, {
          method: "POST",
          body: {
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature,
            amount: createRes.amount,
          },
        });
        if (onVerified) {
          onVerified(verifyRes.order);
        }
      } catch (err) {
        if (onFailed) {
          onFailed(err.message || "Payment verification failed.", order);
        }
      }
    },
    modal: {
      ondismiss: async () => {
        if (settled) return;
        settled = true;
        try {
          const failRes = await apiRequest(`/api/payments/razorpay/fail/${order.id}`, {
            method: "POST",
            body: {
              razorpay_order_id: createRes.razorpay_order_id,
              reason: "Payment popup closed by customer",
            },
          });
          if (onFailed) {
            onFailed("Payment was cancelled before completion. You can retry payment.", failRes.order);
          }
        } catch (err) {
          if (onFailed) {
            onFailed(err.message || "Payment was cancelled.", order);
          }
        }
      },
    },
  };

  const rzp = new RazorpayConstructor(options);
  rzp.on("payment.failed", async (resp) => {
    if (settled) return;
    settled = true;
    const reason =
      resp?.error?.description || resp?.error?.reason || "Payment declined at gateway";
    try {
      const failRes = await apiRequest(`/api/payments/razorpay/fail/${order.id}`, {
        method: "POST",
        body: {
          razorpay_order_id: createRes.razorpay_order_id,
          reason,
        },
      });
      if (onFailed) {
        onFailed(reason, failRes.order);
      }
    } catch (err) {
      if (onFailed) {
        onFailed(err.message || reason, order);
      }
    }
  });

  rzp.open();
}
