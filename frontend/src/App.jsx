import { useCallback, useEffect, useState } from "react";
import AdminLayout from "./components/AdminLayout";
import AdminRouteGuard from "./components/AdminRouteGuard";
import CustomerAccountPage from "./components/CustomerAccountPage";
import CustomerNotificationsPage from "./components/CustomerNotificationsPage";
import CustomerOrdersPage from "./components/CustomerOrdersPage";
import CustomerSupportPage from "./components/CustomerSupportPage";
import LoginPage from "./components/LoginPage";
import PublicWebsitePage from "./components/PublicWebsitePage";
import StorefrontHome from "./components/StorefrontHome";
import { AuthProvider } from "./context/AuthContext";
import { LanguageProvider } from "./i18n/LanguageContext";

function AppRouter() {
  const [currentPath, setCurrentPath] = useState(() => window.location.pathname || "/");
  const [loginRedirect, setLoginRedirect] = useState("/admin");

  useEffect(() => {
    function handlePopState() {
      setCurrentPath(window.location.pathname || "/");
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const navigate = useCallback((to, { replace = false, redirectTo = null } = {}) => {
    if (redirectTo) {
      setLoginRedirect(redirectTo);
    }
    if (replace) {
      window.history.replaceState({}, "", to);
    } else {
      window.history.pushState({}, "", to);
    }
    setCurrentPath(to);
  }, []);

  const publicSlugs = new Set([
    "about",
    "contact",
    "faq",
    "delivery-policy",
    "return-policy",
    "cancellation-policy",
    "privacy-policy",
    "terms",
  ]);
  const slugCandidate = currentPath.replace(/^\/+/, "");
  if (publicSlugs.has(slugCandidate)) {
    return <PublicWebsitePage slug={slugCandidate} navigate={navigate} />;
  }

  if (currentPath === "/login") {
    return <LoginPage navigate={navigate} redirectTo={loginRedirect} />;
  }

  if (currentPath === "/account") {
    return <CustomerAccountPage navigate={navigate} />;
  }

  if (currentPath === "/support") {
    return <CustomerSupportPage navigate={navigate} />;
  }

  if (currentPath === "/notifications") {
    return <CustomerNotificationsPage navigate={navigate} />;
  }

  if (currentPath === "/orders" || currentPath.startsWith("/orders/")) {
    return <CustomerOrdersPage navigate={navigate} />;
  }

  if (currentPath === "/admin" || currentPath.startsWith("/admin/")) {
    return (
      <AdminRouteGuard navigate={navigate} currentPath={currentPath}>
        <AdminLayout currentPath={currentPath} navigate={navigate} />
      </AdminRouteGuard>
    );
  }

  return <StorefrontHome navigate={navigate} />;
}

export default function App() {
  return (
    <LanguageProvider>
      <AuthProvider>
        <AppRouter />
      </AuthProvider>
    </LanguageProvider>
  );
}
