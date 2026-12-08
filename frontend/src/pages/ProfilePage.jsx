import { useState } from "react";
import { useNavigate } from "react-router-dom";
import * as authApi from "../api/authApi.js";
import PasswordPolicyChecklist from "../components/auth/PasswordPolicyChecklist.jsx";
import DeleteAccountModal from "../components/profile/DeleteAccountModal.jsx";
import { Alert, Badge, Button, Card, InputField } from "../components/ui/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useDataset } from "../context/DatasetContext.jsx";
import { formatBytes, formatDateTime } from "../utils/formatters.js";
import { evaluatePassphrasePolicy } from "../utils/passwordPolicy.js";

export default function ProfilePage() {
  const { user, quota, updateDisplayName, removeAccount, logout } = useAuth();
  const { clearDatasetState } = useDataset();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [savingName, setSavingName] = useState(false);
  const [nameMsg, setNameMsg] = useState("");
  const [nameErr, setNameErr] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [changingPass, setChangingPass] = useState(false);
  const [passMsg, setPassMsg] = useState("");
  const [passErr, setPassErr] = useState("");

  const [resending, setResending] = useState(false);
  const [resendMsg, setResendMsg] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);

  async function handleSaveProfile(e) {
    e.preventDefault();
    if (savingName) return;
    setNameMsg("");
    setNameErr("");

    if (!fullName.trim()) {
      setNameErr("Display name cannot be blank.");
      return;
    }

    setSavingName(true);
    try {
      await updateDisplayName(fullName.trim());
      setNameMsg("Profile display name updated.");
    } catch (err) {
      setNameErr(err?.message || "Failed to update profile.");
    } finally {
      setSavingName(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    if (changingPass) return;
    setPassMsg("");
    setPassErr("");

    if (!currentPassword) {
      setPassErr("Enter your current passphrase.");
      return;
    }
    const policy = evaluatePassphrasePolicy(newPassword, {
      email: user?.email || "",
      fullName: user?.full_name || "",
      currentPassword,
    });
    if (!policy.isValid) {
      setPassErr("New passphrase does not satisfy all policy requirements.");
      return;
    }

    setChangingPass(true);
    try {
      const res = await authApi.changePassword({ currentPassword, newPassword });
      setPassMsg(res?.message || "Password updated successfully.");
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setPassErr(err?.message || "Unable to update passphrase.");
    } finally {
      setChangingPass(false);
    }
  }

  async function handleResendVerification() {
    if (resending || !user?.email) return;
    setResending(true);
    setResendMsg("");
    try {
      const res = await authApi.resendVerification(user.email);
      setResendMsg(res?.message || "Verification email sent.");
    } catch (err) {
      setResendMsg(err?.message || "Failed to resend verification email.");
    } finally {
      setResending(false);
    }
  }

  async function handleConfirmDeleteAccount(confirmPwd) {
    await removeAccount(confirmPwd);
    clearDatasetState();
    setDeleteOpen(false);
    navigate("/login", { replace: true });
  }

  async function handleLogoutAll() {
    clearDatasetState();
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="pl-stack-lg">
      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">Profile &amp; Account Security</h1>
          <p className="pl-page-subtitle">
            Manage your display name, passphrase, verification status, and account deletion.
          </p>
        </div>
        <Button variant="secondary" onClick={handleLogoutAll}>
          Sign Out
        </Button>
      </div>

      <div className="pl-grid-2">
        <Card
          title="Account Details"
          subtitle={`Member since ${formatDateTime(user?.created_at)}`}
          headerRight={
            <Badge tone={user?.email_verified ? "pass" : "warn"}>
              {user?.email_verified ? "Email Verified" : "Email Unverified"}
            </Badge>
          }
        >
          <div className="pl-stack-md">
            <div className="pl-stack-sm">
              <div className="pl-small">
                <strong>Email:</strong> <span className="mono">{user?.email}</span>
              </div>
              {quota && (
                <div className="pl-small">
                  <strong>Workspace Usage:</strong>{" "}
                  <span className="tabular-nums">
                    {quota.active_datasets} / {quota.max_datasets} datasets (
                    {formatBytes(quota.storage_used_bytes)} /{" "}
                    {formatBytes(quota.max_storage_bytes)})
                  </span>
                </div>
              )}
            </div>

            {!user?.email_verified && (
              <Alert
                tone="warn"
                action={
                  <Button size="sm" variant="secondary" loading={resending} onClick={handleResendVerification}>
                    Resend Email
                  </Button>
                }
              >
                <span>Verify your email to unlock dataset loading and uploads.</span>
                {resendMsg && <p className="pl-small" style={{ margin: "4px 0 0" }}>{resendMsg}</p>}
              </Alert>
            )}

            {nameMsg && <Alert tone="success">{nameMsg}</Alert>}
            {nameErr && <Alert tone="error">{nameErr}</Alert>}

            <form onSubmit={handleSaveProfile} className="pl-stack-md" noValidate>
              <InputField
                label="Display name"
                type="text"
                name="profileFullName"
                maxLength={100}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
              <div>
                <Button type="submit" loading={savingName}>
                  Save Profile
                </Button>
              </div>
            </form>
          </div>
        </Card>

        <Card
          title="Change Passphrase"
          subtitle="Rotating your passphrase automatically signs out all other active sessions."
        >
          <div className="pl-stack-md">
            {passMsg && <Alert tone="success">{passMsg}</Alert>}
            {passErr && <Alert tone="error">{passErr}</Alert>}

            <form onSubmit={handleChangePassword} className="pl-stack-md" noValidate>
              <InputField
                label="Current passphrase"
                type="password"
                name="currentPassword"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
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

              <PasswordPolicyChecklist
                password={newPassword}
                email={user?.email || ""}
                fullName={user?.full_name || ""}
                currentPassword={currentPassword}
              />

              <div>
                <Button type="submit" loading={changingPass}>
                  Update Passphrase
                </Button>
              </div>
            </form>
          </div>
        </Card>
      </div>

      <Card
        title="Danger Zone"
        subtitle="Permanent account removal cascades all sessions, datasets, and error reports."
      >
        <div className="pl-row-between">
          <p className="pl-muted" style={{ margin: 0 }}>
            Requires verification with your current passphrase. Deleted accounts cannot be recovered.
          </p>
          <Button variant="danger" onClick={() => setDeleteOpen(true)}>
            Delete Account
          </Button>
        </div>
      </Card>

      <DeleteAccountModal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        onConfirmDelete={handleConfirmDeleteAccount}
      />
    </div>
  );
}
