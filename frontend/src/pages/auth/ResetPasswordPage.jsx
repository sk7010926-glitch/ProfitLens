import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import * as authApi from "../../api/authApi.js";
import PasswordPolicyChecklist from "../../components/auth/PasswordPolicyChecklist.jsx";
import { Alert, Button, InputField } from "../../components/ui/index.js";
import { evaluatePassphrasePolicy } from "../../utils/passwordPolicy.js";

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();

  const [token, setToken] = useState(() => searchParams.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [successMsg, setSuccessMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg("");
    setSuccessMsg("");

    if (!token.trim()) {
      setErrorMsg("Enter the password reset token.");
      return;
    }

    const policy = evaluatePassphrasePolicy(newPassword);
    if (!policy.isValid) {
      setErrorMsg("New passphrase does not meet the required policy below.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await authApi.resetPassword({
        token: token.trim(),
        newPassword,
      });
      setSuccessMsg(res?.message || "Password reset complete. Please sign in.");
      setNewPassword("");
    } catch (err) {
      setErrorMsg(err?.message || "Password reset failed. The token may be invalid or expired.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="pl-auth-shell">
      <section className="pl-auth-card" aria-labelledby="reset-heading">
        <div className="pl-auth-logo">
          <span className="pl-brand-mark" aria-hidden="true">
            PL
          </span>
          <span className="pl-brand">ProfitLens</span>
        </div>

        <h1 id="reset-heading" className="pl-auth-title">
          Choose a new passphrase
        </h1>
        <p className="pl-auth-subtitle">
          Resetting your passphrase signs out any active sessions for your security.
        </p>

        <div className="pl-stack-md">
          {successMsg && (
            <Alert tone="success" title="Passphrase Updated">
              <p style={{ margin: 0 }}>{successMsg}</p>
              <div style={{ marginTop: 8 }}>
                <Link to="/login">Proceed to Sign In</Link>
              </div>
            </Alert>
          )}
          {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

          <form onSubmit={handleSubmit} className="pl-stack-md" noValidate>
            <InputField
              label="Reset token"
              type="text"
              name="token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste your single-use reset token"
              required
            />

            <InputField
              label="New passphrase"
              type="password"
              name="newPassword"
              autoComplete="new-password"
              maxLength={128}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="15–128 characters"
              required
            />

            <PasswordPolicyChecklist password={newPassword} />

            <Button type="submit" loading={submitting} style={{ width: "100%" }}>
              Reset Passphrase
            </Button>
          </form>
        </div>

        <div className="pl-auth-footer">
          <Link to="/login">Back to Sign In</Link>
          <Link to="/forgot-password">Request another token</Link>
        </div>
      </section>
    </main>
  );
}
