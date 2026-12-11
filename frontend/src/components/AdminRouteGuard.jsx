import { useEffect } from "react";
import { useAuth } from "../context/AuthContext";

export default function AdminRouteGuard({ children, navigate, currentPath }) {
  const { user, loading, logout } = useAuth();

  useEffect(() => {
    if (!loading && !user) {
      navigate("/login", { replace: true, redirectTo: currentPath });
    }
  }, [loading, user, navigate, currentPath]);

  if (loading) {
    return (
      <div className="guard-shell">
        <div className="state-box">Verifying administrator session...</div>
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
          <h1>403 — Administrator Access Required</h1>
          <p className="muted-text">
            Signed in as <strong>{user.email}</strong> ({user.role}). Only authorized store staff
            and administrators can access the Sri Sai Balaji Admin Dashboard.
          </p>
          <div className="guard-actions">
            <button type="button" className="btn btn-primary" onClick={() => navigate("/")}>
              Go to Storefront
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              Sign in as Admin
            </button>
          </div>
        </div>
      </div>
    );
  }

  return children;
}
