import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import * as authApi from "../api/authApi.js";
import { setSlowRequestListener, setUnauthorizedHandler } from "../api/client.js";
import { useFilters } from "./FilterContext.jsx";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const { resetFilters } = useFilters();
  const [user, setUser] = useState(null);
  const [quota, setQuota] = useState(null);
  const [maxUploadSizeMb, setMaxUploadSizeMb] = useState(null);
  const [authStatus, setAuthStatus] = useState("loading"); // loading | authenticated | unauthenticated
  const [sessionNotice, setSessionNotice] = useState("");
  const [wakingServer, setWakingServer] = useState(false);

  const authSeqRef = useRef(0);
  const bootAbortRef = useRef(null);

  const clearLocalSessionState = useCallback(
    (notice = "") => {
      setUser(null);
      setQuota(null);
      setAuthStatus("unauthenticated");
      resetFilters();
      if (notice) {
        setSessionNotice(notice);
      }
    },
    [resetFilters]
  );

  useEffect(() => {
    setSlowRequestListener((isSlow) => setWakingServer(isSlow));
    setUnauthorizedHandler((apiErr) => {
      clearLocalSessionState(
        apiErr?.message || "Your session has expired. Please sign in again."
      );
    });
    return () => {
      setSlowRequestListener(null);
      setUnauthorizedHandler(null);
    };
  }, [clearLocalSessionState]);

  const refreshMe = useCallback(async () => {
    if (bootAbortRef.current) {
      bootAbortRef.current.abort();
    }
    const controller = new AbortController();
    bootAbortRef.current = controller;
    const seq = ++authSeqRef.current;

    try {
      const data = await authApi.fetchMe(controller.signal);
      if (seq !== authSeqRef.current) return null;
      setUser(data.user);
      setQuota(data.quota || null);
      setAuthStatus("authenticated");
      return data;
    } catch (err) {
      if (err?.name === "AbortError" || seq !== authSeqRef.current) {
        return null;
      }
      if (err?.status === 401) {
        clearLocalSessionState("");
      } else {
        setUser(null);
        setQuota(null);
        setAuthStatus("unauthenticated");
      }
      return null;
    }
  }, [clearLocalSessionState]);

  useEffect(() => {
    const healthController = new AbortController();
    authApi
      .fetchHealth(healthController.signal)
      .then((data) => {
        if (typeof data?.max_upload_size_mb === "number" && data.max_upload_size_mb > 0) {
          setMaxUploadSizeMb(data.max_upload_size_mb);
        }
      })
      .catch(() => {
        // Safely fall back to backend-only upload-size enforcement when /health is unreachable
      });

    refreshMe();
    return () => {
      healthController.abort();
      if (bootAbortRef.current) {
        bootAbortRef.current.abort();
      }
    };
  }, [refreshMe]);

  const login = useCallback(
    async ({ email, password }) => {
      const seq = ++authSeqRef.current;
      const res = await authApi.loginUser({ email, password });
      if (seq !== authSeqRef.current) return res;
      setSessionNotice("");
      setUser(res.user);
      setAuthStatus("authenticated");
      // Fetch quota summary immediately after cookie login
      try {
        const me = await authApi.fetchMe();
        if (seq === authSeqRef.current && me) {
          setUser(me.user);
          setQuota(me.quota || null);
        }
      } catch {
        // Keep authenticated user state even if quota hydration is deferred
      }
      return res;
    },
    []
  );

  const register = useCallback(async ({ email, fullName, password }) => {
    const seq = ++authSeqRef.current;
    const res = await authApi.registerUser({ email, fullName, password });
    if (seq !== authSeqRef.current) return res;
    setSessionNotice("");
    setUser(res.user);
    setAuthStatus("authenticated");
    try {
      const me = await authApi.fetchMe();
      if (seq === authSeqRef.current && me) {
        setUser(me.user);
        setQuota(me.quota || null);
      }
    } catch {
      // Non-fatal
    }
    return res;
  }, []);

  const logout = useCallback(async () => {
    authSeqRef.current += 1;
    try {
      await authApi.logoutUser();
    } catch {
      // Clear local state regardless of transient error
    } finally {
      clearLocalSessionState("");
    }
  }, [clearLocalSessionState]);

  const updateDisplayName = useCallback(async (fullName) => {
    const res = await authApi.updateProfile({ fullName });
    setUser(res.user);
    return res;
  }, []);

  const removeAccount = useCallback(
    async (currentPassword) => {
      await authApi.deleteAccount({ currentPassword });
      authSeqRef.current += 1;
      clearLocalSessionState("");
    },
    [clearLocalSessionState]
  );

  const updateQuota = useCallback((nextQuota) => {
    if (nextQuota) {
      setQuota(nextQuota);
    }
  }, []);

  const clearSessionNotice = useCallback(() => {
    setSessionNotice("");
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        quota,
        maxUploadSizeMb,
        authStatus,
        isAuthenticated: authStatus === "authenticated" && Boolean(user),
        sessionNotice,
        wakingServer,
        clearSessionNotice,
        refreshMe,
        login,
        register,
        logout,
        updateDisplayName,
        removeAccount,
        updateQuota,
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
