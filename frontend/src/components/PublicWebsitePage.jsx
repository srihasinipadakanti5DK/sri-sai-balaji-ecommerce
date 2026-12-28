import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";
import LanguageSwitcher from "./LanguageSwitcher";

export default function PublicWebsitePage({ slug, navigate }) {
  const { t, lv } = useLanguage();
  const [page, setPage] = useState(null);
  const [faqs, setFaqs] = useState([]);
  const [storeSettings, setStoreSettings] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        if (slug === "faq") {
          const res = await apiRequest("/api/store/faqs", { auth: false });
          if (active) setFaqs(res.faqs || []);
        } else {
          const [pageRes, cfgRes] = await Promise.all([
            apiRequest(`/api/store/pages/${slug}`, { auth: false }),
            slug === "contact" ? apiRequest("/api/store/settings/public", { auth: false }) : Promise.resolve(null),
          ]);
          if (active) {
            setPage(pageRes.page || null);
            if (cfgRes) setStoreSettings(cfgRes.settings || null);
          }
        }
      } catch (err) {
        if (active) setError(err.message || "This page is currently unavailable.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [slug]);

  return (
    <div className="store-shell">
      <header className="store-header">
        <div className="store-brand" onClick={() => navigate("/")} style={{ cursor: "pointer" }}>
          <div className="brand-badge" aria-hidden="true">SB</div>
          <div>
            <strong>{t("common.storeName")}</strong>
            <span className="store-sub">{t("common.storeLocation")}</span>
          </div>
        </div>
        <div className="store-actions">
          <LanguageSwitcher compact />
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>{t("common.home")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/about")}>{t("storefront.aboutUs")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/faq")}>{t("storefront.faq")}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/contact")}>{t("storefront.contactUs")}</button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/support")}>{t("common.support")}</button>
        </div>
      </header>

      <main className="store-main" style={{ maxWidth: 880, margin: "0 auto" }}>
        {loading ? (
          <p className="muted-text">{t("common.loading")}</p>
        ) : error ? (
          <section className="panel">
            <div className="alert-banner alert-error" role="alert">{error}</div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/")}>{t("auth.backToStore")}</button>
          </section>
        ) : slug === "faq" ? (
          <section className="panel">
            <h1 style={{ marginTop: 0 }}>{t("storefront.faq")}</h1>
            {faqs.length === 0 ? (
              <p className="muted-text">{t("common.loading")}</p>
            ) : (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                {faqs.map((f) => (
                  <details key={f.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "0.75rem 1rem" }}>
                    <summary style={{ cursor: "pointer", fontWeight: 600 }}>{lv(f, "question")}</summary>
                    <p style={{ margin: "0.5rem 0 0", whiteSpace: "pre-line", color: "#334155" }}>{lv(f, "answer")}</p>
                  </details>
                ))}
              </div>
            )}
          </section>
        ) : (
          <section className="panel">
            <h1 style={{ marginTop: 0 }}>{lv(page, "title")}</h1>
            <div style={{ whiteSpace: "pre-line", lineHeight: 1.6, color: "#334155" }}>
              {lv(page, "content")}
            </div>

            {slug === "contact" && storeSettings && (
              <div style={{ marginTop: "1.25rem", padding: "1rem", background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0", display: "grid", gap: "0.45rem" }}>
                <strong>{storeSettings.business_name}</strong>
                <div>Address: {storeSettings.address}, {storeSettings.city}, {storeSettings.state} – {storeSettings.postal_code}</div>
                {storeSettings.contact_phone && <div>Phone: {storeSettings.contact_phone}</div>}
                {storeSettings.support_email && <div>Email: {storeSettings.support_email}</div>}
                {storeSettings.website_url && (
                  <div>
                    Website: <a href={storeSettings.website_url} target="_blank" rel="noreferrer">{storeSettings.website_url}</a>
                  </div>
                )}
                <div style={{ marginTop: "0.4rem" }}>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/support")}>
                    Open Customer Support Desk
                  </button>
                </div>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
