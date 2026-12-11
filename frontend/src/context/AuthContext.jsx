import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiRequest,
  getStoredToken,
  setStoredToken,
  setUnauthorizedHandler,
} from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(() => Boolean(getStoredToken()));
  const [sessionMessage, setSessionMessage] = useState("");

  const clearSession = useCallback((message = "") => {
    setStoredToken(null);
    setUser(null);
    if (message) {
      setSessionMessage(message);
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler((detail) => {
      clearSession(detail || "Your session has expired. Please sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, [clearSession]);

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    setLoading(true);
    try {
      const res = await apiRequest("/api/users/me");
      setUser(res.user);
      setSessionMessage("");
      return res.user;
    } catch {
      setStoredToken(null);
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = useCallback(async (email, password) => {
    const res = await apiRequest("/api/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    setStoredToken(res.access_token);
    setUser(res.user);
    setSessionMessage("");
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getStoredToken()) {
        await apiRequest("/api/auth/logout", { method: "POST" });
      }
    } catch {
      // Stateless token: always clear local session even if server call fails
    } finally {
      clearSession("");
    }
  }, [clearSession]);

  const hasPermission = useCallback(
    (permKey) => {
      if (!user) return false;
      if (Array.isArray(user.permissions)) {
        return user.permissions.includes(permKey);
      }
      return user.role === "admin";
    },
    [user]
  );

  const hasAnyPermission = useCallback(
    (...permKeys) => {
      if (!user) return false;
      if (!permKeys || permKeys.length === 0) return user.role === "admin" || user.role === "staff";
      if (Array.isArray(user.permissions)) {
        return permKeys.some((k) => user.permissions.includes(k));
      }
      return user.role === "admin";
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        sessionMessage,
        clearSessionMessage: () => setSessionMessage(""),
        login,
        logout,
        refreshUser,
        hasPermission,
        hasAnyPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
