import teCommon from "./locales/te-IN/common.json";
import enCommon from "./locales/en-IN/common.json";
import teAuth from "./locales/te-IN/auth.json";
import enAuth from "./locales/en-IN/auth.json";
import teStorefront from "./locales/te-IN/storefront.json";
import enStorefront from "./locales/en-IN/storefront.json";
import teCart from "./locales/te-IN/cart_checkout.json";
import enCart from "./locales/en-IN/cart_checkout.json";
import teOrders from "./locales/te-IN/orders_account.json";
import enOrders from "./locales/en-IN/orders_account.json";
import teAdmin from "./locales/te-IN/admin.json";
import enAdmin from "./locales/en-IN/admin.json";
import tePos from "./locales/te-IN/pos_inventory.json";
import enPos from "./locales/en-IN/pos_inventory.json";
import teDocs from "./locales/te-IN/documents.json";
import enDocs from "./locales/en-IN/documents.json";

export const SUPPORTED_LANGUAGES = ["te-IN", "en-IN"];
export const DEFAULT_LANGUAGE = "te-IN";
export const FALLBACK_LANGUAGE = "en-IN";
export const LANGUAGE_STORAGE_KEY = "shopease_language";

const RESOURCES = {
  "te-IN": {
    common: teCommon,
    auth: teAuth,
    storefront: teStorefront,
    cart_checkout: teCart,
    orders_account: teOrders,
    admin: teAdmin,
    pos_inventory: tePos,
    documents: teDocs,
  },
  "en-IN": {
    common: enCommon,
    auth: enAuth,
    storefront: enStorefront,
    cart_checkout: enCart,
    orders_account: enOrders,
    admin: enAdmin,
    pos_inventory: enPos,
    documents: enDocs,
  },
};

const _missingKeys = new Set();

export function registerNamespaceResources(lang, namespace, data) {
  if (!RESOURCES[lang]) RESOURCES[lang] = {};
  RESOURCES[lang][namespace] = data;
}

export function getRegisteredResources() {
  return RESOURCES;
}

export function getMissingTranslationKeys() {
  return Array.from(_missingKeys);
}

export function normalizeLanguage(lang) {
  if (!lang || typeof lang !== "string") return DEFAULT_LANGUAGE;
  const low = lang.trim().toLowerCase();
  if (low === "te" || low === "te-in") return "te-IN";
  if (low === "en" || low === "en-in") return "en-IN";
  return DEFAULT_LANGUAGE;
}

function _lookup(obj, keyPath) {
  if (!obj || !keyPath) return undefined;
  const parts = keyPath.split(".");
  let cur = obj;
  for (const part of parts) {
    if (cur && typeof cur === "object" && Object.prototype.hasOwnProperty.call(cur, part)) {
      cur = cur[part];
    } else {
      return undefined;
    }
  }
  return typeof cur === "string" ? cur : undefined;
}

function _interpolate(template, vars = {}) {
  return template.replace(/\{\{\s*([a-zA-Z0-9_]+)\s*\}\}/g, (_, k) => {
    return Object.prototype.hasOwnProperty.call(vars, k) && vars[k] !== undefined && vars[k] !== null
      ? String(vars[k])
      : "";
  });
}

export function translate(language, fullKey, vars = {}) {
  const lang = normalizeLanguage(language);
  const colonIdx = fullKey.indexOf(":");
  const dotIdx = fullKey.indexOf(".");
  const sepIdx = colonIdx > 0 ? colonIdx : dotIdx;
  const ns = sepIdx > 0 ? fullKey.slice(0, sepIdx) : "common";
  const keyPath = sepIdx > 0 ? fullKey.slice(sepIdx + 1) : fullKey;

  let effectivePath = keyPath;
  if (typeof vars.count === "number") {
    const suffix = vars.count === 1 ? "_one" : "_other";
    const pluralCandidate = `${keyPath}${suffix}`;
    if (
      _lookup(RESOURCES[lang]?.[ns], pluralCandidate) !== undefined ||
      _lookup(RESOURCES[FALLBACK_LANGUAGE]?.[ns], pluralCandidate) !== undefined
    ) {
      effectivePath = pluralCandidate;
    }
  }

  let value = _lookup(RESOURCES[lang]?.[ns], effectivePath);
  if (value === undefined && lang !== FALLBACK_LANGUAGE) {
    _missingKeys.add(`${lang}:${fullKey}`);
    value = _lookup(RESOURCES[FALLBACK_LANGUAGE]?.[ns], effectivePath);
  }
  if (value === undefined) {
    _missingKeys.add(`missing:${fullKey}`);
    return typeof vars.defaultValue === "string" ? _interpolate(vars.defaultValue, vars) : keyPath;
  }
  return _interpolate(value, vars);
}

export function localizedValue(item, field, language = DEFAULT_LANGUAGE) {
  if (!item || typeof item !== "object") return "";
  const lang = normalizeLanguage(language);
  if (lang === "te-IN") {
    const teVal = item[`${field}_te`];
    if (typeof teVal === "string" && teVal.trim()) return teVal;
  }
  const enVal = item[field];
  return typeof enVal === "string" ? enVal : enVal ?? "";
}

export function formatCurrencyINR(amount, language = DEFAULT_LANGUAGE) {
  const num = Number(amount ?? 0);
  const safeNum = Number.isFinite(num) ? num : 0;
  try {
    return new Intl.NumberFormat(normalizeLanguage(language), {
      style: "currency",
      currency: "INR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
      numberingSystem: "latn",
    }).format(safeNum);
  } catch {
    return `₹${safeNum.toFixed(2)}`;
  }
}

export function formatNumberIN(value, language = DEFAULT_LANGUAGE) {
  const num = Number(value ?? 0);
  const safeNum = Number.isFinite(num) ? num : 0;
  try {
    return new Intl.NumberFormat(normalizeLanguage(language), {
      numberingSystem: "latn",
    }).format(safeNum);
  } catch {
    return String(safeNum);
  }
}

export function formatDateTimeIST(value, language = DEFAULT_LANGUAGE, options = {}) {
  if (!value) return "";
  const dt = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(dt.getTime())) return String(value);
  try {
    return new Intl.DateTimeFormat(normalizeLanguage(language), {
      timeZone: "Asia/Kolkata",
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      numberingSystem: "latn",
      ...options,
    }).format(dt);
  } catch {
    return dt.toLocaleString();
  }
}
