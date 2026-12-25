import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import {
  SESSION_EXPIRED_EVENT,
  apiRequest,
  clearSessionState,
  fetchCurrentUser,
  hasActiveSessionCookie,
  recordSessionExpiry,
} from "../lib/api";
import { queryClient } from "../lib/queryClient";
import type { TokenResponse, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string, rememberMe?: boolean) => Promise<void>;
  register: (data: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const expiredToastShownRef = useRef(false);

  const refreshUser = useCallback(async () => {
    const me = await fetchCurrentUser();
    expiredToastShownRef.current = false;
    setUser(me);
  }, []);

  useEffect(() => {
    const onExpired = () => {
      clearSessionState();
      queryClient.clear();
      setUser((prev) => {
        if (prev && !expiredToastShownRef.current) {
          expiredToastShownRef.current = true;
          toast.error("Your session expired. Sign in again to continue.");
        }
        return null;
      });
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, []);

  useEffect(() => {
    if (!hasActiveSessionCookie()) {
      setLoading(false);
      return;
    }
    const ctrl = new AbortController();
    fetchCurrentUser(ctrl.signal)
      .then(setUser)
      .catch(() => {
        if (!ctrl.signal.aborted) {
          clearSessionState();
          setUser(null);
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, []);

  const login = useCallback(async (email: string, password: string, rememberMe = false) => {
    const tokens = await apiRequest<TokenResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password, remember_me: rememberMe }),
      },
      false,
    );
    queryClient.clear();
    if (typeof tokens.expires_in === "number") {
      recordSessionExpiry(tokens.expires_in);
    }
    setUser(await fetchCurrentUser());
  }, []);

  const register = useCallback(
    async (data: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
    }) => {
      await apiRequest<TokenResponse>(
        "/auth/register",
        { method: "POST", body: JSON.stringify({ ...data, auto_login: false }) },
        false,
      );
      clearSessionState();
      queryClient.clear();
      setUser(null);
    },
    [],
  );

  const logout = useCallback(async () => {
    await apiRequest("/auth/logout", {
      method: "POST",
      body: "{}",
    }).catch(() => undefined);
    clearSessionState();
    queryClient.clear();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshUser }),
    [user, loading, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
