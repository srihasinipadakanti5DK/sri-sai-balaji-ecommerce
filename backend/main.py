import os
import re
import json
import hmac
import hashlib
import logging
import math
import secrets
import base64
import threading
import time
import uuid
import urllib.request
import urllib.error
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Optional, Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Depends, Header, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

try:
    from . import db_adapter, i18n
    from .database import (
        init_db, get_connection, fetch_all, fetch_one, execute,
        get_all_products, get_product_by_id, add_product,
        update_product, delete_product, next_document_number,
        init_db_pool, close_db_pool, get_db_engine, ping_db
    )
    from .pdf_generator import render_document_pdf
    from .notifications import (
        enqueue_notification, notify_admins, process_notification_outbox,
        get_provider_status, get_or_create_preferences,
        validate_template_text, render_template, mask_recipient,
    )
except ImportError:
    import db_adapter
    import i18n
    from database import (
        init_db, get_connection, fetch_all, fetch_one, execute,
        get_all_products, get_product_by_id, add_product,
        update_product, delete_product, next_document_number,
        init_db_pool, close_db_pool, get_db_engine, ping_db
    )
    from pdf_generator import render_document_pdf
    from notifications import (
        enqueue_notification, notify_admins, process_notification_outbox,
        get_provider_status, get_or_create_preferences,
        validate_template_text, render_template, mask_recipient,
    )

app = FastAPI(title="Sri Sai Balaji Kirana and General Stores API", version="2.0.0")
logger = logging.getLogger("shopease")


def _ist_date(col: str) -> str:
    return db_adapter.ist_date_expr(col, engine=get_db_engine())


def _ist_ts(col: str) -> str:
    return db_adapter.ist_timestamp_expr(col, engine=get_db_engine())


def _ts_param() -> str:
    return db_adapter.timestamp_param_expr(engine=get_db_engine())


def _date_col(col: str) -> str:
    return db_adapter.date_col_expr(col, engine=get_db_engine())


def _date_param() -> str:
    return db_adapter.date_param_expr(engine=get_db_engine())


def _ci_eq(col: str) -> str:
    return db_adapter.ci_eq(col, engine=get_db_engine())


def _ci_order(col: str, direction: str = "ASC") -> str:
    return db_adapter.ci_order_by(col, direction=direction, engine=get_db_engine())


def _ilike(col: str) -> str:
    return db_adapter.ilike(col, engine=get_db_engine())


def _for_update(skip_locked: bool = False) -> str:
    return db_adapter.for_update_clause(engine=get_db_engine(), skip_locked=skip_locked)


def _norm_day_str(val) -> str:
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return str(val)

_INSECURE_SECRET_PLACEHOLDERS = {
    "change_this_development_secret_before_deployment",
    "replace-with-a-random-staging-jwt-secret",
    "replace_with_secret",
    "changeme",
    "secret",
    "default",
    "dev-secret",
    "test-secret",
}


def get_environment_name(env_name: Optional[str] = None) -> str:
    raw = env_name if env_name is not None else os.getenv("SHOPEASE_ENV", "development")
    return str(raw or "development").strip().lower() or "development"


def resolve_secret_key(env_name: Optional[str] = None, raw_secret: Optional[str] = None) -> tuple[str, bool]:
    """Resolve JWT signing key safely without using predictable production fallbacks."""
    env = get_environment_name(env_name)
    candidate = (raw_secret if raw_secret is not None else os.getenv("SHOPEASE_SECRET_KEY", "")).strip()
    is_placeholder = candidate.lower() in _INSECURE_SECRET_PLACEHOLDERS
    if env == "production":
        if not candidate or is_placeholder or len(candidate) < 32:
            raise RuntimeError(
                "SHOPEASE_SECRET_KEY must be explicitly configured with a strong random value "
                "(minimum 32 characters, not a placeholder) when SHOPEASE_ENV=production."
            )
        return candidate, False
    if candidate and not is_placeholder:
        return candidate, False
    ephemeral = secrets.token_urlsafe(48)
    logger.warning(
        "SHOPEASE_SECRET_KEY is unset or placeholder in %s mode; using an ephemeral process-local signing key "
        "(existing tokens invalidate on restart; unsuitable for multi-worker or production deployments).",
        env,
    )
    return ephemeral, True


def resolve_cors_origins(env_name: Optional[str] = None, raw_origins: Optional[str] = None) -> list[str]:
    """Validate and resolve allowed CORS origins by environment."""
    env = get_environment_name(env_name)
    raw = raw_origins if raw_origins is not None else os.getenv("SHOPEASE_CORS_ORIGINS")
    if raw is None:
        origins = [] if env == "production" else ["http://localhost:5173"]
    else:
        origins = [o.strip().rstrip("/") for o in str(raw).split(",") if o.strip()]

    if not origins:
        raise RuntimeError("SHOPEASE_CORS_ORIGINS must define at least one explicit origin.")

    for origin in origins:
        if origin == "*":
            raise RuntimeError("Wildcard '*' CORS origin is disallowed when allow_credentials=True.")
        parsed = urlparse(origin)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise RuntimeError(f"Invalid CORS origin configured: {origin}")
        if env == "production":
            if parsed.scheme != "https":
                raise RuntimeError("Production CORS origins must use HTTPS.")
            if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
                raise RuntimeError("Production CORS origins cannot use localhost or loopback addresses.")
    return origins


def resolve_allowed_hosts(env_name: Optional[str] = None, raw_hosts: Optional[str] = None) -> list[str]:
    """Validate and resolve TrustedHostMiddleware allowed hostnames."""
    env = get_environment_name(env_name)
    raw = raw_hosts if raw_hosts is not None else os.getenv("SHOPEASE_ALLOWED_HOSTS")
    if raw is None or not str(raw).strip():
        if env == "production":
            raise RuntimeError(
                "SHOPEASE_ALLOWED_HOSTS must be explicitly configured with your production host(s) when SHOPEASE_ENV=production."
            )
        return ["127.0.0.1", "localhost", "testserver"]

    hosts = [h.strip().lower() for h in str(raw).split(",") if h.strip()]
    if not hosts:
        raise RuntimeError("SHOPEASE_ALLOWED_HOSTS cannot be empty.")
    for host in hosts:
        if host == "*" or host.startswith("*."):
            raise RuntimeError("Wildcard hosts are disallowed in SHOPEASE_ALLOWED_HOSTS.")
        if env == "production" and host in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "testserver"):
            raise RuntimeError("Production SHOPEASE_ALLOWED_HOSTS cannot include local/test hostnames.")
    return hosts


def _configure_security_middleware(target_app: FastAPI, env_name: Optional[str] = None) -> tuple[list[str], list[str]]:
    origins = resolve_cors_origins(env_name=env_name)
    hosts = resolve_allowed_hosts(env_name=env_name)
    target_app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Razorpay-Signature", "X-Razorpay-Event-Id", "X-Language"],
    )
    target_app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    return origins, hosts


_CORS_ORIGINS, _ALLOWED_HOSTS = _configure_security_middleware(app)
SECRET_KEY, _IS_EPHEMERAL_SECRET = resolve_secret_key()
TOKEN_EXPIRE_SECONDS = 60 * 60 * 24
bearer = HTTPBearer(auto_error=False)


class SlidingWindowRateLimiter:
    """Thread-safe, bounded, process-local sliding-window rate limiter.

    Note: In-memory limits apply per worker process only; multi-worker or multi-instance
    production deployments should enforce shared Redis or edge WAF rate limiting.
    """

    def __init__(self, max_buckets: int = 10000):
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._max_buckets = max(100, int(max_buckets))

    def reset(self):
        with self._lock:
            self._buckets.clear()

    def _evict_if_needed(self, now: float, max_window: int):
        if len(self._buckets) < self._max_buckets:
            return
        stale_keys = [
            k for k, dq in self._buckets.items()
            if not dq or (now - dq[-1]) >= max_window
        ]
        for k in stale_keys:
            self._buckets.pop(k, None)
        while len(self._buckets) >= self._max_buckets:
            oldest_key = next(iter(self._buckets))
            self._buckets.pop(oldest_key, None)

    def check(self, scope: str, client_key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        if limit <= 0 or window_seconds <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (scope, client_key)
        with self._lock:
            self._evict_if_needed(now, window_seconds)
            dq = self._buckets.get(bucket_key)
            if dq is None:
                dq = deque()
                self._buckets[bucket_key] = dq
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(math.ceil(window_seconds - (now - dq[0]))))
                return False, retry_after
            dq.append(now)
            return True, 0


def _env_int(name: str, default: int) -> int:
    try:
        val = int((os.getenv(name) or "").strip() or default)
        return max(1, val)
    except ValueError:
        return default


RATE_LIMIT_CONFIG: dict[str, tuple[int, int]] = {
    "auth_login": (_env_int("SHOPEASE_RATE_LIMIT_LOGIN", 20), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
    "auth_register": (_env_int("SHOPEASE_RATE_LIMIT_REGISTER", 10), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
    "auth_password_change": (_env_int("SHOPEASE_RATE_LIMIT_PASSWORD", 10), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
    "payment_create": (_env_int("SHOPEASE_RATE_LIMIT_PAYMENT", 20), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
    "payment_verify": (_env_int("SHOPEASE_RATE_LIMIT_PAYMENT", 20), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
    "payment_fail": (_env_int("SHOPEASE_RATE_LIMIT_PAYMENT", 20), _env_int("SHOPEASE_RATE_LIMIT_WINDOW_SECONDS", 60)),
}

_RATE_LIMITER = SlidingWindowRateLimiter()


def reset_rate_limiter():
    _RATE_LIMITER.reset()


def _client_ip_for_rate_limit(request: Request) -> str:
    # Use direct socket peer IP; do not trust arbitrary client-supplied forwarding headers.
    return (request.client.host if request.client and request.client.host else "unknown").strip() or "unknown"


def _rate_limit_dep(scope: str):
    def _enforce(request: Request):
        limit, window_sec = RATE_LIMIT_CONFIG[scope]
        allowed, retry_after = _RATE_LIMITER.check(scope, _client_ip_for_rate_limit(request), limit, window_sec)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
    return _enforce


@app.on_event("startup")
def startup():
    init_db_pool()
    init_db()


@app.on_event("shutdown")
def shutdown():
    close_db_pool()


# --------------------------- Request models ---------------------------

class RegisterInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=20)


class LoginInput(BaseModel):
    email: str
    password: str


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    preferred_language: Optional[str] = Field(default=None, max_length=16)


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    price: float = Field(ge=0)
    category: str = Field(min_length=1, max_length=100)
    stock: int = Field(ge=0)
    brand: Optional[str] = Field(default=None, max_length=100)
    image_url: Optional[str] = Field(default=None, max_length=500)
    mrp: Optional[float] = Field(default=None, ge=0)
    unit: str = Field(default="piece", min_length=1, max_length=30)
    sku: Optional[str] = Field(default=None, max_length=64)
    name_te: Optional[str] = Field(default=None, max_length=200)
    description_te: Optional[str] = Field(default=None, max_length=2000)


class ProductUpdate(ProductCreate):
    pass


class AdminProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    name_te: Optional[str] = Field(default=None, max_length=200)
    description_te: Optional[str] = None
    category: str = Field(min_length=1, max_length=100)
    brand: Optional[str] = Field(default=None, max_length=100)
    image_url: Optional[str] = Field(default=None, max_length=500)
    price: float = Field(ge=0)
    mrp: Optional[float] = Field(default=None, ge=0)
    unit: str = Field(default="piece", min_length=1, max_length=30)
    sku: Optional[str] = Field(default=None, max_length=64)
    low_stock_threshold: int = Field(default=5, ge=0)
    is_active: bool = True


class CategoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    name_te: Optional[str] = Field(default=None, max_length=100)
    description_te: Optional[str] = Field(default=None, max_length=500)


class AdminProductUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    name_te: Optional[str] = Field(default=None, max_length=200)
    description_te: Optional[str] = None
    category: str = Field(min_length=1, max_length=100)
    brand: Optional[str] = Field(default=None, max_length=100)
    image_url: Optional[str] = Field(default=None, max_length=500)
    unit: str = Field(default="piece", min_length=1, max_length=30)
    is_active: bool = True


class StatusToggleInput(BaseModel):
    is_active: bool


class VariantCreate(BaseModel):
    variant_name: str = Field(min_length=1, max_length=100)
    sku: Optional[str] = Field(default=None, max_length=64)
    unit: str = Field(default="piece", min_length=1, max_length=30)
    mrp: Optional[float] = Field(default=None, ge=0)
    price: float = Field(ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)
    is_default: bool = False
    is_active: bool = True


class VariantUpdate(BaseModel):
    variant_name: str = Field(min_length=1, max_length=100)
    sku: Optional[str] = Field(default=None, max_length=64)
    unit: str = Field(default="piece", min_length=1, max_length=30)
    mrp: Optional[float] = Field(default=None, ge=0)
    price: float = Field(ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)
    is_default: bool = False
    is_active: bool = True


class InStoreSaleItemInput(BaseModel):
    variant_id: int = Field(gt=0)
    product_id: Optional[int] = Field(default=None, gt=0)
    quantity: int = Field(gt=0)


class InStoreSaleInput(BaseModel):
    sale_reference: str = Field(min_length=1, max_length=100)
    payment_method: Literal["CASH", "UPI", "CARD"]
    customer_id: Optional[int] = Field(default=None, gt=0)
    customer_name: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=500)
    discount_id: Optional[int] = Field(default=None, gt=0)
    discount_code: Optional[str] = Field(default=None, max_length=60)
    redeem_points: int = Field(default=0, ge=0)
    items: list[InStoreSaleItemInput] = Field(min_length=1)


class RestockInput(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=300)
    supplier_reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=500)


class StockAdjustInput(BaseModel):
    variant_id: int = Field(gt=0)
    quantity_change: int
    reason: str = Field(min_length=1, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=500)


class StockReturnInput(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=300)
    return_reference: str = Field(min_length=1, max_length=100)
    source_type: Literal["online_order", "in_store_sale"]
    source_reference: str = Field(min_length=1, max_length=100)
    is_sellable: bool
    notes: Optional[str] = Field(default=None, max_length=500)


class CartItemInput(BaseModel):
    product_id: int = Field(gt=0)
    variant_id: Optional[int] = Field(default=None, gt=0)
    quantity: int = Field(default=1, ge=1, le=100)


class CartQuantityInput(BaseModel):
    quantity: int = Field(ge=1, le=100)


class AddressInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=8, max_length=20)
    line1: str = Field(min_length=3, max_length=200)
    line2: Optional[str] = None
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=4, max_length=12)
    country: str = "India"
    is_default: bool = False


STORE_PICKUP_ADDRESS = {
    "full_name": "Sri Sai Balaji Kirana and General Stores (Store Pickup)",
    "phone": "",
    "line1": "Sri Sai Balaji Kirana and General Stores",
    "line2": "Store Pickup Counter",
    "city": "Medak",
    "state": "Telangana",
    "postal_code": "502110",
    "country": "India",
}


class CheckoutInput(BaseModel):
    address_id: Optional[int] = Field(default=None, gt=0)
    payment_method: Literal["COD", "RAZORPAY"]
    fulfillment_type: Literal["home_delivery", "store_pickup"] = "home_delivery"
    discount_id: Optional[int] = Field(default=None, gt=0)
    discount_code: Optional[str] = Field(default=None, max_length=60)
    redeem_points: int = Field(default=0, ge=0)


class DiscountTargetInput(BaseModel):
    product_id: int = Field(gt=0)
    variant_id: Optional[int] = Field(default=None, gt=0)


class DiscountInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: Optional[str] = Field(default=None, max_length=60)
    discount_category: Literal["customer_bill", "customer_product", "product_offer", "bill_offer"]
    customer_id: Optional[int] = Field(default=None, gt=0)
    product_id: Optional[int] = Field(default=None, gt=0)
    variant_id: Optional[int] = Field(default=None, gt=0)
    targets: list[DiscountTargetInput] = Field(default_factory=list)
    discount_type: Literal["percentage", "fixed"]
    discount_value: float = Field(ge=0)
    min_purchase_amount: float = Field(default=0.0, ge=0)
    min_quantity: int = Field(default=1, ge=1)
    max_discount_amount: Optional[float] = Field(default=None, ge=0)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    max_uses: Optional[int] = Field(default=None, ge=1)
    channel: Literal["online", "pos", "both"] = "both"
    is_active: bool = True
    reason: Optional[str] = Field(default=None, max_length=300)


class DiscountStatusInput(BaseModel):
    is_active: bool


class LoyaltySettingsInput(BaseModel):
    earning_enabled: bool = False
    redemption_enabled: bool = False
    points_per_amount: float = Field(default=0.0, ge=0)
    spend_unit_amount: float = Field(default=100.0, gt=0)
    min_eligible_purchase: float = Field(default=0.0, ge=0)
    earning_channel: Literal["online", "pos", "both"] = "both"
    earn_on_cancelled: bool = False
    earn_on_refunded: bool = False
    min_points_to_redeem: int = Field(default=0, ge=0)
    point_value_rupees: float = Field(default=0.0, ge=0)
    max_redeem_percent: float = Field(default=50.0, ge=0, le=100)
    max_redeem_amount: Optional[float] = Field(default=None, ge=0)
    allow_combine_with_discount: bool = False
    points_expiry_days: Optional[int] = Field(default=None, ge=1)


class DiscountPreviewInput(BaseModel):
    discount_id: Optional[int] = Field(default=None, gt=0)
    discount_code: Optional[str] = Field(default=None, max_length=60)
    redeem_points: int = Field(default=0, ge=0)


class PosDiscountPreviewInput(BaseModel):
    customer_id: Optional[int] = Field(default=None, gt=0)
    discount_id: Optional[int] = Field(default=None, gt=0)
    discount_code: Optional[str] = Field(default=None, max_length=60)
    redeem_points: int = Field(default=0, ge=0)
    items: list[InStoreSaleItemInput] = Field(min_length=1)


class DeliveryAreaInput(BaseModel):
    area_name: str = Field(min_length=2, max_length=120)
    city: str = Field(default="Medak", min_length=2, max_length=100)
    postal_code: str = Field(min_length=4, max_length=12)
    delivery_charge: float = Field(ge=0)
    free_delivery_above: Optional[float] = Field(default=None, ge=0)
    is_active: bool = True
    notes: Optional[str] = Field(default=None, max_length=300)
    area_name_te: Optional[str] = Field(default=None, max_length=120)


class DeliveryAreaStatusInput(BaseModel):
    is_active: bool


class ReorderInput(BaseModel):
    # Optional: if supplied, use this address instead of the original order address.
    address_id: Optional[int] = Field(default=None, gt=0)


class TrackingUpdate(BaseModel):
    status: Literal[
        "placed", "confirmed", "processing", "packed", "shipped",
        "out_for_delivery", "delivered", "cancelled"
    ]
    note: Optional[str] = None
    location: Optional[str] = None


ALLOWED_ORDER_TRANSITIONS = {
    "placed": {"confirmed", "processing", "cancelled"},
    "confirmed": {"processing", "packed", "cancelled"},
    "processing": {"packed", "cancelled"},
    "packed": {"shipped", "cancelled"},
    "shipped": {"out_for_delivery"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}

ALLOWED_PICKUP_TRANSITIONS = {
    "placed": {"confirmed", "processing", "cancelled"},
    "confirmed": {"processing", "packed", "cancelled"},
    "processing": {"packed", "cancelled"},
    "packed": {"delivered", "cancelled"},
    "shipped": {"delivered"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


class CancelOrderInput(BaseModel):
    reason: Optional[str] = None


# --------------------------- Security helpers ---------------------------

def normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)
    return base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(derived).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_text, hash_text = stored.split("$", 1)
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(hash_text.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user: dict) -> str:
    payload = {
        "sub": user["id"],
        "role": user["role"],
        "exp": int(time.time()) + TOKEN_EXPIRE_SECONDS,
        "nonce": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    signature = hmac.new(SECRET_KEY.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + "." + signature


def decode_access_token(token: str):
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected_signature = hmac.new(SECRET_KEY.encode(), encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if int(payload["exp"]) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def _record_rbac_audit(
    conn,
    actor_user_id: Optional[int],
    target_user_id: Optional[int],
    action: str,
    detail: Optional[str] = None,
):
    try:
        conn.execute(
            "INSERT INTO rbac_audit_logs(actor_user_id, target_user_id, action, detail) VALUES(?, ?, ?, ?)",
            (actor_user_id, target_user_id, action, (detail or "")[:500]),
        )
    except Exception:
        logger.exception("Non-fatal RBAC audit log error action=%s", action)


def get_user_roles_and_permissions(user_id: int, legacy_role: str) -> tuple[list[dict], set[str]]:
    with get_connection() as conn:
        assigned = [
            dict(r)
            for r in conn.execute("""
                SELECT r.id, r.role_key, r.role_name
                FROM user_roles ur
                JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = ? AND r.is_active = 1
                ORDER BY r.id ASC
            """, (user_id,)).fetchall()
        ]
        if assigned:
            role_ids = [r["id"] for r in assigned]
            placeholders = ",".join("?" for _ in role_ids)
            perms = {
                r["permission_key"]
                for r in conn.execute(f"""
                    SELECT DISTINCT p.permission_key
                    FROM role_permissions rp
                    JOIN permissions p ON p.id = rp.permission_id
                    WHERE rp.role_id IN ({placeholders})
                """, tuple(role_ids)).fetchall()
            }
            return assigned, perms
        if legacy_role == "admin":
            owner_role = conn.execute(
                "SELECT id, role_key, role_name FROM roles WHERE role_key='owner' AND is_active=1"
            ).fetchone()
            if owner_role is not None:
                perms = {
                    r["permission_key"]
                    for r in conn.execute("""
                        SELECT p.permission_key
                        FROM role_permissions rp
                        JOIN permissions p ON p.id = rp.permission_id
                        WHERE rp.role_id = ?
                    """, (owner_role["id"],)).fetchall()
                }
                return [dict(owner_role)], perms
    return [], set()


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Please log in to continue")
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired login token")
    user = fetch_one(
        "SELECT id, name, email, phone, role, is_active, must_change_password, created_at FROM users WHERE id=?",
        (payload["sub"],)
    )
    if user is None or not user["is_active"]:
        raise HTTPException(status_code=401, detail="User account is unavailable")
    return user


def require_admin(user=Depends(get_current_user)):
    roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
    if user["role"] not in ("admin", "staff") or (not roles and not perms):
        raise HTTPException(status_code=403, detail="Administrator or staff access required")
    user["_roles"] = roles
    user["_permissions"] = perms
    return user


def require_permission(perm_key: str):
    def _dep(user=Depends(get_current_user)):
        roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
        if user["role"] not in ("admin", "staff") or perm_key not in perms:
            with get_connection() as conn:
                _record_rbac_audit(conn, user["id"], None, "unauthorized_access", f"Missing permission: {perm_key}")
                conn.commit()
            raise HTTPException(status_code=403, detail=f"Permission '{perm_key}' is required")
        user["_roles"] = roles
        user["_permissions"] = perms
        return user
    return _dep


def require_any_permission(*perm_keys: str):
    def _dep(user=Depends(get_current_user)):
        roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
        if user["role"] not in ("admin", "staff") or not any(k in perms for k in perm_keys):
            with get_connection() as conn:
                _record_rbac_audit(conn, user["id"], None, "unauthorized_access", f"Missing any of: {', '.join(perm_keys)}")
                conn.commit()
            raise HTTPException(status_code=403, detail="Insufficient permissions for this action")
        user["_roles"] = roles
        user["_permissions"] = perms
        return user
    return _dep


def require_owner(user=Depends(get_current_user)):
    roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
    if user["role"] not in ("admin", "staff") or not any(r["role_key"] == "owner" for r in roles):
        with get_connection() as conn:
            _record_rbac_audit(conn, user["id"], None, "unauthorized_access", "Missing owner role")
            conn.commit()
        raise HTTPException(status_code=403, detail="Owner role required")
    user["_roles"] = roles
    user["_permissions"] = perms
    return user


def public_user(user):
    roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "phone": user.get("phone"),
        "preferred_language": user.get("preferred_language") or "te-IN",
        "role": user["role"],
        "must_change_password": bool(user.get("must_change_password", 0)),
        "staff_roles": [r["role_key"] for r in roles],
        "permissions": sorted(perms),
        "created_at": user.get("created_at"),
    }


def get_owned_order(order_id: int, user: dict):
    order = fetch_one("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, user["id"]))
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def order_details(order_id: int):
    order = fetch_one("SELECT * FROM orders WHERE id=?", (order_id,))
    if order is None:
        return None
    order["items"] = fetch_all("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (order_id,))
    order["tracking"] = fetch_all("SELECT * FROM order_tracking WHERE order_id=? ORDER BY id", (order_id,))
    order["payments"] = fetch_all(
        "SELECT id, provider, provider_order_id, provider_payment_id, amount, currency, status, failure_reason, created_at "
        "FROM payments WHERE order_id=? ORDER BY id", (order_id,)
    )
    order["refunds"] = fetch_all(
        "SELECT id, payment_id, provider, provider_refund_id, amount, reason, status, created_at, updated_at "
        "FROM refunds WHERE order_id=? ORDER BY id", (order_id,)
    )
    return order


def _resolve_active_variant(product_id: int, variant_id: Optional[int]):
    product = get_product_by_id(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if variant_id is not None:
        variant = fetch_one(
            "SELECT * FROM product_variants WHERE id=? AND product_id=? AND is_active=1",
            (variant_id, product_id)
        )
        if variant is None:
            raise HTTPException(status_code=404, detail="Selected product variant is unavailable")
    else:
        variant = fetch_one(
            "SELECT * FROM product_variants WHERE product_id=? AND is_active=1 ORDER BY is_default DESC, id ASC LIMIT 1",
            (product_id,)
        )
        if variant is None:
            raise HTTPException(status_code=404, detail="No active variant available for this product")
    return product, variant


def calculate_cart(user_id: int):
    rows = fetch_all("""
        SELECT c.id AS cart_item_id,
               c.product_id,
               pv.id AS variant_id,
               c.quantity,
               p.name,
               p.description,
               p.category,
               pv.variant_name,
               pv.sku,
               pv.unit,
               pv.mrp,
               pv.price,
               pv.stock,
               ROUND(pv.price * c.quantity, 2) AS line_total
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        JOIN product_variants pv ON pv.id = COALESCE(
            c.variant_id,
            (SELECT id FROM product_variants
             WHERE product_id = c.product_id AND is_active = 1
             ORDER BY is_default DESC, id ASC LIMIT 1)
        )
        WHERE c.user_id = ? AND p.is_active = 1 AND pv.is_active = 1
        ORDER BY c.id
    """, (user_id,))

    subtotal = round(
        sum(float(row["line_total"]) for row in rows), 2
    )

    return {
        "items": rows,
        "item_count": sum(row["quantity"] for row in rows),
        "subtotal": subtotal
    }




def is_academic_demo_mode() -> bool:
    return os.getenv("SHOPEASE_DEMO_MODE", "").strip().lower() in ("1", "true", "yes")


def razorpay_request(path: str, method="POST", payload=None):
    if is_academic_demo_mode():
        raise HTTPException(
            status_code=403,
            detail="External Razorpay payments and refunds are disabled in academic demonstration mode. Use simulated COD or POS.",
        )
    key_id = os.getenv("RAZORPAY_KEY_ID")
    key_secret = os.getenv("RAZORPAY_KEY_SECRET")
    mode = os.getenv("RAZORPAY_MODE", "test").strip().lower()
    if not key_id or not key_secret:
        raise HTTPException(status_code=503, detail="Razorpay test credentials are not configured")
    if mode == "test" and key_id.startswith("rzp_live_"):
        raise HTTPException(status_code=503, detail="Live Razorpay keys are blocked while RAZORPAY_MODE is test")
    body = json.dumps(payload or {}).encode()
    credentials = base64.b64encode(f"{key_id}:{key_secret}".encode()).decode()
    request = urllib.request.Request(
        "https://api.razorpay.com/v1/" + path.lstrip("/"),
        data=body if method != "GET" else None,
        method=method,
        headers={"Authorization": "Basic " + credentials, "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise HTTPException(status_code=502, detail="Payment gateway error: " + detail[:500])
    except Exception:
        raise HTTPException(status_code=502, detail="Could not contact payment gateway")


# --------------------------- Health ---------------------------

@app.get("/api/health")
def health_check():
    return {
        "status": "success",
        "message": "Sri Sai Balaji Kirana and General Stores backend is running",
        "demo_mode": is_academic_demo_mode(),
    }


# --------------------------- Authentication ---------------------------

@app.post("/api/auth/register", status_code=201, dependencies=[Depends(_rate_limit_dep("auth_register"))])
def register(data: RegisterInput):
    email = normalize_email(data.email)
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    if fetch_one(f"SELECT id FROM users WHERE {_ci_eq('email')}", (email,)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    result = execute(
        "INSERT INTO users(name,email,password_hash,phone) VALUES(?,?,?,?)",
        (data.name.strip(), email, hash_password(data.password), data.phone)
    )
    
    user = fetch_one(
    "SELECT id,name,email,phone,role,created_at FROM users WHERE id=?",
    (result["lastrowid"],)
)

    return {"status": "success", "message": "Registration successful", "user": user}


@app.post("/api/auth/login", dependencies=[Depends(_rate_limit_dep("auth_login"))])
def login(data: LoginInput):
    user = fetch_one(f"SELECT * FROM users WHERE {_ci_eq('email')}", (normalize_email(data.email),))
    if user is None or not verify_password(data.password, user["password_hash"]) or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    token = create_access_token(user)
    return {
        "status": "success", "message": "Login successful",
        "access_token": token, "token_type": "bearer",
        "expires_in": TOKEN_EXPIRE_SECONDS, "user": public_user(user)
    }


@app.post("/api/auth/logout")
def logout(user=Depends(get_current_user)):
    # Bearer tokens are stateless; client must discard its token on logout.
    return {"status": "success", "message": "Logged out. Please discard the access token on this device."}


@app.get("/api/users/me")
def my_profile(user=Depends(get_current_user)):
    return {"status": "success", "user": public_user(user)}


@app.put("/api/users/me")
@app.put("/api/users/me/profile")
def update_my_profile(data: ProfileUpdate, user=Depends(get_current_user)):
    phone_clean = _clean_optional_text(data.phone)
    if phone_clean is not None:
        digits = "".join(ch for ch in phone_clean if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise HTTPException(status_code=422, detail="Enter a valid 10 to 15 digit phone number")
    if data.preferred_language is not None:
        pref_lang = data.preferred_language.strip()
        if pref_lang not in i18n.SUPPORTED_LANGUAGES:
            raise HTTPException(status_code=422, detail=i18n.t_msg("profile.invalid_language"))
        execute(
            "UPDATE users SET name=?, phone=?, preferred_language=? WHERE id=?",
            (data.name.strip(), phone_clean, pref_lang, user["id"]),
        )
    else:
        execute("UPDATE users SET name=?, phone=? WHERE id=?", (data.name.strip(), phone_clean, user["id"]))
    updated = fetch_one("SELECT id,name,email,phone,preferred_language,role,is_active,created_at FROM users WHERE id=?", (user["id"],))
    return {"status": "success", "user": updated}


# --------------------------- Products and categories ---------------------------

def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _validate_mrp_and_price(price: float, mrp: Optional[float]):
    if mrp is not None and round(float(mrp), 2) < round(float(price), 2):
        raise HTTPException(status_code=422, detail="MRP cannot be lower than selling price")


def apply_variant_stock_movement(
    conn,
    variant_id: int,
    movement_type: str,
    quantity_change: int,
    reason: str,
    reference_id: Optional[str] = None,
    notes: Optional[str] = None,
    created_by: Optional[int] = None,
    require_active: bool = False,
    product_id: Optional[int] = None,
    source_type: Optional[str] = None,
    source_reference: Optional[str] = None,
) -> dict:
    """Atomically update product_variants.stock and insert a stock_movements audit row."""
    if quantity_change == 0:
        raise HTTPException(status_code=422, detail="quantity_change cannot be zero")

    pv_lock = " FOR UPDATE OF pv" if getattr(conn, "engine", "sqlite") == "postgresql" else ""
    row = conn.execute(f"""
        SELECT pv.*, p.name AS product_name, p.is_active AS product_is_active
        FROM product_variants pv
        JOIN products p ON p.id = pv.product_id
        WHERE pv.id = ?{pv_lock}
    """, (variant_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Product variant not found")
    if product_id is not None and row["product_id"] != product_id:
        raise HTTPException(status_code=404, detail="Product variant does not belong to the specified product")
    if require_active and (not row["is_active"] or not row["product_is_active"]):
        raise HTTPException(status_code=409, detail=f"{row['product_name']} ({row['variant_name']}) is inactive")

    stock_before = int(row["stock"])
    stock_after = stock_before + int(quantity_change)
    if stock_after < 0:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for {row['product_name']} ({row['variant_name']})"
        )

    if quantity_change < 0:
        upd = conn.execute(
            "UPDATE product_variants SET stock = stock + ? WHERE id = ? AND stock >= ?",
            (quantity_change, variant_id, abs(quantity_change))
        )
    else:
        upd = conn.execute(
            "UPDATE product_variants SET stock = stock + ? WHERE id = ?",
            (quantity_change, variant_id)
        )
    if upd.rowcount != 1:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for {row['product_name']} ({row['variant_name']})"
        )

    movement_id = db_adapter.insert_returning_id(conn, """
        INSERT INTO stock_movements(
            product_id, variant_id, movement_type, quantity_change,
            stock_before, stock_after, reason, reference_id,
            source_type, source_reference, notes, created_by
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        row["product_id"], variant_id, movement_type, int(quantity_change),
        stock_before, stock_after, reason, reference_id,
        source_type, source_reference, notes, created_by
    ))
    return {
        "variant": dict(row),
        "stock_before": stock_before,
        "stock_after": stock_after,
        "movement_id": movement_id,
    }


def enrich_product_with_variants(product: dict, include_inactive_variants: bool = False) -> dict:
    item = dict(product)
    if include_inactive_variants:
        variants = fetch_all(
            "SELECT * FROM product_variants WHERE product_id=? ORDER BY is_default DESC, id ASC",
            (item["id"],)
        )
        active_variants = [v for v in variants if v["is_active"]]
    else:
        variants = fetch_all(
            "SELECT * FROM product_variants WHERE product_id=? AND is_active=1 ORDER BY is_default DESC, id ASC",
            (item["id"],)
        )
        active_variants = variants
    item["variants"] = variants
    item["variant_count"] = len(variants)
    item["has_multiple_variants"] = len(variants) > 1
    # Derive displayed product stock from active variants (authoritative source).
    item["stock"] = sum(int(v["stock"]) for v in active_variants)
    if variants:
        prices = [float(v["price"]) for v in variants]
        item["price_range"] = {"min": min(prices), "max": max(prices)}
    else:
        item["price_range"] = None
    return item


@app.get("/api/products")
def list_products(search: Optional[str] = None, category: Optional[str] = None,
                  min_price: Optional[float] = None, max_price: Optional[float] = None,
                  sort: str = "newest"):
    sql = "SELECT * FROM products WHERE is_active=1"
    params = []
    if search:
        brand_col = "COALESCE(brand,'')"
        name_te_col = "COALESCE(name_te,'')"
        desc_te_col = "COALESCE(description_te,'')"
        sku_col = "COALESCE(sku,'')"
        sql += f" AND ({_ilike('name')} OR {_ilike('description')} OR {_ilike('category')} OR {_ilike(brand_col)} OR {_ilike(name_te_col)} OR {_ilike(desc_te_col)} OR {_ilike(sku_col)})"
        term = f"%{i18n.normalize_search_text(search)}%"
        params.extend([term, term, term, term, term, term, term])
    if category:
        sql += " AND category=?"
        params.append(category)
    if min_price is not None:
        sql += " AND price>=?"
        params.append(min_price)
    if max_price is not None:
        sql += " AND price<=?"
        params.append(max_price)
    order = {
        "newest": "id DESC", "oldest": "id ASC",
        "price_low": "price ASC", "price_high": "price DESC",
        "name": _ci_order("name", "ASC")
    }.get(sort)
    if order is None:
        raise HTTPException(status_code=422, detail="sort must be newest, oldest, price_low, price_high, or name")
    sql += " ORDER BY " + order
    products = [enrich_product_with_variants(p) for p in fetch_all(sql, tuple(params))]
    return {"status": "success", "total": len(products), "products": products}


@app.get("/api/products/{product_id}")
def get_product(product_id: int):
    product = get_product_by_id(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"status": "success", "product": enrich_product_with_variants(product)}


@app.get("/api/products/{product_id}/variants")
def list_public_product_variants(product_id: int):
    product = get_product_by_id(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    variants = fetch_all(
        "SELECT * FROM product_variants WHERE product_id=? AND is_active=1 ORDER BY is_default DESC, id ASC",
        (product_id,)
    )
    return {"status": "success", "product_id": product_id, "variants": variants}


@app.post("/api/products", status_code=201)
def create_product(data: ProductCreate, admin=Depends(require_permission("products.create"))):
    _validate_mrp_and_price(data.price, data.mrp)
    sku = _clean_optional_text(data.sku)
    brand = _clean_optional_text(data.brand)
    image_url = _clean_optional_text(data.image_url)
    name_te = _clean_optional_text(data.name_te)
    description_te = _clean_optional_text(data.description_te)
    unit = data.unit.strip()
    category = data.category.strip()
    if sku and fetch_one("SELECT id FROM product_variants WHERE sku=?", (sku,)):
        raise HTTPException(status_code=409, detail="A variant with this SKU already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        pid = db_adapter.insert_returning_id(conn, """
            INSERT INTO products(name,description,price,category,stock,brand,image_url,mrp,unit,sku,name_te,description_te,is_active)
            VALUES(?,?,?,?,0,?,?,?,?,?,?,?,1)
        """, (data.name.strip(), data.description, data.price, category,
              brand, image_url, data.mrp, unit, sku, name_te, description_te))
        vid = db_adapter.insert_returning_id(conn, """
            INSERT INTO product_variants(product_id,sku,variant_name,unit,mrp,price,stock,is_default,is_active)
            VALUES(?,?,?,?,?,?,0,1,1)
        """, (pid, sku, "Standard", unit, data.mrp, data.price))
        if data.stock > 0:
            apply_variant_stock_movement(
                conn, variant_id=vid, movement_type="restock",
                quantity_change=data.stock, reason="Initial product stock",
                created_by=admin["id"]
            )
        conn.execute("INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING", (category,))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error creating product")
        raise HTTPException(status_code=500, detail="Could not create product")
    finally:
        conn.close()
    product = enrich_product_with_variants(get_product_by_id(pid))
    return {"status": "success", "message": "Product added successfully", "product": product}


@app.put("/api/products/{product_id}")
def edit_product(product_id: int, data: ProductUpdate, admin=Depends(require_permission("products.update"))):
    _validate_mrp_and_price(data.price, data.mrp)
    product = update_product(product_id, data.name.strip(), data.description, data.price, data.category.strip(), data.stock)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if data.name_te is not None or data.description_te is not None:
        execute(
            "UPDATE products SET name_te=COALESCE(?, name_te), description_te=COALESCE(?, description_te) WHERE id=?",
            (_clean_optional_text(data.name_te), _clean_optional_text(data.description_te), product_id),
        )
        product = get_product_by_id(product_id)
    execute("INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING", (data.category.strip(),))
    return {"status": "success", "message": "Product updated successfully", "product": enrich_product_with_variants(product)}


@app.delete("/api/products/{product_id}")
def remove_product(product_id: int, admin=Depends(require_permission("products.deactivate"))):
    if not delete_product(product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return {"status": "success", "message": "Product archived successfully", "product_id": product_id}


@app.get("/api/categories")
def list_categories():
    return {"status": "success", "categories": fetch_all(f"SELECT * FROM categories ORDER BY {_ci_order('name', 'ASC')}")}


@app.get("/api/admin/categories")
def admin_list_categories(admin=Depends(require_any_permission("products.view", "categories.manage"))):
    rows = fetch_all(f"""
        SELECT c.id, c.name, c.description, c.name_te, c.description_te,
               COUNT(p.id) AS product_count
        FROM categories c
        LEFT JOIN products p ON LOWER(TRIM(p.category)) = LOWER(TRIM(c.name))
        GROUP BY c.id
        ORDER BY {_ci_order('c.name', 'ASC')}
    """)
    return {"status": "success", "categories": rows}


@app.post("/api/admin/categories", status_code=201)
def admin_create_category(data: CategoryInput, admin=Depends(require_permission("categories.manage"))):
    name = data.name.strip()
    description = _clean_optional_text(data.description)
    name_te = _clean_optional_text(data.name_te)
    description_te = _clean_optional_text(data.description_te)
    if fetch_one(f"SELECT id FROM categories WHERE {_ci_eq('name')}", (name,)):
        raise HTTPException(status_code=409, detail="Category already exists")
    res = execute(
        "INSERT INTO categories(name, description, name_te, description_te) VALUES(?, ?, ?, ?)",
        (name, description, name_te, description_te),
    )
    return {"status": "success", "category": fetch_one("SELECT * FROM categories WHERE id=?", (res["lastrowid"],))}


@app.put("/api/admin/categories/{category_id}")
def admin_update_category(category_id: int, data: CategoryInput, admin=Depends(require_permission("categories.manage"))):
    name = data.name.strip()
    description = _clean_optional_text(data.description)
    name_te = _clean_optional_text(data.name_te)
    description_te = _clean_optional_text(data.description_te)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Category not found")
        dup = conn.execute(f"SELECT id FROM categories WHERE {_ci_eq('name')} AND id<>?", (name, category_id)).fetchone()
        if dup is not None:
            raise HTTPException(status_code=409, detail="Another category with this name already exists")
        conn.execute(
            "UPDATE categories SET name=?, description=?, name_te=?, description_te=? WHERE id=?",
            (name, description, name_te, description_te, category_id),
        )
        if existing["name"] != name:
            conn.execute(f"UPDATE products SET category=? WHERE {_ci_eq('category')}", (name, existing["name"]))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error updating category_id=%s", category_id)
        raise HTTPException(status_code=500, detail="Could not update category")
    finally:
        conn.close()
    return {"status": "success", "category": fetch_one("SELECT * FROM categories WHERE id=?", (category_id,))}


# --------------------------- Admin Grocery Product & Variant APIs ---------------------------

@app.get("/api/admin/products")
def admin_list_products(admin=Depends(require_permission("products.view"))):
    rows = fetch_all("SELECT * FROM products ORDER BY id DESC")
    products = [enrich_product_with_variants(p, include_inactive_variants=True) for p in rows]
    return {"status": "success", "total": len(products), "products": products}


@app.get("/api/admin/products/{product_id}")
def admin_get_product(product_id: int, admin=Depends(require_permission("products.view"))):
    product = fetch_one("SELECT * FROM products WHERE id=?", (product_id,))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"status": "success", "product": enrich_product_with_variants(product, include_inactive_variants=True)}


@app.post("/api/admin/products", status_code=201)
def admin_create_product(data: AdminProductCreate, admin=Depends(require_permission("products.create"))):
    _validate_mrp_and_price(data.price, data.mrp)
    sku = _clean_optional_text(data.sku)
    brand = _clean_optional_text(data.brand)
    image_url = _clean_optional_text(data.image_url)
    unit = data.unit.strip()
    category = data.category.strip()
    if sku and fetch_one("SELECT id FROM product_variants WHERE sku=?", (sku,)):
        raise HTTPException(status_code=409, detail="A variant with this SKU already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        pid = db_adapter.insert_returning_id(conn, """
            INSERT INTO products(name,description,name_te,description_te,price,category,stock,brand,image_url,mrp,unit,sku,is_active)
            VALUES(?,?,?,?,?,?,0,?,?,?,?,?,?)
        """, (data.name.strip(), data.description, _clean_optional_text(data.name_te), _clean_optional_text(data.description_te), data.price, category,
              brand, image_url, data.mrp, unit, sku, int(data.is_active)))
        conn.execute("""
            INSERT INTO product_variants(product_id,sku,variant_name,unit,mrp,price,stock,low_stock_threshold,is_default,is_active)
            VALUES(?,?,?,?,?,?,0,?,1,?)
        """, (pid, sku, "Standard", unit, data.mrp, data.price, data.low_stock_threshold, int(data.is_active)))
        conn.execute("INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING", (category,))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error creating admin product")
        raise HTTPException(status_code=500, detail="Could not create product")
    finally:
        conn.close()
    product = fetch_one("SELECT * FROM products WHERE id=?", (pid,))
    return {
        "status": "success",
        "message": "Product created successfully",
        "product": enrich_product_with_variants(product, include_inactive_variants=True),
    }


@app.put("/api/admin/products/{product_id}")
def admin_update_product(product_id: int, data: AdminProductUpdate, admin=Depends(require_permission("products.update"))):
    existing = fetch_one("SELECT * FROM products WHERE id=?", (product_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Product not found")
    brand = _clean_optional_text(data.brand)
    image_url = _clean_optional_text(data.image_url)
    unit = data.unit.strip()
    category = data.category.strip()
    # Preserve existing stock, price, and variant prices.
    execute("""
        UPDATE products
        SET name=?, description=?, name_te=?, description_te=?, category=?, brand=?, image_url=?, unit=?, is_active=?
        WHERE id=?
    """, (data.name.strip(), data.description, _clean_optional_text(data.name_te), _clean_optional_text(data.description_te), category, brand, image_url, unit, int(data.is_active), product_id))
    execute("INSERT INTO categories(name) VALUES(?) ON CONFLICT DO NOTHING", (category,))
    updated = fetch_one("SELECT * FROM products WHERE id=?", (product_id,))
    return {
        "status": "success",
        "message": "Product metadata updated successfully",
        "product": enrich_product_with_variants(updated, include_inactive_variants=True),
    }


@app.patch("/api/admin/products/{product_id}/status")
def admin_toggle_product_status(product_id: int, data: StatusToggleInput, admin=Depends(require_permission("products.deactivate"))):
    existing = fetch_one("SELECT id FROM products WHERE id=?", (product_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Product not found")
    execute("UPDATE products SET is_active=? WHERE id=?", (int(data.is_active), product_id))
    updated = fetch_one("SELECT * FROM products WHERE id=?", (product_id,))
    return {
        "status": "success",
        "message": "Product status updated",
        "product": enrich_product_with_variants(updated, include_inactive_variants=True),
    }


@app.get("/api/admin/products/{product_id}/variants")
def admin_list_variants(product_id: int, admin=Depends(require_permission("variants.view"))):
    if fetch_one("SELECT id FROM products WHERE id=?", (product_id,)) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    variants = fetch_all(
        "SELECT * FROM product_variants WHERE product_id=? ORDER BY is_default DESC, id ASC",
        (product_id,)
    )
    return {"status": "success", "product_id": product_id, "variants": variants}


@app.get("/api/admin/products/{product_id}/variants/{variant_id}")
def admin_get_variant(product_id: int, variant_id: int, admin=Depends(require_permission("variants.view"))):
    variant = fetch_one(
        "SELECT * FROM product_variants WHERE id=? AND product_id=?",
        (variant_id, product_id)
    )
    if variant is None:
        raise HTTPException(status_code=404, detail="Product variant not found")
    return {"status": "success", "variant": variant}


@app.post("/api/admin/products/{product_id}/variants", status_code=201)
def admin_create_variant(product_id: int, data: VariantCreate, admin=Depends(require_permission("variants.manage"))):
    product = fetch_one("SELECT id,is_active FROM products WHERE id=?", (product_id,))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if not product["is_active"] and data.is_active:
        raise HTTPException(status_code=409, detail="Cannot add an active variant to an inactive product")
    _validate_mrp_and_price(data.price, data.mrp)
    sku = _clean_optional_text(data.sku)
    if sku and fetch_one("SELECT id FROM product_variants WHERE sku=?", (sku,)):
        raise HTTPException(status_code=409, detail="A variant with this SKU already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if data.is_default:
            conn.execute("UPDATE product_variants SET is_default=0 WHERE product_id=?", (product_id,))
        vid = db_adapter.insert_returning_id(conn, """
            INSERT INTO product_variants(product_id,sku,variant_name,unit,mrp,price,stock,low_stock_threshold,is_default,is_active)
            VALUES(?,?,?,?,?,?,0,?,?,?)
        """, (product_id, sku, data.variant_name.strip(), data.unit.strip(), data.mrp,
              data.price, data.low_stock_threshold, int(data.is_default), int(data.is_active)))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error creating variant for product_id=%s", product_id)
        raise HTTPException(status_code=500, detail="Could not create product variant")
    finally:
        conn.close()
    return {"status": "success", "message": "Variant created", "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (vid,))}


@app.put("/api/admin/products/{product_id}/variants/{variant_id}")
def admin_update_variant(product_id: int, variant_id: int, data: VariantUpdate, admin=Depends(require_permission("variants.manage"))):
    product = fetch_one("SELECT id,is_active FROM products WHERE id=?", (product_id,))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    existing = fetch_one("SELECT * FROM product_variants WHERE id=? AND product_id=?", (variant_id, product_id))
    if existing is None:
        raise HTTPException(status_code=404, detail="Product variant not found")
    if not product["is_active"] and data.is_active:
        raise HTTPException(status_code=409, detail="Cannot activate a variant under an inactive product")
    _validate_mrp_and_price(data.price, data.mrp)
    sku = _clean_optional_text(data.sku)
    if sku and fetch_one("SELECT id FROM product_variants WHERE sku=? AND id<>?", (sku, variant_id)):
        raise HTTPException(status_code=409, detail="A variant with this SKU already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if data.is_default:
            conn.execute("UPDATE product_variants SET is_default=0 WHERE product_id=?", (product_id,))
        # Preserve existing variant stock.
        conn.execute("""
            UPDATE product_variants
            SET sku=?, variant_name=?, unit=?, mrp=?, price=?, low_stock_threshold=?, is_default=?, is_active=?
            WHERE id=? AND product_id=?
        """, (sku, data.variant_name.strip(), data.unit.strip(), data.mrp, data.price,
              data.low_stock_threshold, int(data.is_default), int(data.is_active), variant_id, product_id))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error updating variant_id=%s", variant_id)
        raise HTTPException(status_code=500, detail="Could not update product variant")
    finally:
        conn.close()
    return {"status": "success", "message": "Variant updated", "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (variant_id,))}


@app.patch("/api/admin/products/{product_id}/variants/{variant_id}/status")
def admin_toggle_variant_status(product_id: int, variant_id: int, data: StatusToggleInput, admin=Depends(require_permission("variants.manage"))):
    product = fetch_one("SELECT id,is_active FROM products WHERE id=?", (product_id,))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    existing = fetch_one("SELECT id FROM product_variants WHERE id=? AND product_id=?", (variant_id, product_id))
    if existing is None:
        raise HTTPException(status_code=404, detail="Product variant not found")
    if data.is_active and not product["is_active"]:
        raise HTTPException(status_code=409, detail="Cannot activate a variant under an inactive product")
    execute("UPDATE product_variants SET is_active=? WHERE id=? AND product_id=?",
            (int(data.is_active), variant_id, product_id))
    return {"status": "success", "message": "Variant status updated", "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (variant_id,))}


# --------------------------- Addresses ---------------------------

@app.post("/api/addresses", status_code=201)
def add_address(data: AddressInput, user=Depends(get_current_user)):
    if data.is_default:
        execute("UPDATE addresses SET is_default=0 WHERE user_id=?", (user["id"],))
    result = execute("""
        INSERT INTO addresses(user_id,full_name,phone,line1,line2,city,state,postal_code,country,is_default)
        VALUES(?,?,?,?,?,?,?,?,?,?)
    """, (user["id"], data.full_name, data.phone, data.line1, data.line2, data.city,
          data.state, data.postal_code, data.country, int(data.is_default)))
    address = fetch_one("SELECT * FROM addresses WHERE id=?", (result["lastrowid"],))
    return {"status": "success", "address": address}


@app.get("/api/addresses")
def list_addresses(user=Depends(get_current_user)):
    return {"status": "success", "addresses": fetch_all(
        "SELECT * FROM addresses WHERE user_id=? ORDER BY is_default DESC,id DESC", (user["id"],)
    )}


@app.put("/api/addresses/{address_id}")
def edit_address(address_id: int, data: AddressInput, user=Depends(get_current_user)):
    existing = fetch_one("SELECT id FROM addresses WHERE id=? AND user_id=?", (address_id, user["id"]))
    if existing is None:
        raise HTTPException(status_code=404, detail="Address not found")
    if data.is_default:
        execute("UPDATE addresses SET is_default=0 WHERE user_id=?", (user["id"],))
    execute("""
        UPDATE addresses SET full_name=?,phone=?,line1=?,line2=?,city=?,state=?,
        postal_code=?,country=?,is_default=? WHERE id=? AND user_id=?
    """, (data.full_name, data.phone, data.line1, data.line2, data.city, data.state,
          data.postal_code, data.country, int(data.is_default), address_id, user["id"]))
    return {"status": "success", "address": fetch_one("SELECT * FROM addresses WHERE id=?", (address_id,))}


@app.delete("/api/addresses/{address_id}")
def remove_address(address_id: int, user=Depends(get_current_user)):
    result = execute("DELETE FROM addresses WHERE id=? AND user_id=?", (address_id, user["id"]))
    if result["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="Address not found")
    return {"status": "success", "message": "Address deleted"}


# --------------------------- Cart ---------------------------

@app.get("/api/cart")
def view_cart(user=Depends(get_current_user)):
    return {"status": "success", **calculate_cart(user["id"])}


@app.post("/api/cart/items", status_code=201)
def add_cart_item(data: CartItemInput, user=Depends(get_current_user)):
    _, variant = _resolve_active_variant(data.product_id, data.variant_id)
    vid = variant["id"]
    current = fetch_one(
        "SELECT quantity FROM cart_items WHERE user_id=? AND product_id=? AND COALESCE(variant_id, 0)=?",
        (user["id"], data.product_id, vid)
    )
    new_quantity = data.quantity + (current["quantity"] if current else 0)
    if new_quantity > variant["stock"]:
        raise HTTPException(status_code=409, detail=f"Only {variant['stock']} units are currently in stock")
    execute("""
        INSERT INTO cart_items(user_id,product_id,variant_id,quantity) VALUES(?,?,?,?)
        ON CONFLICT(user_id,product_id,COALESCE(variant_id, 0)) DO UPDATE SET quantity=excluded.quantity
    """, (user["id"], data.product_id, vid, new_quantity))
    return {"status": "success", "message": "Cart updated", **calculate_cart(user["id"])}


@app.put("/api/cart/items/{cart_item_id}")
def update_cart_item(cart_item_id: int, data: CartQuantityInput, user=Depends(get_current_user)):
    item = fetch_one("""
        SELECT c.id, c.product_id, pv.id AS variant_id, pv.stock
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        JOIN product_variants pv ON pv.id = COALESCE(
            c.variant_id,
            (SELECT id FROM product_variants
             WHERE product_id = c.product_id AND is_active = 1
             ORDER BY is_default DESC, id ASC LIMIT 1)
        )
        WHERE c.id=? AND c.user_id=? AND p.is_active=1 AND pv.is_active=1
    """, (cart_item_id, user["id"]))
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")
    if data.quantity > item["stock"]:
        raise HTTPException(status_code=409, detail=f"Only {item['stock']} units are in stock")
    execute("UPDATE cart_items SET quantity=?, variant_id=? WHERE id=?",
            (data.quantity, item["variant_id"], cart_item_id))
    return {"status": "success", **calculate_cart(user["id"])}


@app.delete("/api/cart/items/{cart_item_id}")
def remove_cart_item(cart_item_id: int, user=Depends(get_current_user)):
    result = execute("DELETE FROM cart_items WHERE id=? AND user_id=?", (cart_item_id, user["id"]))
    if result["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="Cart item not found")
    return {"status": "success", "message": "Item removed", **calculate_cart(user["id"])}


@app.delete("/api/cart")
def clear_cart(user=Depends(get_current_user)):
    execute("DELETE FROM cart_items WHERE user_id=?", (user["id"],))
    return {"status": "success", "message": "Cart cleared"}


# --------------------------- Wishlist ---------------------------

@app.get("/api/wishlist")
def view_wishlist(user=Depends(get_current_user)):
    items = fetch_all("""
        SELECT w.id AS wishlist_item_id,p.* FROM wishlist_items w
        JOIN products p ON p.id=w.product_id
        WHERE w.user_id=? AND p.is_active=1 ORDER BY w.id DESC
    """, (user["id"],))
    return {"status": "success", "total": len(items), "items": items}


@app.post("/api/wishlist/{product_id}", status_code=201)
def add_wishlist(product_id: int, user=Depends(get_current_user)):
    if get_product_by_id(product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    execute("INSERT INTO wishlist_items(user_id,product_id) VALUES(?,?) ON CONFLICT DO NOTHING",
            (user["id"], product_id))
    return {"status": "success", "message": "Product saved to wishlist"}


@app.delete("/api/wishlist/{product_id}")
def remove_wishlist(product_id: int, user=Depends(get_current_user)):
    result = execute("DELETE FROM wishlist_items WHERE user_id=? AND product_id=?",
                     (user["id"], product_id))
    if result["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="Wishlist item not found")
    return {"status": "success", "message": "Product removed from wishlist"}


# --------------------------- Checkout and orders ---------------------------

def _resolve_delivery_area_for_address(address: dict):
    """Match an address against active configured delivery_areas without inventing coverage."""
    pin = str(address.get("postal_code") or "").strip()
    city = str(address.get("city") or "").strip().lower()
    line2 = str(address.get("line2") or "").strip().lower()
    if not pin:
        return None
    candidates = fetch_all(
        "SELECT * FROM delivery_areas WHERE is_active=1 AND TRIM(postal_code)=? ORDER BY id ASC",
        (pin,)
    )
    if not candidates:
        return None
    # 1. Exact match on line2 (village/locality) or city
    for area in candidates:
        aname = str(area["area_name"] or "").strip().lower()
        if line2 and line2 == aname:
            return area
        if city and city == aname:
            return area
    # 2. Match Medak Town when address city is 'medak' and line2 is empty or also 'medak'
    if city == "medak":
        for area in candidates:
            if str(area["area_name"] or "").strip().lower() == "medak town":
                if not line2 or line2 == "medak" or line2 == "medak town":
                    return area
    return None


def _compute_delivery_charge(fulfillment_type: str, subtotal: float, address: Optional[dict] = None):
    if fulfillment_type == "store_pickup":
        return 0.0, None
    area = _resolve_delivery_area_for_address(address or {})
    if area is None:
        raise HTTPException(
            status_code=409,
            detail="Home delivery is not currently available for your address area/PIN code. Please choose a serviceable area or Store Pickup."
        )
    threshold = area.get("free_delivery_above")
    if threshold is not None and subtotal >= float(threshold):
        return 0.0, area
    return round(float(area["delivery_charge"]), 2), area


@app.get("/api/delivery-areas")
def list_public_delivery_areas():
    return {
        "status": "success",
        "delivery_areas": fetch_all(
            "SELECT id, area_name, area_name_te, city, postal_code, delivery_charge, free_delivery_above, notes "
            f"FROM delivery_areas WHERE is_active=1 ORDER BY {_ci_order('area_name', 'ASC')}"
        ),
    }


@app.get("/api/admin/delivery-areas")
def admin_list_delivery_areas(admin=Depends(require_permission("delivery.view"))):
    return {
        "status": "success",
        "delivery_areas": fetch_all(
            f"SELECT * FROM delivery_areas ORDER BY is_active DESC, {_ci_order('area_name', 'ASC')}"
        ),
    }


@app.post("/api/admin/delivery-areas", status_code=201)
def admin_create_delivery_area(data: DeliveryAreaInput, admin=Depends(require_permission("delivery.manage"))):
    area_name = data.area_name.strip()
    city = data.city.strip()
    pin = data.postal_code.strip()
    if len(area_name) < 2 or len(city) < 2 or len(pin) < 4:
        raise HTTPException(status_code=422, detail="area_name (min 2), city (min 2), and postal_code (min 4) are required")
    if len(area_name) < 2 or len(city) < 2 or len(pin) < 4:
        raise HTTPException(status_code=422, detail="area_name (min 2), city (min 2), and postal_code (min 4) are required")
    existing = fetch_one(
        "SELECT id FROM delivery_areas WHERE LOWER(TRIM(area_name))=LOWER(?) AND TRIM(postal_code)=?",
        (area_name, pin)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="This delivery area and PIN code already exist")
    res = execute("""
        INSERT INTO delivery_areas(area_name, area_name_te, city, postal_code, delivery_charge, free_delivery_above, is_active, notes)
        VALUES(?,?,?,?,?,?,?,?)
    """, (area_name, _clean_optional_text(data.area_name_te), city, pin, round(float(data.delivery_charge), 2),
          round(float(data.free_delivery_above), 2) if data.free_delivery_above is not None else None,
          int(data.is_active), _clean_optional_text(data.notes)))
    return {"status": "success", "delivery_area": fetch_one("SELECT * FROM delivery_areas WHERE id=?", (res["lastrowid"],))}


@app.put("/api/admin/delivery-areas/{area_id}")
def admin_update_delivery_area(area_id: int, data: DeliveryAreaInput, admin=Depends(require_permission("delivery.manage"))):
    existing = fetch_one("SELECT id FROM delivery_areas WHERE id=?", (area_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Delivery area not found")
    area_name = data.area_name.strip()
    city = data.city.strip()
    pin = data.postal_code.strip()
    if len(area_name) < 2 or len(city) < 2 or len(pin) < 4:
        raise HTTPException(status_code=422, detail="area_name (min 2), city (min 2), and postal_code (min 4) are required")
    dup = fetch_one(
        "SELECT id FROM delivery_areas WHERE LOWER(TRIM(area_name))=LOWER(?) AND TRIM(postal_code)=? AND id<>?",
        (area_name, pin, area_id)
    )
    if dup is not None:
        raise HTTPException(status_code=409, detail="Another delivery area with this name and PIN code already exists")
    execute("""
        UPDATE delivery_areas
        SET area_name=?, area_name_te=?, city=?, postal_code=?, delivery_charge=?, free_delivery_above=?, is_active=?, notes=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (area_name, _clean_optional_text(data.area_name_te), city, pin, round(float(data.delivery_charge), 2),
          round(float(data.free_delivery_above), 2) if data.free_delivery_above is not None else None,
          int(data.is_active), _clean_optional_text(data.notes), area_id))
    return {"status": "success", "delivery_area": fetch_one("SELECT * FROM delivery_areas WHERE id=?", (area_id,))}


@app.put("/api/admin/delivery-areas/{area_id}/status")
def admin_toggle_delivery_area_status(area_id: int, data: DeliveryAreaStatusInput, admin=Depends(require_permission("delivery.manage"))):
    existing = fetch_one("SELECT id FROM delivery_areas WHERE id=?", (area_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Delivery area not found")
    execute(
        "UPDATE delivery_areas SET is_active=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (int(data.is_active), area_id)
    )
    return {"status": "success", "delivery_area": fetch_one("SELECT * FROM delivery_areas WHERE id=?", (area_id,))}


@app.get("/api/cart/delivery-quote")
def get_delivery_quote(
    fulfillment_type: Literal["home_delivery", "store_pickup"] = "home_delivery",
    address_id: Optional[int] = None,
    user=Depends(get_current_user),
):
    cart = calculate_cart(user["id"])
    subtotal = float(cart["subtotal"])
    if fulfillment_type == "store_pickup":
        return {
            "status": "success",
            "serviceable": True,
            "delivery_charge": 0.0,
            "subtotal": subtotal,
            "estimated_total": subtotal,
            "matched_area": None,
            "message": "Free Store Pickup at Sri Sai Balaji Kirana & General Stores, Medak.",
        }
    if address_id is None:
        return {
            "status": "success",
            "serviceable": False,
            "delivery_charge": 0.0,
            "subtotal": subtotal,
            "estimated_total": subtotal,
            "matched_area": None,
            "message": "Select a delivery address to check serviceability and delivery charge.",
        }
    address = fetch_one("SELECT * FROM addresses WHERE id=? AND user_id=?", (address_id, user["id"]))
    if address is None:
        raise HTTPException(status_code=404, detail="Delivery address not found")
    area = _resolve_delivery_area_for_address(address)
    if area is None:
        return {
            "status": "success",
            "serviceable": False,
            "delivery_charge": 0.0,
            "subtotal": subtotal,
            "estimated_total": subtotal,
            "matched_area": None,
            "message": "Home delivery is not currently available for this area / PIN code.",
        }
    threshold = area.get("free_delivery_above")
    charge = 0.0 if (threshold is not None and subtotal >= float(threshold)) else round(float(area["delivery_charge"]), 2)
    return {
        "status": "success",
        "serviceable": True,
        "delivery_charge": charge,
        "subtotal": subtotal,
        "estimated_total": round(subtotal + charge, 2),
        "matched_area": area,
        "message": f"Serviceable ({area['area_name']} - {area['postal_code']}).",
    }


IST_TZ = timezone(timedelta(hours=5, minutes=30))


def _get_loyalty_settings(conn=None):
    if conn is not None:
        row = conn.execute("SELECT * FROM loyalty_settings WHERE id=1").fetchone()
        return dict(row) if row is not None else None
    return fetch_one("SELECT * FROM loyalty_settings WHERE id=1")


def _get_customer_loyalty_balance(conn, user_id: int, expiry_days: Optional[int] = None) -> int:
    if expiry_days is not None and expiry_days > 0:
        cutoff = (datetime.now(IST_TZ) - timedelta(days=int(expiry_days))).strftime("%Y-%m-%d %H:%M:%S")
        earned = conn.execute(
            f"SELECT COALESCE(SUM(points_change), 0) FROM loyalty_ledger WHERE user_id=? AND entry_type='earn' AND {_ist_ts('created_at')} >= {_ts_param()}",
            (user_id, cutoff)
        ).fetchone()[0]
        spent_or_rev = conn.execute(
            "SELECT COALESCE(SUM(points_change), 0) FROM loyalty_ledger WHERE user_id=? AND entry_type<>'earn'",
            (user_id,)
        ).fetchone()[0]
        return max(0, int(earned) + int(spent_or_rev))
    row = conn.execute(
        "SELECT COALESCE(SUM(points_change), 0) FROM loyalty_ledger WHERE user_id=?",
        (user_id,)
    ).fetchone()
    return max(0, int(row[0]))


def _evaluate_promo_and_loyalty(
    conn,
    *,
    channel: str,
    customer_id: Optional[int],
    items: list[dict],
    subtotal: float,
    discount_id: Optional[int] = None,
    discount_code: Optional[str] = None,
    redeem_points: int = 0,
):
    promo_discount = 0.0
    discount_row = None
    code_clean = discount_code.strip() if discount_code and discount_code.strip() else None

    if discount_id is not None or code_clean is not None:
        if discount_id is not None:
            discount_row = conn.execute("SELECT * FROM discounts WHERE id=?", (discount_id,)).fetchone()
        else:
            discount_row = conn.execute(
                f"SELECT * FROM discounts WHERE {_ci_eq('code')}",
                (code_clean,)
            ).fetchone()
        if discount_row is None:
            raise HTTPException(status_code=404, detail="Discount offer not found")
        if not discount_row["is_active"]:
            raise HTTPException(status_code=409, detail="This discount offer is inactive")
        if discount_row["channel"] not in (channel, "both"):
            raise HTTPException(status_code=409, detail=f"This offer is not valid for {channel} purchases")

        today_ist = datetime.now(IST_TZ).date().isoformat()
        if discount_row["start_date"] and today_ist < discount_row["start_date"]:
            raise HTTPException(status_code=409, detail="This discount offer has not started yet")
        if discount_row["end_date"] and today_ist > discount_row["end_date"]:
            raise HTTPException(status_code=409, detail="This discount offer has expired")
        if discount_row["max_uses"] is not None and int(discount_row["used_count"]) >= int(discount_row["max_uses"]):
            raise HTTPException(status_code=409, detail="This discount offer has reached its usage limit")

        if discount_row["customer_id"] is not None:
            if customer_id is None or int(customer_id) != int(discount_row["customer_id"]):
                raise HTTPException(status_code=403, detail="This offer is restricted to a specific customer")

        cat = discount_row["discount_category"]
        if cat in ("customer_product", "product_offer"):
            targets = conn.execute(
                "SELECT product_id, variant_id FROM discount_targets WHERE discount_id=?",
                (discount_row["id"],)
            ).fetchall()
            target_pairs = [(t["product_id"], t["variant_id"]) for t in targets]
            if not target_pairs and discount_row["product_id"] is not None:
                target_pairs.append((discount_row["product_id"], discount_row["variant_id"]))

            eligible_subtotal = 0.0
            eligible_qty = 0
            for it in items:
                matched = False
                for t_pid, t_vid in target_pairs:
                    if int(it["product_id"]) == int(t_pid) and (t_vid is None or int(it["variant_id"]) == int(t_vid)):
                        matched = True
                        break
                if matched:
                    eligible_subtotal = round(eligible_subtotal + float(it["line_total"]), 2)
                    eligible_qty += int(it["quantity"])
            if eligible_qty == 0:
                raise HTTPException(status_code=409, detail="No eligible products in bill for this offer")
        else:
            eligible_subtotal = round(float(subtotal), 2)
            eligible_qty = sum(int(it["quantity"]) for it in items)

        if eligible_qty < int(discount_row["min_quantity"]):
            raise HTTPException(
                status_code=409,
                detail=f"Minimum quantity of {discount_row['min_quantity']} required for this offer"
            )
        if eligible_subtotal < float(discount_row["min_purchase_amount"]):
            raise HTTPException(
                status_code=409,
                detail=f"Minimum eligible purchase of Rs. {float(discount_row['min_purchase_amount']):.2f} required"
            )

        if discount_row["discount_type"] == "percentage":
            promo_discount = round(eligible_subtotal * (float(discount_row["discount_value"]) / 100.0), 2)
        else:
            promo_discount = round(min(float(discount_row["discount_value"]), eligible_subtotal), 2)

        if discount_row["max_discount_amount"] is not None:
            promo_discount = min(promo_discount, round(float(discount_row["max_discount_amount"]), 2))
        promo_discount = round(min(promo_discount, float(subtotal)), 2)

    loyalty_discount = 0.0
    points_to_redeem = int(redeem_points or 0)
    if points_to_redeem > 0:
        if customer_id is None:
            raise HTTPException(status_code=400, detail="Select a registered customer to redeem loyalty points")
        settings = _get_loyalty_settings(conn)
        if not settings or not settings["redemption_enabled"]:
            raise HTTPException(status_code=409, detail="Loyalty point redemption is currently disabled")
        if promo_discount > 0 and not settings["allow_combine_with_discount"]:
            raise HTTPException(status_code=409, detail="Loyalty points cannot be combined with a promotional discount")
        balance = _get_customer_loyalty_balance(conn, customer_id, settings.get("points_expiry_days"))
        if balance < int(settings["min_points_to_redeem"]):
            raise HTTPException(
                status_code=409,
                detail=f"Minimum {settings['min_points_to_redeem']} points required to redeem"
            )
        if points_to_redeem > balance:
            raise HTTPException(status_code=409, detail=f"Insufficient loyalty points (available: {balance})")

        remaining_bill = round(max(0.0, float(subtotal) - promo_discount), 2)
        raw_val = round(points_to_redeem * float(settings["point_value_rupees"]), 2)
        max_pct_val = round(remaining_bill * (float(settings["max_redeem_percent"]) / 100.0), 2)
        cap = min(remaining_bill, max_pct_val)
        if settings["max_redeem_amount"] is not None:
            cap = min(cap, round(float(settings["max_redeem_amount"]), 2))
        if raw_val > cap:
            raise HTTPException(
                status_code=409,
                detail=f"Loyalty redemption exceeds allowed maximum of Rs. {cap:.2f} for this bill"
            )
        loyalty_discount = raw_val

    return {
        "discount_row": dict(discount_row) if discount_row is not None else None,
        "promo_discount": promo_discount,
        "loyalty_points_redeemed": points_to_redeem,
        "loyalty_discount": loyalty_discount,
        "total_discount": round(promo_discount + loyalty_discount, 2),
    }


def _commit_promo_and_loyalty_redemption(
    conn,
    *,
    eval_res: dict,
    channel: str,
    customer_id: Optional[int],
    order_id: Optional[int] = None,
    sale_id: Optional[int] = None,
    actor_id: Optional[int] = None,
):
    d_row = eval_res.get("discount_row")
    if d_row is not None:
        upd = conn.execute(
            "UPDATE discounts SET used_count = used_count + 1, updated_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND is_active=1 AND (max_uses IS NULL OR used_count < max_uses)",
            (d_row["id"],)
        )
        if upd.rowcount != 1:
            raise HTTPException(status_code=409, detail="Discount offer is no longer available or reached usage limit")
        conn.execute("""
            INSERT INTO discount_redemptions(discount_id,user_id,order_id,in_store_sale_id,channel,discount_amount,discount_name_snapshot)
            VALUES(?,?,?,?,?,?,?)
        """, (d_row["id"], customer_id, order_id, sale_id, channel, eval_res["promo_discount"], d_row["name"]))

    pts = int(eval_res.get("loyalty_points_redeemed") or 0)
    if pts > 0 and customer_id is not None:
        ref_key = f"redeem:order:{order_id}" if order_id is not None else f"redeem:pos:{sale_id}"
        conn.execute("""
            INSERT INTO loyalty_ledger(user_id,entry_type,points_change,rupee_value,order_id,in_store_sale_id,reference_key,reason,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (customer_id, "redeem", -pts, eval_res["loyalty_discount"], order_id, sale_id, ref_key,
              f"Redeemed on {channel} bill", actor_id))
        bal = _get_customer_loyalty_balance(conn, customer_id)
        enqueue_notification(
            conn,
            user_id=customer_id,
            notification_type="loyalty_redeemed",
            title=f"Redeemed {pts} Loyalty Points",
            message=f"You redeemed {pts} loyalty points worth Rs. {eval_res['loyalty_discount']:.2f}. Current balance: {bal} points.",
            category="transactional",
            related_entity_type="loyalty",
            related_entity_id=order_id or sale_id,
            action_url=f"/orders/{order_id}" if order_id is not None else "/",
            idempotency_key=f"notif:{ref_key}",
            template_key="loyalty_redeemed",
            template_vars={"points": pts, "rupee_value": f"{eval_res['loyalty_discount']:.2f}", "balance": bal},
        )


def _maybe_award_loyalty_points_for_order(conn, order_id: int, actor_id: Optional[int] = None):
    settings = _get_loyalty_settings(conn)
    if not settings or not settings["earning_enabled"] or settings["earning_channel"] not in ("online", "both"):
        return 0
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if order is None:
        return 0
    if order["order_status"] != "delivered" or order["payment_status"] != "paid":
        return 0
    eligible_amt = round(max(0.0, float(order["subtotal"]) - float(order["discount"])), 2)
    if eligible_amt < float(settings["min_eligible_purchase"]):
        return 0
    pts = int((eligible_amt // float(settings["spend_unit_amount"])) * float(settings["points_per_amount"]))
    if pts <= 0:
        return 0
    ref_key = f"earn:order:{order_id}"
    exists = conn.execute("SELECT id FROM loyalty_ledger WHERE reference_key=?", (ref_key,)).fetchone()
    if exists is not None:
        return 0
    conn.execute("""
        INSERT INTO loyalty_ledger(user_id,entry_type,points_change,rupee_value,order_id,reference_key,reason,created_by)
        VALUES(?,?,?,?,?,?,?,?)
    """, (order["user_id"], "earn", pts, round(pts * float(settings["point_value_rupees"]), 2),
          order_id, ref_key, f"Earned on delivered order {order['order_number']}", actor_id))
    bal = _get_customer_loyalty_balance(conn, order["user_id"])
    enqueue_notification(
        conn,
        user_id=order["user_id"],
        notification_type="loyalty_earned",
        title=f"Earned {pts} Loyalty Points",
        message=f"You earned {pts} Sri Sai Balaji loyalty points for order {order['order_number']}. Current balance: {bal} points.",
        category="transactional",
        related_entity_type="loyalty",
        related_entity_id=order_id,
        action_url=f"/orders/{order_id}",
        idempotency_key=f"notif:{ref_key}",
        template_key="loyalty_earned",
        template_vars={"points": pts, "reason": f"order {order['order_number']}", "balance": bal},
    )
    return pts


def _maybe_award_loyalty_points_for_pos(conn, sale_id: int, customer_id: Optional[int], eligible_amt: float, actor_id: Optional[int] = None):
    if customer_id is None:
        return 0
    settings = _get_loyalty_settings(conn)
    if not settings or not settings["earning_enabled"] or settings["earning_channel"] not in ("pos", "both"):
        return 0
    if eligible_amt < float(settings["min_eligible_purchase"]):
        return 0
    pts = int((eligible_amt // float(settings["spend_unit_amount"])) * float(settings["points_per_amount"]))
    if pts <= 0:
        return 0
    ref_key = f"earn:pos:{sale_id}"
    exists = conn.execute("SELECT id FROM loyalty_ledger WHERE reference_key=?", (ref_key,)).fetchone()
    if exists is not None:
        return 0
    conn.execute("""
        INSERT INTO loyalty_ledger(user_id,entry_type,points_change,rupee_value,in_store_sale_id,reference_key,reason,created_by)
        VALUES(?,?,?,?,?,?,?,?)
    """, (customer_id, "earn", pts, round(pts * float(settings["point_value_rupees"]), 2),
          sale_id, ref_key, f"Earned on counter sale #{sale_id}", actor_id))
    bal = _get_customer_loyalty_balance(conn, customer_id)
    enqueue_notification(
        conn,
        user_id=customer_id,
        notification_type="loyalty_earned",
        title=f"Earned {pts} Loyalty Points",
        message=f"You earned {pts} Sri Sai Balaji loyalty points on counter sale #{sale_id}. Current balance: {bal} points.",
        category="transactional",
        related_entity_type="loyalty",
        related_entity_id=sale_id,
        action_url="/",
        idempotency_key=f"notif:{ref_key}",
        template_key="loyalty_earned",
        template_vars={"points": pts, "reason": f"counter sale #{sale_id}", "balance": bal},
    )
    return pts


def _release_order_discount_and_redeemed_points(conn, order_id: int, reason: str, actor_id: Optional[int] = None):
    order = conn.execute("SELECT id, discount_id, loyalty_points_redeemed, loyalty_discount_amount FROM orders WHERE id=?", (order_id,)).fetchone()
    if order is None:
        return
    if order["discount_id"] is not None:
        del_cur = conn.execute("DELETE FROM discount_redemptions WHERE order_id=?", (order_id,))
        if del_cur.rowcount > 0:
            conn.execute(
                "UPDATE discounts SET used_count = MAX(0, used_count - 1), updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (order["discount_id"],)
            )
    redeemed_pts = int(order["loyalty_points_redeemed"] or 0)
    if redeemed_pts > 0:
        ref_key = f"refund_redeem:order:{order_id}"
        if conn.execute("SELECT id FROM loyalty_ledger WHERE reference_key=?", (ref_key,)).fetchone() is None:
            user_row = conn.execute("SELECT user_id FROM orders WHERE id=?", (order_id,)).fetchone()
            if user_row is not None:
                conn.execute("""
                    INSERT INTO loyalty_ledger(user_id,entry_type,points_change,rupee_value,order_id,reference_key,reason,created_by)
                    VALUES(?,?,?,?,?,?,?,?)
                """, (user_row["user_id"], "reverse", redeemed_pts, float(order["loyalty_discount_amount"] or 0.0),
                      order_id, ref_key, f"Restored redeemed points on cancellation: {reason}", actor_id))
                bal = _get_customer_loyalty_balance(conn, user_row["user_id"])
                enqueue_notification(
                    conn,
                    user_id=user_row["user_id"],
                    notification_type="loyalty_reversed",
                    title="Loyalty Points Restored",
                    message=f"Your loyalty points were updated by +{redeemed_pts} points (Restored on order cancellation). Current balance: {bal} points.",
                    category="transactional",
                    related_entity_type="loyalty",
                    related_entity_id=order_id,
                    action_url=f"/orders/{order_id}",
                    idempotency_key=f"notif:{ref_key}",
                    template_key="loyalty_reversed",
                    template_vars={"points_delta": f"+{redeemed_pts}", "reason": "Restored on cancellation", "balance": bal},
                )


def _maybe_reverse_loyalty_points_for_order(conn, order_id: int, reason: str, actor_id: Optional[int] = None):
    earn_row = conn.execute(
        "SELECT user_id, points_change FROM loyalty_ledger WHERE order_id=? AND entry_type='earn'",
        (order_id,)
    ).fetchone()
    if earn_row is None or int(earn_row["points_change"]) <= 0:
        return 0
    ref_key = f"reverse:order:{order_id}"
    if conn.execute("SELECT id FROM loyalty_ledger WHERE reference_key=?", (ref_key,)).fetchone() is not None:
        return 0
    bal = _get_customer_loyalty_balance(conn, earn_row["user_id"])
    rev_pts = min(int(earn_row["points_change"]), bal)
    if rev_pts <= 0:
        return 0
    note = reason if rev_pts == int(earn_row["points_change"]) else f"{reason} (partial reversal clamped to available balance)"
    conn.execute("""
        INSERT INTO loyalty_ledger(user_id,entry_type,points_change,rupee_value,order_id,reference_key,reason,created_by)
        VALUES(?,?,?,?,?,?,?,?)
    """, (earn_row["user_id"], "reverse", -rev_pts, 0.0, order_id, ref_key, note, actor_id))
    bal = _get_customer_loyalty_balance(conn, earn_row["user_id"])
    enqueue_notification(
        conn,
        user_id=earn_row["user_id"],
        notification_type="loyalty_reversed",
        title="Loyalty Points Updated",
        message=f"Your loyalty points were updated by -{rev_pts} points ({note}). Current balance: {bal} points.",
        category="transactional",
        related_entity_type="loyalty",
        related_entity_id=order_id,
        action_url=f"/orders/{order_id}",
        idempotency_key=f"notif:{ref_key}",
        template_key="loyalty_reversed",
        template_vars={"points_delta": f"-{rev_pts}", "reason": note, "balance": bal},
    )
    return rev_pts


@app.post("/api/orders/checkout", status_code=201)
def checkout(data: CheckoutInput, user=Depends(get_current_user)):
    store_cfg = _load_store_settings()
    if not store_cfg.get("allow_new_orders", True):
        raise HTTPException(status_code=409, detail="The store is temporarily not accepting new online orders")
    if data.fulfillment_type == "home_delivery" and not store_cfg.get("home_delivery_enabled", True):
        raise HTTPException(status_code=409, detail="Home delivery is currently disabled by the store")
    if data.fulfillment_type == "store_pickup" and not store_cfg.get("store_pickup_enabled", True):
        raise HTTPException(status_code=409, detail="Store pickup is currently disabled by the store")
    if data.payment_method == "COD" and not store_cfg.get("cod_enabled", True):
        raise HTTPException(status_code=409, detail="Cash on Delivery (COD) is currently disabled")
    if data.payment_method == "RAZORPAY" and not store_cfg.get("razorpay_enabled", True):
        raise HTTPException(status_code=409, detail="Online Razorpay payment is currently disabled")

    if data.fulfillment_type == "home_delivery":
        if data.address_id is None:
            raise HTTPException(status_code=422, detail="address_id is required for home delivery")
        address = fetch_one("SELECT * FROM addresses WHERE id=? AND user_id=?", (data.address_id, user["id"]))
        if address is None:
            raise HTTPException(status_code=404, detail="Delivery address not found")
    else:
        if data.address_id is not None:
            address = fetch_one("SELECT * FROM addresses WHERE id=? AND user_id=?", (data.address_id, user["id"]))
            if address is None:
                raise HTTPException(status_code=404, detail="Delivery address not found")
        else:
            address = {**STORE_PICKUP_ADDRESS, "full_name": user["name"], "phone": user.get("phone") or ""}
    cart = calculate_cart(user["id"])
    if not cart["items"]:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    order_number = "SHP-" + uuid.uuid4().hex[:10].upper()
    address_snapshot = json.dumps(address)

    # Use one immediate transaction so stock, order, order items, payment record and cart remain consistent.
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        raw_cart = conn.execute("""
            SELECT c.id AS cart_item_id, c.product_id, c.variant_id, c.quantity
            FROM cart_items c
            WHERE c.user_id = ?
            ORDER BY c.id
        """, (user["id"],)).fetchall()
        if not raw_cart:
            raise HTTPException(status_code=400, detail="Your cart is empty")

        db_adapter.lock_variants_for_update(conn, [r["variant_id"] for r in raw_cart if r["variant_id"] is not None])
        verified_items = []
        subtotal = 0.0
        for row in raw_cart:
            prod = conn.execute("SELECT id,name,is_active FROM products WHERE id=?", (row["product_id"],)).fetchone()
            if prod is None or not prod["is_active"]:
                raise HTTPException(status_code=409, detail="One or more products in your cart are no longer available")
            if row["variant_id"] is not None:
                var = conn.execute(
                    "SELECT id,variant_name,sku,price,stock,is_active FROM product_variants WHERE id=? AND product_id=?",
                    (row["variant_id"], row["product_id"])
                ).fetchone()
            else:
                var = conn.execute(
                    "SELECT id,variant_name,sku,price,stock,is_active FROM product_variants "
                    "WHERE product_id=? AND is_active=1 ORDER BY is_default DESC, id ASC LIMIT 1",
                    (row["product_id"],)
                ).fetchone()
            if var is None or not var["is_active"]:
                raise HTTPException(status_code=409, detail=f"Selected variant for {prod['name']} is no longer available")
            if var["stock"] < row["quantity"]:
                raise HTTPException(status_code=409, detail=f"Insufficient stock for {prod['name']} ({var['variant_name']})")
            unit_price = float(var["price"])
            line_total = round(unit_price * row["quantity"], 2)
            subtotal = round(subtotal + line_total, 2)
            verified_items.append({
                "product_id": prod["id"],
                "product_name": prod["name"],
                "variant_id": var["id"],
                "variant_label": var["variant_name"],
                "sku": var["sku"],
                "unit_price": unit_price,
                "quantity": row["quantity"],
                "line_total": line_total,
            })

        min_ord = float(store_cfg.get("min_order_amount") or 0)
        max_ord = float(store_cfg.get("max_order_amount") or 0)
        if min_ord > 0 and subtotal < min_ord:
            raise HTTPException(status_code=422, detail=f"Minimum order amount is Rs. {min_ord:.2f}")
        if max_ord > 0 and subtotal > max_ord:
            raise HTTPException(status_code=422, detail=f"Maximum order amount is Rs. {max_ord:.2f}")

        delivery, _ = _compute_delivery_charge(data.fulfillment_type, subtotal, address)
        tax = 0.0  # Configure applicable tax rules with your accountant before production.
        eval_res = _evaluate_promo_and_loyalty(
            conn,
            channel="online",
            customer_id=user["id"],
            items=verified_items,
            subtotal=subtotal,
            discount_id=data.discount_id,
            discount_code=data.discount_code,
            redeem_points=data.redeem_points,
        )
        discount = eval_res["total_discount"]
        total = round(max(0.0, subtotal - discount) + delivery + tax, 2)
        d_row = eval_res["discount_row"]

        order_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO orders(order_number,user_id,address_snapshot,subtotal,delivery_charge,tax,
                               discount,total,payment_method,payment_status,order_status,fulfillment_type,
                               discount_id,discount_name,loyalty_points_redeemed,loyalty_discount_amount)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (order_number, user["id"], address_snapshot, subtotal, delivery, tax, discount, total,
              data.payment_method, "pending", "placed", data.fulfillment_type,
              d_row["id"] if d_row else None, d_row["name"] if d_row else None,
              eval_res["loyalty_points_redeemed"], eval_res["loyalty_discount"]))
        _commit_promo_and_loyalty_redemption(
            conn,
            eval_res=eval_res,
            channel="online",
            customer_id=user["id"],
            order_id=order_id,
            actor_id=user["id"],
        )
        for item in verified_items:
            conn.execute("""
                INSERT INTO order_items(order_id,product_id,variant_id,variant_label,sku,product_name,unit_price,quantity,line_total)
                VALUES(?,?,?,?,?,?,?,?,?)
            """, (order_id, item["product_id"], item["variant_id"], item["variant_label"], item["sku"],
                  item["product_name"], item["unit_price"], item["quantity"], item["line_total"]))
            apply_variant_stock_movement(
                conn,
                variant_id=item["variant_id"],
                movement_type="online_sale",
                quantity_change=-item["quantity"],
                reason="Online order checkout",
                reference_id=order_number,
                created_by=user["id"],
                require_active=True,
                product_id=item["product_id"],
            )
        if data.payment_method == "COD":
            conn.execute("""
                INSERT INTO payments(order_id,provider,amount,currency,status,signature_verified)
                VALUES(?,?,?,?,?,?)
            """, (order_id, "cod", total, "INR", "pending", 0))
        conn.execute("DELETE FROM cart_items WHERE user_id=?", (user["id"],))
        note = "Order placed for store pickup" if data.fulfillment_type == "store_pickup" else "Order placed successfully"
        conn.execute("INSERT INTO order_tracking(order_id,status,note) VALUES(?,?,?)",
                     (order_id, "placed", note))
        inv_prefix = str(store_cfg.get("invoice_prefix") or "INV-SHP-").strip() or "INV-SHP-"
        inv_fy_fmt = str(store_cfg.get("invoice_fy_format") or "YYYY-YY")
        inv_number = next_document_number(conn, "online_invoice", inv_prefix, inv_fy_fmt)
        gstin_val = str(store_cfg.get("invoice_gstin") or "").strip()
        tax_enabled = str(store_cfg.get("invoice_tax_enabled") or "false").lower() in ("1", "true", "yes")
        is_gst = 1 if (gstin_val and tax_enabled) else 0
        cust_name_snap = str((address["full_name"] if address else user.get("name")) or user.get("name") or "Customer")
        cust_phone_snap = str((address["phone"] if address else user.get("phone")) or user.get("phone") or "")
        cust_addr_snap = (
            "Store Pickup - Sri Sai Balaji Kirana and General Stores, Medak, Telangana - 502110"
            if data.fulfillment_type == "store_pickup"
            else f"{address['line1']}, {address['city']}, {address['state']} - {address['postal_code']}"
        )
        conn.execute("""
            INSERT INTO invoices(
                order_id, invoice_number,
                business_name_snapshot, business_address_snapshot, business_contact_snapshot,
                gstin_snapshot, footer_snapshot, terms_snapshot,
                document_type, customer_name_snapshot, customer_address_snapshot, customer_phone_snapshot,
                state_snapshot, state_code_snapshot,
                subtotal_snapshot, discount_snapshot, delivery_charge_snapshot, tax_amount_snapshot, grand_total_snapshot,
                payment_status_snapshot, fulfillment_type_snapshot, is_gst_invoice
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            order_id, inv_number,
            str(store_cfg.get("invoice_legal_name") or store_cfg.get("invoice_business_name") or "Sri Sai Balaji Kirana and General Stores"),
            str(store_cfg.get("invoice_address") or "Medak, Telangana - 502110, India"),
            str(store_cfg.get("invoice_contact") or ""),
            gstin_val,
            str(store_cfg.get("invoice_footer") or ""),
            str(store_cfg.get("invoice_terms") or ""),
            "gst_tax_invoice" if is_gst else "retail_invoice",
            cust_name_snap, cust_addr_snap, cust_phone_snap,
            str(store_cfg.get("invoice_state") or "Telangana"),
            str(store_cfg.get("invoice_state_code") or "36"),
            float(subtotal), float(discount), float(delivery), float(tax), float(total),
            "pending", data.fulfillment_type, is_gst,
        ))
        fulfillment_label = "store pickup" if data.fulfillment_type == "store_pickup" else "home delivery"
        try:
            enqueue_notification(
                conn,
                user_id=user["id"],
                notification_type="order_placed",
                title=f"Order {order_number} Placed",
                message=f"Thank you for ordering from Sri Sai Balaji! Your {fulfillment_label} order {order_number} (Rs. {total:.2f}) has been received. Our store will confirm the next steps shortly.",
                category="transactional",
                related_entity_type="order",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"order_placed:{order_id}",
                template_key="order_placed",
                template_vars={"order_number": order_number, "amount": f"{total:.2f}", "fulfillment_type": fulfillment_label},
                essential=True,
            )
            notify_admins(
                conn,
                notification_type="admin_new_order",
                title=f"New Order {order_number}",
                message=f"New {fulfillment_label} order {order_number} for Rs. {total:.2f} ({data.payment_method}) from {user['name']}.",
                related_entity_type="order",
                related_entity_id=order_id,
                action_url="/admin/orders",
                idempotency_prefix=f"admin_new_order:{order_id}",
            )
        except Exception:
            logger.exception("Non-fatal notification error during checkout order_id=%s", order_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error during checkout for user_id=%s", user["id"])
        raise HTTPException(status_code=500, detail="An unexpected error occurred while processing your order")
    finally:
        conn.close()

    return {
        "status": "success",
        "message": "Order created. Complete payment if you selected Razorpay.",
        "order": order_details(order_id)
    }


@app.get("/api/orders")
def list_my_orders(user=Depends(get_current_user)):
    orders = fetch_all("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (user["id"],))
    return {"status": "success", "total": len(orders), "orders": orders}


@app.get("/api/orders/{order_id}")
def get_my_order(order_id: int, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    return {"status": "success", "order": order_details(order_id)}


@app.post("/api/orders/{order_id}/cancel")
def cancel_my_order(order_id: int, data: Optional[CancelOrderInput] = None, user=Depends(get_current_user)):
    order = get_owned_order(order_id, user)
    if order["order_status"] not in ("placed", "confirmed"):
        raise HTTPException(status_code=409, detail="This order can no longer be cancelled online")
    reason = data.reason if data and data.reason else "Cancelled by customer"
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        fresh = conn.execute(f"SELECT order_number,order_status,payment_status FROM orders WHERE id=? AND user_id=?{_for_update()}",
                             (order_id, user["id"])).fetchone()
        if fresh is None or fresh["order_status"] not in ("placed", "confirmed"):
            raise HTTPException(status_code=409, detail="This order can no longer be cancelled online")
        items = conn.execute("SELECT product_id,variant_id,quantity FROM order_items WHERE order_id=?", (order_id,)).fetchall()
        db_adapter.lock_variants_for_update(conn, [r["variant_id"] for r in items if r["variant_id"] is not None])
        for item in items:
            target_vid = item["variant_id"]
            if target_vid is None and item["product_id"] is not None:
                default_var = conn.execute(
                    "SELECT id FROM product_variants WHERE product_id=? ORDER BY is_default DESC, id ASC LIMIT 1",
                    (item["product_id"],)
                ).fetchone()
                target_vid = default_var["id"] if default_var else None
            if target_vid is not None:
                apply_variant_stock_movement(
                    conn,
                    variant_id=target_vid,
                    movement_type="online_cancellation",
                    quantity_change=item["quantity"],
                    reason=reason,
                    reference_id=fresh["order_number"],
                    created_by=user["id"],
                    require_active=False,
                    product_id=item["product_id"],
                )
        new_payment_status = "refund_pending" if fresh["payment_status"] == "paid" else fresh["payment_status"]
        conn.execute(
            "UPDATE orders SET order_status='cancelled',payment_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_payment_status, order_id)
        )
        note = f"{reason} (refund pending)" if new_payment_status == "refund_pending" else reason
        conn.execute("INSERT INTO order_tracking(order_id,status,note) VALUES(?,?,?)",
                     (order_id, "cancelled", note))
        _release_order_discount_and_redeemed_points(conn, order_id, reason, user["id"])
        _maybe_reverse_loyalty_points_for_order(conn, order_id, reason, user["id"])
        enqueue_notification(
            conn,
            user_id=user["id"],
            notification_type="order_cancelled",
            title=f"Order {fresh['order_number']} Cancelled",
            message=f"Your order {fresh['order_number']} has been cancelled. {note}",
            category="transactional",
            related_entity_type="order",
            related_entity_id=order_id,
            action_url=f"/orders/{order_id}",
            idempotency_key=f"order_cancelled:{order_id}",
            template_key="order_cancelled",
            template_vars={"order_number": fresh["order_number"], "note": note},
            essential=True,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error cancelling order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not cancel order")
    finally:
        conn.close()
    return {"status": "success", "message": "Order cancelled", "order": order_details(order_id)}


@app.post("/api/orders/{order_id}/reorder", status_code=201)
def reorder(order_id: int, data: Optional[ReorderInput] = None, user=Depends(get_current_user)):
    old_order = get_owned_order(order_id, user)
    items = fetch_all(
        "SELECT product_id,variant_id,variant_label,product_name,quantity FROM order_items WHERE order_id=?",
        (order_id,)
    )
    if not items:
        raise HTTPException(status_code=400, detail="This order has no reorderable items")
    address_id = data.address_id if data else None
    if address_id is None:
        snapshot = json.loads(old_order["address_snapshot"])
        address_id = snapshot.get("id")
    if address_id is not None:
        address = fetch_one("SELECT id FROM addresses WHERE id=? AND user_id=?", (address_id, user["id"]))
        if address is None:
            raise HTTPException(status_code=400, detail="Please add or select a delivery address before reordering")
    elif old_order.get("fulfillment_type") != "store_pickup":
        raise HTTPException(status_code=400, detail="Please add or select a delivery address before reordering")
    added = []
    skipped = []
    for item in items:
        if item["product_id"] is None:
            skipped.append({"product_name": item["product_name"], "reason": "unavailable"})
            continue
        product = get_product_by_id(item["product_id"])
        if product is None:
            skipped.append({"product_name": item["product_name"], "reason": "unavailable"})
            continue
        if item["variant_id"] is not None:
            variant = fetch_one(
                "SELECT * FROM product_variants WHERE id=? AND product_id=? AND is_active=1",
                (item["variant_id"], item["product_id"])
            )
            if variant is None:
                skipped.append({
                    "product_name": product["name"],
                    "variant_label": item.get("variant_label"),
                    "reason": "variant_unavailable",
                })
                continue
        else:
            variant = fetch_one(
                "SELECT * FROM product_variants WHERE product_id=? AND is_active=1 ORDER BY is_default DESC, id ASC LIMIT 1",
                (item["product_id"],)
            )
            if variant is None:
                skipped.append({"product_name": product["name"], "reason": "variant_unavailable"})
                continue

        vid = variant["id"]
        existing = fetch_one(
            "SELECT quantity FROM cart_items WHERE user_id=? AND product_id=? AND COALESCE(variant_id, 0)=?",
            (user["id"], item["product_id"], vid)
        )
        desired_quantity = item["quantity"] + (existing["quantity"] if existing else 0)
        if variant["stock"] <= 0:
            skipped.append({
                "product_name": product["name"],
                "variant_label": variant["variant_name"],
                "reason": "out_of_stock",
            })
            continue
        if desired_quantity > variant["stock"]:
            skipped.append({
                "product_name": product["name"],
                "variant_label": variant["variant_name"],
                "reason": "insufficient_stock",
                "requested": desired_quantity,
                "available": variant["stock"],
            })
            continue
        execute("""
            INSERT INTO cart_items(user_id,product_id,variant_id,quantity) VALUES(?,?,?,?)
            ON CONFLICT(user_id,product_id,COALESCE(variant_id, 0)) DO UPDATE SET quantity=excluded.quantity
        """, (user["id"], item["product_id"], vid, desired_quantity))
        added.append(f"{product['name']} ({variant['variant_name']})" if variant["variant_name"] != "Standard" else product["name"])
    return {"status": "success", "message": "Available previous items added to cart",
            "added_products": added, "skipped_products": skipped, "cart": calculate_cart(user["id"])}


# --------------------------- Payments ---------------------------

@app.post("/api/payments/razorpay/create/{order_id}", dependencies=[Depends(_rate_limit_dep("payment_create"))])
def create_razorpay_payment(order_id: int, user=Depends(get_current_user)):
    order = get_owned_order(order_id, user)
    if order["payment_method"] != "RAZORPAY":
        raise HTTPException(status_code=400, detail="This order was not placed using Razorpay")
    if order["order_status"] == "cancelled":
        raise HTTPException(status_code=409, detail="Cannot create payment for a cancelled order")
    if order["payment_status"] not in ("pending", "failed"):
        raise HTTPException(
            status_code=409,
            detail=f"Order payment status '{order['payment_status']}' is not eligible for payment"
        )

    existing_attempt = fetch_one("""
        SELECT * FROM payments
        WHERE order_id=? AND provider='razorpay' AND status='created' AND provider_order_id IS NOT NULL
        ORDER BY id DESC LIMIT 1
    """, (order_id,))
    expected_paise = int(round(order["total"] * 100))
    if existing_attempt and round(float(existing_attempt["amount"]), 2) == round(float(order["total"]), 2):
        return {
            "status": "success",
            "key_id": os.getenv("RAZORPAY_KEY_ID"),
            "razorpay_order_id": existing_attempt["provider_order_id"],
            "amount": expected_paise,
            "currency": existing_attempt["currency"],
            "order_id": order_id,
            "reused": True,
        }

    gateway_order = razorpay_request("orders", payload={
        "amount": expected_paise,
        "currency": "INR",
        "receipt": order["order_number"],
        "notes": {"shopease_order_id": str(order_id)}
    })
    if int(gateway_order.get("amount", expected_paise)) != expected_paise:
        raise HTTPException(status_code=502, detail="Payment gateway returned mismatched order amount")

    execute("""
        INSERT INTO payments(order_id,provider,provider_order_id,amount,currency,status)
        VALUES(?,?,?,?,?,?)
    """, (order_id, "razorpay", gateway_order["id"], order["total"], gateway_order.get("currency", "INR"), "created"))
    return {
        "status": "success",
        "key_id": os.getenv("RAZORPAY_KEY_ID"),
        "razorpay_order_id": gateway_order["id"],
        "amount": gateway_order["amount"],
        "currency": gateway_order["currency"],
        "order_id": order_id
    }


class RazorpayVerifyInput(BaseModel):
    razorpay_order_id: str = Field(min_length=1)
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)
    amount: Optional[int] = Field(default=None, gt=0)


class RazorpayFailInput(BaseModel):
    razorpay_order_id: Optional[str] = None
    reason: Optional[str] = Field(default="Payment cancelled or failed at gateway", max_length=300)


class CodPaymentUpdate(BaseModel):
    status: Literal["collected", "failed"]
    note: Optional[str] = Field(default=None, max_length=300)


class RefundInput(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    reason: Optional[str] = Field(default="Customer refund", max_length=300)


@app.post("/api/payments/razorpay/verify/{order_id}", dependencies=[Depends(_rate_limit_dep("payment_verify"))])
def verify_razorpay_payment(order_id: int, data: RazorpayVerifyInput, user=Depends(get_current_user)):
    order = get_owned_order(order_id, user)
    if order["payment_method"] != "RAZORPAY":
        raise HTTPException(status_code=400, detail="This order was not placed using Razorpay")
    if order["order_status"] == "cancelled":
        raise HTTPException(status_code=409, detail="Cancelled orders cannot be marked as paid")
    if order["payment_status"] not in ("pending", "failed"):
        raise HTTPException(
            status_code=409,
            detail=f"Order payment status '{order['payment_status']}' is not eligible for verification"
        )

    secret = os.getenv("RAZORPAY_KEY_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="Razorpay credentials are not configured")

    payment = fetch_one("""
        SELECT * FROM payments WHERE order_id=? AND provider_order_id=? AND provider='razorpay'
        ORDER BY id DESC LIMIT 1
    """, (order_id, data.razorpay_order_id))
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if payment["status"] == "paid":
        raise HTTPException(status_code=409, detail="This payment has already been verified")

    expected_paise = int(round(float(order["total"]) * 100))
    if round(float(payment["amount"]), 2) != round(float(order["total"]), 2):
        raise HTTPException(status_code=400, detail="Payment amount does not match order total")
    if data.amount is not None and int(data.amount) != expected_paise:
        raise HTTPException(status_code=400, detail="Submitted payment amount does not match order total")

    message = f"{data.razorpay_order_id}|{data.razorpay_payment_id}"
    expected = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, data.razorpay_signature):
        execute(
            "UPDATE payments SET status='verification_failed',failure_reason=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            ("Invalid Razorpay signature", payment["id"])
        )
        raise HTTPException(status_code=400, detail="Payment signature verification failed")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        fresh_order = conn.execute(f"SELECT order_status,payment_status FROM orders WHERE id=?{_for_update()}", (order_id,)).fetchone()
        if fresh_order["order_status"] == "cancelled":
            raise HTTPException(status_code=409, detail="Cancelled orders cannot be marked as paid")
        if fresh_order["payment_status"] == "paid":
            raise HTTPException(status_code=409, detail="Payment has already been verified for this order")
        conn.execute("""
            UPDATE payments SET provider_payment_id=?,status='paid',signature_verified=1,
            failure_reason=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?
        """, (data.razorpay_payment_id, payment["id"]))
        conn.execute("UPDATE orders SET payment_status='paid',updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,))
        _issue_payment_receipt(
            conn,
            receipt_type="online_payment",
            order_id=order_id,
            payment_id=payment["id"],
            user_id=user["id"],
            amount=float(order["total"]),
            payment_method="RAZORPAY",
            provider_reference=data.razorpay_payment_id,
        )
        _maybe_award_loyalty_points_for_order(conn, order_id, user["id"])
        try:
            enqueue_notification(
                conn,
                user_id=user["id"],
                notification_type="payment_success",
                title=f"Payment Verified for {order['order_number']}",
                message=f"Your online payment of Rs. {float(order['total']):.2f} for order {order['order_number']} has been verified successfully. Thank you for shopping with Sri Sai Balaji.",
                category="transactional",
                related_entity_type="payment",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"payment_success:order:{order_id}",
                template_key="payment_success",
                template_vars={"order_number": order["order_number"], "amount": f"{float(order['total']):.2f}"},
                essential=True,
            )
            notify_admins(
                conn,
                notification_type="admin_payment_update",
                title=f"Online Payment Verified ({order['order_number']})",
                message=f"Razorpay payment of Rs. {float(order['total']):.2f} verified for order {order['order_number']}.",
                related_entity_type="order",
                related_entity_id=order_id,
                action_url="/admin/orders",
                idempotency_prefix=f"admin_pay_success:{order_id}",
            )
        except Exception:
            logger.exception("Non-fatal notification error during payment verification order_id=%s", order_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error verifying payment for order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not verify payment")
    finally:
        conn.close()

    return {"status": "success", "message": "Payment signature verified", "order": order_details(order_id)}


@app.post("/api/payments/razorpay/fail/{order_id}", dependencies=[Depends(_rate_limit_dep("payment_fail"))])
def record_razorpay_failure(order_id: int, data: Optional[RazorpayFailInput] = None, user=Depends(get_current_user)):
    order = get_owned_order(order_id, user)
    if order["payment_method"] != "RAZORPAY":
        raise HTTPException(status_code=400, detail="This order was not placed using Razorpay")
    if order["payment_status"] == "paid":
        raise HTTPException(status_code=409, detail="Paid orders cannot be marked as failed")
    if order["order_status"] == "cancelled":
        raise HTTPException(status_code=409, detail="Cannot update payment for a cancelled order")

    reason = data.reason if data and data.reason else "Payment cancelled or failed at gateway"
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if data and data.razorpay_order_id:
            payment = conn.execute("""
                SELECT * FROM payments WHERE order_id=? AND provider_order_id=? AND provider='razorpay'
                ORDER BY id DESC LIMIT 1
            """, (order_id, data.razorpay_order_id)).fetchone()
        else:
            payment = conn.execute("""
                SELECT * FROM payments WHERE order_id=? AND provider='razorpay' AND status='created'
                ORDER BY id DESC LIMIT 1
            """, (order_id,)).fetchone()
        if payment is None:
            raise HTTPException(status_code=404, detail="Pending Razorpay payment attempt not found")
        if payment["status"] == "paid":
            raise HTTPException(status_code=409, detail="Paid payment cannot be marked as failed")
        conn.execute(
            "UPDATE payments SET status='failed',failure_reason=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (reason, payment["id"])
        )
        conn.execute("UPDATE orders SET payment_status='failed',updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,))
        enqueue_notification(
            conn,
            user_id=user["id"],
            notification_type="payment_failed",
            title=f"Payment Failed for {order['order_number']}",
            message=f"Payment for order {order['order_number']} could not be completed ({reason}). You can retry payment from My Orders.",
            category="transactional",
            related_entity_type="payment",
            related_entity_id=order_id,
            action_url=f"/orders/{order_id}",
            idempotency_key=f"payment_failed:pay:{payment['id']}",
            template_key="payment_failed",
            template_vars={"order_number": order["order_number"], "reason": reason},
            essential=True,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error recording payment failure for order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not record payment failure")
    finally:
        conn.close()
    return {"status": "success", "message": "Payment failure recorded. You may retry payment.", "order": order_details(order_id)}


@app.post("/api/payments/razorpay/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: Optional[str] = Header(default=None),
                           x_razorpay_event_id: Optional[str] = Header(default=None)):
    webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
    if not webhook_secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook secret is not configured")
    raw_body = await request.body()
    if not x_razorpay_signature:
        raise HTTPException(status_code=400, detail="Missing webhook signature")
    expected_sig = hmac.new(webhook_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook JSON payload")

    event_type = payload.get("event", "")
    payload_hash = hashlib.sha256(raw_body).hexdigest()
    event_id = x_razorpay_event_id or f"{event_type}:{payload_hash}"

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT id FROM webhook_events WHERE event_id=?", (event_id,)).fetchone()
        if existing is not None:
            conn.commit()
            return {"status": "success", "already_processed": True, "event_id": event_id}

        conn.execute(
            "INSERT INTO webhook_events(provider,event_id,event_type,payload_hash) VALUES(?,?,?,?)",
            ("razorpay", event_id, event_type, payload_hash)
        )

        entity_payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
        entity_refund = payload.get("payload", {}).get("refund", {}).get("entity", {})

        if event_type == "payment.captured" and entity_payment:
            rp_order_id = entity_payment.get("order_id")
            rp_payment_id = entity_payment.get("id")
            raw_amount = entity_payment.get("amount")
            raw_currency = entity_payment.get("currency")
            if not rp_order_id or not rp_payment_id:
                conn.rollback()
                raise HTTPException(status_code=400, detail="Webhook payment entity missing required order_id or id")
            pay_row = conn.execute(
                f"SELECT * FROM payments WHERE provider_order_id=? AND provider='razorpay' ORDER BY id DESC LIMIT 1{_for_update()}",
                (rp_order_id,)
            ).fetchone()
            if pay_row is not None:
                ord_row = conn.execute(f"SELECT id,user_id,order_number,total,order_status,payment_status FROM orders WHERE id=?{_for_update()}", (pay_row["order_id"],)).fetchone()
                if ord_row and ord_row["order_status"] != "cancelled" and ord_row["payment_status"] != "paid":
                    if raw_amount is None or isinstance(raw_amount, bool):
                        conn.rollback()
                        raise HTTPException(status_code=400, detail="Webhook payment entity missing valid amount")
                    try:
                        captured_paise = int(raw_amount)
                    except (TypeError, ValueError):
                        conn.rollback()
                        raise HTTPException(status_code=400, detail="Webhook payment entity has invalid amount")
                    expected_paise = int(round(float(ord_row["total"]) * 100))
                    if captured_paise != expected_paise or round(float(pay_row["amount"]), 2) != round(float(ord_row["total"]), 2):
                        conn.rollback()
                        raise HTTPException(status_code=400, detail="Captured webhook amount does not match order total")
                    if str(raw_currency or "").strip().upper() != "INR":
                        conn.rollback()
                        raise HTTPException(status_code=400, detail="Unsupported or missing webhook payment currency")
                    conn.execute("""
                        UPDATE payments SET provider_payment_id=?,status='paid',signature_verified=1,
                        failure_reason=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?
                    """, (rp_payment_id, pay_row["id"]))
                    conn.execute("UPDATE orders SET payment_status='paid',updated_at=CURRENT_TIMESTAMP WHERE id=?", (ord_row["id"],))
                    _issue_payment_receipt(
                        conn,
                        receipt_type="online_payment",
                        order_id=ord_row["id"],
                        payment_id=pay_row["id"],
                        user_id=ord_row["user_id"],
                        amount=float(ord_row["total"]),
                        payment_method="RAZORPAY",
                        provider_reference=rp_payment_id,
                    )
                    _maybe_award_loyalty_points_for_order(conn, ord_row["id"])
                    enqueue_notification(
                        conn,
                        user_id=ord_row["user_id"],
                        notification_type="payment_success",
                        title=f"Payment Verified for {ord_row['order_number']}",
                        message=f"Your online payment of Rs. {float(ord_row['total']):.2f} for order {ord_row['order_number']} has been verified successfully. Thank you for shopping with Sri Sai Balaji.",
                        category="transactional",
                        related_entity_type="payment",
                        related_entity_id=ord_row["id"],
                        action_url=f"/orders/{ord_row['id']}",
                        idempotency_key=f"payment_success:order:{ord_row['id']}",
                        template_key="payment_success",
                        template_vars={"order_number": ord_row["order_number"], "amount": f"{float(ord_row['total']):.2f}"},
                        essential=True,
                    )
                    notify_admins(
                        conn,
                        notification_type="admin_payment_update",
                        title=f"Online Payment Captured ({ord_row['order_number']})",
                        message=f"Razorpay webhook confirmed payment of Rs. {float(ord_row['total']):.2f} for order {ord_row['order_number']}.",
                        related_entity_type="order",
                        related_entity_id=ord_row["id"],
                        action_url="/admin/orders",
                        idempotency_prefix=f"admin_pay_success:{ord_row['id']}",
                    )
        elif event_type == "payment.failed" and entity_payment:
            rp_order_id = entity_payment.get("order_id")
            reason = entity_payment.get("error_description") or "Payment failed at gateway"
            pay_row = conn.execute(
                f"SELECT * FROM payments WHERE provider_order_id=? AND provider='razorpay' ORDER BY id DESC LIMIT 1{_for_update()}",
                (rp_order_id,)
            ).fetchone()
            if pay_row is not None and pay_row["status"] != "paid":
                conn.execute(
                    "UPDATE payments SET status='failed',failure_reason=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (reason, pay_row["id"])
                )
                conn.execute(
                    "UPDATE orders SET payment_status='failed',updated_at=CURRENT_TIMESTAMP WHERE id=? AND payment_status<>'paid'",
                    (pay_row["order_id"],)
                )
                ord_fail = conn.execute("SELECT id,user_id,order_number FROM orders WHERE id=?", (pay_row["order_id"],)).fetchone()
                if ord_fail is not None:
                    enqueue_notification(
                        conn,
                        user_id=ord_fail["user_id"],
                        notification_type="payment_failed",
                        title=f"Payment Failed for {ord_fail['order_number']}",
                        message=f"Payment for order {ord_fail['order_number']} could not be completed ({reason}). You can retry payment from My Orders.",
                        category="transactional",
                        related_entity_type="payment",
                        related_entity_id=ord_fail["id"],
                        action_url=f"/orders/{ord_fail['id']}",
                        idempotency_key=f"payment_failed:pay:{pay_row['id']}",
                        template_key="payment_failed",
                        template_vars={"order_number": ord_fail["order_number"], "reason": reason},
                        essential=True,
                    )
        elif event_type in ("refund.processed", "refund.failed") and entity_refund:
            rp_refund_id = entity_refund.get("id")
            ref_row = conn.execute(f"SELECT * FROM refunds WHERE provider_refund_id=?{_for_update()}", (rp_refund_id,)).fetchone()
            if ref_row is not None:
                ord_ref = conn.execute(
                    f"SELECT id,user_id,order_number,payment_status FROM orders WHERE id=?{_for_update()}",
                    (ref_row["order_id"],)
                ).fetchone()
                # Guard terminal refund states: never downgrade a succeeded refund or refunded order on out-of-order refund.failed.
                if event_type == "refund.failed" and (
                    ref_row["status"] == "succeeded" or (ord_ref is not None and ord_ref["payment_status"] == "refunded")
                ):
                    if ref_row["status"] != "succeeded":
                        conn.execute(
                            "UPDATE refunds SET status='failed',updated_at=CURRENT_TIMESTAMP WHERE id=?",
                            (ref_row["id"],)
                        )
                elif event_type == "refund.processed" and ref_row["status"] == "succeeded":
                    if ord_ref is not None and ord_ref["payment_status"] != "refunded":
                        conn.execute(
                            "UPDATE orders SET payment_status='refunded',updated_at=CURRENT_TIMESTAMP WHERE id=?",
                            (ref_row["order_id"],)
                        )
                else:
                    new_ref_status = "succeeded" if event_type == "refund.processed" else "failed"
                    new_ord_pay_status = "refunded" if event_type == "refund.processed" else "refund_failed"
                    conn.execute(
                        "UPDATE refunds SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (new_ref_status, ref_row["id"])
                    )
                    if new_ref_status == "succeeded" or ord_ref is None or ord_ref["payment_status"] != "refunded":
                        conn.execute(
                            "UPDATE orders SET payment_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                            (new_ord_pay_status, ref_row["order_id"])
                        )
                    if new_ref_status == "succeeded":
                        _issue_payment_receipt(
                            conn,
                            receipt_type="refund_confirmation",
                            order_id=ref_row["order_id"],
                            refund_id=ref_row["id"],
                            user_id=None,
                            amount=float(ref_row["amount"]),
                            payment_method="RAZORPAY",
                            provider_reference=str(rp_refund_id or ""),
                        )
                        _maybe_reverse_loyalty_points_for_order(conn, ref_row["order_id"], "Order refunded")
                    if ord_ref is not None:
                        ref_type = "refund_succeeded" if new_ref_status == "succeeded" else "refund_failed"
                        enqueue_notification(
                            conn,
                            user_id=ord_ref["user_id"],
                            notification_type=ref_type,
                            title=f"Refund {'Completed' if new_ref_status == 'succeeded' else 'Failed'} for {ord_ref['order_number']}",
                            message=(
                                f"Your refund of Rs. {float(ref_row['amount']):.2f} for order {ord_ref['order_number']} has been successfully processed. Please check your original payment method for the credit."
                                if new_ref_status == "succeeded"
                                else f"Your refund of Rs. {float(ref_row['amount']):.2f} for order {ord_ref['order_number']} could not be processed. Please contact Sri Sai Balaji store for assistance."
                            ),
                            category="transactional",
                            related_entity_type="refund",
                            related_entity_id=ref_row["order_id"],
                            action_url=f"/orders/{ref_row['order_id']}",
                            idempotency_key=f"{ref_type}:{ref_row['id']}",
                            template_key=ref_type,
                            template_vars={"order_number": ord_ref["order_number"], "amount": f"{float(ref_row['amount']):.2f}"},
                            essential=True,
                        )

        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error processing Razorpay webhook event_id=%s", event_id)
        raise HTTPException(status_code=500, detail="Could not process webhook")
    finally:
        conn.close()

    return {"status": "success", "already_processed": False, "event_id": event_id, "event": event_type}


@app.get("/api/payments")
def my_payment_history(user=Depends(get_current_user)):
    payments = fetch_all("""
        SELECT p.id,p.order_id,o.order_number,o.payment_method,p.provider,
               p.provider_order_id,p.provider_payment_id,p.amount,p.currency,
               p.status,p.failure_reason,p.created_at
        FROM payments p JOIN orders o ON o.id=p.order_id
        WHERE o.user_id=? ORDER BY p.id DESC
    """, (user["id"],))
    return {"status": "success", "payments": payments}


@app.get("/api/orders/{order_id}/payments")
def order_payment_history(order_id: int, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    payments = fetch_all("""
        SELECT id,order_id,provider,provider_order_id,provider_payment_id,
               amount,currency,status,failure_reason,created_at,updated_at
        FROM payments WHERE order_id=? ORDER BY id DESC
    """, (order_id,))
    return {"status": "success", "payments": payments}


@app.get("/api/orders/{order_id}/refunds")
def order_refunds(order_id: int, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    refunds = fetch_all("SELECT * FROM refunds WHERE order_id=? ORDER BY id DESC", (order_id,))
    return {"status": "success", "refunds": refunds}


# --------------------------- Billing and invoices ---------------------------

def _format_invoice_payload(invoice: dict, order: dict) -> dict:
    return {
        "invoice": {
            **invoice,
            "business_name_snapshot": invoice.get("business_name_snapshot") or "Sri Sai Balaji Kirana and General Stores",
            "business_address_snapshot": invoice.get("business_address_snapshot") or "Medak, Telangana - 502110, India",
        },
        "order": order,
    }


@app.get("/api/orders/{order_id}/invoice")
def get_invoice(order_id: int, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    invoice = fetch_one("SELECT * FROM invoices WHERE order_id=?", (order_id,))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"status": "success", **_format_invoice_payload(invoice, order_details(order_id))}


# --------------------------- Delivery tracking ---------------------------

@app.get("/api/orders/{order_id}/tracking")
def get_tracking(order_id: int, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    return {"status": "success", "tracking": fetch_all(
        "SELECT * FROM order_tracking WHERE order_id=? ORDER BY id", (order_id,)
    )}


# --------------------------- Admin operations ---------------------------

@app.get("/api/admin/dashboard")
def admin_dashboard(admin=Depends(require_permission("dashboard.view"))):
    return {
        "status": "success",
        "customers": fetch_one("SELECT COUNT(*) AS total FROM users WHERE role='customer'")["total"],
        "active_products": fetch_one("SELECT COUNT(*) AS total FROM products WHERE is_active=1")["total"],
        "orders": fetch_one("SELECT COUNT(*) AS total FROM orders")["total"],
        "sales_paid": fetch_one("SELECT COALESCE(SUM(total),0) AS total FROM orders WHERE payment_status='paid'")["total"],
        "low_stock_products": fetch_all("""
            SELECT pv.id AS variant_id, pv.product_id, p.name, pv.variant_name, pv.sku,
                   pv.stock, pv.low_stock_threshold
            FROM product_variants pv
            JOIN products p ON p.id = pv.product_id
            WHERE p.is_active = 1 AND pv.is_active = 1 AND pv.stock <= pv.low_stock_threshold
            ORDER BY pv.stock ASC, pv.id ASC
        """)
    }


@app.get("/api/admin/orders")
def admin_orders(admin=Depends(require_permission("orders.view"))):
    return {"status": "success", "orders": fetch_all("""
        SELECT o.*,u.name AS customer_name,u.email AS customer_email,u.phone AS customer_phone
        FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC
    """)}


@app.get("/api/admin/orders/{order_id}")
def admin_order_detail(order_id: int, admin=Depends(require_permission("orders.view_details"))):
    order = order_details(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    customer = fetch_one("SELECT name,email,phone FROM users WHERE id=?", (order["user_id"],))
    if customer is not None:
        order["customer_name"] = customer["name"]
        order["customer_email"] = customer["email"]
        order["customer_phone"] = customer["phone"]
    return {"status": "success", "order": order}


@app.put("/api/admin/orders/{order_id}/tracking")
def admin_update_tracking(order_id: int, data: TrackingUpdate, admin=Depends(require_any_permission("orders.update_status", "orders.add_notes", "orders.cancel"))):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            f"SELECT id,user_id,order_number,order_status,payment_status,fulfillment_type FROM orders WHERE id=?{_for_update()}",
            (order_id,)
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        is_same_status_note = data.status == order["order_status"]
        perms = admin.get("_permissions") or set()
        if is_same_status_note and "orders.add_notes" not in perms:
            raise HTTPException(status_code=403, detail="Permission 'orders.add_notes' is required")
        if not is_same_status_note and data.status == "cancelled" and "orders.cancel" not in perms:
            raise HTTPException(status_code=403, detail="Permission 'orders.cancel' is required")
        if not is_same_status_note and data.status != "cancelled" and "orders.update_status" not in perms:
            raise HTTPException(status_code=403, detail="Permission 'orders.update_status' is required")
        if is_same_status_note:
            if order["order_status"] in ("delivered", "cancelled"):
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot add tracking note to a {order['order_status']} order"
                )
            if not (data.note and data.note.strip()):
                raise HTTPException(
                    status_code=422,
                    detail="A timing or tracking note is required when keeping the current order status"
                )
            conn.execute(
                "UPDATE orders SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (order_id,)
            )
            conn.execute(
                "INSERT INTO order_tracking(order_id,status,note,location) VALUES(?,?,?,?)",
                (order_id, order["order_status"], data.note.strip(), data.location)
            )
            note_clean = data.note.strip()
            note_hash = hashlib.sha256(note_clean.encode("utf-8")).hexdigest()[:12]
            enqueue_notification(
                conn,
                user_id=order["user_id"],
                notification_type="delivery_timing_updated",
                title=f"Update for Order {order['order_number']}",
                message=f"Store update for order {order['order_number']}: {note_clean}",
                category="transactional",
                related_entity_type="order",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"timing_note:{order_id}:{note_hash}",
                template_key="delivery_timing_updated",
                template_vars={"order_number": order["order_number"], "note": note_clean},
                essential=True,
            )
            conn.commit()
        else:
            transition_map = (
                ALLOWED_PICKUP_TRANSITIONS
                if order["fulfillment_type"] == "store_pickup"
                else ALLOWED_ORDER_TRANSITIONS
            )
            allowed = transition_map.get(order["order_status"], set())
            if data.status not in allowed:
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot change order status from '{order['order_status']}' to '{data.status}'"
                )
            new_payment_status = order["payment_status"]
            if data.status == "cancelled":
                items = conn.execute("SELECT product_id,variant_id,quantity FROM order_items WHERE order_id=?", (order_id,)).fetchall()
                db_adapter.lock_variants_for_update(conn, [r["variant_id"] for r in items if r["variant_id"] is not None])
                for item in items:
                    target_vid = item["variant_id"]
                    if target_vid is None and item["product_id"] is not None:
                        default_var = conn.execute(
                            "SELECT id FROM product_variants WHERE product_id=? ORDER BY is_default DESC, id ASC LIMIT 1",
                            (item["product_id"],)
                        ).fetchone()
                        target_vid = default_var["id"] if default_var else None
                    if target_vid is not None:
                        apply_variant_stock_movement(
                            conn,
                            variant_id=target_vid,
                            movement_type="online_cancellation",
                            quantity_change=item["quantity"],
                            reason=data.note or "Cancelled by administrator",
                            reference_id=order["order_number"],
                            created_by=admin["id"],
                            require_active=False,
                            product_id=item["product_id"],
                        )
                if order["payment_status"] == "paid":
                    new_payment_status = "refund_pending"
            conn.execute(
                "UPDATE orders SET order_status=?,payment_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (data.status, new_payment_status, order_id)
            )
            conn.execute("INSERT INTO order_tracking(order_id,status,note,location) VALUES(?,?,?,?)",
                         (order_id, data.status, data.note, data.location))
            if data.status == "delivered":
                _maybe_award_loyalty_points_for_order(conn, order_id, admin["id"])
            elif data.status == "cancelled":
                _release_order_discount_and_redeemed_points(conn, order_id, data.note or "Cancelled by administrator", admin["id"])
                _maybe_reverse_loyalty_points_for_order(conn, order_id, data.note or "Cancelled by administrator", admin["id"])

            if order["fulfillment_type"] == "store_pickup":
                pickup_map = {
                    "confirmed": "order_confirmed",
                    "processing": "order_processing",
                    "packed": "ready_for_pickup",
                    "delivered": "order_picked_up",
                    "cancelled": "order_cancelled",
                }
                notif_type = pickup_map.get(data.status, "order_confirmed")
            else:
                delivery_map = {
                    "confirmed": "order_confirmed",
                    "processing": "order_processing",
                    "packed": "order_packed",
                    "shipped": "order_shipped",
                    "out_for_delivery": "out_for_delivery",
                    "delivered": "order_delivered",
                    "cancelled": "order_cancelled",
                }
                notif_type = delivery_map.get(data.status, "order_confirmed")
            note_str = (data.note or "").strip()
            enqueue_notification(
                conn,
                user_id=order["user_id"],
                notification_type=notif_type,
                title=f"Order {order['order_number']} Update",
                message=f"Your order {order['order_number']} status is now {notif_type.replace('_', ' ')}. {note_str}".strip(),
                category="transactional",
                related_entity_type="order",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"order_status:{order_id}:{data.status}",
                template_key=notif_type,
                template_vars={"order_number": order["order_number"], "note": note_str},
                essential=True,
            )
            conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error updating tracking for order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not update order tracking")
    finally:
        conn.close()
    return {"status": "success", "message": "Order tracking updated",
            "order": order_details(order_id)}


@app.get("/api/admin/users")
def admin_users(admin=Depends(require_permission("customers.view"))):
    return {"status": "success", "users": fetch_all(
        "SELECT id,name,email,phone,role,is_active,created_at FROM users ORDER BY id DESC"
    )}


@app.put("/api/admin/users/{user_id}/deactivate")
def admin_deactivate_user(user_id: int, admin=Depends(require_permission("customers.update"))):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    result = execute("UPDATE users SET is_active=0 WHERE id=? AND role='customer'", (user_id,))
    if result["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="Customer not found")
    return {"status": "success", "message": "Customer account deactivated"}


@app.get("/api/admin/payments")
def admin_payments(admin=Depends(require_permission("payments.view"))):
    return {"status": "success", "payments": fetch_all("SELECT * FROM payments ORDER BY id DESC")}


@app.put("/api/admin/payments/cod/{order_id}")
def admin_update_cod_payment(order_id: int, data: CodPaymentUpdate, admin=Depends(require_permission("payments.cod_collect"))):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute("SELECT id,user_id,order_number,payment_method,payment_status,order_status,total FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        if order["payment_method"] != "COD":
            raise HTTPException(status_code=400, detail="Only COD orders can be updated via COD payment endpoint")
        if order["order_status"] == "cancelled":
            raise HTTPException(status_code=409, detail="Cannot update COD payment for a cancelled order")
        if order["payment_status"] == "paid":
            raise HTTPException(status_code=409, detail="COD payment has already been collected")

        new_order_payment_status = "paid" if data.status == "collected" else "failed"
        cod_row = conn.execute("SELECT id FROM payments WHERE order_id=? AND provider='cod' ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
        if cod_row is not None:
            conn.execute(
                "UPDATE payments SET status=?,failure_reason=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (data.status, data.note if data.status == "failed" else None, cod_row["id"])
            )
        else:
            conn.execute(
                "INSERT INTO payments(order_id,provider,amount,currency,status,failure_reason) VALUES(?,?,?,?,?,?)",
                (order_id, "cod", order["total"], "INR", data.status, data.note if data.status == "failed" else None)
            )
        conn.execute("UPDATE orders SET payment_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_order_payment_status, order_id))
        if new_order_payment_status == "paid":
            cod_pid = cod_row["id"] if cod_row is not None else conn.execute(
                "SELECT id FROM payments WHERE order_id=? AND provider='cod' ORDER BY id DESC LIMIT 1", (order_id,)
            ).fetchone()["id"]
            _issue_payment_receipt(
                conn,
                receipt_type="cod_collection",
                order_id=order_id,
                payment_id=cod_pid,
                user_id=order["user_id"],
                amount=float(order["total"]),
                payment_method="COD",
                provider_reference=order["order_number"],
            )
            _maybe_award_loyalty_points_for_order(conn, order_id, admin["id"])
            enqueue_notification(
                conn,
                user_id=order["user_id"],
                notification_type="cod_collected",
                title=f"COD Payment Received for {order['order_number']}",
                message=f"Cash on Delivery payment of Rs. {float(order['total']):.2f} has been received for order {order['order_number']}. Thank you!",
                category="transactional",
                related_entity_type="payment",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"cod_collected:order:{order_id}",
                template_key="cod_collected",
                template_vars={"order_number": order["order_number"], "amount": f"{float(order['total']):.2f}"},
                essential=True,
            )
        else:
            fail_reason = data.note or "COD collection failed"
            enqueue_notification(
                conn,
                user_id=order["user_id"],
                notification_type="payment_failed",
                title=f"Payment Failed for {order['order_number']}",
                message=f"Payment for order {order['order_number']} could not be completed ({fail_reason}).",
                category="transactional",
                related_entity_type="payment",
                related_entity_id=order_id,
                action_url=f"/orders/{order_id}",
                idempotency_key=f"cod_failed:order:{order_id}",
                template_key="payment_failed",
                template_vars={"order_number": order["order_number"], "reason": fail_reason},
                essential=True,
            )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error updating COD payment for order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not update COD payment")
    finally:
        conn.close()
    return {"status": "success", "message": f"COD payment marked as {data.status}", "order": order_details(order_id)}


@app.post("/api/admin/orders/{order_id}/refund")
def admin_initiate_refund(order_id: int, data: Optional[RefundInput] = None, admin=Depends(require_permission("payments.refund"))):
    order = fetch_one("SELECT * FROM orders WHERE id=?", (order_id,))
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order["payment_method"] != "RAZORPAY":
        raise HTTPException(status_code=400, detail="Online gateway refunds apply only to Razorpay orders")
    if order["payment_status"] not in ("paid", "refund_pending", "refund_failed"):
        raise HTTPException(status_code=409, detail=f"Order payment status '{order['payment_status']}' is not eligible for refund")

    payment = fetch_one("""
        SELECT * FROM payments WHERE order_id=? AND provider='razorpay' AND status='paid'
        ORDER BY id DESC LIMIT 1
    """, (order_id,))
    if payment is None or not payment.get("provider_payment_id"):
        raise HTTPException(status_code=409, detail="No verified paid Razorpay transaction found for this order")

    existing_refund = fetch_one("""
        SELECT id,status FROM refunds WHERE payment_id=? AND status IN ('processing','succeeded')
        ORDER BY id DESC LIMIT 1
    """, (payment["id"],))
    if existing_refund is not None:
        raise HTTPException(status_code=409, detail=f"A refund ({existing_refund['status']}) already exists for this payment")

    refund_amount = round(float(data.amount if data and data.amount is not None else payment["amount"]), 2)
    if refund_amount > round(float(payment["amount"]), 2):
        raise HTTPException(status_code=400, detail="Refund amount cannot exceed paid amount")
    reason = data.reason if data and data.reason else "Admin initiated refund"

    gateway_refund = razorpay_request(f"payments/{payment['provider_payment_id']}/refund", payload={
        "amount": int(round(refund_amount * 100)),
        "notes": {"shopease_order_id": str(order_id), "reason": reason}
    })
    gw_status = str(gateway_refund.get("status", "pending")).lower()
    if gw_status == "processed":
        refund_status = "succeeded"
        order_payment_status = "refunded"
    elif gw_status == "failed":
        refund_status = "failed"
        order_payment_status = "refund_failed"
    else:
        refund_status = "processing"
        order_payment_status = "refund_processing"

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        refund_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO refunds(order_id,payment_id,provider,provider_refund_id,amount,reason,status,updated_at)
            VALUES(?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        """, (order_id, payment["id"], "razorpay", gateway_refund.get("id"), refund_amount, reason, refund_status))
        conn.execute("UPDATE orders SET payment_status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_payment_status, order_id))
        if refund_status == "succeeded":
            _issue_payment_receipt(
                conn,
                receipt_type="refund_confirmation",
                order_id=order_id,
                refund_id=refund_id,
                user_id=order["user_id"],
                amount=refund_amount,
                payment_method="RAZORPAY",
                provider_reference=str(gateway_refund.get("id") or ""),
            )
            _maybe_reverse_loyalty_points_for_order(conn, order_id, reason, admin["id"])
        ref_notif_type = (
            "refund_succeeded" if refund_status == "succeeded"
            else "refund_failed" if refund_status == "failed"
            else "refund_processing"
        )
        enqueue_notification(
            conn,
            user_id=order["user_id"],
            notification_type=ref_notif_type,
            title=f"Refund {refund_status.title()} for {order['order_number']}",
            message=f"Refund of Rs. {refund_amount:.2f} for order {order['order_number']} is {refund_status}.",
            category="transactional",
            related_entity_type="refund",
            related_entity_id=order_id,
            action_url=f"/orders/{order_id}",
            idempotency_key=f"{ref_notif_type}:{refund_id}",
            template_key=ref_notif_type,
            template_vars={"order_number": order["order_number"], "amount": f"{refund_amount:.2f}"},
            essential=True,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error recording refund for order_id=%s", order_id)
        raise HTTPException(status_code=500, detail="Could not record refund")
    finally:
        conn.close()

    return {
        "status": "success",
        "message": f"Refund status: {refund_status}",
        "refund": fetch_one("SELECT * FROM refunds WHERE id=?", (refund_id,)),
        "order": order_details(order_id),
    }


@app.get("/api/admin/orders/{order_id}/refunds")
def admin_order_refunds(order_id: int, admin=Depends(require_permission("payments.view"))):
    if fetch_one("SELECT id FROM orders WHERE id=?", (order_id,)) is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"status": "success", "refunds": fetch_all("SELECT * FROM refunds WHERE order_id=? ORDER BY id DESC", (order_id,))}


# --------------------------- Admin Shared Inventory & Counter Sales ---------------------------

@app.post("/api/admin/inventory/in-store-sale", status_code=201)
def admin_in_store_sale(data: InStoreSaleInput, admin=Depends(require_permission("pos.create_sale"))):
    store_cfg = _load_store_settings()
    pos_flag_map = {"CASH": "pos_cash_enabled", "UPI": "pos_upi_enabled", "CARD": "pos_card_enabled"}
    pos_flag = pos_flag_map.get(data.payment_method)
    if pos_flag and not store_cfg.get(pos_flag, True):
        raise HTTPException(status_code=409, detail=f"POS payment method '{data.payment_method}' is disabled in Store Settings")

    sale_ref = data.sale_reference.strip()
    if not sale_ref:
        raise HTTPException(status_code=422, detail="sale_reference is required")

    # Reject duplicate variant_ids within the same request for clarity
    seen_vids = set()
    for it in data.items:
        if it.variant_id in seen_vids:
            raise HTTPException(status_code=422, detail="Duplicate variant_id in items; combine quantities instead")
        seen_vids.add(it.variant_id)

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing_sale = conn.execute(
            "SELECT * FROM in_store_sales WHERE sale_reference=?",
            (sale_ref,)
        ).fetchone()
        if existing_sale is not None:
            existing_items = conn.execute(
                "SELECT * FROM in_store_sale_items WHERE sale_id=? ORDER BY variant_id",
                (existing_sale["id"],)
            ).fetchall()
            existing_sig = sorted((int(r["variant_id"]), int(r["quantity"])) for r in existing_items)
            incoming_sig = sorted((int(i.variant_id), int(i.quantity)) for i in data.items)
            incoming_cust_name = _clean_optional_text(data.customer_name)
            if incoming_cust_name is None and data.customer_id is not None:
                c_row = conn.execute("SELECT name FROM users WHERE id=?", (data.customer_id,)).fetchone()
                if c_row is not None:
                    incoming_cust_name = c_row["name"]
            same_meta = (
                existing_sale["payment_method"] == data.payment_method
                and (existing_sale["customer_id"] or None) == data.customer_id
                and (existing_sale["customer_name"] or None) == incoming_cust_name
                and (existing_sale["notes"] or None) == (_clean_optional_text(data.notes))
                and (existing_sale["discount_id"] or None) == data.discount_id
                and int(existing_sale["loyalty_points_redeemed"] or 0) == int(data.redeem_points or 0)
            )
            if not (same_meta and existing_sig == incoming_sig):
                raise HTTPException(
                    status_code=409,
                    detail="sale_reference already exists with different sale details"
                )
            conn.commit()
            return {
                "status": "success",
                "already_recorded": True,
                "sale": dict(existing_sale),
                "items": [dict(r) for r in existing_items],
            }

        db_adapter.lock_variants_for_update(conn, [it.variant_id for it in data.items])
        prepared_items = []
        total_amount = 0.0
        for item in data.items:
            row = conn.execute("""
                SELECT pv.*, p.name AS product_name, p.is_active AS product_is_active
                FROM product_variants pv
                JOIN products p ON p.id = pv.product_id
                WHERE pv.id = ?
            """, (item.variant_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail=f"Variant {item.variant_id} not found")
            if item.product_id is not None and row["product_id"] != item.product_id:
                raise HTTPException(status_code=404, detail="Variant does not belong to specified product")
            # Explicit product-variant relationship check
            rel_check = conn.execute(
                "SELECT id FROM product_variants WHERE id=? AND product_id=?",
                (item.variant_id, row["product_id"])
            ).fetchone()
            if rel_check is None:
                raise HTTPException(status_code=404, detail="Invalid product-variant relationship")
            if not row["is_active"] or not row["product_is_active"]:
                raise HTTPException(status_code=409, detail=f"{row['product_name']} ({row['variant_name']}) is inactive")

            unit_price = float(row["price"])
            line_total = round(unit_price * item.quantity, 2)
            total_amount = round(total_amount + line_total, 2)
            prepared_items.append({
                "product_id": row["product_id"],
                "variant_id": row["id"],
                "product_name": row["product_name"],
                "variant_label": row["variant_name"],
                "sku": row["sku"],
                "unit_price": unit_price,
                "quantity": item.quantity,
                "line_total": line_total,
            })

        linked_customer_name = _clean_optional_text(data.customer_name)
        if data.customer_id is not None:
            cust_row = conn.execute("SELECT id, name, is_active FROM users WHERE id=?", (data.customer_id,)).fetchone()
            if cust_row is None or not cust_row["is_active"]:
                raise HTTPException(status_code=404, detail="Selected customer not found or inactive")
            if not linked_customer_name:
                linked_customer_name = cust_row["name"]

        eval_res = _evaluate_promo_and_loyalty(
            conn,
            channel="pos",
            customer_id=data.customer_id,
            items=prepared_items,
            subtotal=total_amount,
            discount_id=data.discount_id,
            discount_code=data.discount_code,
            redeem_points=data.redeem_points,
        )
        pos_discount = eval_res["total_discount"]
        final_pos_total = round(max(0.0, total_amount - pos_discount), 2)
        d_row = eval_res["discount_row"]
        notes = _clean_optional_text(data.notes)
        sale_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO in_store_sales(
                sale_reference,payment_method,total_amount,customer_name,notes,created_by,
                customer_id,subtotal,discount_amount,discount_id,discount_name,
                loyalty_points_redeemed,loyalty_discount_amount
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            sale_ref, data.payment_method, final_pos_total, linked_customer_name, notes, admin["id"],
            data.customer_id, total_amount, pos_discount,
            d_row["id"] if d_row else None, d_row["name"] if d_row else None,
            eval_res["loyalty_points_redeemed"], eval_res["loyalty_discount"]
        ))
        _commit_promo_and_loyalty_redemption(
            conn,
            eval_res=eval_res,
            channel="pos",
            customer_id=data.customer_id,
            sale_id=sale_id,
            actor_id=admin["id"],
        )
        _maybe_award_loyalty_points_for_pos(conn, sale_id, data.customer_id, final_pos_total, admin["id"])

        for prep in prepared_items:
            apply_variant_stock_movement(
                conn,
                variant_id=prep["variant_id"],
                movement_type="in_store_sale",
                quantity_change=-prep["quantity"],
                reason="Physical counter sale",
                reference_id=sale_ref,
                notes=notes,
                created_by=admin["id"],
                require_active=True,
                product_id=prep["product_id"],
            )
            conn.execute("""
                INSERT INTO in_store_sale_items(
                    sale_id,product_id,variant_id,product_name,variant_label,sku,unit_price,quantity,line_total
                )
                VALUES(?,?,?,?,?,?,?,?,?)
            """, (
                sale_id, prep["product_id"], prep["variant_id"], prep["product_name"],
                prep["variant_label"], prep["sku"], prep["unit_price"], prep["quantity"], prep["line_total"]
            ))

        rcp_number = f"RCP-{sale_id:06d}"
        conn.execute("""
            INSERT INTO pos_receipts(
                in_store_sale_id, receipt_number,
                business_name_snapshot, business_address_snapshot, business_contact_snapshot,
                gstin_snapshot, footer_snapshot, terms_snapshot
            )
            VALUES(?,?,?,?,?,?,?,?)
        """, (
            sale_id, rcp_number,
            str(store_cfg.get("invoice_business_name") or "Sri Sai Balaji Kirana and General Stores"),
            str(store_cfg.get("invoice_address") or "Medak, Telangana - 502110, India"),
            str(store_cfg.get("invoice_contact") or ""),
            str(store_cfg.get("invoice_gstin") or ""),
            str(store_cfg.get("invoice_footer") or ""),
            str(store_cfg.get("invoice_terms") or ""),
        ))
        _issue_payment_receipt(
            conn,
            receipt_type="pos_payment",
            in_store_sale_id=sale_id,
            user_id=data.customer_id,
            amount=float(total_amount),
            payment_method=data.payment_method,
            provider_reference=rcp_number,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error recording in-store sale ref=%s", sale_ref)
        raise HTTPException(status_code=500, detail="Could not record in-store sale")
    finally:
        conn.close()

    return {
        "status": "success",
        "already_recorded": False,
        "sale": fetch_one("SELECT * FROM in_store_sales WHERE id=?", (sale_id,)),
        "items": fetch_all("SELECT * FROM in_store_sale_items WHERE sale_id=? ORDER BY id", (sale_id,)),
        "receipt": fetch_one("SELECT * FROM pos_receipts WHERE in_store_sale_id=?", (sale_id,)),
    }


@app.post("/api/admin/inventory/restock")
def admin_restock_variant(data: RestockInput, admin=Depends(require_permission("inventory.restock"))):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        res = apply_variant_stock_movement(
            conn,
            variant_id=data.variant_id,
            movement_type="restock",
            quantity_change=data.quantity,
            reason=data.reason.strip(),
            reference_id=_clean_optional_text(data.supplier_reference),
            notes=_clean_optional_text(data.notes),
            created_by=admin["id"],
            require_active=False,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error restocking variant_id=%s", data.variant_id)
        raise HTTPException(status_code=500, detail="Could not restock variant")
    finally:
        conn.close()

    return {
        "status": "success",
        "message": "Stock replenished",
        "stock_before": res["stock_before"],
        "stock_after": res["stock_after"],
        "movement_id": res["movement_id"],
        "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (data.variant_id,)),
    }


@app.post("/api/admin/inventory/adjust")
def admin_adjust_variant_stock(data: StockAdjustInput, admin=Depends(require_permission("inventory.adjust"))):
    if data.quantity_change == 0:
        raise HTTPException(status_code=422, detail="quantity_change cannot be zero")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        res = apply_variant_stock_movement(
            conn,
            variant_id=data.variant_id,
            movement_type="adjustment",
            quantity_change=data.quantity_change,
            reason=data.reason.strip(),
            notes=_clean_optional_text(data.notes),
            created_by=admin["id"],
            require_active=False,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error adjusting variant_id=%s", data.variant_id)
        raise HTTPException(status_code=500, detail="Could not adjust stock")
    finally:
        conn.close()

    return {
        "status": "success",
        "message": "Stock adjusted",
        "stock_before": res["stock_before"],
        "stock_after": res["stock_after"],
        "movement_id": res["movement_id"],
        "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (data.variant_id,)),
    }


@app.post("/api/admin/inventory/return")
def admin_return_stock(data: StockReturnInput, admin=Depends(require_permission("inventory.return"))):
    if not data.is_sellable:
        raise HTTPException(
            status_code=409,
            detail="Damaged, expired, or unsellable goods cannot be restocked into sellable inventory"
        )
    ret_ref = data.return_reference.strip()
    src_ref = data.source_reference.strip()
    user_notes = _clean_optional_text(data.notes)

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        dup = conn.execute(
            "SELECT id FROM stock_movements WHERE movement_type='return' AND reference_id=?",
            (ret_ref,)
        ).fetchone()
        if dup is not None:
            raise HTTPException(status_code=409, detail="Duplicate return_reference")

        if data.source_type == "online_order":
            ord_row = conn.execute(
                "SELECT id,order_status FROM orders WHERE order_number=?",
                (src_ref,)
            ).fetchone()
            if ord_row is None:
                raise HTTPException(status_code=404, detail="Source online order not found")
            if ord_row["order_status"] == "cancelled":
                raise HTTPException(status_code=409, detail="Cancelled order stock was already restored")
            sold_row = conn.execute(
                "SELECT COALESCE(SUM(quantity),0) AS qty FROM order_items WHERE order_id=? AND variant_id=?",
                (ord_row["id"], data.variant_id)
            ).fetchone()
        else:
            sale_row = conn.execute(
                "SELECT id FROM in_store_sales WHERE sale_reference=?",
                (src_ref,)
            ).fetchone()
            if sale_row is None:
                raise HTTPException(status_code=404, detail="Source in-store sale not found")
            sold_row = conn.execute(
                "SELECT COALESCE(SUM(quantity),0) AS qty FROM in_store_sale_items WHERE sale_id=? AND variant_id=?",
                (sale_row["id"], data.variant_id)
            ).fetchone()

        sold_qty = int(sold_row["qty"])
        if sold_qty <= 0:
            raise HTTPException(status_code=404, detail="Variant was not found in the specified source sale/order")

        prev_ret = conn.execute("""
            SELECT COALESCE(SUM(quantity_change),0) AS qty
            FROM stock_movements
            WHERE movement_type='return' AND variant_id=? AND source_type=? AND source_reference=?
        """, (data.variant_id, data.source_type, src_ref)).fetchone()
        already_returned = int(prev_ret["qty"])
        if already_returned + data.quantity > sold_qty:
            raise HTTPException(
                status_code=409,
                detail=f"Return quantity exceeds sold quantity ({sold_qty - already_returned} remaining)"
            )

        res = apply_variant_stock_movement(
            conn,
            variant_id=data.variant_id,
            movement_type="return",
            quantity_change=data.quantity,
            reason=data.reason.strip(),
            reference_id=ret_ref,
            notes=user_notes,
            created_by=admin["id"],
            require_active=False,
            source_type=data.source_type,
            source_reference=src_ref,
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error recording stock return ref=%s", ret_ref)
        raise HTTPException(status_code=500, detail="Could not record stock return")
    finally:
        conn.close()

    return {
        "status": "success",
        "message": "Sellable return restocked",
        "stock_before": res["stock_before"],
        "stock_after": res["stock_after"],
        "movement_id": res["movement_id"],
        "variant": fetch_one("SELECT * FROM product_variants WHERE id=?", (data.variant_id,)),
    }


@app.get("/api/admin/inventory/movements")
def admin_list_stock_movements(
    variant_id: Optional[int] = None,
    product_id: Optional[int] = None,
    movement_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("inventory.view")),
):
    where = ["1=1"]
    params = []
    if variant_id is not None:
        where.append("m.variant_id = ?")
        params.append(variant_id)
    if product_id is not None:
        where.append("m.product_id = ?")
        params.append(product_id)
    if movement_type is not None:
        where.append("m.movement_type = ?")
        params.append(movement_type)
    if date_from is not None:
        where.append("m.created_at >= ?")
        params.append(date_from)
    if date_to is not None:
        where.append("m.created_at <= ?")
        params.append(date_to)

    where_sql = " AND ".join(where)
    total = fetch_one(f"SELECT COUNT(*) AS total FROM stock_movements m WHERE {where_sql}", tuple(params))["total"]
    rows = fetch_all(f"""
        SELECT m.id, m.product_id, p.name AS product_name,
               m.variant_id, pv.variant_name AS variant_label, pv.sku,
               m.movement_type, m.quantity_change, m.stock_before, m.stock_after,
               m.reason, m.reference_id, m.source_type, m.source_reference,
               m.notes, m.created_by, m.created_at
        FROM stock_movements m
        JOIN products p ON p.id = m.product_id
        JOIN product_variants pv ON pv.id = m.variant_id
        WHERE {where_sql}
        ORDER BY m.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params) + (limit, offset))
    return {"status": "success", "total": total, "limit": limit, "offset": offset, "movements": rows}


@app.get("/api/admin/inventory/low-stock")
def admin_low_stock(admin=Depends(require_permission("inventory.view"))):
    rows = fetch_all("""
        SELECT pv.id AS variant_id, pv.product_id, p.name AS product_name,
               pv.variant_name, pv.sku, pv.stock, pv.low_stock_threshold
        FROM product_variants pv
        JOIN products p ON p.id = pv.product_id
        WHERE p.is_active = 1 AND pv.is_active = 1 AND pv.stock <= pv.low_stock_threshold
        ORDER BY pv.stock ASC, pv.id ASC
    """)
    out_of_stock = []
    approaching = []
    for r in rows:
        item = dict(r)
        if int(item["stock"]) == 0:
            item["status"] = "out_of_stock"
            out_of_stock.append(item)
        else:
            item["status"] = "approaching_low_stock"
            approaching.append(item)
    return {
        "status": "success",
        "out_of_stock": out_of_stock,
        "approaching_low_stock": approaching,
    }


# --------------------------- Admin Sales, Revenue & Business Reports ---------------------------

IST_TZ = timezone(timedelta(hours=5, minutes=30))
# IST date predicates use _ist_date(col) -> db_adapter.ist_date_expr(col, engine=get_db_engine())
ONLINE_COLLECTED_STATUSES = ("paid", "refund_pending", "refund_processing", "refunded", "refund_failed")


def _parse_report_date(val: Optional[str], field_name: str) -> Optional[str]:
    if val is None or not val.strip():
        return None
    cleaned = val.strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail=f"{field_name} must be in YYYY-MM-DD format")
    return cleaned


def _validate_date_range(start_date: Optional[str], end_date: Optional[str]):
    sd = _parse_report_date(start_date, "start_date")
    ed = _parse_report_date(end_date, "end_date")
    if sd and ed and sd > ed:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date")
    return sd, ed


def _compute_period_metrics(start_date: Optional[str], end_date: Optional[str], source: str = "all", payment_method: Optional[str] = None):
    include_online = source in ("all", "online")
    include_physical = source in ("all", "physical")

    online_where = ["1=1"]
    online_params = []
    if start_date:
        online_where.append(f"{_ist_date('o.created_at')} >= ?")
        online_params.append(start_date)
    if end_date:
        online_where.append(f"{_ist_date('o.created_at')} <= ?")
        online_params.append(end_date)
    if payment_method:
        if payment_method in ("COD", "RAZORPAY"):
            online_where.append("o.payment_method = ?")
            online_params.append(payment_method)
        else:
            include_online = False

    phys_where = ["1=1"]
    phys_params = []
    if start_date:
        phys_where.append(f"{_ist_date('s.created_at')} >= ?")
        phys_params.append(start_date)
    if end_date:
        phys_where.append(f"{_ist_date('s.created_at')} <= ?")
        phys_params.append(end_date)
    if payment_method:
        if payment_method in ("CASH", "UPI", "CARD"):
            phys_where.append("s.payment_method = ?")
            phys_params.append(payment_method)
        else:
            include_physical = False

    if include_online:
        o_sql = f"""
            SELECT
                COUNT(*) AS total_orders,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN 1 ELSE 0 END), 0) AS valid_orders,
                COALESCE(SUM(CASE WHEN o.order_status = 'cancelled' THEN 1 ELSE 0 END), 0) AS cancelled_orders,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN o.subtotal ELSE 0 END), 0) AS online_gross_subtotal,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN o.discount ELSE 0 END), 0) AS online_discounts,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN COALESCE(o.loyalty_discount_amount,0) ELSE 0 END), 0) AS online_loyalty_discounts,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN o.total ELSE 0 END), 0) AS online_sales_value,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN o.delivery_charge ELSE 0 END), 0) AS online_delivery_charges,
                COALESCE(SUM(CASE WHEN o.order_status = 'cancelled' THEN o.total ELSE 0 END), 0) AS cancelled_order_value,
                COALESCE(SUM(CASE WHEN o.payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed') THEN o.total ELSE 0 END), 0) AS online_collected,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' AND o.payment_method = 'COD' AND o.payment_status = 'pending' THEN o.total ELSE 0 END), 0) AS pending_cod_amount,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' AND o.payment_method = 'RAZORPAY' AND o.payment_status = 'pending' THEN o.total ELSE 0 END), 0) AS pending_online_amount,
                COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' AND o.payment_status = 'failed' THEN o.total ELSE 0 END), 0) AS failed_payment_amount
            FROM orders o
            WHERE {' AND '.join(online_where)}
        """
        o_row = fetch_one(o_sql, tuple(online_params))
        r_sql = f"""
            SELECT
                COALESCE(SUM(CASE WHEN r.status = 'succeeded' THEN r.amount ELSE 0 END), 0) AS successful_refunds,
                COALESCE(SUM(CASE WHEN r.status IN ('refund_pending','processing') THEN r.amount ELSE 0 END), 0) AS pending_refunds_table,
                COALESCE(SUM(CASE WHEN r.status = 'failed' THEN r.amount ELSE 0 END), 0) AS failed_refunds
            FROM refunds r
            JOIN orders o ON o.id = r.order_id
            WHERE {' AND '.join(online_where)}
        """
        r_row = fetch_one(r_sql, tuple(online_params))
        # Orders marked refund_pending without a refund record yet
        rp_unrecorded = fetch_one(f"""
            SELECT COALESCE(SUM(o.total), 0) AS amt
            FROM orders o
            WHERE {' AND '.join(online_where)}
              AND o.payment_status = 'refund_pending'
              AND NOT EXISTS (SELECT 1 FROM refunds r WHERE r.order_id = o.id)
        """, tuple(online_params))["amt"]
    else:
        o_row = {
            "total_orders": 0, "valid_orders": 0, "cancelled_orders": 0,
            "online_gross_subtotal": 0.0, "online_discounts": 0.0, "online_loyalty_discounts": 0.0,
            "online_sales_value": 0.0, "online_delivery_charges": 0.0, "cancelled_order_value": 0.0,
            "online_collected": 0.0, "pending_cod_amount": 0.0, "pending_online_amount": 0.0, "failed_payment_amount": 0.0,
        }
        r_row = {"successful_refunds": 0.0, "pending_refunds_table": 0.0, "failed_refunds": 0.0}
        rp_unrecorded = 0.0

    if include_physical:
        p_row = fetch_one(f"""
            SELECT
                COUNT(*) AS physical_sales_count,
                COALESCE(SUM(COALESCE(s.subtotal, s.total_amount)), 0) AS pos_gross_subtotal,
                COALESCE(SUM(COALESCE(s.discount_amount, 0)), 0) AS pos_discounts,
                COALESCE(SUM(COALESCE(s.loyalty_discount_amount, 0)), 0) AS pos_loyalty_discounts,
                COALESCE(SUM(s.total_amount), 0) AS physical_sales_value
            FROM in_store_sales s
            WHERE {' AND '.join(phys_where)}
        """, tuple(phys_params))
    else:
        p_row = {
            "physical_sales_count": 0, "pos_gross_subtotal": 0.0,
            "pos_discounts": 0.0, "pos_loyalty_discounts": 0.0, "physical_sales_value": 0.0,
        }

    online_sales = round(float(o_row["online_sales_value"]), 2)
    physical_sales = round(float(p_row["physical_sales_value"]), 2)
    combined_sales = round(online_sales + physical_sales, 2)
    online_collected = round(float(o_row["online_collected"]), 2)
    physical_collected = physical_sales
    actual_collected = round(online_collected + physical_collected, 2)
    successful_refunds = round(float(r_row["successful_refunds"]), 2)
    pending_refunds = round(float(r_row["pending_refunds_table"]) + float(rp_unrecorded), 2)
    failed_refunds = round(float(r_row["failed_refunds"]), 2)
    net_collected = round(actual_collected - successful_refunds, 2)

    valid_tx_count = int(o_row["valid_orders"]) + int(p_row["physical_sales_count"])
    avg_value = round(combined_sales / valid_tx_count, 2) if valid_tx_count > 0 else 0.0

    online_gross_subtotal = round(float(o_row["online_gross_subtotal"]), 2)
    online_discounts = round(float(o_row["online_discounts"]), 2)
    pos_gross_subtotal = round(float(p_row["pos_gross_subtotal"]), 2)
    pos_discounts = round(float(p_row["pos_discounts"]), 2)
    total_discounts = round(online_discounts + pos_discounts, 2)
    loyalty_redemption_value = round(float(o_row["online_loyalty_discounts"]) + float(p_row["pos_loyalty_discounts"]), 2)

    return {
        "total_online_orders": int(o_row["total_orders"]),
        "valid_online_orders": int(o_row["valid_orders"]),
        "cancelled_online_orders": int(o_row["cancelled_orders"]),
        "total_physical_sales": int(p_row["physical_sales_count"]),
        "online_gross_subtotal": online_gross_subtotal,
        "online_discounts": online_discounts,
        "pos_gross_subtotal": pos_gross_subtotal,
        "pos_discounts": pos_discounts,
        "total_discounts": total_discounts,
        "loyalty_redemption_value": loyalty_redemption_value,
        "online_sales_value": online_sales,
        "physical_sales_value": physical_sales,
        "total_combined_sales_value": combined_sales,
        "online_delivery_charges": round(float(o_row["online_delivery_charges"]), 2),
        "cancelled_order_value": round(float(o_row["cancelled_order_value"]), 2),
        "online_collected": online_collected,
        "physical_collected": physical_collected,
        "actual_amount_collected": actual_collected,
        "pending_cod_amount": round(float(o_row["pending_cod_amount"]), 2),
        "pending_online_amount": round(float(o_row["pending_online_amount"]), 2),
        "failed_payment_amount": round(float(o_row["failed_payment_amount"]), 2),
        "successful_refunds": successful_refunds,
        "pending_refunds": pending_refunds,
        "failed_refunds": failed_refunds,
        "net_collected_revenue": net_collected,
        "average_order_value": avg_value,
    }


@app.get("/api/admin/reports/summary")
def admin_reports_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    source: Literal["all", "online", "physical"] = "all",
    payment_method: Optional[Literal["COD", "RAZORPAY", "CASH", "UPI", "CARD"]] = None,
    admin=Depends(require_permission("reports.view")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    now_ist = datetime.now(IST_TZ).date()
    today_str = now_ist.isoformat()
    week_start_str = (now_ist - timedelta(days=now_ist.weekday())).isoformat()
    month_start_str = now_ist.replace(day=1).isoformat()

    return {
        "status": "success",
        "timezone": "Asia/Kolkata",
        "filters": {"start_date": sd, "end_date": ed, "source": source, "payment_method": payment_method},
        "summary": _compute_period_metrics(sd, ed, source, payment_method),
        "periods": {
            "today": _compute_period_metrics(today_str, today_str, source, payment_method),
            "this_week": _compute_period_metrics(week_start_str, today_str, source, payment_method),
            "this_month": _compute_period_metrics(month_start_str, today_str, source, payment_method),
        },
    }


@app.get("/api/admin/reports/sales-trend")
def admin_reports_sales_trend(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    source: Literal["all", "online", "physical"] = "all",
    payment_method: Optional[Literal["COD", "RAZORPAY", "CASH", "UPI", "CARD"]] = None,
    admin=Depends(require_permission("reports.view")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    daily = {}

    if source in ("all", "online") and (payment_method is None or payment_method in ("COD", "RAZORPAY")):
        where = ["o.order_status <> 'cancelled'"]
        params = []
        if sd:
            where.append(f"{_ist_date('o.created_at')} >= ?")
            params.append(sd)
        if ed:
            where.append(f"{_ist_date('o.created_at')} <= ?")
            params.append(ed)
        if payment_method:
            where.append("o.payment_method = ?")
            params.append(payment_method)
        rows = fetch_all(f"""
            SELECT
                {_ist_date('o.created_at')} AS day,
                COUNT(*) AS online_orders,
                COALESCE(SUM(o.total), 0) AS online_sales,
                COALESCE(SUM(CASE WHEN o.payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed') THEN o.total ELSE 0 END), 0) AS online_collected
            FROM orders o
            WHERE {' AND '.join(where)}
            GROUP BY day
            ORDER BY day ASC
        """, tuple(params))
        for r in rows:
            d = _norm_day_str(r["day"])
            daily.setdefault(d, {"date": d, "online_orders": 0, "online_sales": 0.0, "physical_sales_count": 0, "physical_sales": 0.0, "combined_sales": 0.0, "collected_amount": 0.0})
            daily[d]["online_orders"] = int(r["online_orders"])
            daily[d]["online_sales"] = round(float(r["online_sales"]), 2)
            daily[d]["collected_amount"] = round(daily[d]["collected_amount"] + float(r["online_collected"]), 2)

    if source in ("all", "physical") and (payment_method is None or payment_method in ("CASH", "UPI", "CARD")):
        where = ["1=1"]
        params = []
        if sd:
            where.append(f"{_ist_date('s.created_at')} >= ?")
            params.append(sd)
        if ed:
            where.append(f"{_ist_date('s.created_at')} <= ?")
            params.append(ed)
        if payment_method:
            where.append("s.payment_method = ?")
            params.append(payment_method)
        rows = fetch_all(f"""
            SELECT
                {_ist_date('s.created_at')} AS day,
                COUNT(*) AS physical_sales_count,
                COALESCE(SUM(s.total_amount), 0) AS physical_sales
            FROM in_store_sales s
            WHERE {' AND '.join(where)}
            GROUP BY day
            ORDER BY day ASC
        """, tuple(params))
        for r in rows:
            d = _norm_day_str(r["day"])
            daily.setdefault(d, {"date": d, "online_orders": 0, "online_sales": 0.0, "physical_sales_count": 0, "physical_sales": 0.0, "combined_sales": 0.0, "collected_amount": 0.0})
            daily[d]["physical_sales_count"] = int(r["physical_sales_count"])
            daily[d]["physical_sales"] = round(float(r["physical_sales"]), 2)
            daily[d]["collected_amount"] = round(daily[d]["collected_amount"] + float(r["physical_sales"]), 2)

    trend = []
    for d in sorted(daily.keys()):
        entry = daily[d]
        entry["combined_sales"] = round(entry["online_sales"] + entry["physical_sales"], 2)
        trend.append(entry)

    return {"status": "success", "timezone": "Asia/Kolkata", "trend": trend}


@app.get("/api/admin/reports/online-sales")
def admin_reports_online_sales(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
    order_status: Optional[str] = None,
    payment_status: Optional[str] = None,
    payment_method: Optional[str] = None,
    fulfillment_type: Optional[str] = None,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("reports.view")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    where = ["1=1"]
    params = []
    if sd:
        where.append(f"{_ist_date('o.created_at')} >= ?")
        params.append(sd)
    if ed:
        where.append(f"{_ist_date('o.created_at')} <= ?")
        params.append(ed)
    if order_status:
        where.append("o.order_status = ?")
        params.append(order_status)
    if payment_status:
        where.append("o.payment_status = ?")
        params.append(payment_status)
    if payment_method:
        where.append("o.payment_method = ?")
        params.append(payment_method)
    if fulfillment_type:
        where.append("o.fulfillment_type = ?")
        params.append(fulfillment_type)
    if search and search.strip():
        term = f"%{search.strip()}%"
        ord_col = "COALESCE(o.order_number,'')"
        phone_col = "COALESCE(u.phone,'')"
        where.append(f"({_ilike(ord_col)} OR {_ilike('u.name')} OR {_ilike(phone_col)})")
        params.extend([term, term, term])

    where_sql = " AND ".join(where)
    total = fetch_one(f"""
        SELECT COUNT(*) AS cnt
        FROM orders o
        JOIN users u ON u.id = o.user_id
        WHERE {where_sql}
    """, tuple(params))["cnt"]

    rows = fetch_all(f"""
        SELECT
            o.id, o.order_number, o.created_at, o.fulfillment_type,
            o.order_status, o.payment_method, o.payment_status,
            o.subtotal, o.delivery_charge, o.tax, o.discount, o.total,
            u.name AS customer_name, u.phone AS customer_phone,
            CASE WHEN o.payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed')
                 THEN o.total ELSE 0.0 END AS amount_collected,
            COALESCE((SELECT SUM(r.amount) FROM refunds r WHERE r.order_id = o.id AND r.status = 'succeeded'), 0.0) AS refunded_amount
        FROM orders o
        JOIN users u ON u.id = o.user_id
        WHERE {where_sql}
        ORDER BY o.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params) + (limit, offset))

    return {"status": "success", "total": total, "limit": limit, "offset": offset, "orders": rows}


@app.get("/api/admin/inventory/in-store-sales")
def admin_list_in_store_sales(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
    payment_method: Optional[Literal["CASH", "UPI", "CARD"]] = None,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("pos.view_history")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    where = ["1=1"]
    params = []
    if sd:
        where.append(f"{_ist_date('s.created_at')} >= ?")
        params.append(sd)
    if ed:
        where.append(f"{_ist_date('s.created_at')} <= ?")
        params.append(ed)
    if payment_method:
        where.append("s.payment_method = ?")
        params.append(payment_method)
    if search and search.strip():
        term = f"%{search.strip()}%"
        cust_col = "COALESCE(s.customer_name,'')"
        where.append(f"({_ilike('s.sale_reference')} OR {_ilike(cust_col)})")
        params.extend([term, term])

    where_sql = " AND ".join(where)
    total = fetch_one(f"SELECT COUNT(*) AS cnt FROM in_store_sales s WHERE {where_sql}", tuple(params))["cnt"]
    rows = fetch_all(f"""
        SELECT
            s.*,
            u.name AS created_by_name,
            COALESCE((SELECT SUM(si.quantity) FROM in_store_sale_items si WHERE si.sale_id = s.id), 0) AS total_units,
            COALESCE((SELECT COUNT(*) FROM in_store_sale_items si WHERE si.sale_id = s.id), 0) AS item_lines
        FROM in_store_sales s
        LEFT JOIN users u ON u.id = s.created_by
        WHERE {where_sql}
        ORDER BY s.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params) + (limit, offset))
    return {"status": "success", "total": total, "limit": limit, "offset": offset, "sales": rows}


@app.get("/api/admin/inventory/in-store-sales/{sale_id}")
def admin_get_in_store_sale_detail(sale_id: int, admin=Depends(require_permission("pos.view_history"))):
    sale = fetch_one("""
        SELECT s.*, u.name AS created_by_name
        FROM in_store_sales s
        LEFT JOIN users u ON u.id = s.created_by
        WHERE s.id = ?
    """, (sale_id,))
    if sale is None:
        raise HTTPException(status_code=404, detail="Physical counter sale not found")
    items = fetch_all("SELECT * FROM in_store_sale_items WHERE sale_id=? ORDER BY id", (sale_id,))
    return {"status": "success", "sale": sale, "items": items}


@app.get("/api/admin/reports/product-sales")
def admin_reports_product_sales(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    sort: Literal["qty_desc", "value_desc"] = "qty_desc",
    admin=Depends(require_permission("reports.view")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    o_where = ["o.order_status <> 'cancelled'"]
    o_params = []
    p_where = ["1=1"]
    p_params = []
    if sd:
        o_where.append(f"{_ist_date('o.created_at')} >= ?")
        o_params.append(sd)
        p_where.append(f"{_ist_date('s.created_at')} >= ?")
        p_params.append(sd)
    if ed:
        o_where.append(f"{_ist_date('o.created_at')} <= ?")
        o_params.append(ed)
        p_where.append(f"{_ist_date('s.created_at')} <= ?")
        p_params.append(ed)

    online_rows = fetch_all(f"""
        SELECT
            oi.product_id, oi.variant_id,
            oi.product_name, COALESCE(oi.variant_label, 'Standard') AS variant_name,
            oi.sku,
            COALESCE(SUM(oi.quantity), 0) AS qty,
            COALESCE(SUM(oi.line_total), 0) AS sales_value
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE {' AND '.join(o_where)}
        GROUP BY oi.product_id, oi.variant_id, oi.product_name, COALESCE(oi.variant_label, 'Standard'), oi.sku
    """, tuple(o_params))

    pos_rows = fetch_all(f"""
        SELECT
            si.product_id, si.variant_id,
            si.product_name, si.variant_label AS variant_name,
            si.sku,
            COALESCE(SUM(si.quantity), 0) AS qty,
            COALESCE(SUM(si.line_total), 0) AS sales_value
        FROM in_store_sale_items si
        JOIN in_store_sales s ON s.id = si.sale_id
        WHERE {' AND '.join(p_where)}
        GROUP BY si.product_id, si.variant_id, si.product_name, si.variant_label, si.sku
    """, tuple(p_params))

    # Lookup current catalog metadata & authoritative current stock (never used for historical qty)
    variants_meta = {}
    for vm in fetch_all("""
        SELECT pv.id AS variant_id, pv.stock AS current_stock, pv.sku, pv.variant_name,
               p.id AS product_id, p.name AS product_name, p.brand, p.category
        FROM product_variants pv
        JOIN products p ON p.id = pv.product_id
    """):
        variants_meta[vm["variant_id"]] = vm

    products_meta = {}
    for pm in fetch_all("SELECT id, name, brand, category FROM products"):
        products_meta[pm["id"]] = pm

    agg = {}

    def _merge_row(row, channel):
        vid = row["variant_id"]
        pid = row["product_id"]
        key = f"v:{vid}" if vid is not None else f"p:{pid}:{row['product_name']}:{row['variant_name']}"
        vm = variants_meta.get(vid) if vid is not None else None
        pm = products_meta.get(pid) if pid is not None else None
        if key not in agg:
            agg[key] = {
                "product_id": pid,
                "variant_id": vid,
                "product_name": row["product_name"],
                "brand": (vm or pm or {}).get("brand"),
                "category": (vm or pm or {}).get("category"),
                "variant_name": row["variant_name"] or (vm or {}).get("variant_name") or "Standard",
                "sku": row["sku"] or (vm or {}).get("sku"),
                "online_quantity": 0,
                "physical_quantity": 0,
                "combined_quantity": 0,
                "online_sales_value": 0.0,
                "physical_sales_value": 0.0,
                "sales_value": 0.0,
                "current_stock": int(vm["current_stock"]) if vm is not None else None,
            }
        entry = agg[key]
        q = int(row["qty"])
        sv = float(row["sales_value"])
        if channel == "online":
            entry["online_quantity"] += q
            entry["online_sales_value"] = round(entry["online_sales_value"] + sv, 2)
        else:
            entry["physical_quantity"] += q
            entry["physical_sales_value"] = round(entry["physical_sales_value"] + sv, 2)
        entry["combined_quantity"] += q
        entry["sales_value"] = round(entry["sales_value"] + sv, 2)

    for r in online_rows:
        _merge_row(r, "online")
    for r in pos_rows:
        _merge_row(r, "physical")

    items = list(agg.values())
    if category:
        items = [it for it in items if (it["category"] or "").lower() == category.strip().lower()]
    if search and search.strip():
        q = search.strip().lower()
        items = [
            it for it in items
            if q in (it["product_name"] or "").lower()
            or q in (it["brand"] or "").lower()
            or q in (it["variant_name"] or "").lower()
            or q in (it["sku"] or "").lower()
        ]

    if sort == "value_desc":
        items.sort(key=lambda x: (-x["sales_value"], -x["combined_quantity"], x["product_name"]))
    else:
        items.sort(key=lambda x: (-x["combined_quantity"], -x["sales_value"], x["product_name"]))

    return {"status": "success", "total": len(items), "products": items}


@app.get("/api/admin/reports/payment-breakdown")
def admin_reports_payment_breakdown(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin=Depends(require_permission("reports.view")),
):
    sd, ed = _validate_date_range(start_date, end_date)
    o_where = ["1=1"]
    o_params = []
    p_where = ["1=1"]
    p_params = []
    if sd:
        o_where.append(f"{_ist_date('o.created_at')} >= ?")
        o_params.append(sd)
        p_where.append(f"{_ist_date('s.created_at')} >= ?")
        p_params.append(sd)
    if ed:
        o_where.append(f"{_ist_date('o.created_at')} <= ?")
        o_params.append(ed)
        p_where.append(f"{_ist_date('s.created_at')} <= ?")
        p_params.append(ed)

    online_rows = fetch_all(f"""
        SELECT
            o.payment_method,
            COUNT(*) AS total_count,
            COALESCE(SUM(CASE WHEN o.payment_status IN ('paid','refund_pending','refund_processing','refunded','refund_failed') THEN o.total ELSE 0 END), 0) AS collected_amount,
            COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' AND o.payment_status = 'pending' THEN o.total ELSE 0 END), 0) AS pending_amount,
            COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' AND o.payment_status = 'failed' THEN o.total ELSE 0 END), 0) AS failed_amount,
            COALESCE((SELECT SUM(r.amount) FROM refunds r JOIN orders ro ON ro.id = r.order_id
                      WHERE ro.payment_method = o.payment_method AND r.status = 'succeeded'
                        AND {' AND '.join(o_where).replace('o.', 'ro.')}), 0) AS refunded_amount
        FROM orders o
        WHERE {' AND '.join(o_where)}
        GROUP BY o.payment_method
    """, tuple(o_params) + tuple(o_params))

    pos_rows = fetch_all(f"""
        SELECT
            s.payment_method,
            COUNT(*) AS total_count,
            COALESCE(SUM(s.total_amount), 0) AS collected_amount
        FROM in_store_sales s
        WHERE {' AND '.join(p_where)}
        GROUP BY s.payment_method
    """, tuple(p_params))

    breakdown = []
    for r in online_rows:
        breakdown.append({
            "channel": "online",
            "payment_method": r["payment_method"],
            "transactions": int(r["total_count"]),
            "collected_amount": round(float(r["collected_amount"]), 2),
            "pending_amount": round(float(r["pending_amount"]), 2),
            "failed_amount": round(float(r["failed_amount"]), 2),
            "refunded_amount": round(float(r["refunded_amount"]), 2),
        })
    for r in pos_rows:
        breakdown.append({
            "channel": "physical",
            "payment_method": r["payment_method"],
            "transactions": int(r["total_count"]),
            "collected_amount": round(float(r["collected_amount"]), 2),
            "pending_amount": 0.0,
            "failed_amount": 0.0,
            "refunded_amount": 0.0,
        })

    return {"status": "success", "timezone": "Asia/Kolkata", "breakdown": breakdown}


# --------------------------- Discounts, Special Offers & Loyalty Rewards ---------------------------

def _attach_discount_targets(discount_row: dict):
    if discount_row is None:
        return None
    d = dict(discount_row)
    d["targets"] = fetch_all("""
        SELECT dt.id, dt.product_id, dt.variant_id, p.name AS product_name, pv.variant_name
        FROM discount_targets dt
        JOIN products p ON p.id = dt.product_id
        LEFT JOIN product_variants pv ON pv.id = dt.variant_id
        WHERE dt.discount_id = ?
        ORDER BY dt.id
    """, (d["id"],))
    return d


@app.get("/api/admin/discounts")
def admin_list_discounts(admin=Depends(require_permission("discounts.view"))):
    rows = fetch_all("""
        SELECT d.*, u.name AS customer_name, u.email AS customer_email
        FROM discounts d
        LEFT JOIN users u ON u.id = d.customer_id
        ORDER BY d.is_active DESC, d.id DESC
    """)
    return {"status": "success", "discounts": [_attach_discount_targets(r) for r in rows]}


@app.post("/api/admin/discounts", status_code=201)
def admin_create_discount(data: DiscountInput, admin=Depends(require_permission("discounts.manage"))):
    sd, ed = _validate_date_range(data.start_date, data.end_date)
    if data.discount_type == "percentage" and data.discount_value > 100:
        raise HTTPException(status_code=422, detail="Percentage discount cannot exceed 100%")
    if data.discount_category in ("customer_bill", "customer_product") and data.customer_id is None:
        raise HTTPException(status_code=422, detail="customer_id is required for customer-specific discounts")
    if data.customer_id is not None and fetch_one("SELECT id FROM users WHERE id=?", (data.customer_id,)) is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    targets = list(data.targets)
    if data.product_id is not None and not targets:
        targets.append(DiscountTargetInput(product_id=data.product_id, variant_id=data.variant_id))
    if data.discount_category in ("customer_product", "product_offer") and not targets:
        raise HTTPException(status_code=422, detail="At least one product or variant target is required")

    for t in targets:
        if fetch_one("SELECT id FROM products WHERE id=?", (t.product_id,)) is None:
            raise HTTPException(status_code=404, detail=f"Product {t.product_id} not found")
        if t.variant_id is not None:
            v = fetch_one("SELECT id FROM product_variants WHERE id=? AND product_id=?", (t.variant_id, t.product_id))
            if v is None:
                raise HTTPException(status_code=404, detail=f"Variant {t.variant_id} does not belong to product {t.product_id}")

    code_clean = data.code.strip().upper() if data.code and data.code.strip() else None
    if code_clean and fetch_one(f"SELECT id FROM discounts WHERE {_ci_eq('code')}", (code_clean,)) is not None:
        raise HTTPException(status_code=409, detail="A discount with this promo code already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        did = db_adapter.insert_returning_id(conn, """
            INSERT INTO discounts(
                name,code,discount_category,customer_id,product_id,variant_id,
                discount_type,discount_value,min_purchase_amount,min_quantity,max_discount_amount,
                start_date,end_date,max_uses,channel,is_active,reason,created_by
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data.name.strip(), code_clean, data.discount_category, data.customer_id,
            targets[0].product_id if targets else None, targets[0].variant_id if targets else None,
            data.discount_type, round(float(data.discount_value), 2),
            round(float(data.min_purchase_amount), 2), int(data.min_quantity),
            round(float(data.max_discount_amount), 2) if data.max_discount_amount is not None else None,
            sd, ed, data.max_uses, data.channel, int(data.is_active),
            _clean_optional_text(data.reason), admin["id"]
        ))
        for t in targets:
            conn.execute("INSERT INTO discount_targets(discount_id,product_id,variant_id) VALUES(?,?,?)", (did, t.product_id, t.variant_id))
        today_ist = datetime.now(IST_TZ).date().isoformat()
        is_not_expired = (ed is None or ed >= today_ist)
        if data.is_active and is_not_expired:
            val_str = f"{float(data.discount_value):.0f}%" if data.discount_type == "percentage" else f"Rs. {float(data.discount_value):.2f}"
            code_note = f" Use code {code_clean}." if code_clean else ""
            offer_summary = f"Enjoy {val_str} off with '{data.name.strip()}' at Sri Sai Balaji.{code_note}"
            if data.customer_id is not None:
                enqueue_notification(
                    conn,
                    user_id=data.customer_id,
                    notification_type="discount_offer",
                    title=f"Special Offer: {data.name.strip()}",
                    message=offer_summary,
                    category="promotional",
                    related_entity_type="discount",
                    related_entity_id=did,
                    action_url="/",
                    idempotency_key=f"discount_offer:{did}:user:{data.customer_id}",
                    template_key="discount_offer",
                    template_vars={"offer_name": data.name.strip(), "offer_summary": offer_summary},
                )
            else:
                opted_customers = conn.execute("""
                    SELECT u.id FROM users u
                    JOIN notification_preferences np ON np.user_id = u.id
                    WHERE u.role='customer' AND u.is_active=1 AND np.promotional_updates_enabled=1
                    LIMIT 500
                """).fetchall()
                for cust in opted_customers:
                    enqueue_notification(
                        conn,
                        user_id=cust["id"],
                        notification_type="discount_offer",
                        title=f"Special Offer: {data.name.strip()}",
                        message=offer_summary,
                        category="promotional",
                        related_entity_type="discount",
                        related_entity_id=did,
                        action_url="/",
                        idempotency_key=f"discount_offer:{did}:user:{cust['id']}",
                        template_key="discount_offer",
                        template_vars={"offer_name": data.name.strip(), "offer_summary": offer_summary},
                    )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error creating discount")
        raise HTTPException(status_code=500, detail="Could not create discount")
    finally:
        conn.close()

    return {"status": "success", "discount": _attach_discount_targets(fetch_one("SELECT * FROM discounts WHERE id=?", (did,)))}


@app.put("/api/admin/discounts/{discount_id}")
def admin_update_discount(discount_id: int, data: DiscountInput, admin=Depends(require_permission("discounts.manage"))):
    if fetch_one("SELECT id FROM discounts WHERE id=?", (discount_id,)) is None:
        raise HTTPException(status_code=404, detail="Discount not found")
    sd, ed = _validate_date_range(data.start_date, data.end_date)
    if data.discount_type == "percentage" and data.discount_value > 100:
        raise HTTPException(status_code=422, detail="Percentage discount cannot exceed 100%")
    if data.discount_category in ("customer_bill", "customer_product") and data.customer_id is None:
        raise HTTPException(status_code=422, detail="customer_id is required for customer-specific discounts")
    if data.customer_id is not None and fetch_one("SELECT id FROM users WHERE id=?", (data.customer_id,)) is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    targets = list(data.targets)
    if data.product_id is not None and not targets:
        targets.append(DiscountTargetInput(product_id=data.product_id, variant_id=data.variant_id))
    if data.discount_category in ("customer_product", "product_offer") and not targets:
        raise HTTPException(status_code=422, detail="At least one product or variant target is required")

    for t in targets:
        if fetch_one("SELECT id FROM products WHERE id=?", (t.product_id,)) is None:
            raise HTTPException(status_code=404, detail=f"Product {t.product_id} not found")
        if t.variant_id is not None:
            v = fetch_one("SELECT id FROM product_variants WHERE id=? AND product_id=?", (t.variant_id, t.product_id))
            if v is None:
                raise HTTPException(status_code=404, detail=f"Variant {t.variant_id} does not belong to product {t.product_id}")

    code_clean = data.code.strip().upper() if data.code and data.code.strip() else None
    if code_clean and fetch_one(f"SELECT id FROM discounts WHERE {_ci_eq('code')} AND id<>?", (code_clean, discount_id)) is not None:
        raise HTTPException(status_code=409, detail="Another discount with this promo code already exists")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            UPDATE discounts
            SET name=?, code=?, discount_category=?, customer_id=?, product_id=?, variant_id=?,
                discount_type=?, discount_value=?, min_purchase_amount=?, min_quantity=?, max_discount_amount=?,
                start_date=?, end_date=?, max_uses=?, channel=?, is_active=?, reason=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (
            data.name.strip(), code_clean, data.discount_category, data.customer_id,
            targets[0].product_id if targets else None, targets[0].variant_id if targets else None,
            data.discount_type, round(float(data.discount_value), 2),
            round(float(data.min_purchase_amount), 2), int(data.min_quantity),
            round(float(data.max_discount_amount), 2) if data.max_discount_amount is not None else None,
            sd, ed, data.max_uses, data.channel, int(data.is_active),
            _clean_optional_text(data.reason), discount_id
        ))
        conn.execute("DELETE FROM discount_targets WHERE discount_id=?", (discount_id,))
        for t in targets:
            conn.execute("INSERT INTO discount_targets(discount_id,product_id,variant_id) VALUES(?,?,?)", (discount_id, t.product_id, t.variant_id))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error updating discount id=%s", discount_id)
        raise HTTPException(status_code=500, detail="Could not update discount")
    finally:
        conn.close()

    return {"status": "success", "discount": _attach_discount_targets(fetch_one("SELECT * FROM discounts WHERE id=?", (discount_id,)))}


@app.put("/api/admin/discounts/{discount_id}/status")
def admin_toggle_discount_status(discount_id: int, data: DiscountStatusInput, admin=Depends(require_permission("discounts.manage"))):
    if fetch_one("SELECT id FROM discounts WHERE id=?", (discount_id,)) is None:
        raise HTTPException(status_code=404, detail="Discount not found")
    execute("UPDATE discounts SET is_active=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (int(data.is_active), discount_id))
    return {"status": "success", "discount": _attach_discount_targets(fetch_one("SELECT * FROM discounts WHERE id=?", (discount_id,)))}


@app.get("/api/admin/discounts/{discount_id}/redemptions")
def admin_discount_redemptions(discount_id: int, admin=Depends(require_permission("discounts.view"))):
    if fetch_one("SELECT id FROM discounts WHERE id=?", (discount_id,)) is None:
        raise HTTPException(status_code=404, detail="Discount not found")
    rows = fetch_all("""
        SELECT r.*, u.name AS customer_name, u.email AS customer_email
        FROM discount_redemptions r
        LEFT JOIN users u ON u.id = r.user_id
        WHERE r.discount_id = ?
        ORDER BY r.id DESC
    """, (discount_id,))
    return {"status": "success", "redemptions": rows}


@app.get("/api/admin/loyalty/settings")
def admin_get_loyalty_settings(admin=Depends(require_permission("loyalty.view"))):
    return {"status": "success", "settings": _get_loyalty_settings()}


@app.put("/api/admin/loyalty/settings")
def admin_update_loyalty_settings(data: LoyaltySettingsInput, admin=Depends(require_permission("loyalty.manage"))):
    execute("""
        UPDATE loyalty_settings
        SET earning_enabled=?, redemption_enabled=?, points_per_amount=?, spend_unit_amount=?,
            min_eligible_purchase=?, earning_channel=?, earn_on_cancelled=?, earn_on_refunded=?,
            min_points_to_redeem=?, point_value_rupees=?, max_redeem_percent=?, max_redeem_amount=?,
            allow_combine_with_discount=?, points_expiry_days=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=1
    """, (
        int(data.earning_enabled), int(data.redemption_enabled), round(float(data.points_per_amount), 4),
        round(float(data.spend_unit_amount), 2), round(float(data.min_eligible_purchase), 2),
        data.earning_channel, int(data.earn_on_cancelled), int(data.earn_on_refunded),
        int(data.min_points_to_redeem), round(float(data.point_value_rupees), 4),
        round(float(data.max_redeem_percent), 2),
        round(float(data.max_redeem_amount), 2) if data.max_redeem_amount is not None else None,
        int(data.allow_combine_with_discount), data.points_expiry_days, admin["id"]
    ))
    return {"status": "success", "settings": _get_loyalty_settings()}


@app.get("/api/admin/loyalty/customers/{user_id}")
def admin_customer_loyalty(user_id: int, admin=Depends(require_permission("loyalty.view"))):
    cust = fetch_one("SELECT id, name, email, phone, role FROM users WHERE id=?", (user_id,))
    if cust is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    settings = _get_loyalty_settings()
    with get_connection() as conn:
        bal = _get_customer_loyalty_balance(conn, user_id, settings.get("points_expiry_days") if settings else None)
    ledger = fetch_all("SELECT * FROM loyalty_ledger WHERE user_id=? ORDER BY id DESC LIMIT 100", (user_id,))
    return {"status": "success", "customer": cust, "balance": bal, "ledger": ledger}


@app.post("/api/admin/inventory/in-store-sale/preview-discount")
def admin_pos_preview_discount(data: PosDiscountPreviewInput, admin=Depends(require_permission("pos.create_sale"))):
    with get_connection() as conn:
        prepared = []
        subtotal = 0.0
        for item in data.items:
            row = conn.execute(
                "SELECT pv.id, pv.product_id, pv.price, pv.is_active, p.is_active AS p_active "
                "FROM product_variants pv JOIN products p ON p.id=pv.product_id WHERE pv.id=?",
                (item.variant_id,)
            ).fetchone()
            if row is None or not row["is_active"] or not row["p_active"]:
                raise HTTPException(status_code=404, detail=f"Variant {item.variant_id} unavailable")
            lt = round(float(row["price"]) * item.quantity, 2)
            subtotal = round(subtotal + lt, 2)
            prepared.append({"product_id": row["product_id"], "variant_id": row["id"], "quantity": item.quantity, "line_total": lt})
        eval_res = _evaluate_promo_and_loyalty(
            conn,
            channel="pos",
            customer_id=data.customer_id,
            items=prepared,
            subtotal=subtotal,
            discount_id=data.discount_id,
            discount_code=data.discount_code,
            redeem_points=data.redeem_points,
        )
    return {
        "status": "success",
        "subtotal": subtotal,
        "promo_discount": eval_res["promo_discount"],
        "loyalty_points_redeemed": eval_res["loyalty_points_redeemed"],
        "loyalty_discount": eval_res["loyalty_discount"],
        "total_discount": eval_res["total_discount"],
        "final_total": round(max(0.0, subtotal - eval_res["total_discount"]), 2),
        "discount": eval_res["discount_row"],
    }


@app.get("/api/discounts/available")
def customer_available_discounts(user=Depends(get_current_user)):
    today_ist = datetime.now(IST_TZ).date().isoformat()
    rows = fetch_all("""
        SELECT * FROM discounts
        WHERE is_active = 1
          AND channel IN ('online', 'both')
          AND (customer_id IS NULL OR customer_id = ?)
          AND (start_date IS NULL OR start_date <= ?)
          AND (end_date IS NULL OR end_date >= ?)
          AND (max_uses IS NULL OR used_count < max_uses)
        ORDER BY customer_id DESC, id DESC
    """, (user["id"], today_ist, today_ist))
    return {"status": "success", "discounts": [_attach_discount_targets(r) for r in rows]}


@app.post("/api/cart/apply-discount")
def customer_preview_cart_discount(data: DiscountPreviewInput, user=Depends(get_current_user)):
    cart = calculate_cart(user["id"])
    if not cart["items"]:
        raise HTTPException(status_code=400, detail="Your cart is empty")
    items = [
        {"product_id": it["product_id"], "variant_id": it["variant_id"], "quantity": it["quantity"], "line_total": it["line_total"]}
        for it in cart["items"]
    ]
    with get_connection() as conn:
        eval_res = _evaluate_promo_and_loyalty(
            conn,
            channel="online",
            customer_id=user["id"],
            items=items,
            subtotal=float(cart["subtotal"]),
            discount_id=data.discount_id,
            discount_code=data.discount_code,
            redeem_points=data.redeem_points,
        )
    return {
        "status": "success",
        "subtotal": float(cart["subtotal"]),
        "promo_discount": eval_res["promo_discount"],
        "loyalty_points_redeemed": eval_res["loyalty_points_redeemed"],
        "loyalty_discount": eval_res["loyalty_discount"],
        "total_discount": eval_res["total_discount"],
        "discount": eval_res["discount_row"],
    }


@app.get("/api/loyalty/me")
def customer_my_loyalty(user=Depends(get_current_user)):
    settings = _get_loyalty_settings()
    with get_connection() as conn:
        bal = _get_customer_loyalty_balance(conn, user["id"], settings.get("points_expiry_days") if settings else None)
    ledger = fetch_all("SELECT * FROM loyalty_ledger WHERE user_id=? ORDER BY id DESC LIMIT 50", (user["id"],))
    return {"status": "success", "balance": bal, "settings": settings, "ledger": ledger}


# --------------------------- Notifications & Communication System ---------------------------

class NotificationPreferencesInput(BaseModel):
    in_app_enabled: bool = True
    email_enabled: bool = False
    sms_enabled: bool = False
    whatsapp_enabled: bool = False
    order_updates_enabled: bool = True
    payment_updates_enabled: bool = True
    promotional_updates_enabled: bool = False
    loyalty_updates_enabled: bool = True


class NotificationTemplateUpdateInput(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=2000)
    is_active: bool = True


class NotificationTemplatePreviewInput(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    variables: dict = Field(default_factory=dict)


class AdminAnnouncementInput(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    message: str = Field(min_length=5, max_length=1500)
    category: Literal["promotional", "transactional"] = "promotional"
    audience: Literal["all_opted_in", "selected", "recent_customers"] = "all_opted_in"
    customer_ids: list[int] = Field(default_factory=list)
    channels: list[Literal["in_app", "email", "sms", "whatsapp"]] = Field(default_factory=lambda: ["in_app"])


@app.get("/api/notifications")
def list_my_notifications(
    unread_only: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
):
    where = "user_id=?"
    params: list = [user["id"]]
    if unread_only:
        where += " AND is_read=0"
    rows = fetch_all(
        f"SELECT * FROM notifications WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        tuple(params + [limit, offset]),
    )
    unread_row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id=? AND is_read=0",
        (user["id"],),
    )
    total_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM notifications WHERE {where}",
        tuple(params),
    )
    return {
        "status": "success",
        "notifications": rows,
        "unread_count": int(unread_row["cnt"]) if unread_row else 0,
        "total": int(total_row["cnt"]) if total_row else 0,
    }


@app.get("/api/notifications/unread-count")
def my_unread_notification_count(user=Depends(get_current_user)):
    row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id=? AND is_read=0",
        (user["id"],),
    )
    return {"status": "success", "unread_count": int(row["cnt"]) if row else 0}


@app.patch("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, user=Depends(get_current_user)):
    existing = fetch_one("SELECT id, user_id FROM notifications WHERE id=?", (notification_id,))
    if existing is None or existing["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Notification not found")
    execute(
        "UPDATE notifications SET is_read=1, read_at=COALESCE(read_at, CURRENT_TIMESTAMP) WHERE id=? AND user_id=?",
        (notification_id, user["id"]),
    )
    updated = fetch_one("SELECT * FROM notifications WHERE id=?", (notification_id,))
    return {"status": "success", "notification": updated}


@app.post("/api/notifications/read-all")
def mark_all_notifications_read(user=Depends(get_current_user)):
    res = execute(
        "UPDATE notifications SET is_read=1, read_at=CURRENT_TIMESTAMP WHERE user_id=? AND is_read=0",
        (user["id"],),
    )
    return {"status": "success", "marked_count": res["rowcount"]}


@app.get("/api/notifications/preferences")
def get_my_notification_preferences(user=Depends(get_current_user)):
    with get_connection() as conn:
        prefs = get_or_create_preferences(conn, user["id"])
        conn.commit()
    return {
        "status": "success",
        "preferences": prefs,
        "policy": "Essential transactional order and payment notices remain visible in-app for account and order safety.",
    }


@app.put("/api/notifications/preferences")
def update_my_notification_preferences(data: NotificationPreferencesInput, user=Depends(get_current_user)):
    # Essential in-app transactional delivery cannot be disabled completely; store preference safely.
    with get_connection() as conn:
        get_or_create_preferences(conn, user["id"])
        conn.execute("""
            UPDATE notification_preferences
            SET in_app_enabled=?, email_enabled=?, sms_enabled=?, whatsapp_enabled=?,
                order_updates_enabled=?, payment_updates_enabled=?,
                promotional_updates_enabled=?, loyalty_updates_enabled=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE user_id=?
        """, (
            1 if data.in_app_enabled else 0,
            1 if data.email_enabled else 0,
            1 if data.sms_enabled else 0,
            1 if data.whatsapp_enabled else 0,
            1 if data.order_updates_enabled else 0,
            1 if data.payment_updates_enabled else 0,
            1 if data.promotional_updates_enabled else 0,
            1 if data.loyalty_updates_enabled else 0,
            user["id"],
        ))
        conn.commit()
        prefs = get_or_create_preferences(conn, user["id"])
    return {"status": "success", "preferences": prefs}


@app.get("/api/admin/notifications/summary")
def admin_notifications_summary(admin=Depends(require_permission("notifications.view"))):
    total_notif = fetch_one("SELECT COUNT(*) AS cnt FROM notifications")["cnt"]
    unread_notif = fetch_one("SELECT COUNT(*) AS cnt FROM notifications WHERE is_read=0")["cnt"]
    outbox_stats = fetch_all("""
        SELECT status, COUNT(*) AS cnt FROM notification_outbox GROUP BY status
    """)
    channel_stats = fetch_all("""
        SELECT channel, status, COUNT(*) AS cnt FROM notification_outbox GROUP BY channel, status
    """)
    status_map = {r["status"]: r["cnt"] for r in outbox_stats}
    return {
        "status": "success",
        "summary": {
            "total_notifications": int(total_notif),
            "in_app_unread_count": int(unread_notif),
            "pending_messages": int(status_map.get("pending", 0) + status_map.get("processing", 0)),
            "sent_messages": int(status_map.get("sent", 0)),
            "failed_messages": int(status_map.get("failed", 0) + status_map.get("permanently_failed", 0)),
            "channel_breakdown": channel_stats,
        },
    }


@app.get("/api/admin/notifications")
def admin_list_notifications(
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    customer_id: Optional[int] = None,
    notification_type: Optional[str] = None,
    is_read: Optional[int] = None,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("notifications.view")),
):
    clauses = ["1=1"]
    params: list = []
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(f"({_ilike('n.title')} OR {_ilike('n.message')} OR {_ilike('u.name')})")
        params.extend([q, q, q])
    if date_from:
        clauses.append(f"{_date_col('n.created_at')} >= {_date_param()}")
        params.append(date_from)
    if date_to:
        clauses.append(f"{_date_col('n.created_at')} <= {_date_param()}")
        params.append(date_to)
    if customer_id is not None:
        clauses.append("n.user_id = ?")
        params.append(customer_id)
    if notification_type:
        clauses.append("n.notification_type = ?")
        params.append(notification_type)
    if is_read in (0, 1):
        clauses.append("n.is_read = ?")
        params.append(is_read)

    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT n.*, u.name AS user_name, u.role AS user_role
        FROM notifications n
        JOIN users u ON u.id = n.user_id
        WHERE {where_sql}
        ORDER BY n.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    total = fetch_one(f"""
        SELECT COUNT(*) AS cnt
        FROM notifications n
        JOIN users u ON u.id = n.user_id
        WHERE {where_sql}
    """, tuple(params))["cnt"]
    return {"status": "success", "notifications": rows, "total": int(total)}


@app.get("/api/admin/notifications/templates")
def admin_list_notification_templates(admin=Depends(require_permission("notifications.view"))):
    rows = fetch_all("SELECT * FROM notification_templates ORDER BY template_key, channel")
    return {"status": "success", "templates": rows}


@app.put("/api/admin/notifications/templates/{template_id}")
def admin_update_notification_template(
    template_id: int,
    data: NotificationTemplateUpdateInput,
    admin=Depends(require_permission("notifications.manage")),
):
    existing = fetch_one("SELECT * FROM notification_templates WHERE id=?", (template_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Notification template not found")
    try:
        subj = validate_template_text(data.subject.strip())
        body = validate_template_text(data.body.strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    execute("""
        UPDATE notification_templates
        SET subject=?, body=?, is_active=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (subj, body, 1 if data.is_active else 0, template_id))
    return {"status": "success", "template": fetch_one("SELECT * FROM notification_templates WHERE id=?", (template_id,))}


@app.post("/api/admin/notifications/templates/{template_id}/preview")
def admin_preview_notification_template(
    template_id: int,
    data: NotificationTemplatePreviewInput,
    admin=Depends(require_permission("notifications.manage")),
):
    existing = fetch_one("SELECT * FROM notification_templates WHERE id=?", (template_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail="Notification template not found")
    subj_src = data.subject if data.subject is not None else existing["subject"]
    body_src = data.body if data.body is not None else existing["body"]
    try:
        validate_template_text(subj_src)
        validate_template_text(body_src)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    sample_vars = {
        "order_number": "SHP-SAMPLE123",
        "amount": "450.00",
        "reason": "Sample update",
        "note": "Delivery expected between 4 PM and 6 PM.",
        "offer_name": "Festive Kirana Offer",
        "offer_summary": "Enjoy 10% off on Rice & Oil.",
        "points": "25",
        "points_delta": "+25",
        "rupee_value": "25.00",
        "balance": "120",
        "title": "Store Update",
        "message": "Sample store announcement.",
        "customer_name": "Valued Customer",
        **data.variables,
    }
    return {
        "status": "success",
        "rendered_subject": render_template(subj_src, sample_vars),
        "rendered_body": render_template(body_src, sample_vars),
    }


@app.get("/api/admin/notifications/providers/status")
def admin_notification_providers_status(admin=Depends(require_permission("notifications.view"))):
    return {"status": "success", "providers": get_provider_status()}


@app.get("/api/admin/notifications/outbox")
def admin_list_notification_outbox(
    status: Optional[str] = None,
    channel: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("notifications.view")),
):
    clauses = ["1=1"]
    params: list = []
    if status:
        clauses.append("o.status = ?")
        params.append(status)
    if channel:
        clauses.append("o.channel = ?")
        params.append(channel)
    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT o.id, o.notification_id, o.user_id, u.name AS user_name,
               o.channel, o.category, o.event_type, o.recipient, o.status,
               o.attempt_count, o.max_attempts, o.next_attempt_at,
               o.last_attempt_at, o.sent_at, o.provider_message_id, o.last_error,
               o.idempotency_key, o.created_at
        FROM notification_outbox o
        JOIN users u ON u.id = o.user_id
        WHERE {where_sql}
        ORDER BY o.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    for r in rows:
        r["recipient"] = mask_recipient(r["channel"], r.get("recipient"))
    return {"status": "success", "outbox": rows}


@app.post("/api/admin/notifications/outbox/{outbox_id}/retry")
def admin_retry_outbox_entry(outbox_id: int, admin=Depends(require_permission("notifications.manage"))):
    row = fetch_one("SELECT * FROM notification_outbox WHERE id=?", (outbox_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Outbox entry not found")
    if row["status"] in ("sent", "cancelled", "processing"):
        raise HTTPException(status_code=409, detail=f"Cannot retry outbox entry with status '{row['status']}'")
    if row["channel"] == "in_app":
        raise HTTPException(status_code=409, detail="In-app notifications do not require external retry")
    execute("""
        UPDATE notification_outbox
        SET status='pending',
            next_attempt_at=NULL,
            max_attempts=CASE WHEN attempt_count >= max_attempts THEN attempt_count + 1 ELSE max_attempts END,
            updated_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (outbox_id,))
    return {"status": "success", "message": "Outbox entry queued for retry", "outbox": fetch_one("SELECT id,status,attempt_count,max_attempts FROM notification_outbox WHERE id=?", (outbox_id,))}


@app.post("/api/admin/notifications/outbox/{outbox_id}/cancel")
def admin_cancel_outbox_entry(outbox_id: int, admin=Depends(require_permission("notifications.manage"))):
    row = fetch_one("SELECT * FROM notification_outbox WHERE id=?", (outbox_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Outbox entry not found")
    if row["status"] == "sent":
        raise HTTPException(status_code=409, detail="Sent outbox entry cannot be cancelled")
    execute(
        "UPDATE notification_outbox SET status='cancelled', updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (outbox_id,),
    )
    return {"status": "success", "message": "Outbox entry cancelled"}


@app.post("/api/admin/notifications/outbox/process")
def admin_process_notification_outbox(limit: int = Query(default=50, ge=1, le=200), admin=Depends(require_permission("notifications.manage"))):
    result = process_notification_outbox(limit=limit)
    return {"status": "success", **result}


@app.post("/api/admin/notifications/announcement", status_code=201)
def admin_send_announcement(data: AdminAnnouncementInput, admin=Depends(require_permission("notifications.manage"))):
    try:
        clean_title = validate_template_text(data.title.strip())
        clean_message = validate_template_text(data.message.strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    max_recipients = 500
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if data.audience == "selected":
            if not data.customer_ids:
                raise HTTPException(status_code=422, detail="customer_ids is required when audience is 'selected'")
            placeholders = ",".join("?" for _ in data.customer_ids)
            if data.category == "promotional":
                recipients = conn.execute(f"""
                    SELECT u.id FROM users u
                    JOIN notification_preferences np ON np.user_id = u.id
                    WHERE u.id IN ({placeholders}) AND u.role='customer' AND u.is_active=1
                      AND np.promotional_updates_enabled=1
                    LIMIT ?
                """, tuple(data.customer_ids) + (max_recipients,)).fetchall()
            else:
                recipients = conn.execute(f"""
                    SELECT id FROM users
                    WHERE id IN ({placeholders}) AND role='customer' AND is_active=1
                    LIMIT ?
                """, tuple(data.customer_ids) + (max_recipients,)).fetchall()
        elif data.audience == "recent_customers":
            if data.category == "promotional":
                recipients = conn.execute("""
                    SELECT DISTINCT u.id FROM users u
                    JOIN notification_preferences np ON np.user_id = u.id
                    JOIN orders o ON o.user_id = u.id
                    WHERE u.role='customer' AND u.is_active=1 AND np.promotional_updates_enabled=1
                    LIMIT ?
                """, (max_recipients,)).fetchall()
            else:
                recipients = conn.execute("""
                    SELECT DISTINCT u.id FROM users u
                    JOIN orders o ON o.user_id = u.id
                    WHERE u.role='customer' AND u.is_active=1
                    LIMIT ?
                """, (max_recipients,)).fetchall()
        else:
            if data.category == "promotional":
                recipients = conn.execute("""
                    SELECT u.id FROM users u
                    JOIN notification_preferences np ON np.user_id = u.id
                    WHERE u.role='customer' AND u.is_active=1 AND np.promotional_updates_enabled=1
                    LIMIT ?
                """, (max_recipients,)).fetchall()
            else:
                recipients = conn.execute("""
                    SELECT id FROM users WHERE role='customer' AND is_active=1
                    LIMIT ?
                """, (max_recipients,)).fetchall()

        ann_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO notification_announcements(title, message, category, audience, channels, recipient_count, created_by)
            VALUES(?, ?, ?, ?, ?, ?, ?)
        """, (
            clean_title, clean_message, data.category, data.audience,
            json.dumps(data.channels), len(recipients), admin["id"]
        ))

        sent_count = 0
        for rec in recipients:
            nid = enqueue_notification(
                conn,
                user_id=rec["id"],
                notification_type="announcement",
                title=clean_title,
                message=clean_message,
                category=data.category,
                related_entity_type="announcement",
                related_entity_id=ann_id,
                action_url="/",
                idempotency_key=f"announcement:{ann_id}:user:{rec['id']}",
                channels=list(data.channels),
                essential=(data.category == "transactional"),
            )
            if nid is not None:
                sent_count += 1
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error sending announcement")
        raise HTTPException(status_code=500, detail="Could not send announcement")
    finally:
        conn.close()

    return {
        "status": "success",
        "announcement_id": ann_id,
        "recipient_count": sent_count,
        "message": f"Announcement queued for {sent_count} eligible customer(s).",
    }


@app.get("/api/admin/notifications/{notification_id}")
def admin_get_notification(notification_id: int, admin=Depends(require_permission("notifications.view"))):
    row = fetch_one("""
        SELECT n.*, u.name AS user_name, u.role AS user_role
        FROM notifications n
        JOIN users u ON u.id = n.user_id
        WHERE n.id=?
    """, (notification_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    logs = fetch_all("""
        SELECT dl.*
        FROM notification_delivery_logs dl
        WHERE dl.notification_id=?
        ORDER BY dl.id DESC
    """, (notification_id,))
    return {"status": "success", "notification": row, "delivery_logs": logs}


# --------------------------- Phase 6 Step 6.13: Admin Customer Management & Support Desk ---------------------------

SUPPORT_CATEGORIES = (
    "order_issue",
    "delivery_issue",
    "store_pickup_issue",
    "payment_issue",
    "refund_issue",
    "product_issue",
    "missing_or_damaged_item",
    "account_issue",
    "discount_or_loyalty_issue",
    "other",
)

ALLOWED_TICKET_TRANSITIONS = {
    "open": {"in_progress", "waiting_for_customer", "resolved", "closed"},
    "in_progress": {"waiting_for_customer", "resolved", "closed"},
    "waiting_for_customer": {"in_progress", "resolved", "closed"},
    "resolved": {"closed", "open", "in_progress"},
    "closed": set(),
}


class CustomerStatusInput(BaseModel):
    is_active: bool


class AdminCustomerNoteInput(BaseModel):
    note: str = Field(min_length=2, max_length=2000)


class SupportTicketCreateInput(BaseModel):
    subject: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=5, max_length=3000)
    category: Literal[
        "order_issue", "delivery_issue", "store_pickup_issue",
        "payment_issue", "refund_issue", "product_issue",
        "missing_or_damaged_item", "account_issue", "discount_or_loyalty_issue", "other"
    ] = "other"
    order_id: Optional[int] = None
    contact_preference: Literal["in_app", "phone", "email"] = "in_app"


class SupportMessageInput(BaseModel):
    message: str = Field(min_length=1, max_length=3000)
    is_internal_note: bool = False


class AdminTicketStatusInput(BaseModel):
    status: Literal["open", "in_progress", "waiting_for_customer", "resolved", "closed"]
    note: Optional[str] = Field(default=None, max_length=1000)


class AdminTicketAssignInput(BaseModel):
    assigned_to: Optional[int] = None


def _get_customer_or_404(customer_id: int):
    cust = fetch_one(
        "SELECT id, name, email, phone, role, is_active, created_at FROM users WHERE id=?",
        (customer_id,),
    )
    if cust is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return cust


@app.get("/api/admin/customers")
def admin_list_customers(
    search: Optional[str] = None,
    is_active: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    has_orders: Optional[bool] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("customers.view")),
):
    clauses = ["u.role = 'customer'"]
    params: list = []
    if search and search.strip():
        q_raw = search.strip()
        q_like = f"%{q_raw}%"
        if q_raw.isdigit():
            clauses.append(f"(u.id = ? OR {_ilike('u.name')} OR {_ilike('u.email')} OR {_ilike('u.phone')})")
            params.extend([int(q_raw), q_like, q_like, q_like])
        else:
            clauses.append(f"({_ilike('u.name')} OR {_ilike('u.email')} OR {_ilike('u.phone')})")
            params.extend([q_like, q_like, q_like])
    if is_active in (0, 1):
        clauses.append("u.is_active = ?")
        params.append(is_active)
    if date_from:
        clauses.append(f"{_date_col('u.created_at')} >= {_date_param()}")
        params.append(date_from)
    if date_to:
        clauses.append(f"{_date_col('u.created_at')} <= {_date_param()}")
        params.append(date_to)

    having_sql = ""
    if has_orders is True:
        having_sql = "HAVING COUNT(o.id) > 0"
    elif has_orders is False:
        having_sql = "HAVING COUNT(o.id) = 0"

    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT u.id, u.name, u.email, u.phone, u.role, u.is_active, u.created_at,
               COUNT(o.id) AS order_count,
               ROUND(COALESCE(SUM(CASE WHEN o.order_status <> 'cancelled' THEN o.total ELSE 0 END), 0), 2) AS total_order_value,
               MAX(o.created_at) AS last_order_date
        FROM users u
        LEFT JOIN orders o ON o.user_id = u.id
        WHERE {where_sql}
        GROUP BY u.id
        {having_sql}
        ORDER BY u.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))

    total_row = fetch_one(f"""
        SELECT COUNT(*) AS cnt FROM (
            SELECT u.id
            FROM users u
            LEFT JOIN orders o ON o.user_id = u.id
            WHERE {where_sql}
            GROUP BY u.id
            {having_sql}
        ) sub
    """, tuple(params))

    return {
        "status": "success",
        "customers": rows,
        "total": int(total_row["cnt"]) if total_row else 0,
        "limit": limit,
        "offset": offset,
        "reporting_rule": "total_order_value excludes cancelled orders and uses historical order totals.",
    }


@app.get("/api/admin/customers/{customer_id}")
def admin_customer_detail(customer_id: int, admin=Depends(require_permission("customers.view"))):
    cust = _get_customer_or_404(customer_id)
    stats = fetch_one("""
        SELECT COUNT(id) AS order_count,
               ROUND(COALESCE(SUM(CASE WHEN order_status <> 'cancelled' THEN total ELSE 0 END), 0), 2) AS total_order_value,
               MAX(created_at) AS last_order_date
        FROM orders WHERE user_id=?
    """, (customer_id,))
    settings = _get_loyalty_settings()
    with get_connection() as conn:
        loyalty_balance = _get_customer_loyalty_balance(
            conn, customer_id, settings.get("points_expiry_days") if settings else None
        )
    tickets_count = fetch_one("SELECT COUNT(*) AS cnt FROM support_tickets WHERE user_id=?", (customer_id,))["cnt"]
    return {
        "status": "success",
        "customer": {
            **cust,
            "order_count": int(stats["order_count"]) if stats else 0,
            "total_order_value": float(stats["total_order_value"]) if stats else 0.0,
            "last_order_date": stats["last_order_date"] if stats else None,
            "loyalty_balance": loyalty_balance,
            "support_ticket_count": int(tickets_count),
        },
    }


@app.get("/api/admin/customers/{customer_id}/orders")
def admin_customer_orders(customer_id: int, admin=Depends(require_permission("customers.view"))):
    _get_customer_or_404(customer_id)
    orders = fetch_all("""
        SELECT o.*,
               (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id = o.id) AS item_count
        FROM orders o
        WHERE o.user_id=?
        ORDER BY o.id DESC
    """, (customer_id,))
    return {"status": "success", "orders": orders}


@app.get("/api/admin/customers/{customer_id}/addresses")
def admin_customer_addresses(customer_id: int, admin=Depends(require_permission("customers.view"))):
    _get_customer_or_404(customer_id)
    rows = fetch_all("SELECT * FROM addresses WHERE user_id=? ORDER BY is_default DESC, id DESC", (customer_id,))
    return {"status": "success", "addresses": rows}


@app.get("/api/admin/customers/{customer_id}/payments")
def admin_customer_payments(customer_id: int, admin=Depends(require_permission("customers.view"))):
    _get_customer_or_404(customer_id)
    payments = fetch_all("""
        SELECT p.*, o.order_number, o.payment_method, o.order_status
        FROM payments p
        JOIN orders o ON o.id = p.order_id
        WHERE o.user_id=?
        ORDER BY p.id DESC
    """, (customer_id,))
    refunds = fetch_all("""
        SELECT r.*, o.order_number
        FROM refunds r
        JOIN orders o ON o.id = r.order_id
        WHERE o.user_id=?
        ORDER BY r.id DESC
    """, (customer_id,))
    return {"status": "success", "payments": payments, "refunds": refunds}


@app.get("/api/admin/customers/{customer_id}/loyalty")
def admin_customer_loyalty_alias(customer_id: int, admin=Depends(require_any_permission("customers.view", "loyalty.view"))):
    return admin_customer_loyalty(customer_id, admin)


@app.get("/api/admin/customers/{customer_id}/discounts")
def admin_customer_discounts(customer_id: int, admin=Depends(require_permission("customers.view"))):
    _get_customer_or_404(customer_id)
    redemptions = fetch_all("""
        SELECT r.*, d.code, d.discount_category, o.order_number
        FROM discount_redemptions r
        LEFT JOIN discounts d ON d.id = r.discount_id
        LEFT JOIN orders o ON o.id = r.order_id
        WHERE r.user_id=?
        ORDER BY r.id DESC
    """, (customer_id,))
    return {"status": "success", "redemptions": redemptions}


@app.get("/api/admin/customers/{customer_id}/notifications")
def admin_customer_notifications(customer_id: int, admin=Depends(require_permission("customers.view"))):
    _get_customer_or_404(customer_id)
    rows = fetch_all(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100",
        (customer_id,),
    )
    return {"status": "success", "notifications": rows}


@app.patch("/api/admin/customers/{customer_id}/status")
def admin_update_customer_status(customer_id: int, data: CustomerStatusInput, admin=Depends(require_permission("customers.update"))):
    if customer_id == admin["id"]:
        raise HTTPException(status_code=400, detail="You cannot change your own administrator account status")
    cust = _get_customer_or_404(customer_id)
    if cust["role"] != "customer":
        raise HTTPException(status_code=400, detail="Only customer accounts can be activated or deactivated here")
    execute("UPDATE users SET is_active=? WHERE id=?", (1 if data.is_active else 0, customer_id))
    updated = _get_customer_or_404(customer_id)
    return {
        "status": "success",
        "message": f"Customer account {'activated' if data.is_active else 'deactivated'}",
        "customer": updated,
    }


@app.get("/api/admin/customers/{customer_id}/notes")
def admin_list_customer_notes(customer_id: int, admin=Depends(require_permission("customers.add_notes"))):
    _get_customer_or_404(customer_id)
    notes = fetch_all("""
        SELECT n.*, u.name AS created_by_name
        FROM admin_customer_notes n
        JOIN users u ON u.id = n.created_by
        WHERE n.customer_id=?
        ORDER BY n.id DESC
    """, (customer_id,))
    return {"status": "success", "notes": notes}


@app.post("/api/admin/customers/{customer_id}/notes", status_code=201)
def admin_add_customer_note(customer_id: int, data: AdminCustomerNoteInput, admin=Depends(require_permission("customers.add_notes"))):
    _get_customer_or_404(customer_id)
    note_text = data.note.strip()
    if len(note_text) < 2:
        raise HTTPException(status_code=422, detail="Note cannot be empty")
    res = execute(
        "INSERT INTO admin_customer_notes(customer_id, note, created_by) VALUES(?,?,?)",
        (customer_id, note_text, admin["id"]),
    )
    created = fetch_one("""
        SELECT n.*, u.name AS created_by_name
        FROM admin_customer_notes n
        JOIN users u ON u.id = n.created_by
        WHERE n.id=?
    """, (res["lastrowid"],))
    return {"status": "success", "note": created}


@app.get("/api/support/tickets")
def list_my_support_tickets(user=Depends(get_current_user)):
    rows = fetch_all("""
        SELECT t.*, o.order_number,
               (SELECT COUNT(*) FROM support_ticket_messages m WHERE m.ticket_id = t.id AND m.is_internal_note = 0) AS message_count
        FROM support_tickets t
        LEFT JOIN orders o ON o.id = t.order_id
        WHERE t.user_id=?
        ORDER BY t.id DESC
    """, (user["id"],))
    return {"status": "success", "tickets": rows}


@app.post("/api/support/tickets", status_code=201)
def create_support_ticket(data: SupportTicketCreateInput, user=Depends(get_current_user)):
    subj = data.subject.strip()
    desc = data.description.strip()
    if len(subj) < 3 or len(desc) < 5:
        raise HTTPException(status_code=422, detail="Subject and description are required")

    if data.order_id is not None:
        owned_order = fetch_one("SELECT id FROM orders WHERE id=? AND user_id=?", (data.order_id, user["id"]))
        if owned_order is None:
            raise HTTPException(status_code=404, detail="Related order not found")

    ticket_number = "TKT-" + uuid.uuid4().hex[:8].upper()
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        ticket_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO support_tickets(
                ticket_number, user_id, order_id, category, subject, description, contact_preference, status
            )
            VALUES(?,?,?,?,?,?,?,'open')
        """, (ticket_number, user["id"], data.order_id, data.category, subj, desc, data.contact_preference))
        conn.execute("""
            INSERT INTO support_ticket_messages(ticket_id, sender_user_id, message, is_internal_note)
            VALUES(?,?,?,0)
        """, (ticket_id, user["id"], desc))
        try:
            enqueue_notification(
                conn,
                user_id=user["id"],
                notification_type="ticket_created",
                title=f"Support Ticket {ticket_number} Received",
                message=f"Thank you for contacting Sri Sai Balaji Support. Your ticket {ticket_number} ({subj}) has been received.",
                category="transactional",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/support",
                idempotency_key=f"ticket_created:{ticket_id}",
                channels=[],
                essential=True,
            )
            notify_admins(
                conn,
                notification_type="admin_support_ticket",
                title=f"New Support Ticket {ticket_number}",
                message=f"Customer {user['name']} opened ticket {ticket_number}: {subj}",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/admin/support",
                idempotency_prefix=f"admin_ticket_created:{ticket_id}",
            )
        except Exception:
            logger.exception("Non-fatal notification error on ticket_id=%s", ticket_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Unexpected error creating support ticket")
        raise HTTPException(status_code=500, detail="Could not create support ticket")
    finally:
        conn.close()

    ticket = fetch_one("SELECT * FROM support_tickets WHERE id=?", (ticket_id,))
    return {"status": "success", "ticket": ticket}


@app.get("/api/support/tickets/{ticket_id}")
def get_my_support_ticket(ticket_id: int, user=Depends(get_current_user)):
    ticket = fetch_one("""
        SELECT t.*, o.order_number
        FROM support_tickets t
        LEFT JOIN orders o ON o.id = t.order_id
        WHERE t.id=? AND t.user_id=?
    """, (ticket_id, user["id"]))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found")
    messages = fetch_all("""
        SELECT m.id, m.ticket_id, m.sender_user_id, u.name AS sender_name, u.role AS sender_role,
               m.message, m.created_at
        FROM support_ticket_messages m
        JOIN users u ON u.id = m.sender_user_id
        WHERE m.ticket_id=? AND m.is_internal_note = 0
        ORDER BY m.id ASC
    """, (ticket_id,))
    return {"status": "success", "ticket": ticket, "messages": messages}


@app.post("/api/support/tickets/{ticket_id}/messages", status_code=201)
def add_customer_ticket_message(ticket_id: int, data: SupportMessageInput, user=Depends(get_current_user)):
    msg_text = data.message.strip()
    if not msg_text:
        raise HTTPException(status_code=422, detail="Message cannot be empty")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        ticket = conn.execute(
            "SELECT * FROM support_tickets WHERE id=? AND user_id=?",
            (ticket_id, user["id"]),
        ).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Support ticket not found")
        if ticket["status"] == "closed":
            raise HTTPException(status_code=409, detail="Closed tickets cannot receive new replies")
        msg_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO support_ticket_messages(ticket_id, sender_user_id, message, is_internal_note)
            VALUES(?,?,?,0)
        """, (ticket_id, user["id"], msg_text))
        new_status = "in_progress" if ticket["status"] == "waiting_for_customer" else ticket["status"]
        conn.execute(
            "UPDATE support_tickets SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_status, ticket_id),
        )
        try:
            notify_admins(
                conn,
                notification_type="admin_support_reply",
                title=f"Customer Reply on {ticket['ticket_number']}",
                message=f"{user['name']} replied on support ticket {ticket['ticket_number']}.",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/admin/support",
                idempotency_prefix=f"admin_ticket_reply:{msg_id}",
            )
        except Exception:
            logger.exception("Non-fatal notification error on customer reply msg_id=%s", msg_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error adding customer ticket message")
        raise HTTPException(status_code=500, detail="Could not post message")
    finally:
        conn.close()

    created = fetch_one("""
        SELECT m.id, m.ticket_id, m.sender_user_id, u.name AS sender_name, u.role AS sender_role,
               m.message, m.created_at
        FROM support_ticket_messages m
        JOIN users u ON u.id = m.sender_user_id
        WHERE m.id=?
    """, (msg_id,))
    return {"status": "success", "message": created}


@app.post("/api/support/tickets/{ticket_id}/reopen")
def reopen_my_support_ticket(ticket_id: int, user=Depends(get_current_user)):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        ticket = conn.execute(
            "SELECT * FROM support_tickets WHERE id=? AND user_id=?",
            (ticket_id, user["id"]),
        ).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Support ticket not found")
        if ticket["status"] != "resolved":
            raise HTTPException(status_code=409, detail="Only resolved tickets can be reopened")
        conn.execute(
            "UPDATE support_tickets SET status='open', updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (ticket_id,),
        )
        try:
            enqueue_notification(
                conn,
                user_id=user["id"],
                notification_type="ticket_reopened",
                title=f"Support Ticket {ticket['ticket_number']} Reopened",
                message=f"Your support ticket {ticket['ticket_number']} has been reopened.",
                category="transactional",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/support",
                channels=[],
                essential=True,
            )
            notify_admins(
                conn,
                notification_type="admin_support_reopen",
                title=f"Ticket {ticket['ticket_number']} Reopened",
                message=f"Customer {user['name']} reopened support ticket {ticket['ticket_number']}.",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/admin/support",
            )
        except Exception:
            logger.exception("Non-fatal notification error reopening ticket_id=%s", ticket_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": "success", "ticket": fetch_one("SELECT * FROM support_tickets WHERE id=?", (ticket_id,))}


@app.get("/api/admin/support/tickets")
def admin_list_support_tickets(
    search: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    customer_id: Optional[int] = None,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("support.view")),
):
    clauses = ["1=1"]
    params: list = []
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(f"({_ilike('t.ticket_number')} OR {_ilike('t.subject')} OR {_ilike('u.name')} OR {_ilike('u.email')})")
        params.extend([q, q, q, q])
    if status:
        clauses.append("t.status = ?")
        params.append(status)
    if category:
        clauses.append("t.category = ?")
        params.append(category)
    if customer_id is not None:
        clauses.append("t.user_id = ?")
        params.append(customer_id)

    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT t.*, u.name AS customer_name, u.email AS customer_email,
               o.order_number, a.name AS assigned_admin_name
        FROM support_tickets t
        JOIN users u ON u.id = t.user_id
        LEFT JOIN orders o ON o.id = t.order_id
        LEFT JOIN users a ON a.id = t.assigned_to
        WHERE {where_sql}
        ORDER BY t.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    total = fetch_one(f"""
        SELECT COUNT(*) AS cnt FROM support_tickets t JOIN users u ON u.id = t.user_id WHERE {where_sql}
    """, tuple(params))["cnt"]
    return {"status": "success", "tickets": rows, "total": int(total)}


@app.get("/api/admin/support/tickets/{ticket_id}")
def admin_get_support_ticket(ticket_id: int, admin=Depends(require_permission("support.view"))):
    ticket = fetch_one("""
        SELECT t.*, u.name AS customer_name, u.email AS customer_email, u.phone AS customer_phone,
               o.order_number, a.name AS assigned_admin_name
        FROM support_tickets t
        JOIN users u ON u.id = t.user_id
        LEFT JOIN orders o ON o.id = t.order_id
        LEFT JOIN users a ON a.id = t.assigned_to
        WHERE t.id=?
    """, (ticket_id,))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found")
    messages = fetch_all("""
        SELECT m.*, u.name AS sender_name, u.role AS sender_role
        FROM support_ticket_messages m
        JOIN users u ON u.id = m.sender_user_id
        WHERE m.ticket_id=?
        ORDER BY m.id ASC
    """, (ticket_id,))
    return {"status": "success", "ticket": ticket, "messages": messages}


@app.post("/api/admin/support/tickets/{ticket_id}/messages", status_code=201)
def admin_add_ticket_message(ticket_id: int, data: SupportMessageInput, admin=Depends(require_any_permission("support.reply", "support.internal_notes"))):
    msg_text = data.message.strip()
    if not msg_text:
        raise HTTPException(status_code=422, detail="Message cannot be empty")
    perms = admin.get("_permissions") or set()
    if data.is_internal_note and "support.internal_notes" not in perms:
        raise HTTPException(status_code=403, detail="Permission 'support.internal_notes' is required")
    if not data.is_internal_note and "support.reply" not in perms:
        raise HTTPException(status_code=403, detail="Permission 'support.reply' is required")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        ticket = conn.execute("SELECT * FROM support_tickets WHERE id=?", (ticket_id,)).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Support ticket not found")
        if ticket["status"] == "closed" and not data.is_internal_note:
            raise HTTPException(status_code=409, detail="Closed tickets cannot receive public replies")
        msg_id = db_adapter.insert_returning_id(conn, """
            INSERT INTO support_ticket_messages(ticket_id, sender_user_id, message, is_internal_note)
            VALUES(?,?,?,?)
        """, (ticket_id, admin["id"], msg_text, 1 if data.is_internal_note else 0))
        conn.execute("UPDATE support_tickets SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (ticket_id,))
        if not data.is_internal_note:
            try:
                enqueue_notification(
                    conn,
                    user_id=ticket["user_id"],
                    notification_type="ticket_reply",
                    title=f"Reply on Ticket {ticket['ticket_number']}",
                    message=f"Sri Sai Balaji Support replied to your ticket {ticket['ticket_number']}.",
                    category="transactional",
                    related_entity_type="support_ticket",
                    related_entity_id=ticket_id,
                    action_url="/support",
                    idempotency_key=f"ticket_reply:{msg_id}",
                    channels=[],
                    essential=True,
                )
            except Exception:
                logger.exception("Non-fatal notification error on admin reply msg_id=%s", msg_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error adding admin ticket message")
        raise HTTPException(status_code=500, detail="Could not post message")
    finally:
        conn.close()

    created = fetch_one("""
        SELECT m.*, u.name AS sender_name, u.role AS sender_role
        FROM support_ticket_messages m
        JOIN users u ON u.id = m.sender_user_id
        WHERE m.id=?
    """, (msg_id,))
    return {"status": "success", "message": created}


@app.patch("/api/admin/support/tickets/{ticket_id}/status")
def admin_update_ticket_status(ticket_id: int, data: AdminTicketStatusInput, admin=Depends(require_permission("support.manage_status"))):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        ticket = conn.execute("SELECT * FROM support_tickets WHERE id=?", (ticket_id,)).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Support ticket not found")
        if data.status == ticket["status"]:
            conn.commit()
            return {"status": "success", "ticket": dict(ticket)}
        allowed = ALLOWED_TICKET_TRANSITIONS.get(ticket["status"], set())
        if data.status not in allowed:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot change ticket status from '{ticket['status']}' to '{data.status}'",
            )
        conn.execute(
            "UPDATE support_tickets SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (data.status, ticket_id),
        )
        if data.note and data.note.strip():
            conn.execute("""
                INSERT INTO support_ticket_messages(ticket_id, sender_user_id, message, is_internal_note)
                VALUES(?,?,?,0)
            """, (ticket_id, admin["id"], data.note.strip()))
        try:
            notif_type = "ticket_resolved" if data.status == "resolved" else "ticket_status_updated"
            enqueue_notification(
                conn,
                user_id=ticket["user_id"],
                notification_type=notif_type,
                title=f"Ticket {ticket['ticket_number']} {data.status.replace('_', ' ').title()}",
                message=f"Your support ticket {ticket['ticket_number']} status is now '{data.status.replace('_', ' ')}'.",
                category="transactional",
                related_entity_type="support_ticket",
                related_entity_id=ticket_id,
                action_url="/support",
                channels=[],
                essential=True,
            )
        except Exception:
            logger.exception("Non-fatal notification error updating ticket status ticket_id=%s", ticket_id)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": "success", "ticket": fetch_one("SELECT * FROM support_tickets WHERE id=?", (ticket_id,))}


@app.patch("/api/admin/support/tickets/{ticket_id}/assign")
def admin_assign_ticket(ticket_id: int, data: AdminTicketAssignInput, admin=Depends(require_permission("support.assign"))):
    ticket = fetch_one("SELECT id FROM support_tickets WHERE id=?", (ticket_id,))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found")
    if data.assigned_to is not None:
        adm = fetch_one("SELECT id FROM users WHERE id=? AND role='admin' AND is_active=1", (data.assigned_to,))
        if adm is None:
            raise HTTPException(status_code=404, detail="Target administrator not found")
    execute(
        "UPDATE support_tickets SET assigned_to=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (data.assigned_to, ticket_id),
    )
    return {"status": "success", "ticket": fetch_one("SELECT * FROM support_tickets WHERE id=?", (ticket_id,))}


# --------------------------- Phase 6 Step 6.14: Store Settings & Business Configuration ---------------------------

_TIME_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_UNSAFE_SETTING_HTML_RE = re.compile(r"(<\s*/?\s*script|javascript\s*:|on\w+\s*=|<\s*iframe)", re.IGNORECASE)
_DAYS_OF_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _parse_setting_row(row: dict):
    stype = row["setting_type"]
    raw = row["setting_value"]
    if stype == "boolean":
        return str(raw).lower() in ("1", "true", "yes")
    if stype == "number":
        try:
            return float(raw)
        except Exception:
            return 0.0
    if stype == "json":
        try:
            return json.loads(raw)
        except Exception:
            return {}
    return raw


def _load_store_settings(conn=None, public_only: bool = False) -> dict:
    sql = "SELECT setting_key, setting_value, setting_type, is_public FROM store_settings"
    if public_only:
        sql += " WHERE is_public = 1"
    if conn is not None:
        rows = [dict(r) for r in conn.execute(sql).fetchall()]
    else:
        rows = fetch_all(sql)
    return {r["setting_key"]: _parse_setting_row(r) for r in rows}


def _validate_and_serialize_setting(key: str, val, stype: str) -> str:
    if stype == "boolean":
        if not isinstance(val, bool):
            raise HTTPException(status_code=422, detail=f"Setting '{key}' must be a boolean")
        return "true" if val else "false"
    if stype == "number":
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise HTTPException(status_code=422, detail=f"Setting '{key}' must be a number")
        if float(val) < 0:
            raise HTTPException(status_code=422, detail=f"Setting '{key}' cannot be negative")
        return str(round(float(val), 2))
    if stype == "json":
        if key == "operating_hours":
            if not isinstance(val, dict):
                raise HTTPException(status_code=422, detail="operating_hours must be an object keyed by day of week")
            normalized = {}
            for day in _DAYS_OF_WEEK:
                entry = val.get(day)
                if not isinstance(entry, dict):
                    raise HTTPException(status_code=422, detail=f"Missing operating hours entry for '{day}'")
                is_open = bool(entry.get("is_open", False))
                open_t = str(entry.get("open") or "").strip()
                close_t = str(entry.get("close") or "").strip()
                note = str(entry.get("note") or "").strip()[:200]
                if _UNSAFE_SETTING_HTML_RE.search(note):
                    raise HTTPException(status_code=422, detail=f"Unsafe content in '{day}' note")
                if is_open:
                    if not _TIME_HHMM_RE.match(open_t) or not _TIME_HHMM_RE.match(close_t):
                        raise HTTPException(status_code=422, detail=f"Invalid HH:MM time format for '{day}'")
                    if open_t == close_t:
                        raise HTTPException(status_code=422, detail=f"Opening and closing times cannot be identical for '{day}'")
                normalized[day] = {"is_open": is_open, "open": open_t, "close": close_t, "note": note}
            return json.dumps(normalized)
        return json.dumps(val)

    # string validation
    if not isinstance(val, str):
        raise HTTPException(status_code=422, detail=f"Setting '{key}' must be a string")
    cleaned = val.strip()
    if len(cleaned) > 3000:
        raise HTTPException(status_code=422, detail=f"Setting '{key}' exceeds maximum length (3000)")
    if _UNSAFE_SETTING_HTML_RE.search(cleaned):
        raise HTTPException(status_code=422, detail=f"Setting '{key}' contains unsafe HTML or script content")
    if key in ("business_name", "brand_name") and not cleaned:
        raise HTTPException(status_code=422, detail=f"Setting '{key}' cannot be empty")
    if key in ("logo_url", "website_url", "privacy_policy_url", "terms_url") and cleaned:
        if not (cleaned.startswith("http://") or cleaned.startswith("https://") or (cleaned.startswith("/") and not cleaned.startswith("//"))):
            raise HTTPException(status_code=422, detail=f"Setting '{key}' must be a valid http(s) or relative '/' URL")
    if key == "support_email" and cleaned:
        if "@" not in cleaned or "." not in cleaned.rsplit("@", 1)[-1]:
            raise HTTPException(status_code=422, detail="Enter a valid support_email address")
    if key == "contact_phone" and cleaned:
        digits = "".join(ch for ch in cleaned if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise HTTPException(status_code=422, detail="contact_phone must contain 10 to 15 digits")
    if key == "invoice_gstin" and cleaned:
        cleaned = cleaned.upper()
        if not _GSTIN_RE.match(cleaned):
            raise HTTPException(status_code=422, detail="Invalid Indian GSTIN format")
    return cleaned


class AdminStoreSettingsUpdateInput(BaseModel):
    settings: dict


@app.get("/api/store/settings/public")
def get_public_store_settings():
    cfg = _load_store_settings(public_only=True)
    cfg["razorpay_configured"] = bool((os.getenv("RAZORPAY_KEY_ID") or "").strip() and (os.getenv("RAZORPAY_KEY_SECRET") or "").strip())
    return {"status": "success", "settings": cfg}


@app.get("/api/store/hours")
def get_public_store_hours():
    cfg = _load_store_settings(public_only=True)
    return {
        "status": "success",
        "timezone": cfg.get("timezone", "Asia/Kolkata"),
        "hours_configured": bool(cfg.get("hours_configured", False)),
        "operating_hours": cfg.get("operating_hours", {}),
    }


@app.get("/api/store/policies")
def get_public_store_policies():
    cfg = _load_store_settings(public_only=True)
    return {
        "status": "success",
        "policies": {
            "delivery_policy": cfg.get("delivery_policy", ""),
            "pickup_policy": cfg.get("pickup_policy", ""),
            "cancellation_policy": cfg.get("cancellation_policy", ""),
            "return_policy": cfg.get("return_policy", ""),
            "refund_policy": cfg.get("refund_policy", ""),
            "privacy_policy_url": cfg.get("privacy_policy_url", ""),
            "terms_url": cfg.get("terms_url", ""),
            "support_contact_instructions": cfg.get("support_contact_instructions", ""),
        },
    }


@app.get("/api/admin/settings")
def admin_get_store_settings(admin=Depends(require_permission("settings.view"))):
    settings = _load_store_settings(public_only=False)
    delivery_areas = fetch_all("SELECT id, area_name, city, postal_code, delivery_charge, free_delivery_above, is_active FROM delivery_areas ORDER BY id")
    loyalty = _get_loyalty_settings()
    providers = get_provider_status()
    return {
        "status": "success",
        "settings": settings,
        "delivery_areas_summary": delivery_areas,
        "loyalty_summary": loyalty,
        "providers_status": providers,
        "razorpay_configured": bool((os.getenv("RAZORPAY_KEY_ID") or "").strip() and (os.getenv("RAZORPAY_KEY_SECRET") or "").strip()),
    }


@app.put("/api/admin/settings")
def admin_update_store_settings(data: AdminStoreSettingsUpdateInput, admin=Depends(require_permission("settings.manage"))):
    if not data.settings:
        raise HTTPException(status_code=422, detail="No settings provided")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing_rows = {
            r["setting_key"]: dict(r)
            for r in conn.execute("SELECT * FROM store_settings").fetchall()
        }
        serialized_updates = {}
        for key, val in data.settings.items():
            if key not in existing_rows:
                raise HTTPException(status_code=422, detail=f"Unsupported setting key: '{key}'")
            serialized_updates[key] = _validate_and_serialize_setting(key, val, existing_rows[key]["setting_type"])

        # Cross-field validation for min/max order amount
        merged = {k: _parse_setting_row(v) for k, v in existing_rows.items()}
        for k, s_val in serialized_updates.items():
            merged[k] = _parse_setting_row({**existing_rows[k], "setting_value": s_val})
        if float(merged.get("max_order_amount") or 0) > 0 and float(merged.get("max_order_amount") or 0) < float(merged.get("min_order_amount") or 0):
            raise HTTPException(status_code=422, detail="max_order_amount cannot be less than min_order_amount")

        changed_keys = []
        for key, new_str in serialized_updates.items():
            old_str = existing_rows[key]["setting_value"]
            if new_str != old_str:
                conn.execute("""
                    UPDATE store_settings
                    SET setting_value=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                    WHERE setting_key=?
                """, (new_str, admin["id"], key))
                conn.execute("""
                    INSERT INTO store_settings_audit(setting_key, old_value, new_value, changed_by)
                    VALUES(?, ?, ?, ?)
                """, (key, old_str, new_str, admin["id"]))
                changed_keys.append(key)

        conn.commit()
        updated = _load_store_settings(conn=conn, public_only=False)
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error updating store settings")
        raise HTTPException(status_code=500, detail="Could not update store settings")
    finally:
        conn.close()

    return {
        "status": "success",
        "changed_keys": changed_keys,
        "settings": updated,
    }


@app.get("/api/admin/settings/audit")
def admin_store_settings_audit(limit: int = Query(default=50, ge=1, le=200), admin=Depends(require_permission("settings.view"))):
    rows = fetch_all("""
        SELECT a.*, u.name AS changed_by_name
        FROM store_settings_audit a
        LEFT JOIN users u ON u.id = a.changed_by
        ORDER BY a.id DESC
        LIMIT ?
    """, (limit,))
    return {"status": "success", "audit": rows}


# --------------------------- Phase 6 Step 6.15: Homepage Content, Banners, Pages & FAQs ---------------------------

_UNSAFE_CMS_HTML_RE = re.compile(
    r"(<\s*/?\s*script|javascript\s*:|data\s*:|vbscript\s*:|on\w+\s*=|<\s*iframe|<\s*svg|<\s*object|<\s*embed)",
    re.IGNORECASE,
)


def _validate_cms_text(value: Optional[str], field_name: str, max_len: int = 5000, required: bool = False) -> str:
    cleaned = (value or "").strip()
    if required and not cleaned:
        raise HTTPException(status_code=422, detail=f"{field_name} is required")
    if len(cleaned) > max_len:
        raise HTTPException(status_code=422, detail=f"{field_name} exceeds maximum length ({max_len})")
    if _UNSAFE_CMS_HTML_RE.search(cleaned):
        raise HTTPException(status_code=422, detail=f"{field_name} contains unsafe HTML or script content")
    return cleaned


def _validate_cms_url(value: Optional[str], field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 500:
        raise HTTPException(status_code=422, detail=f"{field_name} URL is too long")
    if "\r" in cleaned or "\n" in cleaned or _UNSAFE_CMS_HTML_RE.search(cleaned):
        raise HTTPException(status_code=422, detail=f"{field_name} contains invalid characters")
    if cleaned.startswith("//"):
        raise HTTPException(status_code=422, detail=f"{field_name} must be a valid http(s), '/', or '#' URL")
    if not (
        cleaned.startswith("http://")
        or cleaned.startswith("https://")
        or cleaned.startswith("/")
        or cleaned.startswith("#")
    ):
        raise HTTPException(status_code=422, detail=f"{field_name} must start with http://, https://, '/', or '#'")
    return cleaned


class HomepageSectionUpdateItem(BaseModel):
    section_key: str = Field(min_length=2, max_length=60)
    heading: str = ""
    subheading: str = ""
    description: str = ""
    image_url: str = ""
    mobile_image_url: str = ""
    primary_btn_text: str = ""
    primary_btn_url: str = ""
    secondary_btn_text: str = ""
    secondary_btn_url: str = ""
    heading_te: Optional[str] = None
    subheading_te: Optional[str] = None
    description_te: Optional[str] = None
    primary_btn_text_te: Optional[str] = None
    secondary_btn_text_te: Optional[str] = None
    selected_ids: list[int] = Field(default_factory=list)
    is_enabled: bool = True
    display_order: int = Field(default=0, ge=0, le=1000)


class HomepageContentUpdateInput(BaseModel):
    sections: list[HomepageSectionUpdateItem] = Field(min_length=1)


class BannerInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    image_url: str = ""
    button_text: str = ""
    button_url: str = ""
    is_active: bool = True
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    display_order: int = Field(default=0, ge=0, le=1000)


class ContentPageUpdateInput(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str = ""
    title_te: Optional[str] = Field(default=None, max_length=200)
    content_te: Optional[str] = Field(default=None, max_length=10000)
    is_published: bool = True


class FaqInput(BaseModel):
    question: str = Field(min_length=3, max_length=400)
    answer: str = Field(min_length=3, max_length=3000)
    question_te: Optional[str] = Field(default=None, max_length=400)
    answer_te: Optional[str] = Field(default=None, max_length=3000)
    is_active: bool = True
    display_order: int = Field(default=0, ge=0, le=1000)


def _serialize_public_section(row: dict) -> dict:
    try:
        selected_ids = json.loads(row.get("selected_ids_json") or "[]")
    except Exception:
        selected_ids = []
    return {
        "section_key": row["section_key"],
        "heading": row["heading"],
        "subheading": row["subheading"],
        "description": row["description"],
        "heading_te": row.get("heading_te"),
        "subheading_te": row.get("subheading_te"),
        "description_te": row.get("description_te"),
        "primary_btn_text_te": row.get("primary_btn_text_te"),
        "secondary_btn_text_te": row.get("secondary_btn_text_te"),
        "image_url": row["image_url"],
        "mobile_image_url": row["mobile_image_url"],
        "primary_btn_text": row["primary_btn_text"],
        "primary_btn_url": row["primary_btn_url"],
        "secondary_btn_text": row["secondary_btn_text"],
        "secondary_btn_url": row["secondary_btn_url"],
        "selected_ids": selected_ids,
        "display_order": row["display_order"],
    }


def _get_active_public_banners() -> list[dict]:
    today_ist = datetime.now(IST_TZ).date().isoformat()
    rows = fetch_all("""
        SELECT id, title, description, image_url, button_text, button_url, display_order
        FROM homepage_banners
        WHERE is_active = 1
          AND (start_date IS NULL OR start_date <= ?)
          AND (end_date IS NULL OR end_date >= ?)
        ORDER BY display_order ASC, id ASC
    """, (today_ist, today_ist))
    return rows


@app.get("/api/store/homepage")
def get_public_homepage_content():
    section_rows = fetch_all("""
        SELECT * FROM homepage_content
        WHERE is_enabled = 1
        ORDER BY display_order ASC, id ASC
    """)
    sections = [_serialize_public_section(r) for r in section_rows]
    banners = _get_active_public_banners()
    faqs_cnt = fetch_one("SELECT COUNT(*) AS cnt FROM faqs WHERE is_active = 1")["cnt"]
    return {
        "status": "success",
        "sections": sections,
        "banners": banners,
        "active_faq_count": int(faqs_cnt),
    }


@app.get("/api/store/banners")
def get_public_banners():
    return {"status": "success", "banners": _get_active_public_banners()}


@app.get("/api/store/pages/{slug}")
def get_public_content_page(slug: str):
    clean_slug = slug.strip().lower()
    row = fetch_one("""
        SELECT slug, title, content, updated_at
        FROM content_pages
        WHERE slug = ? AND is_published = 1
    """, (clean_slug,))
    if row is None:
        raise HTTPException(status_code=404, detail="Page not found")
    return {"status": "success", "page": row}


@app.get("/api/store/faqs")
def get_public_faqs():
    rows = fetch_all("""
        SELECT id, question, answer, display_order
        FROM faqs
        WHERE is_active = 1
        ORDER BY display_order ASC, id ASC
    """)
    return {"status": "success", "faqs": rows}


@app.get("/api/admin/content/homepage")
def admin_get_homepage_content(admin=Depends(require_permission("content.view"))):
    rows = fetch_all("SELECT * FROM homepage_content ORDER BY display_order ASC, id ASC")
    for r in rows:
        try:
            r["selected_ids"] = json.loads(r.get("selected_ids_json") or "[]")
        except Exception:
            r["selected_ids"] = []
    return {"status": "success", "sections": rows}


@app.put("/api/admin/content/homepage")
def admin_update_homepage_content(data: HomepageContentUpdateInput, admin=Depends(require_permission("content.manage"))):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for item in data.sections:
            existing = conn.execute(
                "SELECT id FROM homepage_content WHERE section_key=?",
                (item.section_key.strip(),),
            ).fetchone()
            if existing is None:
                raise HTTPException(status_code=404, detail=f"Unknown homepage section '{item.section_key}'")
            heading = _validate_cms_text(item.heading, "heading", 200)
            subheading = _validate_cms_text(item.subheading, "subheading", 200)
            description = _validate_cms_text(item.description, "description", 1500)
            image_url = _validate_cms_url(item.image_url, "image_url")
            mobile_image_url = _validate_cms_url(item.mobile_image_url, "mobile_image_url")
            primary_btn_text = _validate_cms_text(item.primary_btn_text, "primary_btn_text", 80)
            primary_btn_url = _validate_cms_url(item.primary_btn_url, "primary_btn_url")
            secondary_btn_text = _validate_cms_text(item.secondary_btn_text, "secondary_btn_text", 80)
            secondary_btn_url = _validate_cms_url(item.secondary_btn_url, "secondary_btn_url")
            selected_ids = [int(x) for x in item.selected_ids if int(x) > 0][:50]
            if item.section_key.strip() == "featured_categories" and selected_ids:
                for cid in selected_ids:
                    if conn.execute("SELECT id FROM categories WHERE id=?", (cid,)).fetchone() is None:
                        raise HTTPException(status_code=422, detail=f"Category ID {cid} does not exist")
            elif item.section_key.strip() == "featured_products" and selected_ids:
                for pid in selected_ids:
                    if conn.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone() is None:
                        raise HTTPException(status_code=422, detail=f"Product ID {pid} does not exist")

            conn.execute("""
                UPDATE homepage_content
                SET heading=?, subheading=?, description=?, image_url=?, mobile_image_url=?,
                    primary_btn_text=?, primary_btn_url=?, secondary_btn_text=?, secondary_btn_url=?,
                    heading_te=COALESCE(?, heading_te), subheading_te=COALESCE(?, subheading_te),
                    description_te=COALESCE(?, description_te),
                    primary_btn_text_te=COALESCE(?, primary_btn_text_te),
                    secondary_btn_text_te=COALESCE(?, secondary_btn_text_te),
                    selected_ids_json=?, is_enabled=?, display_order=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                WHERE section_key=?
            """, (
                heading, subheading, description, image_url, mobile_image_url,
                primary_btn_text, primary_btn_url, secondary_btn_text, secondary_btn_url,
                _clean_optional_text(item.heading_te), _clean_optional_text(item.subheading_te),
                _clean_optional_text(item.description_te), _clean_optional_text(item.primary_btn_text_te),
                _clean_optional_text(item.secondary_btn_text_te),
                json.dumps(selected_ids), 1 if item.is_enabled else 0, int(item.display_order),
                admin["id"], item.section_key.strip(),
            ))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error updating homepage content")
        raise HTTPException(status_code=500, detail="Could not update homepage content")
    finally:
        conn.close()
    return admin_get_homepage_content(admin)


@app.get("/api/admin/content/banners")
def admin_list_banners(admin=Depends(require_permission("content.view"))):
    return {"status": "success", "banners": fetch_all("SELECT * FROM homepage_banners ORDER BY display_order ASC, id DESC")}


@app.post("/api/admin/content/banners", status_code=201)
def admin_create_banner(data: BannerInput, admin=Depends(require_permission("content.manage"))):
    title = _validate_cms_text(data.title, "title", 160, required=True)
    desc = _validate_cms_text(data.description, "description", 1000)
    img = _validate_cms_url(data.image_url, "image_url")
    btn_txt = _validate_cms_text(data.button_text, "button_text", 80)
    btn_url = _validate_cms_url(data.button_url, "button_url")
    sd, ed = _validate_date_range(data.start_date, data.end_date)

    res = execute("""
        INSERT INTO homepage_banners(title, description, image_url, button_text, button_url, is_active, start_date, end_date, display_order, updated_by)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, desc, img, btn_txt, btn_url, 1 if data.is_active else 0, sd, ed, int(data.display_order), admin["id"]))
    return {"status": "success", "banner": fetch_one("SELECT * FROM homepage_banners WHERE id=?", (res["lastrowid"],))}


@app.put("/api/admin/content/banners/{banner_id}")
def admin_update_banner(banner_id: int, data: BannerInput, admin=Depends(require_permission("content.manage"))):
    if fetch_one("SELECT id FROM homepage_banners WHERE id=?", (banner_id,)) is None:
        raise HTTPException(status_code=404, detail="Banner not found")
    title = _validate_cms_text(data.title, "title", 160, required=True)
    desc = _validate_cms_text(data.description, "description", 1000)
    img = _validate_cms_url(data.image_url, "image_url")
    btn_txt = _validate_cms_text(data.button_text, "button_text", 80)
    btn_url = _validate_cms_url(data.button_url, "button_url")
    sd, ed = _validate_date_range(data.start_date, data.end_date)

    execute("""
        UPDATE homepage_banners
        SET title=?, description=?, image_url=?, button_text=?, button_url=?, is_active=?,
            start_date=?, end_date=?, display_order=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (title, desc, img, btn_txt, btn_url, 1 if data.is_active else 0, sd, ed, int(data.display_order), admin["id"], banner_id))
    return {"status": "success", "banner": fetch_one("SELECT * FROM homepage_banners WHERE id=?", (banner_id,))}


@app.delete("/api/admin/content/banners/{banner_id}")
def admin_delete_banner(banner_id: int, admin=Depends(require_permission("content.manage"))):
    res = execute("DELETE FROM homepage_banners WHERE id=?", (banner_id,))
    if res["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="Banner not found")
    return {"status": "success", "message": "Banner deleted"}


@app.get("/api/admin/content/pages")
def admin_list_content_pages(admin=Depends(require_permission("content.view"))):
    return {"status": "success", "pages": fetch_all("SELECT * FROM content_pages ORDER BY id ASC")}


@app.put("/api/admin/content/pages/{slug}")
def admin_update_content_page(slug: str, data: ContentPageUpdateInput, admin=Depends(require_permission("content.manage"))):
    clean_slug = slug.strip().lower()
    if fetch_one("SELECT id FROM content_pages WHERE slug=?", (clean_slug,)) is None:
        raise HTTPException(status_code=404, detail="Content page not found")
    title = _validate_cms_text(data.title, "title", 200, required=True)
    content = _validate_cms_text(data.content, "content", 10000)
    execute("""
        UPDATE content_pages
        SET title=?, content=?, title_te=COALESCE(?, title_te), content_te=COALESCE(?, content_te),
            is_published=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
        WHERE slug=?
    """, (title, content, _clean_optional_text(data.title_te), _clean_optional_text(data.content_te),
          1 if data.is_published else 0, admin["id"], clean_slug))
    return {"status": "success", "page": fetch_one("SELECT * FROM content_pages WHERE slug=?", (clean_slug,))}


@app.get("/api/admin/content/faqs")
def admin_list_faqs(admin=Depends(require_permission("content.view"))):
    return {"status": "success", "faqs": fetch_all("SELECT * FROM faqs ORDER BY display_order ASC, id ASC")}


@app.post("/api/admin/content/faqs", status_code=201)
def admin_create_faq(data: FaqInput, admin=Depends(require_permission("content.manage"))):
    q = _validate_cms_text(data.question, "question", 400, required=True)
    a = _validate_cms_text(data.answer, "answer", 3000, required=True)
    res = execute("""
        INSERT INTO faqs(question, answer, question_te, answer_te, is_active, display_order, updated_by)
        VALUES(?, ?, ?, ?, ?, ?, ?)
    """, (q, a, _clean_optional_text(data.question_te), _clean_optional_text(data.answer_te),
          1 if data.is_active else 0, int(data.display_order), admin["id"]))
    return {"status": "success", "faq": fetch_one("SELECT * FROM faqs WHERE id=?", (res["lastrowid"],))}


@app.put("/api/admin/content/faqs/{faq_id}")
def admin_update_faq(faq_id: int, data: FaqInput, admin=Depends(require_permission("content.manage"))):
    if fetch_one("SELECT id FROM faqs WHERE id=?", (faq_id,)) is None:
        raise HTTPException(status_code=404, detail="FAQ not found")
    q = _validate_cms_text(data.question, "question", 400, required=True)
    a = _validate_cms_text(data.answer, "answer", 3000, required=True)
    execute("""
        UPDATE faqs
        SET question=?, answer=?, question_te=COALESCE(?, question_te), answer_te=COALESCE(?, answer_te),
            is_active=?, display_order=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (q, a, _clean_optional_text(data.question_te), _clean_optional_text(data.answer_te),
          1 if data.is_active else 0, int(data.display_order), admin["id"], faq_id))
    return {"status": "success", "faq": fetch_one("SELECT * FROM faqs WHERE id=?", (faq_id,))}


@app.delete("/api/admin/content/faqs/{faq_id}")
def admin_delete_faq(faq_id: int, admin=Depends(require_permission("content.manage"))):
    res = execute("DELETE FROM faqs WHERE id=?", (faq_id,))
    if res["rowcount"] == 0:
        raise HTTPException(status_code=404, detail="FAQ not found")
    return {"status": "success", "message": "FAQ deleted"}


# --------------------------- Phase 6 Step 6.16: Staff Users, Roles & Permissions (RBAC) ---------------------------

class ChangePasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class StaffCreateInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    phone: Optional[str] = Field(default=None, max_length=20)
    temporary_password: str = Field(min_length=8, max_length=128)
    role_key: str = Field(min_length=2, max_length=60)
    is_active: bool = True


class StaffUpdateInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)


class StaffRoleAssignInput(BaseModel):
    role_keys: list[str] = Field(min_length=1, max_length=10)


class RolePermissionsUpdateInput(BaseModel):
    permission_keys: list[str]


def _count_active_owners(conn, exclude_user_id: Optional[int] = None) -> int:
    sql = """
        SELECT COUNT(DISTINCT u.id) AS cnt
        FROM users u
        JOIN user_roles ur ON ur.user_id = u.id
        JOIN roles r ON r.id = ur.role_id
        WHERE u.is_active = 1 AND u.role IN ('admin', 'staff')
          AND r.role_key = 'owner' AND r.is_active = 1
    """
    params: list = []
    if exclude_user_id is not None:
        sql += " AND u.id <> ?"
        params.append(exclude_user_id)
    return int(conn.execute(sql, tuple(params)).fetchone()["cnt"])


@app.get("/api/users/me/permissions")
def my_permissions(user=Depends(get_current_user)):
    roles, perms = get_user_roles_and_permissions(user["id"], user["role"])
    return {
        "status": "success",
        "roles": roles,
        "permissions": sorted(perms),
        "is_owner": any(r["role_key"] == "owner" for r in roles),
        "must_change_password": bool(user.get("must_change_password", 0)),
    }


@app.post("/api/users/me/change-password", dependencies=[Depends(_rate_limit_dep("auth_password_change"))])
def change_my_password(data: ChangePasswordInput, user=Depends(get_current_user)):
    row = fetch_one("SELECT password_hash FROM users WHERE id=?", (user["id"],))
    if row is None or not verify_password(data.current_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    execute(
        "UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
        (hash_password(data.new_password), user["id"]),
    )
    return {"status": "success", "message": "Password updated successfully"}


@app.get("/api/admin/staff")
def admin_list_staff(
    search: Optional[str] = None,
    role_key: Optional[str] = None,
    is_active: Optional[int] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("staff.view")),
):
    clauses = ["u.role IN ('admin', 'staff')"]
    params: list = []
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(f"({_ilike('u.name')} OR {_ilike('u.email')} OR {_ilike('u.phone')})")
        params.extend([q, q, q])
    if is_active in (0, 1):
        clauses.append("u.is_active = ?")
        params.append(is_active)
    if role_key and role_key.strip():
        clauses.append("EXISTS (SELECT 1 FROM user_roles ur2 JOIN roles r2 ON r2.id=ur2.role_id WHERE ur2.user_id=u.id AND r2.role_key=?)")
        params.append(role_key.strip())

    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT u.id, u.name, u.email, u.phone, u.role, u.is_active, u.must_change_password, u.created_at
        FROM users u
        WHERE {where_sql}
        ORDER BY u.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))

    for r in rows:
        roles, _ = get_user_roles_and_permissions(r["id"], r["role"])
        r["assigned_roles"] = roles

    total = fetch_one(f"SELECT COUNT(*) AS cnt FROM users u WHERE {where_sql}", tuple(params))["cnt"]
    return {"status": "success", "staff": rows, "total": int(total)}


@app.post("/api/admin/staff", status_code=201)
def admin_create_staff(data: StaffCreateInput, admin=Depends(require_permission("staff.create"))):
    email = normalize_email(data.email)
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    phone_clean = _clean_optional_text(data.phone)
    if phone_clean is not None:
        digits = "".join(ch for ch in phone_clean if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise HTTPException(status_code=422, detail="Enter a valid 10 to 15 digit phone number")

    role_row = fetch_one("SELECT * FROM roles WHERE role_key=? AND is_active=1", (data.role_key.strip(),))
    if role_row is None:
        raise HTTPException(status_code=422, detail="Selected role is inactive or does not exist")

    actor_roles = {r["role_key"] for r in (admin.get("_roles") or [])}
    if role_row["role_key"] == "owner" and "owner" not in actor_roles:
        raise HTTPException(status_code=403, detail="Only an owner can create another owner account")

    if fetch_one(f"SELECT id FROM users WHERE {_ci_eq('email')}", (email,)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    user_legacy_role = "admin"
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        new_uid = db_adapter.insert_returning_id(conn, """
            INSERT INTO users(name, email, password_hash, phone, role, is_active, must_change_password)
            VALUES(?, ?, ?, ?, ?, ?, 1)
        """, (
            data.name.strip(), email, hash_password(data.temporary_password),
            phone_clean, user_legacy_role, 1 if data.is_active else 0,
        ))
        conn.execute(
            "INSERT INTO user_roles(user_id, role_id, assigned_by) VALUES(?, ?, ?)",
            (new_uid, role_row["id"], admin["id"]),
        )
        _record_rbac_audit(
            conn, admin["id"], new_uid, "staff_created",
            f"Created staff '{email}' with role '{role_row['role_key']}'",
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        logger.exception("Error creating staff account")
        raise HTTPException(status_code=500, detail="Could not create staff account")
    finally:
        conn.close()

    created = fetch_one(
        "SELECT id, name, email, phone, role, is_active, must_change_password, created_at FROM users WHERE id=?",
        (new_uid,),
    )
    created["assigned_roles"] = [{"id": role_row["id"], "role_key": role_row["role_key"], "role_name": role_row["role_name"]}]
    return {"status": "success", "staff": created}


@app.get("/api/admin/staff/{user_id}")
def admin_get_staff(user_id: int, admin=Depends(require_permission("staff.view"))):
    row = fetch_one(
        "SELECT id, name, email, phone, role, is_active, must_change_password, created_at FROM users WHERE id=? AND role IN ('admin','staff')",
        (user_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Staff user not found")
    roles, perms = get_user_roles_and_permissions(row["id"], row["role"])
    row["assigned_roles"] = roles
    row["permissions"] = sorted(perms)
    return {"status": "success", "staff": row}


@app.put("/api/admin/staff/{user_id}")
def admin_update_staff(user_id: int, data: StaffUpdateInput, admin=Depends(require_permission("staff.update"))):
    row = fetch_one("SELECT id, role FROM users WHERE id=? AND role IN ('admin','staff')", (user_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Staff user not found")
    phone_clean = _clean_optional_text(data.phone)
    if phone_clean is not None:
        digits = "".join(ch for ch in phone_clean if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise HTTPException(status_code=422, detail="Enter a valid 10 to 15 digit phone number")
    with get_connection() as conn:
        conn.execute("UPDATE users SET name=?, phone=? WHERE id=?", (data.name.strip(), phone_clean, user_id))
        _record_rbac_audit(conn, admin["id"], user_id, "staff_updated", f"Updated profile for staff #{user_id}")
        conn.commit()
    return admin_get_staff(user_id, admin)


@app.post("/api/admin/staff/{user_id}/deactivate")
def admin_deactivate_staff(user_id: int, admin=Depends(require_permission("staff.deactivate"))):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    target = fetch_one("SELECT id, role, is_active FROM users WHERE id=? AND role IN ('admin','staff')", (user_id,))
    if target is None:
        raise HTTPException(status_code=404, detail="Staff user not found")
    target_roles, _ = get_user_roles_and_permissions(user_id, target["role"])
    actor_roles = {r["role_key"] for r in (admin.get("_roles") or [])}
    if any(r["role_key"] == "owner" for r in target_roles) and "owner" not in actor_roles:
        raise HTTPException(status_code=403, detail="Only an owner can deactivate an owner account")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if any(r["role_key"] == "owner" for r in target_roles) and _count_active_owners(conn, exclude_user_id=user_id) == 0:
            raise HTTPException(status_code=409, detail="Cannot deactivate the last active owner account")
        conn.execute("UPDATE users SET is_active=0 WHERE id=?", (user_id,))
        _record_rbac_audit(conn, admin["id"], user_id, "staff_deactivated", f"Deactivated staff #{user_id}")
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": "success", "message": "Staff account deactivated"}


@app.post("/api/admin/staff/{user_id}/reactivate")
def admin_reactivate_staff(user_id: int, admin=Depends(require_permission("staff.deactivate"))):
    target = fetch_one("SELECT id, role FROM users WHERE id=? AND role IN ('admin','staff')", (user_id,))
    if target is None:
        raise HTTPException(status_code=404, detail="Staff user not found")
    with get_connection() as conn:
        conn.execute("UPDATE users SET is_active=1 WHERE id=?", (user_id,))
        _record_rbac_audit(conn, admin["id"], user_id, "staff_reactivated", f"Reactivated staff #{user_id}")
        conn.commit()
    return {"status": "success", "message": "Staff account reactivated"}


@app.put("/api/admin/staff/{user_id}/roles")
def admin_assign_staff_roles(user_id: int, data: StaffRoleAssignInput, admin=Depends(require_permission("staff.assign_roles"))):
    if user_id == admin["id"]:
        raise HTTPException(status_code=403, detail="You cannot modify your own roles")
    target = fetch_one("SELECT id, role, is_active FROM users WHERE id=? AND role IN ('admin','staff')", (user_id,))
    if target is None:
        raise HTTPException(status_code=404, detail="Staff user not found")

    actor_roles = {r["role_key"] for r in (admin.get("_roles") or [])}
    current_target_roles, _ = get_user_roles_and_permissions(user_id, target["role"])
    current_target_keys = {r["role_key"] for r in current_target_roles}

    role_rows = []
    for rk in dict.fromkeys(k.strip() for k in data.role_keys):
        r = fetch_one("SELECT * FROM roles WHERE role_key=? AND is_active=1", (rk,))
        if r is None:
            raise HTTPException(status_code=422, detail=f"Role '{rk}' is inactive or does not exist")
        role_rows.append(r)
    new_keys = {r["role_key"] for r in role_rows}

    if ("owner" in new_keys or "owner" in current_target_keys) and "owner" not in actor_roles:
        raise HTTPException(status_code=403, detail="Only an owner can assign or remove the owner role")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if "owner" in current_target_keys and "owner" not in new_keys:
            if _count_active_owners(conn, exclude_user_id=user_id) == 0:
                raise HTTPException(status_code=409, detail="Cannot remove the last active owner")
        conn.execute("DELETE FROM user_roles WHERE user_id=?", (user_id,))
        for r in role_rows:
            conn.execute(
                "INSERT INTO user_roles(user_id, role_id, assigned_by) VALUES(?, ?, ?)",
                (user_id, r["id"], admin["id"]),
            )
        new_legacy = "admin"
        conn.execute("UPDATE users SET role=? WHERE id=?", (new_legacy, user_id))
        _record_rbac_audit(
            conn, admin["id"], user_id, "roles_assigned",
            f"Assigned roles {sorted(new_keys)} to staff #{user_id}",
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return admin_get_staff(user_id, admin)


@app.get("/api/admin/roles")
def admin_list_roles(admin=Depends(require_permission("roles.view"))):
    roles = fetch_all("SELECT * FROM roles ORDER BY id ASC")
    for r in roles:
        r["permissions"] = [
            p["permission_key"]
            for p in fetch_all("""
                SELECT p.permission_key
                FROM role_permissions rp
                JOIN permissions p ON p.id = rp.permission_id
                WHERE rp.role_id = ?
                ORDER BY p.id ASC
            """, (r["id"],))
        ]
    return {"status": "success", "roles": roles}


@app.get("/api/admin/roles/{role_id}")
def admin_get_role(role_id: int, admin=Depends(require_permission("roles.view"))):
    r = fetch_one("SELECT * FROM roles WHERE id=?", (role_id,))
    if r is None:
        raise HTTPException(status_code=404, detail="Role not found")
    r["permissions"] = [
        p["permission_key"]
        for p in fetch_all("""
            SELECT p.permission_key
            FROM role_permissions rp
            JOIN permissions p ON p.id = rp.permission_id
            WHERE rp.role_id = ?
            ORDER BY p.id ASC
        """, (role_id,))
    ]
    return {"status": "success", "role": r}


@app.get("/api/admin/permissions")
def admin_list_permissions(admin=Depends(require_permission("roles.view"))):
    return {"status": "success", "permissions": fetch_all("SELECT * FROM permissions ORDER BY id ASC")}


@app.put("/api/admin/roles/{role_id}/permissions")
def admin_update_role_permissions(
    role_id: int,
    data: RolePermissionsUpdateInput,
    admin=Depends(require_permission("roles.manage_permissions")),
):
    role_row = fetch_one("SELECT * FROM roles WHERE id=?", (role_id,))
    if role_row is None:
        raise HTTPException(status_code=404, detail="Role not found")

    actor_roles = {r["role_key"] for r in (admin.get("_roles") or [])}
    actor_perms = admin.get("_permissions") or set()
    if role_row["role_key"] == "owner" and "owner" not in actor_roles:
        raise HTTPException(status_code=403, detail="Only an owner can modify owner role permissions")

    all_perms = {p["permission_key"]: p["id"] for p in fetch_all("SELECT id, permission_key FROM permissions")}
    clean_keys = list(dict.fromkeys(k.strip() for k in data.permission_keys))
    for k in clean_keys:
        if k not in all_perms:
            raise HTTPException(status_code=422, detail=f"Unknown permission key: '{k}'")
        if "owner" not in actor_roles and k not in actor_perms:
            raise HTTPException(status_code=403, detail=f"Cannot grant permission '{k}' that you do not possess")

    if role_row["role_key"] == "owner":
        required_owner = {"staff.view", "staff.assign_roles", "roles.view", "roles.manage_permissions"}
        if not required_owner.issubset(set(clean_keys)):
            raise HTTPException(status_code=422, detail="Owner role must retain staff and role management permissions")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM role_permissions WHERE role_id=?", (role_id,))
        for k in clean_keys:
            conn.execute(
                "INSERT INTO role_permissions(role_id, permission_id) VALUES(?, ?)",
                (role_id, all_perms[k]),
            )
        conn.execute("UPDATE roles SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (role_id,))
        _record_rbac_audit(
            conn, admin["id"], None, "role_permissions_updated",
            f"Updated permissions for role '{role_row['role_key']}' ({len(clean_keys)} permissions)",
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return admin_get_role(role_id, admin)


@app.get("/api/admin/rbac/audit")
def admin_rbac_audit(limit: int = Query(default=50, ge=1, le=200), admin=Depends(require_permission("staff.view"))):
    rows = fetch_all("""
        SELECT a.*, act.name AS actor_name, tgt.name AS target_name
        FROM rbac_audit_logs a
        LEFT JOIN users act ON act.id = a.actor_user_id
        LEFT JOIN users tgt ON tgt.id = a.target_user_id
        ORDER BY a.id DESC
        LIMIT ?
    """, (limit,))
    return {"status": "success", "audit": rows}


# --------------------------- Phase 6 Step 6.17: Invoices & POS Receipts ---------------------------

@app.get("/api/admin/orders/{order_id}/invoice")
def admin_get_order_invoice(
    order_id: int,
    admin=Depends(require_any_permission("orders.view_details", "payments.view")),
):
    order = fetch_one("SELECT id FROM orders WHERE id=?", (order_id,))
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    invoice = fetch_one("SELECT * FROM invoices WHERE order_id=?", (order_id,))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"status": "success", **_format_invoice_payload(invoice, order_details(order_id))}


@app.get("/api/admin/inventory/in-store-sales/{sale_id}/receipt")
def admin_get_pos_receipt(sale_id: int, admin=Depends(require_permission("pos.view_history"))):
    sale = fetch_one("SELECT * FROM in_store_sales WHERE id=?", (sale_id,))
    if sale is None:
        raise HTTPException(status_code=404, detail="POS sale not found")
    items = fetch_all("SELECT * FROM in_store_sale_items WHERE sale_id=? ORDER BY id", (sale_id,))
    receipt = fetch_one("SELECT * FROM pos_receipts WHERE in_store_sale_id=?", (sale_id,))
    if receipt is None:
        receipt = {
            "in_store_sale_id": sale_id,
            "receipt_number": f"RCP-{sale_id:06d}",
            "business_name_snapshot": "Sri Sai Balaji Kirana and General Stores",
            "business_address_snapshot": "Medak, Telangana - 502110, India",
            "business_contact_snapshot": "",
            "gstin_snapshot": "",
            "footer_snapshot": "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.",
            "terms_snapshot": "",
            "created_at": sale["created_at"],
        }
    return {"status": "success", "receipt": receipt, "sale": sale, "items": items}


@app.get("/api/admin/invoices")
def admin_list_invoices(
    search: Optional[str] = None,
    document_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_any_permission("invoices.view", "orders.view", "payments.view")),
):
    clauses = ["1=1"]
    params: list = []
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(f"({_ilike('i.invoice_number')} OR {_ilike('o.order_number')} OR {_ilike('u.name')})")
        params.extend([q, q, q])
    if document_type and document_type.strip():
        clauses.append("i.document_type = ?")
        params.append(document_type.strip())
    if date_from and date_from.strip():
        clauses.append(f"{_date_col('i.issued_at')} >= {_date_param()}")
        params.append(date_from.strip())
    if date_to and date_to.strip():
        clauses.append(f"{_date_col('i.issued_at')} <= {_date_param()}")
        params.append(date_to.strip())
    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT i.*, o.order_number, o.total, o.payment_method, o.payment_status, o.order_status, o.fulfillment_type, u.name AS customer_name
        FROM invoices i
        JOIN orders o ON o.id = i.order_id
        JOIN users u ON u.id = o.user_id
        WHERE {where_sql}
        ORDER BY i.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    return {"status": "success", "invoices": rows}


@app.get("/api/admin/receipts")
def admin_list_pos_receipts(
    search: Optional[str] = None,
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_permission("pos.view_history")),
):
    clauses = ["1=1"]
    params: list = []
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append(f"({_ilike('r.receipt_number')} OR {_ilike('s.sale_reference')} OR {_ilike('s.customer_name')})")
        params.extend([q, q, q])
    where_sql = " AND ".join(clauses)
    rows = fetch_all(f"""
        SELECT r.*, s.sale_reference, s.payment_method, s.total_amount, s.customer_name
        FROM pos_receipts r
        JOIN in_store_sales s ON s.id = r.in_store_sale_id
        WHERE {where_sql}
        ORDER BY r.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    return {"status": "success", "receipts": rows}


def _issue_payment_receipt(
    conn,
    *,
    receipt_type: str,
    order_id: Optional[int] = None,
    in_store_sale_id: Optional[int] = None,
    payment_id: Optional[int] = None,
    refund_id: Optional[int] = None,
    user_id: Optional[int] = None,
    amount: float,
    currency: str = "INR",
    payment_method: str,
    provider_reference: str = "",
):
    """Idempotently issue a sequential payment or refund receipt inside an open transaction."""
    existing = None
    if payment_id is not None:
        existing = conn.execute(
            "SELECT * FROM payment_receipts WHERE receipt_type=? AND payment_id=?",
            (receipt_type, payment_id),
        ).fetchone()
    elif refund_id is not None:
        existing = conn.execute(
            "SELECT * FROM payment_receipts WHERE receipt_type=? AND refund_id=?",
            (receipt_type, refund_id),
        ).fetchone()
    elif in_store_sale_id is not None:
        existing = conn.execute(
            "SELECT * FROM payment_receipts WHERE receipt_type=? AND in_store_sale_id=?",
            (receipt_type, in_store_sale_id),
        ).fetchone()
    elif order_id is not None:
        existing = conn.execute(
            "SELECT * FROM payment_receipts WHERE receipt_type=? AND order_id=? AND payment_id IS NULL AND refund_id IS NULL",
            (receipt_type, order_id),
        ).fetchone()
    if existing is not None:
        return dict(existing)

    if user_id is None and order_id is not None:
        orow = conn.execute("SELECT user_id FROM orders WHERE id=?", (order_id,)).fetchone()
        if orow is not None:
            user_id = orow["user_id"]

    prefix_map = {
        "online_payment": "PAY-",
        "cod_collection": "COD-",
        "pos_payment": "POS-",
        "refund_confirmation": "REF-",
    }
    fy_row = conn.execute("SELECT setting_value FROM store_settings WHERE setting_key='invoice_fy_format'").fetchone()
    fy_fmt = fy_row["setting_value"] if fy_row else "YYYY-YY"
    rcpt_num = next_document_number(conn, f"rcpt_{receipt_type}", prefix_map.get(receipt_type, "RCP-"), fy_fmt)
    rcpt_id = db_adapter.insert_returning_id(conn, """
        INSERT INTO payment_receipts(
            receipt_number, receipt_type, order_id, in_store_sale_id,
            payment_id, refund_id, user_id, amount, currency,
            payment_method, provider_reference, status
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?, 'issued')
    """, (
        rcpt_num, receipt_type, order_id, in_store_sale_id,
        payment_id, refund_id, user_id, round(float(amount), 2), currency,
        payment_method, str(provider_reference or ""),
    ))
    row = conn.execute("SELECT * FROM payment_receipts WHERE id=?", (rcpt_id,)).fetchone()
    return dict(row)


def _get_invoice_settings_dict():
    keys = (
        "invoice_business_name", "invoice_legal_name", "invoice_address",
        "invoice_state", "invoice_state_code", "invoice_contact",
        "invoice_gstin", "invoice_tax_enabled", "invoice_prefix",
        "invoice_fy_format", "invoice_footer", "invoice_terms",
    )
    rows = fetch_all(
        f"SELECT setting_key, setting_value FROM store_settings WHERE setting_key IN ({','.join('?' * len(keys))})",
        keys,
    )
    return {r["setting_key"]: r["setting_value"] for r in rows}


def _build_order_invoice_pdf(invoice: dict, order: dict, language: str = "en-IN") -> bytes:
    is_gst = bool(invoice.get("is_gst_invoice")) and bool((invoice.get("gstin_snapshot") or "").strip())
    title = "Tax Invoice" if is_gst else "Customer Retail Invoice"
    items_for_pdf = [
        {
            "name": it.get("product_name") or it.get("name") or "Item",
            "variant": it.get("variant_name") or "",
            "quantity": it.get("quantity", 1),
            "unit_price": it.get("unit_price", 0),
            "line_total": it.get("line_total", 0),
        }
        for it in (order.get("items") or [])
    ]
    subtotal = float(invoice.get("subtotal_snapshot") or order.get("subtotal") or 0)
    discount = float(invoice.get("discount_snapshot") or order.get("discount_amount") or 0)
    delivery = float(invoice.get("delivery_charge_snapshot") or order.get("delivery_charge") or 0)
    grand = float(invoice.get("grand_total_snapshot") or order.get("total") or 0)

    summary = [("Subtotal", f"Rs. {subtotal:.2f}")]
    if discount > 0:
        summary.append(("Discount", f"-Rs. {discount:.2f}"))
    summary.append(("Delivery Charge", f"Rs. {delivery:.2f}"))
    if is_gst:
        summary.append(("Tax (Configured)", f"Rs. {float(invoice.get('tax_amount_snapshot') or 0):.2f}"))
    summary.append(("Grand Total", f"Rs. {grand:.2f}"))

    cust_name = invoice.get("customer_name_snapshot") or order.get("customer_name") or ""
    cust_phone = invoice.get("customer_phone_snapshot") or order.get("customer_phone") or ""
    cust_addr = invoice.get("customer_address_snapshot") or (
        "Store Pickup - Sri Sai Balaji Kirana and General Stores"
        if order.get("fulfillment_type") == "store_pickup"
        else f"{order.get('shipping_line1') or ''}, {order.get('shipping_city') or ''}, {order.get('shipping_state') or ''} - {order.get('shipping_postal_code') or ''}".strip(", -")
    )
    return render_document_pdf(
        title=title,
        business_name=invoice.get("business_name_snapshot") or "Sri Sai Balaji Kirana and General Stores",
        business_address=invoice.get("business_address_snapshot") or "Medak, Telangana - 502110, India",
        business_contact=invoice.get("business_contact_snapshot") or "",
        gstin=invoice.get("gstin_snapshot") or "" if is_gst else "",
        doc_number=invoice["invoice_number"],
        doc_date=str(invoice.get("issued_at") or order.get("created_at") or ""),
        reference_label="Order Number",
        reference_value=order.get("order_number") or str(order["id"]),
        customer_lines=[f"Name: {cust_name}" if cust_name else "", f"Phone: {cust_phone}" if cust_phone else "", f"Address: {cust_addr}" if cust_addr else ""],
        meta_lines=[
            ("Fulfillment", "Store Pickup" if order.get("fulfillment_type") == "store_pickup" else "Home Delivery"),
            ("Payment Method", str(order.get("payment_method") or "")),
            ("Payment Status", str(order.get("payment_status") or "")),
        ],
        items=items_for_pdf,
        summary_lines=summary,
        footer_text=invoice.get("footer_snapshot") or "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.",
        language=language,
    )


def _build_payment_receipt_pdf(receipt: dict, order: Optional[dict] = None, language: str = "en-IN") -> bytes:
    cfg = _get_invoice_settings_dict()
    is_refund = receipt["receipt_type"] == "refund_confirmation"
    title = "Refund Confirmation Receipt" if is_refund else "Payment Receipt"
    ref_label = "Order Number" if order else "Sale Reference"
    ref_val = order["order_number"] if order else (receipt.get("provider_reference") or str(receipt.get("in_store_sale_id") or ""))
    return render_document_pdf(
        title=title,
        business_name=cfg.get("invoice_business_name") or "Sri Sai Balaji Kirana and General Stores",
        business_address=cfg.get("invoice_address") or "Medak, Telangana - 502110, India",
        business_contact=cfg.get("invoice_contact") or "",
        gstin="",
        doc_number=receipt["receipt_number"],
        doc_date=str(receipt.get("issued_at") or ""),
        reference_label=ref_label,
        reference_value=ref_val,
        meta_lines=[
            ("Receipt Type", receipt["receipt_type"].replace("_", " ").title()),
            ("Payment Method", receipt["payment_method"]),
            ("Gateway / Reference", receipt.get("provider_reference") or "-"),
            ("Status", receipt.get("status", "issued").upper()),
        ],
        summary_lines=[("Total Paid" if not is_refund else "Grand Total Refunded", f"Rs. {float(receipt['amount']):.2f} ({receipt['currency']})")],
        footer_text=cfg.get("invoice_footer") or "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.",
        language=language,
    )


def _build_pos_receipt_pdf(receipt: dict, sale: dict, items: list, language: str = "en-IN") -> bytes:
    items_for_pdf = [
        {
            "name": it.get("product_name_snapshot") or "Item",
            "variant": it.get("variant_name_snapshot") or "",
            "quantity": it.get("quantity", 1),
            "unit_price": it.get("unit_price", 0),
            "line_total": it.get("line_total", 0),
        }
        for it in items
    ]
    summary = [("Subtotal", f"Rs. {float(sale.get('subtotal') or 0):.2f}")]
    if float(sale.get("discount_amount") or 0) > 0:
        summary.append(("Discount", f"-Rs. {float(sale['discount_amount']):.2f}"))
    summary.append(("Grand Total", f"Rs. {float(sale.get('total_amount') or 0):.2f}"))
    return render_document_pdf(
        title="Counter Sale Receipt",
        business_name=receipt.get("business_name_snapshot") or "Sri Sai Balaji Kirana and General Stores",
        business_address=receipt.get("business_address_snapshot") or "Medak, Telangana - 502110, India",
        business_contact=receipt.get("business_contact_snapshot") or "",
        gstin=receipt.get("gstin_snapshot") or "",
        doc_number=receipt["receipt_number"],
        doc_date=str(receipt.get("created_at") or sale.get("created_at") or ""),
        reference_label="Sale Reference",
        reference_value=sale.get("sale_reference") or str(sale["id"]),
        customer_lines=[f"Customer: {sale.get('customer_name') or 'Walk-in Customer'}"],
        meta_lines=[("Payment Method", str(sale.get("payment_method") or "CASH"))],
        items=items_for_pdf,
        summary_lines=summary,
        footer_text=receipt.get("footer_snapshot") or "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.",
        language=language,
    )


class InvoiceConfigUpdateInput(BaseModel):
    invoice_business_name: Optional[str] = Field(default=None, max_length=200)
    invoice_legal_name: Optional[str] = Field(default=None, max_length=200)
    invoice_address: Optional[str] = Field(default=None, max_length=400)
    invoice_state: Optional[str] = Field(default=None, max_length=100)
    invoice_state_code: Optional[str] = Field(default=None, max_length=10)
    invoice_contact: Optional[str] = Field(default=None, max_length=120)
    invoice_gstin: Optional[str] = Field(default=None, max_length=32)
    invoice_tax_enabled: Optional[bool] = None
    invoice_prefix: Optional[str] = Field(default=None, min_length=1, max_length=24)
    invoice_fy_format: Optional[Literal["YYYY-YY", "YYYY"]] = None
    invoice_footer: Optional[str] = Field(default=None, max_length=400)
    invoice_terms: Optional[str] = Field(default=None, max_length=600)


@app.get("/api/invoices")
def list_my_invoices(user=Depends(get_current_user)):
    rows = fetch_all("""
        SELECT i.*, o.order_number, o.total, o.payment_method, o.payment_status, o.order_status, o.fulfillment_type
        FROM invoices i
        JOIN orders o ON o.id = i.order_id
        WHERE o.user_id = ?
        ORDER BY i.id DESC
    """, (user["id"],))
    return {"status": "success", "invoices": rows}


@app.get("/api/invoices/{invoice_id}")
def get_my_invoice_by_id(invoice_id: int, user=Depends(get_current_user)):
    inv = fetch_one("""
        SELECT i.* FROM invoices i
        JOIN orders o ON o.id = i.order_id
        WHERE i.id = ? AND o.user_id = ?
    """, (invoice_id, user["id"]))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"status": "success", **_format_invoice_payload(inv, order_details(inv["order_id"]))}


@app.get("/api/invoices/{invoice_id}/pdf")
def download_my_invoice_pdf(invoice_id: int, user=Depends(get_current_user)):
    inv = fetch_one("""
        SELECT i.* FROM invoices i
        JOIN orders o ON o.id = i.order_id
        WHERE i.id = ? AND o.user_id = ?
    """, (invoice_id, user["id"]))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    pdf_bytes = _build_order_invoice_pdf(inv, order_details(inv["order_id"]))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
    )


@app.get("/api/orders/{order_id}/invoice/pdf")
def download_my_order_invoice_pdf(order_id: int, request: Request, user=Depends(get_current_user)):
    get_owned_order(order_id, user)
    inv = fetch_one("SELECT * FROM invoices WHERE order_id=?", (order_id,))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    lang = i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), user.get("preferred_language"))
    pdf_bytes = _build_order_invoice_pdf(inv, order_details(order_id), language=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
    )


@app.get("/api/receipts")
def list_my_receipts(user=Depends(get_current_user)):
    rows = fetch_all("""
        SELECT r.*, o.order_number
        FROM payment_receipts r
        LEFT JOIN orders o ON o.id = r.order_id
        WHERE r.user_id = ?
        ORDER BY r.id DESC
    """, (user["id"],))
    return {"status": "success", "receipts": rows}


@app.get("/api/receipts/{receipt_id}")
def get_my_receipt(receipt_id: int, user=Depends(get_current_user)):
    row = fetch_one("""
        SELECT r.*, o.order_number
        FROM payment_receipts r
        LEFT JOIN orders o ON o.id = r.order_id
        WHERE r.id = ? AND r.user_id = ?
    """, (receipt_id, user["id"]))
    if row is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return {"status": "success", "receipt": row}


@app.get("/api/receipts/{receipt_id}/pdf")
def download_my_receipt_pdf(receipt_id: int, request: Request, user=Depends(get_current_user)):
    row = fetch_one("SELECT * FROM payment_receipts WHERE id=? AND user_id=?", (receipt_id, user["id"]))
    if row is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    order_row = fetch_one("SELECT id, order_number FROM orders WHERE id=?", (row["order_id"],)) if row.get("order_id") else None
    lang = i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), user.get("preferred_language"))
    pdf_bytes = _build_payment_receipt_pdf(row, order_row, language=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{row["receipt_number"]}.pdf"'},
    )


@app.get("/api/admin/invoices/config")
def admin_get_invoice_config(admin=Depends(require_any_permission("invoices.view", "invoices.manage_config", "settings.view"))):
    return {"status": "success", "config": _get_invoice_settings_dict()}


@app.put("/api/admin/invoices/config")
def admin_update_invoice_config(data: InvoiceConfigUpdateInput, admin=Depends(require_permission("invoices.manage_config"))):
    payload = data.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No invoice configuration fields provided")
    if "invoice_gstin" in payload:
        gst = payload["invoice_gstin"].strip().upper()
        if gst and (len(gst) != 15 or not gst.isalnum()):
            raise HTTPException(status_code=422, detail="GSTIN must be 15 alphanumeric characters or empty")
        payload["invoice_gstin"] = gst
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for k, v in payload.items():
            val_str = "true" if v is True else ("false" if v is False else str(v).strip())
            stype = "boolean" if isinstance(v, bool) else "string"
            conn.execute("""
                INSERT INTO store_settings(setting_key, setting_value, setting_type, is_public, updated_by, updated_at)
                VALUES(?, ?, ?, 0, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_by = excluded.updated_by,
                    updated_at = CURRENT_TIMESTAMP
            """, (k, val_str, stype, admin["id"]))
        conn.commit()
    return {"status": "success", "config": _get_invoice_settings_dict()}


@app.get("/api/admin/invoices/{invoice_id}")
def admin_get_invoice_by_id(invoice_id: int, admin=Depends(require_any_permission("invoices.view", "orders.view_details", "payments.view"))):
    inv = fetch_one("SELECT * FROM invoices WHERE id=?", (invoice_id,))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"status": "success", **_format_invoice_payload(inv, order_details(inv["order_id"]))}


@app.get("/api/admin/invoices/{invoice_id}/pdf")
def admin_download_invoice_pdf(invoice_id: int, request: Request, admin=Depends(require_any_permission("invoices.download", "orders.view_details", "payments.view"))):
    inv = fetch_one("SELECT * FROM invoices WHERE id=?", (invoice_id,))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    lang = i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), admin.get("preferred_language"))
    pdf_bytes = _build_order_invoice_pdf(inv, order_details(inv["order_id"]), language=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
    )


@app.get("/api/admin/orders/{order_id}/invoice/pdf")
def admin_download_order_invoice_pdf(order_id: int, request: Request, admin=Depends(require_any_permission("invoices.download", "orders.view_details", "payments.view"))):
    inv = fetch_one("SELECT * FROM invoices WHERE order_id=?", (order_id,))
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    lang = i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), admin.get("preferred_language"))
    pdf_bytes = _build_order_invoice_pdf(inv, order_details(order_id), language=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv["invoice_number"]}.pdf"'},
    )


@app.get("/api/admin/payment-receipts")
def admin_list_payment_receipts(
    receipt_type: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin=Depends(require_any_permission("receipts.view", "payments.view")),
):
    clauses = ["1=1"]
    params: list = []
    if receipt_type and receipt_type.strip():
        clauses.append("r.receipt_type = ?")
        params.append(receipt_type.strip())
    if search and search.strip():
        q = f"%{search.strip()}%"
        ord_col = "COALESCE(o.order_number,'')"
        clauses.append(f"({_ilike('r.receipt_number')} OR {_ilike('r.provider_reference')} OR {_ilike(ord_col)})")
        params.extend([q, q, q])
    rows = fetch_all(f"""
        SELECT r.*, o.order_number, u.name AS customer_name
        FROM payment_receipts r
        LEFT JOIN orders o ON o.id = r.order_id
        LEFT JOIN users u ON u.id = r.user_id
        WHERE {' AND '.join(clauses)}
        ORDER BY r.id DESC
        LIMIT ? OFFSET ?
    """, tuple(params + [limit, offset]))
    return {"status": "success", "receipts": rows}


@app.get("/api/admin/payment-receipts/{receipt_id}/pdf")
def admin_download_payment_receipt_pdf(receipt_id: int, request: Request, admin=Depends(require_any_permission("receipts.download", "payments.view"))):
    row = fetch_one("SELECT * FROM payment_receipts WHERE id=?", (receipt_id,))
    if row is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    order_row = fetch_one("SELECT id, order_number FROM orders WHERE id=?", (row["order_id"],)) if row.get("order_id") else None
    lang = i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), admin.get("preferred_language"))
    pdf_bytes = _build_payment_receipt_pdf(row, order_row, language=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{row["receipt_number"]}.pdf"'},
    )


@app.get("/api/admin/inventory/in-store-sales/{sale_id}/receipt/pdf")
def admin_download_pos_receipt_pdf(sale_id: int, request: Request, admin=Depends(require_any_permission("pos.view_history", "receipts.download"))):
    sale = fetch_one("SELECT * FROM in_store_sales WHERE id=?", (sale_id,))
    if sale is None:
        raise HTTPException(status_code=404, detail="POS sale not found")
    items = fetch_all("SELECT * FROM in_store_sale_items WHERE sale_id=? ORDER BY id", (sale_id,))
    receipt = fetch_one("SELECT * FROM pos_receipts WHERE in_store_sale_id=?", (sale_id,))
    if receipt is None:
        receipt = {
            "in_store_sale_id": sale_id,
            "receipt_number": f"RCP-{sale_id:06d}",
            "business_name_snapshot": "Sri Sai Balaji Kirana and General Stores",
            "business_address_snapshot": "Medak, Telangana - 502110, India",
            "business_contact_snapshot": "",
            "gstin_snapshot": "",
            "footer_snapshot": "Thank you for shopping with Sri Sai Balaji Kirana and General Stores.",
            "created_at": sale["created_at"],
        }
    pdf_bytes = _build_pos_receipt_pdf(
        receipt,
        sale,
        items,
        language=i18n.resolve_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"), admin.get("preferred_language")),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{receipt["receipt_number"]}.pdf"'},
    )
