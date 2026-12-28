import json
import logging
import os
import re
import smtplib
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import db_adapter
    from .database import get_connection
except ImportError:
    import db_adapter
    from database import get_connection

logger = logging.getLogger("shopease.notifications")

_VAR_PATTERN = re.compile(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}")
_UNSAFE_HTML_PATTERN = re.compile(
    r"(<\s*/?\s*script|javascript\s*:|on\w+\s*=|<\s*iframe|<\s*svg|<\s*object|<\s*embed)",
    re.IGNORECASE,
)

ALLOWED_TEMPLATE_VARS = {
    "order_number",
    "amount",
    "reason",
    "note",
    "offer_name",
    "offer_summary",
    "points",
    "points_delta",
    "rupee_value",
    "balance",
    "title",
    "message",
    "customer_name",
    "fulfillment_type",
}


def validate_template_text(text: str) -> str:
    """Validate template text against script/HTML injection and malformed variables."""
    if not isinstance(text, str):
        raise ValueError("Template text must be a string")
    if _UNSAFE_HTML_PATTERN.search(text):
        raise ValueError("Template contains unsafe HTML or script content")
    # Remove valid {{var}} tokens and ensure no stray braces remain.
    stripped = _VAR_PATTERN.sub("", text)
    if "{" in stripped or "}" in stripped:
        raise ValueError("Template contains invalid variable syntax; use {{variable_name}}")
    for match in _VAR_PATTERN.finditer(text):
        var_name = match.group(1)
        if var_name not in ALLOWED_TEMPLATE_VARS:
            raise ValueError(f"Unsupported template variable: {var_name}")
    return text


def render_template(template_str: str, variables: Optional[Dict[str, Any]] = None) -> str:
    """Safely render {{var}} placeholders using validated string substitution."""
    vars_dict = variables or {}

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        val = vars_dict.get(key, "")
        return "" if val is None else str(val)

    rendered = _VAR_PATTERN.sub(_replace, template_str)
    # Collapse double spaces left by empty optional variables like {{note}}.
    return re.sub(r"\s{2,}", " ", rendered).strip()


def validate_action_url(url: Optional[str]) -> Optional[str]:
    """Allow only safe internal relative URLs starting with a single '/'."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    if not cleaned.startswith("/") or cleaned.startswith("//"):
        raise ValueError("action_url must be a safe internal path starting with '/'")
    if "\r" in cleaned or "\n" in cleaned or "javascript:" in cleaned.lower():
        raise ValueError("Invalid characters in action_url")
    return cleaned


def mask_recipient(channel: str, recipient: Optional[str]) -> Optional[str]:
    """Mask email/phone for safe audit logging."""
    if not recipient:
        return None
    val = recipient.strip()
    if channel == "email" and "@" in val:
        local, domain = val.split("@", 1)
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"
    if len(val) > 4:
        return ("*" * (len(val) - 4)) + val[-4:]
    return "****"


def get_provider_status() -> Dict[str, Any]:
    """Return provider configuration status without exposing any secrets."""
    smtp_host = bool((os.getenv("SMTP_HOST") or "").strip())
    smtp_from = bool((os.getenv("SMTP_FROM_EMAIL") or "").strip())
    email_configured = smtp_host and smtp_from

    sms_url = bool((os.getenv("SMS_API_URL") or "").strip())
    sms_key = bool((os.getenv("SMS_API_KEY") or "").strip())
    sms_sender = bool((os.getenv("SMS_SENDER_ID") or "").strip())
    sms_dlt = bool((os.getenv("SMS_DLT_ENTITY_ID") or "").strip())
    sms_configured = sms_url and sms_key and sms_sender and sms_dlt

    wa_url = bool((os.getenv("WHATSAPP_API_URL") or "").strip())
    wa_token = bool((os.getenv("WHATSAPP_ACCESS_TOKEN") or "").strip())
    wa_phone_id = bool((os.getenv("WHATSAPP_PHONE_NUMBER_ID") or "").strip())
    wa_configured = wa_url and wa_token and wa_phone_id

    return {
        "in_app": {
            "configured": True,
            "enabled": True,
            "mode": "native",
            "note": "Always active using Sri Sai Balaji database storage.",
        },
        "email": {
            "configured": email_configured,
            "enabled": email_configured,
            "sender_name": os.getenv("SMTP_FROM_NAME", "Sri Sai Balaji Kirana and General Stores"),
            "note": "Configured via SMTP environment variables." if email_configured else "Disabled until SMTP_HOST and SMTP_FROM_EMAIL are configured.",
        },
        "sms": {
            "configured": sms_configured,
            "enabled": sms_configured,
            "provider_name": os.getenv("SMS_PROVIDER_NAME") or None,
            "note": "TRAI/DLT compliant adapter active." if sms_configured else "Disabled until SMS_API_URL, SMS_API_KEY, SMS_SENDER_ID, and SMS_DLT_ENTITY_ID are configured.",
        },
        "whatsapp": {
            "configured": wa_configured,
            "enabled": wa_configured,
            "note": "Official WhatsApp Business Platform adapter active." if wa_configured else "Disabled until WHATSAPP_API_URL, WHATSAPP_ACCESS_TOKEN, and WHATSAPP_PHONE_NUMBER_ID are configured.",
        },
    }


def _send_email(recipient: str, subject: str, body: str, payload: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[str]]:
    if os.getenv("SHOPEASE_DEMO_MODE", "").strip().lower() in ("1", "true", "yes"):
        return False, None, "External notification delivery disabled in academic demonstration mode"
    host = (os.getenv("SMTP_HOST") or "").strip()
    from_email = (os.getenv("SMTP_FROM_EMAIL") or "").strip()
    if not host or not from_email:
        return False, None, "Email provider is not configured"
    if not recipient or "@" not in recipient:
        return False, None, "Customer email address is missing or invalid"
    port = int(os.getenv("SMTP_PORT", "587"))
    username = (os.getenv("SMTP_USERNAME") or "").strip()
    password = os.getenv("SMTP_PASSWORD") or ""
    from_name = os.getenv("SMTP_FROM_NAME", "Sri Sai Balaji Kirana and General Stores")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=10) as server:
        if use_tls:
            server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(msg)
    return True, f"smtp:{host}", None


def _send_sms(recipient: str, subject: str, body: str, payload: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[str]]:
    api_url = (os.getenv("SMS_API_URL") or "").strip()
    api_key = (os.getenv("SMS_API_KEY") or "").strip()
    sender_id = (os.getenv("SMS_SENDER_ID") or "").strip()
    dlt_entity_id = (os.getenv("SMS_DLT_ENTITY_ID") or "").strip()
    if not (api_url and api_key and sender_id and dlt_entity_id):
        return False, None, "SMS provider is not configured (TRAI/DLT credentials missing)"
    if not recipient:
        return False, None, "Customer phone number is missing"
    req_body = json.dumps({
        "to": recipient,
        "sender_id": sender_id,
        "dlt_entity_id": dlt_entity_id,
        "dlt_template_id": payload.get("dlt_template_id") or os.getenv("SMS_DEFAULT_DLT_TEMPLATE_ID"),
        "message": body,
    }).encode("utf-8")
    req = urllib.request.Request(
        api_url,
        data=req_body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp_data = json.loads(resp.read().decode("utf-8") or "{}")
        return True, str(resp_data.get("message_id") or resp_data.get("id") or "sms-sent"), None


def _send_whatsapp(recipient: str, subject: str, body: str, payload: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[str]]:
    if os.getenv("SHOPEASE_DEMO_MODE", "").strip().lower() in ("1", "true", "yes"):
        return False, None, "External notification delivery disabled in academic demonstration mode"
    api_url = (os.getenv("WHATSAPP_API_URL") or "").strip()
    token = (os.getenv("WHATSAPP_ACCESS_TOKEN") or "").strip()
    phone_id = (os.getenv("WHATSAPP_PHONE_NUMBER_ID") or "").strip()
    if not (api_url and token and phone_id):
        return False, None, "WhatsApp Business provider is not configured"
    if not recipient:
        return False, None, "Customer phone number is missing"
    template_name = payload.get("template_key") or "store_update"
    req_body = json.dumps({
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en"},
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{api_url.rstrip('/')}/{phone_id}/messages",
        data=req_body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp_data = json.loads(resp.read().decode("utf-8") or "{}")
        msg_id = None
        if isinstance(resp_data.get("messages"), list) and resp_data["messages"]:
            msg_id = resp_data["messages"][0].get("id")
        return True, str(msg_id or "whatsapp-sent"), None


DEFAULT_ADAPTERS: Dict[str, Callable[[str, str, str, Dict[str, Any]], Tuple[bool, Optional[str], Optional[str]]]] = {
    "email": _send_email,
    "sms": _send_sms,
    "whatsapp": _send_whatsapp,
}


def get_or_create_preferences(conn: Any, user_id: int) -> Dict[str, Any]:
    """Fetch or create safe default notification preferences for a user."""
    conn.execute(
        "INSERT INTO notification_preferences(user_id) VALUES(?) ON CONFLICT (user_id) DO NOTHING",
        (user_id,),
    )
    row = conn.execute("SELECT * FROM notification_preferences WHERE user_id=?", (user_id,)).fetchone()
    return dict(row)


def _should_send_category(prefs: Dict[str, Any], category: str, notification_type: str) -> bool:
    if category == "promotional":
        return bool(prefs.get("promotional_updates_enabled"))
    # Essential transactional notices (order_placed, payment_success, payment_failed, refund_*, order_cancelled)
    # are always delivered in-app; optional preference toggles govern non-essential alerts and external channels.
    if notification_type.startswith("loyalty_"):
        return bool(prefs.get("loyalty_updates_enabled", 1))
    return True


def enqueue_notification(
    conn: Optional[Any],
    *,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    category: str = "transactional",
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
    action_url: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    template_key: Optional[str] = None,
    template_vars: Optional[Dict[str, Any]] = None,
    channels: Optional[List[str]] = None,
    essential: bool = False,
) -> Optional[int]:
    """
    Safely insert an in-app notification and corresponding outbox entries.
    Uses a SAVEPOINT when sharing a caller's connection so notification errors
    never roll back orders, payments, refunds, or inventory changes.
    """
    own_conn = conn is None
    db = get_connection() if own_conn else conn
    sp_name = f"notif_sp_{os.getpid()}"
    try:
        if not own_conn:
            db.execute(f"SAVEPOINT {sp_name}")

        user_row = db.execute(
            "SELECT id, name, email, phone, is_active, COALESCE(preferred_language, 'te-IN') AS preferred_language FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
        if user_row is None or not user_row["is_active"]:
            if not own_conn:
                db.execute(f"RELEASE SAVEPOINT {sp_name}")
            return None

        prefs = get_or_create_preferences(db, user_id)
        if not essential and not _should_send_category(prefs, category, notification_type):
            if not own_conn:
                db.execute(f"RELEASE SAVEPOINT {sp_name}")
            return None

        safe_url = validate_action_url(action_url)

        final_title = title
        final_message = message
        if template_key:
            user_lang = str(user_row["preferred_language"] or "te-IN")
            tpl = None
            if user_lang == "te-IN":
                tpl = db.execute(
                    "SELECT subject, body, is_active FROM notification_template_translations "
                    "WHERE template_key=? AND channel='in_app' AND language='te-IN'",
                    (template_key,),
                ).fetchone()
            if tpl is None:
                tpl = db.execute(
                    "SELECT subject, body, is_active FROM notification_templates WHERE template_key=? AND channel='in_app'",
                    (template_key,)
                ).fetchone()
            if tpl is not None:
                if not tpl["is_active"]:
                    if not own_conn:
                        db.execute(f"RELEASE SAVEPOINT {sp_name}")
                    return None
                vars_payload = dict(template_vars or {})
                vars_payload.setdefault("customer_name", user_row["name"])
                final_title = render_template(tpl["subject"], vars_payload)
                final_message = render_template(tpl["body"], vars_payload)

        if idempotency_key:
            existing = db.execute("SELECT id FROM notifications WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if existing is not None:
                if not own_conn:
                    db.execute(f"RELEASE SAVEPOINT {sp_name}")
                return existing["id"]

        in_app_allowed = essential or bool(prefs.get("in_app_enabled", 1))
        notif_id = None
        if in_app_allowed:
            notif_id = db_adapter.insert_returning_id(db, """
                INSERT INTO notifications(
                    user_id, notification_type, category, title, message,
                    related_entity_type, related_entity_id, action_url, idempotency_key
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, notification_type, category, final_title[:200], final_message[:2000],
                related_entity_type, related_entity_id, safe_url, idempotency_key
            ))

            in_app_key = f"{idempotency_key}:in_app" if idempotency_key else f"notif:{notif_id}:in_app"
            out_id = db_adapter.insert_on_conflict_nothing_returning_id(db, """
                INSERT INTO notification_outbox(
                    notification_id, user_id, channel, category, event_type, recipient,
                    payload, status, attempt_count, max_attempts, sent_at, provider_message_id, idempotency_key
                )
                VALUES(?, ?, 'in_app', ?, ?, ?, ?, 'sent', 1, 1, CURRENT_TIMESTAMP, ?, ?)
                ON CONFLICT DO NOTHING
            """, (
                notif_id, user_id, category, notification_type, f"user:{user_id}",
                json.dumps({"title": final_title[:200], "message": final_message[:2000], "action_url": safe_url}),
                f"in_app:{notif_id}", in_app_key
            ))
            if out_id is not None:
                db.execute("""
                    INSERT INTO notification_delivery_logs(outbox_id, notification_id, channel, provider, result, provider_reference)
                    VALUES(?, ?, 'in_app', 'native', 'sent', ?)
                """, (out_id, notif_id, f"in_app:{notif_id}"))

        requested_channels = channels or ["email", "sms", "whatsapp"]
        for ch in requested_channels:
            if ch not in ("email", "sms", "whatsapp"):
                continue
            if not prefs.get(f"{ch}_enabled"):
                continue
            if category == "promotional" and not prefs.get("promotional_updates_enabled"):
                continue
            raw_recipient = user_row["email"] if ch == "email" else user_row["phone"]
            ext_key = f"{idempotency_key}:{ch}" if idempotency_key else f"notif:{notif_id or 'ext'}:{ch}:{user_id}"
            payload_json = json.dumps({
                "subject": final_title[:200],
                "body": final_message[:2000],
                "template_key": template_key or notification_type,
                "action_url": safe_url,
            })
            db.execute("""
                INSERT INTO notification_outbox(
                    notification_id, user_id, channel, category, event_type, recipient,
                    payload, status, attempt_count, max_attempts, idempotency_key
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, 'pending', 0, 3, ?)
                ON CONFLICT DO NOTHING
            """, (notif_id, user_id, ch, category, notification_type, raw_recipient, payload_json, ext_key))

        if own_conn:
            db.commit()
        else:
            db.execute(f"RELEASE SAVEPOINT {sp_name}")
        return notif_id
    except Exception:
        logger.exception("Notification enqueue failed safely for user_id=%s type=%s", user_id, notification_type)
        if own_conn:
            db.rollback()
        else:
            try:
                db.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                db.execute(f"RELEASE SAVEPOINT {sp_name}")
            except Exception:
                pass
        return None
    finally:
        if own_conn:
            db.close()


def notify_admins(
    conn: Optional[Any],
    *,
    notification_type: str,
    title: str,
    message: str,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
    action_url: Optional[str] = "/admin/orders",
    idempotency_prefix: Optional[str] = None,
):
    """Create in-app notifications for all active admin users."""
    own_conn = conn is None
    db = get_connection() if own_conn else conn
    try:
        admins = db.execute("SELECT id FROM users WHERE role='admin' AND is_active=1").fetchall()
        for adm in admins:
            ikey = f"{idempotency_prefix}:admin:{adm['id']}" if idempotency_prefix else None
            enqueue_notification(
                db,
                user_id=adm["id"],
                notification_type=notification_type,
                title=title,
                message=message,
                category="transactional",
                related_entity_type=related_entity_type,
                related_entity_id=related_entity_id,
                action_url=action_url,
                idempotency_key=ikey,
                channels=[],
                essential=True,
            )
        if own_conn:
            db.commit()
    finally:
        if own_conn:
            db.close()


def process_notification_outbox(
    limit: int = 50,
    adapter_overrides: Optional[Dict[str, Callable]] = None,
) -> Dict[str, Any]:
    """
    Claim and process pending or retryable outbox entries safely.
    Bounded retries with exponential backoff; provider failures never affect business data.
    """
    adapters = {**DEFAULT_ADAPTERS, **(adapter_overrides or {})}
    claimed: List[Dict[str, Any]] = []

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        lock_clause = db_adapter.for_update_clause(getattr(conn, "engine", "sqlite"), skip_locked=True)
        rows = conn.execute(f"""
            SELECT * FROM notification_outbox
            WHERE channel <> 'in_app'
              AND (
                  status = 'pending'
                  OR (
                      status = 'failed'
                      AND attempt_count < max_attempts
                      AND (next_attempt_at IS NULL OR next_attempt_at <= CURRENT_TIMESTAMP)
                  )
              )
            ORDER BY id ASC
            LIMIT ?{lock_clause}
        """, (limit,)).fetchall()
        for r in rows:
            upd = conn.execute("""
                UPDATE notification_outbox
                SET status='processing',
                    attempt_count=attempt_count + 1,
                    last_attempt_at=CURRENT_TIMESTAMP,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND status IN ('pending', 'failed')
            """, (r["id"],))
            if upd.rowcount == 1:
                item = dict(r)
                item["attempt_count"] = int(r["attempt_count"]) + 1
                claimed.append(item)
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception("Error claiming outbox entries")
        raise
    finally:
        conn.close()

    sent_count = 0
    failed_count = 0
    perm_failed_count = 0

    for item in claimed:
        channel = item["channel"]
        adapter = adapters.get(channel)
        payload = {}
        try:
            payload = json.loads(item["payload"] or "{}")
        except Exception:
            payload = {}

        ok = False
        provider_ref = None
        err_msg = None
        if adapter is None:
            err_msg = f"No adapter registered for channel '{channel}'"
        else:
            try:
                ok, provider_ref, err_msg = adapter(
                    item.get("recipient") or "",
                    payload.get("subject") or item["event_type"],
                    payload.get("body") or "",
                    payload,
                )
            except Exception as exc:
                ok = False
                err_msg = str(exc)[:400]

        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if ok:
                sent_count += 1
                conn.execute("""
                    UPDATE notification_outbox
                    SET status='sent',
                        sent_at=CURRENT_TIMESTAMP,
                        provider_message_id=?,
                        last_error=NULL,
                        next_attempt_at=NULL,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (provider_ref, item["id"]))
                conn.execute("""
                    INSERT INTO notification_delivery_logs(
                        outbox_id, notification_id, channel, provider, result, provider_reference
                    )
                    VALUES(?, ?, ?, ?, 'sent', ?)
                """, (item["id"], item.get("notification_id"), channel, channel, provider_ref))
            else:
                exhausted = item["attempt_count"] >= int(item["max_attempts"])
                new_status = "permanently_failed" if exhausted else "failed"
                if exhausted:
                    perm_failed_count += 1
                else:
                    failed_count += 1
                backoff_secs = 60 * (2 ** max(0, item["attempt_count"] - 1))
                next_attempt_at = (
                    None
                    if exhausted
                    else (datetime.now(timezone.utc) + timedelta(seconds=backoff_secs)).strftime("%Y-%m-%d %H:%M:%S")
                )
                conn.execute("""
                    UPDATE notification_outbox
                    SET status=?,
                        last_error=?,
                        next_attempt_at=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (new_status, (err_msg or "Delivery failed")[:400], next_attempt_at, item["id"]))
                conn.execute("""
                    INSERT INTO notification_delivery_logs(
                        outbox_id, notification_id, channel, provider, result, error_detail
                    )
                    VALUES(?, ?, ?, ?, 'failed', ?)
                """, (item["id"], item.get("notification_id"), channel, channel, (err_msg or "Delivery failed")[:400]))
            conn.commit()
        finally:
            conn.close()

    return {
        "claimed": len(claimed),
        "sent": sent_count,
        "failed": failed_count,
        "permanently_failed": perm_failed_count,
    }
