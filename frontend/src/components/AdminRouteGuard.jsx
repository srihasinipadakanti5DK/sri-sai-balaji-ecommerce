import { useEffect } from "react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../i18n/LanguageContext";

export default function AdminRouteGuard({ children, navigate, currentPath }) {
  const { user, loading, logout } = useAuth();
  const { t } = useLanguage();

  useEffect(() => {
    if (!loading && !user) {
      navigate("/login", { replace: true, redirectTo: currentPath });
    }
  }, [loading, user, navigate, currentPath]);

  if (loading) {
    return (
      <div className="guard-shell">
        <div className="state-box">{t("admin:verifyingAdmin")}</div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  if (user.role !== "admin" && user.role !== "staff") {
    return (
      <div className="guard-shell">
        <div className="auth-card">
          <h1>{t("admin:adminAccessRequired")}</h1>
          <p className="muted-text">
            Signed in as <strong>{user.email}</strong> ({user.role}). {t("admin:accessDenied")}
          </p>
          <div className="guard-actions">
            <button type="button" className="btn btn-primary" onClick={() => navigate("/")}>
              {t("admin:goToStorefront")}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              {t("admin:signInAsAdmin")}
            </button>
          </div>
        </div>
      </div>
    );
  }

  return children;
}
