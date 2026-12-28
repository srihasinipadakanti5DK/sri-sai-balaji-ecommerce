import { useLanguage } from "../i18n/LanguageContext";

export default function LanguageSwitcher({ compact = false, className = "" }) {
  const { language, setLanguage, t } = useLanguage();

  return (
    <div
      className={`lang-switcher ${compact ? "lang-switcher--compact" : ""} ${className}`.trim()}
      role="group"
      aria-label={t("common.languageSelectorLabel")}
    >
      <button
        type="button"
        className={`lang-btn ${language === "te-IN" ? "active" : ""}`}
        onClick={() => setLanguage("te-IN")}
        aria-pressed={language === "te-IN"}
        lang="te-IN"
      >
        తెలుగు
      </button>
      <button
        type="button"
        className={`lang-btn ${language === "en-IN" ? "active" : ""}`}
        onClick={() => setLanguage("en-IN")}
        aria-pressed={language === "en-IN"}
        lang="en-IN"
      >
        English
      </button>
    </div>
  );
}
