import {
  useState,
  useEffect,
} from "react";

import { AuthContext } from "./AuthContext";

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState("");

  const [revision, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function refreshSession(signal) {

      try {
        const response = await fetch("/api/auth/me", {
          credentials: "include",
          cache: "no-store", signal,
        });

        if (response.status === 401) {
          setUser(null);
          return;
        }

        if (!response.ok) {
          throw new Error("Unable to verify login session.");
        }

        const data = await response.json();

        setUser(data);
      } catch {
        if (signal?.aborted) return;
        setUser(null);
        setSessionError(
          "Unable to connect to the authentication server."
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    }
    refreshSession(controller.signal);
    return () => controller.abort();
  }, [revision]);

  async function login(username, password) {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        username,
        password,
      }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : "Login failed."
      );
    }

    setSessionError("");
    setUser(data.user);

    return data.user;
  }

  async function logout() {
    const response = await fetch("/api/auth/logout", {
      method: "POST",
      credentials: "include",
    });

    if (!response.ok) {
      throw new Error("Logout failed. Please try again.");
    }

    setUser(null);
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        sessionError,
        login,
        logout,
        refreshSession: () => { setLoading(true); setSessionError(""); refresh(n => n + 1); },
        isAdmin: user?.role === "admin",
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
