import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  DEFAULT_LANGUAGE,
  LANGUAGE_STORAGE_KEY,
  formatCurrencyINR,
  formatDateTimeIST,
  formatNumberIN,
  localizedValue,
  normalizeLanguage,
  translate,
} from "./index";

const LanguageContext = createContext(null);

function _readInitialLanguage() {
  try {
    const saved = localStorage.getItem(LANGUAGE_STORAGE_KEY);
    if (saved) return normalizeLanguage(saved);
  } catch {
    // Ignore storage errors
  }
  return DEFAULT_LANGUAGE;
}

export function LanguageProvider({ children }) {
  const [language, setLanguageState] = useState(_readInitialLanguage);

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = "ltr";
    try {
      localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
    } catch {
      // Ignore storage errors
    }
  }, [language]);

  const setLanguage = useCallback((nextLang) => {
    setLanguageState(normalizeLanguage(nextLang));
  }, []);

  const t = useCallback(
    (key, vars = {}) => translate(language, key, vars),
    [language]
  );

  const formatCurrency = useCallback(
    (amount) => formatCurrencyINR(amount, language),
    [language]
  );

  const formatNumber = useCallback(
    (value) => formatNumberIN(value, language),
    [language]
  );

  const formatDateTime = useCallback(
    (value, options = {}) => formatDateTimeIST(value, language, options),
    [language]
  );

  const lv = useCallback(
    (item, field) => localizedValue(item, field, language),
    [language]
  );

  return (
    <LanguageContext.Provider
      value={{
        language,
        setLanguage,
        t,
        lv,
        formatCurrency,
        formatNumber,
        formatDateTime,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error("useLanguage must be used inside LanguageProvider");
  }
  return ctx;
}
