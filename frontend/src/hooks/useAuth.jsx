import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem("medibridge_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("medibridge_token")));

  useEffect(() => {
    const token = localStorage.getItem("medibridge_token");
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((profile) => {
        setUser(profile);
        localStorage.setItem("medibridge_user", JSON.stringify(profile));
      })
      .catch(() => {
        localStorage.removeItem("medibridge_token");
        localStorage.removeItem("medibridge_user");
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (username, password) => {
    const data = await api.login(username, password);
    localStorage.setItem("medibridge_token", data.access_token);
    localStorage.setItem("medibridge_user", JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("medibridge_token");
    localStorage.removeItem("medibridge_user");
    setUser(null);
  }, []);

  const canApproveTransfers =
    user?.role === "ADMIN" || user?.role === "FACILITY_MANAGER";

  const canModifyFacility = useCallback(
    (facilityId) => {
      if (!user) return false;
      if (user.role === "ADMIN") return true;
      return user.facility_id === facilityId;
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{ user, loading, login, logout, canApproveTransfers, canModifyFacility }}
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
