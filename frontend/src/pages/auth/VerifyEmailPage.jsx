import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import * as authApi from "../../api/authApi.js";
import { Alert, Button, InputField } from "../../components/ui/index.js";
import { useAuth } from "../../context/AuthContext.jsx";

export default function VerifyEmailPage() {
  const { isAuthenticated, user, refreshMe } = useAuth();
  const [searchParams] = useSearchParams();

  const [token, setToken] = useState(() => searchParams.get("token") || "");
  const [resendEmail, setResendEmail] = useState(() => user?.email || "");
  const userEditedEmailRef = useRef(false);

  useEffect(() => {
    if (user?.email && !userEditedEmailRef.current) {
      setResendEmail((prev) => (prev ? prev : user.email));
    }
  }, [user?.email]);

  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [verifyMsg, setVerifyMsg] = useState("");
  const [resendMsg, setResendMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  async function handleVerify(e) {
    e.preventDefault();
    if (verifying) return;
    setErrorMsg("");
    setVerifyMsg("");

    const trimmed = token.trim();
    if (!trimmed) {
      setErrorMsg("Paste your verification token from the verification email or local dev log.");
      return;
    }

    setVerifying(true);
    try {
      const res = await authApi.verifyEmail(trimmed);
      setVerifyMsg(res?.message || "Email verified successfully.");
      if (isAuthenticated) {
        await refreshMe();
      }
    } catch (err) {
      setErrorMsg(err?.message || "Verification token is invalid or has expired.");
    } finally {
      setVerifying(false);
    }
  }

  async function handleResend(e) {
    e.preventDefault();
    if (resending) return;
    setErrorMsg("");
    setResendMsg("");

    const targetEmail = (resendEmail || user?.email || "").trim();
    if (!targetEmail) {
      setErrorMsg("Enter the email address for your account to resend verification.");
      return;
    }

    setResending(true);
    try {
      const res = await authApi.resendVerification(targetEmail);
      setResendMsg(
        res?.message ||
          "If an unverified account exists for that email, a verification link has been sent."
      );
    } catch (err) {
      setErrorMsg(err?.message || "Unable to resend verification email right now.");
    } finally {
      setResending(false);
    }
  }

  return (
    <main className="pl-auth-shell">
      <section className="pl-auth-card" aria-labelledby="verify-heading">
        <div className="pl-auth-logo">
          <span className="pl-brand-mark" aria-hidden="true">
            PL
          </span>
          <span className="pl-brand">ProfitLens</span>
        </div>

        <h1 id="verify-heading" className="pl-auth-title">
          Verify your email address
        </h1>
        <p className="pl-auth-subtitle">
          Verification tokens expire after 24 hours and are single-use. Confirm by clicking the
          button below.
        </p>

        <div className="pl-stack-md">
          {verifyMsg && <Alert tone="success">{verifyMsg}</Alert>}
          {resendMsg && <Alert tone="info">{resendMsg}</Alert>}
          {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

          <form onSubmit={handleVerify} className="pl-stack-md" noValidate>
            <InputField
              label="Verification token"
              type="text"
              name="token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste verification token"
              required
            />

            <Button type="submit" loading={verifying} style={{ width: "100%" }}>
              Confirm Email Verification
            </Button>
          </form>

          <hr style={{ border: 0, borderTop: "1px solid var(--border-subtle)", width: "100%" }} />

          <form onSubmit={handleResend} className="pl-stack-sm" noValidate>
            <InputField
              label="Need a new verification link?"
              type="email"
              name="resendEmail"
              value={resendEmail}
              onChange={(e) => {
                userEditedEmailRef.current = true;
                setResendEmail(e.target.value);
              }}
              placeholder="analyst@company.com"
            />
            <Button type="submit" variant="secondary" loading={resending}>
              Resend Verification Email
            </Button>
          </form>
        </div>

        <div className="pl-auth-footer">
          {isAuthenticated ? (
            <Link to="/dataset">Back to Dataset Hub</Link>
          ) : (
            <Link to="/login">Back to Sign In</Link>
          )}
          <Link to="/forgot-password">Forgot password?</Link>
        </div>
      </section>
    </main>
  );
}
