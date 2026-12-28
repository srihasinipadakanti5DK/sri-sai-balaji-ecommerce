import { useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";

export default function LoginPage({ navigate, redirectTo = "/admin" }) {
  const { login, sessionMessage, clearSessionMessage } = useAuth();
  const { t } = useLanguage();
  const [mode, setMode] = useState("login"); // "login" | "register"
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    clearSessionMessage();
    setSubmitting(true);
    try {
      if (mode === "register") {
        await apiRequest("/api/auth/register", {
          method: "POST",
          auth: false,
          body: {
            name: name.trim(),
            email: email.trim(),
            phone: phone.trim() || null,
            password,
          },
        });
      }
      const loggedInUser = await login(email.trim(), password);
      if (loggedInUser.role === "admin") {
        navigate(redirectTo.startsWith("/admin") ? redirectTo : "/admin");
      } else {
        navigate(redirectTo === "/orders" ? "/orders" : "/");
      }
    } catch (err) {
      setError(err.message || (mode === "register" ? "Unable to register account." : "Unable to sign in."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <h1>{t("common.storeName")}</h1>
            <p className="muted-text">
              {t("common.storeLocation")} · {mode === "register" ? t("auth.createAccount") : t("auth.signIn")}
            </p>
          </div>
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: "0.75rem" }}>
          <LanguageSwitcher compact />
        </div>

        <div className="tab-bar" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`tab-btn ${mode === "login" ? "is-active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            {t("auth.signIn")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={`tab-btn ${mode === "register" ? "is-active" : ""}`}
            onClick={() => {
              setMode("register");
              setError("");
            }}
          >
            {t("auth.createAccount")}
          </button>
        </div>

        {sessionMessage && (
          <div className="alert alert-warning" role="alert">
            {sessionMessage}
          </div>
        )}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="auth-form">
          {mode === "register" && (
            <>
              <label className="field-label" htmlFor="register-name">
                Full Name
              </label>
              <input
                id="register-name"
                type="text"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Enter your full name"
                className="text-input"
              />

              <label className="field-label" htmlFor="register-phone">
                Phone Number (Optional)
              </label>
              <input
                id="register-phone"
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="10-digit mobile number"
                className="text-input"
              />
            </>
          )}

          <label className="field-label" htmlFor="login-email">
            Email address
          </label>
          <input
            id="login-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="text-input"
          />

          <label className="field-label" htmlFor="login-password">
            Password
          </label>
          <input
            id="login-password"
            type="password"
            required
            minLength={6}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "register" ? "Minimum 6 characters" : "Enter your password"}
            className="text-input"
          />

          <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
            {submitting
              ? mode === "register"
                ? "Creating account..."
                : "Signing in..."
              : mode === "register"
              ? "Create Customer Account"
              : "Sign In"}
          </button>
        </form>

        <div className="auth-footer">
          <button
            type="button"
            className="btn-link"
            onClick={() => navigate("/")}
          >
            ← Back to Storefront
          </button>
        </div>
      </div>
    </div>
  );
}
