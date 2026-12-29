import React, { useEffect, useState } from "react";
import { loginUser, signupUser } from "../services/api";

export default function AuthModal({
  isOpen,
  initialMode = "login",
  standalone = false,
  onAuthSuccess,
  onClose,
}) {
  const [mode, setMode] = useState(initialMode);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isOpen) return undefined;
    setMode(initialMode);
    setError("");
    const prevOverflow = document.body.style.overflow;
    if (!standalone) {
      document.body.style.overflow = "hidden";
    }
    function onKeyDown(e) {
      if (e.key === "Escape" && !standalone && !loading && onClose) {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen, initialMode, standalone, loading, onClose]);

  if (!isOpen) return null;

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    const cleanEmail = email.trim();
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (mode === "signup" && fullName.trim().length < 2) {
      setError("Full name must be at least 2 characters.");
      return;
    }
    if (password.length < (mode === "signup" ? 8 : 1)) {
      setError(
        mode === "signup"
          ? "Password must be at least 8 characters."
          : "Please enter your password."
      );
      return;
    }

    setLoading(true);
    try {
      const res =
        mode === "signup"
          ? await signupUser({
              full_name: fullName.trim(),
              email: cleanEmail,
              password,
            })
          : await loginUser({ email: cleanEmail, password });

      if (onAuthSuccess) {
        onAuthSuccess(res.user);
      }
    } catch (err) {
      setError(err.message || "Authentication failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      className={
        standalone ? "auth-gateway-screen" : "wander-modal-backdrop"
      }
      role="presentation"
      onClick={(e) => {
        if (!standalone && e.target === e.currentTarget && !loading && onClose) {
          onClose();
        }
      }}
    >
      <div
        className={`wander-modal-card auth-modal-card ${
          standalone ? "is-standalone-gate" : ""
        }`}
        role="dialog"
        aria-modal={!standalone}
        aria-labelledby="auth-modal-title"
      >
        {!standalone && onClose && (
          <button
            type="button"
            className="wander-modal-close"
            onClick={onClose}
            disabled={loading}
            aria-label="Close authentication modal"
          >
            ×
          </button>
        )}

        <div className="wander-modal-header">
          <span className="wander-modal-eyebrow">WANDER-AI Account</span>
          <h2 id="auth-modal-title">
            {mode === "signup"
              ? "Create your WANDER-AI account"
              : "Welcome back to WANDER-AI"}
          </h2>
          <p>
            {mode === "signup"
              ? "Save your preferred starting location and personal travel discoveries."
              : "Sign in to restore your saved starting location and personalized routes."}
          </p>
        </div>

        <div className="auth-mode-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`auth-mode-tab ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            Log In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "signup"}
            className={`auth-mode-tab ${mode === "signup" ? "active" : ""}`}
            onClick={() => {
              setMode("signup");
              setError("");
            }}
          >
            Sign Up
          </button>
        </div>

        <form className="wander-modal-form" onSubmit={handleSubmit} noValidate>
          {mode === "signup" && (
            <div className="wander-field">
              <label htmlFor="authFullName">Full name</label>
              <input
                id="authFullName"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Aditi Kulkarni"
                autoComplete="name"
                disabled={loading}
              />
            </div>
          )}

          <div className="wander-field">
            <label htmlFor="authEmail">Email address</label>
            <input
              id="authEmail"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              disabled={loading}
            />
          </div>

          <div className="wander-field">
            <label htmlFor="authPassword">
              Password{mode === "signup" ? " (min 8 characters)" : ""}
            </label>
            <div className="auth-password-row">
              <input
                id="authPassword"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={
                  mode === "signup" ? "Create a strong password" : "Enter your password"
                }
                autoComplete={mode === "signup" ? "new-password" : "current-password"}
                disabled={loading}
              />
              <button
                type="button"
                className="btn-outline-subtle"
                onClick={() => setShowPassword((prev) => !prev)}
                tabIndex={-1}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          {error && (
            <div className="wander-modal-error" role="alert">
              {error}
            </div>
          )}

          <div className="wander-modal-actions">
            <button
              type="submit"
              className="wander-btn-midnight full-width"
              disabled={loading}
            >
              {loading
                ? mode === "signup"
                  ? "Creating Account..."
                  : "Signing In..."
                : mode === "signup"
                ? "Create Account"
                : "Sign In"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
