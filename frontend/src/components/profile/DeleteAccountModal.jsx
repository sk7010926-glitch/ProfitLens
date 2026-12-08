import { useState } from "react";
import { Alert, Button, InputField, Modal } from "../ui/index.js";

export default function DeleteAccountModal({ open, onClose, onConfirmDelete }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg("");

    if (!currentPassword) {
      setErrorMsg("Enter your current passphrase to confirm permanent account deletion.");
      return;
    }

    setSubmitting(true);
    try {
      await onConfirmDelete(currentPassword);
    } catch (err) {
      setErrorMsg(err?.message || "Account deletion failed. Verify your current passphrase.");
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      title="Permanently Delete Account"
      onClose={() => !submitting && onClose()}
    >
      <Alert tone="error" title="Irreversible Action">
        <p style={{ margin: 0 }}>
          Deleting your account permanently revokes all sessions and deletes all owned datasets
          and validation error reports. Enter your current passphrase to confirm.
        </p>
      </Alert>

      {errorMsg && <Alert tone="error">{errorMsg}</Alert>}

      <form onSubmit={handleSubmit} className="pl-stack-md" noValidate>
        <InputField
          label="Current passphrase"
          type="password"
          name="deleteCurrentPassword"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          placeholder="Confirm with your current passphrase"
          required
        />

        <div className="pl-row-wrap" style={{ justifyContent: "flex-end" }}>
          <Button variant="secondary" disabled={submitting} onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="danger" loading={submitting}>
            Delete My Account
          </Button>
        </div>
      </form>
    </Modal>
  );
}
