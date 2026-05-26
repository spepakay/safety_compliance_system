"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import API from "@/lib/api";

// ── Forgot Password Modal ────────────────────────────────────────────────────
function ForgotPasswordModal({ onClose }) {
  const [step, setStep] = useState(1); // 1 = enter email, 2 = enter new password
  const [email, setEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleEmailSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await API.post("/api/auth/reset-password", { email, new_password: "__check__" });
    } catch (err) {
      if (err.response?.status === 404) {
        setError("No account found with this email address.");
        setLoading(false);
        return;
      }
      // Any other response means the email exists — proceed to step 2
    }
    setLoading(false);
    setStep(2);
  }

  async function handlePasswordSubmit(e) {
    e.preventDefault();
    setError("");
    if (newPassword.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await API.post("/api/auth/reset-password", { email, new_password: newPassword });
      setStep(3);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to reset password. Try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-modal-overlay" onClick={onClose}>
      <div className="login-modal" onClick={e => e.stopPropagation()}>
        <button className="login-modal-close" onClick={onClose}>×</button>

        {step === 1 && (
          <>
            <h2 className="login-modal-title">Forgot Password</h2>
            <p className="login-modal-subtitle">Enter your registered email address.</p>
            {error && <div className="login-error">{error}</div>}
            <form onSubmit={handleEmailSubmit}>
              <div className="login-modal-field">
                <label htmlFor="fp-email">Email Address</label>
                <input
                  id="fp-email"
                  type="email"
                  placeholder="you@company.com"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  required
                  autoFocus
                />
              </div>
              <button className="login-modal-btn" type="submit" disabled={loading}>
                {loading ? "Checking…" : "Continue"}
              </button>
            </form>
          </>
        )}

        {step === 2 && (
          <>
            <h2 className="login-modal-title">Set New Password</h2>
            <p className="login-modal-subtitle">Choose a new password for <strong>{email}</strong>.</p>
            {error && <div className="login-error">{error}</div>}
            <form onSubmit={handlePasswordSubmit}>
              <div className="login-modal-field">
                <label htmlFor="fp-new-pw">New Password</label>
                <input
                  id="fp-new-pw"
                  type="password"
                  placeholder="••••••••"
                  value={newPassword}
                  onChange={e => setNewPassword(e.target.value)}
                  required
                  autoFocus
                />
              </div>
              <div className="login-modal-field">
                <label htmlFor="fp-confirm-pw">Confirm Password</label>
                <input
                  id="fp-confirm-pw"
                  type="password"
                  placeholder="••••••••"
                  value={confirmPassword}
                  onChange={e => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
              <button className="login-modal-btn" type="submit" disabled={loading}>
                {loading ? "Resetting…" : "Reset Password"}
              </button>
            </form>
          </>
        )}

        {step === 3 && (
          <>
            <h2 className="login-modal-title">Password Reset</h2>
            <div className="login-success">
              Your password has been updated successfully. You can now log in with your new password.
            </div>
            <button className="login-modal-btn" onClick={onClose}>Back to Login</button>
          </>
        )}
      </div>
    </div>
  );
}

// ── Create Account Modal ─────────────────────────────────────────────────────
function CreateAccountModal({ onClose }) {
  const [form, setForm] = useState({ username: "", email: "", password: "", confirmPassword: "", role: "viewer" });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  function update(field, value) {
    setForm(prev => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (form.password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await API.post("/api/auth/register", {
        username: form.username,
        email: form.email,
        password: form.password,
        role: form.role,
      });
      setSuccess(true);
    } catch (err) {
      setError(err.response?.data?.detail || "Registration failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-modal-overlay" onClick={onClose}>
      <div className="login-modal" onClick={e => e.stopPropagation()}>
        <button className="login-modal-close" onClick={onClose}>×</button>

        {!success ? (
          <>
            <h2 className="login-modal-title">Create Account</h2>
            <p className="login-modal-subtitle">Fill in the details below to register.</p>
            {error && <div className="login-error">{error}</div>}
            <form onSubmit={handleSubmit}>
              <div className="login-modal-field">
                <label htmlFor="ca-username">Username</label>
                <input
                  id="ca-username"
                  type="text"
                  placeholder="johndoe"
                  value={form.username}
                  onChange={e => update("username", e.target.value)}
                  required
                  autoFocus
                />
              </div>
              <div className="login-modal-field">
                <label htmlFor="ca-email">Email Address</label>
                <input
                  id="ca-email"
                  type="email"
                  placeholder="you@company.com"
                  value={form.email}
                  onChange={e => update("email", e.target.value)}
                  required
                />
              </div>
              <div className="login-modal-field">
                <label htmlFor="ca-role">Role</label>
                <select id="ca-role" value={form.role} onChange={e => update("role", e.target.value)}>
                  <option value="viewer">Viewer</option>
                  <option value="operator">Operator</option>
                </select>
              </div>
              <div className="login-modal-field">
                <label htmlFor="ca-password">Password</label>
                <input
                  id="ca-password"
                  type="password"
                  placeholder="••••••••"
                  value={form.password}
                  onChange={e => update("password", e.target.value)}
                  required
                />
              </div>
              <div className="login-modal-field">
                <label htmlFor="ca-confirm">Confirm Password</label>
                <input
                  id="ca-confirm"
                  type="password"
                  placeholder="••••••••"
                  value={form.confirmPassword}
                  onChange={e => update("confirmPassword", e.target.value)}
                  required
                />
              </div>
              <button className="login-modal-btn" type="submit" disabled={loading}>
                {loading ? "Creating…" : "Create Account"}
              </button>
            </form>
          </>
        ) : (
          <>
            <h2 className="login-modal-title">Account Created</h2>
            <div className="login-success">
              Your account has been created successfully. You can now log in with your credentials.
            </div>
            <button className="login-modal-btn" onClick={onClose}>Back to Login</button>
          </>
        )}
      </div>
    </div>
  );
}

// ── Login Page ───────────────────────────────────────────────────────────────
export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showForgot, setShowForgot] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const { login } = useAuth();
  const router = useRouter();

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(username, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err.response?.data?.detail || "Login failed. Check your credentials.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-shell">
      {/* Left panel */}
      <div className="login-left">
        <div style={{ marginBottom: 24 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 32 }}>
            <img src="/white_logo.svg" alt="Thinkprecise Logo" style={{ height: 82, width: "auto" }} />
          </div>
          <h1 className="login-tagline">Welcome to <span className="login-teal">Safety</span></h1>
          <p className="login-desc">
            Securely access your smart surveillance dashboard and monitor your spaces in real-time.
          </p>
        </div>
      </div>

      {/* Right panel */}
      <div className="login-right">
        <div className="login-form-wrap">
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 32 }}>
            <img src="/blue_logo.svg" alt="Thinkprecise Logo" style={{ height: 82, width: "auto" }} />
          </div>
          <h2 className="login-form-title">Login to Your Account</h2>

          {error && <div className="login-error">{error}</div>}

          <form onSubmit={handleSubmit}>
            <div className="login-form-group">
              <div className="login-input-wrap">
                <label htmlFor="login-username">Username</label>
                <input
                  id="login-username"
                  className="login-input"
                  type="text"
                  placeholder="user@company.com"
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  required
                  autoFocus
                />
              </div>
            </div>

            <div className="login-form-group">
              <label htmlFor="login-password">Password</label>
              <div className="login-input-wrap">
                <input
                  id="login-password"
                  className="login-input"
                  type="password"
                  placeholder="••••••••••••••"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  required
                />
              </div>
            </div>

            <button
              type="button"
              className="login-forgot"
              onClick={() => setShowForgot(true)}
            >
              Forgot Password ?
            </button>

            <button id="login-submit" className="login-btn" type="submit" disabled={loading}>
              {loading ? "Logging in…" : "LOGIN"}
            </button>
          </form>

          <p className="login-signup">
            Don't have an account?{" "}
            <a href="#" onClick={e => { e.preventDefault(); setShowCreate(true); }}>
              Create an account
            </a>
          </p>
        </div>
      </div>

      {showForgot && <ForgotPasswordModal onClose={() => setShowForgot(false)} />}
      {showCreate && <CreateAccountModal onClose={() => setShowCreate(false)} />}
    </div>
  );
}
