import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Button, InputField } from "../../components/ui/index.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { sanitizeReturnTo } from "../../utils/navigation.js";

export default function LoginPage() {
  const { login, sessionNotice, clearSessionNotice, wakingServer } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const returnTo = sanitizeReturnTo(searchParams.get("returnTo"), "/dataset");

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg("");
    clearSessionNotice();

    if (!email.trim() || !password) {
      setErrorMsg("Enter both your email address and passphrase.");
      return;
    }

    setSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      navigate(returnTo, { replace: true });
    } catch (err) {
      if (err?.status === 429) {
        const wait = err.retryAfterSeconds ? ` Try again in about ${err.retryAfterSeconds}s.` : "";
        setErrorMsg(`${err.message}${wait}`);
      } else {
        setErrorMsg(err?.message || "Invalid email or password.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="pl-auth-shell">
      <section className="pl-auth-card" aria-labelledby="login-heading">
        <div className="pl-auth-logo">
          <span className="pl-brand-mark" aria-hidden="true">
            PL
          </span>
          <span className="pl-brand">ProfitLens</span>
        </div>

        <h1 id="login-heading" className="pl-auth-title">
          Sign in to ProfitLens
        </h1>
        <p className="pl-auth-subtitle">
          Retail order-line profit &amp; loss analytics workspace.
        </p>

        <div className="pl-stack-md">
          {sessionNotice && <Alert tone="warn">{sessionNotice}</Alert>}
          {wakingServer && (
            <Alert tone="info">Waking analytics server (up to ~60s on free tier)...</Alert>
          )}
          {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

          <form onSubmit={handleSubmit} className="pl-stack-md" noValidate>
            <InputField
              label="Email address"
              type="email"
              name="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="analyst@company.com"
              required
            />

            <InputField
              label="Passphrase"
              type="password"
              name="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your 15+ character passphrase"
              required
            />

            <Button type="submit" loading={submitting} style={{ width: "100%" }}>
              Sign In
            </Button>
          </form>
        </div>

        <div className="pl-auth-footer">
          <Link to="/register">Create account</Link>
          <Link to="/forgot-password">Forgot password?</Link>
          <Link to="/verify-email">Verify email</Link>
        </div>
      </section>
    </main>
  );
}
