import { useState } from "react";
import { Link } from "react-router-dom";
import * as authApi from "../../api/authApi.js";
import { Alert, Button, InputField } from "../../components/ui/index.js";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg("");
    setStatusMsg("");

    if (!email.trim()) {
      setErrorMsg("Enter your account email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await authApi.forgotPassword(email.trim());
      setStatusMsg(
        res?.message || "If an account exists for that email, a reset link has been sent."
      );
    } catch (err) {
      setErrorMsg(err?.message || "Unable to submit password reset request.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="pl-auth-shell">
      <section className="pl-auth-card" aria-labelledby="forgot-heading">
        <div className="pl-auth-logo">
          <span className="pl-brand-mark" aria-hidden="true">
            PL
          </span>
          <span className="pl-brand">ProfitLens</span>
        </div>

        <h1 id="forgot-heading" className="pl-auth-title">
          Reset your passphrase
        </h1>
        <p className="pl-auth-subtitle">
          Enter your email to receive a 15-minute single-use password reset link.
        </p>

        <div className="pl-stack-md">
          {statusMsg && <Alert tone="info">{statusMsg}</Alert>}
          {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

          <form onSubmit={handleSubmit} className="pl-stack-md" noValidate>
            <InputField
              label="Account email"
              type="email"
              name="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="analyst@company.com"
              hint="Offline local development uses ConsoleEmailAdapter or host CLI password reset."
              required
            />

            <Button type="submit" loading={submitting} style={{ width: "100%" }}>
              Send Reset Instructions
            </Button>
          </form>
        </div>

        <div className="pl-auth-footer">
          <Link to="/login">Back to Sign In</Link>
          <Link to="/reset-password">Have a reset token?</Link>
        </div>
      </section>
    </main>
  );
}
