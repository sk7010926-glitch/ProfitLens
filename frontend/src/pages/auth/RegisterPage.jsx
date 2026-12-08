import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import PasswordPolicyChecklist from "../../components/auth/PasswordPolicyChecklist.jsx";
import { Alert, Button, InputField } from "../../components/ui/index.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { evaluatePassphrasePolicy } from "../../utils/passwordPolicy.js";

export default function RegisterPage() {
  const { register, wakingServer } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg("");

    if (!fullName.trim()) {
      setErrorMsg("Enter your full name.");
      return;
    }
    if (!email.trim()) {
      setErrorMsg("Enter a valid email address.");
      return;
    }
    const policy = evaluatePassphrasePolicy(password, {
      email: email.trim(),
      fullName: fullName.trim(),
    });
    if (!policy.isValid) {
      setErrorMsg("Your passphrase does not yet meet all requirements below.");
      return;
    }

    setSubmitting(true);
    try {
      await register({
        email: email.trim(),
        fullName: fullName.trim(),
        password,
      });
      navigate("/dataset", { replace: true });
    } catch (err) {
      setErrorMsg(err?.message || "Registration failed. Please check your details.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="pl-auth-shell">
      <section className="pl-auth-card" aria-labelledby="register-heading">
        <div className="pl-auth-logo">
          <span className="pl-brand-mark" aria-hidden="true">
            PL
          </span>
          <span className="pl-brand">ProfitLens</span>
        </div>

        <h1 id="register-heading" className="pl-auth-title">
          Create your account
        </h1>
        <p className="pl-auth-subtitle">
          Use a memorable 15–128 character passphrase. No forced symbol or uppercase rules.
        </p>

        <div className="pl-stack-md">
          {wakingServer && (
            <Alert tone="info">Waking analytics server (up to ~60s on free tier)...</Alert>
          )}
          {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

          <form onSubmit={handleSubmit} className="pl-stack-md" noValidate>
            <InputField
              label="Full name"
              type="text"
              name="fullName"
              autoComplete="name"
              maxLength={100}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Retail Analyst"
              required
            />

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
              autoComplete="new-password"
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="e.g. quiet river maple lantern"
              required
            />

            <PasswordPolicyChecklist
              password={password}
              email={email}
              fullName={fullName}
            />

            <Button type="submit" loading={submitting} style={{ width: "100%" }}>
              Create Account
            </Button>
          </form>
        </div>

        <div className="pl-auth-footer">
          <Link to="/login">Already have an account? Sign in</Link>
          <Link to="/verify-email">Verify email</Link>
        </div>
      </section>
    </main>
  );
}
