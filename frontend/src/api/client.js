const RAW_API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

function resolveApiBaseUrl() {
  if (import.meta.env.PROD) {
    const trimmed = typeof RAW_API_BASE_URL === "string" ? RAW_API_BASE_URL.trim().replace(/\/+$/, "") : "";
    if (!trimmed) {
      throw new Error("VITE_API_BASE_URL must be configured for production builds.");
    }
    let parsed;
    try {
      parsed = new URL(trimmed);
    } catch {
      throw new Error("VITE_API_BASE_URL is invalid.");
    }
    const host = parsed.hostname.toLowerCase();
    if (
      parsed.protocol !== "https:" ||
      host === "localhost" ||
      host === "127.0.0.1" ||
      host === "0.0.0.0" ||
      host === "::1" ||
      host === "[::1]"
    ) {
      throw new Error("Production VITE_API_BASE_URL must be a non-localhost HTTPS URL.");
    }
    return trimmed;
  }

  const devUrl =
    typeof RAW_API_BASE_URL === "string" && RAW_API_BASE_URL.trim()
      ? RAW_API_BASE_URL.trim()
      : "http://127.0.0.1:8000";
  return devUrl.replace(/\/+$/, "");
}

const API_BASE_URL = resolveApiBaseUrl();
const TOKEN_STORAGE_KEY = "shopease_access_token";

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota/privacy-mode errors
  }
}

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export async function apiRequest(path, { method = "GET", body = null, auth = true } = {}) {
  const headers = {};
  try {
    const lang = localStorage.getItem("shopease_language");
    headers["X-Language"] = lang === "en-IN" ? "en-IN" : "te-IN";
  } catch {
    headers["X-Language"] = "te-IN";
  }
  if (body !== null) {
    headers["Content-Type"] = "application/json";
  }
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body !== null ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Unable to reach the Sri Sai Balaji store server. Please check that it is running.", 0);
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const detail = (data && (data.detail || data.message)) || `Request failed (${response.status})`;
    if (response.status === 401 && auth && unauthorizedHandler) {
      unauthorizedHandler(detail);
    }
    throw new ApiError(detail, response.status, data);
  }

  return data;
}

export async function downloadAuthenticatedPdf(path, fallbackFilename = "document.pdf") {
  const token = getStoredToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  try {
    const lang = localStorage.getItem("shopease_language");
    headers["X-Language"] = lang === "en-IN" ? "en-IN" : "te-IN";
  } catch {
    headers["X-Language"] = "te-IN";
  }
  const response = await fetch(`${API_BASE_URL}${path}`, { method: "GET", headers });
  if (!response.ok) {
    let detail = `Failed to download PDF (${response.status})`;
    try {
      const errData = await response.json();
      detail = errData.detail || errData.message || detail;
    } catch {
      // ignore non-json error body
    }
    if (response.status === 401 && unauthorizedHandler) {
      unauthorizedHandler(detail);
    }
    throw new ApiError(detail, response.status);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
