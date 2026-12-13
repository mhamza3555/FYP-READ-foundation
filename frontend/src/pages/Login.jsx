import ThemeToggle from "../components/ThemeToggle";
import { useState } from "react";

import { Navigate } from "react-router-dom";

import {
  FaUser,
  FaLock,
  FaEye,
  FaEyeSlash,
  FaGraduationCap,
  FaShieldAlt,
  FaSignInAlt,
} from "react-icons/fa";

import { useAuth } from "../context/AuthContext";

import "../styles/Login.css";

function Login() {
  const { user, login, loading } = useAuth();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (loading) {
    return (
      <div className="login-loading">
        Checking your session...
      </div>
    );
  }

  if (user) {
    return <Navigate to="/" replace />;
  }

  async function handleSubmit(event) {
    event.preventDefault();

    setError("");
    setBusy(true);

    try {
      await login(username.trim(), password);
      setPassword("");
    } catch (err) {
      setError(
        err instanceof TypeError
          ? "Unable to connect to the backend."
          : err.message
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <ThemeToggle />
      <div className="login-brand">
        <div className="login-brand-icon">
          <FaGraduationCap />
        </div>

        <h1>READ Foundation</h1>

        <p>
          AI-Driven Training Analytics, Trainer Profiling
          & Recommendation System
        </p>
      </div>

      <div className="login-card">
        <h2>Welcome Back</h2>

        <p className="login-subtitle">
          Sign in to access your training analytics workspace.
        </p>

        <form onSubmit={handleSubmit}>
          <div className="login-field">
            <label htmlFor="username">Username</label>

            <div className="login-input-wrapper">
              <FaUser />

              <input
                id="username"
                type="text"
                placeholder="Enter your username"
                autoComplete="username"
                value={username}
                onChange={(event) =>
                  setUsername(event.target.value)
                }
                maxLength={100}
                disabled={busy}
                required
              />
            </div>
          </div>

          <div className="login-field">
            <label htmlFor="password">Password</label>

            <div className="login-input-wrapper">
              <FaLock />

              <input
                id="password"
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                autoComplete="current-password"
                value={password}
                onChange={(event) =>
                  setPassword(event.target.value)
                }
                maxLength={128}
                disabled={busy}
                required
              />

              <button
                className="login-password-toggle"
                type="button"
                aria-label={
                  showPassword
                    ? "Hide password"
                    : "Show password"
                }
                onClick={() =>
                  setShowPassword(!showPassword)
                }
              >
                {showPassword ? <FaEyeSlash /> : <FaEye />}
              </button>
            </div>
          </div>

          {error && (
            <div className="login-error" role="alert">
              {error}
            </div>
          )}

          <button
            type="submit"
            className="login-submit"
            disabled={busy}
          >
            <FaSignInAlt />

            {busy ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="login-security">
          <FaShieldAlt />

          <span>
            Authorized READ Foundation personnel only
          </span>
        </div>
      </div>

      <footer className="login-footer">
        READ Foundation | Training Analytics System
      </footer>
    </div>
  );
}

export default Login;