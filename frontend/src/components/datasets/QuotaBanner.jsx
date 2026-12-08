import { useState } from "react";
import { Link } from "react-router-dom";
import * as authApi from "../../api/authApi.js";
import { Alert, Badge, Button, Card } from "../ui/index.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { formatBytes } from "../../utils/formatters.js";

export default function QuotaBanner({ errorReportQuota }) {
  const { user, quota } = useAuth();
  const [resending, setResending] = useState(false);
  const [resendMsg, setResendMsg] = useState("");
  const [resendErr, setResendErr] = useState("");

  async function handleResend() {
    if (resending || !user?.email) return;
    setResending(true);
    setResendMsg("");
    setResendErr("");
    try {
      const res = await authApi.resendVerification(user.email);
      setResendMsg(res?.message || "Verification link sent.");
    } catch (err) {
      setResendErr(err?.message || "Unable to resend verification email.");
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="pl-stack-md">
      {!user?.email_verified && (
        <Alert
          tone="warn"
          title="Email verification required to load or upload datasets"
          action={
            <div className="pl-row-wrap">
              <Button size="sm" variant="secondary" loading={resending} onClick={handleResend}>
                Resend Verification Email
              </Button>
              <Link to="/verify-email">
                <Button size="sm">Enter Token</Button>
              </Link>
            </div>
          }
        >
          <p style={{ margin: 0 }}>
            Your account is currently unverified. Verify your email address to enable built-in
            dataset loading and custom CSV uploads.
          </p>
          {resendMsg && (
            <p className="pl-small" style={{ margin: "6px 0 0", fontWeight: 600 }}>
              {resendMsg}
            </p>
          )}
          {resendErr && (
            <p className="pl-small" style={{ margin: "6px 0 0", color: "var(--loss-negative)" }}>
              {resendErr}
            </p>
          )}
        </Alert>
      )}

      {quota && (
        <Card className="pl-card-compact">
          <div className="pl-row-between">
            <div className="pl-row-wrap" style={{ gap: 12 }}>
              <span className="pl-small">
                <strong>Dataset Quota:</strong>{" "}
                <span className="tabular-nums">
                  {quota.active_datasets} / {quota.max_datasets} active
                </span>
              </span>
              <span className="pl-small">
                <strong>Storage Quota:</strong>{" "}
                <span className="tabular-nums">
                  {formatBytes(quota.storage_used_bytes)} / {formatBytes(quota.max_storage_bytes)}
                </span>
              </span>
              {errorReportQuota && (
                <span className="pl-small">
                  <strong>Error Reports:</strong>{" "}
                  <span className="tabular-nums">
                    {errorReportQuota.active_reports} / {errorReportQuota.max_reports}
                  </span>
                </span>
              )}
            </div>
            <Badge tone={user?.email_verified ? "pass" : "warn"}>
              {user?.email_verified ? "Verified Account" : "Email Unverified"}
            </Badge>
          </div>
        </Card>
      )}
    </div>
  );
}
