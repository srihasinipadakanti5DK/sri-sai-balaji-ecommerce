"""Backend i18n utilities and localized message catalog (te-IN and en-IN)."""
from __future__ import annotations

from typing import Optional
import unicodedata

SUPPORTED_LANGUAGES = ("te-IN", "en-IN")
DEFAULT_API_LANGUAGE = "en-IN"  # preserves backward compatibility for callers omitting X-Language


def normalize_language(raw: Optional[str], *, default: str = DEFAULT_API_LANGUAGE) -> str:
    val = (raw or "").strip().lower()
    if val.startswith("te"):
        return "te-IN"
    if val.startswith("en"):
        return "en-IN"
    return default


def resolve_request_language(
    x_language: Optional[str] = None,
    accept_language: Optional[str] = None,
    user_preferred: Optional[str] = None,
) -> str:
    if x_language and x_language.strip():
        return normalize_language(x_language, default=DEFAULT_API_LANGUAGE)
    if accept_language and accept_language.strip():
        first = accept_language.split(",")[0].split(";")[0].strip()
        if first.lower().startswith(("te", "en")):
            return normalize_language(first, default=DEFAULT_API_LANGUAGE)
    if user_preferred and user_preferred.strip():
        return normalize_language(user_preferred, default=DEFAULT_API_LANGUAGE)
    return DEFAULT_API_LANGUAGE


def normalize_search_text(text: Optional[str]) -> str:
    return unicodedata.normalize("NFC", (text or "").strip())


_MESSAGES = {
    "auth.invalid_credentials": {
        "en-IN": "Invalid email or password",
        "te-IN": "చెల్లని ఇమెయిల్ లేదా పాస్‌వర్డ్",
    },
    "auth.account_inactive": {
        "en-IN": "Account is deactivated. Please contact store support.",
        "te-IN": "మీ ఖాతా నిలిపివేయబడింది. దయచేసి స్టోర్ సపోర్ట్‌ను సంప్రదించండి.",
    },
    "auth.email_exists": {
        "en-IN": "Email already registered",
        "te-IN": "ఈ ఇమెయిల్ ఇప్పటికే నమోదై ఉంది",
    },
    "auth.unauthorized": {
        "en-IN": "Authentication required",
        "te-IN": "దయచేసి లాగిన్ చేయండి",
    },
    "auth.forbidden": {
        "en-IN": "You do not have permission to perform this action",
        "te-IN": "ఈ చర్య చేయడానికి మీకు అనుమతి లేదు",
    },
    "profile.invalid_language": {
        "en-IN": "Unsupported language. Choose te-IN or en-IN.",
        "te-IN": "మద్దతు లేని భాష. te-IN లేదా en-IN ఎంచుకోండి.",
    },
    "profile.updated": {
        "en-IN": "Profile updated",
        "te-IN": "ప్రొఫైల్ నవీకరించబడింది",
    },
    "cart.empty": {
        "en-IN": "Cart is empty",
        "te-IN": "కార్ట్ ఖాళీగా ఉంది",
    },
    "cart.out_of_stock": {
        "en-IN": "Requested quantity exceeds available stock",
        "te-IN": "కోరిన పరిమాణం అందుబాటులో ఉన్న స్టాక్ కంటే ఎక్కువగా ఉంది",
    },
    "delivery.not_serviceable": {
        "en-IN": "Delivery is not available for the selected area or PIN code",
        "te-IN": "ఎంచుకున్న ప్రాంతం లేదా పిన్ కోడ్‌కు డెలివరీ అందుబాటులో లేదు",
    },
    "order.not_found": {
        "en-IN": "Order not found",
        "te-IN": "ఆర్డర్ కనుగొనబడలేదు",
    },
    "order.cancelled": {
        "en-IN": "Order cancelled successfully",
        "te-IN": "ఆర్డర్ విజయవంతంగా రద్దు చేయబడింది",
    },
    "payment.invalid_signature": {
        "en-IN": "Payment signature verification failed",
        "te-IN": "చెల్లింపు సంతకం నిర్ధారణ విఫలమైంది",
    },
    "product.not_found": {
        "en-IN": "Product not found",
        "te-IN": "ఉత్పత్తి కనుగొనబడలేదు",
    },
}


def t_msg(key: str, language: str = DEFAULT_API_LANGUAGE, fallback: Optional[str] = None) -> str:
    lang = normalize_language(language)
    entry = _MESSAGES.get(key)
    if not entry:
        return fallback or key
    return entry.get(lang) or entry.get("en-IN") or fallback or key
